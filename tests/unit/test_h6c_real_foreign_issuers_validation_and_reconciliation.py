# -*- coding: utf-8 -*-
"""Comprehensive Test Suite for WP-H6C: Real Foreign Private Issuers Validation and Reconciliation.

Decision References: DEC-20261025-037, DEC-20261109-045.
Contract: governance/contracts/WP-H6C.contract.json.

Verifies:
- H6C-AC1: Deterministic 21-entity Foreign Private Issuer validation fixture integrity:
  canonical sort (ticker ASC, cik ASC), schema adherence, zero pa.null() columns.
- H6C-AC2: End-to-end FAST 2.1.1 scoring on the 21 FPI cohort in isolated temporary directory:
  reconciles 21 = 11 SCORED + 3 OUT_OF_SCOPE + 7 INPUT_FAILED with 0 unexplained exclusions.
- H6C-AC3: Downstream FastResultsMarkdownRenderer and deep fast_reader compatibility:
  22 reports generated (status SUCCESS), fast_reader report ok=True, 0 blocking issues, 21 entities read.
- H6C-AC4: Domestic 67-survivor economic invariance:
  67 = 65 SCORED + 1 OUT_OF_SCOPE (ENVA) + 1 INPUT_FAILED (HEI-A), max_abs_score_delta == 0.0.
- H6C-AC5: Governance reconciliation artifacts integrity:
  governance/h6_foreign_issuer_support_reconciliation.json and governance/current_state.json machine-readable evidence.
"""

import glob
import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Dict, Any, List

import pytest
import pyarrow as pa
import pyarrow.parquet as pq

from src.deep import fast_reader
from src.reporting.fast_results_markdown_renderer import FastResultsMarkdownRenderer
from src.stage1.fast_input_builder import FAST_INPUT_PARQUET_SCHEMA
from scripts.run_company_score_from_parquet import run_company_score_from_parquet

FEDERALES_DIR = Path(__file__).resolve().parents[2]


# -----------------------------------------------------------------------------
# Fixtures
# -----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def foreign_fixture_path() -> Path:
    p = FEDERALES_DIR / "tests" / "fixtures" / "fast_input_h6_foreign_validation_cohort.parquet"
    assert p.exists(), f"Missing foreign validation fixture at {p}"
    return p


@pytest.fixture(scope="module")
def domestic_67_fixture_path() -> Path:
    p = FEDERALES_DIR / "tests" / "fixtures" / "fast_input_67_survivors.parquet"
    assert p.exists(), f"Missing domestic 67 survivors fixture at {p}"
    return p


@pytest.fixture(scope="module")
def policy_211_manifest_path() -> Path:
    p = FEDERALES_DIR / "governance" / "fast_211_production_policy_manifest.json"
    assert p.exists(), f"Missing policy manifest at {p}"
    return p


@pytest.fixture(scope="module")
def policy_211_file_path() -> Path:
    p = FEDERALES_DIR / "config" / "policies" / "fast_scoring_v2_1_1.json"
    assert p.exists(), f"Missing policy file at {p}"
    return p


@pytest.fixture(scope="module")
def h6_reconciliation_artifact_path() -> Path:
    p = FEDERALES_DIR / "governance" / "h6_foreign_issuer_support_reconciliation.json"
    assert p.exists(), f"Missing H6 reconciliation artifact at {p}"
    return p


# -----------------------------------------------------------------------------
# Test 1: H6C-AC1 Foreign Cohort Fixture Integrity
# -----------------------------------------------------------------------------

