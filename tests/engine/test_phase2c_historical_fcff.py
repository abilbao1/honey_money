import os
import json
import pytest
from datetime import date

from src.engine.contracts.enums import AvailabilityStatusEnum
from src.engine.contracts.historical_consumption import (
    HistoricalFinancialSeriesInput,
    HistoricalYearInput,
    HistoricalLineageInput,
    HistoricalCoverageSummaryInput,
    HistoricalObservationInput,
)
from src.engine.contracts.fcff_assessment import (
    HistoricalFcffMethodologyAssessment,
    TaxAssessmentYear,
    InterestAssessmentYear,
    TaxRateClassificationEnum,
    DebtAndInterestStatusEnum,
    InterestExpenseSemanticsEnum,
    CapitalizedInterestRiskEnum,
    DebtAndInterestAssessment,
    CapitalizedInterestRiskAssessment,
    InterestClassificationEnum,
    CapitalizedInterestTreatmentEnum,
    MethodCoverageAssessment,
    WorkingCapitalAssessment,
    FcffRecommendationStatusEnum,
)
from src.engine.contracts.historical_fcff import (
    HistoricalFcffPolicy,
    HistoricalFcffYear,
    HistoricalFcffSeries,
    FcffComponentLineage,
    FcffMethodEnum,
    ProductionFcffStatusEnum,
    ProductionTaxRateSourceEnum,
    FcffConfidenceEnum,
    SeriesStatusEnum,
    SeriesConfidenceEnum,
    ValuationEligibilityEnum,
    HistoricalFcffArtifactReference,
)
from src.engine.contracts.valuation_inputs import (
    ValuationInput,
    PriceReference,
    MarketConsensusData,
    GeneralOperatingValuationData,
)
from src.engine.contracts.lineage import FilterLineage, EngineLineage
from src.engine.contracts.enums import ValuationProfileEnum, ConsensusStatusEnum
from src.engine.historical_fcff_builder import HistoricalFcffBuilder

# Helper fixtures
def create_sample_contract(ticker: str = "TEST", years: list = None) -> HistoricalFinancialSeriesInput:
    if years is None:
        years = [2022, 2023, 2024]
    
    annual_periods = []
    for fy in years:
        metrics = {
            "cfo": HistoricalObservationInput(
                value=1000.0,
                source_concept="OperatingCashFlow",
                accession_number=f"0000000000-{fy}-000001",
                availability_status=AvailabilityStatusEnum.REPORTED_VALUE,
            ),
            "capex": HistoricalObservationInput(
                value=-200.0,
                source_concept="PaymentsToAcquirePropertyPlantAndEquipment",
                accession_number=f"0000000000-{fy}-000002",
                availability_status=AvailabilityStatusEnum.REPORTED_VALUE,
            ),
            "interest_expense": HistoricalObservationInput(
                value=50.0,
                source_concept="InterestExpense",
                accession_number=f"0000000000-{fy}-000003",
                availability_status=AvailabilityStatusEnum.REPORTED_VALUE,
            ),
            "pretax_income": HistoricalObservationInput(
                value=500.0,
                source_concept="IncomeBeforeTaxes",
                accession_number=f"0000000000-{fy}-000004",
                availability_status=AvailabilityStatusEnum.REPORTED_VALUE,
            ),
            "income_tax_expense": HistoricalObservationInput(
                value=100.0,
                source_concept="IncomeTaxExpense",
                accession_number=f"0000000000-{fy}-000005",
                availability_status=AvailabilityStatusEnum.REPORTED_VALUE,
            ),
        }
        annual_periods.append(
            HistoricalYearInput(
                fiscal_year=fy,
                period_end_date=f"{fy}-12-31",
                period_start_date=f"{fy}-01-01",
                comparability_status="COMPARABLE",
                metrics=metrics,
            )
        )
    
    contract = HistoricalFinancialSeriesInput(
        contract_version="1.0.0",
        lineage=HistoricalLineageInput(
            ticker=ticker,
            cik="0001234567",
            upstream_run_id="test_run",
            source_dataset_name="companyfacts.zip",
            source_dataset_hash="hash123",
            data_cutoff="2026-09-04",
            generated_at="2026-09-04T12:00:00Z",
        ),
        coverage=HistoricalCoverageSummaryInput(requested_years=len(years), available_years_count=len(years)),
        annual_periods=annual_periods,
    )
    contract.artifact_content_hash = contract.compute_canonical_content_hash()
    return contract

