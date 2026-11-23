"""Signals of lost strength, computed from companyfacts (Python only, no LLM).

Quarterly series (latest first) are built from the extracted facts; every signal keeps the date of
its data. The value-trap checklist turns some of them into red / amber / green with the thresholds
of config/deep.json. Missing data is a missing signal (grey), never a bad one.
"""
import re
import statistics
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from src.deep.config import load
from src.financials.facts import CompanyFacts, Fact

QDAYS = 91.25


@dataclass
class Signal:
    name: str
    value: Optional[float]
    as_of: Optional[str] = None
    detail: str = ""
    color: Optional[str] = None      # red | amber | green | None (no data or informative)


@dataclass
class Series:
    """A quarterly series, latest first: [(period end, value)]."""
    points: List[Tuple[str, float]] = field(default_factory=list)

    def latest(self) -> Optional[Tuple[str, float]]:
        return self.points[0] if self.points else None


def _d(s: str) -> date:
    return date.fromisoformat(s[:10])


def _year_before(points: List[Tuple[str, float]], end: str, tol: int = 20) -> Optional[float]:
    for e, v in points:
        if abs((_d(end) - _d(e)).days - 364) <= tol:
            return v
    return None


def quarters(cf: CompanyFacts, concept: str) -> List[Tuple[str, float]]:
    return [(q.end, q.val) for q in cf.quarters.get(concept, []) if q.val is not None]


def instants(cf: CompanyFacts, concept: str) -> List[Tuple[str, float]]:
    pts = cf.instants.get(concept, {})
    return sorted(((f.end, f.val) for f in pts.values() if f.val is not None), reverse=True)


def gross_profit_quarters(cf: CompanyFacts) -> List[Tuple[str, float]]:
    """Reported gross profit or, when missing for a quarter, revenue − cost of revenue."""
    gp = dict(quarters(cf, "gross_profit"))
    cost = dict(quarters(cf, "cost_of_revenue"))
    for end, rev in quarters(cf, "revenue"):
        if end not in gp and end in cost:
            gp[end] = rev - cost[end]
    return sorted(gp.items(), reverse=True)


def yoy(points: List[Tuple[str, float]]) -> List[Tuple[str, float]]:
    out = []
    for end, v in points:
        prior = _year_before(points, end)
        if prior is not None and prior > 0:
            out.append((end, v / prior - 1.0))
    return out


def ratio_series(num: List[Tuple[str, float]], den: List[Tuple[str, float]], scale: float = 1.0) -> List[Tuple[str, float]]:
    d = dict(den)
    return [(e, scale * v / d[e]) for e, v in num if d.get(e)]


def ttm(points: List[Tuple[str, float]], start: int = 0) -> Optional[Tuple[str, float]]:
    """Sum of four consecutive quarters starting at index `start` (they must span about a year)."""
    window = points[start:start + 4]
    if len(window) < 4 or (_d(window[0][0]) - _d(window[-1][0])).days > 300:
        return None
    return window[0][0], sum(v for _, v in window)


def ttm_series(points: List[Tuple[str, float]], n: int = 16) -> List[Tuple[str, float]]:
    return [t for t in (ttm(points, i) for i in range(n)) if t]


def forward_book(cf: CompanyFacts) -> Tuple[List[Tuple[str, float]], str]:
    """Remaining performance obligations if reported; otherwise deferred revenue (current + noncurrent)."""
    rpo = instants(cf, "remaining_performance_obligation")
    if len(rpo) >= 2:
        return rpo, "RPO"
    cur = dict(instants(cf, "deferred_revenue_current"))
    non = dict(instants(cf, "deferred_revenue_noncurrent"))
    pts = sorted(((e, v + non.get(e, 0.0)) for e, v in cur.items()), reverse=True)
    return pts, "ingresos diferidos"


def _mean(xs: List[float]) -> Optional[float]:
    return sum(xs) / len(xs) if xs else None


# ---------------------------------------------------------------------------
# Series used by signals and by the invalidation criteria
# ---------------------------------------------------------------------------

