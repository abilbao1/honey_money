"""Recency weighting of multi-year metrics (policy section `recency_weighting`).

Recent years weigh more. Weights are given most recent first in the policy; every helper
takes chronological series (oldest first) and uses only the most recent values that have a
weight. When fewer values are available, the weights of those values are renormalized.
"""

import math
from datetime import date
from typing import List, Optional, Sequence, Tuple


def _policy() -> dict:
    from src.scoring.policy import load_policy

    return load_policy().recency_weighting


def chronological_weights(base_most_recent_first: Sequence[float], n: int) -> List[float]:
    """Normalized weights for the last n values of a chronological series (oldest first)."""
    w = list(base_most_recent_first[: max(0, n)])
    total = sum(w)
    if not w or total <= 0:
        return []
    return [x / total for x in reversed(w)]


def _last_valid(values: Sequence[Optional[float]], k: int) -> List[float]:
    """The values (not None) among the last k positions of the series, in order."""
    return [v for v in list(values)[-k:] if v is not None]


def weighted_mean(values: Sequence[Optional[float]], kind: str = "period") -> Optional[float]:
    """Recency-weighted mean of the last values (period or transition weights)."""
    base = _policy()[f"{kind}_weights"]
    window = list(values)[-len(base):]
    pairs = [(i, v) for i, v in enumerate(window) if v is not None]
    if not pairs:
        return None
    # Missing years are dropped and the remaining weights renormalized.
    raw = list(reversed(base[: len(window)]))
    total = sum(raw[i] for i, _ in pairs)
    return sum(raw[i] * v for i, v in pairs) / total


def weighted_share(flags: Sequence[Optional[bool]], kind: str = "transition") -> Optional[float]:
    """Recency-weighted share of True among the last flags."""
    return weighted_mean([None if f is None else (1.0 if f else 0.0) for f in flags], kind)


def weighted_ratio(numerators: Sequence[Optional[float]], denominators: Sequence[Optional[float]]) -> Optional[float]:
    """sum(w * num) / sum(w * den) over the last periods where both exist."""
    base = _policy()["period_weights"]
    nums, dens = list(numerators)[-len(base):], list(denominators)[-len(base):]
    raw = list(reversed(base[: len(nums)]))
    pairs = [(raw[i], n, d) for i, (n, d) in enumerate(zip(nums, dens)) if n is not None and d is not None]
    den = sum(w * d for w, _, d in pairs)
    if not pairs or den == 0:
        return None
    return sum(w * n for w, n, _ in pairs) / den


def weighted_cv(values: Sequence[Optional[float]]) -> Optional[float]:
    """Weighted standard deviation over |weighted mean| of the last periods."""
    base = _policy()["period_weights"]
    window = list(values)[-len(base):]
    raw = list(reversed(base[: len(window)]))
    pairs = [(raw[i], v) for i, v in enumerate(window) if v is not None]
    if len(pairs) < 2:
        return None
    total = sum(w for w, _ in pairs)
    mu = sum(w * v for w, v in pairs) / total
    if mu == 0:
        return None
    var = sum(w * (v - mu) ** 2 for w, v in pairs) / total
    return math.sqrt(var) / abs(mu)


def weighted_slope(values: Sequence[Optional[float]]) -> Optional[float]:
    """Weighted least-squares slope of the last periods against the year index (units per year)."""
    base = _policy()["period_weights"]
    window = list(values)[-len(base):]
    raw = list(reversed(base[: len(window)]))
    pts = [(raw[i], float(i), v) for i, v in enumerate(window) if v is not None]
    if len(pts) < 2:
        return None
    total = sum(w for w, _, _ in pts)
    xb = sum(w * x for w, x, _ in pts) / total
    yb = sum(w * y for w, _, y in pts) / total
    den = sum(w * (x - xb) ** 2 for w, x, _ in pts)
    if den == 0:
        return None
    return sum(w * (x - xb) * (y - yb) for w, x, y in pts) / den


def blended_cagr(values: Sequence[Optional[float]], dates: Sequence[str]) -> Tuple[Optional[float], dict]:
    """Blend of CAGRs ending in the latest period over the spans of the policy (years -> weight).

    Spans whose start or end value is missing or non-positive are left out and the other
    span weights renormalized. Elapsed time uses the real period end dates.
    """
    spans = _policy()["cagr_span_weights"]
    n = len(values)
    end_v, end_d = (values[-1], dates[-1]) if n else (None, None)
    found = {}
    for years, w in spans:
        k = int(years)
        if k >= n or end_v is None or end_v <= 0:
            continue
        start_v = values[-1 - k]
        if start_v is None or start_v <= 0:
            continue
        elapsed = (date.fromisoformat(end_d[:10]) - date.fromisoformat(dates[-1 - k][:10])).days / 365.2425
        if elapsed <= 0:
            continue
        found[k] = ((end_v / start_v) ** (1.0 / elapsed) - 1.0, float(w))
    if not found:
        return None, {}
    total = sum(w for _, w in found.values())
    value = sum(c * w for c, w in found.values()) / total
    return value, {f"{k}Y": round(c, 6) for k, (c, _) in found.items()}


def drawdown_events(values: Sequence[Optional[float]]) -> List[Tuple[float, int]]:
    """(drawdown from the running peak, years since that year) for every year below its peak."""
    vals = [v for v in values if v is not None]
    events, peak = [], None
    for i, v in enumerate(vals):
        if peak is None or v > peak:
            peak = v
        elif peak > 0 and v < peak:
            events.append(((peak - v) / peak, len(vals) - 1 - i))
    return events


def drawdown_decay(years_since: int) -> float:
    """Weight of a drawdown that happened years_since years ago (1 for the latest year)."""
    p = _policy()
    return max(p["drawdown_min_factor"], 1.0 - p["drawdown_decay_per_year"] * years_since)
