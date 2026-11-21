"""Financial debt of one balance sheet date, without double counting.

The debt concepts of config/financial_data.json are lines of the balance sheet:
- debt_total: all debt in one line (DebtLongtermAndShorttermCombinedAmount);
- debt_current: all current debt in one line (DebtCurrent);
- short_term_borrowings: commercial paper, credit lines, bank loans;
- long_term_debt_current / long_term_debt_noncurrent: term debt, convertibles, notes;
- long_term_debt: total term debt, current maturities included (LongTermDebt);
- finance_lease_liability: finance leases (they are debt, D1f). Operating leases are not.

Debt = the combined line if there is one; else current debt + noncurrent debt; else total term
debt + short-term borrowings; else current debt alone. Finance leases are added unless the debt
line already includes them (LongTermDebtAndCapitalLeaseObligations).
"""
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from src.financials.config import param
from src.financials.facts import Fact

LEASE_INCLUSIVE_TAGS = ("LongTermDebtAndCapitalLeaseObligations", "LongTermDebtAndCapitalLeaseObligationsCurrent")


@dataclass
class Debt:
    total: Optional[float]               # financial debt + finance leases
    excluding_leases: Optional[float]
    finance_leases: Optional[float]
    current: Optional[float]             # current financial debt (without finance leases)
    noncurrent: Optional[float]
    method: str
    tags: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def resolve_debt(get: Callable[[str], Optional[Fact]]) -> Debt:
    """get(concept) -> the concept's Fact at the date, or None."""
    combined, dc = get("debt_total"), get("debt_current")
    stb, cur_ltd = get("short_term_borrowings"), get("long_term_debt_current")
    nonc, ltd = get("long_term_debt_noncurrent"), get("long_term_debt")
    fl = get("finance_lease_liability")
    used = [f for f in (combined, dc, stb, cur_ltd, nonc, ltd, fl) if f is not None]
    tags = [f.tag for f in used]
    warnings: List[str] = []

    if dc is not None:
        current = dc.val
    elif stb is not None or cur_ltd is not None:
        current = (stb.val if stb else 0.0) + (cur_ltd.val if cur_ltd else 0.0)
    else:
        current = None

    if combined is not None:
        base, method = combined.val, "combined_line"
    elif nonc is not None:
        base, method = (current or 0.0) + nonc.val, "current_plus_noncurrent"
        if ltd is not None and cur_ltd is not None:
            parts = cur_ltd.val + nonc.val
            if abs(ltd.val - parts) > param("debt_total_reconciliation_tolerance") * max(abs(ltd.val), 1.0):
                warnings.append(f"LongTermDebt {ltd.val:,.0f} differs from current + noncurrent {parts:,.0f}")
    elif ltd is not None:
        if stb is not None:
            short = stb.val
        elif dc is not None and cur_ltd is not None:
            short = max(dc.val - cur_ltd.val, 0.0)
        else:
            short = 0.0
        base, method = ltd.val + short, "term_debt_plus_short_term"
    elif current is not None:
        base, method = current, "current_only"
    else:
        base, method = None, "none"

    leases = fl.val if fl is not None else None
    lease_inclusive = any(f is not None and f.tag in LEASE_INCLUSIVE_TAGS for f in (nonc, cur_ltd))
    if base is None:
        total = leases
        excluding = None
        if leases is not None:
            method = "finance_leases_only"
    elif lease_inclusive:
        total = base
        excluding = max(base - (leases or 0.0), 0.0)
        warnings.append("debt line includes finance leases")
    else:
        total = base + (leases or 0.0)
        excluding = base
    noncurrent = None if base is None or combined is not None else base - (current or 0.0)
    return Debt(total=total, excluding_leases=excluding, finance_leases=leases, current=current,
                noncurrent=noncurrent, method=method, tags=tags, warnings=warnings)
