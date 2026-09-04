import os
import json
import pytest

from src.engine.auditors.fcff_methodology_auditor import FcffMethodologyAuditor
from src.engine.adapters.historical_series_adapter import HistoricalFinancialSeriesAdapter
from src.engine.contracts.fcff_assessment import (
    FcffCandidateMethodEnum,
    TaxRateSourceEnum,
    TaxRateClassificationEnum,
    InterestClassificationEnum,
    CapitalizedInterestTreatmentEnum,
    InterestExpenseSemanticsEnum,
    DebtAndInterestStatusEnum,
    CapitalizedInterestRiskEnum,
    DivergenceDirectionEnum,
    FcffCalculationStatusEnum,
    ConfidenceEnum,
    FcffRecommendationStatusEnum,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INVESTMENT_OS_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "investment_os"))

MULTI_RUN_MAP = {
    "MSFT": "upstream_run_20260904_fase2a",
    "MU": "upstream_run_20260904_fase2a",
    "AVGO": "upstream_run_20260904_fase2a",
    "NVDA": "upstream_run_20260904_fase2a",
    "MCFT": "upstream_run_20260904_fase2a",
    "DUOL": "upstream_run_20260904_fase2a",
    "IPI": "upstream_run_20260904_fase2a",
    "PLOW": "upstream_run_20260904_identity_verified",
    "REPX": "upstream_run_20260904_repx_capex_verified",
}

@pytest.fixture
def auditor():
    return FcffMethodologyAuditor()

@pytest.fixture
def adapter():
    return HistoricalFinancialSeriesAdapter()

# -----------------------------------------------------------------------------
# 1. PLOW Incomplete Interest Audit & Classification
# -----------------------------------------------------------------------------
def test_1_plow_incomplete_interest_classified_and_blocked(auditor, adapter):
    plow_path = os.path.join(
        INVESTMENT_OS_DIR,
        "outputs",
        "historical",
        "upstream_run_20260904_identity_verified",
        "PLOW",
        "historical_financial_series.json",
    )
    assert os.path.exists(plow_path), f"PLOW artifact missing: {plow_path}"
    contract, audit = adapter.load_and_validate(plow_path, expected_ticker="PLOW")
    assert not audit.has_blocking
    assert audit.ticker_cik_verified

    assessment = auditor.audit_contract(contract)

    # In FY2024, interest_expense is 198,000 (issuance cost amortization) vs 18,942,000 interest paid
    fy24_int = next(i for i in assessment.interest_component_assessment if i.fiscal_year == 2024)
    assert fy24_int.interest_expense == 198000.0
    assert fy24_int.interest_paid == 18942000.0
    assert fy24_int.interest_semantics_status == InterestExpenseSemanticsEnum.INTEREST_EXPENSE_INCOMPLETE

    # Accrual candidate for FY2024 must be blocked
    accrual_fy24 = next(
        c for c in assessment.provisional_candidates
        if c.fiscal_year == 2024
        and c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED
        and c.tax_rate_source == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE
    )
    assert accrual_fy24.calculation_status == FcffCalculationStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST
    assert any("Incomplete interest concept" in b for b in accrual_fy24.blocking_reasons)

    # PLOW overall status must NEVER be BOTH_INTEREST_VARIANTS_SUPPORTED or ACCRUAL_INTEREST_VARIANT_SUPPORTED
    assert assessment.recommendation_status == FcffRecommendationStatusEnum.UNRESOLVED_INTEREST_SEMANTICS
    assert assessment.recommended_method is None
    assert assessment.method_coverage.accrual_variant_supported_for_company is False

# -----------------------------------------------------------------------------
# 2. MSFT FY24 Gross vs After-Tax Deltas Separated
# -----------------------------------------------------------------------------
def test_2_msft_fy24_gross_vs_after_tax_deltas_separated(auditor, adapter):
    msft_path = os.path.join(
        INVESTMENT_OS_DIR,
        "outputs",
        "historical",
        "upstream_run_20260904_fase2a",
        "MSFT",
        "historical_financial_series.json",
    )
    contract, audit = adapter.load_and_validate(msft_path, expected_ticker="MSFT")
    assessment = auditor.audit_contract(contract)

    fy24_int = next(i for i in assessment.interest_component_assessment if i.fiscal_year == 2024)
    assert fy24_int.interest_expense == 2935000000.0
    assert fy24_int.interest_paid == 1700000000.0

    # Gross delta = 2,935M - 1,700M = 1,235M
    assert fy24_int.gross_interest_delta == 1235000000.0
    assert pytest.approx(fy24_int.gross_interest_delta_pct, rel=1e-3) == 42.078

    # Check VariantComparisonYear
    fy24_comp = next(
        v for v in assessment.variant_comparisons
        if v.fiscal_year == 2024 and v.tax_rate_source == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE
    )
    assert fy24_comp.gross_interest_delta == 1235000000.0
    assert pytest.approx(fy24_comp.gross_interest_delta_pct, rel=1e-3) == 42.078

    # After-tax candidate delta
    # Tax rate applied is effective tax rate = 18.23%
    # After tax delta = 1,235M * (1 - 0.1823) = ~1,009.86M
    assert fy24_comp.candidate_delta_after_tax is not None
    assert pytest.approx(fy24_comp.candidate_delta_after_tax, rel=1e-3) == 1009843117.5
    assert pytest.approx(fy24_comp.percentage_difference, rel=1e-3) == 1.3205

    # Narrative explanation must distinguish gross from after-tax delta
    assert "Gross interest delta: $1,235,000,000" in fy24_comp.difference_explanation
    assert "After-tax candidate delta: $1,009,843,117" in fy24_comp.difference_explanation

# -----------------------------------------------------------------------------
# 3. REPX Verified CapEx Ingestion & Both Variants Supported
# -----------------------------------------------------------------------------
def test_3_repx_verified_capex_and_coverage(auditor, adapter):
    repx_path = os.path.join(
        INVESTMENT_OS_DIR,
        "outputs",
        "historical",
        "upstream_run_20260904_repx_capex_verified",
        "REPX",
        "historical_financial_series.json",
    )
    assert os.path.exists(repx_path), f"REPX artifact missing: {repx_path}"
    contract, audit = adapter.load_and_validate(repx_path, expected_ticker="REPX")
    assert not audit.has_blocking
    assert audit.ticker_cik_verified
    assert contract.lineage.metrics_engine_version == "1.1.0-og-capex"

    # All 5 years have valid CapEx
    for p in contract.annual_periods:
        assert p.metrics["capex"].value is not None
        assert p.metrics["capex"].value > 0
        assert p.metrics["capex"].source_tag == "paymentstoexploreanddevelopoilandgasproperties"

    assessment = auditor.audit_contract(contract)

    # 4 calculable years: FY2022, FY2023, FY2024, FY2025 (FY2021 has negative pretax income)
    assert assessment.method_coverage.accrual_variant_calculable_years == [2022, 2023, 2024, 2025]
    assert assessment.method_coverage.cash_variant_calculable_years == [2022, 2023, 2024, 2025]
    assert assessment.recommendation_status == FcffRecommendationStatusEnum.BOTH_INTEREST_VARIANTS_SUPPORTED
    assert assessment.recommended_method is None

# -----------------------------------------------------------------------------
# 4. DUOL Missing Debt is Not Interpreted as Zero
# -----------------------------------------------------------------------------
def test_4_duol_missing_debt_unresolved(auditor, adapter):
    duol_path = os.path.join(
        INVESTMENT_OS_DIR,
        "outputs",
        "historical",
        "upstream_run_20260904_fase2a",
        "DUOL",
        "historical_financial_series.json",
    )
    contract, audit = adapter.load_and_validate(duol_path, expected_ticker="DUOL")
    assessment = auditor.audit_contract(contract)

    # DUOL has missing total_debt in upstream facts
    for iy in assessment.interest_component_assessment:
        assert iy.debt_status == DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED
        assert iy.debt_assessment.status == DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED
        assert iy.debt_assessment.has_explicit_zero_debt is False

# -----------------------------------------------------------------------------
# 5. Confirmed Zero Debt Allows Zero Interest Adjustment
# -----------------------------------------------------------------------------
def test_5_confirmed_zero_debt_allows_zero_adjustment(auditor, adapter):
    # Mock contract where debt is explicit zero
    msft_path = os.path.join(
        INVESTMENT_OS_DIR,
        "outputs",
        "historical",
        "upstream_run_20260904_fase2a",
        "MSFT",
        "historical_financial_series.json",
    )
    contract, _ = adapter.load_and_validate(msft_path, expected_ticker="MSFT")
    # Mutate FY2022 period metrics to have explicit zero debt and no interest
    contract.annual_periods[4].metrics["total_debt"].value = 0.0
    contract.annual_periods[4].metrics["total_debt"].selection_reason = "EXPLICIT_ZERO"
    contract.annual_periods[4].metrics["interest_expense"].value = None

    assessment = auditor.audit_contract(contract)
    fy22_int = next(i for i in assessment.interest_component_assessment if i.fiscal_year == 2022)
    assert fy22_int.debt_status == DebtAndInterestStatusEnum.NO_DEBT_CONFIRMED
    assert fy22_int.debt_assessment.has_explicit_zero_debt is True
    assert fy22_int.debt_assessment.interest_adjustment_allowed is True

    # Candidate calculation succeeds with interest_component = 0.0
    c_fy22 = next(
        c for c in assessment.provisional_candidates
        if c.fiscal_year == 2022 and c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED
        and c.tax_rate_source == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE
    )
    assert c_fy22.calculation_status == FcffCalculationStatusEnum.CALCULATED_DIAGNOSTIC
    assert c_fy22.interest_component == 0.0

# -----------------------------------------------------------------------------
# 6. Capitalized Interest Low Risk Retains High Confidence
# -----------------------------------------------------------------------------
def test_6_capitalized_interest_low_risk_retains_high_confidence(auditor, adapter):
    mcft_path = os.path.join(
        INVESTMENT_OS_DIR,
        "outputs",
        "historical",
        "upstream_run_20260904_fase2a",
        "MCFT",
        "historical_financial_series.json",
    )
    contract, _ = adapter.load_and_validate(mcft_path, expected_ticker="MCFT")
    assessment = auditor.audit_contract(contract)

    # MCFT capex intensity is ~2%-5% across all years (<= 15%)
    for iy in assessment.interest_component_assessment:
        assert iy.capitalized_interest_risk.risk_level == CapitalizedInterestRiskEnum.LOW_RISK
        assert iy.capitalized_interest_risk.confidence_impact == "NO_DEGRADATION"

    # FY2024 has low delta and clean tax rate, so confidence remains HIGH
    c_fy24 = next(
        c for c in assessment.provisional_candidates
        if c.fiscal_year == 2024 and c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED
        and c.tax_rate_source == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE
    )
    assert c_fy24.calculation_status == FcffCalculationStatusEnum.CALCULATED_DIAGNOSTIC
    assert c_fy24.confidence == ConfidenceEnum.HIGH

# -----------------------------------------------------------------------------
# 7. Multi-Run Audit Universe Execution & Statistics
# -----------------------------------------------------------------------------
def test_7_multi_run_audit_universe(auditor):
    historical_base = os.path.join(INVESTMENT_OS_DIR, "outputs", "historical")
    tickers = list(MULTI_RUN_MAP.keys())

    assessments, report = auditor.audit_universe(
        base_dir=historical_base,
        upstream_run_id=MULTI_RUN_MAP,
        tickers=tickers,
    )

    assert report.total_tickers_requested == 9
    assert report.evaluable_tickers_count == 9
    assert report.non_evaluable_tickers_count == 0
    assert report.invalid_identity_tickers_count == 0
    assert report.missing_artifact_tickers_count == 0
    assert report.aggregate_input_mode == "MULTI_UPSTREAM_RUN"

    # Verify BOTH_INTEREST_VARIANTS_SUPPORTED includes MSFT, AVGO, MCFT, REPX
    assert "MSFT" in report.both_supported_tickers
    assert "AVGO" in report.both_supported_tickers
    assert "MCFT" in report.both_supported_tickers
    assert "REPX" in report.both_supported_tickers

    # Verify PLOW is classified under unresolved interest semantics
    plow_summary = next(s for s in report.ticker_summaries if s.ticker == "PLOW")
    assert plow_summary.recommendation_status == FcffRecommendationStatusEnum.UNRESOLVED_INTEREST_SEMANTICS
    assert plow_summary.interest_semantics_status == InterestExpenseSemanticsEnum.INTEREST_EXPENSE_INCOMPLETE

    # Verify aggregate divergence metrics
    assert report.median_universe_interest_divergence_pct is not None
    assert len(report.companies_with_material_interest_divergence) > 0
    assert len(report.companies_with_capitalized_interest_risk) > 0
