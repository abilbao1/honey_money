"""Candidate variables of a study that are not in the catalog yet (config/studies/*.json, key "study").

Each function takes a catalog Company (facts up to the study date) and the recency weights of the study, and
returns a float or None. They use the annual figures of the single extraction (src/financials), the same that
feed the score. A variable that
proves useful moves to the catalog (src/financials/metrics.py) when a strategy adopts it.
"""
import math
from typing import Callable, Dict, List, Optional

from src.financials.catalog import Company
from src.financials.metrics import annual_series

Fn = Callable[[Company, Dict], Optional[float]]
VARIABLES: Dict[str, Fn] = {}


def variable(name: str):
    def register(fn: Fn) -> Fn:
        VARIABLES[name] = fn
        return fn
    return register


def _values(c: Company, concept: str, years: int = 6) -> List[Optional[float]]:
    """Annual values, latest first."""
    return [v for _, _, v in annual_series(c, concept, years)]


def _series(c: Company, metric: str) -> List[Optional[float]]:
    v = c.get(metric)
    return [x for _, _, x in v.value] if v.ok else []


def _growth(new: Optional[float], old: Optional[float]) -> Optional[float]:
    return new / old - 1.0 if (new is not None and old is not None and old > 0 and new > 0) else None


def _cagr(new: Optional[float], old: Optional[float], years: int) -> Optional[float]:
    return (new / old) ** (1.0 / years) - 1.0 if (new and old and new > 0 and old > 0) else None


def revenue_now(c: Company) -> Optional[float]:
    """Revenue of the last twelve months, else of the latest fiscal year."""
    v = c.value("revenue_ttm")
    if v is None:
        rev = _values(c, "revenue", 1)
        v = rev[0] if rev else None
    return v if v and v > 0 else None



@variable("log_revenue")
def _log_revenue(c: Company, rec: Dict) -> Optional[float]:
    r = revenue_now(c)
    return math.log10(r) if r else None



@variable("goodwill_to_assets")
def _goodwill_to_assets(c: Company, rec: Dict) -> Optional[float]:
    assets = _values(c, "total_assets", 1)
    if not assets or not assets[0] or assets[0] <= 0:
        return None
    gw = _values(c, "goodwill", 1)
    return (gw[0] or 0.0) / assets[0] if gw else 0.0



@variable("reinvestment_rate_3y")
def _reinvestment_rate(c: Company, rec: Dict) -> Optional[float]:
    ic, nopat = _series(c, "operating_invested_capital_annual"), _series(c, "nopat_with_losses_annual")
    if len(ic) < 4 or len(nopat) < 3 or ic[0] is None or ic[3] is None or None in nopat[:3]:
        return None
    earned = sum(nopat[:3])
    if earned <= 0:
        return None
    return max(-1.0, min(5.0, (ic[0] - ic[3]) / earned))


@variable("operating_leverage_3y")
def _operating_leverage(c: Company, rec: Dict) -> Optional[float]:
    oi, rev = _values(c, "operating_income", 4), _values(c, "revenue", 4)
    if len(oi) < 4 or len(rev) < 4:
        return None
    g_oi, g_rev = _cagr(oi[0], oi[3], 3), _cagr(rev[0], rev[3], 3)
    return max(-1.0, min(1.0, g_oi - g_rev)) if (g_oi is not None and g_rev is not None) else None


def _pair_growth_gap(c: Company, concepts: List[str], min_share_of_revenue: float) -> Optional[float]:
    """Growth of the sum of `concepts` in the latest fiscal year minus the growth of revenue."""
    rev = _values(c, "revenue", 2)
    if len(rev) < 2:
        return None
    g_rev = _growth(rev[0], rev[1])
    vals = [_values(c, k, 2) for k in concepts]
    now = sum((v[0] or 0.0) for v in vals if v)
    before = sum((v[1] or 0.0) for v in vals if len(v) > 1)
    if g_rev is None or before <= 0 or now <= 0 or before < min_share_of_revenue * rev[1]:
        return None
    return max(-1.0, min(2.0, _growth(now, before) - g_rev))


@variable("deferred_revenue_vs_revenue")
def _deferred_revenue(c: Company, rec: Dict) -> Optional[float]:
    return _pair_growth_gap(c, ["deferred_revenue_current", "deferred_revenue_noncurrent"], 0.01)


@variable("working_capital_vs_revenue")
def _working_capital(c: Company, rec: Dict) -> Optional[float]:
    return _pair_growth_gap(c, ["accounts_receivable", "inventory"], 0.01)


# ---------------------------------------------------------------------------
# Price: mechanical implied return (needs the market data of the date)
# ---------------------------------------------------------------------------

IMPLIED = {"terminal_growth": 0.025, "fade_years": 10, "max_growth": 0.25, "ev_floor_to_market_cap": 0.5}


def _implied(c: Company, share_of_growth: float) -> Optional[float]:
    """Implied return of src/scoring/valuation.py on the catalog's owner earnings and enterprise value (at least
    half the market cap), with a share of the company's 3-year revenue per share growth."""
    from src.scoring.valuation import implied_return

    oe, ev, mc = c.get("owner_earnings_ttm"), c.get("enterprise_value"), c.get("market_cap")
    g = c.value("revenue_per_share_cagr_3y_or_annual")
    if not (oe.ok and ev.ok and mc.ok) or g is None:
        return None
    p = IMPLIED
    return implied_return(oe.value, max(ev.value, p["ev_floor_to_market_cap"] * mc.value), share_of_growth * g,
                          p["terminal_growth"], p["fade_years"], p["max_growth"])


@variable("implied_return_full_growth")
def _implied_full(c: Company, rec: Dict) -> Optional[float]:
    return _implied(c, 1.0)


@variable("implied_return_half_growth")
def _implied_half(c: Company, rec: Dict) -> Optional[float]:
    return _implied(c, 0.5)


@variable("implied_return_no_growth")
def _implied_none(c: Company, rec: Dict) -> Optional[float]:
    return _implied(c, 0.0)


@variable("sales_to_ev")
def _sales_to_ev(c: Company, rec: Dict) -> Optional[float]:
    ev, mc, rev = c.get("enterprise_value"), c.get("market_cap"), c.value("revenue_ttm")
    if not (ev.ok and mc.ok) or not rev:
        return None
    return rev / max(ev.value, IMPLIED["ev_floor_to_market_cap"] * mc.value)
