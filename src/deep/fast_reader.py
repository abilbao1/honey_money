"""Read the result of one FAST run as DEEP's input.

Opens <run_dir>/company_scores.json (written by `federales score`) and returns, per
company, the statuses, scores, dimensions and components exactly as FAST wrote them.
Nothing is recalculated, defaulted or repaired, and no FAST code is imported.
"""
import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, Mapping, Optional, Tuple

DIMENSIONS = {
    "D1": "GROWTH_QUALITY_AND_PERSISTENCE",
    "D2": "OPERATING_ECONOMICS_AND_VALUE_CAPTURE",
    "D3": "FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY",
    "D4": "GOVERNANCE_EXECUTION_AND_RISK",
}


@dataclass(frozen=True)
class FastComponent:
    dimension: str
    component_id: str
    status: str
    score: Optional[float]
    input_value: Any
    weight: Optional[float]
    weighted_contribution: Optional[float]
    status_reason: Optional[str]


@dataclass(frozen=True)
class FastCompanyResult:
    cik: str
    ticker: str
    name: str
    data_cutoff: str
    strategy: str
    policy_version: str
    result_status: str
    population_bucket: str
    coverage_tier: str
    deep_selected: bool
    deep_selection_reason: str
    score_primary: Optional[float]
    score_sensitivity: Optional[float]
    dimension_scores: Mapping[str, Optional[float]]
    validated_coverage: Optional[float]
    activation_eligible_coverage: Optional[float]
    distress_status: Optional[str]
    blocking_reason: Optional[str]
    warnings: Tuple[str, ...]
    components: Tuple[FastComponent, ...]
    record: Mapping[str, Any]

    @property
    def is_scored(self) -> bool:
        return self.result_status == "SCORED"


def _components(record: Dict[str, Any]) -> Tuple[FastComponent, ...]:
    dims = (record.get("detailed_evaluation") or {}).get("dimensions") or {}
    out = []
    for dim_name, dim in dims.items():
        for comp_id, comp in (dim.get("metrics") or {}).items():
            out.append(FastComponent(
                dimension=dim_name,
                component_id=comp.get("component_id") or comp_id,
                status=str(comp.get("status")),
                score=comp.get("component_score"),
                input_value=comp.get("input_value"),
                weight=comp.get("overall_weight", comp.get("weight")),
                weighted_contribution=comp.get("weighted_contribution"),
                status_reason=comp.get("component_status_reason"),
            ))
    return tuple(out)


def _warnings(raw: Any) -> Tuple[str, ...]:
    if isinstance(raw, list):
        return tuple(str(w) for w in raw)
    if isinstance(raw, str) and raw.strip():
        try:
            return tuple(str(w) for w in json.loads(raw))
        except ValueError:
            return (raw,)
    return ()


def _company(record: Dict[str, Any], payload: Dict[str, Any]) -> FastCompanyResult:
    return FastCompanyResult(
        cik=str(record["cik"]).zfill(10),
        ticker=record.get("canonical_ticker") or "",
        name=record.get("legal_entity_name") or "",
        data_cutoff=record.get("data_cutoff") or payload.get("data_cutoff", ""),
        strategy=payload.get("strategy") or record.get("strategy_id", ""),
        policy_version=record.get("policy_version") or payload.get("policy_version", ""),
        result_status=record.get("result_status", ""),
        population_bucket=record.get("population_bucket", ""),
        coverage_tier=record.get("coverage_tier", ""),
        deep_selected=bool(record.get("deep_selected", False)),
        deep_selection_reason=record.get("deep_selection_reason") or "",
        score_primary=record.get("score_primary"),
        score_sensitivity=record.get("score_sensitivity"),
        dimension_scores=MappingProxyType({DIMENSIONS[k]: record.get(k) for k in DIMENSIONS}),
        validated_coverage=record.get("validated_coverage"),
        activation_eligible_coverage=record.get("activation_eligible_coverage"),
        distress_status=record.get("distress_status"),
        blocking_reason=record.get("blocking_reason"),
        warnings=_warnings(record.get("warnings")),
        components=_components(record),
        record=MappingProxyType(record),
    )


class FastRun:
    """All company results of one FAST run directory."""

    def __init__(self, run_dir: str):
        self.run_dir = Path(run_dir)
        path = self.run_dir / "company_scores.json"
        if not path.is_file():
            raise FileNotFoundError(f"{path} not found; run `federales score` first")
        payload = json.loads(path.read_text(encoding="utf-8"))
        self.data_cutoff: str = payload.get("data_cutoff", "")
        self.strategy: str = payload.get("strategy", "")
        self.policy_version: str = payload.get("policy_version", "")
        self.counts: Mapping[str, int] = MappingProxyType(payload.get("counts", {}))
        self.companies: Dict[str, FastCompanyResult] = {}
        for rec in payload.get("scores", []):
            res = _company(rec, payload)
            if res.cik in self.companies:
                raise ValueError(f"Duplicate CIK {res.cik} in {path}")
            self.companies[res.cik] = res

    def get(self, key: str) -> FastCompanyResult:
        """Look up a company by CIK (any zero padding) or ticker."""
        key = str(key).strip()
        if key.isdigit() and key.zfill(10) in self.companies:
            return self.companies[key.zfill(10)]
        for res in self.companies.values():
            if res.ticker.upper() == key.upper():
                return res
        raise KeyError(f"{key!r} is not in run {self.run_dir.name}")

    def scored(self) -> Tuple[FastCompanyResult, ...]:
        return tuple(r for r in self.companies.values() if r.is_scored)

    def deep_selected(self) -> Tuple[FastCompanyResult, ...]:
        """Companies the strategy sends to DEEP (deep_selection of the strategy file)."""
        return tuple(r for r in self.companies.values() if r.deep_selected)


def read_fast_run(run_dir: str) -> FastRun:
    return FastRun(run_dir)
