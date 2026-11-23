"""Validator of the thesis and the antithesis (Python, no LLM).

Rejects:
- claims without evidence, or citing facts or signals that are not in the evidence pack
  (the pack only holds facts whose quote was found in a document filed on or before the cutoff);
- percentages in the text that match neither a cited signal nor a number of a cited fact;
- scenarios out of order or out of bounds, unexplained red/amber signals, objections without a
  resolution, and invalidation rules Python cannot compute.
"""
import re
from typing import Any, Dict, Iterator, List, Optional, Tuple

from src.deep.config import load

PCT = re.compile(r"(-?\d+(?:[.,]\d+)?)\s?%")
NUM = re.compile(r"-?\d+(?:[.,]\d+)?")
TEXT_KEYS = ("summary", "explanation", "why", "text", "narrative", "argument", "objection", "response", "plan", "premortem")


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def _claims(node: Any, path: str = "") -> Iterator[Tuple[str, Dict[str, Any]]]:
    """Every object that carries (or should carry) evidence."""
    if isinstance(node, dict):
        if "evidence" in node:
            yield path, node
        for k, v in node.items():
            yield from _claims(v, f"{path}.{k}" if path else k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _claims(v, f"{path}[{i}]")


class Pack:
    """The evidence a thesis may cite: facts {F<n>: (statement, quote)} and signals {S:<name>: value}.
    `sources` ({F<n>: document text}) lets a number of the reader's statement count only if the
    document itself has it; without it, only the numbers of the literal quote count."""

    def __init__(self, facts: Dict[str, Tuple[str, str]], signals: Dict[str, Optional[float]],
                 sources: Optional[Dict[str, str]] = None):
        self.facts = facts
        self.signals = signals
        self.sources = sources or {}

    def numbers_of(self, ref: str) -> List[float]:
        if ref in self.facts:
            s, q = self.facts[ref]
            nums = [_num(x) for x in NUM.findall(q)]
            src = self.sources.get(ref, "")
            nums += [_num(x) for x in NUM.findall(s) if src and re.search(rf"(?<![\d.,]){re.escape(x)}(?![\d])", src)]
            return nums
        v = self.signals.get(ref)
        return [v * 100, v] if v is not None else []


def _pct_ok(p: float, allowed: List[float]) -> bool:
    return any(abs(p - a) <= 1.0 or (a and abs(p / a - 1) <= 0.02) for a in allowed)


def check_claims(content: Dict[str, Any], pack: Pack) -> List[str]:
    errors = []
    for path, claim in _claims(content):
        ev = claim.get("evidence") or []
        if not ev:
            errors.append(f"{path}: afirmación sin evidencia")
            continue
        unknown = [e for e in ev if e not in pack.facts and e not in pack.signals]
        if unknown:
            errors.append(f"{path}: cita evidencia que no existe o no es válida: {', '.join(map(str, unknown))}")
        allowed = [n for e in ev for n in pack.numbers_of(e)]
        for key in TEXT_KEYS:
            for m in PCT.finditer(str(claim.get(key, ""))):
                p = _num(m.group(1))
                if not _pct_ok(p, allowed):
                    errors.append(f"{path}.{key}: la cifra {m.group(0)} no cuadra con la evidencia citada")
    return errors


def check_rules(rules: List[Dict[str, Any]], available: Dict[str, int], where: str) -> List[str]:
    cfg = load()["invalidation"]
    errors = []
    for i, r in enumerate(rules or []):
        tag = f"{where}[{i}]"
        if r.get("metric") not in cfg["metrics"]:
            errors.append(f"{tag}: métrica desconocida {r.get('metric')!r}")
        elif available.get(r["metric"], 0) < 5:
            errors.append(f"{tag}: Python no tiene datos suficientes de {r['metric']} para esta empresa")
        if r.get("operator") not in cfg["operators"]:
            errors.append(f"{tag}: operador {r.get('operator')!r} no válido")
        if not isinstance(r.get("threshold"), (int, float)):
            errors.append(f"{tag}: umbral no numérico")
        if not (isinstance(r.get("periods"), int) and 1 <= r["periods"] <= cfg["max_periods"]):
            errors.append(f"{tag}: periodos debe ser un entero entre 1 y {cfg['max_periods']}")
    return errors


def check_thesis(t: Dict[str, Any], pack: Pack, flagged: List[str], available: Dict[str, int]) -> List[str]:
    cfg = load()
    errors = check_claims(t, pack)
    explained = {e.get("signal") for e in t.get("signal_explanations", [])}
    for s in flagged:
        if s not in explained:
            errors.append(f"signal_explanations: falta explicar la señal {s}")
    sc = t.get("scenarios") or {}
    lo_g, hi_g = cfg["valuation"]["assumption_bounds"]["revenue_growth"]
    lo_m, hi_m = cfg["valuation"]["assumption_bounds"]["fcf_margin"]
    try:
        g = [float(sc[k]["revenue_growth"]) for k in ("bear", "base", "bull")]
        m = [float(sc[k]["fcf_margin"]) for k in ("bear", "base", "bull")]
        if not (g[0] <= g[1] <= g[2] and m[0] <= m[1] <= m[2]):
            errors.append("scenarios: no se cumple bajista <= normal <= alcista")
        if any(not lo_g <= x <= hi_g for x in g) or any(not lo_m <= x <= hi_m for x in m):
            errors.append("scenarios: supuesto fuera de los límites de config/deep.json")
    except (KeyError, TypeError, ValueError):
        errors.append("scenarios: faltan los tres escenarios con revenue_growth y fcf_margin numéricos")
    rules = t.get("invalidation") or []
    inv = cfg["invalidation"]
    if not inv["min_rules"] <= len(rules) <= inv["max_rules"]:
        errors.append(f"invalidation: debe tener de {inv['min_rules']} a {inv['max_rules']} criterios")
    return errors + check_rules(rules, available, "invalidation")


def check_antithesis(a: Dict[str, Any], thesis: Dict[str, Any], pack: Pack, available: Dict[str, int]) -> List[str]:
    errors = check_claims(a, pack)
    for i, o in enumerate(a.get("objections", [])):
        if o.get("material") and o.get("resolution") not in ("respondida", "riesgo", "bajista"):
            errors.append(f"objections[{i}]: objeción material sin resolución válida")
    if not a.get("objections"):
        errors.append("objections: el pre-mortem no plantea ninguna objeción")
    adj, bear = a.get("bear_adjustment") or {}, (thesis.get("scenarios") or {}).get("bear") or {}
    for k in ("revenue_growth", "fcf_margin"):
        v = adj.get(k)
        if v is not None and bear.get(k) is not None and float(v) > float(bear[k]):
            errors.append(f"bear_adjustment.{k}: es más optimista que el escenario bajista de la tesis")
    return errors + check_rules(a.get("extra_invalidation") or [], available, "extra_invalidation")
