import os
import json
import hashlib
import pytest
from pydantic import ValidationError

from src.engine.adapters.historical_series_adapter import HistoricalFinancialSeriesAdapter
from src.engine.auditors.fcff_methodology_auditor import FcffMethodologyAuditor
from src.engine.contracts.enums import AvailabilityStatusEnum
from src.engine.contracts.fcff_assessment import (
    FcffCandidateMethodEnum,
    TaxRateSourceEnum,
    TaxRateClassificationEnum,
    InterestClassificationEnum,
    CapitalizedInterestTreatmentEnum,
    FcffCalculationStatusEnum,
    ConfidenceEnum,
    FcffRecommendationStatusEnum,
    HistoricalFcffMethodologyAssessment,
    HistoricalFcffCoverageReport,
)
from src.engine.contracts.valuation_inputs import (
    GeneralOperatingValuationData,
    ValuationInput,
)
from src.engine.contracts.historical_consumption import (
    HistoricalFinancialSeriesInput,
    HistoricalYearInput,
    HistoricalObservationInput,
    HistoricalLineageInput,
    HistoricalCoverageSummaryInput,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UPSTREAM_RUN_DIR = os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_fase2a")
TICKERS = ["MSFT", "MU", "AVGO", "NVDA", "MCFT", "PLOW", "DUOL", "REPX", "IPI"]

@pytest.fixture
def auditor():
    return FcffMethodologyAuditor()

@pytest.fixture
def adapter():
    return HistoricalFinancialSeriesAdapter()

@pytest.fixture
def loaded_contracts(adapter):
    contracts = {}
    for ticker in TICKERS:
        path = os.path.join(UPSTREAM_RUN_DIR, ticker, "historical_financial_series.json")
        if os.path.exists(path):
            c, audit = adapter.load_and_validate(path, expected_ticker=ticker)
            if not audit.has_blocking and c is not None:
                contracts[ticker] = c
    return contracts

def _build_synthetic_contract(
    ticker="SYNTH",
    cik="0001234567",
    years=(2022, 2023, 2024),
    cfo=1000.0,
    capex=-200.0,
    rev=5000.0,
    pretax=1000.0,
    tax_exp=200.0,
    cash_tax=180.0,
    interest_exp=50.0,
    interest_exp_tag="InterestExpense",
    interest_paid=45.0,
    cap_int=None,
    wc_val=None,
    comparability="COMPARABLE",
):
    periods = []
    for y in years:
        metrics = {}
        if cfo is not None:
            metrics["cfo"] = HistoricalObservationInput(
                value=cfo,
                unit="USD",
                source_concept="NetCashProvidedByUsedInOperatingActivities",
                source_tag="NetCashProvidedByUsedInOperatingActivities",
                accession_number=f"ACC-CFO-{y}",
            )
        if capex is not None:
            metrics["capex"] = HistoricalObservationInput(
                value=capex,
                unit="USD",
                source_concept="PaymentsToAcquireProductiveAssets",
                source_tag="PaymentsToAcquireProductiveAssets",
                accession_number=f"ACC-CAPEX-{y}",
            )
        if rev is not None:
            metrics["revenue"] = HistoricalObservationInput(
                value=rev,
                unit="USD",
                source_concept="RevenueFromContractWithCustomerExcludingAssessedTax",
                source_tag="RevenueFromContractWithCustomerExcludingAssessedTax",
                accession_number=f"ACC-REV-{y}",
            )
        if pretax is not None:
            metrics["pretax_income"] = HistoricalObservationInput(
                value=pretax,
                unit="USD",
                source_concept="IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
                source_tag="IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
                accession_number=f"ACC-PT-{y}",
            )
        if tax_exp is not None:
            metrics["income_tax_expense"] = HistoricalObservationInput(
                value=tax_exp,
                unit="USD",
                source_concept="IncomeTaxExpenseBenefit",
                source_tag="IncomeTaxExpenseBenefit",
                accession_number=f"ACC-TAX-{y}",
            )
        if cash_tax is not None:
            metrics["cash_taxes_paid"] = HistoricalObservationInput(
                value=cash_tax,
                unit="USD",
                source_concept="IncomeTaxesPaidNet",
                source_tag="IncomeTaxesPaidNet",
                accession_number=f"ACC-CASHTAX-{y}",
            )
        if interest_exp is not None:
            metrics["interest_expense"] = HistoricalObservationInput(
                value=interest_exp,
                unit="USD",
                source_concept=interest_exp_tag,
                source_tag=interest_exp_tag,
                accession_number=f"ACC-INTEXP-{y}",
            )
        if interest_paid is not None:
            metrics["interest_paid"] = HistoricalObservationInput(
                value=interest_paid,
                unit="USD",
                source_concept="InterestPaidNet",
                source_tag="InterestPaidNet",
                accession_number=f"ACC-INTPAID-{y}",
            )
        if cap_int is not None:
            metrics["capitalized_interest"] = HistoricalObservationInput(
                value=cap_int,
                unit="USD",
                source_concept="InterestCostsCapitalized",
                source_tag="InterestCostsCapitalized",
                accession_number=f"ACC-CAPINT-{y}",
            )
        if wc_val is not None:
            metrics["working_capital_change"] = HistoricalObservationInput(
                value=wc_val,
                unit="USD",
                source_concept="IncreaseDecreaseInOperatingCapital",
                source_tag="IncreaseDecreaseInOperatingCapital",
                accession_number=f"ACC-WC-{y}",
            )

        periods.append(HistoricalYearInput(
            fiscal_year=y,
            period_end_date=f"{y}-12-31",
            comparability_status=comparability,
            metrics=metrics,
        ))

    return HistoricalFinancialSeriesInput(
        contract_version="1.0.0",
        lineage=HistoricalLineageInput(
            ticker=ticker,
            cik=cik,
            upstream_run_id="synth_upstream_run",
            source_dataset_hash="synth_source_hash",
            data_cutoff="2026-09-04T00:00:00Z",
            generated_at="2026-09-04T10:00:00Z",
        ),
        coverage=HistoricalCoverageSummaryInput(
            requested_years=len(years),
            available_years_count=len(years),
            coverage_status="FULL_3Y",
            available_fiscal_years=list(years),
        ),
        annual_periods=periods,
        artifact_content_hash="synth_artifact_hash",
    )

# -----------------------------------------------------------------------------
# 1. NOPAT unsupported when missing working capital
# -----------------------------------------------------------------------------
def test_1_nopat_unsupported_when_missing_working_capital(auditor, loaded_contracts):
    contract = loaded_contracts.get("MSFT")
    if not contract:
        pytest.skip("MSFT contract not found.")
    assessment = auditor.audit_contract(contract)

    assert assessment.working_capital_assessment.component_available is False
    assert assessment.working_capital_assessment.method_status == "UNSUPPORTED_MISSING_WORKING_CAPITAL"
    assert assessment.method_coverage.nopat_method_supported_for_company is False
    assert assessment.method_coverage.nopat_method_status == "UNSUPPORTED_MISSING_WORKING_CAPITAL"

# -----------------------------------------------------------------------------
# 2. No partial NOPAT calculated
# -----------------------------------------------------------------------------
def test_2_no_partial_nopat_calculated(auditor, loaded_contracts):
    contract = loaded_contracts.get("MSFT")
    if not contract:
        pytest.skip("MSFT contract not found.")
    assessment = auditor.audit_contract(contract)

    for c in assessment.provisional_candidates:
        assert c.method in [
            FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED,
            FcffCandidateMethodEnum.CASH_INTEREST_ADJUSTED,
        ]
        assert "nopat" not in c.method.value.lower()

# -----------------------------------------------------------------------------
# 3. Accrual vs cash interest produce separate results
# -----------------------------------------------------------------------------
def test_3_accrual_vs_cash_interest_produce_separate_results(auditor, loaded_contracts):
    contract = loaded_contracts.get("MSFT")
    if not contract:
        pytest.skip("MSFT contract not found.")
    assessment = auditor.audit_contract(contract)

    cands_2024 = [c for c in assessment.provisional_candidates if c.fiscal_year == 2024 and c.tax_rate_source == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE]
    accrual = next(c for c in cands_2024 if c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED)
    cash = next(c for c in cands_2024 if c.method == FcffCandidateMethodEnum.CASH_INTEREST_ADJUSTED)

    assert accrual.calculation_status == FcffCalculationStatusEnum.CALCULATED_DIAGNOSTIC
    assert cash.calculation_status == FcffCalculationStatusEnum.CALCULATED_DIAGNOSTIC
    assert accrual.interest_component != cash.interest_component
    assert accrual.provisional_fcff_candidate != cash.provisional_fcff_candidate

    comp_2024 = next(v for v in assessment.variant_comparisons if v.fiscal_year == 2024 and v.tax_rate_source == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE)
    assert comp_2024.absolute_difference is not None
    assert comp_2024.absolute_difference > 0
    assert comp_2024.percentage_difference is not None
    assert comp_2024.percentage_difference > 0

# -----------------------------------------------------------------------------
# 4. NET_INTEREST_EXPENSE not consumed automatically
# -----------------------------------------------------------------------------
def test_4_net_interest_expense_not_consumed_automatically(auditor):
    c_net = _build_synthetic_contract(
        interest_exp=50.0,
        interest_exp_tag="InterestIncomeExpenseNet",
    )
    assessment = auditor.audit_contract(c_net)

    int_year = assessment.interest_component_assessment[0]
    assert int_year.interest_expense_type == InterestClassificationEnum.NET_INTEREST_EXPENSE
    assert int_year.is_net_interest is True

    accrual_cand = next(c for c in assessment.provisional_candidates if c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED)
    assert accrual_cand.calculation_status == FcffCalculationStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST
    assert accrual_cand.provisional_fcff_candidate is None
    assert any("NET_INTEREST_EXPENSE" in r for r in accrual_cand.blocking_reasons)

# -----------------------------------------------------------------------------
# 5. NONOPERATING_INTEREST_EXPENSE not rejected merely for its name
# -----------------------------------------------------------------------------
def test_5_nonoperating_interest_expense_not_rejected_merely_for_its_name(auditor, loaded_contracts):
    contract = loaded_contracts.get("MU")
    if not contract:
        pytest.skip("MU contract not found.")
    assessment = auditor.audit_contract(contract)

    int_2024 = next(i for i in assessment.interest_component_assessment if i.fiscal_year == 2024)
    assert int_2024.interest_expense_type == InterestClassificationEnum.NONOPERATING_INTEREST_EXPENSE

    accrual_2024 = next(
        c for c in assessment.provisional_candidates
        if c.fiscal_year == 2024 and c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED and c.tax_rate_source == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE
    )
    assert accrual_2024.calculation_status == FcffCalculationStatusEnum.CALCULATED_DIAGNOSTIC
    assert accrual_2024.provisional_fcff_candidate is not None

# -----------------------------------------------------------------------------
# 6. Absence of debt does not infer zero interest
# -----------------------------------------------------------------------------
def test_6_absence_of_debt_does_not_infer_zero_interest(auditor, loaded_contracts):
    contract = loaded_contracts.get("DUOL")
    if not contract:
        pytest.skip("DUOL contract not found.")
    assessment = auditor.audit_contract(contract)

    for i in assessment.interest_component_assessment:
        assert i.interest_expense_type == InterestClassificationEnum.NOT_REPORTED
        assert i.interest_expense is None

    for c in assessment.provisional_candidates:
        if c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED:
            assert c.calculation_status in [
                FcffCalculationStatusEnum.NOT_CALCULATED_MISSING_COMPONENT,
                FcffCalculationStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE,
            ]
            assert c.provisional_fcff_candidate is None

# -----------------------------------------------------------------------------
# 7. Only EXPLICIT_ZERO allows zero interest
# -----------------------------------------------------------------------------
def test_7_only_explicit_zero_allows_zero_interest(auditor):
    c_explicit_zero = _build_synthetic_contract(interest_exp=0.0, interest_paid=0.0)
    a_explicit = auditor.audit_contract(c_explicit_zero)

    int_year = a_explicit.interest_component_assessment[0]
    assert int_year.interest_expense_type == InterestClassificationEnum.EXPLICIT_ZERO
    assert int_year.interest_paid_type == InterestClassificationEnum.EXPLICIT_ZERO

    cand = next(c for c in a_explicit.provisional_candidates if c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED)
    assert cand.calculation_status == FcffCalculationStatusEnum.CALCULATED_DIAGNOSTIC
    assert cand.provisional_fcff_candidate == pytest.approx(800.0)

    c_missing = _build_synthetic_contract(interest_exp=None)
    a_missing = auditor.audit_contract(c_missing)
    cand_missing = next(c for c in a_missing.provisional_candidates if c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED)
    assert cand_missing.calculation_status == FcffCalculationStatusEnum.NOT_CALCULATED_MISSING_COMPONENT
    assert cand_missing.provisional_fcff_candidate is None

# -----------------------------------------------------------------------------
# 8. Missing capitalized interest not interpreted as zero
# -----------------------------------------------------------------------------
def test_8_missing_capitalized_interest_not_interpreted_as_zero(auditor, loaded_contracts):
    contract = loaded_contracts.get("MSFT")
    if not contract:
        pytest.skip("MSFT contract not found.")
    assessment = auditor.audit_contract(contract)

    for i in assessment.interest_component_assessment:
        assert i.capitalized_interest_status == CapitalizedInterestTreatmentEnum.NOT_REPORTED
        assert i.capitalized_interest is None

    # Under Phase 2B.1: LOW_RISK years (FY2022) retain HIGH confidence (no automatic degradation);
    # POTENTIALLY_MATERIAL years (>15% intensity: FY2024, FY2025, FY2026) are capped at MEDIUM
    c_2022 = next(c for c in assessment.provisional_candidates if c.fiscal_year == 2022 and c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED and c.tax_rate_source == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE)
    assert c_2022.confidence == ConfidenceEnum.HIGH

    c_2024 = next(c for c in assessment.provisional_candidates if c.fiscal_year == 2024 and c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED and c.tax_rate_source == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE)
    assert c_2024.confidence == ConfidenceEnum.MEDIUM
    assert any("capitalized interest" in flag.lower() for flag in c_2024.quality_flags)

# -----------------------------------------------------------------------------
# 9. Unusable tax rate blocks candidate calculation
# -----------------------------------------------------------------------------
def test_9_unusable_tax_rate_blocks_candidate_calculation(auditor, loaded_contracts):
    mu_contract = loaded_contracts.get("MU")
    if mu_contract:
        assessment_mu = auditor.audit_contract(mu_contract)
        tax_2023 = next(t for t in assessment_mu.tax_component_assessment if t.fiscal_year == 2023)
        assert tax_2023.reported_tax_rate_status == TaxRateClassificationEnum.NEGATIVE_PRETAX_INCOME

        cands_2023 = [c for c in assessment_mu.provisional_candidates if c.fiscal_year == 2023]
        for c in cands_2023:
            assert c.calculation_status == FcffCalculationStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE
            assert c.provisional_fcff_candidate is None

    avgo_contract = loaded_contracts.get("AVGO")
    if avgo_contract:
        assessment_avgo = auditor.audit_contract(avgo_contract)
        tax_2025 = next(t for t in assessment_avgo.tax_component_assessment if t.fiscal_year == 2025)
        assert tax_2025.reported_tax_rate_status == TaxRateClassificationEnum.NEGATIVE_RATE

        cands_2025 = [c for c in assessment_avgo.provisional_candidates if c.fiscal_year == 2025 and c.tax_rate_source == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE]
        for c in cands_2025:
            assert c.calculation_status == FcffCalculationStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE
            assert c.provisional_fcff_candidate is None

# -----------------------------------------------------------------------------
# 10. No legal rate or historical averages applied
# -----------------------------------------------------------------------------
def test_10_no_legal_rate_or_historical_averages_applied(auditor, loaded_contracts):
    mu_contract = loaded_contracts.get("MU")
    if not mu_contract:
        pytest.skip("MU contract not found.")
    assessment = auditor.audit_contract(mu_contract)

    tax_2023 = next(t for t in assessment.tax_component_assessment if t.fiscal_year == 2023)
    assert tax_2023.reported_effective_tax_rate is None
    cands_2023 = [c for c in assessment.provisional_candidates if c.fiscal_year == 2023]
    for c in cands_2023:
        assert c.tax_rate is None
        assert c.provisional_fcff_candidate is None

# -----------------------------------------------------------------------------
# 11. Relative threshold NEAR_ZERO_DENOMINATOR configurable and recorded
# -----------------------------------------------------------------------------
def test_11_relative_threshold_near_zero_denominator_configurable_and_recorded():
    custom_auditor = FcffMethodologyAuditor(near_zero_pretax_margin_threshold=0.05)
    c_low_margin = _build_synthetic_contract(rev=10000.0, pretax=300.0, tax_exp=60.0)
    assessment = custom_auditor.audit_contract(c_low_margin)

    tax_year = assessment.tax_component_assessment[0]
    assert tax_year.near_zero_pretax_margin_threshold == 0.05
    assert tax_year.reported_tax_rate_status == TaxRateClassificationEnum.NEAR_ZERO_DENOMINATOR
    assert tax_year.reported_effective_tax_rate is None

    standard_auditor = FcffMethodologyAuditor(near_zero_pretax_margin_threshold=0.01)
    assessment_std = standard_auditor.audit_contract(c_low_margin)
    assert assessment_std.tax_component_assessment[0].reported_tax_rate_status == TaxRateClassificationEnum.USABLE
    assert assessment_std.tax_component_assessment[0].reported_effective_tax_rate == pytest.approx(0.20)

# -----------------------------------------------------------------------------
# 12. CapEx subtracted once with abs
# -----------------------------------------------------------------------------
def test_12_capex_subtracted_once_with_abs(auditor):
    c_neg = _build_synthetic_contract(cfo=1000.0, capex=-200.0, interest_exp=100.0, tax_exp=200.0, pretax=1000.0)
    a_neg = auditor.audit_contract(c_neg)
    cand_neg = next(c for c in a_neg.provisional_candidates if c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED)
    assert cand_neg.provisional_fcff_candidate == pytest.approx(880.0)

    c_pos = _build_synthetic_contract(cfo=1000.0, capex=200.0, interest_exp=100.0, tax_exp=200.0, pretax=1000.0)
    a_pos = auditor.audit_contract(c_pos)
    cand_pos = next(c for c in a_pos.provisional_candidates if c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED)
    assert cand_pos.provisional_fcff_candidate == pytest.approx(880.0)

# -----------------------------------------------------------------------------
# 13. Observation IDs preserved across components
# -----------------------------------------------------------------------------
def test_13_observation_ids_preserved_across_components(auditor, loaded_contracts):
    contract = loaded_contracts.get("MSFT")
    if not contract:
        pytest.skip("MSFT contract not found.")
    assessment = auditor.audit_contract(contract)

    cand_2024 = next(
        c for c in assessment.provisional_candidates
        if c.fiscal_year == 2024 and c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED and c.tax_rate_source == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE
    )
    obs_ids = cand_2024.component_observation_ids
    assert len(obs_ids) >= 4
    assert any("cfo:" in oid for oid in obs_ids)
    assert any("capex:" in oid for oid in obs_ids)
    assert any("interest_expense:" in oid for oid in obs_ids)
    assert any("pretax_income:" in oid for oid in obs_ids)

# -----------------------------------------------------------------------------
# 14. Less than 3 calculable years blocks recommendation
# -----------------------------------------------------------------------------
def test_14_less_than_three_comparable_years_blocks_recommendation(auditor):
    c_two_years = _build_synthetic_contract(years=(2023, 2024))
    assessment = auditor.audit_contract(c_two_years)

    assert len(assessment.comparable_years) == 2
    assert assessment.recommendation_status == FcffRecommendationStatusEnum.INSUFFICIENT_COMPONENT_COVERAGE
    assert assessment.recommended_method is None

# -----------------------------------------------------------------------------
# 15. BOTH_INTEREST_VARIANTS_SUPPORTED does not pick variant automatically
# -----------------------------------------------------------------------------
def test_15_both_interest_variants_supported_does_not_pick_variant_automatically(auditor, loaded_contracts):
    contract = loaded_contracts.get("MSFT")
    if not contract:
        pytest.skip("MSFT contract not found.")
    assessment = auditor.audit_contract(contract)

    assert assessment.method_coverage.accrual_variant_supported_for_company is True
    assert assessment.method_coverage.cash_variant_supported_for_company is True
    assert assessment.recommendation_status == FcffRecommendationStatusEnum.BOTH_INTEREST_VARIANTS_SUPPORTED
    assert assessment.recommended_method is None

# -----------------------------------------------------------------------------
# 16. DCF models do not accept diagnostic fields
# -----------------------------------------------------------------------------
def test_16_dcf_models_do_not_accept_diagnostic_fields():
    with pytest.raises(ValidationError):
        GeneralOperatingValuationData(
            fcf_ttm=1000.0,
            provisional_fcff_candidate=1200.0,
        )

    with pytest.raises(ValidationError):
        GeneralOperatingValuationData(
            fcf_ttm=1000.0,
            diagnostic_fcff_cfo_adjusted=1200.0,
        )

# -----------------------------------------------------------------------------
# 17. Auditor only accepts validated contracts
# -----------------------------------------------------------------------------
def test_17_auditor_only_accepts_validated_contracts(auditor):
    assessments, report = auditor.audit_universe(
        base_dir=BASE_DIR,
        upstream_run_id="non_existent_run",
        tickers=["UNKNOWN_CORP"],
    )
    assert report.total_tickers_requested == 1
    assert report.evaluable_tickers_count == 0
    assert report.non_evaluable_tickers_count == 1
    assert len(assessments) == 0
    assert "UNKNOWN_CORP" in [s.ticker for s in report.ticker_summaries if not s.evaluable]

# -----------------------------------------------------------------------------
# 18. Typed aggregate report
# -----------------------------------------------------------------------------
def test_18_typed_aggregate_report(auditor):
    assessments, report = auditor.audit_universe(
        base_dir=os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical"),
        upstream_run_id="upstream_run_20260904_fase2a",
        tickers=TICKERS,
    )
    assert isinstance(report, HistoricalFcffCoverageReport)
    assert report.total_tickers_requested == 9
    assert report.evaluable_tickers_count == 7
    assert report.non_evaluable_tickers_count == 2
    assert report.invalid_identity_tickers_count == 2
    assert report.invalid_identity_tickers == ["PLOW", "REPX"]
    assert report.missing_artifact_tickers_count == 0
    assert report.nopat_method_status == "UNSUPPORTED_MISSING_WORKING_CAPITAL"
    assert len(report.ticker_summaries) == 9
    
    eval_summaries = [s for s in report.ticker_summaries if s.evaluable]
    non_eval_summaries = [s for s in report.ticker_summaries if not s.evaluable]
    assert len(eval_summaries) == 7
    assert len(non_eval_summaries) == 2
    for s in non_eval_summaries:
        assert s.ticker in ["PLOW", "REPX"]
        assert s.invalid_reason == "ENTITY_IDENTITY_MISMATCH"

# -----------------------------------------------------------------------------
# 19. Zero Dict[str, Any] in contracts
# -----------------------------------------------------------------------------
def test_19_zero_dict_str_any_in_contracts():
    contract_file = os.path.join(BASE_DIR, "src", "engine", "contracts", "fcff_assessment.py")
    with open(contract_file, "r", encoding="utf-8") as f:
        content = f.read()

    assert "Dict[str, Any]" not in content
    assert "dict[str, Any]" not in content
    assert "Dict[str, typing.Any]" not in content

# -----------------------------------------------------------------------------
# 20. investment_os files unchanged
# -----------------------------------------------------------------------------
def test_20_investment_os_files_unchanged():
    scratch_dir = os.path.join(os.environ.get("USERPROFILE", "C:/Users/angel"), ".gemini", "antigravity", "brain", "09a8065d-c084-4375-9ae7-9c41749a4630", "scratch")
    pre_stats_file = os.path.join(scratch_dir, "upstream_pre_stats.json")
    if not os.path.exists(pre_stats_file):
        pytest.skip("Pre-execution baseline stats file not found.")

    with open(pre_stats_file, "r", encoding="utf-8") as f:
        pre_stats = json.load(f)

    for ticker, expected_info in pre_stats.items():
        file_path = expected_info["path"]
        assert os.path.exists(file_path), f"File missing: {file_path}"
        current_size = os.path.getsize(file_path)
        assert current_size == expected_info["size"], f"File size changed for {ticker}: {current_size} != {expected_info['size']}"

        with open(file_path, "rb") as f:
            current_hash = hashlib.sha256(f.read()).hexdigest()
        assert current_hash == expected_info["sha256"], f"SHA-256 hash changed for {ticker}: {current_hash} != {expected_info['sha256']}"
