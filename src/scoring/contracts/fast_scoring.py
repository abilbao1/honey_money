"""Fast Scoring Contracts v1 (Mid/Large Cap).

Defines typed models, enums, policies, manifests, and validation containers for:
- Fast Scoring v1 under MID_LARGE_CAP_V1 strategy.
- Orthogonal Company Score and Investment Score.
- Piecewise linear interpolation rules.
- Pure mechanical qualitative mapping.
- Reverse DCF bisection assessment.
- Fatal flaw observation contract (without decision consequences in v1).
- Canonical hash calculation and verification.
- Invariants: sum(weights) == 1.0, 0 <= score <= 100, zero ticker logic.
"""

import hashlib
import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field

from src.scoring.contracts.historical_consumption import HistoricalFinancialSeriesInput


class ScoringStatusEnum(str, Enum):
    FINAL = "FINAL"
    PROVISIONAL = "PROVISIONAL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NOT_APPLICABLE_IN_FAST = "NOT_APPLICABLE_IN_FAST"


class ConfidenceEnum(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INSUFFICIENT = "INSUFFICIENT"


class FatalFlawStatusEnum(str, Enum):
    PRESENT = "PRESENT"
    NOT_PRESENT = "NOT_PRESENT"
    UNRESOLVED = "UNRESOLVED"
    NOT_ASSESSED = "NOT_ASSESSED"


class ComponentStatusEnum(str, Enum):
    IMPLEMENTED_VALID = "IMPLEMENTED_VALID"
    IMPLEMENTED_PROVISIONAL = "IMPLEMENTED_PROVISIONAL"
    IMPLEMENTED_UNRELIABLE = "IMPLEMENTED_UNRELIABLE"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    NOT_IMPLEMENTED_OUT_OF_SCOPE_FOR_FAST_PRIMARY = "NOT_IMPLEMENTED_OUT_OF_SCOPE_FOR_FAST_PRIMARY"
    NOT_EVALUATED_PRIMARY = "NOT_EVALUATED_PRIMARY"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    POLICY_TREATMENT_UNDEFINED = "POLICY_TREATMENT_UNDEFINED"
    AVAILABLE_VALID = "AVAILABLE_VALID"
    AVAILABLE_PROVISIONAL = "AVAILABLE_PROVISIONAL"
    NOT_DISCLOSED = "NOT_DISCLOSED"
    NOT_APPLICABLE_TO_REPORTING_MODEL = "NOT_APPLICABLE_TO_REPORTING_MODEL"
    ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED = "ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED"
    NOT_APPLICABLE_TO_BUSINESS_MODEL = "NOT_APPLICABLE_TO_BUSINESS_MODEL"
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"
    UNRELIABLE = "UNRELIABLE"
    DIAGNOSTIC_ONLY = "DIAGNOSTIC_ONLY"
    INFORMATIONAL_ONLY = "INFORMATIONAL_ONLY"


class FastScoringMetricV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    component_id: str
    dimension_id: str
    input_value: Optional[Any] = None
    input_status: str
    raw_score_0_10: Optional[float] = None
    raw_score_0_100: Optional[float] = None
    component_score: Optional[float] = None
    weight_in_dimension: float
    overall_weight: float
    weighted_contribution: float
    coverage_contribution: float
    status: ComponentStatusEnum
    confidence: ConfidenceEnum
    curve_version: Optional[str] = None
    is_provisional: bool = False
    scoring_eligibility: bool = True
    applicability_status: Optional[str] = None
    component_status_reason: Optional[str] = None
    evidence_status: Optional[str] = None
    evidence_ledger_hash: Optional[str] = None
    debt_reconciliation_status: Optional[str] = None
    interest_semantics_status: Optional[str] = None
    redistributed_weight: Optional[float] = None
    redistribution_reason: Optional[str] = None
    input_provenance: str = "DIRECTLY_REPORTED"
    warnings: List[str] = Field(default_factory=list)
    lineage: Dict[str, Any] = Field(default_factory=dict)
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)


class FastScoreDimensionV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension_id: str
    dimension_weight: float
    raw_dimension_score: Optional[float] = None
    weighted_score: float
    coverage: float
    validated_coverage: float
    provisional_coverage: float
    not_applicable_coverage: float = 0.0
    missing_coverage: float = 0.0
    metrics: Dict[str, FastScoringMetricV2] = Field(default_factory=dict)
    status: ScoringStatusEnum
    confidence: ConfidenceEnum
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)


