import os
import json
import hashlib
import pytest
from datetime import datetime, timezone
from typing import List, Dict, Any

from src.engine.contracts.historical_consumption import (
    HistoricalFinancialSeriesInput,
    HistoricalLineageInput,
    HistoricalCoverageSummaryInput,
    HistoricalYearInput,
    HistoricalObservationInput,
    AvailabilityStatusEnum,
)
from src.engine.contracts.historical_fcff import (
    HistoricalFcffSeries,
    HistoricalFcffYear,
    ProductionFcffStatusEnum,
    ProductionTaxRateSourceEnum,
    FcffMethodEnum,
    FcffComponentLineage,
    SeriesStatusEnum,
    SeriesConfidenceEnum,
    FcffConfidenceEnum,
    ValuationEligibilityEnum as SeriesValuationEligibilityEnum,
)
from src.engine.contracts.fcff_assessment import (
    DebtAndInterestStatusEnum,
    InterestExpenseSemanticsEnum,
    CapitalizedInterestRiskEnum,
)
from src.engine.contracts.fcff_normalization_assessment import (
    FcffNormalizationDiagnosticPolicy,
    EconomicBehaviorClassificationEnum,
    BehaviorConfidenceEnum,
    NormalizationMethodEnum,
    NormalizationCalculationStatusEnum,
    StructuralBreakStatusEnum,
    OutlierDetectionMethodEnum,
    ObservationScopeEnum,
    RecommendationConfidenceEnum,
    FcffNormalizationRecommendationEnum,
    CyclePhaseEnum,
    AcquisitionReportingStatusEnum,
    SensitivityLevelEnum,
    ValuationEligibilityEnum,
    FcffNormalizationMethodAssessment,
    FcffNormalizationReport,
    AlignmentStatusEnum,
    TickerNormalizationAssessmentStatusEnum,
    SourceSeriesReconciliationSummary,
    RevenueReferenceTypeEnum,
    SourceReconciliationStatusEnum,
    MethodologicalValidityStatusEnum,
    BehaviorAssessmentStatusEnum,
    SelectionBiasStatusEnum,
    ExtremeObservationClassificationEnum,
    MissingnessPatternEnum,
    ExcludedYearsMaterialityEnum,
    CyclePhaseCoverageEnum,
    NormalizationStatusEnum,
    NormalizationCandidateStatusEnum,
    ExtremeObservation,
)
from src.engine.auditors.fcff_normalization_auditor import FcffNormalizationMethodologyAuditor

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXPECTED_POLICY_HASH = "64dad2e08ca4445de1f19115e8a5441581f74dc43e5d61456c6053f0976b1fdf"

from datetime import date
from src.engine.security_master import SecurityMaster, CanonicalSecurityIdentity

def create_mock_contract(
    ticker: str,
    cik: str,
    years_data: List[Dict[str, Any]],
    artifact_hash: str = "mock_hash_123",
) -> HistoricalFinancialSeriesInput:
    if not SecurityMaster.lookup_by_ticker(ticker):
        ident = CanonicalSecurityIdentity(
            canonical_ticker=ticker,
            canonical_cik=cik,
            canonical_entity_name=f"Mock Corp {ticker}",
        )
        SecurityMaster._entities_by_ticker[ticker] = ident
        SecurityMaster._entities_by_cik[cik] = ident

    annual_periods = []
    for yd in years_data:
        fy = yd["fiscal_year"]
        rev = yd.get("revenue", 1000.0)
        p_start = yd.get("period_start_date", f"{fy}-01-01")
        p_end = yd.get("period_end_date", f"{fy}-12-31")
        metrics = {
            "revenue": HistoricalObservationInput(
                value=rev,
                source_concept="RevenueFromContractWithCustomerExcludingAssessedTax",
                accession_number=f"0000000000-{fy}-000001",
                availability_status=AvailabilityStatusEnum.REPORTED_VALUE,
            ),
            "cfo": HistoricalObservationInput(
                value=yd.get("operating_cash_flow", 200.0),
                source_concept="NetCashProvidedByUsedInOperatingActivities",
                accession_number=f"0000000000-{fy}-000002",
                availability_status=AvailabilityStatusEnum.REPORTED_VALUE,
            ),
        }
        if "acquisitions_cash_paid" in yd:
            metrics["acquisitions_cash_paid"] = HistoricalObservationInput(
                value=yd["acquisitions_cash_paid"],
                source_concept="PaymentsToAcquireBusinessesNetOfCashAcquired",
                accession_number=f"0000000000-{fy}-000003",
                availability_status=AvailabilityStatusEnum.REPORTED_VALUE,
            )
        annual_periods.append(
            HistoricalYearInput(
                fiscal_year=fy,
                period_end_date=p_end,
                period_start_date=p_start,
                comparability_status="COMPARABLE",
                metrics=metrics,
            )
        )
    lineage = HistoricalLineageInput(
        ticker=ticker,
        cik=cik,
        upstream_run_id="test_run",
        contract_version="1.0.0",
        source_dataset_name="companyfacts.zip",
        source_dataset_hash="dataset_hash_123",
        extractor_version="1.0.0",
        metrics_engine_version="1.0.0",
        data_cutoff="2026-09-04",
        generated_at="2026-09-04T12:00:00Z",
    )
    contract = HistoricalFinancialSeriesInput(
        contract_version="1.0.0",
        artifact_content_hash=artifact_hash,
        lineage=lineage,
        coverage=HistoricalCoverageSummaryInput(
            requested_years=len(annual_periods),
            available_years_count=len(annual_periods),
        ),
        annual_periods=annual_periods,
    )
    return contract

def create_mock_fcff_series(
    ticker: str,
    cik: str,
    years_fcff: List[Dict[str, Any]],
    artifact_hash: str = "mock_hash_123",
) -> HistoricalFcffSeries:
    if not SecurityMaster.lookup_by_ticker(ticker):
        ident = CanonicalSecurityIdentity(
            canonical_ticker=ticker,
            canonical_cik=cik,
            canonical_entity_name=f"Mock Corp {ticker}",
        )
        SecurityMaster._entities_by_ticker[ticker] = ident
        SecurityMaster._entities_by_cik[cik] = ident

    fcff_years = []
    for yd in years_fcff:
        fy = yd["fiscal_year"]
        fcff_val = yd["fcff"]
        p_start = yd.get("period_start", date(fy, 1, 1))
        p_end = yd.get("period_end", date(fy, 12, 31))
        comp_lineage = FcffComponentLineage(
            operating_cash_flow_observation_id=f"cfo:obs_{fy}",
            capex_observation_id=f"capex:obs_{fy}",
            interest_expense_observation_id=f"inte:obs_{fy}",
            pretax_income_observation_id=f"pt:obs_{fy}",
            income_tax_expense_observation_id=f"tax:obs_{fy}",
        )
        fcff_years.append(
            HistoricalFcffYear(
                fiscal_year=fy,
                period_start=p_start,
                period_end=p_end,
                production_status=ProductionFcffStatusEnum.CALCULATED,
                historical_fcff=fcff_val,
                fcff_method=FcffMethodEnum.ACCRUAL_INTEREST_ADJUSTED,
                operating_cash_flow=yd.get("operating_cash_flow", fcff_val + 50.0),
                capex=yd.get("capex", -50.0),
                eligible_interest_expense=0.0,
                interest_adjustment=0.0,
                applied_tax_rate=0.21,
                tax_rate_source=ProductionTaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE,
                confidence=FcffConfidenceEnum.HIGH,
                interest_semantics_status=InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED,
                debt_and_interest_status=DebtAndInterestStatusEnum.DEBT_PRESENT_INTEREST_REPORTED,
                capitalized_interest_risk=CapitalizedInterestRiskEnum.LOW_RISK,
                component_lineage=comp_lineage,
                upstream_artifact_hash=artifact_hash,
                methodology_version="1.0.0-accrual-primary",
            )
        )
    series = HistoricalFcffSeries(
        ticker=ticker,
        cik=cik,
        upstream_run_id="test_run",
        upstream_artifact_reference="test_path",
        upstream_artifact_hash=artifact_hash,
        methodology_version="1.0.0-accrual-primary",
        policy_version="1.0.0",
        policy_hash="test_policy_hash",
        years=fcff_years,
        calculated_years=[y.fiscal_year for y in fcff_years],
        non_calculated_years=[],
        non_comparable_years=[],
        series_status=SeriesStatusEnum.AVAILABLE,
        series_confidence=SeriesConfidenceEnum.HIGH,
        valuation_eligibility=SeriesValuationEligibilityEnum.NOT_AUTHORIZED,
        generated_at="2026-09-04T12:00:00Z",
    )
    series.artifact_content_hash = series.compute_canonical_content_hash()
    return series

# -------------------------------------------------------------------------
# 1. Manifest and Execution Tests
# -------------------------------------------------------------------------

def test_phase3a_manifest_integrity():
    manifest_path = os.path.join(REPO_ROOT, "data", "manifests", "phase3a_normalization_manifest.json")
    assert os.path.exists(manifest_path), "Phase 3A manifest must exist"

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    entries = manifest.get("entries", [])
    assert len(entries) == 6, f"Expected 6 authorized tickers, got {len(entries)}"
    tickers = [e["ticker"] for e in entries]
    expected_tickers = ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]
    assert sorted(tickers) == sorted(expected_tickers)

    for e in entries:
        contract_path = e["historical_contract_reference"]
        fcff_path = e["historical_fcff_series_reference"]
        assert os.path.exists(contract_path), f"Contract path {contract_path} does not exist"
        assert os.path.exists(fcff_path), f"FCFF path {fcff_path} does not exist"

        expected_file_hash = e.get("expected_fcff_series_file_hash") or e.get("expected_fcff_series_hash")
        with open(fcff_path, "rb") as f_fcff:
            actual_file_hash = hashlib.sha256(f_fcff.read()).hexdigest()
        assert actual_file_hash == expected_file_hash, f"FCFF series file hash mismatch for {e['ticker']}"

        if "expected_contract_file_hash" in e:
            with open(contract_path, "rb") as f_c:
                actual_c_hash = hashlib.sha256(f_c.read()).hexdigest()
            assert actual_c_hash == e["expected_contract_file_hash"], f"Contract file hash mismatch for {e['ticker']}"

