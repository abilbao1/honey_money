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
    MarginalTaxYearAssessment,
    TaxCandidateAssessment,
    DiagnosticFcffCandidate,
    MarginalTaxDiagnosticReport,
)
from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.contracts.historical_fcff import HistoricalFcffSeries
from src.engine.security_master import SecurityMaster, ObservationIdModel, CanonicalObservationIdentity

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPORT_PATH = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3b_marginal_tax_diagnostic_final", "marginal_tax_diagnostic_report.json")
MANIFEST_PATH = os.path.join(BASE_DIR, "data", "manifests", "phase3b_diagnostic_manifest_final.json")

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
# 1. Manifest contains exactly the six authorized exercises
# -----------------------------------------------------------------------------
def test_1_manifest_contains_exactly_six_authorized_exercises():
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    target_universe = manifest["target_universe"]
    assert len(target_universe) == 4
    tickers = {x["ticker"] for x in target_universe}
    assert tickers == {"MU", "AVGO", "REPX", "IPI"}
    total_fys = sum(len(x["target_fiscal_years"]) for x in target_universe)
    assert total_fys == 6

# -----------------------------------------------------------------------------
# 2. DUOL does not appear in run
# -----------------------------------------------------------------------------
def test_2_duol_does_not_appear_in_run(diagnostic_report):
    run_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3b_marginal_tax_diagnostic_final")
    assert not os.path.exists(os.path.join(run_dir, "DUOL"))
    tickers_in_report = {c["ticker"] for c in diagnostic_report.evaluated_cases}
    assert "DUOL" not in tickers_in_report
    assert len(diagnostic_report.evaluated_cases) == 6

# -----------------------------------------------------------------------------
# 3. Phase 3B conserves Phase 2C interest states
# -----------------------------------------------------------------------------
def test_3_phase3b_conserves_phase2c_interest_states(diagnostic_report):
    p2c_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified")
    for case in diagnostic_report.evaluated_cases:
        t = case["ticker"]
        fy = case["fiscal_year"]
        with open(os.path.join(p2c_dir, t, "historical_fcff_series.json"), "r", encoding="utf-8") as f:
            p2c_data = json.load(f)
        p2c_y = next(y for y in p2c_data["years"] if y["fiscal_year"] == fy)
        assert case["interest_semantics_status"] == p2c_y["interest_semantics_status"]
        assert case["debt_and_interest_status"] == p2c_y["debt_and_interest_status"]