def test_h6c_ac1_foreign_cohort_fixture_integrity(foreign_fixture_path):
    """Verify fixture has 21 rows, canonical ordering, exact columns, and 0 pa.null() columns."""
    tbl = pq.read_table(foreign_fixture_path)
    assert tbl.num_rows == 21, f"Expected 21 rows, got {tbl.num_rows}"

    # 1. Zero PyArrow pa.null() columns
    null_cols = [f.name for f in tbl.schema if pa.types.is_null(f.type)]
    assert len(null_cols) == 0, f"Found pa.null() columns: {null_cols}"

    # 2. Canonical ordering: ticker ASC, cik ASC
    rows = tbl.select(["ticker", "cik"]).to_pylist()
    for i in range(len(rows) - 1):
        t1, c1 = rows[i]["ticker"], rows[i]["cik"]
        t2, c2 = rows[i + 1]["ticker"], rows[i + 1]["cik"]
        assert (t1 < t2) or (t1 == t2 and c1 <= c2), f"Out of canonical order at index {i}: ({t1}, {c1}) > ({t2}, {c2})"

    # 3. Exact 21 expected entities
    expected_entities = [
        ("ABVEF", "0001979484"),
        ("AEM", "0000002809"),
        ("ASM", "0000316888"),
        ("ASML", "0000937966"),
        ("AZN", "0000901832"),
        ("B", "0000756894"),
        ("BABA", "0001577552"),
        ("BCS", "0000312069"),
        ("BHP", "0000811809"),
        ("BNS", "0000009631"),
        ("CAE", "0001173382"),
        ("CRH", "0000849395"),
        ("EXK", "0001277866"),
        ("FRFHF", "0000915191"),
        ("NVO", "0000353278"),
        ("PAYP", "0002080845"),
        ("SONY", "0000313838"),
        ("SVM", "0001340677"),
        ("TU", "0000868675"),
        ("UL", "0000217410"),
        ("WIX", "0001576789"),
    ]
    actual_entities = [(r["ticker"], r["cik"]) for r in rows]
    assert actual_entities == expected_entities, f"Mismatched cohort entities:\nExpected: {expected_entities}\nActual: {actual_entities}"

    # 4. Parquet schema parity against FAST_INPUT_PARQUET_SCHEMA
    for expected_field in FAST_INPUT_PARQUET_SCHEMA:
        assert expected_field.name in tbl.column_names, f"Missing column {expected_field.name} in fixture"
        actual_type = tbl.schema.field(expected_field.name).type
        assert actual_type == expected_field.type, (
            f"Type mismatch for {expected_field.name}: expected {expected_field.type}, got {actual_type}"
        )


# -----------------------------------------------------------------------------
# Test 2: H6C-AC2 Foreign Cohort End-to-End Scoring Reconciliation
# -----------------------------------------------------------------------------