def create_sample_assessment(contract: HistoricalFinancialSeriesInput, interest_semantics=InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED, tax_classification=TaxRateClassificationEnum.USABLE) -> HistoricalFcffMethodologyAssessment:
    interest_list = []
    tax_list = []
    for p in contract.annual_periods:
        fy = p.fiscal_year
        interest_list.append(
            InterestAssessmentYear(
                fiscal_year=fy,
                interest_expense=50.0,
                interest_expense_tag="interestexpense",
                interest_expense_type=InterestClassificationEnum.GROSS_INTEREST_EXPENSE,
                interest_paid=45.0,
                interest_paid_type=InterestClassificationEnum.INTEREST_PAID,
                capitalized_interest_status=CapitalizedInterestTreatmentEnum.NOT_REPORTED,
                debt_status=DebtAndInterestStatusEnum.DEBT_PRESENT_INTEREST_REPORTED,
                interest_semantics_status=interest_semantics,
                capitalized_interest_risk=CapitalizedInterestRiskAssessment(
                    risk_level=CapitalizedInterestRiskEnum.LOW_RISK,
                ),
            )
        )
        tax_list.append(
            TaxAssessmentYear(
                fiscal_year=fy,
                pretax_income=500.0,
                income_tax_expense=100.0,
                reported_effective_tax_rate=0.20,
                reported_tax_rate_status=tax_classification,
                cash_tax_rate_status=TaxRateClassificationEnum.USABLE,
            )
        )
    
    return HistoricalFcffMethodologyAssessment(
        ticker=contract.lineage.ticker,
        cik=contract.lineage.cik,
        upstream_run_id=contract.lineage.upstream_run_id,
        artifact_content_hash=contract.artifact_content_hash or "",
        assessment_version="1.0.0",
        assessment_status="COMPLETED",
        identity_status="IDENTITY_VERIFIED",
        years_assessed=[p.fiscal_year for p in contract.annual_periods],
        comparable_years=[p.fiscal_year for p in contract.annual_periods],
        method_coverage=MethodCoverageAssessment(accrual_variant_supported_for_company=True),
        working_capital_assessment=WorkingCapitalAssessment(),
        recommendation_status=FcffRecommendationStatusEnum.BOTH_INTEREST_VARIANTS_SUPPORTED,
        interest_component_assessment=interest_list,
        tax_component_assessment=tax_list,
    )

# --- Test 1: FCFF uses eligible accrual interest ---
def test_fcff_uses_eligible_accrual_interest():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.production_status == ProductionFcffStatusEnum.CALCULATED
    assert y.fcff_method == FcffMethodEnum.ACCRUAL_INTEREST_ADJUSTED
    assert y.eligible_interest_expense == 50.0
    assert y.applied_tax_rate == 0.20
    assert y.interest_adjustment == pytest.approx(50.0 * (1.0 - 0.20))
    # FCFF = 1000 + 40 - 200 = 840
    assert y.historical_fcff == pytest.approx(840.0)

# --- Test 2: Interest paid never feeds production FCFF ---
def test_interest_paid_never_feeds_production_fcff():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    # interest_paid was 45.0, interest_expense was 50.0. Adjustment uses 50.0, not 45.0.
    assert y.interest_adjustment != pytest.approx(45.0 * (1.0 - 0.20))
    assert y.historical_fcff != pytest.approx(1000.0 + 45.0 * 0.8 - 200.0)

# --- Test 3: Net interest expense blocks calculation ---
def test_net_interest_expense_blocks_calculation():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract, interest_semantics=InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST
    assert y.historical_fcff is None

# --- Test 4: Incomplete interest expense blocks calculation ---
def test_incomplete_interest_expense_blocks_calculation():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract, interest_semantics=InterestExpenseSemanticsEnum.INTEREST_EXPENSE_INCOMPLETE)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST
    assert "INTEREST_EXPENSE_INCOMPLETE" in y.blocking_reasons[0]

