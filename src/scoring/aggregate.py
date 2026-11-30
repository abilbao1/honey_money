"""How a series of fiscal years becomes one number, with the recency weights of the strategy.

A series is the value of an ANNUAL_SERIES metric of the catalog: [(fiscal year, end, value)], latest first.
`recency` (strategy.quality.recency):
    period_weights       weights of the levels, most recent year first (renormalized over the years with data)
    transition_weights   weights of the year-on-year changes, most recent first
    cagr_span_weights    [[years, weight], ...] of the blended CAGR
    drawdown_decay_per_year, drawdown_min_factor   how a fall in revenue loses weight with its age

Each aggregate returns (value, note); value None when it cannot be computed (the note says why).
"""
import math
from datetime import date
from typing import Callable, Dict, List, Optional, Sequence, Tuple

Series = Sequence[Tuple[int, str, Optional[float]]]
Result = Tuple[Optional[float], str]


def _chrono(series: Series) -> List[Tuple[str, Optional[float]]]:
    """(end, value), oldest first."""
    return [(end, v) for _, end, v in reversed(list(series))]


def _weights(base: Sequence[float], n: int) -> List[float]:
    """Weights for the last n positions of a chronological list (oldest first), not normalized."""
    return list(reversed(list(base[:n])))


def _weighted(values: List[Optional[float]], base: Sequence[float]) -> List[Tuple[float, float]]:
    window = values[-len(base):]
    w = _weights(base, len(window))
    return [(wi, v) for wi, v in zip(w, window) if v is not None]


def latest(series: Series, rec: Dict, **_) -> Result:
    v = series[0][2] if series else None
    return v, "" if v is not None else "latest fiscal year without value"


def recency_mean(series: Series, rec: Dict, **_) -> Result:
    pairs = _weighted([v for _, v in _chrono(series)], rec["period_weights"])
    if not pairs:
        return None, "no year with value"
    total = sum(w for w, _ in pairs)
    return sum(w * v for w, v in pairs) / total, f"{len(pairs)} years"


def recency_cv(series: Series, rec: Dict, **_) -> Result:
    """Weighted standard deviation over |weighted mean| (volatility of a level, e.g. the operating margin)."""
    pairs = _weighted([v for _, v in _chrono(series)], rec["period_weights"])
    if len(pairs) < 2:
        return None, "fewer than 2 years"
    total = sum(w for w, _ in pairs)
    mu = sum(w * v for w, v in pairs) / total
    if mu == 0:
        return None, "zero mean"
    var = sum(w * (v - mu) ** 2 for w, v in pairs) / total
    return math.sqrt(var) / abs(mu), f"{len(pairs)} years"


def recency_slope(series: Series, rec: Dict, scale: float = 1.0, **_) -> Result:
    """Weighted least-squares slope per year (scale 100: percentage points per year)."""
    values = [v for _, v in _chrono(series)]
    window = values[-len(rec["period_weights"]):]
    w = _weights(rec["period_weights"], len(window))
    pts = [(wi, float(i), v) for i, (wi, v) in enumerate(zip(w, window)) if v is not None]
    if len(pts) < 2:
        return None, "fewer than 2 years"
    total = sum(p[0] for p in pts)
    xb = sum(wi * x for wi, x, _ in pts) / total
    yb = sum(wi * y for wi, _, y in pts) / total
    den = sum(wi * (x - xb) ** 2 for wi, x, _ in pts)
    if den == 0:
        return None, "no spread in years"
    return scale * sum(wi * (x - xb) * (y - yb) for wi, x, y in pts) / den, f"{len(pts)} years"


def cagr_blend(series: Series, rec: Dict, **_) -> Result:
    """Blend of the CAGRs that end in the latest year, over the spans of cagr_span_weights; spans with a
    missing or non-positive start are left out and the other weights renormalized."""
    ch = _chrono(series)
    if not ch or ch[-1][1] is None or ch[-1][1] <= 0:
        return None, "latest year missing or not positive"
    end_d, end_v = ch[-1]
    found = []
    for years, w in rec["cagr_span_weights"]:
        k = int(years)
        if k >= len(ch):
            continue
        start_d, start_v = ch[-1 - k]
        if start_v is None or start_v <= 0:
            continue
        elapsed = (date.fromisoformat(end_d[:10]) - date.fromisoformat(start_d[:10])).days / 365.2425
        if elapsed > 0:
            found.append(((end_v / start_v) ** (1.0 / elapsed) - 1.0, float(w), k))
    if not found:
        return None, "no span with positive start and end"
    total = sum(w for _, w, _ in found)
    return sum(c * w for c, w, _ in found) / total, "spans " + ",".join(f"{k}y" for *_, k in found)