class FastCompanyScoreV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimensions: Dict[str, FastScoreDimensionV2]
    company_score_v2_shadow_raw: float
    company_score_v2_raw_observed: float
    company_score_v2_comparability_adjusted: float
    company_score_v2_reporting_model_adjusted_sensitivity: float = 0.0
    company_score_v2_full_redistribution_diagnostic: Optional[float] = None
    company_score_v2_capped_partial_redistribution: Optional[float] = None
    unallocated_reporting_model_weight: float = 0.0
    score_weight_set_b1: float
    score_weight_set_b2: float
    company_score_v2_validated_coverage: float
    company_score_v2_provisional_coverage: float
    company_score_v2_total_coverage: float
    not_applicable_coverage: float = 0.0
    not_separately_reported_coverage: float = 0.0
    missing_coverage: float = 0.0
    stale_input_coverage: float = 0.0
    company_score_v2_coverage_normalized_diagnostic: float
    status: str = "SHADOW"
    strategy: str = "MID_LARGE_CAP_V2"
    policy_id: str = "fast_scoring_v2"
    policy_version: str = "2.0.0-shadow.1"
    shadow_iteration: int = 3
    primary_weight_set: str = "B1"
    input_series_end_date: Optional[str] = None
    reweighting_applied: bool = False
    largest_component_contribution: Dict[str, Any] = Field(default_factory=dict)
    largest_dimension_contribution: Dict[str, Any] = Field(default_factory=dict)
    top_3_component_share: Dict[str, Any] = Field(default_factory=dict)
    quantitative_input_share: float = 1.0
    qualitative_input_share: float = 0.0
    provisional_input_share: float = 0.0
    directly_reported_input_share: float = 0.0
    deterministically_calculated_input_share: float = 0.0
    provisional_policy_input_share: float = 0.0
    primary_filing_fact_input_share: float = 1.0
    direct_single_fact_metric_share: float = 0.0
    multi_fact_deterministic_metric_share: float = 0.0
    qualitative_judgment_share: float = 0.0
    curve_c1_score: Optional[float] = None
    curve_c2_score: Optional[float] = None
    cash_conversion_numerator: str = "operating_cash_flow"
    cash_conversion_denominator: str = "operating_income"
    cash_conversion_period_method: str = "MEDIAN_VALID_ANNUAL_PERIODS"
    cash_conversion_periods_requested: int = 0
    cash_conversion_periods_valid: int = 0
    cash_conversion_periods_excluded: List[Any] = Field(default_factory=list)
    cash_conversion_status: str = "AVAILABLE"
    cash_conversion_regression_root_cause: Optional[str] = None
    previous_source_field: Optional[str] = None
    current_source_field: Optional[str] = None
    mapping_correction: Optional[str] = None
    affected_artifacts: List[str] = Field(default_factory=list)
    share_series_status: Optional[str] = None
    split_ratio: Optional[float] = None
    split_effective_date: Optional[str] = None
    selected_series: Optional[str] = None
    raw_reported_shares: Optional[float] = None
    split_adjustment_factor: Optional[float] = None
    adjusted_shares: Optional[float] = None
    comparative_fact_already_adjusted: Optional[bool] = None
    double_adjustment_prevented: Optional[bool] = None
    metric_recency_status: Optional[str] = None
    stale_metric_warning: Optional[str] = None
    previous_metric_window: Optional[str] = None
    corrected_metric_window: Optional[str] = None
    mcft_refresh_metrics_delta: Dict[str, Any] = Field(default_factory=dict)
    cash_conversion_of_growth_status: Optional[str] = None
    accounting_integrity_status: Optional[str] = None
    accounting_integrity_curve_version: str = "v2_adverse_discriminating"
    lookback_period: int = 5
    facts_checked: List[str] = Field(default_factory=list)
    missing_checks: List[str] = Field(default_factory=list)
    missing_components: List[str] = Field(default_factory=list)
    blocking_components: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastScoringPolicyV2(BaseModel):
    """FAST scoring policy (config/policies/fast_scoring.json)."""

    model_config = ConfigDict(extra="forbid")

    policy_id: str = "fast_scoring"
    version: str = "2.1.1"
    strategy: str = "MID_LARGE_CAP_V2"
    scope: str = "FAST"
    primary_governance_variant: Optional[str] = "NON_OVERLAPPING"
    primary_cash_conversion_method: Optional[str] = "WORKING_CAPITAL_ADJUSTED"
    company_score_dimensions: List[str]
    company_score_weights: Dict[str, float]
    candidate_alternatives: Dict[str, Any] = Field(default_factory=dict)
    dimension_metric_weights: Dict[str, Dict[str, float]]
    diagnostic_inputs: Dict[str, str] = Field(default_factory=dict)
    excluded_layer2_signals: List[str] = Field(default_factory=list)
    component_status_declarations: Dict[str, str] = Field(default_factory=dict)
    dimension_scoring_rules: Dict[str, Any]
    missing_data_policy: str = "NO_RENORMALIZATION_ZERO_CONTRIBUTION"
    score_range: List[int] = Field(default_factory=lambda: [0, 100])
    allow_reweighting: bool = False
    allow_manual_override: bool = False
    allow_narrative_scoring: bool = False


class FastScoringEntityInput(BaseModel):
    """Everything the FAST scoring engine reads for one company."""

    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    strategy_classification: str
    financial_series: Optional[HistoricalFinancialSeriesInput] = None
    fast_metric_pack: Optional[Dict[str, Any]] = None
    accounting_integrity_evidence: Optional[Dict[str, Any]] = None
    source_references: Dict[str, str] = Field(default_factory=dict)
    source_hashes: Dict[str, str] = Field(default_factory=dict)