# --- Test 5: NO_DEBT_CONFIRMED allows zero adjustment ---
def test_no_debt_confirmed_allows_zero_adjustment():
    contract = create_sample_contract("TEST", [2024])
    contract.annual_periods[0].metrics["total_debt"] = HistoricalObservationInput(
        value=0.0,
        source_concept="TotalDebt",
        accession_number="0000000000-24-999999",
        availability_status=AvailabilityStatusEnum.EXPLICIT_ZERO,
    )
    contract.artifact_content_hash = contract.compute_canonical_content_hash()
    assessment = create_sample_assessment(contract)
    assessment.artifact_content_hash = contract.artifact_content_hash
    assessment.interest_component_assessment[0].debt_status = DebtAndInterestStatusEnum.NO_DEBT_CONFIRMED

    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.production_status == ProductionFcffStatusEnum.CALCULATED
    assert y.fcff_method == FcffMethodEnum.NO_DEBT_UNADJUSTED_CFO
    assert y.eligible_interest_expense == 0.0
    assert y.interest_adjustment == 0.0
    # FCFF = 1000 - 200 = 800
    assert y.historical_fcff == pytest.approx(800.0)

# --- Test 6: Missing debt disallows zero adjustment ---
def test_missing_debt_disallows_zero_adjustment():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    assessment.interest_component_assessment[0].debt_status = DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED
    assessment.interest_component_assessment[0].interest_semantics_status = InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS

    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST

# --- Test 7: Usable observed effective tax rate allows calculation ---
def test_usable_observed_effective_tax_rate_allows_calculation():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract, tax_classification=TaxRateClassificationEnum.USABLE)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)
    assert series.years[0].production_status == ProductionFcffStatusEnum.CALCULATED

# --- Test 8: Negative tax rate blocks calculation ---
def test_negative_tax_rate_blocks_calculation():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract, tax_classification=TaxRateClassificationEnum.NEGATIVE_RATE)
    assessment.tax_component_assessment[0].reported_effective_tax_rate = -0.05
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE
    assert y.historical_fcff is None

# --- Test 9: Tax rate above 45 pct blocks calculation ---
def test_tax_rate_above_45_pct_blocks_calculation():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract, tax_classification=TaxRateClassificationEnum.USABLE)
    assessment.tax_component_assessment[0].reported_effective_tax_rate = 0.55
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE

# --- Test 10: Negative pretax income blocks calculation ---
def test_negative_pretax_income_blocks_calculation():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract, tax_classification=TaxRateClassificationEnum.NEGATIVE_PRETAX_INCOME)
    assessment.tax_component_assessment[0].pretax_income = -50.0
    assessment.tax_component_assessment[0].reported_effective_tax_rate = None
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE

# --- Test 11: Near zero pretax margin blocks calculation ---
def test_near_zero_pretax_margin_blocks_calculation():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract, tax_classification=TaxRateClassificationEnum.NEAR_ZERO_DENOMINATOR)
    assessment.tax_component_assessment[0].reported_effective_tax_rate = None
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE

# --- Test 12: Cash tax rate not used as production rate ---
def test_cash_tax_rate_not_used_as_production_rate():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    assessment.tax_component_assessment[0].reported_tax_rate_status = TaxRateClassificationEnum.NEGATIVE_RATE
    assessment.tax_component_assessment[0].cash_tax_rate = 0.15
    assessment.tax_component_assessment[0].cash_tax_rate_status = TaxRateClassificationEnum.USABLE

    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    # Cash tax rate is not used as fallback; reported was negative, so year is blocked
    assert y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE

# --- Test 13: No statutory tax fallback applied ---
def test_no_statutory_tax_fallback_applied():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract, tax_classification=TaxRateClassificationEnum.MISSING_COMPONENT)
    assessment.tax_component_assessment[0].reported_effective_tax_rate = None

    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.applied_tax_rate is None
    assert y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE

# --- Test 14: CapEx subtracted exactly once as absolute value ---
def test_capex_subtracted_exactly_once_as_absolute_value():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.historical_fcff == pytest.approx(1000.0 + (50.0 * 0.8) - 200.0)

# --- Test 15: REPX preserves verified upstream capex tag ---
def test_repx_preserves_verified_upstream_capex_tag():
    repx_contract_path = "c:/Users/angel/Desktop/merkel/investment_os/outputs/historical/upstream_run_20260904_repx_capex_verified/REPX/historical_financial_series.json"
    if os.path.exists(repx_contract_path):
        with open(repx_contract_path, "r") as f:
            d = json.load(f)
        for p in d["annual_periods"]:
            capex_obs = p["metrics"].get("capex")
            assert capex_obs is not None
            assert capex_obs["source_tag"] == "paymentstoexploreanddevelopoilandgasproperties"

# --- Test 16: Acquisitions not added to capex ---
def test_acquisitions_not_added_to_capex():
    contract = create_sample_contract("TEST", [2024])
    contract.annual_periods[0].metrics["acquisitions_cash_paid"] = HistoricalObservationInput(
        value=-500.0,
        source_concept="PaymentsToAcquireBusinessesNetOfCashAcquired",
        accession_number="0000000000-24-888888",
        availability_status=AvailabilityStatusEnum.REPORTED_VALUE,
    )
    contract.artifact_content_hash = contract.compute_canonical_content_hash()
    assessment = create_sample_assessment(contract)
    assessment.artifact_content_hash = contract.artifact_content_hash

    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    # CapEx remains -200, acquisitions of -500 are not added
    assert y.capex == -200.0
    assert y.historical_fcff == pytest.approx(1000.0 + 40.0 - 200.0)

# --- Test 17: Non-comparable periods excluded ---
def test_non_comparable_periods_excluded():
    contract = create_sample_contract("TEST", [2022, 2023, 2024])
    contract.annual_periods[0].comparability_status = "NON_COMPARABLE"
    contract.artifact_content_hash = contract.compute_canonical_content_hash()
    assessment = create_sample_assessment(contract)
    assessment.artifact_content_hash = contract.artifact_content_hash

    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y0 = series.years[0]
    assert y0.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_NON_COMPARABLE_PERIOD
    assert 2022 in series.non_comparable_years
    assert 2022 not in series.calculated_years

# --- Test 18: Fewer than three years cannot produce AVAILABLE series ---
def test_fewer_than_three_years_cannot_produce_available_series():
    contract = create_sample_contract("TEST", [2023, 2024])
    assessment = create_sample_assessment(contract)

    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    assert len(series.calculated_years) == 2
    assert series.series_status != SeriesStatusEnum.AVAILABLE
    assert series.series_status == SeriesStatusEnum.INSUFFICIENT_DATA

# --- Test 19: Low confidence cannot produce calculated year ---
def test_low_confidence_cannot_produce_calculated_year():
    # Contractual validator test: HistoricalFcffYear with CALCULATED cannot have LOW confidence
    with pytest.raises(ValueError, match="CALCULATED requires confidence HIGH or MEDIUM"):
        HistoricalFcffYear(
            fiscal_year=2024,
            fcff_method=FcffMethodEnum.ACCRUAL_INTEREST_ADJUSTED,
            production_status=ProductionFcffStatusEnum.CALCULATED,
            operating_cash_flow=1000.0,
            eligible_interest_expense=50.0,
            interest_adjustment=40.0,
            applied_tax_rate=0.20,
            tax_rate_source=ProductionTaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE,
            capex=-200.0,
            historical_fcff=840.0,
            confidence=FcffConfidenceEnum.LOW,
            interest_semantics_status=InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED,
            debt_and_interest_status=DebtAndInterestStatusEnum.DEBT_PRESENT_INTEREST_REPORTED,
            capitalized_interest_risk=CapitalizedInterestRiskEnum.LOW_RISK,
            component_lineage=FcffComponentLineage(
                operating_cash_flow_observation_id="cfo:1",
                capex_observation_id="capex:1",
                interest_expense_observation_id="int:1",
                pretax_income_observation_id="pt:1",
                income_tax_expense_observation_id="tax:1",
            ),
            upstream_artifact_hash="hash123",
            methodology_version="1.0.0",
        )

# --- Test 20: Contract and assessment hash mismatch blocks series ---
def test_contract_and_assessment_hash_mismatch_blocks_series():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    assessment.artifact_content_hash = "wrong_hash"

    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    assert series.series_status == SeriesStatusEnum.INVALID
    assert any("hash mismatch" in issue for issue in series.blocking_issues)

# --- Test 21: Each calculated year preserves observation IDs ---
def test_each_calculated_year_preserves_observation_ids():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert len(y.component_observation_ids) >= 5
    assert y.component_lineage.operating_cash_flow_observation_id == "cfo:0000000000-2024-000001"
    assert y.component_lineage.capex_observation_id == "capex:0000000000-2024-000002"
    assert y.component_lineage.interest_expense_observation_id == "interest_expense:0000000000-2024-000003"

# --- Test 22: PLOW produces zero calculated years and unresolved interest ---
def test_plow_produces_zero_calculated_years_and_unresolved_interest():
    plow_assessment_path = "c:/Users/angel/Desktop/merkel/federales/data/runs/upstream_run_20260904_identity_verified/PLOW/historical_fcff_methodology_assessment.json"
    plow_contract_path = "c:/Users/angel/Desktop/merkel/investment_os/outputs/historical/upstream_run_20260904_identity_verified/PLOW/historical_financial_series.json"

    if os.path.exists(plow_assessment_path) and os.path.exists(plow_contract_path):
        with open(plow_contract_path) as f:
            c = HistoricalFinancialSeriesInput.model_validate(json.load(f))
        with open(plow_assessment_path) as f:
            a = HistoricalFcffMethodologyAssessment.model_validate(json.load(f))

        builder = HistoricalFcffBuilder()
        series = builder.build_series(c, a)

        assert len(series.calculated_years) == 0
        assert series.series_status == SeriesStatusEnum.INSUFFICIENT_DATA
        for y in series.years:
            assert y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST
            assert "INTEREST_EXPENSE_INCOMPLETE" in y.blocking_reasons[0]

# --- Test 23: Diagnostic candidates not reused as production results ---
def test_diagnostic_candidates_not_reused_as_production_results():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    # Diagnostic candidate would have CASH_INTEREST_ADJUSTED option; production builder only outputs ACCRUAL or NO_DEBT
    for y in series.years:
        assert y.fcff_method in (FcffMethodEnum.ACCRUAL_INTEREST_ADJUSTED, FcffMethodEnum.NO_DEBT_UNADJUSTED_CFO)

# --- Test 24: HistoricalFcffSeries cannot feed DCF fcf_base ---
def test_historical_fcff_series_cannot_feed_dcf_fcf_base():
    ref = HistoricalFcffArtifactReference(
        artifact_reference="test_ref",
        artifact_hash="test_hash",
        methodology_version="1.0.0",
        policy_version="1.0.0",
        policy_hash="hash123",
        series_status=SeriesStatusEnum.AVAILABLE,
        data_cutoff="2026-09-04",
        generated_at="2026-09-04T12:00:00Z",
    )

    filter_lineage = FilterLineage(
        filter_strategy_id="strat",
        filter_strategy_version="1.0",
        filter_strategy_hash="hash",
        filter_engine_version="1.0",
        filter_run_id="run1",
        filter_result_reference="ref",
        original_eligibility_status="PASS",
        is_valid_for_analysis=True,
    )
    engine_lineage = EngineLineage(
        ticker="TEST",
        run_id="run1",
        strategy_id="strat",
        strategy_definition_version="1.0",
        valuation_rules_version="1.0",
        llm_context_version="1.0",
        strategy_definition_hash="h1",
        valuation_rules_hash="h2",
        executable_bundle_hash="h3",
    )

    # ValuationInput with fcf_basis_source mentioning historical_fcff must raise ValueError
    with pytest.raises(ValueError, match="Violation: HistoricalFcffArtifactReference cannot be selected as fcf_base"):
        ValuationInput(
            filter_lineage=filter_lineage,
            engine_lineage=engine_lineage,
            valuation_profile=ValuationProfileEnum.GENERAL_OPERATING_COMPANY,
            price_reference=PriceReference(price=100.0, currency="USD", timestamp="2026-09-04", source="test"),
            market_consensus=MarketConsensusData(consensus_status=ConsensusStatusEnum.AVAILABLE),
            profile_data=GeneralOperatingValuationData(fcf_basis_source="historical_fcff_production"),
            historical_fcff_reference=ref,
        )

# --- Test 25: Unresolved interest blocks by semantics, not by ticker ---
def test_unresolved_interest_blocks_by_semantics_not_by_ticker():
    # Any ticker with INTEREST_EXPENSE_INCOMPLETE must be blocked
    contract = create_sample_contract("RANDOM_CORP", [2024])
    assessment = create_sample_assessment(contract, interest_semantics=InterestExpenseSemanticsEnum.INTEREST_EXPENSE_INCOMPLETE)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST
    assert "INTEREST_EXPENSE_INCOMPLETE" in y.blocking_reasons[0]

# --- Test 26: Other ticker with incomplete interest blocks ---
def test_other_ticker_with_incomplete_interest_blocks():
    contract = create_sample_contract("ANOTHER_TICKER", [2024])
    assessment = create_sample_assessment(contract, interest_semantics=InterestExpenseSemanticsEnum.INTEREST_EXPENSE_WRONG_CONCEPT)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST

# --- Test 27: AVAILABLE requires all comparable years calculated ---
def test_available_requires_all_comparable_years_calculated():
    contract = create_sample_contract("TEST", [2021, 2022, 2023, 2024])
    assessment = create_sample_assessment(contract)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    assert len(series.calculated_years) == 4
    assert len(series.non_calculated_years) == 0
    assert series.series_status == SeriesStatusEnum.AVAILABLE

# --- Test 28: Three years calculated with non-calculated produces PARTIAL ---
def test_three_years_calculated_with_non_calculated_produces_partial():
    contract = create_sample_contract("TEST", [2021, 2022, 2023, 2024])
    assessment = create_sample_assessment(contract)
    # Make 2021 have negative pretax income
    assessment.tax_component_assessment[0].reported_tax_rate_status = TaxRateClassificationEnum.NEGATIVE_PRETAX_INCOME
    assessment.tax_component_assessment[0].reported_effective_tax_rate = None

    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    assert len(series.calculated_years) == 3
    assert len(series.non_calculated_years) == 1
    assert 2021 in series.non_calculated_years
    assert series.series_status == SeriesStatusEnum.PARTIAL

# --- Test 29: Non-calculated not mixed with non-comparable ---
def test_non_calculated_not_mixed_with_non_comparable():
    contract = create_sample_contract("TEST", [2021, 2022, 2023, 2024])
    # 2021 non-comparable
    contract.annual_periods[0].comparability_status = "NON_COMPARABLE"
    contract.artifact_content_hash = contract.compute_canonical_content_hash()
    assessment = create_sample_assessment(contract)
    assessment.artifact_content_hash = contract.artifact_content_hash
    # 2022 non-calculated tax rate
    assessment.tax_component_assessment[1].reported_tax_rate_status = TaxRateClassificationEnum.NEGATIVE_RATE
    assessment.tax_component_assessment[1].reported_effective_tax_rate = -0.1

    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    assert 2021 in series.non_comparable_years
    assert 2021 not in series.non_calculated_years
    assert 2022 in series.non_calculated_years
    assert 2022 not in series.non_comparable_years

# --- Test 30: CALCULATED requires all contractual components ---
def test_calculated_requires_all_contractual_components():
    with pytest.raises(ValueError, match="CALCULATED requires operating_cash_flow"):
        HistoricalFcffYear(
            fiscal_year=2024,
            fcff_method=FcffMethodEnum.ACCRUAL_INTEREST_ADJUSTED,
            production_status=ProductionFcffStatusEnum.CALCULATED,
            operating_cash_flow=None,
            eligible_interest_expense=50.0,
            interest_adjustment=40.0,
            applied_tax_rate=0.20,
            tax_rate_source=ProductionTaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE,
            capex=-200.0,
            historical_fcff=840.0,
            confidence=FcffConfidenceEnum.HIGH,
            interest_semantics_status=InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED,
            debt_and_interest_status=DebtAndInterestStatusEnum.DEBT_PRESENT_INTEREST_REPORTED,
            capitalized_interest_risk=CapitalizedInterestRiskEnum.LOW_RISK,
            component_lineage=FcffComponentLineage(operating_cash_flow_observation_id="cfo:1", capex_observation_id="cap:1"),
            upstream_artifact_hash="hash123",
            methodology_version="1.0.0",
        )

# --- Test 31: Non-calculated year requires fcff == None ---
def test_non_calculated_year_requires_fcff_none():
    with pytest.raises(ValueError, match="Non-CALCULATED year must have historical_fcff == None"):
        HistoricalFcffYear(
            fiscal_year=2024,
            production_status=ProductionFcffStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE,
            historical_fcff=500.0,
            confidence=None,
            interest_semantics_status=InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED,
            debt_and_interest_status=DebtAndInterestStatusEnum.DEBT_PRESENT_INTEREST_REPORTED,
            capitalized_interest_risk=CapitalizedInterestRiskEnum.LOW_RISK,
            upstream_artifact_hash="hash123",
            methodology_version="1.0.0",
            blocking_reasons=["tax error"],
        )

# --- Test 32: NO_DEBT_UNADJUSTED_CFO does not require tax rate ---
def test_no_debt_unadjusted_cfo_does_not_require_tax_rate():
    year = HistoricalFcffYear(
        fiscal_year=2024,
        fcff_method=FcffMethodEnum.NO_DEBT_UNADJUSTED_CFO,
        production_status=ProductionFcffStatusEnum.CALCULATED,
        operating_cash_flow=1000.0,
        eligible_interest_expense=0.0,
        interest_adjustment=0.0,
        applied_tax_rate=None,
        tax_rate_source=None,
        capex=-200.0,
        historical_fcff=800.0,
        confidence=FcffConfidenceEnum.HIGH,
        interest_semantics_status=InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED,
        debt_and_interest_status=DebtAndInterestStatusEnum.NO_DEBT_CONFIRMED,
        capitalized_interest_risk=CapitalizedInterestRiskEnum.LOW_RISK,
        component_lineage=FcffComponentLineage(
            operating_cash_flow_observation_id="cfo:1",
            capex_observation_id="cap:1",
            zero_debt_confirmation_refs=["total_debt:1"],
        ),
        upstream_artifact_hash="hash123",
        methodology_version="1.0.0",
        blocking_reasons=[],
    )
    assert year.applied_tax_rate is None
    assert year.tax_rate_source is None
    assert year.historical_fcff == 800.0

# --- Test 33: NO_DEBT_UNADJUSTED_CFO requires zero debt lineage ---
def test_no_debt_unadjusted_cfo_requires_zero_debt_lineage():
    with pytest.raises(ValueError, match="NO_DEBT_UNADJUSTED_CFO requires zero_debt_confirmation_refs"):
        HistoricalFcffYear(
            fiscal_year=2024,
            fcff_method=FcffMethodEnum.NO_DEBT_UNADJUSTED_CFO,
            production_status=ProductionFcffStatusEnum.CALCULATED,
            operating_cash_flow=1000.0,
            eligible_interest_expense=0.0,
            interest_adjustment=0.0,
            applied_tax_rate=None,
            tax_rate_source=None,
            capex=-200.0,
            historical_fcff=800.0,
            confidence=FcffConfidenceEnum.HIGH,
            interest_semantics_status=InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED,
            debt_and_interest_status=DebtAndInterestStatusEnum.NO_DEBT_CONFIRMED,
            capitalized_interest_risk=CapitalizedInterestRiskEnum.LOW_RISK,
            component_lineage=FcffComponentLineage(
                operating_cash_flow_observation_id="cfo:1",
                capex_observation_id="cap:1",
                zero_debt_confirmation_refs=[],  # Missing!
            ),
            upstream_artifact_hash="hash123",
            methodology_version="1.0.0",
            blocking_reasons=[],
        )

# --- Test 34: Builder does not reclassify tags ---
def test_builder_does_not_reclassify_tags():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    # Explicitly set assessment to UNRESOLVED_INTEREST_SEMANTICS despite tag being standard
    assessment.interest_component_assessment[0].interest_semantics_status = InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    assert series.years[0].production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST

# --- Test 35: Revoked or invalid assessment blocks build ---
def test_revoked_or_invalid_assessment_blocks_build():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    assessment.assessment_status = "REVOKED"
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    assert series.series_status == SeriesStatusEnum.INVALID
    assert any("expected COMPLETED" in issue for issue in series.blocking_issues)

# --- Test 36: Assessment and contract run ID mismatch blocks ---
def test_assessment_and_contract_run_id_mismatch_blocks():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    assessment.upstream_run_id = "different_run_id"
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    assert series.series_status == SeriesStatusEnum.INVALID
    assert any("Run ID mismatch" in issue for issue in series.blocking_issues)

# --- Test 37: Policy is versioned and hash verified ---
def test_policy_is_versioned_and_hash_verified():
    policy = HistoricalFcffPolicy(policy_version="1.0.0")
    h1 = policy.compute_policy_hash()
    assert len(h1) == 64
    assert h1 == policy.compute_policy_hash()

# --- Test 38: Policy threshold change modifies hash ---
def test_policy_threshold_change_modifies_hash():
    p1 = HistoricalFcffPolicy(maximum_usable_tax_rate=0.45)
    p2 = HistoricalFcffPolicy(maximum_usable_tax_rate=0.40)
    assert p1.compute_policy_hash() != p2.compute_policy_hash()

# --- Test 39: Lineage identifies each component individually ---
def test_lineage_identifies_each_component_individually():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.component_lineage.operating_cash_flow_observation_id.startswith("cfo:")
    assert y.component_lineage.capex_observation_id.startswith("capex:")
    assert y.component_lineage.interest_expense_observation_id.startswith("interest_expense:")
    assert y.component_lineage.pretax_income_observation_id.startswith("pretax_income:")
    assert y.component_lineage.income_tax_expense_observation_id.startswith("income_tax_expense:")

# --- Test 40: FCFF artifact verifies own canonical hash ---
def test_fcff_artifact_verifies_own_canonical_hash():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    computed_hash = series.compute_canonical_content_hash()
    assert series.artifact_content_hash == computed_hash

# --- Test 41: Valuation eligibility remains NOT_AUTHORIZED ---
def test_valuation_eligibility_remains_not_authorized():
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    assert series.valuation_eligibility == ValuationEligibilityEnum.NOT_AUTHORIZED

# --- Test 42: Build script has no hardcoded universe or paths ---
def test_build_script_has_no_hardcoded_universe_or_paths():
    script_path = "c:/Users/angel/Desktop/merkel/federales/scripts/run_phase2c_universe_build.py"
    with open(script_path, "r") as f:
        code = f.read()
    # Check that tickers are not hardcoded in the script
    for ticker in ["MSFT", "MU", "AVGO", "NVDA", "MCFT", "PLOW", "DUOL", "IPI"]:
        assert f'"{ticker}"' not in code

# --- Test 43: Aggregate summary references each series hash ---
def test_aggregate_summary_references_each_series_hash():
    summary_path = "c:/Users/angel/Desktop/merkel/federales/data/runs/run_20260904_phase2c_verified/historical_fcff_production_summary.json"
    if os.path.exists(summary_path):
        with open(summary_path, "r") as f:
            d = json.load(f)
        assert "ticker_summaries" in d
        for item in d["ticker_summaries"]:
            assert "artifact_content_hash" in item
            assert len(item["artifact_content_hash"]) == 64

# --- Test 44: No modification enables unimplemented future base ---
def test_no_modification_enables_unimplemented_future_base():
    from src.engine.contracts.enums import FcfBaseTypeEnum
    # Ensure no unauthorized future base was added to FcfBaseTypeEnum
    enum_members = [m.value for m in FcfBaseTypeEnum]
    assert "NORMALIZED_HISTORICAL_FCF" not in enum_members