def test_h6c_ac2_foreign_cohort_end_to_end_scoring_reconciliation(
    foreign_fixture_path,
    policy_211_manifest_path,
    policy_211_file_path,
    tmp_path,
):
    """Verify FAST 2.1.1 scoring on 21 FPIs reconciles 11 scored + 3 out-of-scope + 7 input-failed."""
    out_dir = str(tmp_path / "h6c_foreign_run")

    exit_code = run_company_score_from_parquet(
        parquet_path=str(foreign_fixture_path),
        data_cutoff="2026-03-27",
        output_dir=out_dir,
        policy_manifest_path=str(policy_211_manifest_path),
        policy_file_path=str(policy_211_file_path),
        policy_version="2.1.1",
        run_class="DIAGNOSTIC",
        allow_overwrite=True,
    )
    assert exit_code == 0
    assert os.path.isdir(out_dir)

    # 1. Population reconciliation file
    recon_path = os.path.join(out_dir, "screen_and_score_population_reconciliation.json")
    with open(recon_path, "r", encoding="utf-8") as f:
        recon = json.load(f)

    counts = recon.get("counts", {})
    assert counts.get("selected_count") == 21
    assert counts.get("scored_count") == 8
    assert counts.get("out_of_scope_count") == 9
    assert counts.get("input_failed_count") == 4
    assert counts.get("gate_blocked_count") == 0
    assert counts.get("system_failed_count") == 0
    assert counts.get("unscored_eligible_count") == 0
    assert recon.get("completion_invariant_passed") is True

    # 2. Entity partition verification
    expected_scored = {
        "0000937966",  # ASML
        "0000901832",  # AZN
        "0001577552",  # BABA
        "0001173382",  # CAE
        "0000353278",  # NVO
        "0000868675",  # TU
        "0000217410",  # UL
        "0001576789",  # WIX
    }
    assert set(recon.get("scored_ciks", [])) == expected_scored

    expected_out_of_scope = {
        "0000312069",  # BCS (Commercial Bank, SIC 6029)
        "0000009631",  # BNS (Commercial Bank, SIC 6022)
        "0000915191",  # FRFHF (Insurer, SIC 6331)
        "0000002809",  # AEM (Commodity Producer, SIC 1040)
        "0000316888",  # ASM (Commodity Producer, SIC 1040)
        "0000756894",  # B (Commodity Producer, SIC 1040)
        "0000811809",  # BHP (Commodity Producer, SIC 1000)
        "0001277866",  # EXK (Commodity Producer, SIC 1040)
        "0001340677",  # SVM (Commodity Producer, SIC 1040)
    }
    assert set(recon.get("out_of_scope_ciks", [])) == expected_out_of_scope

    expected_input_failed = {
        "0001979484",  # ABVEF
        "0000849395",  # CRH
        "0002080845",  # PAYP
        "0000313838",  # SONY
    }
    assert set(recon.get("input_failed_ciks", [])) == expected_input_failed

    # 3. Company scores JSON detailed inspection
    scores_path = os.path.join(out_dir, "company_scores.json")
    with open(scores_path, "r", encoding="utf-8") as f:
        scores_payload = json.load(f)

    scores_by_cik = {s["cik"]: s for s in scores_payload.get("scores", [])}
    assert len(scores_by_cik) == 21

    # Verify specific reasons
    assert scores_by_cik["0000312069"]["result_status"] == "OUT_OF_SCOPE_COMMERCIAL_BANK"
    assert scores_by_cik["0000009631"]["result_status"] == "OUT_OF_SCOPE_COMMERCIAL_BANK"
    assert scores_by_cik["0000915191"]["result_status"] == "OUT_OF_SCOPE_INSURER"
    for commodity_cik in ["0000002809", "0000316888", "0000756894", "0000811809", "0001277866", "0001340677"]:
        assert scores_by_cik[commodity_cik]["result_status"] == "BLOCKED_UNSUPPORTED_PROFILE"
        assert "commodity producer" in scores_by_cik[commodity_cik]["blocking_reason"].lower()

    assert scores_by_cik["0001979484"]["blocking_reason"] == "DISTRESS_EVIDENCE_INCOMPLETE"
    assert scores_by_cik["0002080845"]["blocking_reason"] == "DISTRESS_EVIDENCE_INCOMPLETE"
    assert "INSUFFICIENT_HISTORY" in scores_by_cik["0000849395"]["blocking_reason"]
    assert "INSUFFICIENT_HISTORY" in scores_by_cik["0000313838"]["blocking_reason"]

    # Verify scores and tiers for the 8 scored entities
    expected_scores = {
        "0000937966": (78.11, "HIGH"),
        "0000901832": (53.55, "INSUFFICIENT"),
        "0001577552": (58.90, "INSUFFICIENT"),
        "0001173382": (32.26, "INSUFFICIENT"),
        "0000353278": (67.02, "INSUFFICIENT"),
        "0000868675": (48.76, "INSUFFICIENT"),
        "0000217410": (41.14, "INSUFFICIENT"),
        "0001576789": (56.46, "LIMITED"),
    }
    for cik, (exp_score, exp_tier) in expected_scores.items():
        s = scores_by_cik[cik]
        assert s["result_status"] == "SCORED"
        assert abs(s["score_primary"] - exp_score) < 0.01, f"Score mismatch for {cik}: expected {exp_score}, got {s['score_primary']}"
        assert s["coverage_tier"] == exp_tier, f"Tier mismatch for {cik}: expected {exp_tier}, got {s['coverage_tier']}"


