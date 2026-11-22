"""Metrics of the Stage 1 filter (MetricsTTM), read from the catalog of metrics.

All numbers come from src/financials (one extraction, one calculation per metric). This module only
adds the gate statuses of the filter (revenue, dilution, solvency, liquidity) with the thresholds of
the strategy (metric_gates); the rules and thresholds are those of the strategy, unchanged.
"""
from typing import Any, Dict, Optional

from src.financials.catalog import NOT_COMPUTABLE, NOT_REPORTED, STALE, Company, Value
from src.financials.metrics import annual_roic_observations, burn_quarters, capitalization
from src.screening.models import ConfidenceLevel, EvaluationStatus, GateStatus, MetricsTTM


def _flow_status(v: Value, annual_ok: bool) -> str:
    if v.ok:
        return "VALID_DERIVED" if ("derived" in v.note or "parts" in v.note) else "VALID_REPORTED"
    if annual_ok:
        return "ANNUAL_FALLBACK_AVAILABLE"
    return {STALE: "STALE", NOT_COMPUTABLE: "INSUFFICIENT_HISTORY"}.get(v.status, "INSUFFICIENT_DATA")


def _annual_status(v: Value) -> str:
    if v.ok:
        return "VALID_DERIVED" if v.note == "derived" or "(" in v.note else "VALID_REPORTED"
    return "STALE" if v.status == STALE else "INSUFFICIENT_DATA"


def _val(c: Company, name: str) -> Optional[Any]:
    return c.value(name)


