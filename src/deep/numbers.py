"""The numbers of an analysis (Python only): starting point, scenarios, projection year by year, EPS and
P/E, implied annual return, margin of safety, sensitivity, coherence of the DCF and the balance sheet
in the bear case.

The LLM only proposes (year1_growth, half_life_years, fcf_margin) of each scenario (or legacy
revenue_growth, fcf_margin), with citations; everything here is computed from them and from companyfacts.
"""
from dataclasses import replace
import sqlite3
import statistics
from typing import Any, Dict, List, Optional, Tuple

from src.db import upsert
from src.deep import capital, valuation as V
from src.deep.config import load
from src.deep.signals import Signal, quarters, ttm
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


def scenario_terminal_growth(s: Dict[str, Any], pol: V.Policy,
                             terminal_regimes: Optional[Dict[str, Dict[str, Any]]] = None) -> float:
    """Resolves a scenario's terminal growth from `terminal_regime`, explicit `terminal_growth`, or policy default."""
    reg = s.get("terminal_regime")
    if reg and terminal_regimes and reg in terminal_regimes:
        return float(terminal_regimes[reg]["rate"])
    if s.get("terminal_growth") is not None:
        return float(s["terminal_growth"])
    return pol.terminal_growth


def scenario_params(s: Dict[str, Any]) -> Tuple[float, float, Optional[float]]:
    """(growth_input, fcf_margin, half_life_years_or_None) for either Round 7 or legacy scenario dicts."""
    m = float(s["fcf_margin"])
    if s.get("year1_growth") is not None and s.get("half_life_years") is not None:
        return float(s["year1_growth"]), m, float(s["half_life_years"])
    return float(s["revenue_growth"]), m, None


def scenarios(the: Dict[str, Any], anti: Optional[Dict[str, Any]], b: V.Base, pol: V.Policy,
              run_rate_growth: Optional[float] = None,
              terminal_regimes: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Dict[str, Any]]:
    """{name: {...}} with the bear adjusted by the antithesis (the more prudent of the two)
    and «what the price discounts» first."""
    v = load()["valuation"]
    sc = {k: dict(the["scenarios"][k]) for k in ("bear", "base", "bull")}
    adj = (anti or {}).get("bear_adjustment") or {}
    bear = sc["bear"]
    cur_g, cur_m, cur_hl = scenario_params(bear)
    cur_tg = scenario_terminal_growth(bear, pol, terminal_regimes)
    cand_g = float(adj["year1_growth"]) if adj.get("year1_growth") is not None else (
        float(adj["revenue_growth"]) if adj.get("revenue_growth") is not None and cur_hl is None else cur_g
    )
    cand_hl = float(adj["half_life_years"]) if adj.get("half_life_years") is not None and cur_hl is not None else cur_hl
    cand_m = float(adj["fcf_margin"]) if adj.get("fcf_margin") is not None else cur_m
    cand_reg = adj.get("terminal_regime") if (adj.get("terminal_regime") and terminal_regimes and adj["terminal_regime"] in terminal_regimes) else bear.get("terminal_regime")
    cand_tg = float(terminal_regimes[cand_reg]["rate"]) if (cand_reg and terminal_regimes and cand_reg in terminal_regimes) else cur_tg
    changed = (cand_g != cur_g) or (cand_hl != cur_hl) or (cand_m != cur_m) or (cand_tg != cur_tg)
    if changed and V.value_per_share(b, cand_g, cand_m, replace(pol, terminal_growth=cand_tg), half_life=cand_hl) < V.value_per_share(b, cur_g, cur_m, replace(pol, terminal_growth=cur_tg), half_life=cur_hl):
        if cur_hl is not None:
            bear["year1_growth"] = cand_g
            bear["half_life_years"] = cand_hl
        else:
            bear["revenue_growth"] = cand_g
        bear["fcf_margin"] = cand_m
        if cand_reg is not None:
            bear["terminal_regime"] = cand_reg
            bear["terminal_growth"] = cand_tg
        bear["adjusted_by_antithesis"] = True
        bear["evidence"] = adj.get("evidence") or bear.get("evidence")
        bear["narrative"] = adj.get("why") or bear.get("narrative", "")
    if run_rate_growth is not None:
        rev_info = V.reverse_dcf_half_life(
            b, pol, run_rate_growth,
            tuple(v["half_life_bounds"]), tuple(v["reverse_dcf_growth_bounds"]), v["default_half_life"],
        )
        if rev_info["mode"] != "unsolvable":
            sc = {"price": {"year1_growth": rev_info["year1_growth"], "half_life_years": rev_info["half_life_years"],
                            "revenue_growth": rev_info["cagr_5y"], "fcf_margin": b.margin,
                            "reverse_mode": rev_info["mode"],
                            "narrative": "DCF inverso desde el ritmo actual con el margen de partida",
                            "evidence": ["S:reverse_dcf_growth"]}, **sc}
    else:
        implied = V.reverse_dcf(b, pol, *v["reverse_dcf_growth_bounds"])
        if implied is not None:
            sc = {"price": {"revenue_growth": implied, "fcf_margin": b.margin, "narrative": "DCF inverso con el margen de partida",
                            "evidence": ["S:reverse_dcf_growth"]}, **sc}
    return sc