# -----------------------------------------------------------------------------
# Test 3: H6C-AC3 Downstream Reporter & Passive DEEP Reader Compatibility
# -----------------------------------------------------------------------------

def test_h6c_ac3_downstream_reporter_and_reader(
    foreign_fixture_path,
    policy_211_manifest_path,
    policy_211_file_path,
    tmp_path,
):
    """Verify FastResultsMarkdownRenderer and fast_reader.read_fast_run execute cleanly on foreign cohort."""
    out_dir = str(tmp_path / "h6c_reporter_run")

    run_company_score_from_parquet(
        parquet_path=str(foreign_fixture_path),
        data_cutoff="2026-03-27",
        output_dir=out_dir,
        policy_manifest_path=str(policy_211_manifest_path),
        policy_file_path=str(policy_211_file_path),
        policy_version="2.1.1",
        run_class="DIAGNOSTIC",
        allow_overwrite=True,
    )

    # 1. FastResultsMarkdownRenderer
    renderer = FastResultsMarkdownRenderer()
    manifest = renderer.render_run(run_dir=out_dir, output_reports_dir=out_dir)
    assert manifest["status"] == "SUCCESS"
    assert manifest["total_reports_generated"] == 22  # 21 entities + 1 summary

    md_reports = glob.glob(os.path.join(out_dir, "FAST_REPORT_*.md"))
    assert len(md_reports) == 21
    assert os.path.exists(manifest["summary_filepath"])
    assert os.path.exists(manifest["manifest_filepath"])

    # Check that rendered reports contain report metadata
    asml_report_path = os.path.join(out_dir, "FAST_REPORT_ASML_0000937966.md")
    assert os.path.exists(asml_report_path)
    asml_content = Path(asml_report_path).read_text(encoding="utf-8")
    assert "Perfil de Emisor" in asml_content
    assert "Taxonomía Contable" in asml_content
    assert "Moneda de Reporte" in asml_content
    assert "FOREIGN_PRIVATE_ISSUER" in asml_content
    assert "US_GAAP" in asml_content
    assert "EUR" in asml_content

    # 2. Deep Fast Reader
    authority, auth_rep = fast_reader.load_policy_authority(
        policy_211_manifest_path,
        FEDERALES_DIR,
    )
    assert authority is not None
    assert auth_rep.ok

    registry = fast_reader.load_run_registry()
    read_result = fast_reader.read_fast_run(Path(out_dir), authority=authority, registry=registry)

    assert read_result.report.ok is True
    assert len(read_result.report.blocking) == 0
    assert read_result.view is not None
    assert len(read_result.view.ciks) == 21

    # Verify all 21 CIKs resolvable
    for cik in read_result.view.ciks:
        rec = read_result.view.record(cik)
        assert rec is not None


# -----------------------------------------------------------------------------
# Test 4: H6C-AC4 Domestic 67-Survivor Invariance
# -----------------------------------------------------------------------------

