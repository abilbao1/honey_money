import os
import ast
import json
import hashlib
from datetime import date
import pytest
import statistics

from src.engine.contracts.productive_fcff_normalization import (
    ProductiveFcffNormalization,
    ProductiveFcffNormalizationPolicy,
    ProductiveFcffNormalizationReport,
    ProductiveNormalizationValidatedInput,
    NormalizationRoleEnum,
    NormalizationMethodEnum,
    MethodologicalEligibilityEnum,
    RoleAssignmentStatusEnum,
    HistoricalFcffProductionStatusEnum,
    ConfidenceEnum,
    QualityFlagEnum,
    ObservationExclusionReasonEnum,
    HistoricalFcffObservationUsed,
    HistoricalFcffObservationExcluded,
    NormalizationRoleAssessment,
)
from src.engine.contracts.historical_fcff import (
    HistoricalFcffSeries,
    HistoricalFcffYear,
    ProductionFcffStatusEnum,
    FcffConfidenceEnum,
    FcffMethodEnum,
    ProductionTaxRateSourceEnum,
)
from src.engine.contracts.fcff_normalization_assessment import FcffNormalizationMethodAssessment
from src.engine.loaders.productive_normalization_input_loader import ProductiveNormalizationInputLoader
from src.engine.auditors.productive_fcff_normalizer import ProductiveFcffNormalizer, compute_year_canonical_hash
from src.engine.security_master import SecurityMaster

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUN_ID = "run_20260904_productive_fcff_normalization_v1_corrected_2"
REPORT_PATH = os.path.join(BASE_DIR, "data", "runs", RUN_ID, "productive_fcff_normalization_report.json")
POLICY_PATH = os.path.join(BASE_DIR, "config", "policies", "productive_fcff_normalization_v1.json")
MANIFEST_PATH = os.path.join(BASE_DIR, "data", "manifests", "productive_fcff_normalization_v1_manifest.json")
P2C_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified")
P3A_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3a_normalization_final")


