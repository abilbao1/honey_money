from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator

class EconomicMoatSignal(BaseModel):
    signal: str
    persistence: str
    economic_capture: str
    threat: str

class BusinessContext(BaseModel):
    revenue_drivers: List[str]
    margin_drivers: List[str]
    economic_moat_signals: List[str]
    competitive_trajectory: str

class SectorContext(BaseModel):
    market_structure: str
    market_growth_context: str
    penetration_context: str
    regulatory_context: str
    technology_context: str

class MaterialDevelopment(BaseModel):
    event: str
    event_date: str
    source: str
    confirmed: bool
    materiality: str

class ContextAssessment(BaseModel):
    main_supporting_factors: List[str]
    main_limiting_factors: List[str]
    critical_unknowns: List[str]

class ClaimObservationTypeEnum(str, Enum):
    DIRECT_OBSERVATION = "DIRECT_OBSERVATION"
    COMPANY_REPORTED_CLAIM = "COMPANY_REPORTED_CLAIM"
    CALCULATED_RESULT = "CALCULATED_RESULT"
    LLM_INFERENCE = "LLM_INFERENCE"
    UNRESOLVED_CLAIM_TYPE = "UNRESOLVED_CLAIM_TYPE"

class TraceableClaim(BaseModel):
    claim_id: str
    claim: str
    source: str
    source_date: str
    source_type: str
    evidence_ids: List[str]
    observation_type: str
    confidence: str

class ResearchQuestion(BaseModel):
    research_question: str
    triggering_metric_or_unknown: str
    why_it_matters: str

# System Status & Operational Classifications (Audit Baseline Stabilization):
# FAST = NON_PRODUCTION_HEURISTIC
# VALIDATOR = UNSAFE_FOR_CANONICAL_DATA_MUTATION
# RANKING = DIAGNOSTIC_ONLY
SYSTEM_STATUS_FAST = "NON_PRODUCTION_HEURISTIC"
SYSTEM_STATUS_VALIDATOR = "UNSAFE_FOR_CANONICAL_DATA_MUTATION"
SYSTEM_STATUS_RANKING = "DIAGNOSTIC_ONLY"
DEFAULT_DECISION_ELIGIBILITY = "NOT_AUTHORIZED"

class ContextFastSchema(BaseModel):
    analysis_mode: str
    business_context: BusinessContext
    sector_context: SectorContext
    recent_material_developments: List[MaterialDevelopment]
    context_assessment: ContextAssessment
    traceable_claims: List[TraceableClaim]
    research_questions: List[ResearchQuestion]
    warnings: List[str]
    review_status: str
    decision_eligibility: str = Field(default="NOT_AUTHORIZED")

# ----------------------------------------------------
# SYNTHESIZER FAST SCHEMAS
# ----------------------------------------------------

class EconomicArchetype(BaseModel):
    primary: str
    secondary: List[str]

class StructuralDiagnosis(BaseModel):
    revenue_durability: str
    margin_resilience: str
    capital_intensity_impact: str

class ValuationSignals(BaseModel):
    fcf_yield_interpretation: str
    multiples_context: str
    consensus_growth_alignment: str

class StrategyAlignment(BaseModel):
    strengths_for_strategy: List[str]
    fatal_flaws_for_strategy: List[str]

class ScoreConstraint(BaseModel):
    rule_id: str
    trigger_fields: List[str]
    effect: str

class ScoreCalculation(BaseModel):
    pre_constraint_band: str
    pre_constraint_score: Optional[float] = None
    constraints: List[ScoreConstraint]
    final_score: Optional[float] = None

class GlobalAssessment(BaseModel):
    score_calculation: ScoreCalculation
    band: str
    next_action: str
    deep_research_reason: Optional[str] = None

class SynthesizerFastSchema(BaseModel):
    analysis_mode: str
    economic_archetype: EconomicArchetype
    structural_diagnosis: StructuralDiagnosis
    valuation_signals: ValuationSignals
    strategy_alignment: StrategyAlignment
    global_assessment: GlobalAssessment
    summary_markdown: str
    warnings: List[str]
    decision_eligibility: str = Field(default="NOT_AUTHORIZED")


# ----------------------------------------------------
# FAST QUALITATIVE ASSESSOR SCHEMAS
# ----------------------------------------------------

class AssessmentDirectionEnum(str, Enum):
    QUALITY = "QUALITY"
    RISK = "RISK"