def apply_smell_test(sc: Dict[str, Dict[str, Any]], smell: Optional[Dict[str, Any]],
                     terminal_regimes: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Dict[str, Any]]:
    """Applies one-shot smell-test adjustments (if `keep` is False) to a copy of `sc`."""
    if not smell or smell.get("keep", True):
        return sc
    out = {k: dict(v) for k, v in sc.items()}
    adjs = smell.get("adjustments") or {}
    for k in ("bear", "base", "bull"):
        a = adjs.get(k) or {}
        if not isinstance(a, dict):
            continue
        changed = False
        for field in ("year1_growth", "half_life_years", "revenue_growth", "fcf_margin"):
            if a.get(field) is not None and (field in out[k] or field in ("year1_growth", "half_life_years", "fcf_margin")):
                out[k][field] = float(a[field])
                changed = True
        if a.get("terminal_regime") and terminal_regimes and a["terminal_regime"] in terminal_regimes:
            out[k]["terminal_regime"] = a["terminal_regime"]
            out[k]["terminal_growth"] = float(terminal_regimes[a["terminal_regime"]]["rate"])
            changed = True
        if changed:
            out[k]["adjusted_by_smell_test"] = True
            if a.get("why"):
                out[k]["smell_test_why"] = a["why"]
            if a.get("evidence"):
                out[k]["evidence"] = list(dict.fromkeys(list(out[k].get("evidence") or []) + list(a["evidence"])))
    return out


