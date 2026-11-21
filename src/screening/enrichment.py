"""Enriched candidates: the filter's survivors with descriptive fields (ratios, trends, reverse DCF).

Every number comes from the catalog of metrics (src/financials); nothing here is read from the SEC.
The descriptive parameters live in config/enrichment.json.
"""
import dataclasses
import datetime
import json
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional

from src.financials.catalog import Company
from src.financials.metrics import capitalization, fcf_ttm_value, gross_profit_ttm_value, operating_income_ttm_value
from src.screening.models import ScreeningResult


@dataclass
class EnrichedCandidate:
    ticker: str
    company_name: str
    cik: str
    strategy_id: str = ""
    strategy_version: str = ""
    data_cutoff: str = ""
    sector: str = ""
    industry: str = ""
    exchange: str = ""
    quality_score: float = 0.0
    valuation_score: float = 0.0
    reasons_failed: str = ""
    data_warnings: str = ""
    sic: Optional[str] = None
    sic_description: Optional[str] = None
    primary_exchange: Optional[str] = None
    entity_type: Optional[str] = None
    revenue_ttm: Optional[float] = None
    revenue_ttm_status: str = "INSUFFICIENT_DATA"
    revenue_latest_annual: Optional[float] = None
    revenue_latest_annual_status: str = "INSUFFICIENT_DATA"
    operating_income_ttm: Optional[float] = None
    operating_income_ttm_status: str = "INSUFFICIENT_DATA"
    operating_income_latest_annual: Optional[float] = None
    operating_income_latest_annual_status: str = "INSUFFICIENT_DATA"
    revenue_growth_yoy: Optional[float] = None
    current_price: Optional[float] = None
    market_cap: Optional[float] = None
    market_cap_internal: Optional[float] = None
    enterprise_value_internal: Optional[float] = None
    market_cap_reconciliation_status: str = "NOT_POINT_IN_TIME_VERIFIED"
    issuer_total_shares: Optional[float] = None
    issuer_market_cap: Optional[float] = None
    classes_included: str = "[]"
    revenue_cagr_3y: Optional[float] = None
    revenue_per_share_cagr_3y: Optional[float] = None
    fcf_per_share_cagr_3y: Optional[float] = None
    diluted_shares_cagr_3y: Optional[float] = None
    gross_margin: Optional[float] = None
    operating_margin: Optional[float] = None
    fcf_margin: Optional[float] = None
    roic: Optional[float] = None
    net_debt_to_fcf: Optional[float] = None
    sbc_as_pct_revenue: Optional[float] = None
    trailing_pe_sec: Optional[float] = None
    price_to_fcf_sec: Optional[float] = None
    fcf_yield_sec: Optional[float] = None
    ev_to_sales_sec: Optional[float] = None
    ev_to_ebitda_sec: Optional[float] = None
    financial_flag_count: int = 0
    accounting_flag_count: int = 0
    valuation_data_coverage: float = 0.0
    quantitative_baseline: Dict[str, Any] = field(default_factory=dict)
    validation_issues: list = field(default_factory=list)
    validation_error_count: int = 0
    validation_warning_count: int = 0
    is_valid_for_analysis: bool = True
    enrichment_status: Optional[str] = None
    stage1_enrichment_status: str = "SUCCESS"
    distress_status: Optional[str] = None     # CLEAR / NO_EVIDENCE (blocked companies are not enriched)


def safe_div(a, b):
    if a is None or not b:
        return None
    return a / b


def cagr(start_val, end_val, years):
    if not start_val or not end_val or start_val <= 0 or end_val <= 0 or years <= 0:
        return None
    return (end_val / start_val) ** (1 / years) - 1.0


@lru_cache(maxsize=1)
def _enrichment_config() -> dict:
    path = Path(__file__).resolve().parents[2] / "config" / "enrichment.json"
    return json.loads(path.read_text(encoding="utf-8"))


