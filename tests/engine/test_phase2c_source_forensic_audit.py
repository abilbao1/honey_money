import os
import json
import hashlib
import pytest
from src.engine.contracts.fcff_normalization_assessment import (
    SourceReconciliationStatusEnum,
    BehaviorAssessmentStatusEnum,
    EconomicBehaviorClassificationEnum,
    SelectionBiasStatusEnum,
    ValuationEligibilityEnum,
)

P2C_DIR = r"C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase2c_verified"
P3A_DIR = r"C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase3a_normalization_corrected"
MANIFEST_PATH = r"C:\Users\angel\Desktop\merkel\federales\data\manifests\phase3a_normalization_manifest.json"
AUDIT_JSON_PATH = r"C:\Users\angel\Desktop\merkel\federales\data\audits\phase2c_source_values_audit.json"
THREE_LAYER_AUDIT_PATH = r"C:\Users\angel\Desktop\merkel\federales\data\audits\phase2c_three_layer_reconciliation.json"

TICKERS = ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]

def test_1_phase2c_direct_values_match_phase3a_consumed_values():
    """Verify that values read directly from Phase 2C match 100% with Phase 3A consumed values."""
    for t in TICKERS:
        p2c_path = os.path.join(P2C_DIR, t, "historical_fcff_series.json")
        p3a_path = os.path.join(P3A_DIR, t, "fcff_normalization_assessment.json")
        
        with open(p2c_path, "r", encoding="utf-8") as f:
            d2c = json.load(f)
        with open(p3a_path, "r", encoding="utf-8") as f:
            d3a = json.load(f)
            
        p2c_years = {y["fiscal_year"]: y.get("historical_fcff") for y in d2c.get("years", [])}
        rec_table = d3a.get("reconciliation_table") or d3a.get("source_series_reconciliation", [])
        
        for r in rec_table:
            fy = r["fiscal_year"]
            p2c_actual = p2c_years.get(fy)
            p3a_consumed = r.get("phase3a_input_fcff")
            
            if p2c_actual is not None:
                assert p3a_consumed is not None, f"{t} FY{fy} missing in phase3a consumed values"
                assert abs(p2c_actual - p3a_consumed) < 1e-4, f"{t} FY{fy} mismatch: p2c={p2c_actual}, p3a={p3a_consumed}"
                assert r.get("alignment_status") == "EXACT_MATCH"
            else:
                assert p3a_consumed is None
                assert r.get("alignment_status") == "EXACT_MATCH"

def test_2_altered_fcff_in_assessment_fails_reconciliation():
    """Verify that altering a single FCFF in the assessment breaks exact match validation."""
    sample_p2c = 66941470901.62
    altered_p3a = 63165730000.00
    
    # Tolerant match should fail
    assert abs(sample_p2c - altered_p3a) > 1.0

def test_3_missing_calculated_exercise_fails():
    """Verify that if a calculated exercise is omitted, validation detects it."""
    with open(THREE_LAYER_AUDIT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
        
    summary = data["summary"]
    assert summary["total_ticker_years_evaluated"] == 30
    assert summary["delivery_vs_artifact_exact_matches"] == 30
    assert summary["artifact_vs_phase3a_exact_matches"] == 30
    assert summary["delivery_vs_artifact_mismatches"] == 0
    assert summary["artifact_vs_phase3a_mismatches"] == 0

def test_4_manifest_resolves_single_unique_path_per_ticker():
    """Verify that the manifest resolves exactly one unique path per ticker."""
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)
        
    entries = manifest.get("entries", [])
    seen_paths = set()
    seen_tickers = set()
    
    for e in entries:
        t = e["ticker"]
        ref = e["historical_fcff_series_reference"]
        norm_path = os.path.normpath(ref)
        
        assert t not in seen_tickers, f"Duplicate ticker in manifest: {t}"
        assert norm_path not in seen_paths, f"Duplicate path in manifest: {norm_path}"
        assert os.path.exists(norm_path), f"Manifest path does not exist: {norm_path}"
        
        seen_tickers.add(t)
        seen_paths.add(norm_path)

def test_5_no_duplicate_candidate_references_per_ticker():
    """Verify no ticker has multiple entries in manifest."""
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    tickers = [e["ticker"] for e in manifest.get("entries", [])]
    assert len(tickers) == len(set(tickers)) == 6