class AssessmentValueEnum(str, Enum):
    VERY_STRONG = "VERY_STRONG"
    STRONG = "STRONG"
    MODERATE = "MODERATE"
    WEAK = "WEAK"
    VERY_WEAK = "VERY_WEAK"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class AssessmentConfidenceEnum(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INSUFFICIENT = "INSUFFICIENT"


class AssessmentItemStatusEnum(str, Enum):
    COMPLETED = "COMPLETED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    CONFLICTING_EVIDENCE = "CONFLICTING_EVIDENCE"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    INVALID_INPUT = "INVALID_INPUT"


class FastQualitativeAssessmentItem(BaseModel):
    component: str
    assessment_direction: AssessmentDirectionEnum
    value: AssessmentValueEnum
    confidence: AssessmentConfidenceEnum
    evidence_ids: List[str] = Field(default_factory=list)
    justification: str
    limitations: Optional[str] = None
    status: AssessmentItemStatusEnum = AssessmentItemStatusEnum.COMPLETED

    @model_validator(mode="after")
    def validate_evidence_and_status(self):
        if self.value != AssessmentValueEnum.INSUFFICIENT_EVIDENCE and self.status == AssessmentItemStatusEnum.COMPLETED:
            if not self.evidence_ids:
                raise ValueError(f"evidence_ids must not be empty for non-insufficient value '{self.value}'")
        if self.value == AssessmentValueEnum.INSUFFICIENT_EVIDENCE and self.status == AssessmentItemStatusEnum.COMPLETED:
            self.status = AssessmentItemStatusEnum.INSUFFICIENT_EVIDENCE
        return self


class FastQualitativeAssessmentBundle(BaseModel):
    ticker: str
    cik: str
    strategy: str
    assessment_status: str  # COMPLETED, INSUFFICIENT_DATA, PARTIAL
    assessments: List[FastQualitativeAssessmentItem] = Field(default_factory=list)
    unresolved_assessments: List[str] = Field(default_factory=list)
    evidence_coverage: Optional[float] = None
    generated_at: str
    decision_eligibility: str = Field(default="NOT_AUTHORIZED")


class ScoringEligibleComponentView(BaseModel):
    component: str
    agent_assessment: Dict[str, Any]
    referential_status: str
    semantic_status: str
    scoring_eligibility: bool
    requires_human_review: bool = False
    requires_external_evidence: bool = False
    exclusion_reason: Optional[str] = None


class ScoringEligibleAssessmentView(BaseModel):
    ticker: str
    cik: str
    strategy: str
    contract_version: str
    contract_hash: str
    total_components_count: int
    eligible_components_count: int
    components: Dict[str, ScoringEligibleComponentView] = Field(default_factory=dict)
    generated_at: str
    scoring_input_hash: Optional[str] = None


class FastQualitativeSignalItem(BaseModel):
    component: str
    direction: str
    value: str
    confidence: str
    evidence_ids: List[str] = Field(default_factory=list)
    justification: str
    layer2_semantic_status: str


class FastQualitativeSignalProfile(BaseModel):
    ticker: str
    cik: str
    strategy: str
    data_cutoff: str
    contract_version: str = "2.0.0"
    supported_signals: List[FastQualitativeSignalItem] = Field(default_factory=list)
    insufficient_evidence_signals: List[str] = Field(default_factory=list)
    semantically_rejected_signals: List[Dict[str, Any]] = Field(default_factory=list)
    external_evidence_required: List[Dict[str, Any]] = Field(default_factory=list)
    human_review_required: List[str] = Field(default_factory=list)
    observable_quality_coverage: float
    sources_used: List[str] = Field(default_factory=list)
    deep_research_requirements: List[Dict[str, Any]] = Field(default_factory=list)
    generated_at: str
    # Strict architectural prohibition of aggregate company quality score in FAST:
    company_score: Optional[float] = None
    company_score_status: str = "NOT_APPLICABLE_IN_FAST"


class UnresolvedConstructHandoffItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    construct_name: str = Field(..., alias="construct")
    reason_not_resolved: str
    required_source_type: str
    required_temporal_depth: str
    required_comparison: str
    priority: str  # CRITICAL, HIGH, MEDIUM, LOW

    @property
    def construct(self) -> str:
        return self.construct_name


class FastToDeepHandoff(BaseModel):
    ticker: str
    cik: str
    strategy: str
    data_cutoff: str
    handoff_version: str = "2.0.0"
    generated_at: str
    quantitative_summary: Dict[str, Any]
    valuation_summary: Dict[str, Any]
    investment_score: Optional[float] = None
    investment_score_status: str
    supported_fast_signals: List[FastQualitativeSignalItem] = Field(default_factory=list)
    unresolved_constructs: List[UnresolvedConstructHandoffItem] = Field(default_factory=list)
    external_evidence_requirements: List[Dict[str, Any]] = Field(default_factory=list)
    human_review_requirements: List[str] = Field(default_factory=list)
    fatal_flaws: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    source_manifest: List[str] = Field(default_factory=list)
    artifact_hashes: Dict[str, str] = Field(default_factory=dict)
    llm_provenance: Dict[str, Any] = Field(default_factory=dict)

