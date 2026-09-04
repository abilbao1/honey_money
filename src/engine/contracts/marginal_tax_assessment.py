import json
import hashlib
from datetime import datetime, timezone
from enum import Enum
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, ConfigDict, Field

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

class TaxCandidateMethodEnum(str, Enum):
    REPORTED_EFFECTIVE_TAX_RATE = "REPORTED_EFFECTIVE_TAX_RATE"
    PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE = "PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE"
    STATUTORY_FEDERAL_RATE = "STATUTORY_FEDERAL_RATE"
    ZERO_CURRENT_TAX_BENEFIT_SENSITIVITY = "ZERO_CURRENT_TAX_BENEFIT_SENSITIVITY"

class TaxCandidateCalculationStatusEnum(str, Enum):
    CALCULATED_USABLE = "CALCULATED_USABLE"
    CALCULATED_DIAGNOSTIC = "CALCULATED_DIAGNOSTIC"
    CALCULATED_LOW_EVIDENCE = "CALCULATED_LOW_EVIDENCE"
    NOT_APPLICABLE_UNUSABLE_OBSERVED_RATE = "NOT_APPLICABLE_UNUSABLE_OBSERVED_RATE"
    NOT_CALCULATED_SOURCE_NOT_AVAILABLE = "NOT_CALCULATED_SOURCE_NOT_AVAILABLE"
    NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS = "NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS"
    NOT_APPLICABLE_CROSSES_RATE_REGIMES = "NOT_APPLICABLE_CROSSES_RATE_REGIMES"
    ZERO_ELIGIBLE_INTEREST_CONFIRMED = "ZERO_ELIGIBLE_INTEREST_CONFIRMED"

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

class IssuerTaxJurisdictionAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    statutory_reference_id: Optional[str] = None
    issuer_tax_status: IssuerTaxStatusEnum
    jurisdiction_basis: str
    evidence_references: List[str] = Field(default_factory=list)
    assessment_confidence: str = "HIGH"
    blocking_reasons: List[str] = Field(default_factory=list)

class MarginalTaxCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: TaxCandidateMethodEnum
    calculation_status: TaxCandidateCalculationStatusEnum
    candidate_rate: Optional[float] = None
    observed_rate: Optional[float] = None
    after_tax_interest_adjustment: Optional[float] = None
    diagnostic_fcff: Optional[float] = None
    source: str
    evidence_status: str
    confidence: str
    limitations: List[str] = Field(default_factory=list)
    valuation_eligibility: str = "NOT_AUTHORIZED"

class MarginalTaxYearAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    period_start: str
    period_end: str
    original_cfo: float
    original_capex: float
    original_eligible_interest_expense: float
    original_interest_paid: Optional[float] = None
    interest_paid_participates_in_calculation: bool = False
    pretax_income: Optional[float] = None
    income_tax_expense: Optional[float] = None
    observed_rate: Optional[float] = None
    observed_rate_status: str = "UNRESOLVED"
    assessment_status: str = "DIAGNOSTIC_EVALUATED"
    debt_and_interest_status: str = "DEBT_STATUS_UNRESOLVED"
    reported_tax_rate_usable: bool
    realization_status: MarginalTaxShieldRealizationStatusEnum
    period_comparability_status: PeriodComparabilityStatusEnum = PeriodComparabilityStatusEnum.COMPARABLE
    candidates: Dict[str, MarginalTaxCandidate] = Field(default_factory=dict)
    recommended_tax_rate: Optional[float] = None
    recommended_diagnostic_fcff: Optional[float] = None
    tax_policy_recommendation: TaxPolicyRecommendationEnum = TaxPolicyRecommendationEnum.INSUFFICIENT_EVIDENCE
    valuation_eligibility: str = "NOT_AUTHORIZED"
    blocking_reasons: List[str] = Field(default_factory=list)
    diagnostic_notes: List[str] = Field(default_factory=list)

class MarginalTaxAssessmentSeries(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    identity_lineage: str = "EXACT_MATCH"
    run_id: str
    jurisdiction_assessment: IssuerTaxJurisdictionAssessment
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