def series(cf: CompanyFacts) -> Dict[str, List[Tuple[str, float]]]:
    """Every quarterly series DEEP measures, latest first. The invalidation catalog is a subset."""
    rev = quarters(cf, "revenue")
    gp = gross_profit_quarters(cf)
    op = quarters(cf, "operating_income")
    cost = quarters(cf, "cost_of_revenue")
    book, _ = forward_book(cf)
    ocf, capex, sbc = quarters(cf, "operating_cash_flow"), dict(quarters(cf, "capex")), dict(quarters(cf, "stock_based_compensation"))
    fcf_sbc = [(e, v - capex.get(e, 0.0) - sbc.get(e, 0.0)) for e, v in ocf if e in capex]
    rev_ttm, fcf_ttm = dict(ttm_series(rev)), ttm_series(fcf_sbc)
    return {
        "revenue": rev,
        "revenue_yoy": yoy(rev),
        "gross_profit_yoy": yoy(gp),
        "gross_margin": ratio_series(gp, rev),
        "operating_margin": ratio_series(op, rev),
        "fcf_after_sbc_margin_ttm": [(e, v / rev_ttm[e]) for e, v in fcf_ttm if rev_ttm.get(e)],
        "forward_book_yoy": yoy(book),
        "dso_days": ratio_series(instants(cf, "accounts_receivable"), rev, QDAYS),
        "dio_days": ratio_series(instants(cf, "inventory"), cost, QDAYS),
    }


# ---------------------------------------------------------------------------
# Company signals
# ---------------------------------------------------------------------------

def _ttm_ratio(num, den, start=0):
    a, b = ttm(num, start), ttm(den, start)
    return a[1] / b[1] if a and b and b[1] else None


def company_signals(cf: CompanyFacts, business_model: Optional[str] = None) -> List[Signal]:
    """`business_model` (FAST's classification): the capex test is skipped for the models in
    signals.capex_test_skip_business_models, whose amortization is mostly acquired intangibles."""
    cfg = load()["signals"]
    recent, before = cfg["quarters_recent"], cfg["quarters_before"]
    s = series(cf)
    out: List[Signal] = []
    rev = s["revenue"]

    g = s["revenue_yoy"]
    if g:
        out.append(Signal("revenue_yoy", g[0][1], g[0][0], "crecimiento interanual de los ingresos del último trimestre"))
    if len(g) >= recent + before:
        a = _mean([v for _, v in g[:recent]]) - _mean([v for _, v in g[recent:recent + before]])
        out.append(Signal("revenue_yoy_acceleration", a, g[0][0],
                          f"media de los {recent} últimos trimestres menos la de los {before} anteriores"))
    gpy = s["gross_profit_yoy"]
    if gpy:
        out.append(Signal("gross_profit_yoy", gpy[0][1], gpy[0][0], "crecimiento interanual del beneficio bruto"))

    rev_ttm = ttm_series(rev)
    if len(rev_ttm) >= 5:
        prior = _year_before(rev_ttm, rev_ttm[0][0])
        if prior:
            out.append(Signal("revenue_ttm_yoy", rev_ttm[0][1] / prior - 1, rev_ttm[0][0], "ingresos de 12 meses frente a los de un año antes"))

    gp = gross_profit_quarters(cf)
    for name, num, label in (("gross_margin_vs_3y", gp, "margen bruto"),
                             ("operating_margin_vs_3y", quarters(cf, "operating_income"), "margen operativo")):
        now = _ttm_ratio(num, rev, 0)
        past = [x for x in (_ttm_ratio(num, rev, 4 * k) for k in (1, 2, 3)) if x is not None]
        if now is not None and past:
            out.append(Signal(name, now - _mean(past), rev[0][0] if rev else None,
                              f"{label} de 12 meses ({now:.1%}) menos su media de los {len(past)} años anteriores"))

    book, kind = forward_book(cf)
    rev_ttm_g = next((x.value for x in out if x.name == "revenue_ttm_yoy"), None)
    by = yoy(book)
    if by and rev_ttm_g is not None:
        out.append(Signal("forward_book_yoy", by[0][1], by[0][0], f"variación interanual de {kind}"))
        out.append(Signal("forward_book_vs_revenue", by[0][1] - rev_ttm_g, by[0][0],
                          f"crecimiento de {kind} menos el de los ingresos de 12 meses"))

    q_g = dict(g)
    gaps = []
    for concept, label in (("accounts_receivable", "cobros pendientes"), ("inventory", "inventario")):
        pts = instants(cf, concept)
        iy = yoy(pts)
        if iy and iy[0][0] in q_g:
            gaps.append((iy[0][1] - q_g[iy[0][0]], label, iy[0][0]))
    if gaps:
        worst = max(gaps)
        out.append(Signal("working_capital_vs_sales", worst[0], worst[2],
                          f"{worst[1]}: crecimiento interanual menos el de las ventas del trimestre"))
    for name, ser in (("dso_days", s["dso_days"]), ("dio_days", s["dio_days"])):
        if ser:
            prior = _year_before(ser, ser[0][0])
            out.append(Signal(name, ser[0][1], ser[0][0],
                              f"hace un año: {prior:.0f}" if prior is not None else ""))

    capex_da = _ttm_ratio(quarters(cf, "capex"), quarters(cf, "depreciation_and_amortization"))
    rnd = quarters(cf, "research_and_development")
    rnd_now, rnd_prior = _ttm_ratio(rnd, rev, 0), _ttm_ratio(rnd, rev, 4)
    count, parts = 0, []
    if capex_da is not None:
        skip = business_model in cfg["capex_test_skip_business_models"]
        out.append(Signal("capex_to_da", capex_da, rev[0][0] if rev else None, "capex / amortización, 12 meses"
                          + (f" (no cuenta: modelo {business_model})" if skip else "")))
        if capex_da < 1 and not skip:
            count, parts = count + 1, parts + ["capex por debajo de la amortización"]
    if rnd_now is not None and rnd_prior is not None:
        out.append(Signal("rnd_to_sales_change", rnd_now - rnd_prior, rnd[0][0], f"I+D sobre ventas: {rnd_prior:.1%} → {rnd_now:.1%}"))
        if rnd_now - rnd_prior < -0.005:
            count, parts = count + 1, parts + ["I+D sobre ventas en caída"]
    if capex_da is not None or rnd_now is not None:
        out.append(Signal("underinvestment_count", float(count), rev[0][0] if rev else None, "; ".join(parts) or "sin indicios"))
    sbc = _ttm_ratio(quarters(cf, "stock_based_compensation"), rev)
    if sbc is not None:
        out.append(Signal("sbc_to_sales", sbc, rev[0][0], "remuneración en acciones / ventas, 12 meses"))
    fm = s["fcf_after_sbc_margin_ttm"]
    if fm:
        out.append(Signal("fcf_after_sbc_margin_ttm", fm[0][1], fm[0][0], "(FCF − remuneración en acciones) / ingresos, 12 meses"))
    return out


# ---------------------------------------------------------------------------
# Industry (Fama-French 12 group of the strategy universe)
# ---------------------------------------------------------------------------

def industry_row(t: Dict[str, Any], cf: CompanyFacts) -> Dict[str, Any]:
    """What one company contributes to its industry (module level: runs in worker processes)."""
    rev = quarters(cf, "revenue")
    rt = ttm_series(rev, 6)
    out: Dict[str, Any] = {"revenue_ttm_yoy": None, "revenue_ttm": None, "revenue_ttm_prior": None,
                           "book": None, "book_prior": None, "inventory": None, "inventory_prior": None}
    if len(rt) >= 5:
        prior = _year_before(rt, rt[0][0])
        if prior and prior > 0:
            out.update(revenue_ttm_yoy=rt[0][1] / prior - 1, revenue_ttm=rt[0][1], revenue_ttm_prior=prior)
    for key, pts in (("book", forward_book(cf)[0]), ("inventory", instants(cf, "inventory"))):
        if pts:
            out[key] = pts[0][1]
            out[key + "_prior"] = _year_before(pts, pts[0][0])
    return out


