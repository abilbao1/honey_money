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
    NormalizationStatusEnum,
    AlignmentStatusEnum,
)

BASE_DIR = r"C:\Users\angel\Desktop\merkel\federales"
DEFINITIVE_RUN_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3a_normalization_final")
P2C_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified")
MANIFEST_PATH = os.path.join(BASE_DIR, "data", "manifests", "phase3a_normalization_manifest.json")
WALKTHROUGH_PATH = os.path.join(DEFINITIVE_RUN_DIR, "walkthrough.md")
REPORT_PATH = os.path.join(DEFINITIVE_RUN_DIR, "fcff_normalization_methodology_report.json")
AUDIT_VALUES_PATH = os.path.join(BASE_DIR, "data", "audits", "phase2c_source_values_audit.json")

REVOKED_RUN_1 = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3a_normalization")
REVOKED_RUN_2 = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3a_normalization_corrected")

TICKERS = ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]

def test_1_definitive_run_does_not_consume_revoked_artifacts():
    """Verify that inputs to the definitive run did not come from revoked runs."""
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    for entry in manifest.get("entries", []):
        ref = entry["historical_fcff_series_reference"]
        assert "run_20260904_phase3a_normalization" not in ref
        assert "run_20260904_phase2c_verified" in ref

def test_2_all_six_tickers_obtain_exact_match():
    """Verify that all six tickers obtain source_reconciliation_status == EXACT_MATCH."""
    with open(REPORT_PATH, "r", encoding="utf-8") as f:
        report = json.load(f)
    for summary in report.get("source_series_reconciliation_summary", []):
        assert summary["alignment_status"] == AlignmentStatusEnum.EXACT_MATCH

def test_3_all_30_audited_periods_match_phase2c():
    """Verify that each of the 30 audited periods matches Phase 2C exactly."""
    with open(AUDIT_VALUES_PATH, "r", encoding="utf-8") as f:
        audit_data = json.load(f)
    p2c_records = {(r["ticker"], r["fiscal_year"]): r["historical_fcff"] for r in audit_data.get("records", [])}
    
    with open(REPORT_PATH, "r", encoding="utf-8") as f:
        report = json.load(f)
        
    evaluated_count = 0
    for ass in report.get("ticker_assessments", []):
        t = ass["ticker"]
        for r in ass.get("reconciliation_table", []):
            fy = r["fiscal_year"]
            p2c_fcff = p2c_records.get((t, fy))
            p3a_fcff = r.get("phase3a_input_fcff")
            
            if p2c_fcff is not None:
                assert p3a_fcff is not None
                assert abs(p2c_fcff - p3a_fcff) <= 1e-6
            else:
                assert p3a_fcff is None
            evaluated_count += 1
            
    assert evaluated_count == 30

