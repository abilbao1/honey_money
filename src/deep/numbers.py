"""The numbers of an analysis (Python only): starting point, scenarios, projection year by year, EPS and
P/E, implied annual return, sensitivity, coherence of the DCF and the balance sheet in the bear case.

The LLM only proposes the growth of years 1-5 and the margin of year 5 of each scenario, with
citations; everything here is computed from them and from companyfacts.
"""
import sqlite3
import statistics
from typing import Any, Dict, List, Optional, Tuple

from src.db import upsert
from src.deep import capital, valuation as V
from src.deep.config import load
from src.deep.signals import Signal, quarters, ttm, _d
from src.financials.facts import CompanyFacts

NAMES = ("price", "bear", "base", "bull")


def _fcf_sbc(cf: CompanyFacts) -> List[Tuple[str, float]]:
    capex, sbc = dict(quarters(cf, "capex")), dict(quarters(cf, "stock_based_compensation"))
    return [(e, v - capex.get(e, 0.0) - sbc.get(e, 0.0)) for e, v in quarters(cf, "operating_cash_flow") if e in capex]


def history(cf: CompanyFacts, tax: float) -> Dict[str, Optional[float]]:
    """Last 3 years (12-month windows ending 0, 4 and 8 quarters ago): the gap between net margin and
    cash margin (its median, or the statistic in valuation.net_margin_gap_statistic), the mean reinvestment
    rate ((NOPAT − cash flow) / revenue) and the revenue gained per dollar reinvested."""
    rev, ni, oi, cash = quarters(cf, "revenue"), quarters(cf, "net_income"), quarters(cf, "operating_income"), _fcf_sbc(cf)
    v = load()["valuation"]
    years = v["net_margin_gap_years"]
    gaps, rates, reinvested = [], [], []
    for k in range(years):
        r, n, o, c = ttm(rev, 4 * k), ttm(ni, 4 * k), ttm(oi, 4 * k), ttm(cash, 4 * k)
        if not (r and c and r[1]):
            continue
        if n:
            gaps.append((n[1] - c[1]) / r[1])
        if o:
            rates.append((o[1] * (1 - tax) - c[1]) / r[1])
            reinvested.append(o[1] * (1 - tax) - c[1])
    now, then = ttm(rev, 0), ttm(rev, 4 * years)
    s2c = (now[1] - then[1]) / sum(reinvested) if now and then and len(reinvested) == years and sum(reinvested) > 0 else None
    stat = getattr(statistics, v["net_margin_gap_statistic"])
    full = lambda xs: len(xs) == years
    return {"net_margin_gap": stat(gaps) if full(gaps) else None,
            "reinvestment_rate": statistics.mean(rates) if full(rates) else None, "sales_to_capital": s2c}


def base(cf: CompanyFacts, price: float, shares: float, net_debt: float, one_offs: Dict[str, Any],
         share_change: Optional[float], tax: float) -> Tuple[V.Base, List[Signal]]:
    """Starting point and the signals of the starting margin (reported and without one-offs)."""
    rev, cash = ttm(quarters(cf, "revenue")), ttm(_fcf_sbc(cf))
    lo, hi = load()["valuation"]["share_change_bounds"]
    h = history(cf, tax)
    margin = cash[1] / rev[1]
    sigs = []
    if one_offs["items"]:
        margin += one_offs["after_tax"] / rev[1]
        sigs.append(Signal("fcf_after_sbc_margin_adjusted", margin, rev[0],
                           f"margen de partida sin extraordinarios: {cash[1] / rev[1]:.1%} {one_offs['after_tax'] / 1e6:+,.0f} M$ "
                           f"después de impuestos ({one_offs['tax_rate']:.0%}) de " + "; ".join(
                               f"{i['concept']} {i['amount'] / 1e6:+,.0f} M$ ({i['months']} meses a {i['end']})" for i in one_offs["items"])))
    b = V.Base(revenue=rev[1], margin=margin, net_debt=net_debt, shares=shares, price=price, as_of=rev[0],
               net_margin_gap=h["net_margin_gap"], share_change=min(hi, max(lo, share_change or 0.0)),
               reinvestment_rate=h["reinvestment_rate"], sales_to_capital=h["sales_to_capital"])
    return b, sigs


def scenarios(the: Dict[str, Any], anti: Optional[Dict[str, Any]], b: V.Base, pol: V.Policy) -> Dict[str, Dict[str, Any]]:
    """{name: {revenue_growth, fcf_margin, ...}} with the bear adjusted by the antithesis (the more
    prudent of the two) and «what the price discounts» first."""
    v = load()["valuation"]
    sc = {k: dict(the["scenarios"][k]) for k in ("bear", "base", "bull")}
    adj = (anti or {}).get("bear_adjustment") or {}
    for k in ("revenue_growth", "fcf_margin"):
        if adj.get(k) is not None and float(adj[k]) < float(sc["bear"][k]):
            sc["bear"][k] = float(adj[k])
            sc["bear"]["adjusted_by_antithesis"] = True
            sc["bear"]["evidence"], sc["bear"]["narrative"] = adj.get("evidence") or sc["bear"].get("evidence"), adj.get("why") or ""
    implied = V.reverse_dcf(b, pol, *v["reverse_dcf_growth_bounds"])
    if implied is not None:
        sc = {"price": {"revenue_growth": implied, "fcf_margin": b.margin, "narrative": "DCF inverso con el margen de partida",
                        "evidence": ["S:reverse_dcf_growth"]}, **sc}
    return sc