def growth_share(series: Series, rec: Dict, min_transitions: int = 1, **_) -> Result:
    """Recency-weighted share of years in which the value grew."""
    vals = [v for _, v in _chrono(series)]
    flags = [None if (a is None or b is None or a <= 0) else (1.0 if b > a else 0.0) for a, b in zip(vals, vals[1:])]
    pairs = _weighted(flags, rec["transition_weights"])
    if len(pairs) < min_transitions:
        return None, f"fewer than {min_transitions} year-on-year changes"
    total = sum(w for w, _ in pairs)
    return sum(w * v for w, v in pairs) / total, f"{len(pairs)} changes"


def mean_change(series: Series, rec: Dict, **_) -> Result:
    """Recency-weighted mean of the year-on-year relative changes (e.g. of the diluted share count)."""
    vals = [v for _, v in _chrono(series)]
    ch = [None if (a is None or b is None or a <= 0) else b / a - 1.0 for a, b in zip(vals, vals[1:])]
    pairs = _weighted(ch, rec["transition_weights"])
    if not pairs:
        return None, "no year-on-year change"
    total = sum(w for w, _ in pairs)
    return sum(w * v for w, v in pairs) / total, f"{len(pairs)} changes"


def change_std(series: Series, rec: Dict, min_transitions: int = 3, **_) -> Result:
    """Standard deviation of the year-on-year relative changes (volatility of growth); years with a missing or
    non-positive value are left out."""
    vals = [v for _, v in _chrono(series)]
    ch = [b / a - 1.0 for a, b in zip(vals, vals[1:]) if a is not None and b is not None and a > 0 and b > 0]
    if len(ch) < min_transitions:
        return None, f"fewer than {min_transitions} year-on-year changes"
    m = sum(ch) / len(ch)
    return math.sqrt(sum((x - m) ** 2 for x in ch) / len(ch)), f"{len(ch)} changes"


def decayed_drawdown(series: Series, rec: Dict, **_) -> Result:
    """Largest fall from the running peak, each weighted by its age (1 for the latest year, minus
    drawdown_decay_per_year per year, never below drawdown_min_factor). 0 = never fell."""
    vals = [v for _, v in _chrono(series) if v is not None]
    if len(vals) < 2:
        return None, "fewer than 2 years"
    worst, peak = 0.0, None
    for i, v in enumerate(vals):
        if peak is None or v > peak:
            peak = v
        elif peak > 0 and v < peak:
            age = len(vals) - 1 - i
            factor = max(rec["drawdown_min_factor"], 1.0 - rec["drawdown_decay_per_year"] * age)
            worst = max(worst, (peak - v) / peak * factor)
    return worst, f"{len(vals)} years"


def incremental(series: Series, rec: Dict, base: Series = (), transitions: int = 4, min_transitions: int = 2,
                min_base_growth: float = 0.0, **_) -> Result:
    """Recency-weighted change of the series over the weighted change of `base` in the last transitions
    (e.g. operating cash flow gained per dollar of revenue gained). Not computed when `base` did not grow
    at least min_base_growth of its starting value."""
    num = dict((end, v) for end, v in _chrono(series))
    den = _chrono(base)
    pairs = [(den[i - 1], den[i]) for i in range(1, len(den))][-transitions:]
    if len(pairs) < min_transitions:
        return None, f"fewer than {min_transitions} transitions"
    w = _weights(rec["transition_weights"], len(pairs))
    dn = dd = 0.0
    for wi, ((e0, b0), (e1, b1)) in zip(w, pairs):
        n0, n1 = num.get(e0), num.get(e1)
        if None in (b0, b1, n0, n1):
            return None, "a year without value in the window"
        dn += wi * (n1 - n0)
        dd += wi * (b1 - b0)
    start = pairs[0][0][1]
    total = sum(w)
    if dd <= 0 or (start and start > 0 and dd / total / start < min_base_growth):
        return None, "base did not grow enough"
    return dn / dd, f"{len(pairs)} transitions"


AGGREGATES: Dict[str, Callable[..., Result]] = {
    "latest": latest, "recency_mean": recency_mean, "recency_cv": recency_cv, "recency_slope": recency_slope,
    "cagr_blend": cagr_blend, "growth_share": growth_share, "mean_change": mean_change, "change_std": change_std,
    "decayed_drawdown": decayed_drawdown, "incremental": incremental,
}
