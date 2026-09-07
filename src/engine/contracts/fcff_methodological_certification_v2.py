import json
import hashlib
from datetime import datetime, timezone, date
from enum import Enum
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class MethodologicalCertificationStatusEnum(str, Enum):
    CERTIFIED = "CERTIFIED"
    CERTIFIED_WITH_LIMITATIONS = "CERTIFIED_WITH_LIMITATIONS"
    NOT_CERTIFIED = "NOT_CERTIFIED"
    INVALID_SOURCE = "INVALID_SOURCE"


class ProductiveMethodologyReviewEligibilityEnum(str, Enum):
    ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW = "ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW"
    NOT_ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW = "NOT_ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW"


class ValuationEligibilityEnum(str, Enum):
    NOT_AUTHORIZED = "NOT_AUTHORIZED"


class CycleCoverageStatusEnum(str, Enum):
    FULL_CYCLE = "FULL_CYCLE"
    PARTIAL_CYCLE = "PARTIAL_CYCLE"
    NO_CYCLE_DETECTED = "NO_CYCLE_DETECTED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NOT_EVALUATED = "NOT_EVALUATED"


class PeriodComparabilityStatusEnum(str, Enum):
    COMPARABLE = "COMPARABLE"
    NON_COMPARABLE = "NON_COMPARABLE"
    MIXED_COMPARABILITY = "MIXED_COMPARABILITY"
    NOT_EVALUATED = "NOT_EVALUATED"


class BoundaryGapClassificationEnum(str, Enum):
    OVERLAP = "OVERLAP"
    CONTIGUOUS = "CONTIGUOUS"
    TOLERATED_GAP = "TOLERATED_GAP"
    MATERIAL_GAP = "MATERIAL_GAP"


class StructuralBreakStatusV2Enum(str, Enum):
    NOT_DETECTED = "NOT_DETECTED"
    DETECTED = "DETECTED"
    POSSIBLE = "POSSIBLE"
    NOT_EVALUATED = "NOT_EVALUATED"


class SelectionBiasStatusV2Enum(str, Enum):
    RANDOM_OR_IMMATERIAL = "RANDOM_OR_IMMATERIAL"
    SYSTEMATIC_TAX_EXCLUSION = "SYSTEMATIC_TAX_EXCLUSION"
    DISTORTED_BY_MISSING_YEARS = "DISTORTED_BY_MISSING_YEARS"
    MISSING_STRUCTURAL_BREAK_PERIOD = "MISSING_STRUCTURAL_BREAK_PERIOD"
    OTHER_SYSTEMATIC_BIAS = "OTHER_SYSTEMATIC_BIAS"
    NOT_EVALUATED = "NOT_EVALUATED"


class TaxReconstructionStatusEnum(str, Enum):
    NOT_REQUIRED = "NOT_REQUIRED"
    COMPLETED = "COMPLETED"
    REQUIRED_NOT_COMPLETED = "REQUIRED_NOT_COMPLETED"
    NOT_EVALUATED = "NOT_EVALUATED"


class CertificationEvidenceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_artifact_reference: str
    source_artifact_filesystem_sha256: str
    source_artifact_canonical_hash: str
    source_contract_version: str
    source_field_path: str
    observed_value: Any
    evidence_role: str


class StructuralBreakMappingRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_status: str
    target_status: StructuralBreakStatusV2Enum
    rule_id: str
    rule_version: str


class SelectionBiasMappingRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_status: str
    target_status: SelectionBiasStatusV2Enum
    rule_id: str
    rule_version: str


class FcffMethodologicalCertificationPolicyV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str
    version: str
    minimum_required_cycle_phases: int
    required_full_cycle_phases: List[str]
    required_full_cycle_sequence: List[str]
    require_reversal: bool
    require_valid_sequence: bool
    require_minimum_cycle_evidence: bool
    annual_period_length_min_days: int
    annual_period_length_max_days: int
    allowed_period_boundary_gap_days: int
    structural_break_mapping_rules: List[StructuralBreakMappingRule]
    selection_bias_mapping_rules: List[SelectionBiasMappingRule]
    tax_exclusion_statuses: List[str]
    productive_reconstruction_evidence_statuses: List[str]
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()


class CycleCoverageAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cycle_coverage_status: CycleCoverageStatusEnum
    reversal_detected: bool
    cycle_phase_observation_count: int
    distinct_cycle_phase_count: int
    cycle_sequence_valid: bool
    minimum_cycle_evidence_satisfied: bool
    cycle_phases: List[str]
    periods_evaluated: List[int]
    evidence_source_fields: List[str]
    assessment_rule_id: str
    assessment_rule_version: str
    confidence: str
    blocking_reasons: List[str] = Field(default_factory=list)


class PeriodBoundaryGap(BaseModel):
    model_config = ConfigDict(extra="forbid")

    previous_fiscal_year: int
    next_fiscal_year: int
    previous_period_end: date
    next_period_start: date
    boundary_gap_days: int
    classification: BoundaryGapClassificationEnum


class PeriodComparabilityAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period_comparability_status: PeriodComparabilityStatusEnum
    periods_evaluated: List[int]
    period_lengths_days: Dict[str, int]
    boundary_gaps: List[PeriodBoundaryGap] = Field(default_factory=list)
    internal_gaps: int
    overlaps: int
    fiscal_calendar_changes: List[str] = Field(default_factory=list)
    transition_periods: List[str] = Field(default_factory=list)
    non_comparable_years: List[int] = Field(default_factory=list)
    comparability_rule_id: str
    comparability_rule_version: str
    evidence_source_fields: List[str]
    confidence: str
    blocking_reasons: List[str] = Field(default_factory=list)


class StructuralBreakCertificationAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    structural_break_status: StructuralBreakStatusV2Enum
    source_status: str
    source_field: str
    source_value: str
    mapping_rule_id: str
    mapping_rule_version: str
    assessment_rule_id: str
    source_evidence: List[str] = Field(default_factory=list)
    confidence: str
    blocking_reasons: List[str] = Field(default_factory=list)


class SelectionBiasCertificationAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selection_bias_status: SelectionBiasStatusV2Enum
    source_field: str
    source_value: str
    mapping_status: str
    mapping_rule_id: str
    mapping_rule_version: str
    blocking_reasons: List[str] = Field(default_factory=list)


class TaxReconstructionAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tax_reconstruction_status: TaxReconstructionStatusEnum
    tax_excluded_years: List[int] = Field(default_factory=list)
    non_tax_excluded_years: List[int] = Field(default_factory=list)
    reconstruction_artifact_references: List[str] = Field(default_factory=list)
    reconstruction_policy_id: Optional[str] = None
    reconstruction_policy_version: Optional[str] = None
    evidence_source_fields: List[str]
    blocking_reasons: List[str] = Field(default_factory=list)