def industry_signals(own: Dict[str, Any], peers: List[Dict[str, Any]], industry: str) -> List[Signal]:
    cfg = load()["signals"]
    out: List[Signal] = []
    growth = [p["revenue_ttm_yoy"] for p in peers if p["revenue_ttm_yoy"] is not None]
    if len(growth) >= cfg["industry_min_companies"] and own.get("revenue_ttm_yoy") is not None:
        med = statistics.median(growth)
        out.append(Signal("revenue_growth_vs_industry", own["revenue_ttm_yoy"] - med, None,
                          f"frente a la mediana de {industry} ({med:.1%}, {len(growth)} empresas)"))
    for key, label in (("book", "cartera (RPO o ingresos diferidos)"), ("inventory", "inventario")):
        both = [p for p in peers if p[key] and p[key + "_prior"] and p["revenue_ttm"] and p["revenue_ttm_prior"]]
        if len(both) >= cfg["industry_min_companies"]:
            now = sum(p[key] for p in both) / sum(p["revenue_ttm"] for p in both)
            then = sum(p[key + "_prior"] for p in both) / sum(p["revenue_ttm_prior"] for p in both)
            out.append(Signal(f"industry_{key}_to_revenue_change", now - then, None,
                              f"{label} / ingresos de {industry}: {then:.2f} → {now:.2f} ({len(both)} empresas)"))
    return out


# ---------------------------------------------------------------------------
# Documents and events
# ---------------------------------------------------------------------------

_DEPARTURE = re.compile(r"(resign|retire|step(ped|ping)? down|depart|terminat|separat|transition)", re.I)
_ROLE = re.compile(r"chief executive officer|chief financial officer|\bCEO\b|\bCFO\b", re.I)


def leadership_auditor(events: List[Dict[str, Any]]) -> Signal:
    """events: 8-K of the last year with items and text. Auditor changes (4.01) and CEO/CFO departures
    (5.02 whose text names the role and a departure) count 2 each; any other 5.02 adds 1 at most."""
    auditor = sum(1 for e in events if "4.01" in e["items"])
    out_502 = [e for e in events if "5.02" in e["items"]]
    top = [e for e in out_502 if any(_ROLE.search(s) and _DEPARTURE.search(s) for s in re.split(r"(?<=[.;])\s+", e["text"]))]
    other = len(out_502) - len(top)
    value = 2 * (auditor + len(top)) + min(1, other)
    parts = []
    if auditor:
        parts.append(f"{auditor} cambio(s) de auditor")
    if top:
        parts.append("salida o relevo de CEO/CFO: " + ", ".join(sorted(e["filed_at"] for e in top)))
    if other:
        parts.append(f"{other} otro(s) 8-K 5.02")
    return Signal("leadership_auditor_events", float(value), max((e["filed_at"] for e in events), default=None),
                  "; ".join(parts) or "sin cambios")


def text_change(share: Optional[float], name: str, filed: Optional[str]) -> Optional[Signal]:
    if share is None:
        return None
    return Signal(name, share, filed, "parte del texto nueva o cambiada frente al 10-K anterior")


# ---------------------------------------------------------------------------
# Checklist
# ---------------------------------------------------------------------------

def color(sig: Signal, test: Dict[str, Any]) -> str:
    v = sig.value
    if "red_below" in test:
        return "red" if v < test["red_below"] else "amber" if v < test["amber_below"] else "green"
    return "red" if v > test["red_above"] else "amber" if v > test["amber_above"] else "green"


def checklist(signals: List[Signal]) -> Tuple[List[Tuple[str, Optional[Signal]]], int]:
    """Colors the checklist signals in place; returns [(test, signal or None)] and the number of reds."""
    tests = load()["checklist"]["tests"]
    by = {s.name: s for s in signals}
    rows, reds = [], 0
    for test, spec in tests.items():
        s = by.get(spec["signal"])
        if s is not None and s.value is not None:
            s.color = color(s, spec)
            reds += s.color == "red"
        rows.append((test, s))
    return rows, reds
