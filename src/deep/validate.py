"""Validator of the thesis and the antithesis (Python, no LLM).

Rejects:
- claims without evidence, or citing facts or signals that are not in the evidence pack
  (the pack only holds facts whose quote was found in a document filed on or before the cutoff);
- percentages in the text that match neither a cited signal nor a number of a cited fact;
- scenarios out of order, out of bounds or above the base rates without a cited justification;
- unexplained red/amber signals, objections without a resolution, an advantage outside the closed list,
  and invalidation rules or scenario signposts Python cannot compute.
"""
import re
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from src.deep.config import load

PCT = re.compile(r"(-?\d+(?:[.,]\d+)?)\s?%")
NUM = re.compile(r"-?\d+(?:[.,]\d+)?")
TEXT_KEYS = ("summary", "headline", "explanation", "why", "text", "narrative", "argument", "objection", "response", "plan",
             "premortem", "belief", "claim", "vector")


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
    """The evidence a thesis may cite: facts and read data {F<n>|D<n>: (statement, quote)}, signals
    {S:<name>: value} and news headlines {N<n>} (only in market_view; they carry no numbers).
    `sources` ({F<n>: document text}) lets a number of the reader's statement count only if the
    document itself has it; without it, only the numbers of the literal quote count. `details`
    ({S:<name>: text written by Python}) adds the numbers of a signal's detail (e.g. the industry median)."""

    def __init__(self, facts: Dict[str, Tuple[str, str]], signals: Dict[str, Optional[float]],
                 sources: Optional[Dict[str, str]] = None, details: Optional[Dict[str, str]] = None,
                 news: Optional[set] = None):
        self.news = news or set()
        self.facts = facts
        self.signals = signals
        self.sources = sources or {}
        self.details = details or {}

    def numbers_of(self, ref: str) -> List[float]:
        if ref in self.facts:
            s, q = self.facts[ref]
            nums = [_num(x) for x in NUM.findall(q)]
            src = self.sources.get(ref, "")
            nums += [_num(x) for x in NUM.findall(s) if src and re.search(rf"(?<![\d.,]){re.escape(x)}(?![\d])", src)]
            return nums
        v = self.signals.get(ref)
        return ([v * 100, v] if v is not None else []) + [_num(x) for x in NUM.findall(self.details.get(ref, ""))]


def _pct_ok(p: float, allowed: List[float]) -> bool:
    """Compared without sign: a fall is often written in words ("cae un 54.3%")."""
    p = abs(p)
    return any(abs(p - abs(a)) <= 1.0 or (a and abs(p / abs(a) - 1) <= 0.02) for a in allowed)


def check_claims(content: Dict[str, Any], pack: Pack) -> List[str]:
    errors = []
    for path, claim in _claims(content):
        ev = claim.get("evidence") or []
        if not ev:
            errors.append(f"{path}: afirmación sin evidencia")
            continue
        news_ok = path.startswith("market_view")
        unknown = [e for e in ev if e not in pack.facts and e not in pack.signals and not (news_ok and e in pack.news)]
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


def check_rule_set(rules: List[Dict[str, Any]], where: str) -> List[str]:
    """The final set (thesis + antithesis): at most max_rules, one rule per metric and at most the
    allowed number of rules of each group of related metrics (e.g. margins)."""
    inv = load()["invalidation"]
    errors = []
    if len(rules) > inv["max_rules"]:
        errors.append(f"{where}: el conjunto final tiene {len(rules)} criterios; el máximo es {inv['max_rules']}")
    metrics = [r.get("metric") for r in rules]
    for m in sorted({m for m in metrics if metrics.count(m) > 1}):
        errors.append(f"{where}: más de un criterio sobre {m}")
    for name, g in inv["groups"].items():
        used = [m for m in metrics if m in g["metrics"]]
        if len(used) > g["max"]:
            errors.append(f"{where}: {len(used)} criterios de {name} ({', '.join(used)}); son redundantes, el máximo es {g['max']}")
    return errors


def check_signposts(sp: Dict[str, Any], available: Dict[str, int]) -> List[str]:
    lo, hi = load()["thesis"]["signposts_per_scenario"]
    errors = []
    for k in ("bear", "base", "bull"):
        rules = (sp or {}).get(k) or []
        if not lo <= len(rules) <= hi:
            errors.append(f"signposts.{k}: debe tener de {lo} a {hi} señales")
        metrics = [r.get("metric") for r in rules]
        if len(set(metrics)) < len(metrics):
            errors.append(f"signposts.{k}: más de una señal sobre la misma métrica")
        errors += check_rules(rules, available, f"signposts.{k}")
    return errors


