"""Quality score of a strategy: pillars of metrics, each metric scored 0-100, and multiplicative penalties.

strategy["quality"]:
    recency            weights of the recent years (src/scoring/aggregate.py)
    peers              {"group_by": "industry" | "business_model" | "profile" | "none", "min_group_size": N}
                       (only with peer or blend normalizations)
    business_model     thresholds of the business model classification (see business_model())
    min_pillar_coverage  share of a pillar's weight that must have data for the company to be covered
    pillars            {pillar: {"weight": w, "metrics": {metric: {"weight", "input", "score", "missing"}}}}

A metric is scored ("score"):
    {"normalization": "absolute", "curve": [[x, score], ...]}         fixed curve (linear between points)
    {"normalization": "peer", "higher_is_better": true}               percentile among comparable companies
    {"normalization": "blend", "curve": [...], "higher_is_better": true, "absolute_weight": a}
A metric without value ("missing"):
    "reweight" (default)     its weight goes to the other metrics of its pillar (bounded by min_pillar_coverage)
    {"value": v, "statuses": [...]}   it counts as v when its catalog status is one of `statuses` (default
                             NOT_REPORTED and STALE: the company does not report it): e.g. 0 for the buybacks of a
                             company that does not buy back, or a long runway (NOT_APPLICABLE) for one that does
                             not burn cash

The quality with penalties (src/scoring/penalties.py) is Q × the product of the penalty factors.
"""
from bisect import bisect_left, bisect_right
from typing import Any, Dict, List, Optional

ZERO_STATUSES = ("NOT_REPORTED", "STALE")


def curve(x: float, points: List[List[float]]) -> float:
    """Piecewise linear, flat beyond the first and last points."""
    if x <= points[0][0]:
        return float(points[0][1])
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return float(y0 + (y1 - y0) * (x - x0) / (x1 - x0)) if x1 != x0 else float(y1)
    return float(points[-1][1])


def percentile(x: float, sorted_values: List[float]) -> float:
    """0-100: share of the group below x, ties counted half."""
    n = len(sorted_values)
    lo, hi = bisect_left(sorted_values, x), bisect_right(sorted_values, x)
    return 100.0 * (lo + 0.5 * (hi - lo)) / n if n else 50.0


def business_model(turnover: Optional[float], capex_to_revenue: Optional[float], cfg: Dict[str, Any]) -> str:
    """CAPITAL_INTENSIVE if capex / revenue > capital_intensive_capex_to_revenue; else HIGH_TURNOVER if
    revenue / assets >= high_turnover_min; else ASSET_LIGHT; UNKNOWN without data."""
    if capex_to_revenue is None or turnover is None:
        return "UNKNOWN"
    if capex_to_revenue > cfg["capital_intensive_capex_to_revenue"]:
        return "CAPITAL_INTENSIVE"
    return "HIGH_TURNOVER" if turnover >= cfg["high_turnover_min"] else "ASSET_LIGHT"


def effective_value(inp, spec: Dict[str, Any]) -> Optional[float]:
    value, status, _ = inp
    if value is not None:
        return float(value)
    miss = spec.get("missing", "reweight")
    if isinstance(miss, dict) and status in miss.get("statuses", ZERO_STATUSES):
        return float(miss["value"])
    return None


class PeerTable:
    """Sorted values of every metric, by comparison group and for the whole universe of the strategy."""

    def __init__(self, rows: List[Dict[str, Any]], quality: Dict[str, Any]):
        peers = quality.get("peers") or {"group_by": "none", "min_group_size": 0}   # only absolute curves
        self.group_by = peers["group_by"]
        self.min_size = peers["min_group_size"]
        self.by_group: Dict[str, Dict[str, List[float]]] = {}
        self.universe: Dict[str, List[float]] = {}
        for pillar in quality["pillars"].values():
            for mid, spec in pillar["metrics"].items():
                if spec["score"]["normalization"] == "absolute":
                    continue
                for r in rows:
                    v = effective_value(r["inputs"][mid], spec)
                    if v is None:
                        continue
                    self.universe.setdefault(mid, []).append(v)
                    self.by_group.setdefault(self.group(r), {}).setdefault(mid, []).append(v)
        for d in [self.universe] + list(self.by_group.values()):
            for k in d:
                d[k].sort()

    def group(self, row: Dict[str, Any]) -> str:
        return "ALL" if self.group_by == "none" else str(row["classification"][self.group_by])

    def values(self, row: Dict[str, Any], mid: str):
        g = self.group(row)
        vals = self.by_group.get(g, {}).get(mid, [])
        if len(vals) >= self.min_size:
            return vals, g
        return self.universe.get(mid, []), "ALL"


def score_metric(x: float, spec: Dict[str, Any], peers: PeerTable, row: Dict[str, Any], mid: str):
    s = spec["score"]
    kind = s["normalization"]
    if kind == "absolute":
        return curve(x, s["curve"]), None
    vals, group = peers.values(row, mid)
    pct = percentile(x, vals)
    if not s.get("higher_is_better", True):
        pct = 100.0 - pct
    if kind == "peer":
        return pct, group
    a = s["absolute_weight"]
    return a * curve(x, s["curve"]) + (1.0 - a) * pct, group


def score(row: Dict[str, Any], quality: Dict[str, Any], peers: PeerTable) -> Dict[str, Any]:
    """Pillars and quality (before penalties) of one company."""
    min_cov = quality["min_pillar_coverage"]
    pillars, covered = {}, True
    for pid, pillar in quality["pillars"].items():
        total = sum(m["weight"] for m in pillar["metrics"].values())
        metrics, acc, used = {}, 0.0, 0.0
        for mid, spec in pillar["metrics"].items():
            inp = row["inputs"][mid]
            x = effective_value(inp, spec)
            rec = {"value": inp[0], "status": inp[1], "note": inp[2], "weight": spec["weight"], "score": None}
            if x is not None:
                sc, group = score_metric(x, spec, peers, row, mid)
                rec.update(score=round(sc, 2), value_used=x, peer_group=group)
                acc += spec["weight"] * sc
                used += spec["weight"]
            metrics[mid] = rec
        coverage = used / total if total else 0.0
        ok = coverage >= min_cov
        covered = covered and ok
        pillars[pid] = {"score": round(acc / used, 2) if used else None, "coverage": round(coverage, 3),
                        "covered": ok, "weight": pillar["weight"], "metrics": metrics}
    scored = [(p["weight"], p["score"]) for p in pillars.values() if p["score"] is not None]
    w = sum(x for x, _ in scored)
    q = round(sum(x * s for x, s in scored) / w, 2) if w else None
    return {"quality_before_penalties": q, "covered": covered, "pillars": pillars}
