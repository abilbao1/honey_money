import json
import hashlib
from datetime import datetime, timezone
from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field, ConfigDict, model_validator

from src.scoring.contracts.enums import (
    AvailabilityStatusEnum,
    HistoricalSeriesStatusEnum,
)

class FactObservationRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_tag: str
    concept: str
    accession_number: str
    filed_date: str
    form: str
    frame: Optional[str] = None

class HistoricalObservationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: Optional[float] = None
    unit: str = "USD"
    scale: float = 1.0
    confidence: str = "HIGH"
    source_concept: str
    source_tag: Optional[str] = None
    form: Optional[str] = None
    filed_date: Optional[str] = None
    accession_number: Optional[str] = None
    frame: Optional[str] = None
    candidate_count: int = 1
    selection_reason: str = "PRIMARY_10K"
    restatement_status: str = "ORIGINAL"
    observation_ref: Optional[FactObservationRef] = None
    observation_id: Optional[str] = None
    observation_id_version: str = "1.0.0"
    availability_status: Optional[AvailabilityStatusEnum] = None
    # Debt resolution & reconciliation metadata
    debt_resolution_method: Optional[str] = None
    includes_finance_leases: Optional[bool] = None
    total_debt_excluding_finance_leases: Optional[float] = None
    total_debt_including_finance_leases: Optional[float] = None
    reconciliation_status: Optional[str] = None
    reconciliation_details: Optional[Dict[str, Any]] = None
    # Interest metadata
    interest_measure: Optional[str] = None
    methodology_status: Optional[str] = None
    limitation: Optional[str] = None
    split_normalization: Optional[Dict[str, Any]] = None

    @model_validator(mode="after")
    def validate_and_assign_availability_status(self) -> "HistoricalObservationInput":
        val = self.value
        status = self.availability_status

        if status is None:
            if val is not None:
                if val == 0.0:
                    self.availability_status = AvailabilityStatusEnum.EXPLICIT_ZERO
                else:
                    self.availability_status = AvailabilityStatusEnum.REPORTED_VALUE
            else:
                self.availability_status = AvailabilityStatusEnum.NOT_REPORTED
        else:
            # Enforce contractual invariants
            if status == AvailabilityStatusEnum.REPORTED_VALUE:
                if val is None:
                    raise ValueError("Contradiction: REPORTED_VALUE requires value is not None.")
                if val == 0.0:
                    raise ValueError("Contradiction: REPORTED_VALUE cannot have value == 0.0 (use EXPLICIT_ZERO).")
            elif status == AvailabilityStatusEnum.EXPLICIT_ZERO:
                if val is None or val != 0.0:
                    raise ValueError(f"Contradiction: EXPLICIT_ZERO requires value == 0.0, got {val}.")
            elif status in (AvailabilityStatusEnum.NOT_REPORTED, AvailabilityStatusEnum.NOT_APPLICABLE):
                if val is not None:
                    raise ValueError(f"Contradiction: {status.value} cannot contain consumable value, got {val}.")
            elif status == AvailabilityStatusEnum.UNRESOLVED:
                # Observation is unusable
                pass

        return self

class HistoricalDerivedMetricInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: Optional[float] = None
    unit: str = "USD"
    label: str
    formula: str
    component_observation_ids: List[str] = Field(default_factory=list)
    status: str = "OBSERVED"
    confidence: str = "HIGH"
    tax_rate_applied: Optional[float] = None
    note: Optional[str] = None
    availability_status: Optional[AvailabilityStatusEnum] = None

    @model_validator(mode="after")
    def validate_and_assign_derived_status(self) -> "HistoricalDerivedMetricInput":
        val = self.value
        status = self.availability_status

        if status is None:
            if val is not None:
                if val == 0.0:
                    self.availability_status = AvailabilityStatusEnum.EXPLICIT_ZERO
                else:
                    self.availability_status = AvailabilityStatusEnum.REPORTED_VALUE
            else:
                self.availability_status = AvailabilityStatusEnum.NOT_REPORTED
        else:
            if status == AvailabilityStatusEnum.REPORTED_VALUE:
                if val is None:
                    raise ValueError("Contradiction: REPORTED_VALUE requires value is not None.")
                if val == 0.0:
                    raise ValueError("Contradiction: REPORTED_VALUE cannot have value == 0.0 (use EXPLICIT_ZERO).")
            elif status == AvailabilityStatusEnum.EXPLICIT_ZERO:
                if val is None or val != 0.0:
                    raise ValueError(f"Contradiction: EXPLICIT_ZERO requires value == 0.0, got {val}.")
            elif status in (AvailabilityStatusEnum.NOT_REPORTED, AvailabilityStatusEnum.NOT_APPLICABLE):
                if val is not None:
                    raise ValueError(f"Contradiction: {status.value} cannot contain consumable value, got {val}.")
            elif status == AvailabilityStatusEnum.UNRESOLVED:
                pass

        return self

class CashFlowComponentCoverageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    has_cfo: bool
    has_capex: bool
    has_interest_expense: bool
    has_interest_paid: bool
    has_tax_expense: bool
    has_cash_taxes: bool
    cfo_status: AvailabilityStatusEnum
    capex_status: AvailabilityStatusEnum
    interest_expense_status: AvailabilityStatusEnum
    interest_paid_status: AvailabilityStatusEnum
    tax_expense_status: AvailabilityStatusEnum
    cash_taxes_status: AvailabilityStatusEnum
    notes: List[str] = Field(default_factory=list)

class HistoricalYearInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    fiscal_period: str = "FY"
    period_start_date: Optional[str] = None
    period_end_date: str
    period_length_days: Optional[int] = None
    fiscal_calendar_status: str = "STANDARD_365"
    comparability_status: str = "COMPARABLE"
    structural_break_flags: List[str] = Field(default_factory=list)
    restatement_status: str = "ORIGINAL"
    observation_status: str = "COMPLETE"
    quality_flags: List[str] = Field(default_factory=list)
    metrics: Dict[str, HistoricalObservationInput] = Field(default_factory=dict)
    derived_metrics: Dict[str, HistoricalDerivedMetricInput] = Field(default_factory=dict)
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

    def get_cash_flow_coverage(self) -> CashFlowComponentCoverageInput:
        def _get_status(m_name: str) -> AvailabilityStatusEnum:
            obs = self.metrics.get(m_name)
            if obs is None:
                return AvailabilityStatusEnum.NOT_REPORTED
            return obs.availability_status or AvailabilityStatusEnum.NOT_REPORTED

        cfo_st = _get_status("cfo")
        capex_st = _get_status("capex")
        int_exp_st = _get_status("interest_expense")
        int_paid_st = _get_status("interest_paid")
        tax_exp_st = _get_status("income_tax_expense")
        cash_tax_st = _get_status("cash_taxes_paid")

        notes: List[str] = []
        if int_exp_st in (AvailabilityStatusEnum.NOT_REPORTED, AvailabilityStatusEnum.UNRESOLVED):
            notes.append("interest_expense missing or unresolved for year.")
        if int_paid_st in (AvailabilityStatusEnum.NOT_REPORTED, AvailabilityStatusEnum.UNRESOLVED):
            notes.append("interest_paid missing or unresolved for year.")

        return CashFlowComponentCoverageInput(
            fiscal_year=self.fiscal_year,
            has_cfo=cfo_st in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO),
            has_capex=capex_st in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO),
            has_interest_expense=int_exp_st in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO),
            has_interest_paid=int_paid_st in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO),
            has_tax_expense=tax_exp_st in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO),
            has_cash_taxes=cash_tax_st in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO),
            cfo_status=cfo_st,
            capex_status=capex_st,
            interest_expense_status=int_exp_st,
            interest_paid_status=int_paid_st,
            tax_expense_status=tax_exp_st,
            cash_taxes_status=cash_tax_st,
            notes=notes,
        )

class HistoricalLineageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    upstream_run_id: str
    contract_version: str = "1.0.0"
    source_dataset_name: str = "companyfacts.zip"
    source_dataset_hash: str
    extractor_version: str = "1.0.0"
    metrics_engine_version: str = "1.0.0"
    data_cutoff: str
    generated_at: str

class HistoricalCoverageSummaryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requested_years: int = 5
    available_years_count: int = 0
    coverage_status: str = "INSUFFICIENT"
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

class HistoricalFinancialSeriesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_version: str = "1.0.0"
    lineage: HistoricalLineageInput
    coverage: HistoricalCoverageSummaryInput
    annual_periods: List[HistoricalYearInput] = Field(default_factory=list)
    artifact_content_hash: Optional[str] = None

    def compute_canonical_content_hash(self) -> str:
        dump = self.model_dump(
            mode="json",
            exclude={
                "annual_periods": {
                    "__all__": {
                        "metrics": {"__all__": {"availability_status": True}},
                        "derived_metrics": {"__all__": {"availability_status": True}},
                    }
                }
            },
        )
        dump["artifact_content_hash"] = None
        canonical_bytes = json.dumps(dump, sort_keys=True, indent=2).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

class HistoricalArtifactReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upstream_historical_artifact_reference: str
    upstream_historical_artifact_hash: str
    upstream_historical_contract_version: str = "1.0.0"
    historical_adapter_version: str = "1.0.0"
    historical_data_cutoff: str
    historical_series_status: HistoricalSeriesStatusEnum = HistoricalSeriesStatusEnum.AVAILABLE

class HistoricalContractAuditResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    upstream_run_id: str
    contract_version: str
    contract_file_path: str
    artifact_content_hash: str
    calculated_content_hash: str
    hash_verified: bool
    ticker_cik_verified: bool = True
    cutoff_verified: bool
    is_compatible: bool = True
    source_dataset_hash: str
    data_cutoff: str
    valuation_data_cutoff: Optional[str] = None
    years_received: List[int] = Field(default_factory=list)
    years_comparable: List[int] = Field(default_factory=list)
    years_excluded: List[int] = Field(default_factory=list)
    coverage_by_metric_family: Dict[str, Dict[str, int]] = Field(default_factory=dict)
    unresolved_observations_count: int = 0
    blocking_issues: List[str] = Field(default_factory=list)
    warning_issues: List[str] = Field(default_factory=list)
    info_issues: List[str] = Field(default_factory=list)
    has_blocking: bool = False
    historical_series_status: HistoricalSeriesStatusEnum = HistoricalSeriesStatusEnum.AVAILABLE
    adapter_version: str = "1.0.0"
    audited_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    
    # Backwards-compatibility fields
    periods_count: Optional[int] = None
    fiscal_years: Optional[List[int]] = None
    coverage_status: Optional[str] = None
    audit_findings: List[str] = Field(default_factory=list)