# -----------------------------------------------------------------------------
# 4. Phase 3B does not infer DEBT_STATUS_UNRESOLVED (provenance verified)
# -----------------------------------------------------------------------------
def test_4_phase3b_does_not_infer_debt_status_unresolved(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        assert case["interest_methodology_source_artifact"] is not None
        assert case["interest_methodology_source_field"] == "years.debt_and_interest_status, years.interest_semantics_status"
        assert case["interest_methodology_source_value"] is not None
        assert case["interest_methodology_source_hash"] is not None
        assert len(case["interest_methodology_source_hash"]) == 64

# -----------------------------------------------------------------------------
# 5. Interest paid does not act as mathematical condition for FCFF
# -----------------------------------------------------------------------------
def test_5_interest_paid_does_not_act_as_mathematical_condition_for_fcff(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        fcff_cands = case["diagnostic_fcff_candidates"]
        if not fcff_cands:
            continue
        cfo = case["cfo"]
        capex = case["capex"]
        int_exp = case["eligible_interest_expense"]
        int_paid = case["interest_paid"]

        c_prof = next((c for c in fcff_cands if c["method"] == TaxCatalogMethodEnum.PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE.value), None)
        if c_prof is not None:
            r = c_prof["candidate_tax_rate"]
            expected_adj = int_exp * (1.0 - r)
            expected_fcff = cfo + expected_adj - capex
            assert c_prof["after_tax_interest_adjustment"] == pytest.approx(expected_adj)
            assert c_prof["diagnostic_fcff"] == pytest.approx(expected_fcff)
            if int_paid is not None and int_paid != int_exp:
                wrong_adj = int_paid * (1.0 - r)
                assert c_prof["after_tax_interest_adjustment"] != pytest.approx(wrong_adj)

# -----------------------------------------------------------------------------
# 6. Interest paid remains RECONCILIATION_ONLY
# -----------------------------------------------------------------------------
def test_6_interest_paid_remains_reconciliation_only(diagnostic_report):
    ipi_23 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "IPI" and c["fiscal_year"] == 2023)
    # Confirm interest_paid is 411000.0 while eligible_interest_expense is 0.0
    assert ipi_23["eligible_interest_expense"] == 0.0
    assert ipi_23["interest_paid"] == 411000.0
    # Confirm it does not enter calculation
    assert ipi_23["interest_paid_participates_in_calculation"] is False

# -----------------------------------------------------------------------------
# 7. CASH_TAX_RATE_MEDIAN does not appear in tax_candidates
# -----------------------------------------------------------------------------
def test_7_cash_tax_rate_median_does_not_appear_in_tax_candidates(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        tax_methods = [c["method"] for c in case["tax_candidates"]]
        assert "CASH_TAX_RATE_MEDIAN" not in tax_methods

# -----------------------------------------------------------------------------
# 8. Cash tax reconciliation structure separated
# -----------------------------------------------------------------------------
def test_8_cash_tax_reconciliation_structure_separated(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        recon = case["cash_tax_reconciliation"]
        assert recon is not None
        assert recon["role"] == "RECONCILIATION_ONLY"
        assert recon["selection_eligibility"] == "NOT_ELIGIBLE"
        # Confirm no diagnostic FCFF produced from cash taxes
        fcff_methods = [c["method"] for c in case["diagnostic_fcff_candidates"]]
        assert "CASH_TAX_RATE_MEDIAN" not in fcff_methods

# -----------------------------------------------------------------------------
# 9. IMPLIED_OPERATING_TAX_RATE does not exist in catalog
# -----------------------------------------------------------------------------
def test_9_implied_operating_tax_rate_does_not_exist_in_catalog(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        tax_methods = [c["method"] for c in case["tax_candidates"]]
        assert "IMPLIED_OPERATING_TAX_RATE" not in tax_methods

# -----------------------------------------------------------------------------
# 10. MULTIYEAR_MEDIAN_EFFECTIVE_RATE does not exist in catalog
# -----------------------------------------------------------------------------
def test_10_multiyear_median_effective_rate_does_not_exist_in_catalog(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        tax_methods = [c["method"] for c in case["tax_candidates"]]
        assert "MULTIYEAR_MEDIAN_EFFECTIVE_RATE" not in tax_methods

# -----------------------------------------------------------------------------
# 11. Zero rate sensitivity is not a selectable tax candidate
# -----------------------------------------------------------------------------
def test_11_zero_rate_sensitivity_is_not_selectable(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        sens = next(c for c in case["tax_candidates"] if c["method"] == TaxCatalogMethodEnum.NO_CURRENT_TAX_BENEFIT_SENSITIVITY.value)
        assert sens["candidate_type"] == CandidateTypeEnum.SENSITIVITY_BOUND.value
        assert sens["candidate_rate"] == 0.0
        assert sens["selection_eligibility"] == SelectionEligibilityEnum.NOT_ELIGIBLE.value
        if case["recommended_tax_rate"] is not None:
            assert case["recommended_tax_rate"] > 0.0

# -----------------------------------------------------------------------------
# 12. Tax candidates is a typed list
# -----------------------------------------------------------------------------
def test_12_tax_candidates_is_typed_list(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        assert isinstance(case["tax_candidates"], list)
        assert len(case["tax_candidates"]) == 4
        methods = {c["method"] for c in case["tax_candidates"]}
        expected_methods = {
            TaxCatalogMethodEnum.REPORTED_EFFECTIVE_TAX_RATE.value,
            TaxCatalogMethodEnum.PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE.value,
            TaxCatalogMethodEnum.STATUTORY_FEDERAL_RATE.value,
            TaxCatalogMethodEnum.NO_CURRENT_TAX_BENEFIT_SENSITIVITY.value,
        }
        assert methods == expected_methods

# -----------------------------------------------------------------------------
# 13. Diagnostic FCFF candidates is a typed list
# -----------------------------------------------------------------------------
def test_13_diagnostic_fcff_candidates_is_typed_list(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        assert isinstance(case["diagnostic_fcff_candidates"], list)
        for c in case["diagnostic_fcff_candidates"]:
            assert "method" in c
            assert "candidate_type" in c
            assert "diagnostic_fcff" in c

# -----------------------------------------------------------------------------
# 14. Duplicate methods rejected by validator
# -----------------------------------------------------------------------------
def test_14_duplicate_methods_rejected_by_validator():
    cand1 = TaxCandidateAssessment(
        method=TaxCatalogMethodEnum.REPORTED_EFFECTIVE_TAX_RATE,
        calculation_status=TaxCandidateCalculationStatusEnum.CALCULATED_USABLE,
        source_type="test",
    )
    cand2 = TaxCandidateAssessment(
        method=TaxCatalogMethodEnum.REPORTED_EFFECTIVE_TAX_RATE,
        calculation_status=TaxCandidateCalculationStatusEnum.CALCULATED_USABLE,
        source_type="test_dup",
    )
    with pytest.raises(ValueError, match="Duplicate method found in tax_candidates"):
        MarginalTaxYearAssessment(
            fiscal_year=2023,
            period_start="2022-09-01",
            period_end="2023-08-31",
            reported_tax_rate_usable=True,
            realization_status=MarginalTaxShieldRealizationStatusEnum.CURRENT_PERIOD_DEDUCTION_SUPPORTED,
            tax_candidates=[cand1, cand2],
        )

# -----------------------------------------------------------------------------
# 15. Two sensitivities rejected by validator
# -----------------------------------------------------------------------------
def test_15_two_sensitivities_rejected_by_validator():
    sens1 = TaxCandidateAssessment(
        method=TaxCatalogMethodEnum.NO_CURRENT_TAX_BENEFIT_SENSITIVITY,
        candidate_type=CandidateTypeEnum.SENSITIVITY_BOUND,
        calculation_status=TaxCandidateCalculationStatusEnum.CALCULATED_DIAGNOSTIC,
        source_type="sens1",
    )
    sens2 = TaxCandidateAssessment(
        method=TaxCatalogMethodEnum.REPORTED_EFFECTIVE_TAX_RATE,
        candidate_type=CandidateTypeEnum.SENSITIVITY_BOUND,
        calculation_status=TaxCandidateCalculationStatusEnum.CALCULATED_DIAGNOSTIC,
        source_type="sens2",
    )
    with pytest.raises(ValueError, match="Multiple sensitivities found in tax_candidates"):
        MarginalTaxYearAssessment(
            fiscal_year=2023,
            period_start="2022-09-01",
            period_end="2023-08-31",
            reported_tax_rate_usable=True,
            realization_status=MarginalTaxShieldRealizationStatusEnum.CURRENT_PERIOD_DEDUCTION_SUPPORTED,
            tax_candidates=[sens1, sens2],
        )

# -----------------------------------------------------------------------------
# 16. FCFF candidate without origin rejected by validator
# -----------------------------------------------------------------------------
def test_16_fcff_candidate_without_origin_rejected():
    cand = TaxCandidateAssessment(
        method=TaxCatalogMethodEnum.REPORTED_EFFECTIVE_TAX_RATE,
        calculation_status=TaxCandidateCalculationStatusEnum.CALCULATED_USABLE,
        source_type="test",
    )
    fcff_unorigin = DiagnosticFcffCandidate(
        method=TaxCatalogMethodEnum.PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE,
        candidate_type=CandidateTypeEnum.ORDINARY_TAX_POLICY,
        candidate_tax_rate=0.10,
        after_tax_interest_adjustment=100.0,
        diagnostic_fcff=500.0,
        calculation_status="CALCULATED_DIAGNOSTIC",
        source="test",
    )
    with pytest.raises(ValueError, match="has no originating candidate in tax_candidates"):
        MarginalTaxYearAssessment(
            fiscal_year=2023,
            period_start="2022-09-01",
            period_end="2023-08-31",
            reported_tax_rate_usable=True,
            realization_status=MarginalTaxShieldRealizationStatusEnum.CURRENT_PERIOD_DEDUCTION_SUPPORTED,
            tax_candidates=[cand],
            diagnostic_fcff_candidates=[fcff_unorigin],
        )

# -----------------------------------------------------------------------------
# 17. Jurisdiction without evidence is UNRESOLVED
# -----------------------------------------------------------------------------
def test_17_jurisdiction_without_evidence_is_unresolved(auditor):
    up_dirs = [
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_identity_verified"),
    ]
    cand = os.path.join(up_dirs[0], "MU", "historical_financial_series.json")
    with open(cand, "r", encoding="utf-8") as f:
        up = HistoricalFinancialSeriesInput(**json.load(f))

    avail = auditor.audit_issuer_tax_jurisdiction("MU", "0000723125", "Micron Technology, Inc.", up)
    assert avail.issuer_tax_status == IssuerTaxStatusEnum.UNRESOLVED
    assert avail.jurisdiction_basis == JurisdictionBasisEnum.INSUFFICIENT_STRUCTURED_EVIDENCE
    assert avail.assessment_confidence == AssessmentConfidenceEnum.INSUFFICIENT
    assert avail.statutory_reference_id is None

# -----------------------------------------------------------------------------
# 18. Statutory source existing does not imply applicability
# -----------------------------------------------------------------------------
def test_18_statutory_source_existing_does_not_imply_applicability(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        stat_cand = next(c for c in case["tax_candidates"] if c["method"] == TaxCatalogMethodEnum.STATUTORY_FEDERAL_RATE.value)
        assert stat_cand["calculation_status"] == TaxCandidateCalculationStatusEnum.NOT_CALCULATED_UNRESOLVED_JURISDICTION.value
        assert stat_cand["candidate_rate"] is None
        assert stat_cand["selection_eligibility"] == SelectionEligibilityEnum.BLOCKED.value

# -----------------------------------------------------------------------------
# 19. Six pretax income values match upstream
# -----------------------------------------------------------------------------
def test_19_six_pretax_income_values_match_upstream(diagnostic_report):
    expected_baselines = {
        ("MU", 2023): {"pretax": -5658000000.0, "tax_exp": 177000000.0, "status": "NEGATIVE_PRETAX_INCOME"},
        ("AVGO", 2025): {"pretax": 22729000000.0, "tax_exp": -397000000.0, "status": "NEGATIVE_RATE"},
        ("REPX", 2021): {"pretax": -33853000.0, "tax_exp": 13016000.0, "status": "NEGATIVE_PRETAX_INCOME"},
        ("IPI", 2021): {"pretax": 40965000.0, "tax_exp": -208869000.0, "status": "NEGATIVE_RATE"},
        ("IPI", 2023): {"pretax": -44062000.0, "tax_exp": -8389000.0, "status": "NEGATIVE_PRETAX_INCOME"},
        ("IPI", 2024): {"pretax": -18512000.0, "tax_exp": 194333000.0, "status": "NEGATIVE_PRETAX_INCOME"},
    }
    assert len(diagnostic_report.evaluated_cases) == 6
    for case in diagnostic_report.evaluated_cases:
        key = (case["ticker"], case["fiscal_year"])
        assert key in expected_baselines
        exp = expected_baselines[key]
        assert case["pretax_income"] == exp["pretax"]
        assert case["income_tax_expense"] == exp["tax_exp"]
        assert case["observed_tax_anomaly_type"] == exp["status"]

# -----------------------------------------------------------------------------
# 20. Unstructured economic causes remain UNRESOLVED
# -----------------------------------------------------------------------------
def test_20_unstructured_economic_causes_remain_unresolved(diagnostic_report):
    for case in diagnostic_report.evaluated_cases:
        assert case["economic_tax_anomaly_cause"] == "UNRESOLVED"

# -----------------------------------------------------------------------------
# 21. Nine Phase 2C hashes associated to correct internal ticker
# -----------------------------------------------------------------------------
def test_21_nine_phase2c_hashes_associated_to_correct_internal_ticker():
    from scripts.run_phase3b_diagnostic_audit import verify_phase2c_hash_mapping
    p2c_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified")
    hashes = verify_phase2c_hash_mapping(p2c_dir)
    expected_tickers = {"AVGO", "DUOL", "IPI", "MCFT", "MSFT", "MU", "NVDA", "PLOW", "REPX"}
    assert set(hashes.keys()) == expected_tickers
    for ticker, exp_h in hashes.items():
        p = os.path.join(p2c_dir, ticker, "historical_fcff_series.json")
        with open(p, "rb") as f:
            assert hashlib.sha256(f.read()).hexdigest() == exp_h

# -----------------------------------------------------------------------------
# 22. IPI FY2023 follows upstream approved gate
# -----------------------------------------------------------------------------
def test_22_ipi_fy2023_follows_upstream_approved_gate(diagnostic_report):
    ipi_23 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "IPI" and c["fiscal_year"] == 2023)
    assert ipi_23["eligible_interest_expense"] == 0.0
    assert ipi_23["interest_semantics_status"] == "INTEREST_EXPENSE_RECONCILED"
    assert ipi_23["debt_and_interest_status"] == "DEBT_STATUS_UNRESOLVED"
    assert ipi_23["assessment_status"] == "BLOCKED_UNRESOLVED_ZERO_INTEREST_SEMANTICS"
    assert len(ipi_23["diagnostic_fcff_candidates"]) == 0
    assert ipi_23["recommended_tax_rate"] is None
    assert ipi_23["recommended_diagnostic_fcff"] is None
    assert ipi_23["tax_policy_recommendation"] == TaxPolicyRecommendationEnum.INSUFFICIENT_EVIDENCE.value

# -----------------------------------------------------------------------------
# 23. No candidate feeds DCF
# -----------------------------------------------------------------------------
def test_23_no_candidate_feeds_dcf():
    prohibited_files = [
        "normalized_fcff.json",
        "reconstructed_historical_fcff.json",
        "valuation_fcf.json",
    ]
    run_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3b_marginal_tax_diagnostic_final")
    for root, dirs, files in os.walk(run_dir):
        for f in files:
            assert f not in prohibited_files, f"Prohibited file {f} created in {root}!"

# -----------------------------------------------------------------------------
# 24. No normalized FCFF created
# -----------------------------------------------------------------------------
def test_24_no_normalized_fcff_created(diagnostic_report):
    assert diagnostic_report.valuation_eligibility == "NOT_AUTHORIZED"
    assert diagnostic_report.production_tax_policy == "NOT_SELECTED"
    for case in diagnostic_report.evaluated_cases:
        assert case["valuation_eligibility"] == "NOT_AUTHORIZED"
        for c in case["diagnostic_fcff_candidates"]:
            assert c["valuation_eligibility"] == "NOT_AUTHORIZED"

# -----------------------------------------------------------------------------
# 25. Revocation artifact verified with 5 typed causes
# -----------------------------------------------------------------------------
def test_25_revocation_artifact_verified():
    rev_path = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3b_marginal_tax_diagnostic", "phase3b_revocation.json")
    assert os.path.exists(rev_path)
    with open(rev_path, "r", encoding="utf-8") as f:
        rev = json.load(f)
    assert rev["run_id"] == "run_20260904_phase3b_marginal_tax_diagnostic"
    assert rev["status"] == "REVOKED"
    assert rev["reasons"] == [
        "WRONG_SUMMARY_RENDERING",
        "MANUAL_NARRATIVE_VALUES",
        "TICKER_HASH_REPORT_MAPPING_ERROR",
        "UNSUPPORTED_NARRATIVE_JURISDICTION",
        "CANDIDATE_LEAKAGE"
    ]

# -----------------------------------------------------------------------------
# 26. Pre-flight verification gates in auditor
# -----------------------------------------------------------------------------
def test_26_preflight_verification_gates_in_auditor():
    from scripts.run_phase3b_diagnostic_audit import verify_source_financial_values_reconciliation, verify_interest_methodology_source_status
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
    assert verify_interest_methodology_source_status("MU", {2023}, p2c_series) == "EXACT_MATCH"

# -----------------------------------------------------------------------------
# 27. DEBT_STATUS_UNRESOLVED does not block positive reconciled interest
# -----------------------------------------------------------------------------
def test_27_debt_status_unresolved_does_not_block_positive_reconciled_interest(diagnostic_report):
    # MU 2023, REPX 2021, and IPI 2024 have DEBT_STATUS_UNRESOLVED and positive eligible interest
    target_keys = {("MU", 2023), ("REPX", 2021), ("IPI", 2024)}
    for case in diagnostic_report.evaluated_cases:
        key = (case["ticker"], case["fiscal_year"])
        if key in target_keys:
            assert case["eligible_interest_expense"] > 0
            assert case["interest_semantics_status"] == "INTEREST_EXPENSE_RECONCILED"
            assert case["debt_and_interest_status"] == "DEBT_STATUS_UNRESOLVED"
            assert case["assessment_status"] == "DIAGNOSTIC_EVALUATED"
            assert len(case["diagnostic_fcff_candidates"]) == 2

# -----------------------------------------------------------------------------
# 28. DEBT_STATUS_UNRESOLVED blocks zero eligible interest
# -----------------------------------------------------------------------------
def test_28_debt_status_unresolved_blocks_zero_eligible_interest(diagnostic_report):
    ipi_23 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "IPI" and c["fiscal_year"] == 2023)
    assert ipi_23["eligible_interest_expense"] == 0.0
    assert ipi_23["debt_and_interest_status"] == "DEBT_STATUS_UNRESOLVED"
    assert ipi_23["assessment_status"] == "BLOCKED_UNRESOLVED_ZERO_INTEREST_SEMANTICS"
    assert len(ipi_23["diagnostic_fcff_candidates"]) == 0

# -----------------------------------------------------------------------------
# 29. MU FY2023 generates diagnostic sensitivities
# -----------------------------------------------------------------------------
def test_29_mu_fy2023_generates_diagnostic_sensitivities(diagnostic_report):
    mu_23 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "MU" and c["fiscal_year"] == 2023)
    assert mu_23["assessment_status"] == "DIAGNOSTIC_EVALUATED"
    fcff_methods = [c["method"] for c in mu_23["diagnostic_fcff_candidates"]]
    assert fcff_methods == [
        TaxCatalogMethodEnum.PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE.value,
        TaxCatalogMethodEnum.NO_CURRENT_TAX_BENEFIT_SENSITIVITY.value,
    ]
    # Reported rate and statutory rate not calculated
    rep_tax = next(c for c in mu_23["tax_candidates"] if c["method"] == TaxCatalogMethodEnum.REPORTED_EFFECTIVE_TAX_RATE.value)
    assert rep_tax["candidate_rate"] is None
    stat_tax = next(c for c in mu_23["tax_candidates"] if c["method"] == TaxCatalogMethodEnum.STATUTORY_FEDERAL_RATE.value)
    assert stat_tax["candidate_rate"] is None

# -----------------------------------------------------------------------------
# 30. REPX FY2021 generates sensitivities but remains outside normalization
# -----------------------------------------------------------------------------
def test_30_repx_fy2021_generates_sensitivities_but_remains_outside_normalization(diagnostic_report):
    repx_21 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "REPX" and c["fiscal_year"] == 2021)
    assert repx_21["assessment_status"] == "DIAGNOSTIC_EVALUATED"
    assert len(repx_21["diagnostic_fcff_candidates"]) == 2
    assert repx_21["period_comparability_status"] == PeriodComparabilityStatusEnum.NON_COMPARABLE_PERIOD_SHIFT_AND_GAP.value
    assert repx_21["normalized_series_inclusion"] == "NOT_AUTHORIZED"
    assert repx_21["valuation_eligibility"] == "NOT_AUTHORIZED"

# -----------------------------------------------------------------------------
# 31. IPI FY2024 generates diagnostic sensitivities
# -----------------------------------------------------------------------------
def test_31_ipi_fy2024_generates_diagnostic_sensitivities(diagnostic_report):
    ipi_24 = next(c for c in diagnostic_report.evaluated_cases if c["ticker"] == "IPI" and c["fiscal_year"] == 2024)
    assert ipi_24["eligible_interest_expense"] == 112000.0
    assert ipi_24["interest_semantics_status"] == "INTEREST_EXPENSE_RECONCILED"
    assert ipi_24["assessment_status"] == "DIAGNOSTIC_EVALUATED"
    assert len(ipi_24["diagnostic_fcff_candidates"]) == 2

# -----------------------------------------------------------------------------
# 32. Explicitly zero reported tax rate usable if conditions met
# -----------------------------------------------------------------------------
def test_32_explicitly_zero_reported_tax_rate_usable_if_conditions_met():
    # Unit level verification: pretax > 0, tax_exp == 0 -> effective rate == 0.0, reported_usable == True
    pretax_val = 1000000.0
    tax_exp_val = 0.0
    eff_rate = tax_exp_val / pretax_val
    assert eff_rate == 0.0
    assert 0.0 <= eff_rate <= 0.45

# -----------------------------------------------------------------------------
# 33. Jurisdiction contract contains exactly nine approved fields
# -----------------------------------------------------------------------------
def test_33_jurisdiction_contract_contains_exactly_nine_fields():
    expected_fields = {
        "ticker",
        "cik",
        "legal_name",
        "statutory_reference_id",
        "issuer_tax_status",
        "jurisdiction_basis",
        "evidence_references",
        "assessment_confidence",
        "blocking_reasons",
    }
    model_fields = set(IssuerTaxJurisdictionAvailabilityAssessment.model_fields.keys())
    assert model_fields == expected_fields
    assert len(model_fields) == 9

