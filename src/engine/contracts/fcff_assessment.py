from enum import Enum
from typing import List, Optional
from datetime import datetime, timezone
from pydantic import BaseModel, Field, ConfigDict

from src.engine.contracts.enums import AvailabilityStatusEnum

class FcffCandidateMethodEnum(str, Enum):
    ACCRUAL_INTEREST_ADJUSTED = "ACCRUAL_INTEREST_ADJUSTED"
    CASH_INTEREST_ADJUSTED = "CASH_INTEREST_ADJUSTED"

class TaxRateSourceEnum(str, Enum):
    REPORTED_EFFECTIVE_TAX_RATE = "REPORTED_EFFECTIVE_TAX_RATE"
    CASH_TAX_RATE = "CASH_TAX_RATE"

class TaxRateClassificationEnum(str, Enum):
    USABLE = "USABLE"
    NEGATIVE_PRETAX_INCOME = "NEGATIVE_PRETAX_INCOME"
    NEAR_ZERO_DENOMINATOR = "NEAR_ZERO_DENOMINATOR"
    NEGATIVE_RATE = "NEGATIVE_RATE"
    RATE_ABOVE_ONE = "RATE_ABOVE_ONE"
    MISSING_COMPONENT = "MISSING_COMPONENT"
    UNRESOLVED = "UNRESOLVED"

class InterestClassificationEnum(str, Enum):
    GROSS_INTEREST_EXPENSE = "GROSS_INTEREST_EXPENSE"
    NET_INTEREST_EXPENSE = "NET_INTEREST_EXPENSE"
    NONOPERATING_INTEREST_EXPENSE = "NONOPERATING_INTEREST_EXPENSE"
    INTEREST_PAID = "INTEREST_PAID"
    CAPITALIZED_INTEREST = "CAPITALIZED_INTEREST"
    EXPLICIT_ZERO = "EXPLICIT_ZERO"
    NOT_REPORTED = "NOT_REPORTED"
    UNRESOLVED = "UNRESOLVED"

class CapitalizedInterestTreatmentEnum(str, Enum):
    REPORTED = "REPORTED"
    EXPLICIT_ZERO = "EXPLICIT_ZERO"
    NOT_REPORTED = "NOT_REPORTED"
    UNRESOLVED = "UNRESOLVED"
    NOT_ASSESSED = "NOT_ASSESSED"

class InterestExpenseSemanticsEnum(str, Enum):
    INTEREST_EXPENSE_RECONCILED = "INTEREST_EXPENSE_RECONCILED"
    INTEREST_EXPENSE_INCOMPLETE = "INTEREST_EXPENSE_INCOMPLETE"
    INTEREST_EXPENSE_WRONG_CONCEPT = "INTEREST_EXPENSE_WRONG_CONCEPT"
    INTEREST_PAID_PERIOD_MISMATCH = "INTEREST_PAID_PERIOD_MISMATCH"
    UNRESOLVED_INTEREST_SEMANTICS = "UNRESOLVED_INTEREST_SEMANTICS"

class DebtAndInterestStatusEnum(str, Enum):
    DEBT_PRESENT_INTEREST_REPORTED = "DEBT_PRESENT_INTEREST_REPORTED"
    DEBT_PRESENT_INTEREST_MISSING = "DEBT_PRESENT_INTEREST_MISSING"
    NO_DEBT_CONFIRMED = "NO_DEBT_CONFIRMED"
    DEBT_STATUS_UNRESOLVED = "DEBT_STATUS_UNRESOLVED"

class CapitalizedInterestRiskEnum(str, Enum):
    LOW_RISK = "LOW_RISK"
    POTENTIALLY_MATERIAL = "POTENTIALLY_MATERIAL"
    MATERIAL_REPORTED = "MATERIAL_REPORTED"
    UNRESOLVED = "UNRESOLVED"

class DivergenceDirectionEnum(str, Enum):
    EXPENSE_EXCEEDS_PAID = "EXPENSE_EXCEEDS_PAID"
    PAID_EXCEEDS_EXPENSE = "PAID_EXCEEDS_EXPENSE"
    MIXED = "MIXED"
    NO_DATA = "NO_DATA"

class DebtAndInterestAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: DebtAndInterestStatusEnum
    total_debt: Optional[float] = None
    short_term_debt: Optional[float] = None
    long_term_debt: Optional[float] = None
    finance_leases: Optional[float] = None
    has_explicit_zero_debt: bool = False
    interest_adjustment_allowed: bool = False
    notes: List[str] = Field(default_factory=list)

class CapitalizedInterestRiskAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    risk_level: CapitalizedInterestRiskEnum
    capex_intensity_ratio: Optional[float] = None
    capex_intensity_threshold: float = 0.15
    reported_capitalized_interest: Optional[float] = None
    confidence_impact: str = "NO_DEGRADATION"
    notes: List[str] = Field(default_factory=list)