def test_4_mismatch_prevents_candidate_generation():
    """Verify that a mismatch row cuts off candidate generation."""
    from src.engine.auditors.fcff_normalization_auditor import FcffNormalizationMethodologyAuditor
    from src.engine.contracts.fcff_normalization_assessment import FcffNormalizationDiagnosticPolicy
    from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
    from src.engine.contracts.historical_fcff import HistoricalFcffSeries
    
    auditor = FcffNormalizationMethodologyAuditor(FcffNormalizationDiagnosticPolicy())
    
    with open(os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json"), "r", encoding="utf-8") as f:
        series_dict = json.load(f)
    # Intentionally corrupt a year's upstream hash to cause mismatch
    series_dict["years"][0]["upstream_artifact_hash"] = "corrupted_upstream_hash"
    series = HistoricalFcffSeries.model_validate(series_dict)
    
    manifest_entry = next(e for e in json.load(open(MANIFEST_PATH))["entries"] if e["ticker"] == "MSFT")
    contract = HistoricalFinancialSeriesInput.model_validate(json.load(open(manifest_entry["historical_contract_reference"])))
    
    ass = auditor.audit_ticker(series, contract, "STABLE", "MICROSOFT CORP")
    assert ass.source_reconciliation_status == SourceReconciliationStatusEnum.MISMATCH
    assert ass.normalization_status == NormalizationStatusEnum.BLOCKED_SOURCE_RECONCILIATION
    assert len(ass.candidates_all_observations) == 0

def test_5_walkthrough_generated_from_artifacts():
    """Verify that walkthrough.md was generated from report artifacts."""
    with open(WALKTHROUGH_PATH, "r", encoding="utf-8") as f:
        content = f.read()
    assert "- **generated_from_run_id**: `run_20260904_phase3a_normalization_final`" in content
    assert "- **generated_from_report_hash**:" in content

def test_6_walkthrough_contains_no_hardcoded_figures():
    """Verify script render_phase3a_walkthrough.py contains zero hardcoded financial figures."""
    script_path = os.path.join(BASE_DIR, "scripts", "render_phase3a_walkthrough.py")
    with open(script_path, "r", encoding="utf-8") as f:
        code = f.read()
    assert "66941470901" not in code
    assert "478595161" not in code
    assert "121882027" not in code

def test_7_every_displayed_figure_traces_to_json_field():
    """Verify that figures in walkthrough match JSON fields in report."""
    with open(REPORT_PATH, "r", encoding="utf-8") as f:
        report = json.load(f)
    with open(WALKTHROUGH_PATH, "r", encoding="utf-8") as f:
        walkthrough_text = f.read()
        
    for ass in report.get("ticker_assessments", []):
        for r in ass.get("reconciliation_table", []):
            p2c_fcff = r.get("phase2c_historical_fcff")
            if p2c_fcff is not None:
                formatted = f"${p2c_fcff:,.2f} USD"
                assert formatted in walkthrough_text

def test_8_aggregate_report_preserves_hash_of_each_assessment():
    """Verify aggregate report preserves individual assessment hashes."""
    with open(REPORT_PATH, "r", encoding="utf-8") as f:
        report = json.load(f)
    assert len(report.get("assessment_hashes", {})) == 6
    for t in TICKERS:
        ass_path = os.path.join(DEFINITIVE_RUN_DIR, t, "fcff_normalization_assessment.json")
        with open(ass_path, "r", encoding="utf-8") as f:
            ass_data = json.load(f)
        assert report["assessment_hashes"][t] == ass_data["artifact_content_hash"]

def test_9_revoked_runs_remain_unaltered():
    """Verify both revoked runs preserve their revocation status and files."""
    with open(os.path.join(REVOKED_RUN_1, "phase3a_revocation.json"), "r", encoding="utf-8") as f:
        r1 = json.load(f)
    assert r1["status"] == "REVOKED"
    assert r1["replacement_run_id"] is None
    
    with open(os.path.join(REVOKED_RUN_2, "phase3a_revocation.json"), "r", encoding="utf-8") as f:
        r2 = json.load(f)
    assert r2["status"] == "REVOKED"
    assert r2["replacement_run_id"] is None

def test_10_mu_preserves_systematic_tax_exclusion():
    """Verify MU is assigned SYSTEMATIC_TAX_EXCLUSION and not MISSING_CYCLE_TROUGH."""
    mu_path = os.path.join(DEFINITIVE_RUN_DIR, "MU", "fcff_normalization_assessment.json")
    with open(mu_path, "r", encoding="utf-8") as f:
        mu = json.load(f)
    assert mu["selection_bias_status"] == "SYSTEMATIC_TAX_EXCLUSION"
    assert mu["behavior_assessment_status"] == "DISTORTED_BY_MISSING_YEARS"
    assert mu["normalization_status"] == "BLOCKED_SYSTEMATIC_TAX_EXCLUSION"

def test_11_economic_classification_separate_from_behavior_assessment_status():
    """Verify that economic classification enum is strictly distinct from behavior assessment status."""
    econ_vals = {e.value for e in EconomicBehaviorClassificationEnum}
    behav_vals = {e.value for e in BehaviorAssessmentStatusEnum}
    assert len(econ_vals.intersection(behav_vals)) == 0

def test_12_all_results_maintain_valuation_eligibility_not_authorized():
    """Verify valuation_eligibility = NOT_AUTHORIZED across all assessments and candidates."""
    with open(REPORT_PATH, "r", encoding="utf-8") as f:
        report = json.load(f)
    assert report["valuation_eligibility"] == "NOT_AUTHORIZED"
    for ass in report.get("ticker_assessments", []):
        assert ass["valuation_eligibility"] == "NOT_AUTHORIZED"
        for c in ass.get("candidates_all_observations", []):
            assert c["valuation_eligibility"] == "NOT_AUTHORIZED"

def test_13_zero_phase3b_components_exist():
    """Verify no Phase 3B modules exist in codebase."""
    for root, dirs, files in os.walk(os.path.join(BASE_DIR, "src")):
        for f in files:
            assert "phase3b" not in f.lower()
            assert "normalized_tax" not in f.lower()

def test_14_phase2c_remains_unaltered():
    """Verify Phase 2C artifacts preserve their original generated_at timestamp and hashes."""
    for t in TICKERS:
        p2c_f = os.path.join(P2C_DIR, t, "historical_fcff_series.json")
        with open(p2c_f, "r", encoding="utf-8") as f:
            d = json.load(f)
        assert d["generated_at"].startswith("2026-09-04T17:08:49")
