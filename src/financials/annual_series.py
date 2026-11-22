"""Annual series of the Company Score, built from the catalog (src/financials).

One period per fiscal year (the latest `requested_history_years` + 1) with the lines the score reads
and the score's operating invested capital and NOPAT. Their definitions are those of the current
score method (policy fast_scoring.json); only their inputs come from the single extraction:
- non-interest-bearing operating liabilities = current liabilities − current financial debt − current
  finance leases + noncurrent operating leases + noncurrent deferred revenue;
- operating cash = max(revenue × operating_cash_to_revenue, min(cash + short-term investments,
  contract liabilities)); excess cash = cash + short-term investments − operating cash;
- operating invested capital = assets − excess cash − non-interest-bearing operating liabilities;
- tax rate: the year's reported rate if pretax income > 0, else the median of up to 3 prior valid years.
"""
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.financials.catalog import Company
from src.financials.config import param
from src.financials.facts import days_between
from src.financials.metrics import annual_value
from src.scoring.contracts.historical_consumption import (
    HistoricalCoverageSummaryInput, HistoricalFinancialSeriesInput, HistoricalLineageInput, HistoricalObservationInput,
    HistoricalYearInput,
)

# score field -> catalog concept of the annual series
LINES = {
    "revenue": "revenue", "cost_of_revenue": "cost_of_revenue", "operating_income": "operating_income",
    "gross_profit": "gross_profit", "net_income": "net_income", "cfo": "operating_cash_flow", "capex": "capex",
    "depreciation_amortization": "depreciation_and_amortization", "interest_expense": "interest_expense",
    "interest_paid": "interest_paid", "income_tax_expense": "income_tax_expense", "cash_taxes_paid": "cash_taxes_paid",
    "pretax_income": "pretax_income", "diluted_shares": "shares_diluted_weighted_avg",
    "cash_and_equivalents": "cash_and_equivalents", "total_assets": "total_assets",
    "current_assets": "total_current_assets", "current_liabilities": "total_current_liabilities",
    "sbc": "stock_based_compensation", "short_term_investments": "short_term_investments", "goodwill": "goodwill",
    "intangibles": "intangible_assets", "stockholders_equity": "stockholders_equity",
    "current_finance_lease_liabilities": "finance_lease_liability_current",
    "noncurrent_finance_lease_liabilities": "finance_lease_liability_noncurrent",
    "current_operating_lease_liabilities": "operating_lease_liability_current",
    "noncurrent_operating_lease_liabilities": "operating_lease_liability_noncurrent",
    "total_noncurrent_liabilities": "total_noncurrent_liabilities", "total_liabilities": "total_liabilities",
    "deferred_revenue_current": "deferred_revenue_current", "noncurrent_deferred_revenue": "deferred_revenue_noncurrent",
    "noncurrent_deferred_tax_liabilities": "deferred_tax_liabilities_noncurrent",
    "other_noncurrent_liabilities": "other_noncurrent_liabilities",
    "pension_liabilities_noncurrent": "pension_liabilities_noncurrent", "retained_earnings": "retained_earnings",
    "accounts_receivable": "accounts_receivable", "inventory": "inventory", "accounts_payable": "accounts_payable",
    "contract_liabilities": "deferred_revenue_current", "accrued_operating_liabilities": "accrued_operating_liabilities",
    "other_operating_current_assets": "other_operating_current_assets",
}
LOW_TAX, HIGH_TAX = param("reported_tax_rate_band")  # review band of the reported tax rate


def _obs(c: Company, field: str, concept: str, end: str) -> HistoricalObservationInput:
    val = annual_value(c, concept, end)
    f = c.annual(concept, end)
    if val is None:
        return HistoricalObservationInput(value=None, source_concept=field, confidence="INSUFFICIENT",
                                          selection_reason="NOT_REPORTED")
    how = f.how if f else "derived"
    if field == "interest_expense" and f is None:
        how = "interest_paid_fallback"
    split = None
    if field == "diluted_shares" and f is not None:
        split = {"shares_raw": f.raw if f.raw is not None else f.val, "shares_adjusted": f.val,
                 "split_adjustment_factor": f.split_factor}
    return HistoricalObservationInput(
        value=val, source_concept=field, source_tag=f.tag if f else f"derived:{field}", form=f.form if f else None,
        filed_date=f.filed if f else None, accession_number=f.accn if f else None,
        confidence="HIGH" if how == "reported" else "MEDIUM", selection_reason=how, split_normalization=split,
    )


def _debt_obs(field: str, value: Optional[float], method: str) -> HistoricalObservationInput:
    return HistoricalObservationInput(value=value, source_concept=field, selection_reason=method,
                                      confidence="HIGH" if value is not None else "INSUFFICIENT")


def _calendar(days: int) -> str:
    if days == 366:
        return "LEAP_YEAR_366"
    if 358 <= days <= 372 and days != 365:
        return "WEEK_52_OR_53"
    if days < 350 or days > 380:
        return "NON_STANDARD"
    return "STANDARD_365"