def compute(sc: Dict[str, Dict[str, Any]], b: V.Base, pol: V.Policy) -> Dict[str, Any]:
    """Everything the report shows about the scenarios."""
    v = load()["valuation"]
    probs = v["scenario_probabilities"]
    step = v["range_discount_rate_step"]
    out: Dict[str, Any] = {"scenarios": {}, "policy": {"discount_rate": pol.discount_rate, "terminal_growth": pol.terminal_growth}}
    for name, s in sc.items():
        g, m = float(s["revenue_growth"]), float(s["fcf_margin"])
        rows = V.project(b, g, m, pol)
        rng = V.scenario_range(b, g, m, pol, step)
        eps1 = rows[0].get("eps")
        x = {"revenue_growth": g, "fcf_margin": m, "probability": probs.get(name), "range": rng, "rows": rows,
             "implied_return": V.implied_return(b, {name: (g, m)}, pol),
             "pe_today": b.price / eps1 if eps1 and eps1 > 0 else None,
             "pe_justified": rng["mid"] / eps1 if eps1 and eps1 > 0 else None,
             "sales_to_capital": V.implied_sales_to_capital(b, g, m, pol)}
        out["scenarios"][name] = x
    three = {k: (sc[k]["revenue_growth"], sc[k]["fcf_margin"]) for k in ("bear", "base", "bull")}
    out["weighted_return"] = V.implied_return(b, three, pol, probs)
    out["reverse_by_rate"] = V.reverse_dcf_by_rate(b, pol, step, *v["reverse_dcf_growth_bounds"])
    base_s = out["scenarios"]["base"]
    out["sensitivity"] = V.sensitivity(b, base_s["revenue_growth"], base_s["fcf_margin"], pol, v["sensitivity_steps"])
    out["coherence"] = coherence(b, out["scenarios"])
    out["comparison"] = V.comparison({k: out["scenarios"][k]["range"]["mid"] for k in ("bear", "base", "bull")}, b.price, probs)
    return out


def coherence(b: V.Base, scen: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Revenue gained per dollar reinvested in each scenario against the company's own history. Only
    measurable when the company reinvests at least valuation.coherence.min_reinvestment_rate of its
    revenue; otherwise the per-scenario figures mean nothing and are dropped."""
    coh = load()["valuation"]["coherence"]
    hist, rate = b.sales_to_capital, b.reinvestment_rate
    measurable = hist is not None and rate is not None and rate >= coh["min_reinvestment_rate"]
    out = {"measurable": measurable, "historical_sales_to_capital": hist if measurable else None, "reinvestment_rate": rate,
           "min_reinvestment_rate": coh["min_reinvestment_rate"], "limit_ratio": coh["max_sales_to_capital_ratio"], "warnings": []}
    for k in ("bear", "base", "bull"):
        if not measurable:
            scen[k]["sales_to_capital"] = None
        elif scen[k]["sales_to_capital"] and scen[k]["sales_to_capital"] > hist * coh["max_sales_to_capital_ratio"]:
            out["warnings"].append(k)
    return out


def guidance_contrast(res: Dict[str, Any], checks: List[Dict[str, Any]], b: V.Base, cal_end) -> Optional[Dict[str, Any]]:
    """EPS of year 1 of each scenario against the latest GAAP EPS guidance for a fiscal year that ends
    in the next 12 months (the projection year and the fiscal year need not coincide: both dates shown)."""
    future = [g for g in checks if g["metric"] == "eps_gaap" and g["fiscal_quarter"] == 0 and g["end"] > (b.as_of or "")]
    if not future:
        return None
    g = min(future, key=lambda g: g["end"])
    return {"guidance": g, "year1_end": res["scenarios"]["base"]["rows"][0]["period_end"],
            "eps": {k: res["scenarios"][k]["rows"][0].get("eps") for k in ("bear", "base", "bull")}}


def store(conn: sqlite3.Connection, aid: int, sc: Dict[str, Dict[str, Any]], res: Dict[str, Any], pol: V.Policy) -> None:
    probs = load()["valuation"]["scenario_probabilities"]
    for name, x in res["scenarios"].items():
        s = sc[name]
        upsert(conn, "scenario", {"analysis_id": aid, "name": name, "probability": probs.get(name),
                                  "probability_basis": "fija por política (config/deep.json)" if name in probs else "DCF inverso",
                                  "value_low": x["range"]["low"], "value_mid": x["range"]["mid"], "value_high": x["range"]["high"],
                                  "implied_return": x["implied_return"]}, ["analysis_id", "name"])
        for var, years in (("revenue_growth", (1, pol.explicit_years)), ("fcf_margin", (pol.explicit_years, pol.explicit_years))):
            upsert(conn, "assumption", {"analysis_id": aid, "scenario": name, "variable": var, "year_from": years[0],
                                        "year_to": years[1], "value": x[var], "rationale": s.get("narrative", ""),
                                        "evidence": s.get("evidence", [])}, ["analysis_id", "scenario", "variable"])
        for r in x["rows"]:
            upsert(conn, "projection", {"analysis_id": aid, "scenario": name, "year": r["year"], "period_end": r["period_end"],
                                        "growth": r["growth"], "revenue": r["revenue"], "fcf_margin": r["margin"],
                                        "cash_flow": r["cash_flow"], "net_margin": r.get("net_margin"), "net_income": r.get("net_income"),
                                        "shares": r.get("shares"), "eps": r.get("eps")}, ["analysis_id", "scenario", "year"])
    conn.commit()


def bear_balance(cik: str, cf: CompanyFacts, cutoff: str, res: Dict[str, Any], years: int, online: bool = False) -> Dict[str, Any]:
    mat = capital.maturities(cik, cf, cutoff, online=online)
    return capital.bear_balance(mat, res["scenarios"]["bear"]["rows"][:years])
