"""Penalties that a good grade elsewhere cannot offset: they multiply the quality by a factor between 0 and 1.

strategy["penalties"]:
    floor    the product of the factors never goes below it
    rules    each with an "id" and one of:
        {"input": {...}, "ramp": {"from": a, "to": b, "factor_at_to": f}}   1 up to a, f from b on, linear between
                                                                            (a > b when lower values are worse)
        {"input": {...}, "step": {"op": "LTE", "value": v, "factor": f}}    f when the condition holds
        {"signal": "<integrity signal>", "factor": f}                       f when the signal is present
A penalty whose input has no value does not apply (the output says so).
Integrity signals (src/scoring/integrity.py): restatement_material, restatement_any, material_weakness,
adverse_icfr, qualified_opinion, late_filing.
"""
import operator
from typing import Any, Dict, List, Optional

OPS = {"GT": operator.gt, "GTE": operator.ge, "LT": operator.lt, "LTE": operator.le, "EQ": operator.eq}


def _ramp(x: float, r: Dict[str, float]) -> float:
    a, b, f = r["from"], r["to"], r["factor_at_to"]
    t = (x - a) / (b - a)
    return 1.0 - (1.0 - f) * max(0.0, min(1.0, t))


def factor(rule: Dict[str, Any], value: Optional[float], signals: Dict[str, Any]):
    """(factor, reason) of one rule; factor None when it cannot be evaluated."""
    if "signal" in rule:
        sig = signals.get(rule["signal"])
        if sig is None:
            return None, "no documentary evidence"
        return (rule["factor"], f"{rule['signal']}: {sig}") if sig else (1.0, "")
    if value is None:
        return None, "no data"
    if "ramp" in rule:
        f = _ramp(value, rule["ramp"])
        return f, f"{value:.4g}" if f < 1.0 else ""
    st = rule["step"]
    hit = OPS[st["op"]](value, st["value"])
    return (st["factor"], f"{value:.4g} {st['op']} {st['value']}") if hit else (1.0, "")


def apply(q: Optional[float], rules: Dict[str, Any], inputs: Dict[str, Any], signals: Dict[str, Any],
          soft: Optional[List[List[Any]]] = None) -> Dict[str, Any]:
    """Quality after penalties and the points each penalty took, in the order of the strategy; `soft` are the
    transition zones of the mandate rules the company passed by little (src/screening/rules.py)."""
    rows: List[Dict[str, Any]] = [{"id": f"mandate:{rid}", "factor": f, "reason": why, "evaluated": True}
                                  for rid, f, why in (soft or [])]
    product = 1.0
    for r in rows:
        product *= r["factor"]
    for rule in rules["rules"]:
        value = inputs.get(f"penalty:{rule['id']}", (None,))[0] if "input" in rule else None
        f, reason = factor(rule, value, signals)
        rows.append({"id": rule["id"], "factor": None if f is None else round(f, 4), "reason": reason,
                     "evaluated": f is not None})
        if f is not None:
            product *= f
    floor = rules["floor"]
    final = max(product, floor)
    if q is None:
        return {"quality": None, "factor": round(final, 4), "penalties": rows}
    # points lost by each penalty: sequential, scaled down if the floor binds
    scale = (1.0 - final) / (1.0 - product) if product < 1.0 else 0.0
    running = q
    for r in rows:
        if r["factor"] is not None and r["factor"] < 1.0:
            lost = running * (1.0 - r["factor"])
            running -= lost
            r["points"] = round(lost * scale, 2)
    return {"quality": round(q * final, 2), "factor": round(final, 4), "penalties": rows}
