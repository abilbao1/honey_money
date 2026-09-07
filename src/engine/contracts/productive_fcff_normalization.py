import json
import hashlib
from datetime import datetime, timezone, date
from enum import Enum
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator, computed_field

from src.engine.contracts.historical_fcff import HistoricalFcffSeries
from src.engine.contracts.fcff_normalization_assessment import FcffNormalizationMethodAssessment


class NormalizationRoleEnum(str, Enum):
    NORMALIZED_FCFF = "NORMALIZED_FCFF"
    MID_CYCLE_FCFF = "MID_CYCLE_FCFF"


class NormalizationMethodEnum(str, Enum):
    HISTORICAL_MEDIAN = "HISTORICAL_MEDIAN"


class MethodologicalEligibilityEnum(str, Enum):
    ELIGIBLE = "ELIGIBLE"
    BLOCKED = "BLOCKED"


class RoleAssignmentStatusEnum(str, Enum):
    ASSIGNED = "ASSIGNED"
    BLOCKED = "BLOCKED"


class HistoricalFcffProductionStatusEnum(str, Enum):
    CALCULATED = "CALCULATED"
    NOT_CALCULATED_MISSING_COMPONENT = "NOT_CALCULATED_MISSING_COMPONENT"
    NOT_CALCULATED_UNRELIABLE_TAX_RATE = "NOT_CALCULATED_UNRELIABLE_TAX_RATE"
    NOT_CALCULATED_UNRESOLVED_INTEREST = "NOT_CALCULATED_UNRESOLVED_INTEREST"
    NOT_CALCULATED_UNRESOLVED_CAPEX = "NOT_CALCULATED_UNRESOLVED_CAPEX"
    NOT_CALCULATED_NON_COMPARABLE_PERIOD = "NOT_CALCULATED_NON_COMPARABLE_PERIOD"
    INVALID_UPSTREAM_CONTRACT = "INVALID_UPSTREAM_CONTRACT"