def calc_trend_stability(values: list) -> Dict[str, Any]:
    """Level, slope and volatility of a series ordered chronologically (T-4 ... T0)."""
    valid = [v for v in values if v is not None]
    if len(valid) < 3:
        return {"current_level": values[-1] if values else None, "status": "INSUFFICIENT_HISTORY"}
    n = len(valid)
    x_mean, y_mean = (n - 1) / 2, sum(valid) / n
    den = sum((i - x_mean) ** 2 for i in range(n))
    slope = sum((i - x_mean) * (y - y_mean) for i, y in enumerate(valid)) / den if den else 0
    vol = math.sqrt(sum((y - y_mean) ** 2 for y in valid) / (n - 1))
    last3 = valid[-3:]
    vol3 = math.sqrt(sum((y - sum(last3) / 3) ** 2 for y in last3) / 2)
    tr = _enrichment_config()["trend"]
    status = "STABLE"
    if slope > tr["improving_min_slope"]:
        status = "IMPROVING"
    if slope < tr["declining_max_slope"]:
        status = "DECLINING"
    if vol3 > abs(y_mean) * tr["volatile_min_relative_volatility"]:
        status = "VOLATILE"
    return {"current_level": valid[-1], "average_3y": sum(last3) / 3, "average_5y": y_mean if n >= 5 else None,
            "change_3y": valid[-1] - valid[-3], "trend_slope": slope, "volatility_3y": vol3,
            "volatility_5y": vol if n >= 5 else None, "trend_status": status}


def _dcf_value(rev_t0, growth, fcf_margin, wacc, terminal_growth, years) -> float:
    pv, rev = 0.0, rev_t0
    for y in range(1, years + 1):
        rev *= 1 + growth
        pv += rev * fcf_margin / (1 + wacc) ** y
    return pv + rev * fcf_margin * (1 + terminal_growth) / (wacc - terminal_growth) / (1 + wacc) ** years


def solve_reverse_dcf(ev, rev_t0, fcf_margin, wacc, terminal_growth, years):
    """Revenue growth implied by the enterprise value (bisection)."""
    if not ev or ev <= 0 or not rev_t0 or rev_t0 <= 0 or not fcf_margin or fcf_margin <= 0 or wacc is None or wacc <= terminal_growth:
        return None
    low, high = -0.5, 1.5
    for _ in range(50):
        mid = (low + high) / 2.0
        if _dcf_value(rev_t0, mid, fcf_margin, wacc, terminal_growth, years) > ev:
            high = mid
        else:
            low = mid
    return (low + high) / 2.0


def calculate_downside_shock(implied_cagr, rev_t0, fcf_margin, wacc, ev, net_debt, shares_out, terminal_growth, years, growth_shock):
    """Change of the value per share if growth is `growth_shock` below the implied growth."""
    if implied_cagr is None or not ev or ev <= 0 or wacc is None or wacc <= terminal_growth:
        return None
    shocked_ev = _dcf_value(rev_t0, implied_cagr - growth_shock, fcf_margin, wacc, terminal_growth, years)
    if shares_out and shares_out > 0:
        price, shocked = (ev - net_debt) / shares_out, (shocked_ev - net_debt) / shares_out
        return shocked / price - 1.0 if price > 0 else None
    return shocked_ev / ev - 1.0


def _trajectory(v0, v3) -> str:
    if v0 is None or v3 is None or v0 == 0 or v3 == 0:
        return "ZERO_OR_UNDETERMINED"
    return f"{'NEGATIVE' if v3 < 0 else 'POSITIVE'}_TO_{'NEGATIVE' if v0 < 0 else 'POSITIVE'}"


def _sector_type(sic: str, revenue_ttm: Optional[float]) -> Dict[str, Any]:
    from src.screening.strategy_loader import sector_profiles

    prof = sector_profiles()
    flags = {
        "is_bank": sic.startswith(tuple(prof["BANK"]["sic_prefixes"])),
        "is_insurance": sic.startswith(tuple(prof["INSURANCE"]["sic_prefixes"])),
        "is_cyclical": sic.startswith(tuple(prof["CYCLICAL"]["sic_prefixes"])),
        "is_biotech": sic in prof["BIOTECH"]["sic_codes"] and bool(revenue_ttm and revenue_ttm < prof["BIOTECH"]["max_revenue_ttm_usd"]),
    }
    kind = next((k for k, f in (("BANK", "is_bank"), ("INSURANCE", "is_insurance"), ("CYCLICAL", "is_cyclical"),
                                ("BIOTECH", "is_biotech")) if flags[f]), "STANDARD")
    return {"sector_type": kind, **flags}