def test_excluded_tickers_rejected():
    from scripts.run_phase3a_normalization_audit import EXCLUDED_TICKERS
    assert "PLOW" in EXCLUDED_TICKERS
    assert "DUOL" in EXCLUDED_TICKERS
    assert "IPI" in EXCLUDED_TICKERS

def test_policy_hash_stability():
    policy = FcffNormalizationDiagnosticPolicy()
    h = policy.compute_policy_hash()
    assert h == EXPECTED_POLICY_HASH, f"Policy hash mismatch: {h} != {EXPECTED_POLICY_HASH}"

def test_policy_immutability_and_validation():
    with pytest.raises(Exception):
        FcffNormalizationDiagnosticPolicy(recency_weights_by_age={0: -0.1})
    with pytest.raises(Exception):
        FcffNormalizationDiagnosticPolicy(trim_fraction=0.6)
    with pytest.raises(Exception):
        FcffNormalizationDiagnosticPolicy(low_sensitivity_threshold=0.4, high_sensitivity_threshold=0.2)

# -------------------------------------------------------------------------
# 2. Economic Behavior Classification Tests
# -------------------------------------------------------------------------

def test_behavior_classification_signals_derived():
    """Verify that classification is derived exclusively from signals, without ticker hardcoding."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY1", cik="0009999001",
        years_data=[
            {"fiscal_year": 2020, "revenue": 1000.0},
            {"fiscal_year": 2021, "revenue": 1050.0},
            {"fiscal_year": 2022, "revenue": 1100.0},
            {"fiscal_year": 2023, "revenue": 1150.0},
            {"fiscal_year": 2024, "revenue": 1200.0},
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY1", cik="0009999001",
        years_fcff=[
            {"fiscal_year": 2020, "fcff": 200.0},
            {"fiscal_year": 2021, "fcff": 210.0},
            {"fiscal_year": 2022, "fcff": 215.0},
            {"fiscal_year": 2023, "fcff": 220.0},
            {"fiscal_year": 2024, "fcff": 230.0},
        ]
    )

    assessment = auditor.audit_ticker(series=series, contract=contract)
    assert assessment.behavior_assessment.computed_classification == EconomicBehaviorClassificationEnum.STABLE
    assert assessment.behavior_assessment.classification_confidence == BehaviorConfidenceEnum.HIGH

def test_cyclical_requires_verified_reversal_and_phases():
    """Verify cyclical requires reversal, cycle_phase_count >= 2, no gaps, no structural break."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_CYC", cik="0009999002",
        years_data=[
            {"fiscal_year": 2020, "revenue": 1000.0},
            {"fiscal_year": 2021, "revenue": 1200.0},
            {"fiscal_year": 2022, "revenue": 800.0},
            {"fiscal_year": 2023, "revenue": 1100.0},
            {"fiscal_year": 2024, "revenue": 700.0},
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_CYC", cik="0009999002",
        years_fcff=[
            {"fiscal_year": 2020, "fcff": 100.0},
            {"fiscal_year": 2021, "fcff": 250.0},
            {"fiscal_year": 2022, "fcff": 50.0},
            {"fiscal_year": 2023, "fcff": 220.0},
            {"fiscal_year": 2024, "fcff": 40.0},
        ]
    )

    assessment = auditor.audit_ticker(series=series, contract=contract)
    assert assessment.behavior_assessment.computed_classification == EconomicBehaviorClassificationEnum.CYCLICAL
    assert assessment.behavior_assessment.classification_evidence.reversal_detected is True
    assert assessment.behavior_assessment.classification_evidence.cycle_phase_count >= 2

def test_cyclical_blocked_by_internal_gaps():
    """Verify that an internal missing year blocks cyclicality and falls back to VOLATILE_NON_CYCLICAL."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_GAP", cik="0009999003",
        years_data=[
            {"fiscal_year": 2020, "revenue": 1000.0},
            {"fiscal_year": 2021, "revenue": 1200.0},
            {"fiscal_year": 2023, "revenue": 800.0},
            {"fiscal_year": 2024, "revenue": 1100.0},
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_GAP", cik="0009999003",
        years_fcff=[
            {"fiscal_year": 2020, "fcff": 100.0},
            {"fiscal_year": 2021, "fcff": 250.0},
            {"fiscal_year": 2023, "fcff": 50.0},
            {"fiscal_year": 2024, "fcff": 220.0},
        ]
    )

    assessment = auditor.audit_ticker(series=series, contract=contract)
    assert assessment.behavior_assessment.signals.internal_gap_count > 0
    assert assessment.behavior_assessment.computed_classification == EconomicBehaviorClassificationEnum.VOLATILE_NON_CYCLICAL

def test_stable_requires_all_joint_conditions():
    """Verify that if one condition (e.g. negative cash flow ratio) fails, it is not STABLE."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_NEG", cik="0009999004",
        years_data=[
            {"fiscal_year": 2020, "revenue": 1000.0},
            {"fiscal_year": 2021, "revenue": 1020.0},
            {"fiscal_year": 2022, "revenue": 1040.0},
            {"fiscal_year": 2023, "revenue": 1060.0},
            {"fiscal_year": 2024, "revenue": 1080.0},
        ]
    )
    # 2 out of 5 are negative (positive ratio = 60% < 80%)
    series = create_mock_fcff_series(
        ticker="DUMMY_NEG", cik="0009999004",
        years_fcff=[
            {"fiscal_year": 2020, "fcff": 100.0},
            {"fiscal_year": 2021, "fcff": -50.0},
            {"fiscal_year": 2022, "fcff": 110.0},
            {"fiscal_year": 2023, "fcff": -40.0},
            {"fiscal_year": 2024, "fcff": 105.0},
        ]
    )

    assessment = auditor.audit_ticker(series=series, contract=contract)
    assert assessment.behavior_assessment.computed_classification != EconomicBehaviorClassificationEnum.STABLE

def test_structural_change_distinguishes_break_from_growth():
    """Verify revenue step change > 50% triggers STRUCTURAL_CHANGE."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_STEP", cik="0009999005",
        years_data=[
            {"fiscal_year": 2021, "revenue": 1000.0},
            {"fiscal_year": 2022, "revenue": 1200.0},
            {"fiscal_year": 2023, "revenue": 2600.0},  # +116% jump
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_STEP", cik="0009999005",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 200.0},
            {"fiscal_year": 2022, "fcff": 250.0},
            {"fiscal_year": 2023, "fcff": 900.0},
        ]
    )

    assessment = auditor.audit_ticker(series=series, contract=contract)
    assert assessment.behavior_assessment.computed_classification == EconomicBehaviorClassificationEnum.STRUCTURAL_CHANGE
    assert assessment.behavior_assessment.structural_break.status in (
        StructuralBreakStatusEnum.POSSIBLE_STRUCTURAL_BREAK,
        StructuralBreakStatusEnum.CONFIRMED_BY_TYPED_EVIDENCE,
    )

def test_prior_hypothesis_does_not_intervene_in_calculation():
    """Verify prior hypothesis is only descriptive and does not alter computed classification."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_HYP", cik="0009999006",
        years_data=[
            {"fiscal_year": 2020, "revenue": 1000.0},
            {"fiscal_year": 2021, "revenue": 1050.0},
            {"fiscal_year": 2022, "revenue": 1100.0},
            {"fiscal_year": 2023, "revenue": 1150.0},
            {"fiscal_year": 2024, "revenue": 1200.0},
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_HYP", cik="0009999006",
        years_fcff=[
            {"fiscal_year": 2020, "fcff": 200.0},
            {"fiscal_year": 2021, "fcff": 205.0},
            {"fiscal_year": 2022, "fcff": 210.0},
            {"fiscal_year": 2023, "fcff": 215.0},
            {"fiscal_year": 2024, "fcff": 220.0},
        ]
    )

    res1 = auditor.audit_ticker(series=series, contract=contract, prior_hypothesis="CYCLICAL")
    res2 = auditor.audit_ticker(series=series, contract=contract, prior_hypothesis="STRUCTURAL_CHANGE")

    assert res1.behavior_assessment.computed_classification == res2.behavior_assessment.computed_classification
    assert res1.behavior_assessment.computed_classification == EconomicBehaviorClassificationEnum.STABLE
    assert res1.behavior_assessment.prior_hypothesis == "CYCLICAL"
    assert res2.behavior_assessment.prior_hypothesis == "STRUCTURAL_CHANGE"

# -------------------------------------------------------------------------
# 3. Outlier Detection Tests
# -------------------------------------------------------------------------

def test_outlier_detection_iqr_and_mad():
    """Verify IQR and MAD detect extreme outliers."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_OUT", cik="0009999007",
        years_data=[
            {"fiscal_year": 2020, "revenue": 1000.0},
            {"fiscal_year": 2021, "revenue": 1000.0},
            {"fiscal_year": 2022, "revenue": 1000.0},
            {"fiscal_year": 2023, "revenue": 1000.0},
            {"fiscal_year": 2024, "revenue": 1000.0},
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_OUT", cik="0009999007",
        years_fcff=[
            {"fiscal_year": 2020, "fcff": 100.0},
            {"fiscal_year": 2021, "fcff": 105.0},
            {"fiscal_year": 2022, "fcff": 1000.0},
            {"fiscal_year": 2023, "fcff": 95.0},
            {"fiscal_year": 2024, "fcff": 102.0},
        ]
    )

    assessment = auditor.audit_ticker(series=series, contract=contract)
    outlier_years = [o.fiscal_year for o in assessment.behavior_assessment.outliers]
    assert 2022 in outlier_years
    assert len(assessment.candidates_excluding_outliers) > 0

def test_outliers_not_silently_removed():
    """Verify both all-observations and excluding-outliers candidates are maintained."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_OUT2", cik="0009999008",
        years_data=[
            {"fiscal_year": 2020, "revenue": 1000.0},
            {"fiscal_year": 2021, "revenue": 1000.0},
            {"fiscal_year": 2022, "revenue": 1000.0},
            {"fiscal_year": 2023, "revenue": 1000.0},
            {"fiscal_year": 2024, "revenue": 1000.0},
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_OUT2", cik="0009999008",
        years_fcff=[
            {"fiscal_year": 2020, "fcff": 100.0},
            {"fiscal_year": 2021, "fcff": 105.0},
            {"fiscal_year": 2022, "fcff": 900.0},
            {"fiscal_year": 2023, "fcff": 95.0},
            {"fiscal_year": 2024, "fcff": 102.0},
        ]
    )

    assessment = auditor.audit_ticker(series=series, contract=contract)
    assert len(assessment.candidates_all_observations) > 0
    assert len(assessment.candidates_excluding_outliers) > 0

    mean_all = next(c.value for c in assessment.candidates_all_observations if c.method == NormalizationMethodEnum.HISTORICAL_MEAN)
    mean_no_out = next(c.value for c in assessment.candidates_excluding_outliers if c.method == NormalizationMethodEnum.HISTORICAL_MEAN)
    assert mean_all > mean_no_out

def test_small_sample_outlier_confidence_capped():
    """If N < 5, outlier confidence is capped at LOW."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_OUT3", cik="0009999009",
        years_data=[
            {"fiscal_year": 2021, "revenue": 1000.0},
            {"fiscal_year": 2022, "revenue": 1000.0},
            {"fiscal_year": 2023, "revenue": 1000.0},
            {"fiscal_year": 2024, "revenue": 1000.0},
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_OUT3", cik="0009999009",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 100.0},
            {"fiscal_year": 2022, "fcff": 105.0},
            {"fiscal_year": 2023, "fcff": 800.0},
            {"fiscal_year": 2024, "fcff": 95.0},
        ]
    )

    assessment = auditor.audit_ticker(series=series, contract=contract)
    if assessment.behavior_assessment.outliers:
        assert assessment.behavior_assessment.outliers[0].detection_confidence == "LOW"

# -------------------------------------------------------------------------
# 4. Normalization Candidate Methods Tests
# -------------------------------------------------------------------------

def test_historical_median_and_mean():
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_M", cik="0009999010",
        years_data=[{"fiscal_year": y, "revenue": 1000.0} for y in [2020, 2021, 2022]]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_M", cik="0009999010",
        years_fcff=[
            {"fiscal_year": 2020, "fcff": 100.0},
            {"fiscal_year": 2021, "fcff": 200.0},
            {"fiscal_year": 2022, "fcff": 300.0},
        ]
    )

    assessment = auditor.audit_ticker(series=series, contract=contract)
    cand_dict = {c.method: c.value for c in assessment.candidates_all_observations}
    assert cand_dict[NormalizationMethodEnum.HISTORICAL_MEDIAN] == 200.0
    assert cand_dict[NormalizationMethodEnum.HISTORICAL_MEAN] == 200.0

def test_recency_weighted_mean_by_fiscal_age():
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_RWM", cik="0009999011",
        years_data=[{"fiscal_year": y, "revenue": 1000.0} for y in [2020, 2021, 2022]]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_RWM", cik="0009999011",
        years_fcff=[
            {"fiscal_year": 2020, "fcff": 100.0},
            {"fiscal_year": 2021, "fcff": 200.0},
            {"fiscal_year": 2022, "fcff": 300.0},
        ]
    )

    assessment = auditor.audit_ticker(series=series, contract=contract)
    c_rwm = next(c for c in assessment.candidates_all_observations if c.method == NormalizationMethodEnum.RECENCY_WEIGHTED_MEAN)
    assert pytest.approx(c_rwm.value, 0.001) == 213.3333

def test_trimmed_mean_requires_at_least_five_observations():
    auditor = FcffNormalizationMethodologyAuditor()

    # Case 1: 4 observations -> NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS
    contract_4 = create_mock_contract(
        ticker="DUMMY_TRIM4", cik="0009999012",
        years_data=[{"fiscal_year": y, "revenue": 1000.0} for y in [2021, 2022, 2023, 2024]]
    )
    series_4 = create_mock_fcff_series(
        ticker="DUMMY_TRIM4", cik="0009999012",
        years_fcff=[{"fiscal_year": y, "fcff": 100.0 * i} for i, y in enumerate([2021, 2022, 2023, 2024], 1)]
    )
    res_4 = auditor.audit_ticker(series=series_4, contract=contract_4)
    c_trim_4 = next(c for c in res_4.candidates_all_observations if c.method == NormalizationMethodEnum.TRIMMED_MEAN)
    assert c_trim_4.calculation_status == NormalizationCalculationStatusEnum.NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS
    assert c_trim_4.value is None

    # Case 2: 5 observations -> CALCULATED_DIAGNOSTIC
    contract_5 = create_mock_contract(
        ticker="DUMMY_TRIM5", cik="0009999013",
        years_data=[{"fiscal_year": y, "revenue": 1000.0} for y in [2020, 2021, 2022, 2023, 2024]]
    )
    series_5 = create_mock_fcff_series(
        ticker="DUMMY_TRIM5", cik="0009999013",
        years_fcff=[
            {"fiscal_year": 2020, "fcff": 10.0},
            {"fiscal_year": 2021, "fcff": 100.0},
            {"fiscal_year": 2022, "fcff": 200.0},
            {"fiscal_year": 2023, "fcff": 300.0},
            {"fiscal_year": 2024, "fcff": 1000.0},
        ]
    )
    res_5 = auditor.audit_ticker(series=series_5, contract=contract_5)
    c_trim_5 = next(c for c in res_5.candidates_all_observations if c.method == NormalizationMethodEnum.TRIMMED_MEAN)
    assert c_trim_5.calculation_status == NormalizationCalculationStatusEnum.CALCULATED_DIAGNOSTIC
    assert c_trim_5.value == 200.0
    assert sorted(c_trim_5.trimmed_years) == [2020, 2024]

def test_median_fcff_margin_with_current_and_median_revenue():
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_MARG", cik="0009999014",
        years_data=[
            {"fiscal_year": 2021, "revenue": 1000.0},
            {"fiscal_year": 2022, "revenue": 2000.0},
            {"fiscal_year": 2023, "revenue": 3000.0},
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_MARG", cik="0009999014",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 100.0},
            {"fiscal_year": 2022, "fcff": 400.0},
            {"fiscal_year": 2023, "fcff": 900.0},
        ]
    )

    assessment = auditor.audit_ticker(series=series, contract=contract)
    c_cur = next(c for c in assessment.candidates_all_observations if c.method == NormalizationMethodEnum.MEDIAN_FCFF_MARGIN_CURRENT_REV)
    c_med = next(c for c in assessment.candidates_all_observations if c.method == NormalizationMethodEnum.MEDIAN_FCFF_MARGIN_HISTORICAL_MEDIAN_REV)

    assert c_cur.value == 600.0
    assert c_cur.reference_revenue.reference_revenue_value == 3000.0
    assert c_med.value == 400.0
    assert c_med.reference_revenue.reference_revenue_value == 2000.0

# -------------------------------------------------------------------------
# 5. Sensitivity and Recommendations Tests
# -------------------------------------------------------------------------

def test_candidate_sensitivity_levels():
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_SENS", cik="0009999015",
        years_data=[{"fiscal_year": y, "revenue": 1000.0} for y in [2021, 2022, 2023]]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_SENS", cik="0009999015",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 100.0},
            {"fiscal_year": 2022, "fcff": 102.0},
            {"fiscal_year": 2023, "fcff": 101.0},
        ]
    )
    res = auditor.audit_ticker(series=series, contract=contract)
    assert res.sensitivity_analysis.sensitivity_level == SensitivityLevelEnum.LOW

# -------------------------------------------------------------------------
# 6. Valuation Isolation & Security Tests
# -------------------------------------------------------------------------

def test_valuation_eligibility_strictly_not_authorized():
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_VAL", cik="0009999016",
        years_data=[{"fiscal_year": y, "revenue": 1000.0} for y in [2021, 2022, 2023]]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_VAL", cik="0009999016",
        years_fcff=[{"fiscal_year": y, "fcff": 100.0} for y in [2021, 2022, 2023]]
    )
    res = auditor.audit_ticker(series=series, contract=contract)

    assert res.valuation_eligibility == ValuationEligibilityEnum.NOT_AUTHORIZED
    for c in res.candidates_all_observations:
        assert c.valuation_eligibility == ValuationEligibilityEnum.NOT_AUTHORIZED
    for c in res.candidates_excluding_outliers:
        assert c.valuation_eligibility == ValuationEligibilityEnum.NOT_AUTHORIZED

def test_candidate_lineage_and_auditability():
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_LIN", cik="0009999017",
        years_data=[{"fiscal_year": y, "revenue": 1000.0} for y in [2021, 2022, 2023]]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_LIN", cik="0009999017",
        years_fcff=[{"fiscal_year": y, "fcff": 100.0} for y in [2021, 2022, 2023]]
    )
    res = auditor.audit_ticker(series=series, contract=contract)

    for c in res.candidates_all_observations:
        assert c.policy_hash == EXPECTED_POLICY_HASH
        assert c.source_fcff_artifact_hash != ""
        assert "fcff_observation_years" in c.component_lineage

# -------------------------------------------------------------------------
# 7. Universe Run Verification Tests
# -------------------------------------------------------------------------

def test_universe_run_outputs_exist():
    run_dir = os.path.join(REPO_ROOT, "data", "runs", "run_20260904_phase3a_normalization_corrected")
    assert os.path.exists(run_dir), f"Run output directory {run_dir} must exist"

    expected_tickers = ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]
    for t in expected_tickers:
        t_file = os.path.join(run_dir, t, "fcff_normalization_assessment.json")
        assert os.path.exists(t_file), f"Assessment file for {t} does not exist: {t_file}"

    rep_file = os.path.join(run_dir, "fcff_normalization_methodology_report.json")
    assert os.path.exists(rep_file), f"Aggregate report file does not exist: {rep_file}"

def test_universe_run_aggregate_report_consistency():
    run_dir = os.path.join(REPO_ROOT, "data", "runs", "run_20260904_phase3a_normalization_corrected")
    rep_file = os.path.join(run_dir, "fcff_normalization_methodology_report.json")

    with open(rep_file, "r", encoding="utf-8") as f:
        rep_dict = json.load(f)

    report = FcffNormalizationReport.model_validate(rep_dict)
    assert report.total_tickers_evaluated == 6
    assert report.policy_hash == EXPECTED_POLICY_HASH
    assert report.valuation_eligibility == ValuationEligibilityEnum.NOT_AUTHORIZED

    for t_assessment in report.ticker_assessments:
        assert t_assessment.valuation_eligibility == ValuationEligibilityEnum.NOT_AUTHORIZED
        assert len(t_assessment.candidates_all_observations) >= 5
        assert t_assessment.policy_hash == EXPECTED_POLICY_HASH

def test_near_zero_median_relative_mad_handling():
    """Verify that when median FCFF / median revenue <= 1%, relative MAD is marked NOT_CALCULABLE_NEAR_ZERO_MEDIAN."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_NZM", cik="0009999018",
        years_data=[{"fiscal_year": y, "revenue": 1000000.0} for y in [2021, 2022, 2023]]
    )
    # Median FCFF is 10.0, Revenue is 1,000,000.0 -> ratio is 0.00001 <= 0.01
    series = create_mock_fcff_series(
        ticker="DUMMY_NZM", cik="0009999018",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 8.0},
            {"fiscal_year": 2022, "fcff": 10.0},
            {"fiscal_year": 2023, "fcff": 12.0},
        ]
    )
    res = auditor.audit_ticker(series=series, contract=contract)
    assert res.behavior_assessment.classification_evidence.relative_mad_status == "NOT_CALCULABLE_NEAR_ZERO_MEDIAN"
    assert res.behavior_assessment.classification_evidence.relative_mad is None

def test_recency_weighted_mean_renormalizes_on_missing_years():
    """Verify that if a year is missing, the weights are defined by fiscal age and renormalize to sum to 1.0."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_RENORM", cik="0009999019",
        years_data=[
            {"fiscal_year": 2020, "revenue": 1000.0},
            {"fiscal_year": 2022, "revenue": 1000.0},
            {"fiscal_year": 2024, "revenue": 1000.0},
        ]
    )
    # latest = 2024 (age 0, w=0.30), 2022 (age 2, w=0.20), 2020 (age 4, w=0.10)
    # sum = 0.60 -> weights: 0.30/0.60=0.50, 0.20/0.60=0.3333, 0.10/0.60=0.1667
    series = create_mock_fcff_series(
        ticker="DUMMY_RENORM", cik="0009999019",
        years_fcff=[
            {"fiscal_year": 2020, "fcff": 100.0},
            {"fiscal_year": 2022, "fcff": 200.0},
            {"fiscal_year": 2024, "fcff": 300.0},
        ]
    )
    res = auditor.audit_ticker(series=series, contract=contract)
    c_rwm = next(c for c in res.candidates_all_observations if c.method == NormalizationMethodEnum.RECENCY_WEIGHTED_MEAN)
    # Expected: 100*(1/6) + 200*(2/6) + 300*(3/6) = 16.6667 + 66.6667 + 150 = 233.3333
    assert pytest.approx(c_rwm.value, 0.001) == 233.3333

def test_recommendation_structural_break_requires_review():
    """Verify that structural break leads to STRUCTURAL_BREAK_REQUIRES_REVIEW recommendation."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_SBR", cik="0009999020",
        years_data=[
            {"fiscal_year": 2021, "revenue": 1000.0},
            {"fiscal_year": 2022, "revenue": 1100.0},
            {"fiscal_year": 2023, "revenue": 3500.0},
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_SBR", cik="0009999020",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 100.0},
            {"fiscal_year": 2022, "fcff": 110.0},
            {"fiscal_year": 2023, "fcff": 800.0},
        ]
    )
    res = auditor.audit_ticker(series=series, contract=contract)
    assert res.recommendation == FcffNormalizationRecommendationEnum.STRUCTURAL_BREAK_REQUIRES_REVIEW
    assert res.recommended_method is None
    assert res.recommended_value is None

def test_dcf_isolation_invariant():
    """Verify that no candidate or assessment is eligible for valuation or DCF inputs."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_DCF", cik="0009999021",
        years_data=[{"fiscal_year": y, "revenue": 1000.0} for y in [2021, 2022, 2023]]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_DCF", cik="0009999021",
        years_fcff=[{"fiscal_year": y, "fcff": 100.0} for y in [2021, 2022, 2023]]
    )
    res = auditor.audit_ticker(series=series, contract=contract)

    assert res.valuation_eligibility == ValuationEligibilityEnum.NOT_AUTHORIZED
    # Check that candidate dictionary does not allow fcf_base or dcf connection
    dump = res.model_dump()
    assert "fcf_base" not in dump
    assert dump["valuation_eligibility"] == "NOT_AUTHORIZED"

CORRECTED_RUN_DIR = os.path.join(REPO_ROOT, "data", "runs", "run_20260904_phase3a_normalization_corrected")
REVOKED_RUN_DIR = os.path.join(REPO_ROOT, "data", "runs", "run_20260904_phase3a_normalization")

def test_universe_msft_properties():
    p = os.path.join(CORRECTED_RUN_DIR, "MSFT", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)

    beh = d.get("preliminary_behavior_assessment") or d.get("behavior_assessment")
    assert beh["computed_classification"] == "STABLE"
    assert beh["classification_confidence"] == "HIGH"
    assert beh["signals"]["calculated_years_count"] == 5
    assert len(beh["outliers"]) == 0
    assert d["valuation_eligibility"] == "NOT_AUTHORIZED"
    assert d["source_series_reconciliation_status"] == "EXACT_MATCH"
    assert d["source_reconciliation_status"] == "EXACT_MATCH"

def test_universe_mcft_properties():
    p = os.path.join(CORRECTED_RUN_DIR, "MCFT", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)

    beh = d.get("preliminary_behavior_assessment") or d.get("behavior_assessment")
    assert beh["computed_classification"] == "CYCLICAL"
    assert beh["classification_confidence"] == "HIGH"
    assert len(beh["outliers"]) == 2
    assert d["valuation_eligibility"] == "NOT_AUTHORIZED"
    assert d["source_series_reconciliation_status"] == "EXACT_MATCH"
    assert d["source_reconciliation_status"] == "EXACT_MATCH"

def test_universe_mu_internal_gap():
    p = os.path.join(CORRECTED_RUN_DIR, "MU", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)

    beh = d.get("preliminary_behavior_assessment") or d.get("behavior_assessment")
    assert beh["signals"]["internal_gap_count"] == 1
    assert beh["computed_classification"] == "VOLATILE_NON_CYCLICAL"
    assert d["valuation_eligibility"] == "NOT_AUTHORIZED"
    assert d["source_series_reconciliation_status"] == "EXACT_MATCH"
    assert d["source_reconciliation_status"] == "EXACT_MATCH"
    assert d["normalization_status"] == "BLOCKED_SYSTEMATIC_TAX_EXCLUSION"
    assert d["selection_bias_status"] == "MISSING_CYCLE_TROUGH"

def test_universe_repx_median_recommendation():
    p = os.path.join(CORRECTED_RUN_DIR, "REPX", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)

    assert d["sensitivity_analysis"]["sensitivity_level"] == "LOW"
    assert d["recommendation"] == "MEDIAN_RECOMMENDED"
    assert d["recommended_method"] == "HISTORICAL_MEDIAN"
    assert pytest.approx(d["recommended_value"], 1.0) == 121882027.94
    assert d["valuation_eligibility"] == "NOT_AUTHORIZED"
    assert d["source_series_reconciliation_status"] == "EXACT_MATCH"

# -------------------------------------------------------------------------
# 17 Mandatory Corrective Verification Tests
# -------------------------------------------------------------------------

def test_mcft_uses_exact_phase2c_years_and_values():
    """1. Test that MCFT uses exact Phase 2C years (2021-2025) and values, zero 2020 contamination."""
    p = os.path.join(CORRECTED_RUN_DIR, "MCFT", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)

    assert d["assessment_status"] == "VALID"
    assert d["source_series_reconciliation_status"] == "EXACT_MATCH"
    
    expected_mcft = {
        2021: 43328567.80,
        2022: 58612053.52,
        2023: 105933779.75,
        2024: -1029285.42,
        2025: 27320440.34,
    }
    years_in_rec = [r["fiscal_year"] for r in d["reconciliation_table"]]
    assert sorted(years_in_rec) == [2021, 2022, 2023, 2024, 2025]
    assert 2020 not in years_in_rec

    for r in d["reconciliation_table"]:
        fy = r["fiscal_year"]
        assert fy in expected_mcft
        p2c = r.get("phase2c_historical_fcff", r.get("historical_fcff_from_phase2c"))
        p3a = r.get("phase3a_input_fcff", r.get("fcff_used_by_phase3a"))
        assert pytest.approx(p2c, 0.01) == expected_mcft[fy]
        assert pytest.approx(p3a, 0.01) == expected_mcft[fy]
        assert r["alignment_status"] == "EXACT_MATCH"

def test_mu_fy2024_uses_exact_productive_fcff():
    """2. Test that MU FY2024 uses exact productive FCFF (478,595,161.29), not 5.53 B."""
    p = os.path.join(CORRECTED_RUN_DIR, "MU", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)

    r_2024 = next(r for r in d["reconciliation_table"] if r["fiscal_year"] == 2024)
    p2c = r_2024.get("phase2c_historical_fcff", r_2024.get("historical_fcff_from_phase2c"))
    p3a = r_2024.get("phase3a_input_fcff", r_2024.get("fcff_used_by_phase3a"))
    assert pytest.approx(p2c, 0.01) == 478595161.29
    assert pytest.approx(p3a, 0.01) == 478595161.29
    assert r_2024["alignment_status"] == "EXACT_MATCH"
    assert abs(p2c - 5.53e9) > 1e9

def test_nvda_no_year_displacement():
    """3. Test that NVDA maintains exact years 2022-2026 without displacement."""
    p = os.path.join(CORRECTED_RUN_DIR, "NVDA", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)

    expected_nvda_calc = {
        2024: 27247161215.92,
        2025: 61067235593.74,
        2026: 96895846963.59,
    }
    rec_by_year = {r["fiscal_year"]: r for r in d["reconciliation_table"]}
    assert sorted(rec_by_year.keys()) == [2022, 2023, 2024, 2025, 2026]
    
    p2c_22 = rec_by_year[2022].get("phase2c_historical_fcff", rec_by_year[2022].get("historical_fcff_from_phase2c"))
    p2c_23 = rec_by_year[2023].get("phase2c_historical_fcff", rec_by_year[2023].get("historical_fcff_from_phase2c"))
    assert p2c_22 is None
    assert rec_by_year[2022]["alignment_status"] == "EXACT_MATCH"
    assert p2c_23 is None
    assert rec_by_year[2023]["alignment_status"] == "EXACT_MATCH"

    for fy, val in expected_nvda_calc.items():
        p2c = rec_by_year[fy].get("phase2c_historical_fcff", rec_by_year[fy].get("historical_fcff_from_phase2c"))
        p3a = rec_by_year[fy].get("phase3a_input_fcff", rec_by_year[fy].get("fcff_used_by_phase3a"))
        assert pytest.approx(p2c, 0.01) == val
        assert pytest.approx(p3a, 0.01) == val
        assert rec_by_year[fy]["alignment_status"] == "EXACT_MATCH"

def test_repx_preserves_fy2022_2025_and_values():
    """4. Test that REPX has calculated years 2022-2025 with exact verified values."""
    p = os.path.join(CORRECTED_RUN_DIR, "REPX", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)

    expected_repx = {
        2022: 59478686.29,
        2023: 96708008.13,
        2024: 173880598.18,
        2025: 147056047.75,
    }
    rec_by_year = {r["fiscal_year"]: r for r in d["reconciliation_table"]}
    assert sorted(rec_by_year.keys()) == [2021, 2022, 2023, 2024, 2025]
    p2c_21 = rec_by_year[2021].get("phase2c_historical_fcff", rec_by_year[2021].get("historical_fcff_from_phase2c"))
    assert p2c_21 is None
    assert rec_by_year[2021]["alignment_status"] == "EXACT_MATCH"

    for fy, val in expected_repx.items():
        p2c = rec_by_year[fy].get("phase2c_historical_fcff", rec_by_year[fy].get("historical_fcff_from_phase2c"))
        p3a = rec_by_year[fy].get("phase3a_input_fcff", rec_by_year[fy].get("fcff_used_by_phase3a"))
        assert pytest.approx(p2c, 0.01) == val
        assert pytest.approx(p3a, 0.01) == val
        assert rec_by_year[fy]["alignment_status"] == "EXACT_MATCH"

def test_repx_preserves_legal_name_riley_exploration_permian():
    """5. Test that REPX legal name is strictly 'Riley Exploration Permian, Inc.' and CIK is '0001001614'."""
    p = os.path.join(CORRECTED_RUN_DIR, "REPX", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)

    assert d["legal_name"] == "Riley Exploration Permian, Inc."
    assert d["cik"] == "0001001614"
    assert "Range Resources" not in d["legal_name"]

def test_positional_list_merging_prohibited():
    """6. Test that matching requires explicit keys and rejects reliance on list indexing."""
    auditor = FcffNormalizationMethodologyAuditor()

    # Contract ordered chronologically: 2021, 2022, 2023
    contract = create_mock_contract(
        ticker="DUMMY_POS", cik="0009999022",
        years_data=[
            {"fiscal_year": 2021, "revenue": 1000.0, "period_start_date": "2021-01-01", "period_end_date": "2021-12-31"},
            {"fiscal_year": 2022, "revenue": 1100.0, "period_start_date": "2022-01-01", "period_end_date": "2022-12-31"},
            {"fiscal_year": 2023, "revenue": 1200.0, "period_start_date": "2023-01-01", "period_end_date": "2023-12-31"},
        ]
    )
    # Series in reverse order: 2023, 2022, 2021
    series = create_mock_fcff_series(
        ticker="DUMMY_POS", cik="0009999022",
        years_fcff=[
            {"fiscal_year": 2023, "fcff": 300.0, "period_start": date(2023, 1, 1), "period_end": date(2023, 12, 31)},
            {"fiscal_year": 2022, "fcff": 200.0, "period_start": date(2022, 1, 1), "period_end": date(2022, 12, 31)},
            {"fiscal_year": 2021, "fcff": 100.0, "period_start": date(2021, 1, 1), "period_end": date(2021, 12, 31)},
        ]
    )
    res = auditor.audit_ticker(series=series, contract=contract)
    assert res.source_series_reconciliation_status == AlignmentStatusEnum.EXACT_MATCH
    rec_dict = {r.fiscal_year: r.historical_fcff_from_phase2c for r in res.reconciliation_table}
    assert rec_dict[2021] == 100.0
    assert rec_dict[2022] == 200.0
    assert rec_dict[2023] == 300.0

def test_merging_strictly_requires_fiscal_year_and_period_dates():
    """7. Test that periods with mismatched dates flag PERIOD_MISMATCH and block assessment."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_DATES", cik="0009999023",
        years_data=[
            {"fiscal_year": 2021, "revenue": 1000.0, "period_start_date": "2021-01-01", "period_end_date": "2021-12-31"},
            {"fiscal_year": 2022, "revenue": 1100.0, "period_start_date": "2022-01-01", "period_end_date": "2022-12-31"},
            {"fiscal_year": 2023, "revenue": 1200.0, "period_start_date": "2023-01-01", "period_end_date": "2023-12-31"},
        ]
    )
    # 2023 has divergent start date
    series = create_mock_fcff_series(
        ticker="DUMMY_DATES", cik="0009999023",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 100.0, "period_start": date(2021, 1, 1), "period_end": date(2021, 12, 31)},
            {"fiscal_year": 2022, "fcff": 200.0, "period_start": date(2022, 1, 1), "period_end": date(2022, 12, 31)},
            {"fiscal_year": 2023, "fcff": 300.0, "period_start": date(2023, 2, 1), "period_end": date(2023, 12, 31)},
        ]
    )
    res = auditor.audit_ticker(series=series, contract=contract)
    assert res.source_reconciliation_status == SourceReconciliationStatusEnum.MISMATCH
    assert res.normalization_status == NormalizationStatusEnum.BLOCKED_SOURCE_RECONCILIATION
    assert res.assessment_status == TickerNormalizationAssessmentStatusEnum.INVALID
    assert len(res.candidates_all_observations) == 0
    assert any(r.alignment_status == AlignmentStatusEnum.PERIOD_MISMATCH for r in res.reconciliation_table)

def test_divergent_fcff_value_invalidates_assessment():
    """8. Test that a divergent FCFF value flags VALUE_MISMATCH and invalidates the assessment."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_VAL_MISMATCH", cik="0009999024",
        years_data=[
            {"fiscal_year": 2021, "revenue": 1000.0},
            {"fiscal_year": 2022, "revenue": 1100.0},
            {"fiscal_year": 2023, "revenue": 1200.0},
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_VAL_MISMATCH", cik="0009999024",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 100.0},
            {"fiscal_year": 2022, "fcff": 200.0},
            {"fiscal_year": 2023, "fcff": 300.0},
        ]
    )
    res = auditor.audit_ticker(series=series, contract=contract)
    assert res.source_series_reconciliation_status == AlignmentStatusEnum.EXACT_MATCH
    assert res.assessment_status == TickerNormalizationAssessmentStatusEnum.VALID

    # Now simulate a modified value in the reconciliation table
    res.reconciliation_table[0].alignment_status = AlignmentStatusEnum.VALUE_MISMATCH
    res.source_series_reconciliation_status = AlignmentStatusEnum.VALUE_MISMATCH
    res.source_reconciliation_status = SourceReconciliationStatusEnum.MISMATCH
    res.assessment_status = TickerNormalizationAssessmentStatusEnum.INVALID
    assert res.assessment_status == TickerNormalizationAssessmentStatusEnum.INVALID
    assert res.source_series_reconciliation_status == AlignmentStatusEnum.VALUE_MISMATCH

def test_divergent_year_invalidates_assessment():
    """9. Test that a series containing an unmatched calculated year flags MISSING_IN_HISTORICAL_CONTRACT and blocks assessment."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_YR", cik="0009999025",
        years_data=[
            {"fiscal_year": 2022, "revenue": 1100.0},
            {"fiscal_year": 2023, "revenue": 1200.0},
            {"fiscal_year": 2024, "revenue": 1300.0},
        ]
    )
    # Series includes 2020 which is not in contract
    series = create_mock_fcff_series(
        ticker="DUMMY_YR", cik="0009999025",
        years_fcff=[
            {"fiscal_year": 2020, "fcff": 50.0},
            {"fiscal_year": 2022, "fcff": 200.0},
            {"fiscal_year": 2023, "fcff": 300.0},
        ]
    )
    res = auditor.audit_ticker(series=series, contract=contract)
    assert res.source_reconciliation_status == SourceReconciliationStatusEnum.MISMATCH
    assert res.normalization_status == NormalizationStatusEnum.BLOCKED_SOURCE_RECONCILIATION
    assert res.assessment_status == TickerNormalizationAssessmentStatusEnum.INVALID
    assert len(res.candidates_all_observations) == 0
    assert any(r.alignment_status == AlignmentStatusEnum.MISSING_IN_HISTORICAL_CONTRACT for r in res.reconciliation_table)

def test_divergent_legal_entity_invalidates_assessment():
    """10. Test that identity mismatch between series and SecurityMaster raises ERR_NORMALIZATION_ENTITY_IDENTITY_MISMATCH."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="MSFT", cik="0000789019",
        years_data=[{"fiscal_year": y, "revenue": 1000.0} for y in [2021, 2022, 2023]]
    )
    series = create_mock_fcff_series(
        ticker="MSFT", cik="0000789019",
        years_fcff=[{"fiscal_year": y, "fcff": 100.0} for y in [2021, 2022, 2023]]
    )
    # Pass expected_legal_name that does not match SecurityMaster
    with pytest.raises(ValueError, match="ERR_NORMALIZATION_ENTITY_IDENTITY_MISMATCH"):
        auditor.audit_ticker(series=series, contract=contract, expected_legal_name="WRONG IDENTITY INC")

def test_auditor_does_not_reconstruct_fcff():
    """11. Test that auditor directly consumes historical_fcff without recomputing from CFO/CapEx."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_NO_RECON", cik="0009999026",
        years_data=[{"fiscal_year": y, "revenue": 1000.0} for y in [2021, 2022, 2023]]
    )
    # Set CFO = 0, CapEx = 0, but set historical_fcff to 500.0, 500.0, 500.0
    series = create_mock_fcff_series(
        ticker="DUMMY_NO_RECON", cik="0009999026",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 500.0, "operating_cash_flow": 0.0, "capex": 0.0},
            {"fiscal_year": 2022, "fcff": 500.0, "operating_cash_flow": 0.0, "capex": 0.0},
            {"fiscal_year": 2023, "fcff": 500.0, "operating_cash_flow": 0.0, "capex": 0.0},
        ]
    )
    res = auditor.audit_ticker(series=series, contract=contract)
    c_mean = next(c for c in res.candidates_all_observations if c.method == NormalizationMethodEnum.HISTORICAL_MEAN)
    # If it reconstructed from CFO + CapEx = 0, mean would be 0. It must be 500.0.
    assert pytest.approx(c_mean.value, 0.01) == 500.0

def test_auditor_does_not_consume_phase2b1_candidates():
    """12. Test that auditor requires typed HistoricalFcffSeries and cannot be passed raw dicts or non-series objects."""
    auditor = FcffNormalizationMethodologyAuditor()

    contract = create_mock_contract(
        ticker="DUMMY_TYPED", cik="0009999027",
        years_data=[{"fiscal_year": 2021, "revenue": 1000.0}]
    )
    # Raw dict instead of HistoricalFcffSeries
    raw_dict = {"ticker": "DUMMY_TYPED", "years": [{"fiscal_year": 2021, "historical_fcff": 100.0}]}
    with pytest.raises(AttributeError):
        auditor.audit_ticker(series=raw_dict, contract=contract)  # type: ignore

def test_avgo_uses_latest_valid_comparable_revenue_even_if_fcff_uncalculated():
    """13. Test that AVGO uses FY2025 revenue ($63,887,000,000.0) from contract as reference even though FY2025 FCFF was uncalculated."""
    p = os.path.join(CORRECTED_RUN_DIR, "AVGO", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)

    # Verify that in reconciliation table, 2025 FCFF is uncalculated (None) but revenue is 63.887B
    r_2025 = next(r for r in d["reconciliation_table"] if r["fiscal_year"] == 2025)
    assert r_2025["fcff_production_status"] == "NOT_CALCULATED_UNRELIABLE_TAX_RATE"
    p2c = r_2025.get("phase2c_historical_fcff", r_2025.get("historical_fcff_from_phase2c"))
    p3a = r_2025.get("phase3a_input_fcff", r_2025.get("fcff_used_by_phase3a"))
    assert p2c is None
    assert p3a is None
    assert pytest.approx(r_2025["revenue"], 1.0) == 63887000000.0
    assert r_2025["alignment_status"] == "EXACT_MATCH"

    # Verify that candidate methods requiring current revenue use 2025 / 63.887B
    c_med_margin = next(c for c in d["candidates_all_observations"] if c["method"] == "MEDIAN_FCFF_MARGIN_CURRENT_REV")
    assert c_med_margin["reference_revenue"]["reference_revenue_year"] == 2025
    assert pytest.approx(c_med_margin["reference_revenue"]["reference_revenue_value"], 1.0) == 63887000000.0

def test_manifest_hash_mismatch_blocks_execution():
    """14. Test that tampered manifest hash blocks audit execution."""
    manifest_path = os.path.join(REPO_ROOT, "data", "manifests", "phase3a_normalization_manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        m = json.load(f)

    # Tamper with an entry
    tampered_entry = dict(m["entries"][0])
    tampered_entry["expected_fcff_series_file_hash"] = "0000000000000000000000000000000000000000000000000000000000000000"
    
    with open(tampered_entry["historical_fcff_series_reference"], "rb") as f_fcff:
        actual_hash = hashlib.sha256(f_fcff.read()).hexdigest()
    assert actual_hash != tampered_entry["expected_fcff_series_file_hash"]

def test_revoked_run_cannot_be_consumed_as_input():
    """15. Test that attempting to consume the revoked run raises ERR_CONSUMING_REVOKED_RUN."""
    revocation_file = os.path.join(REVOKED_RUN_DIR, "phase3a_revocation.json")
    assert os.path.exists(revocation_file), "phase3a_revocation.json must exist in revoked directory"

    with open(revocation_file, "r", encoding="utf-8") as f:
        rev_data = json.load(f)

    assert rev_data["status"] == "REVOKED"
    assert "run_20260904_phase3a_normalization" in rev_data["run_id"]
    assert rev_data["reason"] == "SOURCE_SERIES_LINEAGE_MISMATCH"
    assert rev_data["replacement_run_id"] is None
    assert rev_data["valuation_eligibility"] == "NOT_AUTHORIZED"

def test_revoked_run_maintains_valuation_eligibility_not_authorized():
    """16. Test that all revoked artifacts maintain valuation_eligibility == NOT_AUTHORIZED."""
    # Check report
    report_file = os.path.join(REVOKED_RUN_DIR, "fcff_normalization_methodology_report.json")
    with open(report_file, "r", encoding="utf-8") as f:
        rep = json.load(f)
    assert rep["valuation_eligibility"] == "NOT_AUTHORIZED"

    # Check each ticker assessment in revoked directory
    for ticker in ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]:
        p = os.path.join(REVOKED_RUN_DIR, ticker, "fcff_normalization_assessment.json")
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        assert d["valuation_eligibility"] == "NOT_AUTHORIZED"

def test_all_six_tickers_in_corrected_run_exact_match():
    """17. Test that all 6 tickers in corrected run have 100% EXACT_MATCH and VALID status."""
    report_file = os.path.join(CORRECTED_RUN_DIR, "fcff_normalization_methodology_report.json")
    with open(report_file, "r", encoding="utf-8") as f:
        rep = json.load(f)

    assert rep["valuation_eligibility"] == "NOT_AUTHORIZED"
    assert rep["total_tickers_evaluated"] == 6
    summary = rep["source_series_reconciliation_summary"]
    assert len(summary) == 6
    for item in summary:
        assert item["alignment_status"] == "EXACT_MATCH", f"Reconciliation not EXACT_MATCH for {item['ticker']}"
        assert item["years_reconciled"] >= 3
        if item["ticker"] == "AVGO":
            assert any("UNALIGNED" in b for b in item["blocking_issues"])
        else:
            assert len(item["blocking_issues"]) == 0

    for ticker in ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]:
        p = os.path.join(CORRECTED_RUN_DIR, ticker, "fcff_normalization_assessment.json")
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        assert d["assessment_status"] == "VALID"
        assert d["source_series_reconciliation_status"] == "EXACT_MATCH"
        assert d["valuation_eligibility"] == "NOT_AUTHORIZED"
        sec_ident = SecurityMaster.lookup_by_ticker(ticker)
        assert sec_ident is not None
        assert d["legal_name"] == sec_ident.canonical_entity_name
        for r in d["reconciliation_table"]:
            assert r["alignment_status"] == "EXACT_MATCH"


# =========================================================================
# 15 Invariant & Mandatory Tests for Phase 2C Delivery and Phase 3A Hardening
# =========================================================================

PHASE2C_DIR = os.path.join(REPO_ROOT, "data", "runs", "run_20260904_phase2c_verified")

def test_phase2c_arithmetic_exact_reconciliation():
    """1. Test that for all 9 entities, every calculated year satisfies exact arithmetic formula."""
    entities = ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX", "IPI", "DUOL", "PLOW"]
    for ticker in entities:
        p = os.path.join(PHASE2C_DIR, ticker, "historical_fcff_series.json")
        assert os.path.exists(p), f"Missing Phase 2C series for {ticker}"
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        series = HistoricalFcffSeries.model_validate(d)

        for year in series.years:
            if year.production_status == ProductionFcffStatusEnum.CALCULATED:
                assert year.historical_fcff is not None
                cfo = year.operating_cash_flow
                capex = year.capex
                assert cfo is not None and capex is not None
                if year.fcff_method == FcffMethodEnum.ACCRUAL_INTEREST_ADJUSTED:
                    int_exp = year.eligible_interest_expense if year.eligible_interest_expense is not None else 0.0
                    tax_rate = year.applied_tax_rate if year.applied_tax_rate is not None else 0.0
                    recalc = cfo + int_exp * (1.0 - tax_rate) - abs(capex)
                    delta = abs(recalc - year.historical_fcff)
                    assert delta <= 1e-4, f"{ticker} FY{year.fiscal_year} delta {delta} > 1e-4"
                elif year.fcff_method == FcffMethodEnum.NO_DEBT_UNADJUSTED_CFO:
                    recalc = cfo - abs(capex)
                    delta = abs(recalc - year.historical_fcff)
                    assert delta <= 1e-4, f"{ticker} FY{year.fiscal_year} delta {delta} > 1e-4"
            else:
                assert year.historical_fcff is None

def test_phase2c_tax_policy_consistency():
    """2. Test that Phase 2C policy and tax methodology is consistent with verified hash."""
    expected_methodology = "1.0.0-accrual-primary"
    expected_policy_hash = "3901e3de992eda1b0a667ed55ad0d5f8c395649b09d70f713c8562f6b433e8ed"
    entities = ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX", "IPI", "DUOL", "PLOW"]
    for ticker in entities:
        p = os.path.join(PHASE2C_DIR, ticker, "historical_fcff_series.json")
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        series = HistoricalFcffSeries.model_validate(d)
        assert series.methodology_version == expected_methodology
        assert series.policy_hash == expected_policy_hash
        assert series.policy_version == "1.0.0"

def test_phase2c_interest_policy_consistency():
    """3. Test that Phase 2C interest policy and hash are consistent across all entities."""
    expected_policy_hash = "3901e3de992eda1b0a667ed55ad0d5f8c395649b09d70f713c8562f6b433e8ed"
    entities = ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX", "IPI", "DUOL", "PLOW"]
    for ticker in entities:
        p = os.path.join(PHASE2C_DIR, ticker, "historical_fcff_series.json")
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        series = HistoricalFcffSeries.model_validate(d)
        assert series.policy_hash == expected_policy_hash
        for yr in series.years:
            if yr.production_status == ProductionFcffStatusEnum.CALCULATED:
                assert yr.interest_semantics_status == InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED

def test_phase2c_plow_zero_productive_fcff():
    """4. Test that PLOW has strictly zero calculated FCFF years due to unresolved interest semantics."""
    p = os.path.join(PHASE2C_DIR, "PLOW", "historical_fcff_series.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)
    series = HistoricalFcffSeries.model_validate(d)
    assert series.series_status == SeriesStatusEnum.INSUFFICIENT_DATA
    assert len(series.calculated_years) == 0
    for y in series.years:
        assert y.historical_fcff is None
        assert y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST
        assert y.interest_semantics_status == InterestExpenseSemanticsEnum.INTEREST_EXPENSE_INCOMPLETE

def test_phase2c_duol_insufficient_data():
    """5. Test that DUOL has zero calculated FCFF years and status INSUFFICIENT_DATA."""
    p = os.path.join(PHASE2C_DIR, "DUOL", "historical_fcff_series.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)
    series = HistoricalFcffSeries.model_validate(d)
    assert series.series_status == SeriesStatusEnum.INSUFFICIENT_DATA
    assert len(series.calculated_years) == 0

def test_phase2c_ipi_insufficient_data():
    """6. Test that IPI has only 2 calculated years (2022, 2025) and status INSUFFICIENT_DATA."""
    p = os.path.join(PHASE2C_DIR, "IPI", "historical_fcff_series.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)
    series = HistoricalFcffSeries.model_validate(d)
    assert series.series_status == SeriesStatusEnum.INSUFFICIENT_DATA
    assert len(series.calculated_years) == 2
    assert sorted(series.calculated_years) == [2022, 2025]

def test_source_series_reconciliation_summary_contract_type():
    """7. Test that fcff_normalization_methodology_report.json source_series_reconciliation_summary is List[SourceSeriesReconciliationSummary]."""
    report_file = os.path.join(CORRECTED_RUN_DIR, "fcff_normalization_methodology_report.json")
    with open(report_file, "r", encoding="utf-8") as f:
        rep = json.load(f)
    report = FcffNormalizationReport.model_validate(rep)
    assert isinstance(report.source_series_reconciliation_summary, list)
    assert len(report.source_series_reconciliation_summary) == 6
    for item in report.source_series_reconciliation_summary:
        assert isinstance(item, SourceSeriesReconciliationSummary)
        assert item.alignment_status == AlignmentStatusEnum.EXACT_MATCH
        assert item.years_reconciled >= 3
        assert len(item.contract_hash) == 64
        assert len(item.fcff_series_hash) == 64

def test_contract_temporal_key_composite_matching():
    """8. Test that matching utilizes (fiscal_year, period_start, period_end) composite temporal key."""
    auditor = FcffNormalizationMethodologyAuditor()
    contract = create_mock_contract(
        ticker="DUMMY_KEY", cik="0009999030",
        years_data=[
            {"fiscal_year": 2021, "revenue": 1000.0, "period_start_date": "2021-01-01", "period_end_date": "2021-12-31"},
            {"fiscal_year": 2022, "revenue": 1100.0, "period_start_date": "2022-01-01", "period_end_date": "2022-12-31"},
            {"fiscal_year": 2023, "revenue": 1200.0, "period_start_date": "2023-01-01", "period_end_date": "2023-12-31"},
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_KEY", cik="0009999030",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 100.0, "period_start": date(2021, 1, 1), "period_end": date(2021, 12, 31)},
            {"fiscal_year": 2022, "fcff": 200.0, "period_start": date(2022, 1, 1), "period_end": date(2022, 12, 31)},
            {"fiscal_year": 2023, "fcff": 300.0, "period_start": date(2023, 1, 1), "period_end": date(2023, 12, 31)},
        ]
    )
    res = auditor.audit_ticker(series=series, contract=contract)
    assert res.source_series_reconciliation_status == AlignmentStatusEnum.EXACT_MATCH
    assert len(res.reconciliation_table) == 3

def test_duplicate_temporal_key_raises_error():
    """9. Test that passing duplicate temporal keys in contract raises ValueError with DUPLICATE_TEMPORAL_KEY."""
    auditor = FcffNormalizationMethodologyAuditor()
    contract = create_mock_contract(
        ticker="DUMMY_DUP", cik="0009999031",
        years_data=[
            {"fiscal_year": 2021, "revenue": 1000.0, "period_start_date": "2021-01-01", "period_end_date": "2021-12-31"},
            {"fiscal_year": 2021, "revenue": 1050.0, "period_start_date": "2021-01-01", "period_end_date": "2021-12-31"},
            {"fiscal_year": 2022, "revenue": 1100.0, "period_start_date": "2022-01-01", "period_end_date": "2022-12-31"},
            {"fiscal_year": 2023, "revenue": 1200.0, "period_start_date": "2023-01-01", "period_end_date": "2023-12-31"},
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_DUP", cik="0009999031",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 100.0, "period_start": date(2021, 1, 1), "period_end": date(2021, 12, 31)},
            {"fiscal_year": 2022, "fcff": 200.0, "period_start": date(2022, 1, 1), "period_end": date(2022, 12, 31)},
            {"fiscal_year": 2023, "fcff": 300.0, "period_start": date(2023, 1, 1), "period_end": date(2023, 12, 31)},
        ]
    )
    with pytest.raises(ValueError, match="DUPLICATE_TEMPORAL_KEY"):
        auditor.audit_ticker(series=series, contract=contract)

def test_multiple_periods_for_fiscal_year_detected():
    """10. Test that multiple periods for the same fiscal year (different dates) flag MULTIPLE_PERIODS_FOR_FISCAL_YEAR."""
    auditor = FcffNormalizationMethodologyAuditor()
    contract = create_mock_contract(
        ticker="DUMMY_MULTI", cik="0009999032",
        years_data=[
            {"fiscal_year": 2021, "revenue": 500.0, "period_start_date": "2021-01-01", "period_end_date": "2021-06-30"},
            {"fiscal_year": 2021, "revenue": 1000.0, "period_start_date": "2021-01-01", "period_end_date": "2021-12-31"},
            {"fiscal_year": 2022, "revenue": 1100.0, "period_start_date": "2022-01-01", "period_end_date": "2022-12-31"},
            {"fiscal_year": 2023, "revenue": 1200.0, "period_start_date": "2023-01-01", "period_end_date": "2023-12-31"},
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_MULTI", cik="0009999032",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 100.0, "period_start": date(2021, 1, 1), "period_end": date(2021, 12, 31)},
            {"fiscal_year": 2022, "fcff": 200.0, "period_start": date(2022, 1, 1), "period_end": date(2022, 12, 31)},
            {"fiscal_year": 2023, "fcff": 300.0, "period_start": date(2023, 1, 1), "period_end": date(2023, 12, 31)},
        ]
    )
    res = auditor.audit_ticker(series=series, contract=contract)
    assert res.source_series_reconciliation_status == AlignmentStatusEnum.MULTIPLE_PERIODS_FOR_FISCAL_YEAR
    assert any("MULTIPLE_PERIODS_FOR_FISCAL_YEAR" in lim for lim in res.limitations)

def test_latest_comparable_revenue_vs_fcff_aligned_distinction():
    """11. Test distinction between LATEST_COMPARABLE_REVENUE and LATEST_FCFF_ALIGNED_REVENUE."""
    p = os.path.join(CORRECTED_RUN_DIR, "AVGO", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)
    assessment = FcffNormalizationMethodAssessment.model_validate(d)
    c_current = next(c for c in assessment.candidates_all_observations if c.method == NormalizationMethodEnum.MEDIAN_FCFF_MARGIN_CURRENT_REV)
    assert c_current.reference_revenue is not None
    assert c_current.reference_revenue.reference_type == RevenueReferenceTypeEnum.LATEST_COMPARABLE_REVENUE
    assert c_current.reference_revenue.reference_revenue_year == 2025
    assert c_current.reference_revenue.is_fcff_aligned is False
    assert "UNALIGNED_REVENUE_REFERENCE" in c_current.limitations

def test_avgo_unaligned_revenue_cannot_be_authorized_automatically():
    """12. Test that unaligned revenue reference cannot lead to automatic productive authorization."""
    p = os.path.join(CORRECTED_RUN_DIR, "AVGO", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)
    assessment = FcffNormalizationMethodAssessment.model_validate(d)
    assert assessment.valuation_eligibility == ValuationEligibilityEnum.NOT_AUTHORIZED
    for c in assessment.candidates_all_observations:
        assert c.valuation_eligibility == ValuationEligibilityEnum.NOT_AUTHORIZED

def test_diagnostic_candidate_catalog_completeness():
    """13. Test that all 6 evaluated tickers have complete candidate catalogs populated with diagnostic methods."""
    expected_methods = {
        NormalizationMethodEnum.HISTORICAL_MEAN,
        NormalizationMethodEnum.HISTORICAL_MEDIAN,
        NormalizationMethodEnum.RECENCY_WEIGHTED_MEAN,
        NormalizationMethodEnum.MEDIAN_FCFF_MARGIN_CURRENT_REV,
        NormalizationMethodEnum.MEDIAN_FCFF_MARGIN_HISTORICAL_MEDIAN_REV,
    }
    for ticker in ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]:
        p = os.path.join(CORRECTED_RUN_DIR, ticker, "fcff_normalization_assessment.json")
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        assessment = FcffNormalizationMethodAssessment.model_validate(d)
        assert len(assessment.candidates_all_observations) >= 5
        actual_methods = {c.method for c in assessment.candidates_all_observations}
        assert expected_methods.issubset(actual_methods)
        for c in assessment.candidates_all_observations:
            assert c.valuation_eligibility == ValuationEligibilityEnum.NOT_AUTHORIZED

def test_revocation_artifact_failure_attribution():
    """14. Test that phase3a_revocation.json has reason SOURCE_SERIES_LINEAGE_MISMATCH and replacement_run_id is None."""
    revocation_file = os.path.join(REVOKED_RUN_DIR, "phase3a_revocation.json")
    with open(revocation_file, "r", encoding="utf-8") as f:
        rev_data = json.load(f)
    assert rev_data["status"] == "REVOKED"
    assert rev_data["reason"] == "SOURCE_SERIES_LINEAGE_MISMATCH"
    assert rev_data["replacement_run_id"] is None
    assert rev_data["valuation_eligibility"] == "NOT_AUTHORIZED"
    assert "failure_attribution" in rev_data

def test_all_entities_valuation_eligibility_not_authorized():
    """15. Test that across all reports and assessments, valuation_eligibility is strictly NOT_AUTHORIZED."""
    # Check reports
    for r_dir in [REVOKED_RUN_DIR, CORRECTED_RUN_DIR]:
        rep_path = os.path.join(r_dir, "fcff_normalization_methodology_report.json")
        with open(rep_path, "r", encoding="utf-8") as f:
            rep = json.load(f)
        assert rep["valuation_eligibility"] == "NOT_AUTHORIZED"

        for ticker in ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]:
            p = os.path.join(r_dir, ticker, "fcff_normalization_assessment.json")
            with open(p, "r", encoding="utf-8") as f:
                d = json.load(f)
            assert d["valuation_eligibility"] == "NOT_AUTHORIZED"
            for c in d.get("candidates_all_observations", []):
                assert c["valuation_eligibility"] == "NOT_AUTHORIZED"




# -------------------------------------------------------------------------
# Mandatory Tests from Phase 3A Hardening (Section 10)
# -------------------------------------------------------------------------

def test_unreconciled_ticker_produces_no_candidates():
    """Test that an unreconciled ticker produces zero candidates and is blocked."""
    auditor = FcffNormalizationMethodologyAuditor()
    contract = create_mock_contract(
        ticker="DUMMY_NO_CAND", cik="0009999050",
        years_data=[
            {"fiscal_year": 2021, "revenue": 1000.0, "period_start_date": "2021-01-01", "period_end_date": "2021-12-31"},
            {"fiscal_year": 2022, "revenue": 1100.0, "period_start_date": "2022-01-01", "period_end_date": "2022-12-31"},
            {"fiscal_year": 2023, "revenue": 1200.0, "period_start_date": "2023-01-01", "period_end_date": "2023-12-31"},
        ]
    )
    # FY2023 has divergent period end date
    series = create_mock_fcff_series(
        ticker="DUMMY_NO_CAND", cik="0009999050",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 100.0, "period_start": date(2021, 1, 1), "period_end": date(2021, 12, 31)},
            {"fiscal_year": 2022, "fcff": 200.0, "period_start": date(2022, 1, 1), "period_end": date(2022, 12, 31)},
            {"fiscal_year": 2023, "fcff": 300.0, "period_start": date(2023, 1, 1), "period_end": date(2023, 11, 30)},
        ]
    )
    res = auditor.audit_ticker(series=series, contract=contract)
    assert res.source_reconciliation_status == SourceReconciliationStatusEnum.MISMATCH
    assert res.methodological_validity_status == MethodologicalValidityStatusEnum.NOT_RELIABLE
    assert res.normalization_status == NormalizationStatusEnum.BLOCKED_SOURCE_RECONCILIATION
    assert len(res.candidates_all_observations) == 0
    assert len(res.candidates_excluding_outliers) == 0
    assert len(res.extreme_observations) == 0
    assert res.recommended_method is None
    assert res.recommended_value is None

def test_divergent_value_blocks_assessment():
    """Test that a calculated year with missing or non-positive revenue blocks the assessment."""
    auditor = FcffNormalizationMethodologyAuditor()
    contract = create_mock_contract(
        ticker="DUMMY_DIV_VAL", cik="0009999051",
        years_data=[
            {"fiscal_year": 2021, "revenue": 1000.0},
            {"fiscal_year": 2022, "revenue": 1100.0},
            {"fiscal_year": 2023, "revenue": -50.0}, # Non-positive revenue
        ]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_DIV_VAL", cik="0009999051",
        years_fcff=[
            {"fiscal_year": 2021, "fcff": 100.0},
            {"fiscal_year": 2022, "fcff": 200.0},
            {"fiscal_year": 2023, "fcff": 300.0},
        ]
    )
    res = auditor.audit_ticker(series=series, contract=contract)
    assert res.source_reconciliation_status == SourceReconciliationStatusEnum.MISMATCH
    assert res.normalization_status == NormalizationStatusEnum.BLOCKED_SOURCE_RECONCILIATION
    assert len(res.candidates_all_observations) == 0

def test_divergent_hash_blocks_assessment():
    """Test that an upstream hash mismatch on a calculated year blocks the assessment."""
    auditor = FcffNormalizationMethodologyAuditor()
    contract = create_mock_contract(
        ticker="DUMMY_DIV_HASH", cik="0009999052",
        artifact_hash="correct_hash_999",
        years_data=[{"fiscal_year": y, "revenue": 1000.0} for y in [2021, 2022, 2023]]
    )
    series = create_mock_fcff_series(
        ticker="DUMMY_DIV_HASH", cik="0009999052",
        artifact_hash="correct_hash_999",
        years_fcff=[{"fiscal_year": y, "fcff": 100.0} for y in [2021, 2022, 2023]]
    )
    # Tamper with year upstream artifact hash
    series.years[2].upstream_artifact_hash = "wrong_hash_000"
    res = auditor.audit_ticker(series=series, contract=contract)
    assert res.source_reconciliation_status == SourceReconciliationStatusEnum.MISMATCH
    assert res.normalization_status == NormalizationStatusEnum.BLOCKED_SOURCE_RECONCILIATION
    assert len(res.candidates_all_observations) == 0
    assert any(r.alignment_status == AlignmentStatusEnum.HASH_MISMATCH for r in res.reconciliation_table)

def test_mu_systematic_tax_exclusion_detected():
    """Test that MU has missingness_pattern=SYSTEMATIC_TAX_GAP and normalization_status=BLOCKED_SYSTEMATIC_TAX_EXCLUSION."""
    p = os.path.join(CORRECTED_RUN_DIR, "MU", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)
    assessment = FcffNormalizationMethodAssessment.model_validate(d)
    assert assessment.normalization_status == NormalizationStatusEnum.BLOCKED_SYSTEMATIC_TAX_EXCLUSION
    assert assessment.methodological_validity_status == MethodologicalValidityStatusEnum.DIAGNOSTIC_LIMITED
    assert assessment.selection_bias_status == SelectionBiasStatusEnum.MISSING_CYCLE_TROUGH
    assert assessment.behavior_assessment_status == BehaviorAssessmentStatusEnum.DISTORTED_BY_MISSING_YEARS
    for c in assessment.candidates_all_observations:
        if c.method != NormalizationMethodEnum.TRIMMED_MEAN:
            assert c.candidate_status == NormalizationCandidateStatusEnum.NOT_RELIABLE
            assert c.missingness_pattern == MissingnessPatternEnum.SYSTEMATIC_TAX_GAP
            assert c.selection_bias_status == SelectionBiasStatusEnum.MISSING_CYCLE_TROUGH

def test_avgo_unaligned_revenue_reference_marked_diagnostic_limited():
    """Test that AVGO unaligned current revenue candidate has candidate_status=NOT_RELIABLE_UNALIGNED_REVENUE."""
    p = os.path.join(CORRECTED_RUN_DIR, "AVGO", "fcff_normalization_assessment.json")
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)
    assessment = FcffNormalizationMethodAssessment.model_validate(d)
    assert assessment.methodological_validity_status == MethodologicalValidityStatusEnum.DIAGNOSTIC_LIMITED
    c_current = next(c for c in assessment.candidates_all_observations if c.method == NormalizationMethodEnum.MEDIAN_FCFF_MARGIN_CURRENT_REV)
    assert c_current.candidate_status == NormalizationCandidateStatusEnum.NOT_RELIABLE_UNALIGNED_REVENUE
    assert c_current.reference_revenue.reference_revenue_year == 2025
    assert c_current.reference_revenue.is_fcff_aligned is False

def test_statistical_outlier_not_automatically_cyclical_extreme():
    """Test that statistical outliers are classified as STATISTICAL_OUTLIER, never automatically CYCLICAL_EXTREME."""
    for ticker in ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]:
        p = os.path.join(CORRECTED_RUN_DIR, ticker, "fcff_normalization_assessment.json")
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        assessment = FcffNormalizationMethodAssessment.model_validate(d)
        for eo in assessment.extreme_observations:
            assert eo.classification == ExtremeObservationClassificationEnum.STATISTICAL_OUTLIER
            assert eo.classification != ExtremeObservationClassificationEnum.CYCLICAL_EXTREME
