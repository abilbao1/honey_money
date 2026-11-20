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
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field

from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput


class ScoringStatusEnum(str, Enum):
    FINAL = "FINAL"
    PROVISIONAL = "PROVISIONAL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NOT_APPLICABLE_IN_FAST = "NOT_APPLICABLE_IN_FAST"


class QualitativeValueEnum(str, Enum):
    VERY_STRONG = "VERY_STRONG"
    STRONG = "STRONG"
    MODERATE = "MODERATE"
    WEAK = "WEAK"
    VERY_WEAK = "VERY_WEAK"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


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


class FatalFlawConsequenceEnum(str, Enum):
    COMPONENT_PENALTY = "COMPONENT_PENALTY"
    SCORE_CAP = "SCORE_CAP"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    REJECT_CANDIDATE = "REJECT_CANDIDATE"


class InvestmentDecisionAuthorizationEnum(str, Enum):
    NOT_AUTHORIZED = "NOT_AUTHORIZED"


class ScoringStrategyStatusEnum(str, Enum):
    EVALUATED = "EVALUATED"
    NOT_EVALUATED = "NOT_EVALUATED"


class FastQualitativeAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: QualitativeValueEnum
    confidence: ConfidenceEnum
    evidence_ids: List[str] = Field(default_factory=list)
    justification: str

    def to_score(self, is_risk: bool = False) -> Optional[float]:
        if not self.evidence_ids or self.value == QualitativeValueEnum.INSUFFICIENT_EVIDENCE:
            return None
        if not is_risk:
            mapping = {
                QualitativeValueEnum.VERY_STRONG: 100.0,
                QualitativeValueEnum.STRONG: 80.0,
                QualitativeValueEnum.MODERATE: 60.0,
                QualitativeValueEnum.WEAK: 35.0,
                QualitativeValueEnum.VERY_WEAK: 10.0,
            }
        else:
            # Inverted risk mapping: VERY_WEAK risk = 100, VERY_STRONG risk = 10
            mapping = {
                QualitativeValueEnum.VERY_WEAK: 100.0,
                QualitativeValueEnum.WEAK: 80.0,
                QualitativeValueEnum.MODERATE: 60.0,
                QualitativeValueEnum.STRONG: 35.0,
                QualitativeValueEnum.VERY_STRONG: 10.0,
            }
        return mapping.get(self.value)


class FastScoringMetric(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric_id: str
    value: Optional[float] = None
    raw_score: Optional[float] = None
    weight: float
    weighted_score: Optional[float] = None
    status: ScoringStatusEnum
    confidence: ConfidenceEnum
    source_reference: Optional[str] = None
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)


class FastScoreDimension(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: str
    metrics: Dict[str, FastScoringMetric] = Field(default_factory=dict)
    raw_score: Optional[float] = None
    original_weight: float
    effective_weight: float
    weighted_score: Optional[float] = None
    coverage: float
    diagnostic_partial_score: Optional[float] = None
    status: ScoringStatusEnum
    confidence: ConfidenceEnum
    scoring_rule_ids: List[str] = Field(default_factory=list)
    source_references: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)


class FastCompanyScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimensions: Dict[str, FastScoreDimension]
    pre_constraint_score: Optional[float] = None
    coverage: float
    applicable_weight: float
    missing_inputs: List[str] = Field(default_factory=list)
    reweighting_applied: bool = False
    fatal_flaw_consequences_applied: bool = False
    total_score: Optional[float] = None
    status: ScoringStatusEnum
    confidence: ConfidenceEnum
    critical_dimensions_satisfied: bool
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)


class FastReverseDcfAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_market_enterprise_value: Optional[float] = None
    base_fcff: Optional[float] = None
    wacc: Optional[float] = None
    terminal_growth_rate: Optional[float] = None
    implied_growth: Optional[float] = None
    solver_method: str = "BISECTION"
    solver_interval: List[float] = Field(default_factory=lambda: [-0.50, 1.00])
    iterations: int = 0
    residual: Optional[float] = None
    implied_expectations_status: str
    score: Optional[float] = None
    status: ScoringStatusEnum
    limitations: List[str] = Field(default_factory=list)


class FastInvestmentScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_score_reference: Optional[str] = None
    valuation_reference: Optional[str] = None
    dimensions: Dict[str, FastScoreDimension]
    reverse_dcf: Optional[FastReverseDcfAssessment] = None
    pre_constraint_score: Optional[float] = None
    coverage: float
    applicable_weight: float
    missing_inputs: List[str] = Field(default_factory=list)
    reweighting_applied: bool = False
    fatal_flaw_consequences_applied: bool = False
    total_score: Optional[float] = None
    status: ScoringStatusEnum
    confidence: ConfidenceEnum
    critical_dimensions_satisfied: bool
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)


class FastFatalFlawAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score_family: str  # "COMPANY_SCORE" or "INVESTMENT_SCORE"
    category: str
    status: FatalFlawStatusEnum
    confidence: ConfidenceEnum
    evidence_ids: List[str] = Field(default_factory=list)
    justification: str
    declared_consequence: FatalFlawConsequenceEnum


class FastScoringAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    strategy_classification: str
    scoring_strategy_status: ScoringStrategyStatusEnum
    company_score: Optional[FastCompanyScore] = None
    investment_score: Optional[FastInvestmentScore] = None
    fatal_flaws: List[FastFatalFlawAssessment] = Field(default_factory=list)
    investment_decision_authorization: InvestmentDecisionAuthorizationEnum = (
        InvestmentDecisionAuthorizationEnum.NOT_AUTHORIZED
    )
    recommendation_created: bool = False
    source_integrity_status: str
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)
    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def compute_canonical_content_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_content_hash() == self.artifact_content_hash


class FastScoringReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    fast_scoring_status: str = "COMPLETED"
    strategy: str = "MID_LARGE_CAP_V1"
    policy_id: str
    policy_version: str
    policy_hash: str
    manifest_reference: str
    manifest_hash: str
    entities_evaluated_count: int
    scores_derived_by_python: bool = True
    manual_scores: bool = False
    narrative_scores: bool = False
    fatal_flaw_consequences_applied: bool = False
    investment_decision_authorization: str = "NOT_AUTHORIZED"
    recommendation_created: bool = False
    superseded_reason: Optional[str] = None
    replacement_run_id: Optional[str] = None
    assessments: Dict[str, FastScoringAssessment] = Field(default_factory=dict)
    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastScoringPolicyV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str = "fast_scoring_v1"
    version: str = "1.0.0"
    strategy: str = "MID_LARGE_CAP_V1"
    qualitative_score_mapping: Dict[str, Any]
    company_score_dimensions: List[str]
    company_score_weights: Dict[str, float]
    company_score_critical_dimensions: List[str]
    investment_score_dimensions: List[str]
    investment_score_weights: Dict[str, float]
    investment_score_critical_dimensions: List[str]
    dimension_scoring_rules: Dict[str, Any]
    dimension_metric_weights: Dict[str, Dict[str, float]]
    coverage_rules: Dict[str, Any]
    missing_data_policy: str
    provisional_input_policy: str
    reverse_dcf_rules: Dict[str, Any]
    fatal_flaw_observation_policy: Dict[str, Any]
    score_range: List[int] = Field(default_factory=lambda: [0, 100])
    allow_reweighting: bool = True
    allow_manual_override: bool = False
    allow_narrative_scoring: bool = False
    apply_fatal_flaw_consequences: bool = False
    investment_decision_authorization: str = "NOT_AUTHORIZED"
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastScoringManifestEntity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    strategy_classification: str
    fast_valuation_assessment_reference: str
    fast_valuation_assessment_filesystem_sha256: str
    fast_valuation_assessment_canonical_hash: str
    capital_structure_reference: str
    capital_structure_filesystem_sha256: str
    capital_structure_canonical_hash: str
    historical_fcff_reference: str
    historical_fcff_filesystem_sha256: str
    historical_fcff_canonical_hash: str
    upstream_financial_series_reference: str
    upstream_financial_series_filesystem_sha256: str
    upstream_financial_series_canonical_hash: str
    fast_projection_reference: str
    fast_projection_filesystem_sha256: str
    fast_projection_canonical_hash: str
    qualitative_assessment_reference: Optional[str] = None
    qualitative_assessment_filesystem_sha256: Optional[str] = None
    qualitative_assessment_canonical_hash: Optional[str] = None
    fast_metric_pack_reference: Optional[str] = None
    fast_metric_pack_filesystem_sha256: Optional[str] = None
    fast_metric_pack_canonical_hash: Optional[str] = None


class FastScoringManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_id: str
    version: str
    strategy: str = "MID_LARGE_CAP_V1"
    output_run_id: str
    policy_reference: str
    policy_filesystem_sha256: str
    policy_canonical_hash: str
    entities: List[FastScoringManifestEntity]
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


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
    model_config = ConfigDict(extra="forbid")

    policy_id: str = "fast_scoring_v2"
    version: str = "2.0.0-shadow.1"
    status: str = "SHADOW"
    strategy: str = "MID_LARGE_CAP_V2"
    scope: str = "FAST"
    shadow_iteration: Optional[int] = 4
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
    investment_decision_authorization: str = "NOT_AUTHORIZED"
    fast_routing_policy: str = "UNCHANGED"
    investment_score_policy: str = "UNCHANGED"
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastScoringAssessmentV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    strategy_classification: str
    scoring_strategy_status: ScoringStrategyStatusEnum
    company_score_v1: Optional[FastCompanyScore] = None
    company_score_v2: Optional[FastCompanyScoreV2] = None
    investment_score: Optional[FastInvestmentScore] = None
    fatal_flaws: List[FastFatalFlawAssessment] = Field(default_factory=list)
    investment_decision_authorization: InvestmentDecisionAuthorizationEnum = (
        InvestmentDecisionAuthorizationEnum.NOT_AUTHORIZED
    )
    recommendation_created: bool = False
    source_integrity_status: str
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)
    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def compute_canonical_content_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_content_hash() == self.artifact_content_hash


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