def compute(sc: Dict[str, Dict[str, Any]], b: V.Base, pol: V.Policy,
            ngv_per_share: Optional[float] = None, run_rate_growth: Optional[float] = None,
            terminal_regimes: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Everything the report shows about the scenarios."""
    v = load()["valuation"]
    probs = v["scenario_probabilities"]
    step = v["range_discount_rate_step"]
    out: Dict[str, Any] = {"scenarios": {}, "policy": {"discount_rate": pol.discount_rate, "terminal_growth": pol.terminal_growth}}
    for name, s in sc.items():
        g_in, m, hl = scenario_params(s)
        tg = scenario_terminal_growth(s, pol, terminal_regimes) if name != "price" else pol.terminal_growth
        p_s = replace(pol, terminal_growth=tg)
        rows = V.project(b, g_in, m, p_s, half_life=hl)
        c5 = V.cagr_5y(rows, b.revenue, p_s.explicit_years) if hl is not None else g_in
        c25 = V.cagr_years_2_to_5(rows, p_s.explicit_years)
        g5 = rows[p_s.explicit_years - 1]["growth"] if len(rows) >= p_s.explicit_years else g_in
        rng = V.scenario_range(b, g_in, m, p_s, step, half_life=hl)
        eps1 = rows[0].get("eps")
        spec = (g_in, m, hl, tg)
        x = {
            "revenue_growth": c5, "year1_growth": rows[0]["growth"], "half_life_years": hl,
            "year5_growth": g5, "year2_5_cagr": c25, "fcf_margin": m,
            "terminal_growth": tg, "terminal_regime": s.get("terminal_regime"),
            "probability": probs.get(name), "range": rng, "rows": rows,
            "implied_return": V.implied_return(b, {name: spec}, p_s),
            "pe_today": b.price / eps1 if eps1 and eps1 > 0 else None,
            "pe_justified": rng["mid"] / eps1 if eps1 and eps1 > 0 else None,
            "sales_to_capital": V.implied_sales_to_capital(b, g_in, m, p_s, half_life=hl),
            "reverse_mode": s.get("reverse_mode"),
        }
        out["scenarios"][name] = x
    three = {}
    for k in ("bear", "base", "bull"):
        g_in, m, hl = scenario_params(sc[k])
        tg = scenario_terminal_growth(sc[k], pol, terminal_regimes)
        three[k] = (g_in, m, hl, tg)
    out["weighted_return"] = V.implied_return(b, three, pol, probs)
    if run_rate_growth is not None:
        by_hl = V.reverse_dcf_half_life_by_rate(
            b, pol, step, run_rate_growth,
            tuple(v["half_life_bounds"]), tuple(v["reverse_dcf_growth_bounds"]), v["default_half_life"],
        )
        out["reverse_dcf"] = {
            "run_rate_growth": run_rate_growth,
            "at_policy": by_hl[pol.discount_rate],
            "by_rate": {str(r): info for r, info in by_hl.items()},
        }
        out["reverse_by_rate"] = {r: info["cagr_5y"] for r, info in by_hl.items()}
    else:
        out["reverse_by_rate"] = V.reverse_dcf_by_rate(b, pol, step, *v["reverse_dcf_growth_bounds"])
    base_g, base_m, base_hl = scenario_params(sc["base"])
    base_tg = scenario_terminal_growth(sc["base"], pol, terminal_regimes)
    out["sensitivity"] = V.sensitivity(b, base_g, base_m, replace(pol, terminal_growth=base_tg), v["sensitivity_steps"], half_life=base_hl)
    out["coherence"] = coherence(b, out["scenarios"])
    comp = V.comparison({k: out["scenarios"][k]["range"]["mid"] for k in ("bear", "base", "bull")}, b.price, probs)
    out["comparison"] = comp
    out["margin_of_safety"] = {
        "no_growth": V.margin_of_safety(ngv_per_share, b.price),
        "bear": V.margin_of_safety(out["scenarios"]["bear"]["range"]["mid"], b.price),
        "base": V.margin_of_safety(out["scenarios"]["base"]["range"]["mid"], b.price),
        "weighted": V.margin_of_safety(comp["weighted_value"], b.price),
    }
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
        assums = [("revenue_growth", (1, pol.explicit_years), x["revenue_growth"]),
                  ("fcf_margin", (pol.explicit_years, pol.explicit_years), x["fcf_margin"])]
        if x.get("half_life_years") is not None:
            assums += [("year1_growth", (1, 1), x["year1_growth"]),
                       ("half_life_years", (1, pol.explicit_years), x["half_life_years"])]
        if x.get("terminal_growth") is not None and abs(x["terminal_growth"] - pol.terminal_growth) > 1e-9:
            assums.append(("terminal_growth", (pol.explicit_years + pol.fade_years, pol.explicit_years + pol.fade_years), x["terminal_growth"]))
        for var, years, val in assums:
            upsert(conn, "assumption", {"analysis_id": aid, "scenario": name, "variable": var, "year_from": years[0],
                                        "year_to": years[1], "value": val, "rationale": s.get("narrative", ""),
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