def check_thesis(t: Dict[str, Any], pack: Pack, flagged: List[str], available: Dict[str, int],
                 above_price: Optional[Callable[[float, float], bool]] = None,
                 base_rates: Optional[Callable[[str, float, float], List[Tuple[str, float, str]]]] = None,
                 has_slowdown: bool = True) -> List[str]:
    """`above_price(growth, margin)`: True if a scenario is worth more than the price, i.e. it is more
    optimistic than what the price discounts; then the bear scenario needs `bear_vs_price`.
    `base_rates(scenario, growth, margin)`: [(variable, percentile, 'justify'|'reject')].
    `has_slowdown`: True when the revenue-deceleration signal is amber or red."""
    cfg = load()
    errors = check_claims(t, pack)
    explained = {e.get("signal") for e in t.get("signal_explanations", [])}
    for s in flagged:
        if s not in explained:
            errors.append(f"signal_explanations: falta explicar la señal {s}")
    th = cfg["thesis"]
    verdict = t.get("verdict") or {}
    ans = verdict.get("answer")
    if has_slowdown:
        if ans not in th["verdicts"]:
            errors.append(f"verdict.answer: debe ser uno de {list(th['verdicts'])}")
    elif ans is not None and ans not in th["verdicts"]:
        errors.append(f"verdict.answer: debe ser null o uno de {list(th['verdicts'])}")
    if not str(verdict.get("headline") or "").strip():
        errors.append("verdict.headline: falta la tesis en una frase")
    moat = t.get("moat") or {}
    if moat.get("type") not in th["moat_types"]:
        errors.append(f"moat.type: debe ser uno de {th['moat_types']}")
    if moat.get("strength") not in th["moat_strengths"]:
        errors.append(f"moat.strength: debe ser uno de {th['moat_strengths']}")
    if not (t.get("market_view") or {}).get("belief"):
        errors.append("market_view: falta qué cree el mercado")
    if not t.get("market_test"):
        errors.append("market_test: falta la evidencia que contradice o confirma lo que cree el mercado")
    if not t.get("disruption"):
        errors.append("disruption: falta al menos un vector de disrupción (o explicar por qué no lo hay)")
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
        bvp = t.get("bear_vs_price") or {}
        if above_price is not None and above_price(g[0], m[0]) and not (bvp.get("text") and bvp.get("evidence")):
            errors.append("bear_vs_price: el escenario bajista vale más que el precio (es más optimista que lo que "
                          "descuenta el mercado); explica por qué, con evidencia")
        just = t.get("base_rate_justification") or {}
        for k, gg, mm in zip(("bear", "base", "bull"), g, m):
            for var, pct, level in (base_rates(k, gg, mm) if base_rates else []):
                if level == "reject":
                    errors.append(f"scenarios.{k}.{var}: supera el percentil {pct:.0%} de las tasas base; el máximo admitido es el "
                                  f"{cfg['base_rates']['reject_percentile']:.0%}")
                elif not ((just.get(k) or {}).get("text") and (just.get(k) or {}).get("evidence")):
                    errors.append(f"base_rate_justification.{k}: {var} supera el percentil {pct:.0%} de las tasas base; "
                                  f"justifícalo con evidencia")
    except (KeyError, TypeError, ValueError):
        errors.append("scenarios: faltan los tres escenarios con revenue_growth y fcf_margin numéricos")
    rules = t.get("invalidation") or []
    inv = cfg["invalidation"]
    if not inv["min_rules"] <= len(rules) <= inv["thesis_max_rules"]:
        errors.append(f"invalidation: debe tener de {inv['min_rules']} a {inv['thesis_max_rules']} criterios")
    return (errors + check_rules(rules, available, "invalidation") + check_rule_set(rules, "invalidation")
            + check_signposts(t.get("signposts"), available))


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
    extra = a.get("extra_invalidation") or []
    return (errors + check_rules(extra, available, "extra_invalidation")
            + check_rule_set(list(thesis.get("invalidation") or []) + list(extra), "extra_invalidation"))