def enrich_candidate(res: ScreeningResult, c: Company, sub_data: Optional[dict] = None, strategy_id: str = "",
                     strategy_version: str = "", data_cutoff: str = "") -> EnrichedCandidate:
    sub_data = sub_data or {}
    m = res.metrics
    v = c.value
    e = EnrichedCandidate(
        ticker=res.candidate.ticker, company_name=res.candidate.company_name, cik=res.candidate.cik,
        strategy_id=strategy_id, strategy_version=strategy_version, data_cutoff=data_cutoff,
        exchange=res.candidate.exchange or "", quality_score=res.quality_score, valuation_score=res.valuation_score,
        reasons_failed="|".join(getattr(r, "name", str(r)) for r in res.reasons_failed),
        data_warnings="|".join(res.data_warnings),
        sic=sub_data.get("sic"), sic_description=sub_data.get("sic_description"),
        primary_exchange=sub_data.get("primary_exchange"), entity_type=sub_data.get("entity_type"),
    )
    sector = _sector_type(str(e.sic or ""), m.revenue_ttm)

    e.revenue_ttm, e.revenue_ttm_status = m.revenue_ttm, m.revenue_ttm_status
    e.revenue_latest_annual, e.revenue_latest_annual_status = m.revenue_latest_annual, m.revenue_latest_annual_status
    e.operating_income_ttm, e.operating_income_ttm_status = m.operating_income_ttm, m.operating_income_ttm_status
    e.operating_income_latest_annual = m.operating_income_latest_annual
    e.operating_income_latest_annual_status = m.operating_income_latest_annual_status
    e.revenue_growth_yoy = m.revenue_growth_ttm_yoy

    rev_t0, fcf_t0 = m.revenue_ttm, m.ttm_fcf
    fcf_t3 = fcf_ttm_value(c, 3).value
    ebit_t0, ebit_t3 = m.operating_income_ttm, operating_income_ttm_value(c, years_back=3).value
    cfo_t0 = v("operating_cash_flow_ttm")
    e.revenue_cagr_3y = m.revenue_cagr_3y
    e.revenue_per_share_cagr_3y = m.revenue_per_share_cagr_3y
    e.fcf_per_share_cagr_3y = m.fcf_share_cagr_3y
    shares_t3 = c.ttm("shares_diluted_weighted_avg", years_back=3, average=True).value
    e.diluted_shares_cagr_3y = cagr(shares_t3, m.diluted_shares_ttm, 3)
    e.gross_margin = v("gross_margin_ttm")
    e.operating_margin = v("operating_margin_ttm")
    e.fcf_margin = m.fcf_margin
    e.roic = m.roic
    net_debt = v("net_debt")
    e.net_debt_to_fcf = safe_div(net_debt, fcf_t0) if (net_debt is not None and net_debt > 0 and fcf_t0 and fcf_t0 > 0) else None
    e.sbc_as_pct_revenue = v("sbc_to_revenue_ttm")

    cap = capitalization(c)
    e.current_price = m.price or None
    e.market_cap = m.market_cap or None
    e.market_cap_reconciliation_status = cap["market_cap_reconciliation_status"]
    e.issuer_total_shares = cap["issuer_total_shares"]
    e.issuer_market_cap = cap["issuer_market_cap"]
    e.classes_included = json.dumps(cap["classes_included"])
    cross_currency = m.reporting_currency != m.price_currency
    if e.market_cap and not cross_currency:
        e.market_cap_internal = e.market_cap
        e.enterprise_value_internal = v("enterprise_value")
        e.trailing_pe_sec = safe_div(e.market_cap_internal, m.ttm_net_income)
        e.price_to_fcf_sec = safe_div(e.market_cap_internal, fcf_t0)
        e.fcf_yield_sec = safe_div(fcf_t0, e.market_cap_internal)
        e.ev_to_sales_sec = safe_div(e.enterprise_value_internal, rev_t0)
        e.ev_to_ebitda_sec = safe_div(e.enterprise_value_internal, m.ebitda_ttm)
    elif cross_currency:
        e.data_warnings = "|".join(w for w in (e.data_warnings, "CROSS_CURRENCY_UNCONVERTED_VALUATION_OMITTED") if w)

    # Margins of the last five TTM windows (T-4 ... T0)
    m_gm, m_om, m_fm = [], [], []
    for years in (4, 3, 2, 1, 0):
        r = c.ttm("revenue", years_back=years).value
        if r and r > 0:
            gp = gross_profit_ttm_value(c, years).value
            oi = operating_income_ttm_value(c, years_back=years).value
            fc = fcf_ttm_value(c, years).value
            m_gm.append(gp / r if gp is not None else None)
            m_om.append(oi / r if oi is not None else None)
            m_fm.append(fc / r if fc is not None else None)

    implied_cagr = shock = None
    shares_out = m.issuer_total_shares or m.diluted_shares_ttm
    if e.enterprise_value_internal and rev_t0 and m.fcf_margin and m.fcf_margin > 0 and m.wacc:
        rd = _enrichment_config()["reverse_dcf"]
        implied_cagr = solve_reverse_dcf(e.enterprise_value_internal, rev_t0, m.fcf_margin, m.wacc, rd["terminal_growth"], rd["years"])
        if net_debt is not None and shares_out:
            shock = calculate_downside_shock(implied_cagr, rev_t0, m.fcf_margin, m.wacc, e.enterprise_value_internal,
                                             net_debt, shares_out, rd["terminal_growth"], rd["years"], rd["downside_growth_shock"])

    arch_cfg = _enrichment_config()["archetypes"]
    arch = "HIGH_GROWTH" if (e.revenue_cagr_3y and e.revenue_cagr_3y > arch_cfg["high_growth_min_revenue_cagr_3y"]) else "MATURE_COMPOUNDER"
    if fcf_t0 is not None and fcf_t0 < 0:
        arch = "UNPROFITABLE_GROWTH" if (e.revenue_cagr_3y and e.revenue_cagr_3y > arch_cfg["unprofitable_growth_min_revenue_cagr_3y"]) else "TURNAROUND"

    def margin_block(values, fallback):
        t = calc_trend_stability(values)
        return {"current": t.get("current_level") if t.get("current_level") is not None else fallback,
                "trend": "IMPROVING" if t.get("trend_slope", 0) > 0 else "DETERIORATING",
                "stability": t.get("trend_status", "UNKNOWN")}

    debt = c.get("total_financial_debt")
    cash = m.cash_and_equivalents
    divs, buybacks, acq = v("dividends_paid_ttm"), v("share_repurchases_ttm"), c.ttm("acquisitions_net_of_cash").value
    acq = abs(acq) if acq is not None else None
    per_fcf = lambda x: safe_div(x, fcf_t0) if (x is not None and fcf_t0 and fcf_t0 > 0) else None
    e.quantitative_baseline = {
        "metadata": {"strategy_id": strategy_id, "strategy_version": strategy_version, "data_cutoff": data_cutoff,
                     "economic_archetype": arch,
                     "market_data_retrieval_datetime": datetime.datetime.now(datetime.timezone.utc).isoformat()},
        "sector_classification": {"sic": e.sic, "sic_description": e.sic_description, **sector,
                                  "screening_mode": sector["sector_type"]},
        "business_metrics": {
            "revenue": rev_t0, "revenue_ttm": e.revenue_ttm, "revenue_ttm_status": e.revenue_ttm_status,
            "revenue_latest_annual": e.revenue_latest_annual, "revenue_latest_annual_status": e.revenue_latest_annual_status,
            "revenue_cagr_3y": e.revenue_cagr_3y, "fcf": fcf_t0, "cfo": cfo_t0, "ebitda": m.ebitda_ttm,
            "net_income": m.ttm_net_income, "invested_capital": m.invested_capital, "gross_profit": m.gross_profit_ttm,
            "operating_income": ebit_t0, "operating_income_ttm": e.operating_income_ttm,
            "operating_income_ttm_status": e.operating_income_ttm_status,
            "operating_income_latest_annual": e.operating_income_latest_annual,
            "operating_income_latest_annual_status": e.operating_income_latest_annual_status,
            "sbc": m.stock_based_compensation_ttm},
        "growth_and_per_share": {
            "diluted_shares_cagr_3y": e.diluted_shares_cagr_3y, "revenue_per_share_cagr_3y": e.revenue_per_share_cagr_3y,
            "fcf_per_share_cagr_3y": e.fcf_per_share_cagr_3y,
            "per_share_growth_status": "OUTPERFORMING" if (e.revenue_per_share_cagr_3y and e.revenue_cagr_3y and e.revenue_per_share_cagr_3y > e.revenue_cagr_3y)
            else ("DILUTED" if (e.revenue_per_share_cagr_3y and e.revenue_cagr_3y and e.revenue_per_share_cagr_3y < e.revenue_cagr_3y) else "UNCLEAR")},
        "cash_generation_quality": {"fcf_trajectory": _trajectory(fcf_t0, fcf_t3), "ebit_trajectory": _trajectory(ebit_t0, ebit_t3),
                                    "cfo_to_net_income": safe_div(cfo_t0, m.ttm_net_income)},
        "profitability_and_stability": {"gross_margin": margin_block(m_gm, e.gross_margin),
                                        "operating_margin": margin_block(m_om, e.operating_margin),
                                        "fcf_margin": margin_block(m_fm, e.fcf_margin)},
        "financial_resilience": {
            "cash_and_equivalents": cash, "short_term_investments": m.short_term_investments,
            "total_financial_debt": debt.value, "debt_status": "ASSUMED_ZERO" if m.debt_assumed_zero else "REPORTED",
            "debt_source": debt.note, "net_debt": net_debt,
            "cash_to_debt": safe_div(cash, debt.value) if (debt.value or 0) > 0 else ("NO_DEBT" if debt.ok else None),
            "cash_runway_months": v("cash_runway_months")},
        "capital_allocation": {
            "dividends_paid": divs, "dividends_to_fcf": per_fcf(divs),
            "share_repurchases": buybacks, "buybacks_to_fcf": per_fcf(buybacks),
            "acquisitions_net_of_cash": acq, "acquisition_intensity": per_fcf(acq)},
        "market_reconciliation": {
            "market_cap_reconciliation_status": e.market_cap_reconciliation_status, "market_cap_source": c.get("market_cap").note,
            "classes_included": cap["classes_included"], "class_shares": cap["class_shares"], "class_prices": cap["class_prices"],
            "issuer_total_shares": e.issuer_total_shares, "issuer_market_cap": e.issuer_market_cap},
        "valuation_metrics": {
            "fcf_yield": e.fcf_yield_sec,
            "implied_expectations": {"required_revenue_cagr_10y": implied_cagr, "required_fcf_margin": m.fcf_margin,
                                     "status": "CALCULATED" if implied_cagr is not None else "UNKNOWN"},
            "fragility": {"downside_growth_shock_2pct": shock}},
    }

    from src.screening.validator import validate_record

    val_fields = [e.trailing_pe_sec, e.price_to_fcf_sec, e.fcf_yield_sec, e.ev_to_sales_sec, e.ev_to_ebitda_sec]
    e.valuation_data_coverage = sum(1 for x in val_fields if isinstance(x, (int, float)) and math.isfinite(x)) / len(val_fields)
    issues = validate_record(dataclasses.asdict(e))
    e.validation_issues = issues
    e.validation_error_count = sum(1 for i in issues if i["severity"] == "ERROR")
    e.validation_warning_count = sum(1 for i in issues if i["severity"] == "WARNING")
    e.is_valid_for_analysis = e.validation_error_count == 0
    e.stage1_enrichment_status = "SUCCESS" if e.is_valid_for_analysis else "FAILED"
    e.enrichment_status = "VALID" if e.is_valid_for_analysis else "FAILED"
    e.quantitative_baseline["metadata"]["stage1_enrichment_status"] = e.stage1_enrichment_status
    e.quantitative_baseline["metadata"]["enrichment_status"] = e.enrichment_status
    msgs = " | ".join(f"{i['rule_id']}: {i['message']}" for i in issues if i["severity"] in ("WARNING", "ERROR"))
    if msgs:
        e.data_warnings = f"{e.data_warnings} | {msgs}" if e.data_warnings else msgs
    return e
