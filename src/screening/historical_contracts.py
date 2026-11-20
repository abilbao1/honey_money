from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

class FactObservationRef(BaseModel):
    source_tag: str
    concept: str
    accession_number: str
    filed_date: str
    form: str
    frame: Optional[str] = None

class CandidateObservation(BaseModel):
    source_tag: str
    concept: str
    form: str
    filed_date: str
    accession_number: str
    val: float
    unit: str = "USD"
    status: str  # "SELECTED", "SUPERSEDED_BY_RESTATEMENT", "EXCLUDED_AFTER_CUTOFF", "LOWER_PRECEDENCE_TAG"
    reason: str

class MetricObservation(BaseModel):
    value: Optional[float] = None
    unit: str = "USD"
    scale: float = 1.0
    confidence: str = "HIGH"  # "HIGH", "MEDIUM", "LOW", "INSUFFICIENT"
    source_concept: str
    source_tag: Optional[str] = None
    form: Optional[str] = None
    filed_date: Optional[str] = None
    accession_number: Optional[str] = None
    frame: Optional[str] = None
    candidate_count: int = 1
    selection_reason: str = "PRIMARY_10K"
    restatement_status: str = "ORIGINAL"  # "ORIGINAL", "RESTATED_10KA", "LATER_10K_COMPARATIVE"
    observation_ref: Optional[FactObservationRef] = None
    observation_id: Optional[str] = None
    observation_id_version: str = "1.0.0"
    # Debt resolution & reconciliation metadata
    debt_resolution_method: Optional[str] = None  # "DIRECT_AGGREGATE", "COMPONENT_SUMMATION", "RECONCILED_HYBRID", "CONFLICT", "DEBT_FREE_VERIFIED", "UNRESOLVED"
    includes_finance_leases: Optional[bool] = None
    total_debt_excluding_finance_leases: Optional[float] = None
    total_debt_including_finance_leases: Optional[float] = None
    reconciliation_status: Optional[str] = None  # "RECONCILED_EXACT", "RECONCILED_WITHIN_TOLERANCE", "NO_COMPONENTS_FOUND", "AMBIGUOUS_CONFLICT"
    reconciliation_details: Optional[Dict[str, Any]] = None
    # Interest metadata
    interest_measure: Optional[str] = None  # "ACCRUAL_INTEREST", "CASH_INTEREST_PROXY"
    methodology_status: Optional[str] = None  # "STANDARD", "PROVISIONAL"
    limitation: Optional[str] = None  # "ACCRUAL_INTEREST_NOT_AVAILABLE"
    # Split normalization metadata (WP-H2C / DEC-20261017-036)
    split_normalization: Optional[Dict[str, Any]] = None

class DerivedFinancialMetric(BaseModel):
    value: Optional[float] = None
    unit: str = "USD"
    label: str
    formula: str
    component_observation_ids: List[str] = Field(default_factory=list)
    status: str = "OBSERVED"  # "OBSERVED", "PROVISIONAL_NOT_APPROVED", "NOT_AVAILABLE"
    confidence: str = "HIGH"
    tax_rate_applied: Optional[float] = None
    note: Optional[str] = None