class FcffMethodologicalCertificationV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    source_phase2c_run_id: str
    source_phase2c_artifact_reference: str
    source_phase2c_filesystem_sha256: str
    source_phase2c_canonical_hash: str
    source_phase3a_v1_run_id: str
    source_phase3a_v1_artifact_reference: str
    source_phase3a_v1_filesystem_sha256: str
    source_phase3a_v1_canonical_hash: str
    certification_contract_version: str = "2.0.0"
    economic_classification: str
    periods_present_count: int
    productive_periods_count: int
    non_productive_periods_count: int
    cycle_coverage_assessment: CycleCoverageAssessment
    period_comparability_assessment: PeriodComparabilityAssessment
    structural_break_assessment: StructuralBreakCertificationAssessment
    selection_bias_assessment: SelectionBiasCertificationAssessment
    tax_reconstruction_assessment: TaxReconstructionAssessment
    methodological_certification_status: MethodologicalCertificationStatusEnum
    productive_methodology_review_eligibility: ProductiveMethodologyReviewEligibilityEnum
    valuation_eligibility: ValuationEligibilityEnum = ValuationEligibilityEnum.NOT_AUTHORIZED
    blocking_reasons: List[str] = Field(default_factory=list)
    evidence_references: List[CertificationEvidenceReference] = Field(default_factory=list)
    artifact_content_hash: Optional[str] = None
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @model_validator(mode="after")
    def validate_invariants(self) -> "FcffMethodologicalCertificationV2":
        if self.valuation_eligibility != ValuationEligibilityEnum.NOT_AUTHORIZED:
            raise ValueError(f"valuation_eligibility must be NOT_AUTHORIZED, got {self.valuation_eligibility}")

        if self.periods_present_count != (self.productive_periods_count + self.non_productive_periods_count):
            raise ValueError(
                f"periods_present_count ({self.periods_present_count}) != "
                f"productive ({self.productive_periods_count}) + non_productive ({self.non_productive_periods_count})"
            )

        if self.methodological_certification_status == MethodologicalCertificationStatusEnum.CERTIFIED:
            if self.productive_methodology_review_eligibility != ProductiveMethodologyReviewEligibilityEnum.ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW:
                raise ValueError("CERTIFIED requires ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW.")
            if len(self.blocking_reasons) > 0:
                raise ValueError(f"CERTIFIED cannot contain blocking reasons: {self.blocking_reasons}")
            if self.period_comparability_assessment.period_comparability_status != PeriodComparabilityStatusEnum.COMPARABLE:
                raise ValueError("CERTIFIED requires period_comparability_status == COMPARABLE.")
            if self.structural_break_assessment.structural_break_status != StructuralBreakStatusV2Enum.NOT_DETECTED:
                raise ValueError("CERTIFIED requires structural_break_status == NOT_DETECTED.")
            if self.selection_bias_assessment.selection_bias_status != SelectionBiasStatusV2Enum.RANDOM_OR_IMMATERIAL:
                raise ValueError("CERTIFIED requires selection_bias_status == RANDOM_OR_IMMATERIAL.")
            if self.tax_reconstruction_assessment.tax_reconstruction_status not in (
                TaxReconstructionStatusEnum.NOT_REQUIRED,
                TaxReconstructionStatusEnum.COMPLETED,
            ):
                raise ValueError("CERTIFIED requires tax_reconstruction in {NOT_REQUIRED, COMPLETED}.")
            if self.productive_periods_count < 5:
                raise ValueError(f"CERTIFIED requires productive_periods_count >= 5, got {self.productive_periods_count}.")
        else:
            if self.productive_methodology_review_eligibility != ProductiveMethodologyReviewEligibilityEnum.NOT_ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW:
                raise ValueError("Non-CERTIFIED requires NOT_ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW.")

        return self

    def compute_canonical_content_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_content_hash() == self.artifact_content_hash


class FcffMethodologicalCertificationV2Report(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    policy_id: str
    policy_version: str
    policy_hash: str
    scope_entities_count: int
    certified_count: int
    certified_with_limitations_count: int = 0
    not_certified_count: int
    invalid_source_count: int = 0
    eligible_for_review_count: int
    not_eligible_for_review_count: int
    valuation_eligibility: str = "NOT_AUTHORIZED"
    dcf_connection: str = "NOT_IMPLEMENTED"
    certifications: List[FcffMethodologicalCertificationV2] = Field(default_factory=list)
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    artifact_content_hash: Optional[str] = None

    @model_validator(mode="after")
    def validate_report_invariants(self) -> "FcffMethodologicalCertificationV2Report":
        total = len(self.certifications)
        if self.scope_entities_count != total:
            raise ValueError(f"scope_entities_count ({self.scope_entities_count}) != len(certifications) ({total})")
        if self.certified_count + self.certified_with_limitations_count + self.not_certified_count + self.invalid_source_count != total:
            raise ValueError("Certification status counts do not sum to total.")
        if self.eligible_for_review_count + self.not_eligible_for_review_count != total:
            raise ValueError("Review eligibility counts do not sum to total.")
        if self.valuation_eligibility != "NOT_AUTHORIZED":
            raise ValueError(f"valuation_eligibility must be NOT_AUTHORIZED, got {self.valuation_eligibility}")
        if self.dcf_connection != "NOT_IMPLEMENTED":
            raise ValueError(f"dcf_connection must be NOT_IMPLEMENTED, got {self.dcf_connection}")
        return self

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash
