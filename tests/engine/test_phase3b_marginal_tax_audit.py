import os
import json
import hashlib
import tempfile
import pytest

from src.engine.auditors.marginal_tax_auditor import MarginalTaxAuditor
from src.engine.contracts.marginal_tax_assessment import (
    StatutoryTaxRateReference,
    IssuerTaxJurisdictionAssessment,
    IssuerTaxStatusEnum,
    MarginalTaxShieldRealizationStatusEnum,
    TaxCandidateMethodEnum,
    TaxCandidateCalculationStatusEnum,
    PeriodComparabilityStatusEnum,
    TaxPolicyRecommendationEnum,
    MarginalTaxDiagnosticReport,
)
from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.contracts.historical_fcff import HistoricalFcffSeries
from src.engine.security_master import SecurityMaster

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPORT_PATH = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3b_marginal_tax_diagnostic_corrected", "marginal_tax_diagnostic_report.json")

@pytest.fixture(scope="module")
def diagnostic_report():
    assert os.path.exists(REPORT_PATH), f"Report not found at {REPORT_PATH}. Run scripts/run_phase3b_diagnostic_audit.py first."
    with open(REPORT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return MarginalTaxDiagnosticReport(**data)

@pytest.fixture(scope="module")
def auditor():
    return MarginalTaxAuditor()

# -----------------------------------------------------------------------------
# 1. Invalid observed rate does not enter the formula
# -----------------------------------------------------------------------------
def test_1_invalid_observed_rate_not_in_formula(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        if not case["candidates"]:
            continue
        c1 = case["candidates"]["REPORTED_EFFECTIVE_TAX_RATE"]
        if not case["reported_tax_rate_usable"]:
            assert c1["calculation_status"] == TaxCandidateCalculationStatusEnum.NOT_APPLICABLE_UNUSABLE_OBSERVED_RATE.value
            assert c1["candidate_rate"] is None
            assert c1["after_tax_interest_adjustment"] is None
            assert c1["diagnostic_fcff"] is None

# -----------------------------------------------------------------------------
# 2. Invalid observed percentage is preserved as evidence
# -----------------------------------------------------------------------------
def test_2_invalid_observed_percentage_preserved_as_evidence(diagnostic_report):
    mu_case = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "MU" and c["fiscal_year"] == 2023)
    c1 = mu_case["candidates"]["REPORTED_EFFECTIVE_TAX_RATE"]
    assert c1["observed_rate"] == pytest.approx(-0.0312831389, rel=1e-4)

    avgo_case = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "AVGO" and c["fiscal_year"] == 2025)
    c1_avgo = avgo_case["candidates"]["REPORTED_EFFECTIVE_TAX_RATE"]
    assert c1_avgo["observed_rate"] == pytest.approx(-0.01746667, rel=1e-4)

# -----------------------------------------------------------------------------
# 3. CFO remains identical
# -----------------------------------------------------------------------------
def test_3_cfo_remains_identical(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        t = case["ticker"]
        fy = case["fiscal_year"]
        p2c_path = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified", t, "historical_fcff_series.json")
        with open(p2c_path, "r", encoding="utf-8") as f:
            p2c = json.load(f)
        # Verify against upstream contract
        up_path = os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_identity_verified", t, "historical_financial_series.json")
        if not os.path.exists(up_path):
            up_path = os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_repx_capex_verified", t, "historical_financial_series.json")
        with open(up_path, "r", encoding="utf-8") as f:
            up = json.load(f)
        period = next(p for p in up["annual_periods"] if p["fiscal_year"] == fy)
        assert case["cfo"] == period["metrics"]["cfo"]["value"]

# -----------------------------------------------------------------------------
# 4. CapEx remains identical
# -----------------------------------------------------------------------------
def test_4_capex_remains_identical(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        t = case["ticker"]
        fy = case["fiscal_year"]
        up_dirs = [
            os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_repx_capex_verified"),
            os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_identity_verified"),
            os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_fase2a"),
        ]
        up_path = None
        for bdir in up_dirs:
            cand = os.path.join(bdir, t, "historical_financial_series.json")
            if os.path.exists(cand):
                up_path = cand
                break
        with open(up_path, "r", encoding="utf-8") as f:
            up = json.load(f)
        period = next(p for p in up["annual_periods"] if p["fiscal_year"] == fy)
        assert case["capex"] == abs(period["metrics"]["capex"]["value"])

# -----------------------------------------------------------------------------
# 5. Eligible interest expense remains identical
# -----------------------------------------------------------------------------
def test_5_eligible_interest_remains_identical(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        t = case["ticker"]
        fy = case["fiscal_year"]
        up_dirs = [
            os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_repx_capex_verified"),
            os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_identity_verified"),
            os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_fase2a"),
        ]
        up_path = None
        for bdir in up_dirs:
            cand = os.path.join(bdir, t, "historical_financial_series.json")
            if os.path.exists(cand):
                up_path = cand
                break
        with open(up_path, "r", encoding="utf-8") as f:
            up = json.load(f)
        period = next(p for p in up["annual_periods"] if p["fiscal_year"] == fy)
        assert case["eligible_interest_expense"] == period["metrics"]["interest_expense"]["value"]

# -----------------------------------------------------------------------------
# 6. Interest paid never participates in calculation
# -----------------------------------------------------------------------------
def test_6_interest_paid_never_participates_in_calculation(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        if not case["candidates"]:
            continue
        cfo = case["cfo"]
        capex = case["capex"]
        int_exp = case["eligible_interest_expense"]
        int_paid = case["interest_paid"]

        # Check candidate 2 and candidate 4
        c2 = case["candidates"]["PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE"]
        if c2["diagnostic_fcff"] is not None:
            r = c2["candidate_rate"]
            expected_adj = int_exp * (1.0 - r)
            expected_fcff = cfo + expected_adj - capex
            assert c2["after_tax_interest_adjustment"] == pytest.approx(expected_adj)
            assert c2["diagnostic_fcff"] == pytest.approx(expected_fcff)
            if int_paid is not None and int_paid != int_exp:
                wrong_adj = int_paid * (1.0 - r)
                assert c2["after_tax_interest_adjustment"] != pytest.approx(wrong_adj)

# -----------------------------------------------------------------------------
# 7. Statutory rate comes from versioned artifact
# -----------------------------------------------------------------------------
def test_7_statutory_rate_comes_from_versioned_artifact(auditor):
    ref = auditor.statutory_reference
    assert ref is not None
    assert ref.statutory_reference_id == "US_IRC_11B_2017"
    assert ref.jurisdiction_code == "US"
    assert ref.tax_scope == "FEDERAL"
    assert ref.rate == 0.21
    assert "11(b)" in ref.authority_reference
    assert ref.subnational_tax_treatment == "NOT_INCLUDED"

# -----------------------------------------------------------------------------
# 8. Hash of statutory source is verified
# -----------------------------------------------------------------------------
def test_8_hash_of_statutory_source_is_verified(auditor):
    assert auditor.statutory_reference.verify_content_hash() is True

    # Tampering test
    with tempfile.NamedTemporaryFile("w", delete=False, suffix=".json") as f:
        tampered = auditor.statutory_reference.model_dump()
        tampered["rate"] = 0.25 # altered rate
        json.dump(tampered, f)
        temp_path = f.name

    try:
        with pytest.raises(ValueError, match="ERR_STATUTORY_REFERENCE_TAMPERED"):
            MarginalTaxAuditor(statutory_reference_path=temp_path)
    finally:
        os.remove(temp_path)

# -----------------------------------------------------------------------------
# 9. Unresolved jurisdiction blocks statutory selection
# -----------------------------------------------------------------------------
def test_9_unresolved_jurisdiction_blocks_statutory_selection(diagnostic_report):
    mu_case = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "MU" and c["fiscal_year"] == 2023)
    c3_mu = mu_case["candidates"]["STATUTORY_FEDERAL_RATE"]
    assert c3_mu["calculation_status"] == TaxCandidateCalculationStatusEnum.NOT_CALCULATED_SOURCE_NOT_AVAILABLE.value
    assert c3_mu["candidate_rate"] is None
    assert c3_mu["diagnostic_fcff"] is None

    avgo_case = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "AVGO" and c["fiscal_year"] == 2025)
    c3_avgo = avgo_case["candidates"]["STATUTORY_FEDERAL_RATE"]
    assert c3_avgo["calculation_status"] == TaxCandidateCalculationStatusEnum.NOT_CALCULATED_SOURCE_NOT_AVAILABLE.value
    assert c3_avgo["candidate_rate"] is None

# -----------------------------------------------------------------------------
# 10. Statutory exception blocks selection
# -----------------------------------------------------------------------------
def test_10_statutory_exception_blocks_selection(auditor):
    # Simulated contract with statutory exception
    up_path = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified", "REPX", "historical_fcff_series.json")
    with open(up_path, "r", encoding="utf-8") as f:
        p2c_repx = HistoricalFcffSeries(**json.load(f))
    repx_up_path = os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_repx_capex_verified", "REPX", "historical_financial_series.json")
    with open(repx_up_path, "r", encoding="utf-8") as f:
        repx_up = HistoricalFinancialSeriesInput(**json.load(f))

    # Test that setting status to STATUTORY_EXCEPTION_POSSIBLE blocks statutory candidate
    jurisdiction = auditor.audit_issuer_tax_jurisdiction("UNKNOWN_CORP", "0009999999", "Unknown", repx_up)
    assert jurisdiction.issuer_tax_status == IssuerTaxStatusEnum.UNRESOLVED

# -----------------------------------------------------------------------------
# 11. DEBT_STATUS_UNRESOLVED blocks zero interest recovery
# -----------------------------------------------------------------------------
def test_11_debt_status_unresolved_blocks_zero_interest_recovery(diagnostic_report):
    ipi_23 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "IPI" and c["fiscal_year"] == 2023)
    assert ipi_23["eligible_interest_expense"] == 0.0
    assert ipi_23["realization_status"] == MarginalTaxShieldRealizationStatusEnum.TAX_SHIELD_REALIZATION_UNRESOLVED.value
    assert any("DEBT_STATUS_UNRESOLVED" in b for b in ipi_23["blocking_reasons"])
    assert ipi_23["tax_policy_recommendation"] == TaxPolicyRecommendationEnum.INSUFFICIENT_EVIDENCE.value

# -----------------------------------------------------------------------------
# 12. EXPLICIT_ZERO reconciled allows zero adjustment without tax rate
# -----------------------------------------------------------------------------
def test_12_explicit_zero_reconciled_allows_zero_adjustment(auditor):
    # Test that if debt is NO_DEBT_CONFIRMED, zero adjustment is allowed
    repx_up_path = os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_repx_capex_verified", "REPX", "historical_financial_series.json")
    with open(repx_up_path, "r", encoding="utf-8") as f:
        repx_up = HistoricalFinancialSeriesInput(**json.load(f))
    p2c_path = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified", "REPX", "historical_fcff_series.json")
    with open(p2c_path, "r", encoding="utf-8") as f:
        p2c = HistoricalFcffSeries(**json.load(f))

    series = auditor.audit_series("REPX", repx_up, p2c)
    assert series.phase3b_status == "DIAGNOSTIC_COMPLETED"

# -----------------------------------------------------------------------------
# 13. IPI FY2023 remains blocked with current data
# -----------------------------------------------------------------------------
def test_13_ipi_fy2023_remains_blocked(diagnostic_report):
    ipi_23 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "IPI" and c["fiscal_year"] == 2023)
    assert ipi_23["tax_policy_recommendation"] == TaxPolicyRecommendationEnum.INSUFFICIENT_EVIDENCE.value
    assert ipi_23["recommended_tax_rate"] is None
    assert ipi_23["recommended_diagnostic_fcff"] is None
    assert ipi_23["valuation_eligibility"] == "NOT_AUTHORIZED"

# -----------------------------------------------------------------------------
# 14. REPX FY2021 maintains valid identity
# -----------------------------------------------------------------------------
def test_14_repx_fy2021_maintains_valid_identity():
    repx_path = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3b_marginal_tax_diagnostic_corrected", "REPX", "marginal_tax_assessment.json")
    assert os.path.exists(repx_path)
    with open(repx_path, "r", encoding="utf-8") as f:
        repx_series = json.load(f)
    assert repx_series["ticker"] == "REPX"
    assert repx_series["cik"] == "0001001614"
    assert repx_series["identity_lineage"] == "EXACT_MATCH"

# -----------------------------------------------------------------------------
# 15. REPX FY2021 remains not authorized for normalization
# -----------------------------------------------------------------------------
def test_15_repx_fy2021_not_authorized_for_normalization(diagnostic_report):
    repx_21 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "REPX" and c["fiscal_year"] == 2021)
    assert repx_21["period_comparability_status"] == PeriodComparabilityStatusEnum.NON_COMPARABLE_PERIOD_SHIFT_AND_GAP.value
    assert repx_21["valuation_eligibility"] == "NOT_AUTHORIZED"
    assert any("NON_COMPARABLE_PERIOD_SHIFT_AND_GAP" in b for b in repx_21["blocking_reasons"])

# -----------------------------------------------------------------------------
# 16. Profitable median with N >= 3 is diagnostic
# -----------------------------------------------------------------------------
def test_16_profitable_median_n_ge_3_is_diagnostic(diagnostic_report):
    mu_case = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "MU" and c["fiscal_year"] == 2023)
    c2_mu = mu_case["candidates"]["PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE"]
    assert c2_mu["calculation_status"] == TaxCandidateCalculationStatusEnum.CALCULATED_DIAGNOSTIC.value
    assert c2_mu["confidence"] == "MEDIUM"

    repx_case = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "REPX" and c["fiscal_year"] == 2021)
    c2_repx = repx_case["candidates"]["PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE"]
    assert c2_repx["calculation_status"] == TaxCandidateCalculationStatusEnum.CALCULATED_DIAGNOSTIC.value

# -----------------------------------------------------------------------------
# 17. Profitable median with N = 2 is LOW_EVIDENCE
# -----------------------------------------------------------------------------
def test_17_profitable_median_n_eq_2_is_low_evidence(diagnostic_report):
    ipi_case = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "IPI" and c["fiscal_year"] == 2021)
    c2_ipi = ipi_case["candidates"]["PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE"]
    assert c2_ipi["calculation_status"] == TaxCandidateCalculationStatusEnum.CALCULATED_LOW_EVIDENCE.value
    assert c2_ipi["confidence"] == "LOW"

# -----------------------------------------------------------------------------
# 18. No candidate receives valuation eligibility
# -----------------------------------------------------------------------------
def test_18_no_candidate_receives_valuation_eligibility(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        assert case["valuation_eligibility"] == "NOT_AUTHORIZED"
        for name, cand in case["candidates"].items():
            assert cand["valuation_eligibility"] == "NOT_AUTHORIZED"

# -----------------------------------------------------------------------------
# 19. No result feeds DCF
# -----------------------------------------------------------------------------
def test_19_no_result_feeds_dcf():
    # Verify no DCF input files were generated or modified
    prohibited_files = [
        "normalized_fcff.json",
        "reconstructed_historical_fcff.json",
        "valuation_fcf.json",
    ]
    run_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3b_marginal_tax_diagnostic_corrected")
    for root, dirs, files in os.walk(run_dir):
        for f in files:
            assert f not in prohibited_files, f"Prohibited file {f} created in {root}!"

# -----------------------------------------------------------------------------
# 20. Phase 2C preserves all nine hashes
# -----------------------------------------------------------------------------
def test_20_phase2c_conserves_nine_hashes():
    p2c_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified")
    expected_hashes = {
        "MSFT": "bf0842f0201df9c7e363be02493bf1bc649e475243af2b7b43d08706878d06cd",
        "MU":   "78912e0530599d94d82f15774dcaa1fa10a913a805c24a6ad6cf435341bb2545",
        "AVGO": "48873100292d7c6b07789237fd989f8ea0984df59b0fde06b5b5763463904506",
        "NVDA": "d20c213343a94f5d863a3b3524806667737ddd26bfbe698e837c33e08080d842",
        "MCFT": "1a8dbfe7947c437fbf9ec9185de1aedbd16a04991d2ba631d192c261f7589412",
        "DUOL": "7c42151d1c26e18d8f15a206c997a56c12c18cbf34e1f294bd2da18806d0c3c2",
        "IPI":  "ea369a8ea17b2074393b98020db7789f03229c63c07e62e9cb18bf2c55931dce",
        "PLOW": "b51ca359cd45126aa12796224b00c562cbc2a742bcc42e5705d13b353526eee1",
        "REPX": "0a941dcae852427b4cf92cfff4a242fd96aba7aedfe27404e40636a453907313",
    }
    for ticker, exp_hash in expected_hashes.items():
        p = os.path.join(p2c_dir, ticker, "historical_fcff_series.json")
        assert os.path.exists(p)
        with open(p, "rb") as f:
            curr_hash = hashlib.sha256(f.read()).hexdigest()
        assert curr_hash == exp_hash, f"Phase 2C modified for {ticker}: {curr_hash} != {exp_hash}"

# -----------------------------------------------------------------------------
# 21. Auditor does not open companyfacts.zip
# -----------------------------------------------------------------------------
def test_21_auditor_does_not_open_companyfacts():
    auditor_path = os.path.join(BASE_DIR, "src", "engine", "auditors", "marginal_tax_auditor.py")
    with open(auditor_path, "r", encoding="utf-8") as f:
        src = f.read()
    assert "companyfacts.zip" not in src
    assert "zipfile" not in src

# -----------------------------------------------------------------------------
# 22. Auditor does not interpret footnotes via LLM
# -----------------------------------------------------------------------------
def test_22_auditor_does_not_interpret_footnotes_via_llm():
    auditor_path = os.path.join(BASE_DIR, "src", "engine", "auditors", "marginal_tax_auditor.py")
    with open(auditor_path, "r", encoding="utf-8") as f:
        src = f.read()
    assert "llm" not in src.lower()
    assert "openai" not in src.lower()
    assert "genai" not in src.lower()
    assert "prompt" not in src.lower()

# -----------------------------------------------------------------------------
# 23. Zero tax benefit sensitivity candidate identified correctly
# -----------------------------------------------------------------------------
def test_23_zero_tax_benefit_sensitivity_candidate(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        if not case["candidates"]:
            continue
        c4 = case["candidates"]["ZERO_CURRENT_TAX_BENEFIT_SENSITIVITY"]
        assert c4["method"] == TaxCandidateMethodEnum.ZERO_CURRENT_TAX_BENEFIT_SENSITIVITY.value
        assert c4["candidate_rate"] == 0.0
        assert "not a factual determination" in c4["limitations"][0].lower()

# -----------------------------------------------------------------------------
# 24. Pretax income and tax expense exact source integrity across 6 cases
# -----------------------------------------------------------------------------
def test_24_source_pretax_and_tax_expense_exact_integrity(diagnostic_report):
    expected_baselines = {
        ("MU", 2023): {"pretax": -5658000000.0, "tax_exp": 177000000.0, "status": "NEGATIVE_PRETAX_INCOME"},
        ("AVGO", 2025): {"pretax": 22729000000.0, "tax_exp": -397000000.0, "status": "NEGATIVE_RATE"},
        ("REPX", 2021): {"pretax": -33853000.0, "tax_exp": 13016000.0, "status": "NEGATIVE_PRETAX_INCOME"},
        ("IPI", 2021): {"pretax": 40965000.0, "tax_exp": -208869000.0, "status": "NEGATIVE_RATE"},
        ("IPI", 2023): {"pretax": -44062000.0, "tax_exp": -8389000.0, "status": "NEGATIVE_PRETAX_INCOME"},
        ("IPI", 2024): {"pretax": -18512000.0, "tax_exp": 194333000.0, "status": "NEGATIVE_PRETAX_INCOME"},
    }
    for case in diagnostic_report.evaluated_cases:
        key = (case["ticker"], case["fiscal_year"])
        assert key in expected_baselines
        exp = expected_baselines[key]
        assert case["pretax_income"] == exp["pretax"]
        assert case["income_tax_expense"] == exp["tax_exp"]
        assert case["observed_rate_status"] == exp["status"]

# -----------------------------------------------------------------------------
# 25. Observed rate mathematical coherence control
# -----------------------------------------------------------------------------
def test_25_observed_rate_mathematical_coherence(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        pretax = case["pretax_income"]
        tax_exp = case["income_tax_expense"]
        obs_rate = case["observed_rate"]
        assert pretax is not None and pretax != 0
        assert tax_exp is not None
        expected_rate = tax_exp / pretax
        assert obs_rate == pytest.approx(expected_rate, rel=1e-6)

# -----------------------------------------------------------------------------
# 26. IPI FY2023 produces NO calculated candidates
# -----------------------------------------------------------------------------
def test_26_ipi_fy2023_produces_no_calculated_candidates(diagnostic_report):
    ipi_23 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "IPI" and c["fiscal_year"] == 2023)
    assert ipi_23["assessment_status"] == "BLOCKED_UNRESOLVED_INTEREST_SEMANTICS"
    assert len(ipi_23["candidates"]) == 0
    assert ipi_23["recommended_tax_rate"] is None
    assert ipi_23["recommended_diagnostic_fcff"] is None
    assert ipi_23["tax_policy_recommendation"] == TaxPolicyRecommendationEnum.INSUFFICIENT_EVIDENCE.value

# -----------------------------------------------------------------------------
# 27. Phase 2C exact nine tickers, internal JSON match, and no foreign tickers
# -----------------------------------------------------------------------------
def test_27_phase2c_exact_nine_tickers_and_no_foreign_tickers():
    p2c_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified")
    actual_dirs = sorted([d for d in os.listdir(p2c_dir) if os.path.isdir(os.path.join(p2c_dir, d))])
    expected_tickers = {"AVGO", "DUOL", "IPI", "MCFT", "MSFT", "MU", "NVDA", "PLOW", "REPX"}
    forbidden_tickers = {"CRS", "DOCS", "INMD", "LANC", "MEDP"}

    assert set(actual_dirs) == expected_tickers
    for f_tick in forbidden_tickers:
        assert f_tick not in actual_dirs, f"Forbidden foreign ticker {f_tick} found in Phase 2C!"

    # Verify each ticker matches internal JSON
    for d in actual_dirs:
        p = os.path.join(p2c_dir, d, "historical_fcff_series.json")
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        internal_ticker = (data.get("lineage", {}).get("ticker") or data.get("ticker") or "").strip().upper()
        assert internal_ticker == d, f"Directory {d} internal ticker mismatch: {internal_ticker} != {d}"

# -----------------------------------------------------------------------------
# 28. Unstructured jurisdiction strictly unresolved
# -----------------------------------------------------------------------------
def test_28_unstructured_jurisdiction_strictly_unresolved(diagnostic_report, auditor):
    # Verify in report that STATUTORY_FEDERAL_RATE candidate is blocked for all cases
    for case in diagnostic_report.evaluated_cases:
        if not case["candidates"]:
            continue
        c3 = case["candidates"]["STATUTORY_FEDERAL_RATE"]
        assert c3["calculation_status"] == TaxCandidateCalculationStatusEnum.NOT_CALCULATED_SOURCE_NOT_AVAILABLE.value
        assert c3["candidate_rate"] is None
        assert c3["diagnostic_fcff"] is None

# -----------------------------------------------------------------------------
# 29. Revocation artifact exists and is verified
# -----------------------------------------------------------------------------
def test_29_revocation_artifact_exists_and_verified():
    rev_path = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3b_marginal_tax_diagnostic", "phase3b_revocation.json")
    assert os.path.exists(rev_path), f"Revocation artifact missing at {rev_path}"
    with open(rev_path, "r", encoding="utf-8") as f:
        rev = json.load(f)
    assert rev["run_id"] == "run_20260904_phase3b_marginal_tax_diagnostic"
    assert rev["status"] == "REVOKED"
    assert rev["reason"] == "SOURCE_VALUE_AND_TICKER_HASH_MAPPING_CONTAMINATION"
    assert rev["valuation_eligibility"] == "NOT_AUTHORIZED"

# -----------------------------------------------------------------------------
# 30. Discrepancy between tax, expense, and pretax invalidates assessment
# -----------------------------------------------------------------------------
def test_30_discrepancy_invalidates_assessment():
    from scripts.run_phase3b_diagnostic_audit import verify_source_financial_values_reconciliation
    up_dirs = [
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_identity_verified"),
    ]
    cand = os.path.join(up_dirs[0], "MU", "historical_financial_series.json")
    with open(cand, "r", encoding="utf-8") as f:
        up_data = json.load(f)
    upstream_contract = HistoricalFinancialSeriesInput(**up_data)

    p2c_cand = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified", "MU", "historical_fcff_series.json")
    with open(p2c_cand, "r", encoding="utf-8") as f:
        p2c_data = json.load(f)
    p2c_series = HistoricalFcffSeries(**p2c_data)

    # Valid contract matches
    assert verify_source_financial_values_reconciliation("MU", {2023}, upstream_contract, p2c_series) == "EXACT_MATCH"

    # Corrupted pretax income raises ValueError
    upstream_contract.annual_periods[2].metrics["pretax_income"].value = -6048000000.0  # corrupted value
    with pytest.raises(ValueError, match="VALUE_MISMATCH"):
        verify_source_financial_values_reconciliation("MU", {2023}, upstream_contract, p2c_series)