class HistoricalAnnualPeriod(BaseModel):
    fiscal_year: int
    fiscal_period: str = "FY"
    period_start_date: Optional[str] = None
    period_end_date: str
    period_length_days: Optional[int] = None
    fiscal_calendar_status: str = "STANDARD_365"  # "STANDARD_365", "LEAP_YEAR_366", "WEEK_52_OR_53", "NON_STANDARD"
    comparability_status: str = "COMPARABLE"  # "COMPARABLE", "NON_COMPARABLE_PERIOD_LENGTH", "STRUCTURAL_BREAK"
    structural_break_flags: List[str] = Field(default_factory=list)
    restatement_status: str = "ORIGINAL"
    observation_status: str = "COMPLETE"  # "COMPLETE", "PARTIAL"
    quality_flags: List[str] = Field(default_factory=list)
    metrics: Dict[str, MetricObservation] = Field(default_factory=dict)
    derived_metrics: Dict[str, DerivedFinancialMetric] = Field(default_factory=dict)
    # FAST v2 Operating Invested Capital & Tax fields
    short_term_investments: Optional[float] = None
    cash_and_short_term_investments: Optional[float] = None
    current_finance_lease_liabilities: Optional[float] = None
    non_interest_bearing_current_liabilities: Optional[float] = None
    operating_cash_requirement: Optional[float] = None
    excess_cash: Optional[float] = None
    operating_invested_capital: Optional[float] = None
    reported_effective_tax_rate: Optional[float] = None
    applicable_tax_rate: Optional[float] = None
    nopat: Optional[float] = None
    tax_rate_status: Optional[str] = None
    tax_rate_method: Optional[str] = None
    nopat_reported_tax: Optional[float] = None
    nopat_prior_median_tax: Optional[float] = None
    current_finance_lease_status: Optional[str] = None
    short_term_debt_status: Optional[str] = None
    short_term_investments_status: Optional[str] = None
    nibcl_status: Optional[str] = None
    # FAST v2 Total NIBOL & Noncurrent Operating Liabilities Fields
    current_nibol: Optional[float] = None
    noncurrent_nibol: Optional[float] = None
    total_nibol: Optional[float] = None
    current_operating_lease_liability: Optional[float] = None
    noncurrent_operating_lease_liability: Optional[float] = None
    noncurrent_finance_lease_liability: Optional[float] = None
    lease_classification_status: Optional[str] = None
    unresolved_current_liabilities: Optional[float] = None
    unresolved_noncurrent_liabilities: Optional[float] = None
    unresolved_liability_amount: Optional[float] = None
    unresolved_liability_share_of_revenue: Optional[float] = None
    operating_invested_capital_current_only: Optional[float] = None
    operating_invested_capital_total_nibol: Optional[float] = None
    operating_invested_capital_resolved_only: Optional[float] = None
    operating_invested_capital_including_unresolved_residual: Optional[float] = None
    nibol_status: Optional[str] = None
    nibol_resolved_value: Optional[float] = None
    nibol_maximum_value: Optional[float] = None
    nibol_minimum_value: Optional[float] = None
    pre_tax_operating_loss: Optional[float] = None
    delta_nopat: Optional[float] = None
    delta_invested_capital: Optional[float] = None
    delta_invested_capital_to_revenue: Optional[float] = None
    multi_year_incremental_roic_3y: Optional[float] = None
    incremental_roic_interpretability: Optional[str] = None
    previous_roic_current_nibcl_only: Optional[float] = None
    corrected_roic_total_nibol: Optional[float] = None
    roic_absolute_delta: Optional[float] = None
    roic_relative_delta: Optional[float] = None
    # FAST v2 Contract Liabilities & Cash Reserve Fields (Double Deduction Mitigation)
    contract_liabilities_current: Optional[float] = None
    contract_liabilities_noncurrent: Optional[float] = None
    total_contract_liabilities: Optional[float] = None
    cash_linked_to_contract_liabilities: Optional[float] = None
    contract_liability_cash_linkage_status: Optional[str] = None
    operating_cash_simple_proxy: Optional[float] = None
    operating_cash_contract_adjusted: Optional[float] = None
    excess_cash_simple_proxy: Optional[float] = None
    excess_cash_contract_adjusted: Optional[float] = None
    # Noncurrent Liabilities Strict Taxonomy
    resolved_current_nibol: Optional[float] = None
    resolved_noncurrent_nibol: Optional[float] = None
    mixed_noncurrent_liabilities: Optional[float] = None
    maximum_possible_noncurrent_nibol: Optional[float] = None
    # Operating Invested Capital Methods A, B, C & Average Variants
    operating_ic_simple_cash_proxy: Optional[float] = None
    operating_ic_contract_adjusted: Optional[float] = None
    operating_ic_contract_net: Optional[float] = None
    average_ic_simple_cash_proxy: Optional[float] = None
    average_ic_contract_adjusted: Optional[float] = None
    # Customer-Funded Operating Model & Efficiency Signals
    customer_funded_operating_model_status: Optional[str] = None
    capital_efficiency_signal: Optional[str] = None
    # ROIC Variants & Lease Treatment Sensitivities
    roic_simple_cash_proxy: Optional[float] = None
    roic_contract_adjusted: Optional[float] = None
    operating_lease_roic_convention: Optional[str] = None
    roic_with_operating_lease_as_operating_financing: Optional[float] = None
    roic_with_operating_lease_capitalized_as_financing: Optional[float] = None
    # Deferred Tax Liability Strict Classification & Sensitivities
    deferred_tax_liability_classification: Optional[str] = "MIXED"
    operating_ic_with_deferred_tax_as_operating: Optional[float] = None
    operating_ic_with_deferred_tax_excluded: Optional[float] = None
    roic_deferred_tax_sensitivity: Optional[float] = None
    # Customer Funding Profile & Denominator Status Separation
    roic_denominator_status: Optional[str] = None
    customer_funding_profile: Optional[str] = None
    # Contract Cash Adjustment Identity Fields
    base_operating_cash: Optional[float] = None
    resolved_contract_liability_nibol: Optional[float] = None
    other_resolved_nibol: Optional[float] = None
    contract_related_net_effect: Optional[float] = None
    year_classification: Optional[str] = None