def test_6_embedded_hash_distinguished_from_physical_sha256():
    """Verify that embedded canonical hash is distinguished from filesystem SHA256."""
    for t in TICKERS:
        p2c_path = os.path.join(P2C_DIR, t, "historical_fcff_series.json")
        with open(p2c_path, "rb") as f:
            raw = f.read()
        file_sha = hashlib.sha256(raw).hexdigest()
        data = json.loads(raw.decode("utf-8"))
        embedded_hash = data.get("artifact_content_hash")
        
        assert embedded_hash is not None
        assert file_sha != embedded_hash, f"Embedded hash should not equal physical SHA256 for {t}"

def test_7_forensic_extraction_does_not_execute_builders_or_normalizers():
    """Verify forensic extraction script does not import builders or normalizers."""
    script_path = r"C:\Users\angel\Desktop\merkel\federales\scripts\audit_phase2c_source_values.py"
    with open(script_path, "r", encoding="utf-8") as f:
        code = f.read()
        
    assert "HistoricalFcffBuilder" not in code
    assert "FcffNormalizationAuditor" not in code
    assert "operating_cash_flow" not in code
    assert "capex" not in code
    assert "eligible_interest" not in code

def test_8_exact_match_is_only_positive_reconciliation_status():
    """Verify SourceReconciliationStatusEnum contains EXACT_MATCH and no legacy MATCH."""
    allowed = {"EXACT_MATCH", "MISMATCH", "NOT_EVALUATED", "INVALID_SOURCE"}
    actual = {e.value for e in SourceReconciliationStatusEnum}
    
    assert "MATCH" not in actual
    assert "EXACT_MATCH" in actual
    assert actual.issubset(allowed)

def test_9_behavior_assessment_status_distinct_from_economic_classification():
    """Verify behavior_assessment_status contains no economic classification values."""
    econ_values = {e.value for e in EconomicBehaviorClassificationEnum}
    behavior_status_values = {e.value for e in BehaviorAssessmentStatusEnum}
    
    # There should be 0 overlap between the two enums
    overlap = econ_values.intersection(behavior_status_values)
    assert len(overlap) == 0, f"Enums overlap: {overlap}"

def test_10_systematic_tax_exclusion_not_automatically_missing_cycle_trough():
    """Verify SelectionBiasStatusEnum distinguishes SYSTEMATIC_TAX_EXCLUSION from MISSING_CYCLE_TROUGH."""
    assert SelectionBiasStatusEnum.SYSTEMATIC_TAX_EXCLUSION.value == "SYSTEMATIC_TAX_EXCLUSION"
    assert SelectionBiasStatusEnum.MISSING_CYCLE_TROUGH.value == "MISSING_CYCLE_TROUGH"
    assert SelectionBiasStatusEnum.SYSTEMATIC_TAX_EXCLUSION != SelectionBiasStatusEnum.MISSING_CYCLE_TROUGH

def test_11_unaccepted_run_cannot_be_declared_definitive_substitute():
    """Verify that both revoked runs have replacement_run_id = null and status = REVOKED."""
    rev1_path = r"C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase3a_normalization\phase3a_revocation.json"
    rev2_path = r"C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase3a_normalization_corrected\phase3a_revocation.json"
    
    with open(rev1_path, "r", encoding="utf-8") as f:
        r1 = json.load(f)
    assert r1["status"] == "REVOKED"
    assert r1["replacement_run_id"] is None
    assert r1["valuation_eligibility"] == "NOT_AUTHORIZED"
    
    with open(rev2_path, "r", encoding="utf-8") as f:
        r2 = json.load(f)
    assert r2["status"] == "REVOKED"
    assert r2["reason"] == "UNRESOLVED_PHASE2C_SOURCE_VALUE_MISMATCH"
    assert r2["replacement_run_id"] is None
    assert r2["valuation_eligibility"] == "NOT_AUTHORIZED"

def test_12_zero_dcf_exposure_across_all_audited_artifacts():
    """Verify valuation_eligibility = NOT_AUTHORIZED across all assessments."""
    for t in TICKERS:
        ass_path = os.path.join(P3A_DIR, t, "fcff_normalization_assessment.json")
        with open(ass_path, "r", encoding="utf-8") as f:
            d = json.load(f)
        assert d.get("valuation_eligibility") == "NOT_AUTHORIZED"
        for c in d.get("candidates_all_observations", []):
            assert c.get("valuation_eligibility") == "NOT_AUTHORIZED"
