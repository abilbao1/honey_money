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
