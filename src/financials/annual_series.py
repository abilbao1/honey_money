"""Operating invested capital and NOPAT of every fiscal year: the base of the score's ROIC.

Per fiscal year (the latest annual_history_years), from the single extraction:
- non-interest-bearing operating liabilities = current liabilities − current financial debt − current
  finance leases + noncurrent operating leases + noncurrent deferred revenue;
- operating cash = max(revenue × operating_cash_to_revenue, min(cash + short-term investments,
  contract liabilities)), never above cash + short-term investments; excess cash = the rest;
- operating invested capital = assets − excess cash − non-interest-bearing operating liabilities;
- NOPAT = operating income × (1 − tax rate): the year's reported rate (tax / pretax income, when pretax
  income > 0), else the median of up to 3 prior years with a reported rate (no look-ahead).
Parameters: `roic` in config/financial_data.json.
"""
from typing import List, Optional, Tuple

from src.financials.catalog import Company
from src.financials.config import param
from src.financials.metrics import annual_value


def _v(c: Company, concept: str, end: str) -> Optional[float]:
    return annual_value(c, concept, end)


def invested_capital_and_nopat(c: Company) -> List[Tuple[int, str, Optional[float], Optional[float]]]:
    """[(fiscal year, end, operating invested capital, NOPAT)], latest first."""
    share = param("roic")["operating_cash_to_revenue"]
    years = c.fiscal_years(param("annual_history_years"))
    rows, rates = [], {}
    for fy, _, end in years:
        debt = c.annual_debt(end)
        cash_st = (_v(c, "cash_and_equivalents", end) or 0.0) + (_v(c, "short_term_investments", end) or 0.0)
        cl = _v(c, "total_current_liabilities", end)
        nibol = max(cl - (debt.current or 0.0) - (_v(c, "finance_lease_liability_current", end) or 0.0), 0.0) if cl is not None else 0.0
        nibol += (_v(c, "operating_lease_liability_noncurrent", end) or 0.0) + (_v(c, "deferred_revenue_noncurrent", end) or 0.0)
        contracts = (_v(c, "deferred_revenue_current", end) or 0.0) + (_v(c, "deferred_revenue_noncurrent", end) or 0.0)
        rev = _v(c, "revenue", end)
        op_cash = min(cash_st, rev * share) if (rev is not None and rev > 0) else 0.0
        op_cash = max(op_cash, min(cash_st, contracts))
        assets = _v(c, "total_assets", end)
        oic = assets - max(cash_st - op_cash, 0.0) - nibol if assets is not None else None
        pretax, tax = _v(c, "pretax_income", end), _v(c, "income_tax_expense", end)
        if tax is not None and pretax and pretax > 0 and 0.0 <= tax / pretax <= 1.0:
            rates[end] = tax / pretax
        rows.append([fy, end, oic, _v(c, "operating_income", end)])
    out = []
    for fy, end, oic, ebit in rows:
        rate = rates.get(end)
        if rate is None:
            prior = [rates[e] for e in sorted(e for e in rates if e < end)][-3:]
            if len(prior) >= 2:
                s = sorted(prior)
                mid = len(s) // 2
                rate = s[mid] if len(s) % 2 else (s[mid - 1] + s[mid]) / 2.0
        out.append((fy, end, oic, ebit * (1.0 - rate) if (ebit is not None and rate is not None) else None))
    return out
