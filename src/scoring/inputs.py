"""The numbers the score of a strategy reads, computed for one company of the catalog (in the workers).

An input is named in the strategy as
    {"metric": "<catalog metric>"}                                   a value of the catalog
    {"series": "<catalog annual series>", "aggregate": "<name>",     a series of fiscal years made one number
     "base": "<catalog annual series>", "params": {...}}             (src/scoring/aggregate.py)
A yield of the valuation may read another metric for some sector profiles ("by_profile": {"COMMODITY,CYCLICAL":
"<catalog metric>" or null = not used for those profiles}).
Every input of the quality, the penalties and the valuation is computed for every company that passes the
hygiene of the strategy: they are the comparison group of the percentiles and of the price regression.
"""
from typing import Any, Dict, Iterable, Optional, Tuple

from src.financials.catalog import NOT_APPLICABLE, NOT_COMPUTABLE, OK
from src.scoring.aggregate import AGGREGATES

Input = Tuple[Any, str, str]  # (value, catalog status, note)


def specs(strategy: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """{input id: spec} of a strategy (quality metrics, penalties with an input, valuation)."""
    out: Dict[str, Dict[str, Any]] = {}
    for pillar in strategy["quality"]["pillars"].values():
        for mid, m in pillar["metrics"].items():
            out[mid] = m["input"]
    for p in strategy.get("penalties", {}).get("rules", []):
        if "input" in p:
            out[f"penalty:{p['id']}"] = p["input"]
    val = strategy["valuation"]
    for yid, y in val["yields"].items():
        out[f"yield:{yid}"] = {k: y[k] for k in ("metric", "by_profile") if k in y}
    if "ev_floor_to_market_cap" in val:
        out["valuation:enterprise_value"] = {"metric": "enterprise_value"}
        out["valuation:market_cap"] = {"metric": "market_cap"}
    rel = val.get("relative")
    if rel:
        out["relative:multiple"] = {"metric": rel["multiple"]}
    return out


def catalog_names(spec: Dict[str, Any]) -> Iterable[str]:
    for key in ("metric", "series", "base"):
        if key in spec:
            yield spec[key]
    yield from (m for m in spec.get("by_profile", {}).values() if m)


def _for_profile(spec: Dict[str, Any], profile: str) -> Optional[Dict[str, Any]]:
    for key, metric in spec.get("by_profile", {}).items():
        if profile in key.split(","):
            return {"metric": metric} if metric else None
    return spec


def compute(c, spec: Dict[str, Any], recency: Dict[str, Any], profile: str = "DEFAULT") -> Input:
    spec = _for_profile(spec, profile)
    if spec is None:
        return (None, NOT_APPLICABLE, f"not used for profile {profile}")
    if "metric" in spec:
        v = c.get(spec["metric"])
        return (v.value if v.ok else None, v.status, v.note)
    v = c.get(spec["series"])
    if not v.ok:
        return (None, v.status, v.note)
    kwargs = dict(spec.get("params", {}))
    if "base" in spec:
        b = c.get(spec["base"])
        if not b.ok:
            return (None, b.status, b.note)
        kwargs["base"] = b.value
    value, note = AGGREGATES[spec["aggregate"]](v.value, recency, **kwargs)
    return (value, OK if value is not None else NOT_COMPUTABLE, note)


def compute_all(c, strategy_specs: Dict[str, Dict[str, Any]], recency: Dict[str, Any],
                profile: str = "DEFAULT") -> Dict[str, Input]:
    return {k: compute(c, s, recency, profile) for k, s in strategy_specs.items()}
