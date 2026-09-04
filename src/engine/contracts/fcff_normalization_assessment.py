import json
import hashlib
from enum import Enum
from datetime import datetime, timezone
from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field, ConfigDict, model_validator, AliasChoices

class EconomicBehaviorClassificationEnum(str, Enum):
    STABLE = "STABLE"
    VOLATILE_NON_CYCLICAL = "VOLATILE_NON_CYCLICAL"
    CYCLICAL = "CYCLICAL"
    STRUCTURAL_CHANGE = "STRUCTURAL_CHANGE"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"

class BehaviorConfidenceEnum(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNRESOLVED = "UNRESOLVED"

class NormalizationMethodEnum(str, Enum):
    HISTORICAL_MEDIAN = "HISTORICAL_MEDIAN"
    HISTORICAL_MEAN = "HISTORICAL_MEAN"
    RECENCY_WEIGHTED_MEAN = "RECENCY_WEIGHTED_MEAN"
    MEDIAN_FCFF_MARGIN_CURRENT_REV = "MEDIAN_FCFF_MARGIN_CURRENT_REV"
    MEDIAN_FCFF_MARGIN_HISTORICAL_MEDIAN_REV = "MEDIAN_FCFF_MARGIN_HISTORICAL_MEDIAN_REV"
    TRIMMED_MEAN = "TRIMMED_MEAN"

class NormalizationCalculationStatusEnum(str, Enum):
    CALCULATED_DIAGNOSTIC = "CALCULATED_DIAGNOSTIC"
    NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS = "NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS"
    NOT_CALCULATED_MISSING_REVENUE = "NOT_CALCULATED_MISSING_REVENUE"
    NOT_CALCULATED_STRUCTURAL_BREAK = "NOT_CALCULATED_STRUCTURAL_BREAK"
    NOT_CALCULATED_INCOMPATIBLE_PERIODS = "NOT_CALCULATED_INCOMPATIBLE_PERIODS"

class StructuralBreakStatusEnum(str, Enum):
    NO_BREAK_DETECTED = "NO_BREAK_DETECTED"
    POSSIBLE_STRUCTURAL_BREAK = "POSSIBLE_STRUCTURAL_BREAK"
    CONFIRMED_BY_TYPED_EVIDENCE = "CONFIRMED_BY_TYPED_EVIDENCE"
    UNRESOLVED = "UNRESOLVED"

class OutlierDetectionMethodEnum(str, Enum):
    IQR = "IQR"
    MAD = "MAD"
    BOTH = "BOTH"
    NONE = "NONE"

class ObservationScopeEnum(str, Enum):
    ALL_CALCULATED_OBSERVATIONS = "ALL_CALCULATED_OBSERVATIONS"
    EXCLUDING_FLAGGED_OUTLIERS_DIAGNOSTIC = "EXCLUDING_FLAGGED_OUTLIERS_DIAGNOSTIC"

class RecommendationConfidenceEnum(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    NOT_ASSESSED = "NOT_ASSESSED"

class FcffNormalizationRecommendationEnum(str, Enum):
    MEDIAN_RECOMMENDED = "MEDIAN_RECOMMENDED"
    MEAN_RECOMMENDED = "MEAN_RECOMMENDED"
    RECENCY_WEIGHTED_RECOMMENDED = "RECENCY_WEIGHTED_RECOMMENDED"
    MEDIAN_MARGIN_RECOMMENDED = "MEDIAN_MARGIN_RECOMMENDED"
    MULTIPLE_METHODS_PLAUSIBLE = "MULTIPLE_METHODS_PLAUSIBLE"
    STRUCTURAL_BREAK_REQUIRES_REVIEW = "STRUCTURAL_BREAK_REQUIRES_REVIEW"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"

class CyclePhaseEnum(str, Enum):
    EXPANSION = "EXPANSION"
    CONTRACTION = "CONTRACTION"
    RECOVERY = "RECOVERY"
    UNKNOWN = "UNKNOWN"

class AcquisitionReportingStatusEnum(str, Enum):
    NO_MATERIAL_ACQUISITION_DETECTED = "NO_MATERIAL_ACQUISITION_DETECTED"
    MATERIAL_ACQUISITION_REPORTED = "MATERIAL_ACQUISITION_REPORTED"
    ACQUISITION_DATA_NOT_REPORTED = "ACQUISITION_DATA_NOT_REPORTED"
    ACQUISITION_DATA_UNRESOLVED = "ACQUISITION_DATA_UNRESOLVED"

class SensitivityLevelEnum(str, Enum):
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    NOT_CALCULABLE = "NOT_CALCULABLE"

class WeightingBasisEnum(str, Enum):
    FISCAL_YEAR_AGE = "FISCAL_YEAR_AGE"

class ValuationEligibilityEnum(str, Enum):
    NOT_AUTHORIZED = "NOT_AUTHORIZED"
    AUTHORIZED = "AUTHORIZED"

class AlignmentStatusEnum(str, Enum):
    EXACT_MATCH = "EXACT_MATCH"
    YEAR_MISMATCH = "YEAR_MISMATCH"
    VALUE_MISMATCH = "VALUE_MISMATCH"
    PERIOD_MISMATCH = "PERIOD_MISMATCH"
    MISSING_IN_FCFF_SERIES = "MISSING_IN_FCFF_SERIES"
    MISSING_IN_HISTORICAL_CONTRACT = "MISSING_IN_HISTORICAL_CONTRACT"
    ENTITY_IDENTITY_MISMATCH = "ENTITY_IDENTITY_MISMATCH"
    HASH_MISMATCH = "HASH_MISMATCH"
    DUPLICATE_TEMPORAL_KEY = "DUPLICATE_TEMPORAL_KEY"
    MULTIPLE_PERIODS_FOR_FISCAL_YEAR = "MULTIPLE_PERIODS_FOR_FISCAL_YEAR"

class SourceReconciliationStatusEnum(str, Enum):
    EXACT_MATCH = "EXACT_MATCH"
    MISMATCH = "MISMATCH"
    NOT_EVALUATED = "NOT_EVALUATED"
    INVALID_SOURCE = "INVALID_SOURCE"

class MethodologicalValidityStatusEnum(str, Enum):
    DIAGNOSTIC_VALID = "DIAGNOSTIC_VALID"
    DIAGNOSTIC_LIMITED = "DIAGNOSTIC_LIMITED"
    NOT_RELIABLE = "NOT_RELIABLE"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"

class BehaviorAssessmentStatusEnum(str, Enum):
    PRELIMINARY = "PRELIMINARY"
    RELIABLE = "RELIABLE"
    DISTORTED_BY_MISSING_YEARS = "DISTORTED_BY_MISSING_YEARS"
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"
    STRUCTURAL_BREAK_UNRESOLVED = "STRUCTURAL_BREAK_UNRESOLVED"

class SelectionBiasStatusEnum(str, Enum):
    RANDOM_OR_IMMATERIAL = "RANDOM_OR_IMMATERIAL"
    MISSING_CYCLE_TROUGH = "MISSING_CYCLE_TROUGH"
    MISSING_CYCLE_PEAK = "MISSING_CYCLE_PEAK"
    MISSING_STRUCTURAL_BREAK_PERIOD = "MISSING_STRUCTURAL_BREAK_PERIOD"
    SYSTEMATIC_TAX_EXCLUSION = "SYSTEMATIC_TAX_EXCLUSION"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"

class ExtremeObservationClassificationEnum(str, Enum):
    STATISTICAL_OUTLIER = "STATISTICAL_OUTLIER"
    CYCLICAL_EXTREME = "CYCLICAL_EXTREME"
    STRUCTURAL_BREAK_CANDIDATE = "STRUCTURAL_BREAK_CANDIDATE"
    DATA_QUALITY_ANOMALY = "DATA_QUALITY_ANOMALY"
    UNCLASSIFIED_EXTREME = "UNCLASSIFIED_EXTREME"

class MissingnessPatternEnum(str, Enum):
    NO_MISSING_PERIODS = "NO_MISSING_PERIODS"
    INTERNAL_GAP = "INTERNAL_GAP"
    RECENT_PERIOD_MISSING = "RECENT_PERIOD_MISSING"
    EARLY_PERIOD_MISSING = "EARLY_PERIOD_MISSING"
    SYSTEMATIC_TAX_GAP = "SYSTEMATIC_TAX_GAP"
    FRAGMENTED_SERIES = "FRAGMENTED_SERIES"

class ExcludedYearsMaterialityEnum(str, Enum):
    NO_EXCLUSIONS = "NO_EXCLUSIONS"
    IMMATERIAL = "IMMATERIAL"
    MATERIAL_CYCLE_TROUGH = "MATERIAL_CYCLE_TROUGH"
    MATERIAL_CYCLE_PEAK = "MATERIAL_CYCLE_PEAK"
    MATERIAL_SCALE_EXPANSION = "MATERIAL_SCALE_EXPANSION"
    UNKNOWN_MATERIALITY = "UNKNOWN_MATERIALITY"

class CyclePhaseCoverageEnum(str, Enum):
    FULL_CYCLE_OBSERVED = "FULL_CYCLE_OBSERVED"
    INCOMPLETE_CYCLE_MISSING_TROUGH = "INCOMPLETE_CYCLE_MISSING_TROUGH"
    INCOMPLETE_CYCLE_MISSING_PEAK = "INCOMPLETE_CYCLE_MISSING_PEAK"
    EXPANSION_ONLY = "EXPANSION_ONLY"
    CONTRACTION_ONLY = "CONTRACTION_ONLY"
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"

class NormalizationStatusEnum(str, Enum):
    DIAGNOSTIC_COMPLETED = "DIAGNOSTIC_COMPLETED"
    BLOCKED_SOURCE_RECONCILIATION = "BLOCKED_SOURCE_RECONCILIATION"
    BLOCKED_SYSTEMATIC_TAX_EXCLUSION = "BLOCKED_SYSTEMATIC_TAX_EXCLUSION"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"

class NormalizationCandidateStatusEnum(str, Enum):
    CALCULATED_DIAGNOSTIC = "CALCULATED_DIAGNOSTIC"
    NOT_RELIABLE = "NOT_RELIABLE"
    NOT_RELIABLE_UNALIGNED_REVENUE = "NOT_RELIABLE_UNALIGNED_REVENUE"
    NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS = "NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS"
    NOT_CALCULATED_MISSING_REVENUE = "NOT_CALCULATED_MISSING_REVENUE"
    NOT_CALCULATED_STRUCTURAL_BREAK = "NOT_CALCULATED_STRUCTURAL_BREAK"

class TickerNormalizationAssessmentStatusEnum(str, Enum):
    VALID = "VALID"
    INVALID = "INVALID"
    INVALID_INPUT = "INVALID_INPUT"

class FcffNormalizationDiagnosticPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_version: str = "1.0.0"
    minimum_observations: int = 3
    preferred_observations: int = 5
    trimmed_mean_minimum_observations: int = 5
    trim_fraction: float = 0.20
    recency_weights_by_age: Dict[int, float] = Field(
        default_factory=lambda: {0: 0.30, 1: 0.25, 2: 0.20, 3: 0.15, 4: 0.10}
    )
    weighting_basis: WeightingBasisEnum = WeightingBasisEnum.FISCAL_YEAR_AGE
    outlier_iqr_multiplier: float = 1.5
    outlier_mad_threshold: float = 2.5
    minimum_observations_iqr: int = 4
    minimum_observations_mad: int = 3
    minimum_positive_observation_ratio: float = 0.80
    near_zero_mean_threshold: float = 1e-4
    near_zero_median_margin_threshold: float = 0.01
    structural_change_revenue_threshold: float = 0.50
    structural_change_margin_threshold: float = 0.15
    material_acquisition_ratio_threshold: float = 0.20
    stable_max_cv: float = 0.35
    stable_max_relative_mad: float = 0.25
    stable_max_margin_std: float = 0.10
    low_sensitivity_threshold: float = 0.15
    high_sensitivity_threshold: float = 0.35
    minimum_remaining_observations_after_exclusion: int = 3
    minimum_cycle_phase_count: int = 2
    maximum_internal_gaps_for_high_confidence: int = 0
    minimum_recommendation_observations_high: int = 5

    @model_validator(mode="after")
    def validate_policy_invariants(self) -> "FcffNormalizationDiagnosticPolicy":
        if not (0.0 < self.trim_fraction < 0.5):
            raise ValueError("trim_fraction must be between 0 and 0.5.")
        if self.minimum_observations <= 0:
            raise ValueError("minimum_observations must be positive.")
        if self.trimmed_mean_minimum_observations < self.minimum_observations:
            raise ValueError("trimmed_mean_minimum_observations cannot be less than minimum_observations.")
        for age, w in self.recency_weights_by_age.items():
            if w < 0.0:
                raise ValueError(f"Recency weight for age {age} cannot be negative: {w}.")
        if self.low_sensitivity_threshold >= self.high_sensitivity_threshold:
            raise ValueError("low_sensitivity_threshold must be strictly less than high_sensitivity_threshold.")
        return self

    def compute_policy_hash(self) -> str:
        dump = self.model_dump(mode="json")
        canonical_bytes = json.dumps(dump, sort_keys=True, indent=2).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

class CyclePhaseAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phase: CyclePhaseEnum
    start_year: int
    end_year: int
    years_count: int
    start_fcff: float
    end_fcff: float
    magnitude_change: float
    magnitude_change_pct: Optional[float] = None

class BehaviorClassificationEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reversal_detected: bool = False
    cycle_phase_count: int = 0
    cycle_phases: List[CyclePhaseAssessment] = Field(default_factory=list)
    cycle_sequence_valid: bool = False
    minimum_cycle_evidence_satisfied: bool = False
    stable_joint_conditions_met: bool = False
    positive_observations_ratio: float = 0.0
    cv_fcff: Optional[float] = None
    relative_mad: Optional[float] = None
    relative_mad_status: str = "CALCULATED"
    margin_std: float = 0.0
    structural_break_evidence: List[str] = Field(default_factory=list)
    supporting_signals: List[str] = Field(default_factory=list)
    contrary_signals: List[str] = Field(default_factory=list)

class OutlierAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    fcff_value: float
    detection_method: OutlierDetectionMethodEnum
    threshold_applied: float
    deviation_metric: float
    detection_confidence: str = "LOW"
    effect_on_mean_pct: Optional[float] = None
    effect_on_median_pct: Optional[float] = None
    exercise_confidence: str = "MEDIUM"
    potential_cause: str = ""

class StructuralBreakAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: StructuralBreakStatusEnum
    acquisition_status: AcquisitionReportingStatusEnum
    max_revenue_step_change_pct: Optional[float] = None
    max_margin_step_change: Optional[float] = None
    max_acquisition_to_revenue_ratio: Optional[float] = None
    break_year_candidate: Optional[int] = None
    evidence_items: List[str] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)

class RevenueReferenceTypeEnum(str, Enum):
    LATEST_COMPARABLE_REVENUE = "LATEST_COMPARABLE_REVENUE"
    LATEST_FCFF_ALIGNED_REVENUE = "LATEST_FCFF_ALIGNED_REVENUE"
    MEDIAN_HISTORICAL_REVENUE = "MEDIAN_HISTORICAL_REVENUE"

class RevenueReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reference_type: RevenueReferenceTypeEnum = RevenueReferenceTypeEnum.LATEST_COMPARABLE_REVENUE
    reference_revenue_year: int
    reference_revenue_value: float
    reference_revenue_observation_id: str
    reference_revenue_selection_reason: str
    is_fcff_aligned: bool = True

class ExtremeObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    fcff_value: float
    classification: ExtremeObservationClassificationEnum
    detection_method: OutlierDetectionMethodEnum
    score: Optional[float] = None
    classification_reason: str
    observation_scope: ObservationScopeEnum = ObservationScopeEnum.ALL_CALCULATED_OBSERVATIONS

class NormalizationCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: NormalizationMethodEnum
    observation_scope: ObservationScopeEnum = ObservationScopeEnum.ALL_CALCULATED_OBSERVATIONS
    value: Optional[float] = None
    observations_used: List[int] = Field(default_factory=list)
    observations_flagged: List[int] = Field(default_factory=list)
    observations_excluded: List[int] = Field(default_factory=list)
    exclusion_reason: Optional[str] = None
    reference_revenue: Optional[RevenueReference] = None
    calculation_status: NormalizationCalculationStatusEnum
    candidate_status: NormalizationCandidateStatusEnum = NormalizationCandidateStatusEnum.CALCULATED_DIAGNOSTIC
    missingness_pattern: MissingnessPatternEnum = MissingnessPatternEnum.NO_MISSING_PERIODS
    excluded_years_materiality: ExcludedYearsMaterialityEnum = ExcludedYearsMaterialityEnum.NO_EXCLUSIONS
    cycle_phase_coverage: CyclePhaseCoverageEnum = CyclePhaseCoverageEnum.FULL_CYCLE_OBSERVED
    selection_bias_status: SelectionBiasStatusEnum = SelectionBiasStatusEnum.RANDOM_OR_IMMATERIAL
    confidence: RecommendationConfidenceEnum = RecommendationConfidenceEnum.NOT_ASSESSED
    formula_version: str = "1.0.0"
    policy_hash: str
    source_fcff_artifact_hash: str
    weights_applied: Optional[Dict[str, float]] = None
    weights_original: Optional[Dict[str, float]] = None
    trimmed_years: List[int] = Field(default_factory=list)
    component_lineage: Dict[str, Any] = Field(default_factory=dict)
    limitations: List[str] = Field(default_factory=list)
    valuation_eligibility: ValuationEligibilityEnum = ValuationEligibilityEnum.NOT_AUTHORIZED

class CandidateSensitivityAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_min: Optional[float] = None
    candidate_max: Optional[float] = None
    candidate_range: Optional[float] = None
    candidate_range_pct: Optional[float] = None
    median_candidate: Optional[float] = None
    max_deviation_from_median_pct: Optional[float] = None
    sensitivity_level: SensitivityLevelEnum = SensitivityLevelEnum.NOT_CALCULABLE
    notes: List[str] = Field(default_factory=list)

class FcffBehaviorSignals(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calculated_years_count: int
    calendar_span_years: int
    missing_comparable_years: List[int] = Field(default_factory=list)
    coverage_ratio: float
    internal_gap_count: int
    min_fcff: float
    max_fcff: float
    mean_fcff: float
    median_fcff: float
    std_fcff: float
    mad_fcff: float
    iqr_fcff: float
    cv_fcff: Optional[float] = None
    sign_flip_count: int
    fcff_margin_by_year: Dict[str, float] = Field(default_factory=dict)
    mean_fcff_margin: float
    median_fcff_margin: float
    margin_std: float
    revenue_cagr_pct: Optional[float] = None
    revenue_trend_direction: str = "STABLE"
    fcff_margin_trend_direction: str = "STABLE"
    corr_revenue_fcff: Optional[float] = None
    corr_revenue_margin: Optional[float] = None
    latest_fcff_distance_to_mean_pct: Optional[float] = None
    latest_fcff_distance_to_median_pct: Optional[float] = None
    outliers_detected_count: int = 0
    structural_break_signals_count: int = 0
    high_confidence_years_ratio: float = 0.0

class HistoricalFcffBehaviorAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    prior_hypothesis: str
    computed_classification: EconomicBehaviorClassificationEnum
    classification_confidence: BehaviorConfidenceEnum
    classification_evidence: BehaviorClassificationEvidence
    alternative_classification: Optional[EconomicBehaviorClassificationEnum] = None
    unresolved_signals: List[str] = Field(default_factory=list)
    signals: FcffBehaviorSignals
    outliers: List[OutlierAssessment] = Field(default_factory=list)
    structural_break: StructuralBreakAssessment
    assessed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class SourceSeriesReconciliation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    fiscal_year: int
    fcff_period_start: str
    fcff_period_end: str
    contract_period_start: str
    contract_period_end: str
    fcff_production_status: str
    phase2c_historical_fcff: Optional[float] = None
    phase3a_input_fcff: Optional[float] = None
    revenue: Optional[float] = None
    revenue_observation_id: Optional[str] = None
    fcff_artifact_hash: str
    historical_contract_hash: str
    alignment_status: AlignmentStatusEnum
    blocking_reasons: List[str] = Field(default_factory=list)

    @property
    def period_start(self) -> str:
        return self.fcff_period_start

    @property
    def period_end(self) -> str:
        return self.fcff_period_end

    @property
    def historical_fcff_from_phase2c(self) -> Optional[float]:
        return self.phase2c_historical_fcff

    @property
    def fcff_used_by_phase3a(self) -> Optional[float]:
        return self.phase3a_input_fcff

# Backward-compatible alias
TemporalPeriodReconciliation = SourceSeriesReconciliation

class FcffNormalizationMethodAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    upstream_run_id: str
    source_historical_contract_hash: str
    source_historical_fcff_series_hash: str
    source_fcff_artifact_hash: str
    policy_version: str
    policy_hash: str
    normalization_policy_hash: Optional[str] = None
    assessment_status: TickerNormalizationAssessmentStatusEnum = TickerNormalizationAssessmentStatusEnum.VALID

    # Separate statuses
    source_series_reconciliation_status: AlignmentStatusEnum = AlignmentStatusEnum.EXACT_MATCH
    source_reconciliation_status: SourceReconciliationStatusEnum = SourceReconciliationStatusEnum.EXACT_MATCH
    methodological_validity_status: MethodologicalValidityStatusEnum = MethodologicalValidityStatusEnum.DIAGNOSTIC_VALID
    normalization_status: NormalizationStatusEnum = NormalizationStatusEnum.DIAGNOSTIC_COMPLETED
    valuation_eligibility: ValuationEligibilityEnum = ValuationEligibilityEnum.NOT_AUTHORIZED
    selection_bias_status: SelectionBiasStatusEnum = SelectionBiasStatusEnum.RANDOM_OR_IMMATERIAL

    # Reconciliations
    reconciliation_table: List[SourceSeriesReconciliation] = Field(default_factory=list)

    # Behavior
    preliminary_behavior_assessment: HistoricalFcffBehaviorAssessment = Field(
        validation_alias=AliasChoices("preliminary_behavior_assessment", "behavior_assessment")
    )
    behavior_assessment_status: BehaviorAssessmentStatusEnum = BehaviorAssessmentStatusEnum.PRELIMINARY

    # Extreme observations
    extreme_observations: List[ExtremeObservation] = Field(default_factory=list)

    # Candidates
    candidates_all_observations: List[NormalizationCandidate] = Field(default_factory=list)
    candidates_excluding_outliers: List[NormalizationCandidate] = Field(default_factory=list)
    sensitivity_analysis: CandidateSensitivityAssessment
    recommended_method: Optional[NormalizationMethodEnum] = None
    recommended_value: Optional[float] = None
    recommendation: FcffNormalizationRecommendationEnum
    recommendation_confidence: RecommendationConfidenceEnum
    limitations: List[str] = Field(default_factory=list)
    artifact_content_hash: Optional[str] = None
    assessed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def behavior_assessment(self) -> HistoricalFcffBehaviorAssessment:
        return self.preliminary_behavior_assessment

    def compute_canonical_content_hash(self) -> str:
        dump = self.model_dump(mode="json")
        dump["artifact_content_hash"] = None
        canonical_bytes = json.dumps(dump, sort_keys=True, indent=2).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

class SourceSeriesReconciliationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    contract_hash: str
    fcff_series_hash: str
    alignment_status: AlignmentStatusEnum
    years_reconciled: int
    blocking_issues: List[str] = Field(default_factory=list)

class FcffNormalizationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_version: str = "1.0.0"
    output_run_id: str
    policy_version: str
    policy_hash: str
    valuation_eligibility: ValuationEligibilityEnum = ValuationEligibilityEnum.NOT_AUTHORIZED
    total_tickers_evaluated: int
    supersedes_revoked_runs: List[str] = Field(default_factory=lambda: ["run_20260904_phase3a_normalization", "run_20260904_phase3a_normalization_corrected"])
    assessment_hashes: Dict[str, str] = Field(default_factory=dict)
    source_series_reconciliation_summary: List[SourceSeriesReconciliationSummary] = Field(default_factory=list)
    ticker_assessments: List[FcffNormalizationMethodAssessment] = Field(default_factory=list)
    artifact_content_hash: Optional[str] = None
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def compute_canonical_content_hash(self) -> str:
        dump = self.model_dump(mode="json")
        dump["artifact_content_hash"] = None
        canonical_bytes = json.dumps(dump, sort_keys=True, indent=2).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()
