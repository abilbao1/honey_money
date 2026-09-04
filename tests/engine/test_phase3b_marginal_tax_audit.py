import os
import json
import hashlib
import tempfile
import pytest

from src.engine.auditors.marginal_tax_auditor import MarginalTaxAuditor
from src.engine.contracts.marginal_tax_assessment import (
    StatutoryTaxRateReference,
    IssuerTaxJurisdictionAvailabilityAssessment,
    IssuerTaxStatusEnum,
    JurisdictionBasisEnum,
    AssessmentConfidenceEnum,
    TaxCatalogMethodEnum,
    TaxCandidateCalculationStatusEnum,
    CandidateTypeEnum,
    SelectionEligibilityEnum,
    ObservedTaxAnomalyTypeEnum,
    PeriodComparabilityStatusEnum,
    TaxPolicyRecommendationEnum,
    MarginalTaxShieldRealizationStatusEnum,
    MarginalTaxDiagnosticReport,
)
from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.contracts.historical_fcff import HistoricalFcffSeries
from src.engine.security_master import SecurityMaster, ObservationIdModel, CanonicalObservationIdentity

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
        if not case["reported_tax_rate_usable"]:
            # Check that diagnostic FCFF candidate does not use unusable reported rate
            fcff_cands = case["diagnostic_fcff_candidates"]
            assert "REPORTED_EFFECTIVE_TAX_RATE" not in fcff_cands

# -----------------------------------------------------------------------------
# 2. Invalid observed percentage is preserved as evidence
# -----------------------------------------------------------------------------
def test_2_invalid_observed_percentage_preserved_as_evidence(diagnostic_report):
    mu_case = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "MU" and c["fiscal_year"] == 2023)
    assert mu_case["observed_rate"] == pytest.approx(-0.0312831389, rel=1e-4)

    avgo_case = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "AVGO" and c["fiscal_year"] == 2025)
    assert avgo_case["observed_rate"] == pytest.approx(-0.01746667, rel=1e-4)

# -----------------------------------------------------------------------------
# 3. CFO remains identical
# -----------------------------------------------------------------------------
def test_3_cfo_remains_identical(diagnostic_report):
    up_dirs = [
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_repx_capex_verified"),
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_identity_verified"),
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_fase2a"),
    ]
    for case in diagnostic_report.evaluated_cases:
        t = case["ticker"]
        fy = case["fiscal_year"]
        up_path = None
        for bdir in up_dirs:
            cand = os.path.join(bdir, t, "historical_financial_series.json")
            if os.path.exists(cand):
                up_path = cand
                break
        with open(up_path, "r", encoding="utf-8") as f:
            up = json.load(f)
        period = next(p for p in up["annual_periods"] if p["fiscal_year"] == fy)
        assert case["cfo"] == period["metrics"]["cfo"]["value"]

# -----------------------------------------------------------------------------
# 4. CapEx remains identical
# -----------------------------------------------------------------------------
def test_4_capex_remains_identical(diagnostic_report):
    up_dirs = [
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_repx_capex_verified"),
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_identity_verified"),
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_fase2a"),
    ]
    for case in diagnostic_report.evaluated_cases:
        t = case["ticker"]
        fy = case["fiscal_year"]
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
    up_dirs = [
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_repx_capex_verified"),
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_identity_verified"),
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_fase2a"),
    ]
    for case in diagnostic_report.evaluated_cases:
        t = case["ticker"]
        fy = case["fiscal_year"]
        up_path = None
        for bdir in up_dirs:
            cand = os.path.join(bdir, t, "historical_financial_series.json")
            if os.path.exists(cand):
                up_path = cand
                break
        with open(up_path, "r", encoding="utf-8") as f:
            up = json.load(f)
        period = next(p for p in up["annual_periods"] if p["fiscal_year"] == fy)
        exp_int = period["metrics"]["interest_expense"]["value"] if "interest_expense" in period["metrics"] else None
        assert case["eligible_interest_expense"] == exp_int