class ConfidenceEnum(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNRESOLVED = "UNRESOLVED"


class QualityFlagEnum(str, Enum):
    INTEREST_DIVERGENCE = "INTEREST_DIVERGENCE"
    CAPITALIZED_INTEREST_RISK = "CAPITALIZED_INTEREST_RISK"
    TAX_RATE_VOLATILITY = "TAX_RATE_VOLATILITY"
    UNRESOLVED_DISCLOSURE = "UNRESOLVED_DISCLOSURE"
    NONE = "NONE"


class ObservationExclusionReasonEnum(str, Enum):
    STATISTICAL_OUTLIER = "STATISTICAL_OUTLIER"
    CYCLICAL_EXTREME = "CYCLICAL_EXTREME"
    NEGATIVE_FCFF = "NEGATIVE_FCFF"
    NONCOMPARABLE_PERIOD = "NONCOMPARABLE_PERIOD"
    INVALID_SOURCE = "INVALID_SOURCE"
    UNRESOLVED_LINEAGE = "UNRESOLVED_LINEAGE"
    NON_CALCULATED_PHASE2C = "NON_CALCULATED_PHASE2C"
    POLICY_REQUIREMENT_NOT_MET = "POLICY_REQUIREMENT_NOT_MET"


class HistoricalFcffObservationUsed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    source_period_start: date
    source_period_end: date
    historical_fcff: float
    currency: str
    production_status: HistoricalFcffProductionStatusEnum
    confidence: ConfidenceEnum
    source_phase2c_year_hash: str
    component_observation_ids: List[str]
    tax_policy_version: str
    interest_policy_version: str
    quality_flags: List[QualityFlagEnum] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_invariants(self) -> "HistoricalFcffObservationUsed":
        if not self.currency or not self.currency.strip():
            raise ValueError("currency cannot be empty.")
        if self.source_period_start >= self.source_period_end:
            raise ValueError(
                f"source_period_start ({self.source_period_start}) must be before source_period_end ({self.source_period_end})."
            )
        if not self.source_phase2c_year_hash or len(self.source_phase2c_year_hash.strip()) == 0:
            raise ValueError("source_phase2c_year_hash is required.")
        if not self.component_observation_ids or len(self.component_observation_ids) == 0:
            raise ValueError("component_observation_ids cannot be empty.")
        if self.production_status != HistoricalFcffProductionStatusEnum.CALCULATED:
            raise ValueError(f"HistoricalFcffObservationUsed requires production_status CALCULATED, got {self.production_status}.")
        if not self.tax_policy_version or not self.tax_policy_version.strip():
            raise ValueError("tax_policy_version is required.")
        if not self.interest_policy_version or not self.interest_policy_version.strip():
            raise ValueError("interest_policy_version is required.")
        return self


class HistoricalFcffObservationExcluded(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    source_period_start: Optional[date] = None
    source_period_end: Optional[date] = None
    source_phase2c_year_hash: Optional[str] = None
    exclusion_reason: ObservationExclusionReasonEnum
    source_status: str
    component_observation_ids: List[str] = Field(default_factory=list)
    quality_flags: List[QualityFlagEnum] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)


class NormalizationRoleAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    economic_classification: Optional[str] = None
    behavior_assessment_status: Optional[str] = None
    cycle_coverage_status: Optional[str] = None
    structural_break_status: Optional[str] = None
    selection_bias_status: Optional[str] = None
    assigned_role: Optional[NormalizationRoleEnum] = None
    role_assignment_status: RoleAssignmentStatusEnum
    blocking_reasons: List[str] = Field(default_factory=list)

    @classmethod
    def evaluate(
        cls,
        economic_classification: Optional[str],
        behavior_assessment_status: Optional[str],
        cycle_coverage_status: Optional[str],
        structural_break_status: Optional[str],
        selection_bias_status: Optional[str],
        allowed_behavior_statuses: Optional[set] = None,
    ) -> "NormalizationRoleAssessment":
        allowed_behavior = allowed_behavior_statuses or {"PRELIMINARY", "CONFIRMED_STABLE", "CONFIRMED_CYCLICAL"}
        blocking_reasons: List[str] = []

        if structural_break_status != "NOT_DETECTED":
            blocking_reasons.append(
                f"BLOCKED_STRUCTURAL_BREAK: Structural break status is {structural_break_status}, expected NOT_DETECTED."
            )
        if selection_bias_status != "RANDOM_OR_IMMATERIAL":
            blocking_reasons.append(
                f"BLOCKED_SELECTION_BIAS: Selection bias status is {selection_bias_status}, expected RANDOM_OR_IMMATERIAL."
            )
        if behavior_assessment_status not in allowed_behavior:
            blocking_reasons.append(
                f"BLOCKED_BEHAVIOR_STATUS: Behavior assessment status '{behavior_assessment_status}' does not permit role assignment."
            )

        if economic_classification == "STABLE":
            if not blocking_reasons:
                return cls(
                    economic_classification=economic_classification,
                    behavior_assessment_status=behavior_assessment_status,
                    cycle_coverage_status=cycle_coverage_status or "NOT_APPLICABLE",
                    structural_break_status=structural_break_status,
                    selection_bias_status=selection_bias_status,
                    assigned_role=NormalizationRoleEnum.NORMALIZED_FCFF,
                    role_assignment_status=RoleAssignmentStatusEnum.ASSIGNED,
                    blocking_reasons=[],
                )
        elif economic_classification == "CYCLICAL":
            if cycle_coverage_status != "FULL_CYCLE":
                blocking_reasons.append(
                    f"BLOCKED_CYCLE_COVERAGE: CYCLICAL classification requires FULL_CYCLE, got '{cycle_coverage_status}'."
                )
            if not blocking_reasons:
                return cls(
                    economic_classification=economic_classification,
                    behavior_assessment_status=behavior_assessment_status,
                    cycle_coverage_status=cycle_coverage_status,
                    structural_break_status=structural_break_status,
                    selection_bias_status=selection_bias_status,
                    assigned_role=NormalizationRoleEnum.MID_CYCLE_FCFF,
                    role_assignment_status=RoleAssignmentStatusEnum.ASSIGNED,
                    blocking_reasons=[],
                )
        else:
            blocking_reasons.append(
                f"BLOCKED_ECONOMIC_CLASSIFICATION: Classification '{economic_classification}' cannot receive a normalization role."
            )

        return cls(
            economic_classification=economic_classification,
            behavior_assessment_status=behavior_assessment_status,
            cycle_coverage_status=cycle_coverage_status,
            structural_break_status=structural_break_status,
            selection_bias_status=selection_bias_status,
            assigned_role=None,
            role_assignment_status=RoleAssignmentStatusEnum.BLOCKED,
            blocking_reasons=blocking_reasons,
        )


class ProductiveFcffNormalizationPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str
    version: str
    allowed_classifications: List[str]
    minimum_calculated_years: int
    require_contiguous_history: bool
    require_exact_phase2c_reconciliation: bool
    require_phase3a_methodological_validity: bool
    require_comparable_periods: bool
    require_no_structural_break: bool
    require_no_systematic_selection_bias: bool
    require_full_cycle_for_mid_cycle_role: bool
    allowed_methods: List[NormalizationMethodEnum]
    prohibited_observation_exclusion_reasons: List[ObservationExclusionReasonEnum]
    valuation_connection_status: str
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class ProductiveFcffNormalization(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    policy_id: str
    policy_version: str
    policy_hash: str
    normalization_method: Optional[NormalizationMethodEnum] = None
    normalization_role_assessment: Optional[NormalizationRoleAssessment] = None
    methodological_eligibility: MethodologicalEligibilityEnum
    productive_normalized_fcff: Optional[float] = None
    currency: str
    observations_used: List[HistoricalFcffObservationUsed] = Field(default_factory=list)
    observations_excluded: List[HistoricalFcffObservationExcluded] = Field(default_factory=list)
    source_phase2c_artifact_reference: str
    source_phase2c_artifact_hash: str
    source_phase2c_canonical_hash: str
    source_phase3a_assessment_reference: str
    source_phase3a_assessment_hash: str
    source_phase3a_canonical_hash: str
    source_reconciliation_status: str
    source_certification_v2_reference: Optional[str] = None
    source_certification_v2_hash: Optional[str] = None
    source_certification_v2_canonical_hash: Optional[str] = None
    certification_status: Optional[str] = None
    valuation_eligibility: str = "NOT_AUTHORIZED"
    dcf_connection: str = "NOT_IMPLEMENTED"
    blocking_reasons: List[str] = Field(default_factory=list)
    artifact_content_hash: Optional[str] = None
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def years_used(self) -> List[int]:
        return [obs.fiscal_year for obs in self.observations_used]

    @property
    def normalization_role(self) -> Optional[NormalizationRoleEnum]:
        return self.normalization_role_assessment.assigned_role if self.normalization_role_assessment else None

    @property
    def normalized_fcff(self) -> Optional[float]:
        return self.productive_normalized_fcff

    @property
    def valuation_input_eligibility(self) -> str:
        return self.valuation_eligibility

    @property
    def observations_assessed(self) -> int:
        return len(self.observations_used) + len(self.observations_excluded)

    @model_validator(mode="after")
    def validate_invariants(self) -> "ProductiveFcffNormalization":
        # Check eligibility invariants
        if self.methodological_eligibility == MethodologicalEligibilityEnum.ELIGIBLE:
            if self.productive_normalized_fcff is None:
                raise ValueError("ELIGIBLE normalization requires non-null productive_normalized_fcff.")
            if len(self.observations_used) < 5:
                raise ValueError(
                    f"ELIGIBLE normalization requires at least 5 observations, got {len(self.observations_used)}."
                )
            if len(self.blocking_reasons) > 0:
                raise ValueError(f"ELIGIBLE normalization cannot have blocking reasons, got: {self.blocking_reasons}")
            if self.valuation_eligibility != "NOT_AUTHORIZED":
                raise ValueError(f"valuation_eligibility must be NOT_AUTHORIZED, got {self.valuation_eligibility}")
            if self.dcf_connection != "NOT_IMPLEMENTED":
                raise ValueError(f"dcf_connection must be NOT_IMPLEMENTED, got {self.dcf_connection}")
        elif self.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED:
            if self.productive_normalized_fcff is not None:
                raise ValueError("BLOCKED normalization must have productive_normalized_fcff == None.")
            if len(self.blocking_reasons) == 0:
                raise ValueError("BLOCKED normalization must specify at least one blocking reason.")
            if self.valuation_eligibility != "NOT_AUTHORIZED":
                raise ValueError(f"valuation_eligibility must be NOT_AUTHORIZED, got {self.valuation_eligibility}")

        # Check observation consistency if observations_used are present
        if self.observations_used:
            fys = [obs.fiscal_year for obs in self.observations_used]
            if len(fys) != len(set(fys)):
                raise ValueError(f"Duplicate fiscal years found in observations_used: {fys}")

            temp_keys = [(obs.source_period_start, obs.source_period_end) for obs in self.observations_used]
            if len(temp_keys) != len(set(temp_keys)):
                raise ValueError(f"Duplicate temporal keys found in observations_used: {temp_keys}")

            for i in range(len(self.observations_used) - 1):
                cur = self.observations_used[i]
                nxt = self.observations_used[i + 1]
                if cur.source_period_start > nxt.source_period_start:
                    raise ValueError(
                        f"Observations are not ordered chronologically: {cur.source_period_start} > {nxt.source_period_start}"
                    )
                if cur.source_period_end > nxt.source_period_start:
                    raise ValueError(
                        f"Overlapping observation periods detected: {cur.source_period_end} > {nxt.source_period_start}"
                    )

            for obs in self.observations_used:
                if obs.currency != self.currency:
                    raise ValueError(
                        f"Observation currency '{obs.currency}' does not match series currency '{self.currency}'."
                    )
                if obs.production_status != HistoricalFcffProductionStatusEnum.CALCULATED:
                    raise ValueError(
                        f"Observation production_status must be CALCULATED, got '{obs.production_status}'."
                    )

        return self

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class ProductiveFcffNormalizationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    policy_id: str
    policy_hash: str
    scope_entities_count: int
    eligible_productive_methodology_count: int
    blocked_productive_methodology_count: int
    authorized_for_valuation_count: int = 0
    not_authorized_for_valuation_count: int
    productive_normalization_status: str
    dcf_connection: str = "NOT_IMPLEMENTED"
    evaluations: List[ProductiveFcffNormalization] = Field(default_factory=list)
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    artifact_content_hash: Optional[str] = None

    @model_validator(mode="after")
    def validate_report_invariants(self) -> "ProductiveFcffNormalizationReport":
        total = len(self.evaluations)
        if self.scope_entities_count != total:
            raise ValueError(f"scope_entities_count ({self.scope_entities_count}) != len(evaluations) ({total})")
        if self.authorized_for_valuation_count != 0:
            raise ValueError(
                f"authorized_for_valuation_count must be 0, got {self.authorized_for_valuation_count}"
            )
        if self.not_authorized_for_valuation_count != total:
            raise ValueError(
                f"not_authorized_for_valuation_count ({self.not_authorized_for_valuation_count}) != total ({total})"
            )
        if self.eligible_productive_methodology_count + self.blocked_productive_methodology_count != total:
            raise ValueError(
                f"eligible ({self.eligible_productive_methodology_count}) + blocked ({self.blocked_productive_methodology_count}) != total ({total})"
            )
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


class ProductiveNormalizationValidatedInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    currency: str
    p2c_series: HistoricalFcffSeries
    p2c_artifact_reference: str
    p2c_artifact_physical_hash: str
    p2c_canonical_hash: str
    p3a_assessment: FcffNormalizationMethodAssessment
    p3a_assessment_reference: str
    p3a_assessment_physical_hash: str
    p3a_canonical_hash: str
    source_phase2c_run_id: str
    source_phase3a_run_id: str
    source_reconciliation_status: str
    policy: ProductiveFcffNormalizationPolicy
    methodological_certification_v2: Optional[Any] = None
    certification_reference: Optional[str] = None
    certification_filesystem_sha256: Optional[str] = None
    certification_canonical_hash: Optional[str] = None
    certification_verification_status: Optional[str] = None