class FcffCalculationStatusEnum(str, Enum):
    CALCULATED_DIAGNOSTIC = "CALCULATED_DIAGNOSTIC"
    NOT_CALCULATED_MISSING_COMPONENT = "NOT_CALCULATED_MISSING_COMPONENT"
    NOT_CALCULATED_UNRELIABLE_TAX_RATE = "NOT_CALCULATED_UNRELIABLE_TAX_RATE"
    NOT_CALCULATED_UNRESOLVED_INTEREST = "NOT_CALCULATED_UNRESOLVED_INTEREST"
    NOT_CALCULATED_NON_COMPARABLE_PERIOD = "NOT_CALCULATED_NON_COMPARABLE_PERIOD"

class ConfidenceEnum(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    NOT_ASSESSED = "NOT_ASSESSED"

class FcffRecommendationStatusEnum(str, Enum):
    ACCRUAL_INTEREST_VARIANT_SUPPORTED = "ACCRUAL_INTEREST_VARIANT_SUPPORTED"
    CASH_INTEREST_VARIANT_SUPPORTED = "CASH_INTEREST_VARIANT_SUPPORTED"
    BOTH_INTEREST_VARIANTS_SUPPORTED = "BOTH_INTEREST_VARIANTS_SUPPORTED"
    INSUFFICIENT_COMPONENT_COVERAGE = "INSUFFICIENT_COMPONENT_COVERAGE"
    UNRESOLVED_INTEREST_SEMANTICS = "UNRESOLVED_INTEREST_SEMANTICS"
    UNRELIABLE_TAX_DATA = "UNRELIABLE_TAX_DATA"
    NOPAT_UNSUPPORTED_MISSING_WORKING_CAPITAL = "NOPAT_UNSUPPORTED_MISSING_WORKING_CAPITAL"

class TaxAssessmentYear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    pretax_income: Optional[float] = None
    revenue: Optional[float] = None
    pretax_margin: Optional[float] = None
    income_tax_expense: Optional[float] = None
    cash_taxes_paid: Optional[float] = None
    reported_effective_tax_rate: Optional[float] = None
    reported_tax_rate_status: TaxRateClassificationEnum
    cash_tax_rate: Optional[float] = None
    cash_tax_rate_status: TaxRateClassificationEnum
    near_zero_pretax_margin_threshold: float = 0.01
    observation_ids: List[str] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)

class InterestAssessmentYear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    interest_expense: Optional[float] = None
    interest_expense_tag: Optional[str] = None
    interest_expense_type: InterestClassificationEnum
    interest_paid: Optional[float] = None
    interest_paid_type: InterestClassificationEnum
    capitalized_interest: Optional[float] = None
    capitalized_interest_status: CapitalizedInterestTreatmentEnum
    capitalized_interest_treatment: str = "NOT_ASSESSED"
    expense_vs_paid_delta: Optional[float] = None
    expense_vs_paid_delta_pct: Optional[float] = None
    gross_interest_delta: Optional[float] = None
    gross_interest_delta_pct: Optional[float] = None
    candidate_delta_after_tax: Optional[float] = None
    candidate_delta_after_tax_pct: Optional[float] = None
    debt_status: DebtAndInterestStatusEnum = DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED
    interest_semantics_status: InterestExpenseSemanticsEnum = InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS
    debt_assessment: Optional[DebtAndInterestAssessment] = None
    capitalized_interest_risk: Optional[CapitalizedInterestRiskAssessment] = None
    is_net_interest: bool = False
    observation_ids: List[str] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)

class WorkingCapitalAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    component_available: bool = False
    availability_state: AvailabilityStatusEnum = AvailabilityStatusEnum.NOT_REPORTED
    supported_years: List[int] = Field(default_factory=list)
    missing_years: List[int] = Field(default_factory=list)
    method_status: str = "UNSUPPORTED_MISSING_WORKING_CAPITAL"
    blocking_reasons: List[str] = Field(default_factory=list)
    upstream_references: List[str] = Field(default_factory=list)

class ProvisionalFcffCandidateYear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    method: FcffCandidateMethodEnum
    operating_cash_flow: Optional[float] = None
    interest_component: Optional[float] = None
    interest_component_type: InterestClassificationEnum
    interest_source_tag: Optional[str] = None
    tax_rate: Optional[float] = None
    tax_rate_source: TaxRateSourceEnum
    tax_rate_status: TaxRateClassificationEnum
    capex: Optional[float] = None
    provisional_fcff_candidate: Optional[float] = None
    calculation_status: FcffCalculationStatusEnum
    confidence: ConfidenceEnum = ConfidenceEnum.NOT_ASSESSED
    component_observation_ids: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)
    quality_flags: List[str] = Field(default_factory=list)

class MethodCoverageAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accrual_variant_calculable_years: List[int] = Field(default_factory=list)
    cash_variant_calculable_years: List[int] = Field(default_factory=list)
    joint_variants_calculable_years: List[int] = Field(default_factory=list)
    accrual_variant_supported_for_company: bool = False
    cash_variant_supported_for_company: bool = False
    nopat_method_supported_for_company: bool = False
    nopat_method_status: str = "UNSUPPORTED_MISSING_WORKING_CAPITAL"
    coverage_notes: List[str] = Field(default_factory=list)

class VariantComparisonYear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    tax_rate_source: TaxRateSourceEnum
    accrual_candidate_fcff: Optional[float] = None
    cash_candidate_fcff: Optional[float] = None
    absolute_difference: Optional[float] = None
    percentage_difference: Optional[float] = None
    gross_interest_delta: Optional[float] = None
    gross_interest_delta_pct: Optional[float] = None
    candidate_delta_after_tax: Optional[float] = None
    candidate_delta_after_tax_pct: Optional[float] = None
    difference_explanation: str = ""

class HistoricalFcffMethodologyAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    upstream_run_id: str
    artifact_content_hash: str
    assessment_version: str = "1.0.0"
    assessment_status: str = "COMPLETED"
    identity_status: str = "IDENTITY_VERIFIED"
    years_assessed: List[int] = Field(default_factory=list)
    comparable_years: List[int] = Field(default_factory=list)
    non_comparable_years: List[int] = Field(default_factory=list)
    method_coverage: MethodCoverageAssessment
    interest_component_assessment: List[InterestAssessmentYear] = Field(default_factory=list)
    tax_component_assessment: List[TaxAssessmentYear] = Field(default_factory=list)
    working_capital_assessment: WorkingCapitalAssessment
    provisional_candidates: List[ProvisionalFcffCandidateYear] = Field(default_factory=list)
    variant_comparisons: List[VariantComparisonYear] = Field(default_factory=list)
    data_quality_issues: List[str] = Field(default_factory=list)
    recommended_method: Optional[FcffCandidateMethodEnum] = None
    recommendation_status: FcffRecommendationStatusEnum
    blocking_reasons: List[str] = Field(default_factory=list)
    assessed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class TickerCoverageSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    evaluable: bool
    upstream_run_id: str = ""
    artifact_reference: Optional[str] = None
    artifact_content_hash: Optional[str] = None
    source_dataset_hash: Optional[str] = None
    identity_status: Optional[str] = None
    assessment_status: Optional[str] = None
    ineligibility_cause: Optional[str] = None
    invalid_reason: Optional[str] = None
    declared_ticker: Optional[str] = None
    actual_entity_ticker: Optional[str] = None
    declared_or_used_cik: Optional[str] = None
    comparable_years_count: int = 0
    accrual_calculable_years_count: int = 0
    cash_calculable_years_count: int = 0
    median_expense_vs_paid_delta_pct: Optional[float] = None
    max_absolute_expense_vs_paid_delta: Optional[float] = None
    material_divergence_years_count: int = 0
    persistent_direction: DivergenceDirectionEnum = DivergenceDirectionEnum.NO_DATA
    material_divergence_threshold_pct: float = 10.0
    capitalized_interest_overall_risk: CapitalizedInterestRiskEnum = CapitalizedInterestRiskEnum.LOW_RISK
    debt_overall_status: DebtAndInterestStatusEnum = DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED
    interest_semantics_status: InterestExpenseSemanticsEnum = InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS
    recommendation_status: FcffRecommendationStatusEnum
    recommended_method: Optional[str] = None
    notes: List[str] = Field(default_factory=list)

class HistoricalFcffCoverageReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_version: str = "1.0.0"
    upstream_run_id: str
    aggregate_input_mode: str = "SINGLE_UPSTREAM_RUN"
    upstream_runs_used: List[str] = Field(default_factory=list)
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    total_tickers_requested: int
    evaluable_tickers_count: int
    non_evaluable_tickers_count: int
    invalid_identity_tickers_count: int = 0
    invalid_identity_tickers: List[str] = Field(default_factory=list)
    missing_artifact_tickers_count: int = 0
    missing_artifact_tickers: List[str] = Field(default_factory=list)
    accrual_supported_tickers: List[str] = Field(default_factory=list)
    cash_supported_tickers: List[str] = Field(default_factory=list)
    both_supported_tickers: List[str] = Field(default_factory=list)
    insufficient_coverage_tickers: List[str] = Field(default_factory=list)
    median_universe_interest_divergence_pct: Optional[float] = None
    companies_with_material_interest_divergence: List[str] = Field(default_factory=list)
    companies_with_capitalized_interest_risk: List[str] = Field(default_factory=list)
    nopat_method_status: str = "UNSUPPORTED_MISSING_WORKING_CAPITAL"
    ticker_summaries: List[TickerCoverageSummary] = Field(default_factory=list)
    overall_methodological_conclusion: str