def build_series(c: Company, years: int, cutoff_iso: str, operating_cash_to_revenue: float) -> HistoricalFinancialSeriesInput:
    periods: List[HistoricalYearInput] = []
    for fy, start, end in c.fiscal_years(years):
        m: Dict[str, HistoricalObservationInput] = {f: _obs(c, f, concept, end) for f, concept in LINES.items()}
        debt = c.annual_debt(end)
        m["total_debt"] = _debt_obs("total_debt", debt.total, debt.method)
        m["short_term_debt"] = _debt_obs("short_term_debt", debt.current, debt.method)
        m["long_term_debt"] = _debt_obs("long_term_debt", debt.noncurrent, debt.method)
        m["finance_lease_liability"] = _debt_obs("finance_lease_liability", debt.finance_leases, debt.method)
        v = {k: o.value for k, o in m.items()}

        cash_st = (v["cash_and_equivalents"] or 0.0) + (v["short_term_investments"] or 0.0)
        cl = v["current_liabilities"]
        current_nibol = max(cl - (debt.current or 0.0) - (v["current_finance_lease_liabilities"] or 0.0), 0.0) if cl is not None else None
        noncurrent_nibol = (v["noncurrent_operating_lease_liabilities"] or 0.0) + (v["noncurrent_deferred_revenue"] or 0.0)
        total_nibol = (current_nibol or 0.0) + noncurrent_nibol
        contract_cur, contract_nc = v["deferred_revenue_current"] or 0.0, v["noncurrent_deferred_revenue"] or 0.0
        rev = v["revenue"]
        op_cash_simple = min(cash_st, rev * operating_cash_to_revenue) if (rev is not None and rev > 0) else 0.0
        op_cash = max(op_cash_simple, min(cash_st, contract_cur + contract_nc))
        excess = max(cash_st - op_cash, 0.0)
        assets = v["total_assets"]
        pretax, tax = v["pretax_income"], v["income_tax_expense"]
        reported_rate = tax / pretax if (tax is not None and pretax and pretax > 0 and 0.0 <= tax / pretax <= 1.0) else None
        days = days_between(start, end) if start else 365
        periods.append(HistoricalYearInput(
            fiscal_year=fy, period_start_date=start, period_end_date=end, period_length_days=days,
            fiscal_calendar_status=_calendar(days),
            comparability_status="NON_COMPARABLE_PERIOD_LENGTH" if _calendar(days) == "NON_STANDARD" else "COMPARABLE",
            observation_status="COMPLETE" if all(v[k] is not None for k in ("revenue", "cfo", "capex", "operating_income")) else "PARTIAL",
            metrics=m, short_term_investments=v["short_term_investments"], cash_and_short_term_investments=cash_st,
            current_finance_lease_liabilities=v["current_finance_lease_liabilities"],
            non_interest_bearing_current_liabilities=current_nibol, operating_cash_requirement=op_cash, excess_cash=excess,
            operating_invested_capital=(assets - excess - total_nibol) if assets is not None else None,
            operating_invested_capital_total_nibol=(assets - excess - total_nibol) if assets is not None else None,
            operating_invested_capital_current_only=(assets - excess - (current_nibol or 0.0)) if assets is not None else None,
            total_nibol=total_nibol, reported_effective_tax_rate=reported_rate,
            contract_liabilities_current=contract_cur, contract_liabilities_noncurrent=contract_nc,
            total_contract_liabilities=contract_cur + contract_nc,
        ))

    # Applicable tax rate and NOPAT with strictly prior history (no look-ahead)
    for p in periods:
        pretax = p.metrics["pretax_income"].value
        ebit = p.metrics["operating_income"].value
        prior = [o.reported_effective_tax_rate for o in sorted(periods, key=lambda x: x.period_end_date)
                 if o.period_end_date < p.period_end_date and (o.metrics["pretax_income"].value or 0) > 0
                 and o.reported_effective_tax_rate is not None]
        rate = p.reported_effective_tax_rate
        if rate is not None and pretax and pretax > 0:
            method = "REPORTED_CURRENT_YEAR" if LOW_TAX <= rate <= HIGH_TAX else "REPORTED_CURRENT_YEAR_WITH_WARNING"
        elif len(prior) >= 2:
            last = sorted(prior[-3:])
            mid = len(last) // 2
            rate = last[mid] if len(last) % 2 else (last[mid - 1] + last[mid]) / 2.0
            method = "TRAILING_PRIOR_YEARS_MEDIAN_REPORTED"
        else:
            rate, method = None, "INSUFFICIENT_PRIOR_TAX_HISTORY"
        p.applicable_tax_rate = rate
        p.tax_rate_method = method
        p.tax_rate_status = method
        p.nopat = ebit * (1.0 - rate) if (ebit is not None and rate is not None) else None

    return HistoricalFinancialSeriesInput(
        lineage=HistoricalLineageInput(ticker=c.ticker, cik=c.facts.cik, upstream_run_id="catalog",
                                       data_cutoff=cutoff_iso, generated_at=datetime.now(timezone.utc).isoformat()),
        coverage=HistoricalCoverageSummaryInput(requested_years=years - 1, available_years_count=len(periods),
                                                coverage_status="COMPLETE" if len(periods) >= years else "PARTIAL",
                                                required_balance_periods=years,
                                                available_fiscal_years=[p.fiscal_year for p in periods]),
        annual_periods=periods,
    )