@pytest.fixture(scope="module")
def report():
    assert os.path.exists(REPORT_PATH), f"Report not found at {REPORT_PATH}."
    with open(REPORT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return ProductiveFcffNormalizationReport(**data)


@pytest.fixture(scope="module")
def policy():
    assert os.path.exists(POLICY_PATH), f"Policy not found at {POLICY_PATH}."
    with open(POLICY_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    pol = ProductiveFcffNormalizationPolicy(**data)
    assert pol.verify_content_hash()
    return pol


@pytest.fixture(scope="module")
def loader():
    return ProductiveNormalizationInputLoader(base_dir=BASE_DIR)


@pytest.fixture(scope="module")
def normalizer(policy):
    return ProductiveFcffNormalizer(policy=policy)


# -----------------------------------------------------------------------------
# 1. AST: No ticker comparisons in normalizer
# -----------------------------------------------------------------------------
def test_1_ast_no_ticker_comparisons_in_normalizer():
    normalizer_path = os.path.join(BASE_DIR, "src", "engine", "auditors", "productive_fcff_normalizer.py")
    with open(normalizer_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())

    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            if isinstance(node.left, ast.Name) and "ticker" in node.left.id.lower():
                for comp in node.comparators:
                    if isinstance(comp, (ast.Constant, ast.Set, ast.List, ast.Tuple)):
                        pytest.fail(f"Prohibited ticker comparison found in normalizer: {ast.dump(node)}")
            for comp in node.comparators:
                if isinstance(comp, ast.Name) and "ticker" in comp.id.lower():
                    if isinstance(node.left, (ast.Constant, ast.Set, ast.List, ast.Tuple)):
                        pytest.fail(f"Prohibited ticker comparison found in normalizer: {ast.dump(node)}")


# -----------------------------------------------------------------------------
# 2. AST: No ticker comparisons in loader, runner, or policy contract
# -----------------------------------------------------------------------------
def test_2_ast_no_ticker_comparisons_in_loader_runner_policy():
    target_files = [
        os.path.join(BASE_DIR, "src", "engine", "loaders", "productive_normalization_input_loader.py"),
        os.path.join(BASE_DIR, "scripts", "run_productive_fcff_normalization_v1.py"),
        os.path.join(BASE_DIR, "src", "engine", "contracts", "productive_fcff_normalization.py"),
    ]
    for fpath in target_files:
        with open(fpath, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare):
                for comp in node.comparators:
                    if isinstance(comp, ast.Constant) and comp.value in {"MU", "AVGO", "NVDA", "REPX", "MSFT", "MCFT"}:
                        pytest.fail(f"Hardcoded ticker literal comparison found in {fpath}: {ast.dump(node)}")


# -----------------------------------------------------------------------------
# 3. Missing cycle_coverage_status produces NOT_EVALUATED and blocks CYCLICAL
# -----------------------------------------------------------------------------
def test_3_missing_cycle_coverage_status_blocks_cyclical(normalizer, policy):
    with open(os.path.join(P3A_DIR, "MCFT", "fcff_normalization_assessment.json"), "r") as f:
        p3a_dict = json.load(f)
    # Ensure cycle_coverage_status is absent
    p3a_dict.pop("cycle_coverage_status", None)
    p3a = FcffNormalizationMethodAssessment(**p3a_dict)

    with open(os.path.join(P2C_DIR, "MCFT", "historical_fcff_series.json"), "r") as f:
        p2c = HistoricalFcffSeries(**json.load(f))

    v_in = ProductiveNormalizationValidatedInput(
        ticker="MCFT",
        cik="0001638290",
        legal_name="MasterCraft Boat Holdings, Inc.",
        currency="USD",
        p2c_series=p2c,
        p2c_artifact_reference="ref",
        p2c_artifact_physical_hash="a" * 64,
        p2c_canonical_hash="b" * 64,
        p3a_assessment=p3a,
        p3a_assessment_reference="ref_p3a",
        p3a_assessment_physical_hash="c" * 64,
        p3a_canonical_hash="d" * 64,
        source_phase2c_run_id="r1",
        source_phase3a_run_id="r2",
        source_reconciliation_status="EXACT_MATCH",
        policy=policy,
    )
    res = normalizer.normalize(v_in)
    assert res.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert any("BLOCKED_CYCLE_COVERAGE" in r for r in res.blocking_reasons)
    assert res.productive_normalized_fcff is None


# -----------------------------------------------------------------------------
# 4. Auxiliary cycle evidence cannot substitute cycle_coverage_status
# -----------------------------------------------------------------------------
def test_4_auxiliary_cycle_evidence_cannot_substitute_contractual_field(normalizer, policy):
    with open(os.path.join(P3A_DIR, "MCFT", "fcff_normalization_assessment.json"), "r") as f:
        p3a_dict = json.load(f)
    # MCFT has full auxiliary cycle evidence in classification_evidence
    assert p3a_dict["preliminary_behavior_assessment"]["classification_evidence"]["reversal_detected"] is True
    p3a = FcffNormalizationMethodAssessment(**p3a_dict)

    with open(os.path.join(P2C_DIR, "MCFT", "historical_fcff_series.json"), "r") as f:
        p2c = HistoricalFcffSeries(**json.load(f))

    v_in = ProductiveNormalizationValidatedInput(
        ticker="MCFT",
        cik="0001638290",
        legal_name="MasterCraft Boat Holdings, Inc.",
        currency="USD",
        p2c_series=p2c,
        p2c_artifact_reference="ref",
        p2c_artifact_physical_hash="a" * 64,
        p2c_canonical_hash="b" * 64,
        p3a_assessment=p3a,
        p3a_assessment_reference="ref_p3a",
        p3a_assessment_physical_hash="c" * 64,
        p3a_canonical_hash="d" * 64,
        source_phase2c_run_id="r1",
        source_phase3a_run_id="r2",
        source_reconciliation_status="EXACT_MATCH",
        policy=policy,
    )
    res = normalizer.normalize(v_in)
    # Must remain BLOCKED despite auxiliary evidence
    assert res.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert res.productive_normalized_fcff is None


# -----------------------------------------------------------------------------
# 5. Missing period_comparability_status blocks entity
# -----------------------------------------------------------------------------
def test_5_missing_period_comparability_status_blocks(normalizer, policy):
    with open(os.path.join(P3A_DIR, "MSFT", "fcff_normalization_assessment.json"), "r") as f:
        p3a_dict = json.load(f)
    p3a = FcffNormalizationMethodAssessment(**p3a_dict)

    with open(os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json"), "r") as f:
        p2c = HistoricalFcffSeries(**json.load(f))

    v_in = ProductiveNormalizationValidatedInput(
        ticker="MSFT",
        cik="0000789019",
        legal_name="Microsoft Corp",
        currency="USD",
        p2c_series=p2c,
        p2c_artifact_reference="ref",
        p2c_artifact_physical_hash="a" * 64,
        p2c_canonical_hash="b" * 64,
        p3a_assessment=p3a,
        p3a_assessment_reference="ref_p3a",
        p3a_assessment_physical_hash="c" * 64,
        p3a_canonical_hash="d" * 64,
        source_phase2c_run_id="r1",
        source_phase3a_run_id="r2",
        source_reconciliation_status="EXACT_MATCH",
        policy=policy,
    )
    res = normalizer.normalize(v_in)
    assert res.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert any("BLOCKED_INCOMPLETE_OR_NONCOMPARABLE_HISTORY" in r for r in res.blocking_reasons)
    assert any("BLOCKED_POLICY_REQUIREMENTS_NOT_MET" in r for r in res.blocking_reasons)
    assert res.productive_normalized_fcff is None


# -----------------------------------------------------------------------------
# 6. Empty non_comparable_years is not positive proof of COMPARABLE
# -----------------------------------------------------------------------------
def test_6_empty_non_comparable_years_does_not_equal_comparable(normalizer, policy):
    with open(os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json"), "r") as f:
        p2c_data = json.load(f)
    assert p2c_data["non_comparable_years"] == []
    p2c = HistoricalFcffSeries(**p2c_data)

    with open(os.path.join(P3A_DIR, "MSFT", "fcff_normalization_assessment.json"), "r") as f:
        p3a = FcffNormalizationMethodAssessment(**json.load(f))

    v_in = ProductiveNormalizationValidatedInput(
        ticker="MSFT",
        cik="0000789019",
        legal_name="Microsoft Corp",
        currency="USD",
        p2c_series=p2c,
        p2c_artifact_reference="ref",
        p2c_artifact_physical_hash="a" * 64,
        p2c_canonical_hash="b" * 64,
        p3a_assessment=p3a,
        p3a_assessment_reference="ref_p3a",
        p3a_assessment_physical_hash="c" * 64,
        p3a_canonical_hash="d" * 64,
        source_phase2c_run_id="r1",
        source_phase3a_run_id="r2",
        source_reconciliation_status="EXACT_MATCH",
        policy=policy,
    )
    res = normalizer.normalize(v_in)
    assert res.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED


# -----------------------------------------------------------------------------
# 7. MSFT is blocked with current inputs
# -----------------------------------------------------------------------------
def test_7_msft_blocked_with_current_inputs(report):
    msft = next(e for e in report.evaluations if e.ticker == "MSFT")
    assert msft.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert msft.productive_normalized_fcff is None
    assert any("BLOCKED_INCOMPLETE_OR_NONCOMPARABLE_HISTORY" in r for r in msft.blocking_reasons)
    assert any("BLOCKED_POLICY_REQUIREMENTS_NOT_MET" in r for r in msft.blocking_reasons)


# -----------------------------------------------------------------------------
# 8. MCFT is blocked with current inputs
# -----------------------------------------------------------------------------
def test_8_mcft_blocked_with_current_inputs(report):
    mcft = next(e for e in report.evaluations if e.ticker == "MCFT")
    assert mcft.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert mcft.productive_normalized_fcff is None
    assert any("BLOCKED_CYCLE_COVERAGE" in r for r in mcft.blocking_reasons)
    assert any("BLOCKED_POLICY_REQUIREMENTS_NOT_MET" in r for r in mcft.blocking_reasons)


# -----------------------------------------------------------------------------
# 9. All entities in run corrected_2 are BLOCKED
# -----------------------------------------------------------------------------
def test_9_all_entities_blocked(report):
    assert len(report.evaluations) == 6
    for e in report.evaluations:
        assert e.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
        assert e.productive_normalized_fcff is None
        assert len(e.blocking_reasons) > 0


# -----------------------------------------------------------------------------
# 10. Aggregate report declares zero eligible and zero authorized for valuation
# -----------------------------------------------------------------------------
def test_10_aggregate_report_counts(report):
    assert report.eligible_productive_methodology_count == 0
    assert report.blocked_productive_methodology_count == 6
    assert report.authorized_for_valuation_count == 0
    assert report.not_authorized_for_valuation_count == 6
    assert report.productive_normalization_status == "COMPLETED_WITH_BLOCKED_ENTITIES"
    assert report.dcf_connection == "NOT_IMPLEMENTED"


# -----------------------------------------------------------------------------
# 11. Previous corrected run is revoked
# -----------------------------------------------------------------------------
def test_11_previous_corrected_run_is_revoked():
    rev_path = os.path.join(
        BASE_DIR, "data", "runs", "run_20260904_productive_fcff_normalization_v1_corrected", "normalization_revocation.json"
    )
    assert os.path.exists(rev_path)
    with open(rev_path, "r", encoding="utf-8") as f:
        rev = json.load(f)
    assert rev["status"] == "REVOKED"
    assert rev["reason"] == "FAVORABLE_REQUIRED_GATE_INFERENCE"
    assert "INFERRED_FULL_CYCLE_WITHOUT_EXPLICIT_CONTRACT_FIELD" in rev["reasons"]
    assert "INFERRED_PERIOD_COMPARABILITY_WITHOUT_EXPLICIT_CONTRACT_FIELD" in rev["reasons"]
    assert rev["replacement_run_id"] == "run_20260904_productive_fcff_normalization_v1_corrected_2"


# -----------------------------------------------------------------------------
# 12. Run corrected_2 does not consume revoked runs as input
# -----------------------------------------------------------------------------
def test_12_new_run_does_not_consume_revoked_runs():
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        m = json.load(f)
    assert m["source_phase2c_run_id"] == "run_20260904_phase2c_verified"
    assert m["source_phase3a_run_id"] == "run_20260904_phase3a_normalization_final"
    assert m["output_run_id"] == "run_20260904_productive_fcff_normalization_v1_corrected_2"
    assert m["replaces_revoked_run_id"] == "run_20260904_productive_fcff_normalization_v1_corrected"


# -----------------------------------------------------------------------------
# 13. Physical hash verification
# -----------------------------------------------------------------------------
def test_13_physical_hashes_verified(loader, policy):
    p2c_path = os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json")
    p3a_path = os.path.join(P3A_DIR, "MSFT", "fcff_normalization_assessment.json")
    with pytest.raises(ValueError, match="ERR_PHASE2C_PHYSICAL_HASH_MISMATCH"):
        loader.load_and_validate(
            ticker="MSFT",
            cik="0000789019",
            p2c_path=p2c_path,
            p3a_path=p3a_path,
            policy=policy,
            source_phase2c_run_id="run_20260904_phase2c_verified",
            source_phase3a_run_id="run_20260904_phase3a_normalization_final",
            expected_phase2c_physical_hash="0" * 64,
        )


# -----------------------------------------------------------------------------
# 14. Annual hash validation sensitivity
# -----------------------------------------------------------------------------
def test_14_annual_hash_sensitivity():
    with open(os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json"), "r") as f:
        p2c = HistoricalFcffSeries(**json.load(f))
    y = p2c.years[0]
    h_orig = compute_year_canonical_hash(y)

    # Change value
    y_mod_val = y.model_copy(update={"historical_fcff": y.historical_fcff + 1.0})
    assert compute_year_canonical_hash(y_mod_val) != h_orig

    # Change period
    y_mod_per = y.model_copy(update={"period_end": date(2022, 7, 1)})
    assert compute_year_canonical_hash(y_mod_per) != h_orig

    # Change status
    y_mod_stat = y.model_copy(update={"production_status": ProductionFcffStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE, "historical_fcff": None, "confidence": None, "blocking_reasons": ["Test"]})
    assert compute_year_canonical_hash(y_mod_stat) != h_orig


# -----------------------------------------------------------------------------
# 15. Nine Phase 2C hashes maintained
# -----------------------------------------------------------------------------
def test_15_nine_phase2c_hashes_maintained():
    expected_hashes = {
        "AVGO": "48873100292d7c6b07789237fd989f8ea0984df59b0fde06b5b5763463904506",
        "DUOL": "7c42151d1c26e18d8f15a206c997a56c12c18cbf34e1f294bd2da18806d0c3c2",
        "IPI":  "ea369a8ea17b2074393b98020db7789f03229c63c07e62e9cb18bf2c55931dce",
        "MCFT": "1a8dbfe7947c437fbf9ec9185de1aedbd16a04991d2ba631d192c261f7589412",
        "MSFT": "bf0842f0201df9c7e363be02493bf1bc649e475243af2b7b43d08706878d06cd",
        "MU":   "78912e0530599d94d82f15774dcaa1fa10a913a805c24a6ad6cf435341bb2545",
        "NVDA": "d20c213343a94f5d863a3b3524806667737ddd26bfbe698e837c33e08080d842",
        "PLOW": "b51ca359cd45126aa12796224b00c562cbc2a742bcc42e5705d13b353526eee1",
        "REPX": "0a941dcae852427b4cf92cfff4a242fd96aba7aedfe27404e40636a453907313",
    }
    for ticker, exp_hash in expected_hashes.items():
        p = os.path.join(P2C_DIR, ticker, "historical_fcff_series.json")
        with open(p, "rb") as f:
            actual = hashlib.sha256(f.read()).hexdigest()
        assert actual == exp_hash, f"Hash mismatch for {ticker} Phase 2C"


# -----------------------------------------------------------------------------
# 16. Phase 3B remains unchanged
# -----------------------------------------------------------------------------
def test_16_phase3b_remains_unchanged():
    p3b_manifest = os.path.join(BASE_DIR, "data", "manifests", "phase3b_diagnostic_manifest_final.json")
    with open(p3b_manifest, "r", encoding="utf-8") as f:
        m = json.load(f)
    assert m["phase3b_status"] == "DIAGNOSTIC_COMPLETED"
    tickers = {x["ticker"] for x in m["target_universe"]}
    assert tickers == {"MU", "AVGO", "REPX", "IPI"}
    assert "DUOL" not in tickers
    total_fys = sum(len(x["target_fiscal_years"]) for x in m["target_universe"])
    assert total_fys == 6


# -----------------------------------------------------------------------------
# 17. DCF Isolation
# -----------------------------------------------------------------------------
def test_17_dcf_isolation():
    prohibited_files = [
        "normalized_fcff.json",
        "valuation_fcf.json",
        "dcf_valuation.json",
        "dcf_input.json",
    ]
    out_dir = os.path.join(BASE_DIR, "data", "runs", RUN_ID)
    for root, dirs, files in os.walk(out_dir):
        for f in files:
            assert f not in prohibited_files, f"Prohibited valuation file '{f}' found in {root}!"


# -----------------------------------------------------------------------------
# 18. Policy schema matches JSON exactly
# -----------------------------------------------------------------------------
def test_18_policy_schema_matches_json_exactly():
    with open(POLICY_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    pol = ProductiveFcffNormalizationPolicy(**data)
    dumped = pol.model_dump(mode="json")
    assert set(data.keys()) == set(dumped.keys())
    assert "class_to_role_mapping" not in data


# -----------------------------------------------------------------------------
# 19. No favorable defaults for mandatory fields
# -----------------------------------------------------------------------------
def test_19_no_favorable_defaults_for_mandatory_fields(normalizer, policy):
    with open(os.path.join(P3A_DIR, "MSFT", "fcff_normalization_assessment.json"), "r") as f:
        p3a = FcffNormalizationMethodAssessment(**json.load(f))
    with open(os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json"), "r") as f:
        p2c = HistoricalFcffSeries(**json.load(f))

    v_in = ProductiveNormalizationValidatedInput(
        ticker="MSFT",
        cik="0000789019",
        legal_name="Microsoft Corp",
        currency="USD",
        p2c_series=p2c,
        p2c_artifact_reference="ref",
        p2c_artifact_physical_hash="a" * 64,
        p2c_canonical_hash="b" * 64,
        p3a_assessment=p3a,
        p3a_assessment_reference="ref_p3a",
        p3a_assessment_physical_hash="c" * 64,
        p3a_canonical_hash="d" * 64,
        source_phase2c_run_id="r1",
        source_phase3a_run_id="r2",
        source_reconciliation_status="EXACT_MATCH",
        policy=policy,
    )
    res = normalizer.normalize(v_in)
    # Verifies that normalizer does not invent COMPARABLE default
    assert res.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert res.productive_normalized_fcff is None


# -----------------------------------------------------------------------------
# 20. Phase 3A contract forbids ad-hoc gate injection (requires future extension)
# -----------------------------------------------------------------------------
def test_20_phase3a_contract_forbids_adhoc_gate_injection():
    with open(os.path.join(P3A_DIR, "MCFT", "fcff_normalization_assessment.json"), "r") as f:
        p3a_dict = json.load(f)
    p3a_dict["cycle_coverage_status"] = "FULL_CYCLE"
    with pytest.raises(Exception):
        FcffNormalizationMethodAssessment(**p3a_dict)


# -----------------------------------------------------------------------------
# 21. Phase 3C with Certification v2 executes cleanly
# -----------------------------------------------------------------------------
def test_21_phase3c_with_certification_v2_report_parses_cleanly():
    run_id_v2 = "run_20260907_productive_fcff_normalization_v1_with_certification_v2"
    rep_path = os.path.join(BASE_DIR, "data", "runs", run_id_v2, "productive_fcff_normalization_report.json")
    assert os.path.exists(rep_path)
    with open(rep_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    rep = ProductiveFcffNormalizationReport(**data)
    assert rep.scope_entities_count == 6
    assert rep.eligible_productive_methodology_count == 2
    assert rep.blocked_productive_methodology_count == 4
    assert rep.authorized_for_valuation_count == 0
    assert rep.not_authorized_for_valuation_count == 6
    assert rep.dcf_connection == "NOT_IMPLEMENTED"


# -----------------------------------------------------------------------------
# 22. MSFT is eligible under Certification v2 with median FCFF
# -----------------------------------------------------------------------------
def test_22_msft_eligible_with_certification_v2():
    run_id_v2 = "run_20260907_productive_fcff_normalization_v1_with_certification_v2"
    msft_path = os.path.join(BASE_DIR, "data", "runs", run_id_v2, "MSFT", "productive_normalized_fcff.json")
    assert os.path.exists(msft_path)
    with open(msft_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    res = ProductiveFcffNormalization(**data)
    assert res.methodological_eligibility == MethodologicalEligibilityEnum.ELIGIBLE
    assert res.normalization_method == NormalizationMethodEnum.HISTORICAL_MEDIAN
    assert res.normalization_role_assessment.assigned_role == NormalizationRoleEnum.NORMALIZED_FCFF
    assert res.productive_normalized_fcff is not None
    assert round(res.productive_normalized_fcff, 2) == 69446219924.79
    assert res.valuation_eligibility == "NOT_AUTHORIZED"
    assert res.dcf_connection == "NOT_IMPLEMENTED"


# -----------------------------------------------------------------------------
# 23. MCFT is eligible under Certification v2 with median mid-cycle FCFF
# -----------------------------------------------------------------------------
def test_23_mcft_eligible_with_certification_v2():
    run_id_v2 = "run_20260907_productive_fcff_normalization_v1_with_certification_v2"
    mcft_path = os.path.join(BASE_DIR, "data", "runs", run_id_v2, "MCFT", "productive_normalized_fcff.json")
    assert os.path.exists(mcft_path)
    with open(mcft_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    res = ProductiveFcffNormalization(**data)
    assert res.methodological_eligibility == MethodologicalEligibilityEnum.ELIGIBLE
    assert res.normalization_method == NormalizationMethodEnum.HISTORICAL_MEDIAN
    assert res.normalization_role_assessment.assigned_role == NormalizationRoleEnum.MID_CYCLE_FCFF
    assert res.productive_normalized_fcff is not None
    assert round(res.productive_normalized_fcff, 2) == 43328567.80
    assert res.valuation_eligibility == "NOT_AUTHORIZED"
    assert res.dcf_connection == "NOT_IMPLEMENTED"


# -----------------------------------------------------------------------------
# 24. MU, AVGO, NVDA, and REPX remain blocked under Certification v2
# -----------------------------------------------------------------------------
def test_24_blocked_entities_under_certification_v2():
    run_id_v2 = "run_20260907_productive_fcff_normalization_v1_with_certification_v2"
    for ticker in ["MU", "AVGO", "NVDA", "REPX"]:
        p = os.path.join(BASE_DIR, "data", "runs", run_id_v2, ticker, "productive_normalized_fcff.json")
        assert os.path.exists(p)
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        res = ProductiveFcffNormalization(**data)
        assert res.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
        assert res.productive_normalized_fcff is None
        assert len(res.blocking_reasons) > 0


# -----------------------------------------------------------------------------
# 25. DCF isolation preserved in Certification v2 run
# -----------------------------------------------------------------------------
def test_25_dcf_isolation_in_certification_v2_run():
    run_id_v2 = "run_20260907_productive_fcff_normalization_v1_with_certification_v2"
    out_dir = os.path.join(BASE_DIR, "data", "runs", run_id_v2)
    prohibited_files = [
        "normalized_fcff.json",
        "valuation_fcf.json",
        "dcf_valuation.json",
        "dcf_input.json",
    ]
    for root, dirs, files in os.walk(out_dir):
        for f in files:
            assert f not in prohibited_files, f"Prohibited valuation file '{f}' found in {root}!"


# -----------------------------------------------------------------------------
# 26. Historical runs remain unmodified and intact on disk
# -----------------------------------------------------------------------------
def test_26_historical_runs_remain_unmodified():
    # run v1 has revocation
    v1_rev = os.path.join(BASE_DIR, "data", "runs", "run_20260904_productive_fcff_normalization_v1", "normalization_revocation.json")
    assert os.path.exists(v1_rev)
    with open(v1_rev, "r", encoding="utf-8") as f:
        d_v1 = json.load(f)
    assert d_v1["status"] == "REVOKED"

    # run v1_corrected has revocation
    v1_corr_rev = os.path.join(BASE_DIR, "data", "runs", "run_20260904_productive_fcff_normalization_v1_corrected", "normalization_revocation.json")
    assert os.path.exists(v1_corr_rev)
    with open(v1_corr_rev, "r", encoding="utf-8") as f:
        d_corr = json.load(f)
    assert d_corr["status"] == "REVOKED"

    # run v1_corrected_2 report has 6 blocked entities
    v1_corr2_rep = os.path.join(BASE_DIR, "data", "runs", "run_20260904_productive_fcff_normalization_v1_corrected_2", "productive_fcff_normalization_report.json")
    assert os.path.exists(v1_corr2_rep)
    with open(v1_corr2_rep, "r", encoding="utf-8") as f:
        d_corr2 = json.load(f)
    assert d_corr2["blocked_productive_methodology_count"] == 6
    assert d_corr2["eligible_productive_methodology_count"] == 0