def screening_metrics(ticker: str, c: Company, gates: Dict[str, Any]) -> MetricsTTM:
    """MetricsTTM of one company; gates: the strategy's metric_gates (config/strategies)."""
    m = MetricsTTM(ticker=ticker)
    f = c.facts
    m.reporting_currency = f.currency
    m.accounting_standard = "IFRS" if f.standard == "ifrs-full" else "US_GAAP"
    m.price_currency = str(c.market.get("price_currency") or "USD").upper().strip()
    if m.reporting_currency != m.price_currency:
        m.calculation_warnings.append("CROSS_CURRENCY_UNCONVERTED_VALUATION_OMITTED")

    rev, rev_a = c.get("revenue_ttm"), c.get("revenue_latest_annual")
    op, op_a = c.get("operating_income_ttm"), c.get("operating_income_latest_annual")
    m.revenue_ttm, m.revenue_latest_annual = rev.value, rev_a.value
    m.revenue_ttm_status, m.revenue_latest_annual_status = _flow_status(rev, rev_a.ok), _annual_status(rev_a)
    m.operating_income_ttm, m.operating_income_latest_annual = op.value, op_a.value
    m.operating_income_ttm_status, m.operating_income_latest_annual_status = _flow_status(op, op_a.ok), _annual_status(op_a)

    # 1. Capitalization (all common classes; D1c fallback)
    cap = capitalization(c)
    m.canonical_issuer_key = cap["canonical_issuer_key"]
    m.canonical_security_key = cap["canonical_security_key"]
    m.classes_included = cap["classes_included"]
    m.class_shares = cap["class_shares"]
    m.class_prices = cap["class_prices"]
    m.issuer_total_shares = cap["issuer_total_shares"]
    m.issuer_market_cap = cap["issuer_market_cap"]
    m.market_cap_reconciliation_status = cap["market_cap_reconciliation_status"]
    m.shares_scope_classification = cap["shares_scope_classification"]
    m.shares_outstanding_point_in_time = float(cap["issuer_total_shares"] or 0.0)
    m.shares_outstanding_source_tag = cap["raw_point_in_time_shares_tag"] or ""
    m.shares_outstanding_date = cap["raw_point_in_time_shares_date"] or ""
    m.price = c.market.get("price", 0.0) or 0.0
    m.price_effective_at = c.market.get("price_effective_at", "")
    m.price_source = c.market.get("price_source", "MARKET_DATA")
    mc = c.get("market_cap")
    if mc.ok:
        m.market_cap = mc.value
        m.market_cap_effective_at = m.price_effective_at
        m.market_cap_source = f"{cap['calculation_source']} ({m.price_source} * {m.shares_outstanding_source_tag or 'SEC_SHARES'})"
        m.market_cap_status = "POINT_IN_TIME_CALCULATED"
        if cap["market_cap_reconciliation_status"] == "FALLBACK_DILUTED_WEIGHTED_AVERAGE":
            m.calculation_warnings.append("MARKET_CAP_FROM_DILUTED_WEIGHTED_AVERAGE_SHARES")
    else:
        m.market_cap = 0.0
        m.market_cap_status = cap["market_cap_reconciliation_status"]

    # 2. Revenue growth (TTM YoY)
    m.revenue_ttm_prior = _val(c, "revenue_ttm_prior")
    m.revenue_quarters_current_count = 4 if rev.ok else 0
    m.revenue_quarters_prior_count = 4 if m.revenue_ttm_prior is not None else 0
    if rev.ok and m.revenue_ttm_prior is not None:
        if m.revenue_ttm_prior > 0:
            m.revenue_growth_ttm_yoy = m.revenue_ttm / m.revenue_ttm_prior - 1.0
            m.revenue_gate_status = GateStatus.PASS if m.revenue_growth_ttm_yoy > gates["min_revenue_growth_ttm_yoy"] else GateStatus.FAIL_VALUE
        else:
            m.revenue_gate_status = GateStatus.FAIL_INCONSISTENT_DATA
        m.revenue_data_confidence = ConfidenceLevel.HIGH
    else:
        m.revenue_gate_status = GateStatus.FAIL_INSUFFICIENT_HISTORY
        m.revenue_data_confidence = ConfidenceLevel.LOW
        m.insufficient_history_fields.append("revenue")
    m.revenue_growth_ttm_yoy_previous_quarter_window = _val(c, "revenue_growth_ttm_yoy_previous_quarter_window")

    # 3. Dilution (TTM YoY)
    m.diluted_shares_ttm, m.diluted_shares_ttm_prior = _val(c, "diluted_shares_ttm"), _val(c, "diluted_shares_ttm_prior")
    m.dilution_quarters_current_count = 4 if m.diluted_shares_ttm is not None else 0
    m.dilution_quarters_prior_count = 4 if m.diluted_shares_ttm_prior is not None else 0
    m.dilution_ttm_yoy = _val(c, "diluted_shares_growth_yoy")
    if m.dilution_ttm_yoy is not None:
        m.dilution_data_confidence = ConfidenceLevel.HIGH
        m.dilution_gate_status = GateStatus.PASS if m.dilution_ttm_yoy <= gates["max_dilution_ttm_yoy"] else GateStatus.FAIL_VALUE
    else:
        m.dilution_gate_status = GateStatus.FAIL_INSUFFICIENT_HISTORY
        m.dilution_data_confidence = ConfidenceLevel.LOW
        m.insufficient_history_fields.append("dilution")

    # 4. Solvency: debt, cash, runway
    m.ebitda_ttm = _val(c, "ebitda_ttm")
    m.ttm_fcf = _val(c, "fcf_ttm")
    m.cash_and_equivalents = _val(c, "cash_and_equivalents")
    m.short_term_investments = _val(c, "short_term_investments")
    debt = c.get("total_financial_debt")
    m.total_financial_debt = debt.value if debt.ok else 0.0
    m.debt_assumed_zero = (not debt.ok) or "assumed 0" in debt.note
    if m.debt_assumed_zero:
        m.debt_assumption_reason = "No financial debt reported in the latest balance sheet"
        m.debt_data_confidence = ConfidenceLevel.MEDIUM
    else:
        m.debt_data_confidence = ConfidenceLevel.HIGH
    nd = c.get("net_debt")
    m.net_debt = nd.value if nd.ok else m.total_financial_debt - (m.cash_and_equivalents or 0.0) - (m.short_term_investments or 0.0)

    bq = burn_quarters(c)
    m.valid_burn_quarters = bq["valid"]
    m.recent_negative_fcf_quarters = m.negative_fcf_quarters = len(bq["burn"])
    runway = c.get("cash_runway_months")
    if bq["valid"] >= 3 and m.ttm_fcf is not None:
        m.cash_burning = m.ttm_fcf < 0
        m.runway_data_confidence = ConfidenceLevel.HIGH
        if m.cash_burning:
            m.average_quarterly_burn = (sum(bq["burn"]) / len(bq["burn"])) if bq["burn"] else abs(m.ttm_fcf) / 4.0
            if runway.ok:
                m.cash_runway_months = runway.value
                m.cash_runway_status = EvaluationStatus.PASS if runway.value >= gates["min_cash_runway_months"] else EvaluationStatus.FAIL
            else:
                m.cash_runway_status = EvaluationStatus.INSUFFICIENT_DATA
        else:
            m.cash_runway_status = EvaluationStatus.NOT_APPLICABLE
            m.average_quarterly_burn = 0.0
    else:
        m.cash_burning = None
        m.cash_runway_status = EvaluationStatus.INSUFFICIENT_DATA
        m.runway_data_confidence = ConfidenceLevel.LOW
        m.insufficient_history_fields.append("cash_runway")

    if m.ebitda_ttm is not None and m.ebitda_ttm > 0:
        m.solvency_branch = "EBITDA_POSITIVE"
        m.net_debt_to_ebitda = 0.0 if m.net_debt <= 0 else m.net_debt / m.ebitda_ttm
        m.solvency_gate_status = GateStatus.PASS if m.net_debt_to_ebitda <= gates["max_net_debt_to_ebitda"] else GateStatus.FAIL_VALUE
    elif m.cash_burning is True:
        m.solvency_branch = "EBITDA_NEGATIVE_BURNING"
        if m.cash_runway_months is not None:
            m.solvency_gate_status = GateStatus.PASS if m.cash_runway_months >= gates["min_cash_runway_months"] else GateStatus.FAIL_VALUE
        else:
            m.solvency_gate_status = GateStatus.FAIL_INSUFFICIENT_HISTORY
    elif m.cash_burning is False:
        m.solvency_branch = "EBITDA_NEGATIVE_NON_BURNING"
        m.solvency_gate_status = GateStatus.PASS if m.net_debt <= 0 else GateStatus.FAIL_VALUE
    else:
        m.solvency_branch = "EBITDA_NEGATIVE_UNKNOWN"
        m.solvency_gate_status = GateStatus.FAIL_INSUFFICIENT_HISTORY

    # Liquidity
    m.adv_20d = c.market.get("adv20d")
    m.liquidity_alert = "Unknown" if m.adv_20d is None else ("True" if m.adv_20d < gates["low_liquidity_adv_20d_usd"] else "False")

    # Profitability, growth and per share
    m.ttm_net_income = _val(c, "net_income_ttm")
    m.gross_profit_ttm = _val(c, "gross_profit_ttm")
    m.stock_based_compensation_ttm = _val(c, "stock_based_compensation_ttm")
    m.revenue_growth_yoy = m.revenue_growth_ttm_yoy
    m.diluted_shares_growth_yoy = m.dilution_ttm_yoy
    m.fcf_margin = _val(c, "fcf_margin")
    m.revenue_cagr_3y = _val(c, "revenue_cagr_3y")
    m.gross_profit_cagr_3y = _val(c, "gross_profit_cagr_3y")
    m.roic = _val(c, "roic")
    m.invested_capital = _val(c, "invested_capital")
    m.wacc = _val(c, "wacc")
    m.roic_wacc_spread = _val(c, "roic_wacc_spread")
    m.revenue_per_share_cagr_3y = _val(c, "revenue_per_share_cagr_3y")
    m.fcf_share_cagr_3y = _val(c, "fcf_share_cagr_3y")
    m.is_turnaround = bool(_val(c, "is_turnaround"))
    if "discontinuity" in c.get("revenue_per_share_cagr_3y").note:
        m.calculation_warnings.append("SHARE_SERIES_DISCONTINUITY")
        m.insufficient_history_fields.append("SHARE_SERIES_DISCONTINUITY")
    m.roic_historical_observations = annual_roic_observations(c)
    m.roic_historical_stability = _val(c, "roic_historical_stability")

    confidences = [m.revenue_data_confidence, m.dilution_data_confidence,
                   m.debt_data_confidence if m.solvency_branch == "EBITDA_POSITIVE" else m.runway_data_confidence]
    if ConfidenceLevel.LOW in confidences:
        m.data_confidence = ConfidenceLevel.LOW
    elif ConfidenceLevel.MEDIUM in confidences:
        m.data_confidence = ConfidenceLevel.MEDIUM
    else:
        m.data_confidence = ConfidenceLevel.HIGH

    # Sector metrics
    for name in ("provision_for_credit_losses_ttm", "loans_and_leases", "noninterest_expense_ttm",
                 "noninterest_income_ttm", "interest_income_ttm", "tbv_per_share_growth_yoy", "efficiency_ratio_ttm",
                 "provision_to_loans", "incurred_claims_ttm", "premiums_earned_ttm", "combined_ratio_ttm",
                 "normalized_ebitda", "normalized_revenue", "normalized_fcf", "rnd_growth_ttm_yoy",
                 "financing_cash_per_new_share"):
        setattr(m, name, _val(c, name))
    m.rnd_ttm = _val(c, "research_and_development_ttm")
    m.rnd_ttm_prior = c.ttm("research_and_development", years_back=1).value
    m.cash_from_financing_ttm = _val(c, "financing_cash_flow_ttm")
    return m


def screen_company(t: Dict[str, Any], facts) -> Dict[str, tuple]:
    """Worker function: {symbol: (MetricsTTM, {metric: status}, filter decision)} of one company
    (see src/financials/store and src/screening/filter.py)."""
    from src.financials.coverage import statuses
    from src.screening.filter import decide

    extra = t["extra"]
    out = {}
    for sym, market in extra["market"].items():
        c = Company(facts, dict(market, classes_included=t["classes_included"]), sym, extra["cutoff"])
        decision = decide(c, extra["sic"].get(sym, ""), extra["strategy"])
        out[sym] = (screening_metrics(sym, c, extra["gates"]), statuses(c.all_values()), decision)
    return out