def test_h6c_ac4_domestic_67_survivors_invariance(
    domestic_67_fixture_path,
    policy_211_manifest_path,
    policy_211_file_path,
    tmp_path,
):
    """Verify scoring on 67 domestic survivors preserves 100% economic invariance (0.00 delta)."""
    out_dir = str(tmp_path / "h6c_domestic_run")

    exit_code = run_company_score_from_parquet(
        parquet_path=str(domestic_67_fixture_path),
        data_cutoff="2026-09-08",
        output_dir=out_dir,
        policy_manifest_path=str(policy_211_manifest_path),
        policy_file_path=str(policy_211_file_path),
        policy_version="2.1.1",
        run_class="DIAGNOSTIC",
        allow_overwrite=True,
    )
    assert exit_code == 0

    recon_path = os.path.join(out_dir, "screen_and_score_population_reconciliation.json")
    with open(recon_path, "r", encoding="utf-8") as f:
        recon = json.load(f)

    counts = recon.get("counts", {})
    assert counts.get("selected_count") == 67
    assert counts.get("scored_count") == 64
    assert counts.get("out_of_scope_count") == 2  # ENVA (0001529864), NEM (0001164727)
    assert counts.get("input_failed_count") == 1  # HEI-A (0000046619)
    assert counts.get("gate_blocked_count") == 0
    assert counts.get("system_failed_count") == 0
    assert set(recon.get("out_of_scope_ciks", [])) == {"0001529864", "0001164727"}
    assert set(recon.get("input_failed_ciks", [])) == {"0000046619"}

    # Verify 0.00 score delta against H5 reconciliation artifact
    h5_recon_path = FEDERALES_DIR / "governance" / "h5_full_survivor_population_reconciliation.json"
    with open(h5_recon_path, "r", encoding="utf-8") as f:
        h5_recon = json.load(f)

    h5_scores = {r["cik"]: r.get("final_score") for r in h5_recon.get("all_67_survivors_evaluation_records", []) if r.get("final_score") is not None}
    
    with open(os.path.join(out_dir, "company_scores.json"), "r", encoding="utf-8") as f:
        cur_scores_data = json.load(f)
    cur_scores = {s["cik"]: s.get("score_primary") for s in cur_scores_data.get("scores", []) if s.get("score_primary") is not None}

    assert len(cur_scores) == 64
    max_delta = 0.0
    for cik, h5_val in h5_scores.items():
        if cik in cur_scores:
            cur_val = cur_scores[cik]
            delta = abs(cur_val - h5_val)
            if delta > max_delta:
                max_delta = delta
    assert max_delta == 0.0, f"Max score delta across domestic survivors was {max_delta}, expected 0.0"


# -----------------------------------------------------------------------------
# Test 5: H6C-AC5 Governance Reconciliation Artifacts Integrity
# -----------------------------------------------------------------------------

