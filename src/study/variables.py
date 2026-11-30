"""Candidate variables of a study that are not in the catalog yet (config/studies/*.json, key "study").

Each function takes a catalog Company (facts up to the study date) and the recency weights of the study, and
returns a float or None. They use the annual figures of the single extraction (src/financials), the same that
feed the score. A variable that
proves useful moves to the catalog (src/financials/metrics.py) when a strategy adopts it.
"""
import math
import statistics
from typing import Callable, Dict, List, Optional

from src.financials.catalog import Company
from src.financials.config import param
from src.financials.metrics import annual_series, annual_value
from src.scoring.aggregate import AGGREGATES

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


@variable("revenue_growth_volatility")
def _rev_volatility(c: Company, rec: Dict) -> Optional[float]:
    rev = _values(c, "revenue")
    g = [_growth(a, b) for a, b in zip(rev, rev[1:])]
    g = [x for x in g if x is not None]
    return statistics.pstdev(g) if len(g) >= 3 else None


@variable("log_revenue")
def _log_revenue(c: Company, rec: Dict) -> Optional[float]:
    r = revenue_now(c)
    return math.log10(r) if r else None


@variable("acquisitions_to_revenue_3y")
def _acquisitions(c: Company, rec: Dict) -> Optional[float]:
    """Cash paid for acquisitions in the last 3 fiscal years over the latest revenue (a year without the
    concept counts as 0: companies only tag it when they buy)."""
    rev = _values(c, "revenue", 1)
    if not rev or not rev[0] or rev[0] <= 0:
        return None
    acq = _values(c, "acquisitions_net_of_cash", 3)
    return sum(abs(a) for a in acq if a) / rev[0]


@variable("goodwill_to_assets")
def _goodwill_to_assets(c: Company, rec: Dict) -> Optional[float]:
    assets = _values(c, "total_assets", 1)
    if not assets or not assets[0] or assets[0] <= 0:
        return None
    gw = _values(c, "goodwill", 1)
    return (gw[0] or 0.0) / assets[0] if gw else 0.0


@variable("goodwill_share_of_asset_growth")
def _goodwill_share(c: Company, rec: Dict) -> Optional[float]:
    assets, gw = _values(c, "total_assets", 4), _values(c, "goodwill", 4)
    if len(assets) < 4 or assets[0] is None or assets[3] is None:
        return None
    d_assets = assets[0] - assets[3]
    if d_assets <= 0.05 * assets[3]:
        return None
    gw = (gw + [None] * 4)[:4]
    d_gw = (gw[0] or 0.0) - (gw[3] or 0.0)
    return max(-1.0, min(2.0, d_gw / d_assets))


@variable("reinvestment_rate_3y")
def _reinvestment_rate(c: Company, rec: Dict) -> Optional[float]:
    ic, nopat = _series(c, "operating_invested_capital_annual"), [v for _, _, v in nopat_with_losses(c)]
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
# ROIC including the loss years
# ---------------------------------------------------------------------------

FALLBACK_TAX_RATE = 0.21   # statutory US rate; only when the company has no tax rate of its own (losses, NOLs)


def roic_with_losses(c: Company) -> List[tuple]:
    """[(fiscal year, end, ROIC)], latest first: the ROIC of the score (same invested capital, same NOPAT when
    the company has a tax rate) that also gives a value in loss years and in years without an own tax rate
    (operating income × (1 − 21 %)). The catalog ROIC leaves those years empty, so a company whose ROIC
    rises from losses would have no trend."""
    from src.financials.annual_series import invested_capital_and_nopat

    key = "_study_roic_wl"
    if key in c._values:
        return c._values[key]
    rows = invested_capital_and_nopat(c)
    min_ic = param("roic")["min_invested_capital_to_revenue"]
    out = []
    for (fy, end, oic, nopat), prev in zip(rows, rows[1:] + [None]):
        if nopat is None:
            ebit = annual_value(c, "operating_income", end)
            nopat = ebit * (1.0 - FALLBACK_TAX_RATE) if ebit is not None else None
        val = None
        if prev is not None and nopat is not None and oic is not None and prev[2] is not None:
            avg = (oic + prev[2]) / 2.0
            rev = annual_value(c, "revenue", end)
            if avg > 0 and not (rev and abs(avg) / rev < min_ic):
                val = nopat / avg
        out.append((fy, end, val))
    c._values[key] = out
    return out


def nopat_with_losses(c: Company) -> List[tuple]:
    from src.financials.annual_series import invested_capital_and_nopat

    out = []
    for fy, end, _, nopat in invested_capital_and_nopat(c):
        if nopat is None:
            ebit = annual_value(c, "operating_income", end)
            nopat = ebit * (1.0 - FALLBACK_TAX_RATE) if ebit is not None else None
        out.append((fy, end, nopat))
    return out


def _agg(series: List[tuple], rec: Dict, name: str, **kw) -> Optional[float]:
    if not series:
        return None
    return AGGREGATES[name](series, rec, **kw)[0]


@variable("roic_wl_latest")
def _roic_wl_latest(c: Company, rec: Dict) -> Optional[float]:
    return _agg(roic_with_losses(c), rec, "latest")


@variable("roic_wl_mean")
def _roic_wl_mean(c: Company, rec: Dict) -> Optional[float]:
    return _agg(roic_with_losses(c), rec, "recency_mean")


@variable("roic_wl_trend")
def _roic_wl_trend(c: Company, rec: Dict) -> Optional[float]:
    return _agg(roic_with_losses(c), rec, "recency_slope", scale=100)


@variable("roiic_wl")
def _roiic_wl(c: Company, rec: Dict) -> Optional[float]:
    """NOPAT gained per dollar of invested capital added (3 transitions), loss years included."""
    ic = c.get("operating_invested_capital_annual")
    if not ic.ok:
        return None
    v = _agg(nopat_with_losses(c), rec, "incremental", base=ic.value, transitions=3, min_transitions=2,
             min_base_growth=0.02)
    return max(-2.0, min(2.0, v)) if v is not None else None
