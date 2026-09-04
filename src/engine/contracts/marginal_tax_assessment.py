import json
import hashlib
from datetime import datetime, timezone
from enum import Enum
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

class TaxScopeEnum(str, Enum):
    FEDERAL = "FEDERAL"
    SUBNATIONAL = "SUBNATIONAL"
    COMBINED = "COMBINED"

class IssuerTaxStatusEnum(str, Enum):
    DOMESTIC_CORPORATION_FEDERAL_RATE_APPLICABLE = "DOMESTIC_CORPORATION_FEDERAL_RATE_APPLICABLE"
    FOREIGN_OR_MULTINATIONAL_NEXUS_UNRESOLVED = "FOREIGN_OR_MULTINATIONAL_NEXUS_UNRESOLVED"
    STATUTORY_EXCEPTION_POSSIBLE = "STATUTORY_EXCEPTION_POSSIBLE"
    UNRESOLVED = "UNRESOLVED"

class MarginalTaxShieldRealizationStatusEnum(str, Enum):
    CURRENT_PERIOD_DEDUCTION_SUPPORTED = "CURRENT_PERIOD_DEDUCTION_SUPPORTED"
    DEFERRED_DEDUCTION_CARRYFORWARD_SUPPORTED = "DEFERRED_DEDUCTION_CARRYFORWARD_SUPPORTED"
    DEDUCTION_DISALLOWED_OR_UNAVAILABLE = "DEDUCTION_DISALLOWED_OR_UNAVAILABLE"
    ZERO_ELIGIBLE_INTEREST_CONFIRMED = "ZERO_ELIGIBLE_INTEREST_CONFIRMED"
    TAX_SHIELD_REALIZATION_UNRESOLVED = "TAX_SHIELD_REALIZATION_UNRESOLVED"

class JurisdictionBasisEnum(str, Enum):
    STRUCTURED_UPSTREAM_EVIDENCE = "STRUCTURED_UPSTREAM_EVIDENCE"
    VERIFIED_STATUTORY_REFERENCE = "VERIFIED_STATUTORY_REFERENCE"
    INSUFFICIENT_STRUCTURED_EVIDENCE = "INSUFFICIENT_STRUCTURED_EVIDENCE"

class AssessmentConfidenceEnum(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INSUFFICIENT = "INSUFFICIENT"

class TaxCatalogMethodEnum(str, Enum):
    REPORTED_EFFECTIVE_TAX_RATE = "REPORTED_EFFECTIVE_TAX_RATE"
    PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE = "PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE"
    STATUTORY_FEDERAL_RATE = "STATUTORY_FEDERAL_RATE"
    NO_CURRENT_TAX_BENEFIT_SENSITIVITY = "NO_CURRENT_TAX_BENEFIT_SENSITIVITY"

class CandidateTypeEnum(str, Enum):
    ORDINARY_TAX_POLICY = "ORDINARY_TAX_POLICY"
    SENSITIVITY_BOUND = "SENSITIVITY_BOUND"

class SelectionEligibilityEnum(str, Enum):
    ELIGIBLE = "ELIGIBLE"
    DIAGNOSTIC_ONLY = "DIAGNOSTIC_ONLY"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    BLOCKED = "BLOCKED"

class TaxCandidateCalculationStatusEnum(str, Enum):
    CALCULATED_USABLE = "CALCULATED_USABLE"
    CALCULATED_DIAGNOSTIC = "CALCULATED_DIAGNOSTIC"
    CALCULATED_LOW_EVIDENCE = "CALCULATED_LOW_EVIDENCE"
    NOT_APPLICABLE_UNUSABLE_OBSERVED_RATE = "NOT_APPLICABLE_UNUSABLE_OBSERVED_RATE"
    NOT_CALCULATED_UNRESOLVED_JURISDICTION = "NOT_CALCULATED_UNRESOLVED_JURISDICTION"
    NOT_CALCULATED_SOURCE_NOT_AVAILABLE = "NOT_CALCULATED_SOURCE_NOT_AVAILABLE"
    NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS = "NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS"
    ZERO_ELIGIBLE_INTEREST_CONFIRMED = "ZERO_ELIGIBLE_INTEREST_CONFIRMED"

class ObservedTaxAnomalyTypeEnum(str, Enum):
    NEGATIVE_PRETAX_INCOME = "NEGATIVE_PRETAX_INCOME"
    NEGATIVE_RATE = "NEGATIVE_RATE"
    RATE_OUTSIDE_USABLE_RANGE = "RATE_OUTSIDE_USABLE_RANGE"
    ZERO_PRETAX_INCOME = "ZERO_PRETAX_INCOME"
    MISSING_PRETAX_INCOME = "MISSING_PRETAX_INCOME"
    MISSING_TAX_EXPENSE = "MISSING_TAX_EXPENSE"
    REPORTED_USABLE = "REPORTED_USABLE"
    NONE = "NONE"

class PeriodComparabilityStatusEnum(str, Enum):
    COMPARABLE = "COMPARABLE"
    NON_COMPARABLE_PERIOD_SHIFT_AND_GAP = "NON_COMPARABLE_PERIOD_SHIFT_AND_GAP"
    NON_COMPARABLE_STRUCTURAL_BREAK = "NON_COMPARABLE_STRUCTURAL_BREAK"

class TaxPolicyRecommendationEnum(str, Enum):
    REPORTED_RATE_ADOPTED = "REPORTED_RATE_ADOPTED"
    ZERO_INTEREST_EXEMPT = "ZERO_INTEREST_EXEMPT"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"

class StatutoryTaxRateReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    statutory_reference_id: str
    jurisdiction_code: str
    tax_scope: TaxScopeEnum
    subnational_tax_treatment: str = "NOT_INCLUDED"
    rate: float
    valid_from: str
    valid_to: Optional[str] = None
    authority_name: str
    authority_reference: str
    retrieved_at: str
    data_cutoff: str
    version: str
    artifact_content_hash: str

    def compute_canonical_hash(self) -> str:
        data = self.model_dump()
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, indent=2).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash

class IssuerTaxJurisdictionAvailabilityAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    statutory_reference_id: Optional[str] = None
    issuer_tax_status: IssuerTaxStatusEnum = IssuerTaxStatusEnum.UNRESOLVED
    jurisdiction_basis: JurisdictionBasisEnum = JurisdictionBasisEnum.INSUFFICIENT_STRUCTURED_EVIDENCE
    evidence_references: List[str] = Field(default_factory=list)
    assessment_confidence: AssessmentConfidenceEnum = AssessmentConfidenceEnum.INSUFFICIENT
    blocking_reasons: List[str] = Field(default_factory=list)

IssuerTaxJurisdictionAssessment = IssuerTaxJurisdictionAvailabilityAssessment

class CashTaxReconciliation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observed_cash_tax_rates: List[Dict[str, Any]] = Field(default_factory=list)
    median_cash_tax_rate: Optional[float] = None
    coverage: str = "MULTIYEAR_CASH_TAX"
    limitations: List[str] = Field(default_factory=list)
    role: str = "RECONCILIATION_ONLY"
    selection_eligibility: str = "NOT_ELIGIBLE"

class TaxCandidateAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: TaxCatalogMethodEnum
    candidate_type: CandidateTypeEnum = CandidateTypeEnum.ORDINARY_TAX_POLICY
    candidate_rate: Optional[float] = None
    calculation_status: TaxCandidateCalculationStatusEnum
    source_type: str
    years_used: List[int] = Field(default_factory=list)
    years_excluded: List[int] = Field(default_factory=list)
    exclusion_reasons: List[str] = Field(default_factory=list)
    coverage: str = "MULTIYEAR_HISTORICAL"
    stability: str = "DIAGNOSTIC"
    applicable_to_loss_year: bool = False
    selection_eligibility: SelectionEligibilityEnum = SelectionEligibilityEnum.NOT_ELIGIBLE
    confidence: AssessmentConfidenceEnum = AssessmentConfidenceEnum.INSUFFICIENT
    blocking_reasons: List[str] = Field(default_factory=list)

class DiagnosticFcffCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: TaxCatalogMethodEnum
    candidate_type: CandidateTypeEnum
    candidate_tax_rate: float
    after_tax_interest_adjustment: float
    diagnostic_fcff: float
    calculation_status: str
    source: str
    valuation_eligibility: str = "NOT_AUTHORIZED"
    blocking_reasons: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)

class MarginalTaxYearAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    period_start: str
    period_end: str
    original_cfo: Optional[float] = None
    original_capex: Optional[float] = None
    original_eligible_interest_expense: Optional[float] = None
    original_interest_paid: Optional[float] = None
    interest_paid_participates_in_calculation: bool = False
    pretax_income: Optional[float] = None
    income_tax_expense: Optional[float] = None
    observed_rate: Optional[float] = None
    observed_tax_rate_status: str = "UNRESOLVED"
    observed_tax_anomaly_type: ObservedTaxAnomalyTypeEnum = ObservedTaxAnomalyTypeEnum.NONE
    economic_tax_anomaly_cause: str = "UNRESOLVED"
    assessment_status: str = "DIAGNOSTIC_EVALUATED"
    debt_and_interest_status: str = "DEBT_STATUS_UNRESOLVED"
    interest_semantics_status: str = "INTEREST_EXPENSE_RECONCILED"
    reported_tax_rate_usable: bool
    realization_status: MarginalTaxShieldRealizationStatusEnum
    period_comparability_status: PeriodComparabilityStatusEnum = PeriodComparabilityStatusEnum.COMPARABLE
    normalized_series_inclusion: str = "NOT_AUTHORIZED"
    interest_methodology_source_artifact: Optional[str] = None
    interest_methodology_source_field: Optional[str] = None
    interest_methodology_source_value: Optional[str] = None
    interest_methodology_source_hash: Optional[str] = None
    cash_tax_reconciliation: Optional[CashTaxReconciliation] = None
    tax_candidates: List[TaxCandidateAssessment] = Field(default_factory=list)
    diagnostic_fcff_candidates: List[DiagnosticFcffCandidate] = Field(default_factory=list)
    recommended_tax_rate: Optional[float] = None
    recommended_diagnostic_fcff: Optional[float] = None
    tax_policy_recommendation: TaxPolicyRecommendationEnum = TaxPolicyRecommendationEnum.INSUFFICIENT_EVIDENCE
    valuation_eligibility: str = "NOT_AUTHORIZED"
    blocking_reasons: List[str] = Field(default_factory=list)
    diagnostic_notes: List[str] = Field(default_factory=list)

    @field_validator("tax_candidates")
    @classmethod
    def validate_unique_tax_candidates(cls, v: List[TaxCandidateAssessment]) -> List[TaxCandidateAssessment]:
        methods = [c.method for c in v]
        if len(methods) != len(set(methods)):
            raise ValueError(f"Duplicate method found in tax_candidates: {methods}")
        sens_types = [c.candidate_type for c in v if c.candidate_type == CandidateTypeEnum.SENSITIVITY_BOUND]
        if len(sens_types) > 1:
            raise ValueError(f"Multiple sensitivities found in tax_candidates: {sens_types}")
        return v

    @model_validator(mode="after")
    def validate_fcff_candidates_origin(self) -> "MarginalTaxYearAssessment":
        tax_methods = {c.method for c in self.tax_candidates}
        for fcff_cand in self.diagnostic_fcff_candidates:
            if fcff_cand.method not in tax_methods:
                raise ValueError(
                    f"Diagnostic FCFF candidate method '{fcff_cand.method}' has no originating candidate in tax_candidates!"
                )
        return self

    @model_validator(mode="after")
    def validate_blocked_semantics_empty_candidates(self) -> "MarginalTaxYearAssessment":
        if self.assessment_status in ("BLOCKED_UNRESOLVED_ZERO_INTEREST_SEMANTICS", "BLOCKED_UNRESOLVED_INTEREST_SEMANTICS"):
            if len(self.diagnostic_fcff_candidates) > 0:
                raise ValueError(
                    f"diagnostic_fcff_candidates must be empty when assessment_status is {self.assessment_status}!"
                )
        return self

class MarginalTaxAssessmentSeries(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    identity_lineage: str = "EXACT_MATCH"
    run_id: str
    jurisdiction_assessment: IssuerTaxJurisdictionAvailabilityAssessment
    statutory_reference: Optional[StatutoryTaxRateReference] = None
    profitable_years_count: int = 0
    profitable_years_usable_rates: List[float] = Field(default_factory=list)
    profitable_years_median_rate: Optional[float] = None
    years: List[MarginalTaxYearAssessment] = Field(default_factory=list)
    phase3b_status: str = "DIAGNOSTIC_COMPLETED"
    production_tax_policy: str = "NOT_SELECTED"
    normalized_fcff: str = "NOT_CREATED"
    valuation_eligibility: str = "NOT_AUTHORIZED"
    normalized_series_inclusion: str = "NOT_AUTHORIZED"
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump()
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

class MarginalTaxDiagnosticReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    phase3b_status: str = "DIAGNOSTIC_COMPLETED"
    production_tax_policy: str = "NOT_SELECTED"
    valuation_eligibility: str = "NOT_AUTHORIZED"
    evaluated_cases: List[Dict[str, Any]] = Field(default_factory=list)
    global_blocking_reasons: List[str] = Field(default_factory=list)
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