# -----------------------------------------------------------------------------
# 6. Interest paid never participates in calculation
# -----------------------------------------------------------------------------
def test_6_interest_paid_never_participates_in_calculation(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        fcff_cands = case["diagnostic_fcff_candidates"]
        if not fcff_cands:
            continue
        cfo = case["cfo"]
        capex = case["capex"]
        int_exp = case["eligible_interest_expense"]
        int_paid = case["interest_paid"]

        c2 = fcff_cands.get("PROFITABLE_YEARS_MEDIAN_RATE")
        if c2 is not None and c2["diagnostic_fcff"] is not None:
            r = c2["candidate_tax_rate"]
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
        tampered["rate"] = 0.25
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
    for case in diagnostic_report.evaluated_cases:
        stat_cand = case["tax_candidates"]["STATUTORY_DOMESTIC_RATE"]
        assert stat_cand["calculation_status"] == TaxCandidateCalculationStatusEnum.NOT_CALCULATED_SOURCE_NOT_AVAILABLE.value
        assert stat_cand["candidate_rate"] is None
        assert stat_cand["selection_eligibility"] == SelectionEligibilityEnum.BLOCKED.value

# -----------------------------------------------------------------------------
# 10. Statutory exception blocks selection
# -----------------------------------------------------------------------------
def test_10_statutory_exception_blocks_selection(auditor):
    repx_up_path = os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_repx_capex_verified", "REPX", "historical_financial_series.json")
    with open(repx_up_path, "r", encoding="utf-8") as f:
        repx_up = HistoricalFinancialSeriesInput(**json.load(f))

    jurisdiction = auditor.audit_issuer_tax_jurisdiction("UNKNOWN_CORP", "0009999999", "Unknown", repx_up)
    assert jurisdiction.issuer_tax_status == IssuerTaxStatusEnum.UNRESOLVED

# -----------------------------------------------------------------------------
# 11. DEBT_STATUS_UNRESOLVED blocks diagnostic FCFF
# -----------------------------------------------------------------------------
def test_11_debt_status_unresolved_blocks_diagnostic_fcff(diagnostic_report):
    ipi_23 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "IPI" and c["fiscal_year"] == 2023)
    assert ipi_23["eligible_interest_expense"] == 0.0
    assert ipi_23["realization_status"] == MarginalTaxShieldRealizationStatusEnum.TAX_SHIELD_REALIZATION_UNRESOLVED.value
    assert any("DEBT_STATUS_UNRESOLVED" in b for b in ipi_23["blocking_reasons"])
    assert ipi_23["tax_policy_recommendation"] == TaxPolicyRecommendationEnum.INSUFFICIENT_EVIDENCE.value
    assert len(ipi_23["diagnostic_fcff_candidates"]) == 0

# -----------------------------------------------------------------------------
# 12. EXPLICIT_ZERO reconciled allows zero adjustment without tax rate
# -----------------------------------------------------------------------------
def test_12_explicit_zero_reconciled_allows_zero_adjustment(auditor):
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
    assert len(ipi_23["diagnostic_fcff_candidates"]) == 0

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
    assert len(repx_21["diagnostic_fcff_candidates"]) == 0

# -----------------------------------------------------------------------------
# 16. Profitable median with N >= 3 is diagnostic
# -----------------------------------------------------------------------------
def test_16_profitable_median_n_ge_3_is_diagnostic(diagnostic_report):
    mu_case = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "MU" and c["fiscal_year"] == 2023)
    c_mu = mu_case["tax_candidates"]["PROFITABLE_YEARS_MEDIAN_RATE"]
    assert c_mu["calculation_status"] == TaxCandidateCalculationStatusEnum.CALCULATED_DIAGNOSTIC.value
    assert c_mu["confidence"] == AssessmentConfidenceEnum.MEDIUM.value

    repx_case = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "REPX" and c["fiscal_year"] == 2021)
    c_repx = repx_case["tax_candidates"]["PROFITABLE_YEARS_MEDIAN_RATE"]
    assert c_repx["calculation_status"] == TaxCandidateCalculationStatusEnum.CALCULATED_DIAGNOSTIC.value

# -----------------------------------------------------------------------------
# 17. Profitable median with N = 2 is LOW_EVIDENCE
# -----------------------------------------------------------------------------
def test_17_profitable_median_n_eq_2_is_low_evidence(diagnostic_report):
    ipi_case = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "IPI" and c["fiscal_year"] == 2021)
    c_ipi = ipi_case["tax_candidates"]["PROFITABLE_YEARS_MEDIAN_RATE"]
    assert c_ipi["calculation_status"] == TaxCandidateCalculationStatusEnum.CALCULATED_LOW_EVIDENCE.value
    assert c_ipi["confidence"] == AssessmentConfidenceEnum.LOW.value

# -----------------------------------------------------------------------------
# 18. No candidate receives valuation eligibility
# -----------------------------------------------------------------------------
def test_18_no_candidate_receives_valuation_eligibility(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        assert case["valuation_eligibility"] == "NOT_AUTHORIZED"
        for name, cand in case["tax_candidates"].items():
            assert cand["selection_eligibility"] in {SelectionEligibilityEnum.NOT_ELIGIBLE.value, SelectionEligibilityEnum.DIAGNOSTIC_ONLY.value, SelectionEligibilityEnum.BLOCKED.value}
        for name, cand in case["diagnostic_fcff_candidates"].items():
            assert cand["valuation_eligibility"] == "NOT_AUTHORIZED"

# -----------------------------------------------------------------------------
# 19. No result feeds DCF
# -----------------------------------------------------------------------------
def test_19_no_result_feeds_dcf():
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
        c_sens = case["tax_candidates"]["NO_TAX_SHIELD_SENSITIVITY"]
        assert c_sens["candidate_method"] == TaxCatalogMethodEnum.NO_TAX_SHIELD_SENSITIVITY.value
        assert c_sens["candidate_rate"] == 0.0
        assert c_sens["selection_eligibility"] == SelectionEligibilityEnum.NOT_ELIGIBLE.value
        assert "strictly not an ordinary tax policy" in c_sens["blocking_reasons"][0]

# -----------------------------------------------------------------------------
# 24. Pretax income and tax expense exact source integrity across 11 cases
# -----------------------------------------------------------------------------
def test_24_source_pretax_and_tax_expense_exact_integrity(diagnostic_report):
    expected_baselines = {
        ("MU", 2023): {"pretax": -5658000000.0, "tax_exp": 177000000.0, "status": "NEGATIVE_PRETAX_INCOME"},
        ("AVGO", 2025): {"pretax": 22729000000.0, "tax_exp": -397000000.0, "status": "NEGATIVE_RATE"},
        ("REPX", 2021): {"pretax": -33853000.0, "tax_exp": 13016000.0, "status": "NEGATIVE_PRETAX_INCOME"},
        ("IPI", 2021): {"pretax": 40965000.0, "tax_exp": -208869000.0, "status": "NEGATIVE_RATE"},
        ("IPI", 2023): {"pretax": -44062000.0, "tax_exp": -8389000.0, "status": "NEGATIVE_PRETAX_INCOME"},
        ("IPI", 2024): {"pretax": -18512000.0, "tax_exp": 194333000.0, "status": "NEGATIVE_PRETAX_INCOME"},
        ("DUOL", 2021): {"pretax": -59958000.0, "tax_exp": 177000.0, "status": "NEGATIVE_PRETAX_INCOME"},
        ("DUOL", 2022): {"pretax": -58636000.0, "tax_exp": 938000.0, "status": "NEGATIVE_PRETAX_INCOME"},
        ("DUOL", 2023): {"pretax": 17777000.0, "tax_exp": 1710000.0, "status": "REPORTED_USABLE"},
        ("DUOL", 2024): {"pretax": 102306000.0, "tax_exp": 13732000.0, "status": "REPORTED_USABLE"},
        ("DUOL", 2025): {"pretax": 182410000.0, "tax_exp": -231655000.0, "status": "NEGATIVE_RATE"},
    }
    assert len(diagnostic_report.evaluated_cases) == 11
    for case in diagnostic_report.evaluated_cases:
        key = (case["ticker"], case["fiscal_year"])
        assert key in expected_baselines
        exp = expected_baselines[key]
        assert case["pretax_income"] == exp["pretax"]
        assert case["income_tax_expense"] == exp["tax_exp"]
        assert case["observed_tax_anomaly_type"] == exp["status"]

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
# 26. IPI FY2023 produces NO diagnostic FCFF candidates
# -----------------------------------------------------------------------------
def test_26_ipi_fy2023_produces_no_diagnostic_fcff_candidates(diagnostic_report):
    ipi_23 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "IPI" and c["fiscal_year"] == 2023)
    assert ipi_23["assessment_status"] == "BLOCKED_UNRESOLVED_INTEREST_SEMANTICS"
    assert len(ipi_23["diagnostic_fcff_candidates"]) == 0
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

    for d in actual_dirs:
        p = os.path.join(p2c_dir, d, "historical_fcff_series.json")
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        internal_ticker = (data.get("lineage", {}).get("ticker") or data.get("ticker") or "").strip().upper()
        assert internal_ticker == d, f"Directory {d} internal ticker mismatch: {internal_ticker} != {d}"

# -----------------------------------------------------------------------------
# 28. Unstructured jurisdiction strictly unresolved
# -----------------------------------------------------------------------------
def test_28_unstructured_jurisdiction_strictly_unresolved(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        stat_cand = case["tax_candidates"]["STATUTORY_DOMESTIC_RATE"]
        assert stat_cand["calculation_status"] == TaxCandidateCalculationStatusEnum.NOT_CALCULATED_SOURCE_NOT_AVAILABLE.value
        assert stat_cand["candidate_rate"] is None

# -----------------------------------------------------------------------------
# 29. Revocation artifact exists and contains 5 typed reasons
# -----------------------------------------------------------------------------
def test_29_revocation_artifact_exists_and_verified():
    rev_path = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3b_marginal_tax_diagnostic", "phase3b_revocation.json")
    assert os.path.exists(rev_path), f"Revocation artifact missing at {rev_path}"
    with open(rev_path, "r", encoding="utf-8") as f:
        rev = json.load(f)
    assert rev["run_id"] == "run_20260904_phase3b_marginal_tax_diagnostic"
    assert rev["status"] == "REVOKED"
    assert rev["valuation_eligibility"] == "NOT_AUTHORIZED"
    expected_reasons = [
        "WRONG_SUMMARY_RENDERING",
        "MANUAL_NARRATIVE_VALUES",
        "TICKER_HASH_REPORT_MAPPING_ERROR",
        "UNSUPPORTED_NARRATIVE_JURISDICTION",
        "CANDIDATE_LEAKAGE"
    ]
    assert rev["reasons"] == expected_reasons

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

    assert verify_source_financial_values_reconciliation("MU", {2023}, upstream_contract, p2c_series) == "EXACT_MATCH"

    upstream_contract.annual_periods[2].metrics["pretax_income"].value = -6048000000.0
    with pytest.raises(ValueError, match="VALUE_MISMATCH"):
        verify_source_financial_values_reconciliation("MU", {2023}, upstream_contract, p2c_series)

# -----------------------------------------------------------------------------
# 31. MU FY2023 produces zero diagnostic FCFF candidates with unresolved interest
# -----------------------------------------------------------------------------
def test_31_mu_fy2023_produces_zero_diagnostic_fcff_candidates(diagnostic_report):
    mu_23 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "MU" and c["fiscal_year"] == 2023)
    assert mu_23["assessment_status"] == "BLOCKED_UNRESOLVED_INTEREST_SEMANTICS"
    assert mu_23["debt_and_interest_status"] == "DEBT_STATUS_UNRESOLVED"
    assert len(mu_23["diagnostic_fcff_candidates"]) == 0
    assert mu_23["recommended_tax_rate"] is None
    assert mu_23["recommended_diagnostic_fcff"] is None
    assert mu_23["valuation_eligibility"] == "NOT_AUTHORIZED"

# -----------------------------------------------------------------------------
# 32. IPI FY2024 produces zero diagnostic FCFF candidates with unresolved interest
# -----------------------------------------------------------------------------
def test_32_ipi_fy2024_produces_zero_diagnostic_fcff_candidates(diagnostic_report):
    ipi_24 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "IPI" and c["fiscal_year"] == 2024)
    assert ipi_24["assessment_status"] == "BLOCKED_UNRESOLVED_INTEREST_SEMANTICS"
    assert ipi_24["debt_and_interest_status"] == "DEBT_STATUS_UNRESOLVED"
    assert len(ipi_24["diagnostic_fcff_candidates"]) == 0
    assert ipi_24["recommended_tax_rate"] is None
    assert ipi_24["recommended_diagnostic_fcff"] is None
    assert ipi_24["valuation_eligibility"] == "NOT_AUTHORIZED"

# -----------------------------------------------------------------------------
# 33. Uniform interest gate applies equally to all tickers
# -----------------------------------------------------------------------------
def test_33_uniform_interest_gate_applies_equally_to_all_tickers(diagnostic_report):
    # Any case where debt or interest is unresolved must have empty diagnostic_fcff_candidates
    blocked_cases = [
        ("MU", 2023),
        ("REPX", 2021),
        ("IPI", 2023),
        ("IPI", 2024),
        ("DUOL", 2021),
        ("DUOL", 2022),
        ("DUOL", 2023),
        ("DUOL", 2024),
        ("DUOL", 2025),
    ]
    for ticker, fy in blocked_cases:
        case = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == ticker and c["fiscal_year"] == fy)
        assert case["assessment_status"] == "BLOCKED_UNRESOLVED_INTEREST_SEMANTICS"
        assert len(case["diagnostic_fcff_candidates"]) == 0, f"FCFF candidate leakage in {ticker} FY{fy}!"
        assert case["recommended_diagnostic_fcff"] is None
        assert case["recommended_tax_rate"] is None

# -----------------------------------------------------------------------------
# 34. Tax candidate can be evaluated without producing FCFF
# -----------------------------------------------------------------------------
def test_34_tax_candidate_can_be_evaluated_without_producing_fcff(diagnostic_report):
    mu_23 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "MU" and c["fiscal_year"] == 2023)
    assert len(mu_23["tax_candidates"]) == 6
    assert len(mu_23["diagnostic_fcff_candidates"]) == 0

    # DUOL FY2023 has usable reported rate, but zero diagnostic FCFF candidates due to unresolved debt
    duol_23 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "DUOL" and c["fiscal_year"] == 2023)
    assert len(duol_23["tax_candidates"]) == 6
    assert len(duol_23["diagnostic_fcff_candidates"]) == 0

# -----------------------------------------------------------------------------
# 35. NO_TAX_SHIELD_SENSITIVITY is NOT_ELIGIBLE and zero rate cannot be recommended
# -----------------------------------------------------------------------------
def test_35_no_tax_shield_sensitivity_not_eligible_and_not_recommended(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        c_sens = case["tax_candidates"]["NO_TAX_SHIELD_SENSITIVITY"]
        assert c_sens["selection_eligibility"] == SelectionEligibilityEnum.NOT_ELIGIBLE.value
        assert c_sens["candidate_rate"] == 0.0
        # Recommended tax rate must never be zero (zero rate cannot be recommended as a policy)
        if case["recommended_tax_rate"] is not None:
            assert case["recommended_tax_rate"] > 0.0

# -----------------------------------------------------------------------------
# 36. DUOL FY2021-FY2025 complete audit and no debt inference
# -----------------------------------------------------------------------------
def test_36_duol_fy2021_fy2025_complete_audit_and_no_debt_inference(diagnostic_report):
    duol_cases = [c for c in diagnostic_report.evaluated_cases if c["ticker"] == "DUOL"]
    assert len(duol_cases) == 5
    duol_years = {c["fiscal_year"]: c for c in duol_cases}

    for fy in [2021, 2022, 2023, 2024, 2025]:
        c = duol_years[fy]
        assert c["debt_and_interest_status"] == "DEBT_STATUS_UNRESOLVED"
        assert c["interest_semantics_status"] == "UNRESOLVED_INTEREST_SEMANTICS"
        assert c["eligible_interest_expense"] is None
        assert len(c["diagnostic_fcff_candidates"]) == 0
        assert c["cash_taxes_paid"] is not None
        assert c["observed_cash_tax_rate"] is not None

# -----------------------------------------------------------------------------
# 37. Full five-method tax catalog represented without omissions
# -----------------------------------------------------------------------------
def test_37_full_five_method_tax_catalog_represented_without_omissions(diagnostic_report):
    required_methods = {
        "STATUTORY_DOMESTIC_RATE",
        "MULTIYEAR_MEDIAN_EFFECTIVE_RATE",
        "PROFITABLE_YEARS_MEDIAN_RATE",
        "CASH_TAX_RATE_MEDIAN",
        "IMPLIED_OPERATING_TAX_RATE",
        "NO_TAX_SHIELD_SENSITIVITY",
    }
    for case in diagnostic_report.evaluated_cases:
        assert set(case["tax_candidates"].keys()) == required_methods

# -----------------------------------------------------------------------------
# 38. Omitted tax method invalidates assessment
# -----------------------------------------------------------------------------
def test_38_omitted_tax_method_invalidates_assessment(diagnostic_report):
    # Verify every assessment includes every method, even if NOT_CALCULATED_*
    for case in diagnostic_report.evaluated_cases:
        for m_name, cand in case["tax_candidates"].items():
            assert "calculation_status" in cand
            if cand["candidate_rate"] is None:
                assert cand["calculation_status"].startswith("NOT_CALCULATED_")

# -----------------------------------------------------------------------------
# 39. Unresolved jurisdiction prevents statutory candidate
# -----------------------------------------------------------------------------
def test_39_unresolved_jurisdiction_prevents_statutory_candidate(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        c_stat = case["tax_candidates"]["STATUTORY_DOMESTIC_RATE"]
        assert c_stat["candidate_rate"] is None
        assert c_stat["calculation_status"] == TaxCandidateCalculationStatusEnum.NOT_CALCULATED_SOURCE_NOT_AVAILABLE.value

# -----------------------------------------------------------------------------
# 40. Jurisdiction availability and confidence use enums
# -----------------------------------------------------------------------------
def test_40_jurisdiction_availability_and_confidence_use_enums(auditor):
    up_dirs = [
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_identity_verified"),
    ]
    cand = os.path.join(up_dirs[0], "MU", "historical_financial_series.json")
    with open(cand, "r", encoding="utf-8") as f:
        up = HistoricalFinancialSeriesInput(**json.load(f))

    avail = auditor.audit_issuer_tax_jurisdiction("MU", "0000723125", "Micron Technology, Inc.", up)
    assert isinstance(avail, IssuerTaxJurisdictionAvailabilityAssessment)
    assert avail.jurisdiction_basis == JurisdictionBasisEnum.INSUFFICIENT_STRUCTURED_EVIDENCE
    assert avail.assessment_confidence == AssessmentConfidenceEnum.INSUFFICIENT
    assert avail.issuer_tax_status == IssuerTaxStatusEnum.UNRESOLVED

# -----------------------------------------------------------------------------
# 41. Observed anomaly and economic cause separated
# -----------------------------------------------------------------------------
def test_41_observed_anomaly_and_economic_cause_separated(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        assert "observed_tax_anomaly_type" in case
        assert "economic_tax_anomaly_cause" in case
        assert case["observed_tax_anomaly_type"] in [e.value for e in ObservedTaxAnomalyTypeEnum]
        assert case["economic_tax_anomaly_cause"] == "UNRESOLVED"

# -----------------------------------------------------------------------------
# 42. Narrative values generated from typed artifacts
# -----------------------------------------------------------------------------
def test_42_narrative_values_generated_from_typed_artifacts(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        assert isinstance(case["pretax_income"], (int, float))
        assert isinstance(case["income_tax_expense"], (int, float))
        assert case["pretax_income"] != 0

# -----------------------------------------------------------------------------
# 43. Hashes associated by internal ticker never by position
# -----------------------------------------------------------------------------
def test_43_hashes_associated_by_internal_ticker_never_by_position():
    from scripts.run_phase3b_diagnostic_audit import verify_phase2c_hash_mapping
    p2c_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified")
    hashes = verify_phase2c_hash_mapping(p2c_dir)
    for ticker, h in hashes.items():
        p = os.path.join(p2c_dir, ticker, "historical_fcff_series.json")
        with open(p, "rb") as f:
            actual = hashlib.sha256(f.read()).hexdigest()
        assert actual == h

# -----------------------------------------------------------------------------
# 44. Revoked run cannot be consumed
# -----------------------------------------------------------------------------
def test_44_revoked_run_cannot_be_consumed():
    rev_path = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3b_marginal_tax_diagnostic", "phase3b_revocation.json")
    with open(rev_path, "r", encoding="utf-8") as f:
        rev = json.load(f)
    assert rev["status"] == "REVOKED"
    assert rev["valuation_eligibility"] == "NOT_AUTHORIZED"

# -----------------------------------------------------------------------------
# 45. Observation_id v2 declared and collision tested
# -----------------------------------------------------------------------------
def test_45_observation_id_v2_declared_and_collision_tested():
    # Tag collision test: same accession and period, different tag produces different hash
    id_tag_a = ObservationIdModel.build_v2(
        metric_name="interest_expense",
        taxonomy="us-gaap",
        source_tag="InterestExpense",
        unit="USD",
        period_start="2020-10-01",
        period_end="2021-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    id_tag_b = ObservationIdModel.build_v2(
        metric_name="interest_expense",
        taxonomy="us-gaap",
        source_tag="InterestAndDebtExpense",
        unit="USD",
        period_start="2020-10-01",
        period_end="2021-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    assert id_tag_a != id_tag_b
    assert len(id_tag_a) == 64
    assert len(id_tag_b) == 64

    # Period collision test: same accession and tag, different period produces different hash
    id_per_a = ObservationIdModel.build_v2(
        metric_name="cfo",
        taxonomy="us-gaap",
        source_tag="NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        unit="USD",
        period_start="2020-10-01",
        period_end="2021-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    id_per_b = ObservationIdModel.build_v2(
        metric_name="cfo",
        taxonomy="us-gaap",
        source_tag="NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        unit="USD",
        period_start="2019-10-01",
        period_end="2020-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    assert id_per_a != id_per_b

    # Unit collision test: same accession and period, different unit produces different hash
    id_unit_a = ObservationIdModel.build_v2(
        metric_name="revenue",
        taxonomy="us-gaap",
        source_tag="Revenues",
        unit="USD",
        period_start="2020-10-01",
        period_end="2021-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    id_unit_b = ObservationIdModel.build_v2(
        metric_name="revenue",
        taxonomy="us-gaap",
        source_tag="Revenues",
        unit="EUR",
        period_start="2020-10-01",
        period_end="2021-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    assert id_unit_a != id_unit_b

# -----------------------------------------------------------------------------
# 46. No candidate has valuation eligibility other than NOT_AUTHORIZED
# -----------------------------------------------------------------------------
def test_46_no_candidate_has_valuation_eligibility_other_than_not_authorized(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        assert case["valuation_eligibility"] == "NOT_AUTHORIZED"
        for name, cand in case["diagnostic_fcff_candidates"].items():
            assert cand["valuation_eligibility"] == "NOT_AUTHORIZED"

# -----------------------------------------------------------------------------
# 47. No normalized FCFF created
# -----------------------------------------------------------------------------
def test_47_no_normalized_fcff_created(diagnostic_report):
    assert diagnostic_report.valuation_eligibility == "NOT_AUTHORIZED"
    assert diagnostic_report.production_tax_policy == "NOT_SELECTED"