class HistoricalLineage(BaseModel):
    ticker: str
    cik: str
    upstream_run_id: str
    contract_version: str = "1.5.0"
    source_dataset_name: str = "companyfacts.zip"
    source_dataset_hash: str
    extractor_version: str = "1.5.0"
    metrics_engine_version: str = "1.1.0"
    data_cutoff: str
    generated_at: str

class HistoricalCoverageSummary(BaseModel):
    requested_years: int = 5
    available_years_count: int = 0
    coverage_status: str = "INSUFFICIENT"  # "FULL_5Y", "FULL_3Y", "PARTIAL", "INSUFFICIENT"
    balance_input_coverage: Optional[str] = None
    average_capital_roic_coverage: Optional[str] = None
    required_balance_periods: Optional[int] = None
    requested_roic_years: Optional[int] = 5
    available_fiscal_years: List[int] = Field(default_factory=list)
    missing_mandatory_fields_by_year: Dict[str, List[str]] = Field(default_factory=dict)
    balance_series_hash: Optional[str] = None
    tax_series_hash: Optional[str] = None
    operating_income_series_hash: Optional[str] = None
    roic_input_series_hash: Optional[str] = None

class HistoricalFinancialSeriesContract(BaseModel):
    contract_version: str = "1.5.0"
    lineage: HistoricalLineage
    coverage: HistoricalCoverageSummary
    annual_periods: List[HistoricalAnnualPeriod] = Field(default_factory=list)
    artifact_content_hash: Optional[str] = None

class HistoricalSeriesAuditReport(BaseModel):
    ticker: str
    cik: str
    upstream_run_id: str
    data_cutoff: str
    artifact_content_hash: Optional[str] = None
    candidate_observations_by_metric_and_year: Dict[str, Dict[str, List[CandidateObservation]]] = Field(default_factory=dict)
    amendments_detected_count: int = 0
    restatements_applied_count: int = 0
    audit_findings: List[str] = Field(default_factory=list)

class HistoricalCoverageItem(BaseModel):
    ticker: str
    cik: str
    requested_years: int
    available_years_count: int
    coverage_status: str
    years: List[int]
    has_cfo: bool
    has_capex: bool
    has_interest_expense: bool
    has_interest_paid: bool
    has_tax_expense: bool
    has_cash_taxes: bool
    notes: List[str] = Field(default_factory=list)

class HistoricalCoverageReport(BaseModel):
    upstream_run_id: str
    contract_version: str = "1.0.0"
    source_dataset_hash: str
    data_cutoff: str
    generated_at: str
    total_companies_evaluated: int
    full_5y_count: int
    full_3y_count: int
    partial_count: int
    insufficient_count: int
    items: List[HistoricalCoverageItem] = Field(default_factory=list)