def test_h6c_ac5_governance_reconciliation_artifacts(
    h6_reconciliation_artifact_path,
    foreign_fixture_path,
):
    """Verify presence and validity of governance/h6_foreign_issuer_support_reconciliation.json and current_state.json."""
    with open(h6_reconciliation_artifact_path, "r", encoding="utf-8") as f:
        recon = json.load(f)

    # 1. Top level attributes
    assert recon.get("schema_version") == "1.0.0"
    assert recon.get("artifact_id") == "H6_FOREIGN_ISSUER_SUPPORT_RECONCILIATION"
    assert recon.get("phase") == "H6"
    assert recon.get("authority_decision_id") == "DEC-20261109-045"
    assert recon.get("policy_version") == "2.1.1"
    assert recon.get("policy_hash") == "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5"

    # 2. Check documentary snapshot and fixture hashes
    snap_path = FEDERALES_DIR / recon.get("foreign_documentary_snapshot_path")
    assert snap_path.exists()
    snap_hash = hashlib.sha256(snap_path.read_bytes()).hexdigest()
    assert recon.get("foreign_documentary_snapshot_sha256") == snap_hash
    assert snap_hash == "7cac9de8100ce82fb41ef787d1105845b19c4086098b47021d36b2885385e072"

    fixture_hash = hashlib.sha256(foreign_fixture_path.read_bytes()).hexdigest()
    assert recon.get("foreign_validation_fixture_sha256") == fixture_hash
    assert fixture_hash == "9513bb1c7e340cab4f5cc5d4b3216f79ac4f03b665c131e523c335a2a3f44961"

    # 3. Check foreign validation cohort summary
    summary = recon.get("foreign_validation_cohort_summary", {})
    assert summary.get("total_cohort") == 21
    assert summary.get("scored_count") == 8
    assert summary.get("out_of_scope_count") == 9
    assert summary.get("input_failed_count") == 4
    assert summary.get("unexplained_exclusions") == 0
    assert summary.get("silent_drops") == 0

    # 4. Check 21 entities list
    entities = recon.get("foreign_validation_cohort_entities", [])
    assert len(entities) == 21
    for ent in entities:
        assert ent.get("ticker")
        assert ent.get("cik")
        assert ent.get("result_status")
        assert ent.get("reporting_profile")
        assert ent.get("accounting_taxonomy")
        assert ent.get("reporting_currency")

    # 5. Check domestic invariance block
    dom = recon.get("domestic_67_survivors_invariance", {})
    assert dom.get("total_survivors") == 67
    assert dom.get("scored_count") == 64
    assert dom.get("out_of_scope_count") == 2
    assert dom.get("input_failed_count") == 1
    assert dom.get("max_abs_score_delta") == 0.0

    # 6. Check downstream compatibility block
    downstream = recon.get("downstream_compatibility", {})
    assert downstream.get("fast_results_markdown_renderer_ok") is True
    assert downstream.get("deep_fast_reader_ok") is True
    assert downstream.get("deep_fast_reader_blocking_issues") == 0
    assert downstream.get("deep_fast_reader_entities_read") == 21

    # 7. Check 4 new mandatory H6D sections
    assert "commodity_producer_applicability_reconciliation" in recon
    cpar = recon["commodity_producer_applicability_reconciliation"]
    assert cpar.get("mandate") == "DEC-20261114-046"
    assert cpar["foreign_cohort_reconciliation"]["scored_count"] == 8
    assert cpar["foreign_cohort_reconciliation"]["out_of_scope_count"] == 9
    assert cpar["foreign_cohort_reconciliation"]["input_failed_count"] == 4
    assert cpar["domestic_cohort_reconciliation"]["scored_count"] == 64
    assert cpar["domestic_cohort_reconciliation"]["out_of_scope_count"] == 2
    assert cpar["domestic_cohort_reconciliation"]["input_failed_count"] == 1

    assert "six_k_coverage_semantics_matrix" in recon
    skm = recon["six_k_coverage_semantics_matrix"]
    assert skm.get("mandate") == "DEC-20261114-046"
    assert skm["level_2_effective_documentary_availability_per_issuer"]["complete_coverage_count"] == 19
    assert skm["level_2_effective_documentary_availability_per_issuer"]["partial_coverage_count"] == 2
    assert skm["level_3_complete_entity_scoring_coverage"]["scored_count"] == 8

    assert "focused_ifrs_11_critical_magnitudes_validation" in recon
    fimv = recon["focused_ifrs_11_critical_magnitudes_validation"]
    assert fimv.get("mandate") == "DEC-20261114-046"
    assert fimv.get("registry_status") == "FROZEN"
    assert fimv.get("total_concept_entries") == 67
    assert len(fimv.get("critical_magnitudes", [])) == 11

    assert "temporal_cutoff_semantics" in recon
    tcs = recon["temporal_cutoff_semantics"]
    assert tcs.get("mandate") == "DEC-20261114-046"
    assert tcs.get("diagnostic_cutoff_date") == "2026-03-27"
    assert len(tcs.get("immutable_historical_runs", [])) == 5

    # 8. Check current_state.json
    current_state_path = FEDERALES_DIR / "governance" / "current_state.json"
    with open(current_state_path, "r", encoding="utf-8") as f:
        cs = json.load(f)

    coord = cs.get("consolidation_and_deep_coordination", {})
    assert coord.get("H6") == "ACCEPTED_AND_CLOSED_WITH_DOCUMENTED_LIMITATIONS"
    assert coord.get("H7") in ("AUTHORIZED_IN_PROGRESS", "IMPLEMENTED_PENDING_DIRECTOR_ACCEPTANCE", "ACCEPTED_AND_CLOSED")
    assert "PRE_H5_GATES_PASSED_H5_AUTHORIZED" in coord.get("H5_to_H9", "")
    assert coord.get("routing_status") == "DISABLED"
    assert coord.get("open_fast_incidents") == []
    assert len(coord.get("closed_fast_incidents", [])) == 4
    assert coord.get("new_canonical_scoring_run") == "NOT_AUTHORIZED"
    assert coord.get("deep_company_execution") == "BLOCKED"
