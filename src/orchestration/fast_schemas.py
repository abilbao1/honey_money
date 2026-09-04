from pydantic import BaseModel, Field
from typing import List, Optional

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
