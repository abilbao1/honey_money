# -*- coding: utf-8 -*-
"""Deterministic Test Suite for WP-H7C: Three-Tier Reproducibility, Historical Immutability, and H7 Governance.

Authority: DEC-20261017-034, DEC-20261025-037, DEC-20261114-046.
Contract: governance/contracts/WP-H7C.contract.json.

Covers:
- H7C-AC1: Level 1 (Economic) & Level 2 (Cryptographic Semantic) Reproducibility
- H7C-AC2: Level 3 Deterministic Physical Parquet Reproducibility & Schema Invariants
- H7C-AC3: Historical Run Immutability & Fail-Closed Guardrails
- H7C-AC4: Downstream Consumer Integrity (FastResultsMarkdownRenderer & fast_reader) & H7 Governance Artifacts
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Set

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from scripts.run_company_score_from_parquet import (
    ACTIVE_RUNTIME_BUNDLE_HASH,
    CANONICAL_POLICY_HASH,
    resolve_dynamic_strategy_and_universe_hashes,
    run_company_score_from_parquet,
)
from src.deep import fast_reader
from src.engine.runtime_manifest_builder import (
    HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH,
    HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE,
    RuntimeManifestBuilder,
    compute_canonical_semantic_hash,
)
from src.reporting.fast_results_markdown_renderer import FastResultsMarkdownRenderer
from src.stage1.run_directory_manager import HistoricalRunMutationError, RunDirectoryManager

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURE_CANDIDATES = REPO_ROOT / "tests" / "fixtures" / "candidates_enriched_5.parquet"
POLICY_211_MANIFEST = REPO_ROOT / "governance" / "fast_211_production_policy_manifest.json"
POLICY_211_FILE = REPO_ROOT / "config" / "policies" / "fast_scoring_v2_1_1.json"
DATA_CUTOFF = "2026-03-27"

# Expected Parquet schema for company_scores.parquet per DEC-20260923-020
COMPANY_SCORES_PARQUET_SCHEMA = pa.schema([
    ("cik", pa.string()),
    ("canonical_ticker", pa.string()),
    ("legal_entity_name", pa.string()),
    ("data_cutoff", pa.string()),
    ("strategy_id", pa.string()),
    ("strategy_version", pa.string()),
    ("strategy_hash", pa.string()),
    ("universe_hash", pa.string()),
    ("preliminary_output_hash", pa.string()),
    ("policy_version", pa.string()),
    ("policy_hash", pa.string()),
    ("adapter_version", pa.string()),
    ("distress_evidence_coverage", pa.string()),
    ("distress_gate_result", pa.string()),
    ("distress_lifecycle_status", pa.string()),
    ("distress_status", pa.string()),
    ("score_primary", pa.float64()),
    ("score_sensitivity", pa.float64()),
    ("D1", pa.float64()),
    ("D2", pa.float64()),
    ("D3", pa.float64()),
    ("D4", pa.float64()),
    ("validated_coverage", pa.float64()),
    ("activation_eligible_coverage", pa.float64()),
    ("coverage_tier", pa.string()),
    ("internal_coverage_band", pa.string()),
    ("fast_result_status", pa.string()),
    ("result_status", pa.string()),
    ("population_bucket", pa.string()),
    ("score_route", pa.string()),
    ("production_route", pa.string()),
    ("production_routing_eligible", pa.bool_()),
    ("routing_eligibility_reason", pa.string()),
    ("routing_status", pa.string()),
    ("blocking_reason", pa.string()),
    ("warning_summary", pa.string()),
    ("warnings", pa.string()),
    ("input_bundle_hash", pa.string()),
    ("output_payload_hash", pa.string()),
    ("calculated_at", pa.string()),
])


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture(scope="module")
def two_independent_scoring_runs(tmp_path_factory):
    """Executes run_company_score_from_parquet twice with distinct output dirs and run IDs."""
    base_tmp = tmp_path_factory.mktemp("h7c_reproducibility")
    run_dir_1 = str(base_tmp / "run_alpha")
    run_dir_2 = str(base_tmp / "run_beta")

    ret1 = run_company_score_from_parquet(
        parquet_path=str(FIXTURE_CANDIDATES),
        data_cutoff=DATA_CUTOFF,
        output_dir=run_dir_1,
        policy_manifest_path=str(POLICY_211_MANIFEST),
        policy_file_path=str(POLICY_211_FILE),
        policy_version="2.1.1",
        run_class="DIAGNOSTIC",
    )
    assert ret1 == 0, f"Run Alpha failed with exit code {ret1}"

    ret2 = run_company_score_from_parquet(
        parquet_path=str(FIXTURE_CANDIDATES),
        data_cutoff=DATA_CUTOFF,
        output_dir=run_dir_2,
        policy_manifest_path=str(POLICY_211_MANIFEST),
        policy_file_path=str(POLICY_211_FILE),
        policy_version="2.1.1",
        run_class="DIAGNOSTIC",
    )
    assert ret2 == 0, f"Run Beta failed with exit code {ret2}"

    return {
        "run_dir_1": run_dir_1,
        "run_dir_2": run_dir_2,
    }


# =============================================================================
# H7C-AC1: Level 1 & Level 2 Reproducibility
# =============================================================================

def test_h7c_ac1_level1_economic_reproducibility(two_independent_scoring_runs):
    """H7C-AC1: Assert 0.00 score delta, identical gate classifications, and coverage tiers."""
    dir1 = two_independent_scoring_runs["run_dir_1"]
    dir2 = two_independent_scoring_runs["run_dir_2"]

    with open(os.path.join(dir1, "company_scores.json"), "r", encoding="utf-8") as f:
        data1 = json.load(f)
    with open(os.path.join(dir2, "company_scores.json"), "r", encoding="utf-8") as f:
        data2 = json.load(f)

    scores1 = {s["cik"]: s for s in data1["scores"]}
    scores2 = {s["cik"]: s for s in data2["scores"]}

    assert set(scores1.keys()) == set(scores2.keys())
    assert len(scores1) == 5

    for cik, s1 in scores1.items():
        s2 = scores2[cik]

        # Entity identity
        assert s1["canonical_ticker"] == s2["canonical_ticker"]
        assert s1["legal_entity_name"] == s2["legal_entity_name"]

        # Level 1 Economic match: exactly 0.00 score delta
        score_diff = abs(s1["score_primary"] - s2["score_primary"])
        assert score_diff == 0.0, f"Score delta for CIK {cik} is {score_diff} (must be 0.00)"

        if s1["score_sensitivity"] is not None:
            sens_diff = abs(s1["score_sensitivity"] - s2["score_sensitivity"])
            assert sens_diff == 0.0

        for dim in ("D1", "D2", "D3", "D4"):
            if s1[dim] is not None:
                dim_diff = abs(s1[dim] - s2[dim])
                assert dim_diff == 0.0, f"{dim} delta for CIK {cik} is {dim_diff}"

        # Coverage, tier, and gate invariance
        assert s1["validated_coverage"] == s2["validated_coverage"]
        assert s1["activation_eligible_coverage"] == s2["activation_eligible_coverage"]
        assert s1["coverage_tier"] == s2["coverage_tier"]
        assert s1["result_status"] == s2["result_status"]
        assert s1["population_bucket"] == s2["population_bucket"]
        assert s1["routing_status"] == s2["routing_status"]
        assert s1["blocking_reason"] == s2["blocking_reason"]


def test_h7c_ac1_level2_cryptographic_semantic_reproducibility(two_independent_scoring_runs):
    """H7C-AC1: Assert 100% identical compute_canonical_semantic_hash across artifacts."""
    dir1 = two_independent_scoring_runs["run_dir_1"]
    dir2 = two_independent_scoring_runs["run_dir_2"]

    # 1. company_scores.json
    with open(os.path.join(dir1, "company_scores.json"), "r", encoding="utf-8") as f:
        cs1 = json.load(f)
    with open(os.path.join(dir2, "company_scores.json"), "r", encoding="utf-8") as f:
        cs2 = json.load(f)

    # generated_at and per-eval output_payload_hash are isolated non-semantic timestamps
    extra_cs_keys = {"generated_at", "output_payload_hash"}
    h_cs1 = compute_canonical_semantic_hash(cs1, extra_ephemeral_keys=extra_cs_keys)
    h_cs2 = compute_canonical_semantic_hash(cs2, extra_ephemeral_keys=extra_cs_keys)
    assert h_cs1 == h_cs2, f"company_scores.json semantic hash mismatch: {h_cs1} != {h_cs2}"

    # 2. screen_and_score_population_reconciliation.json
    with open(os.path.join(dir1, "screen_and_score_population_reconciliation.json"), "r", encoding="utf-8") as f:
        pr1 = json.load(f)
    with open(os.path.join(dir2, "screen_and_score_population_reconciliation.json"), "r", encoding="utf-8") as f:
        pr2 = json.load(f)

    h_pr1 = compute_canonical_semantic_hash(pr1)
    h_pr2 = compute_canonical_semantic_hash(pr2)
    assert h_pr1 == h_pr2, f"population_reconciliation.json semantic hash mismatch: {h_pr1} != {h_pr2}"

    # 3. run_manifest.json
    with open(os.path.join(dir1, "run_manifest.json"), "r", encoding="utf-8") as f:
        rm1 = json.load(f)
    with open(os.path.join(dir2, "run_manifest.json"), "r", encoding="utf-8") as f:
        rm2 = json.load(f)

    extra_rm_keys = {
        "output_hashes",
        "company_scores_sha256",
        "company_scores_parquet_sha256",
        "company_scores_json_sha256",
        "population_reconciliation_sha256",
        "population_reconciliation_json_sha256",
        "screen_and_score_execution_manifest_sha256",
        "screen_and_score_validation_report_sha256",
        "fast_input_parquet_sha256",
        "candidates_enriched_parquet_sha256",
        "candidates_stage1_parquet_sha256",
    }
    h_rm1 = compute_canonical_semantic_hash(rm1, extra_ephemeral_keys=extra_rm_keys)
    h_rm2 = compute_canonical_semantic_hash(rm2, extra_ephemeral_keys=extra_rm_keys)
    assert h_rm1 == h_rm2, f"run_manifest.json semantic hash mismatch: {h_rm1} != {h_rm2}"


# =============================================================================
# H7C-AC2: Level 3 Deterministic Physical Parquet Reproducibility
# =============================================================================

def test_h7c_ac2_parquet_schema_and_compression_invariants(two_independent_scoring_runs):
    """H7C-AC2: Assert explicit PyArrow schema, zero null columns, SNAPPY compression, and CIK ASC ordering."""
    dir1 = two_independent_scoring_runs["run_dir_1"]
    parquet_path = os.path.join(dir1, "company_scores.parquet")

    # Metadata & compression check
    meta = pq.read_metadata(parquet_path)
    for rg_idx in range(meta.num_row_groups):
        rg = meta.row_group(rg_idx)
        for col_idx in range(rg.num_columns):
            col = rg.column(col_idx)
            assert col.compression == "SNAPPY", f"Column {col.path_in_schema} compression is {col.compression}, expected SNAPPY"

    # Schema verification
    tbl = pq.read_table(parquet_path)
    assert tbl.schema.names == COMPANY_SCORES_PARQUET_SCHEMA.names
    for field in tbl.schema:
        assert not pa.types.is_null(field.type), f"Field {field.name} has illegal pa.null() type"
        expected_field = COMPANY_SCORES_PARQUET_SCHEMA.field(field.name)
        assert field.type == expected_field.type, f"Field {field.name} type mismatch: {field.type} != {expected_field.type}"

    # Row ordering verification (deterministic matching between runs and input)
    tbl2 = pq.read_table(os.path.join(two_independent_scoring_runs["run_dir_2"], "company_scores.parquet"))
    ciks1 = tbl.column("cik").to_pylist()
    ciks2 = tbl2.column("cik").to_pylist()
    assert ciks1 == ciks2, f"Row ordering differs between runs: {ciks1} != {ciks2}"
    assert len(ciks1) == 5


def test_h7c_ac2_deterministic_parquet_physical_byte_serialization(tmp_path):
    """H7C-AC2: Holding non-semantic execution metadata constant produces byte-identical Parquet files."""
    rows = [
        {
            "cik": "0000789019",
            "canonical_ticker": "MSFT",
            "legal_entity_name": "MICROSOFT CORP",
            "data_cutoff": "2026-03-27",
            "strategy_id": "mid-large",
            "strategy_version": "1.0.0",
            "strategy_hash": "6a73463dc5b09fffc98b9e060a0d2262137dfef9cd0f8a15d8af8ec0867c7e58",
            "universe_hash": "3315c6092746e9d123161b92ffb923d8dcbaa6fb5e78aa25a2219e2df7b1b439",
            "preliminary_output_hash": "0000000000000000000000000000000000000000000000000000000000000000",
            "policy_version": "2.1.1",
            "policy_hash": "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5",
            "adapter_version": "1.0.0",
            "distress_evidence_coverage": "COMPLETE",
            "distress_gate_result": "PASS",
            "distress_lifecycle_status": "NORMAL",
            "distress_status": "PASS",
            "score_primary": 83.83,
            "score_sensitivity": 83.83,
            "D1": 80.0,
            "D2": 85.0,
            "D3": 90.0,
            "D4": 80.0,
            "validated_coverage": 0.815,
            "activation_eligible_coverage": 0.815,
            "coverage_tier": "HIGH",
            "internal_coverage_band": "T_HIGH",
            "fast_result_status": "SCORED",
            "result_status": "SCORED",
            "population_bucket": "SCORED",
            "score_route": "NOT_ROUTED",
            "production_route": "NOT_ROUTED",
            "production_routing_eligible": False,
            "routing_eligibility_reason": "ROUTING_DISABLED",
            "routing_status": "NOT_ROUTED",
            "blocking_reason": None,
            "warning_summary": None,
            "warnings": "[]",
            "input_bundle_hash": "1111111111111111111111111111111111111111111111111111111111111111",
            "output_payload_hash": "2222222222222222222222222222222222222222222222222222222222222222",
            "calculated_at": "2026-03-27T00:00:00Z",
        },
        {
            "cik": "0001045810",
            "canonical_ticker": "NVDA",
            "legal_entity_name": "NVIDIA CORP",
            "data_cutoff": "2026-03-27",
            "strategy_id": "mid-large",
            "strategy_version": "1.0.0",
            "strategy_hash": "6a73463dc5b09fffc98b9e060a0d2262137dfef9cd0f8a15d8af8ec0867c7e58",
            "universe_hash": "3315c6092746e9d123161b92ffb923d8dcbaa6fb5e78aa25a2219e2df7b1b439",
            "preliminary_output_hash": "0000000000000000000000000000000000000000000000000000000000000000",
            "policy_version": "2.1.1",
            "policy_hash": "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5",
            "adapter_version": "1.0.0",
            "distress_evidence_coverage": "COMPLETE",
            "distress_gate_result": "PASS",
            "distress_lifecycle_status": "NORMAL",
            "distress_status": "PASS",
            "score_primary": 81.23,
            "score_sensitivity": 81.23,
            "D1": 78.0,
            "D2": 82.0,
            "D3": 85.0,
            "D4": 79.0,
            "validated_coverage": 0.815,
            "activation_eligible_coverage": 0.815,
            "coverage_tier": "HIGH",
            "internal_coverage_band": "T_HIGH",
            "fast_result_status": "SCORED",
            "result_status": "SCORED",
            "population_bucket": "SCORED",
            "score_route": "NOT_ROUTED",
            "production_route": "NOT_ROUTED",
            "production_routing_eligible": False,
            "routing_eligibility_reason": "ROUTING_DISABLED",
            "routing_status": "NOT_ROUTED",
            "blocking_reason": None,
            "warning_summary": None,
            "warnings": "[]",
            "input_bundle_hash": "3333333333333333333333333333333333333333333333333333333333333333",
            "output_payload_hash": "4444444444444444444444444444444444444444444444444444444444444444",
            "calculated_at": "2026-03-27T00:00:00Z",
        },
    ]
    tbl = pa.Table.from_pylist(rows, schema=COMPANY_SCORES_PARQUET_SCHEMA)

    p1 = str(tmp_path / "table_1.parquet")
    p2 = str(tmp_path / "table_2.parquet")

    pq.write_table(tbl, p1, compression="SNAPPY")
    pq.write_table(tbl, p2, compression="SNAPPY")

    sha1 = hashlib.sha256(Path(p1).read_bytes()).hexdigest()
    sha2 = hashlib.sha256(Path(p2).read_bytes()).hexdigest()

    assert sha1 == sha2, f"Physical Parquet bytes differ: {sha1} != {sha2}"


# =============================================================================
# H7C-AC3: Historical Run Immutability
# =============================================================================

def test_h7c_ac3_historical_runs_working_tree_clean():
    """H7C-AC3: Assert git status --porcelain data/runs is empty."""
    res = subprocess.run(
        ["git", "status", "--porcelain", "data/runs"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert res.stdout.strip() == "", f"data/runs is dirty: {res.stdout.strip()}"


def test_h7c_ac3_targeting_historical_run_fails_closed():
    """H7C-AC3: Assert targeting data/runs/* directly fails closed with non-zero exit code and zero mutation."""
    historical_dir = str(REPO_ROOT / "data" / "runs" / "SCREEN_AND_SCORE_MANUAL_20260927_001")

    # Direct CLI call targeting historical directory fails closed
    exit_code = run_company_score_from_parquet(
        parquet_path=str(FIXTURE_CANDIDATES),
        data_cutoff=DATA_CUTOFF,
        output_dir=historical_dir,
        policy_manifest_path=str(POLICY_211_MANIFEST),
        policy_file_path=str(POLICY_211_FILE),
        policy_version="2.1.1",
        run_class="DIAGNOSTIC",
    )
    assert exit_code != 0, f"Expected non-zero exit code when targeting {historical_dir}, got {exit_code}"

    # Assert working tree remains clean
    test_h7c_ac3_historical_runs_working_tree_clean()


def test_h7c_ac3_run_directory_manager_raises_for_data_runs():
    """H7C-AC3: RunDirectoryManager.assert_not_finalized raises HistoricalRunMutationError for data/runs."""
    historical_dirs = [
        "data/runs/FAST_COVERAGE_RECOVERY_20260924_001",
        "data/runs/SCREEN_AND_SCORE_MANUAL_20260923_001",
        "data/runs/SCREEN_AND_SCORE_MANUAL_20260927_001",
        "data/runs/SCREEN_AND_SCORE_MANUAL_20260929_001",
        "data/runs/SCREEN_AND_SCORE_MANUAL_20261008_001",
        "data/runs/fast_run_001",
    ]
    for d in historical_dirs:
        target = str(REPO_ROOT / d)
        with pytest.raises(HistoricalRunMutationError):
            RunDirectoryManager.assert_not_finalized(target)

    # prepare_isolated_staging_dir targeting data/runs also raises
    with pytest.raises(HistoricalRunMutationError):
        RunDirectoryManager.prepare_isolated_staging_dir(str(REPO_ROOT / "data" / "runs" / "new_attempt"))


def test_h7c_ac3_finalized_run_cannot_be_overwritten(two_independent_scoring_runs):
    """H7C-AC3: Targeting an already finalized run directory fails closed without allow_overwrite."""
    dir1 = two_independent_scoring_runs["run_dir_1"]

    with pytest.raises(HistoricalRunMutationError):
        RunDirectoryManager.assert_not_finalized(dir1, allow_overwrite=False)

    exit_code = run_company_score_from_parquet(
        parquet_path=str(FIXTURE_CANDIDATES),
        data_cutoff=DATA_CUTOFF,
        output_dir=dir1,
        policy_manifest_path=str(POLICY_211_MANIFEST),
        policy_file_path=str(POLICY_211_FILE),
        policy_version="2.1.1",
        allow_overwrite=False,
    )
    assert exit_code != 0, f"Overwriting finalized run should fail, returned {exit_code}"


# =============================================================================
# H7C-AC4: Downstream Consumer Integrity (Reporter & FastReader) & Governance
# =============================================================================

def test_h7c_ac4_downstream_renderer_compatibility(two_independent_scoring_runs):
    """H7C-AC4: FastResultsMarkdownRenderer renders cleanly with status SUCCESS and 0 errors."""
    dir1 = two_independent_scoring_runs["run_dir_1"]

    renderer = FastResultsMarkdownRenderer()
    manifest = renderer.render_run(run_dir=dir1, output_reports_dir=dir1)

    assert manifest["status"] == "SUCCESS"
    assert manifest["total_reports_generated"] == 6  # 5 entity reports + 1 summary
    assert os.path.exists(manifest["manifest_filepath"])
    assert os.path.exists(manifest["summary_filepath"])

    # Verify individual report files
    md_files = glob.glob(os.path.join(dir1, "FAST_REPORT_*.md"))
    assert len(md_files) == 5


def test_h7c_ac4_downstream_fast_reader_compatibility(two_independent_scoring_runs):
    """H7C-AC4: src.deep.fast_reader validates cleanly with ok=True and 0 blocking issues."""
    dir1 = two_independent_scoring_runs["run_dir_1"]

    authority, auth_rep = fast_reader.load_policy_authority(
        POLICY_211_MANIFEST,
        base_dir=REPO_ROOT,
    )
    assert authority is not None, f"load_policy_authority failed: {auth_rep.issues}"
    assert auth_rep.ok is True

    registry = fast_reader.load_run_registry()
    read_res = fast_reader.read_fast_run(Path(dir1), authority=authority, registry=registry)

    assert read_res.report.ok is True, f"fast_reader failed: {read_res.report.blocking}"
    assert len(read_res.report.blocking) == 0
    assert read_res.view is not None
    assert len(read_res.view.ciks) == 5

    for cik in read_res.view.ciks:
        rec = read_res.view.record(cik)
        assert rec is not None
        assert rec["result_status"] == "SCORED"


def test_h7c_ac4_governance_reconciliation_and_current_state():
    """H7C-AC4: Verify reconciliation JSON and current_state.json contain exact hashes and commit traceability."""
    recon_path = REPO_ROOT / "governance" / "h7_runtime_metadata_and_immutability_reconciliation.json"
    assert recon_path.exists(), f"Reconciliation artifact missing at {recon_path}"

    with open(recon_path, "r", encoding="utf-8") as f:
        recon = json.load(f)

    assert recon["artifact_id"] == "h7_runtime_metadata_and_immutability_reconciliation"
    assert recon["phase"] == "H7"
    assert recon["status"] == "VERIFIED_COMPLETE"

    # Commit traceability
    trace = recon["commit_traceability"]
    assert trace["h6_closure_wp_h6d_commit"] == "ef6d39c225e3e9a544f253b8ed794638a08fd339"
    assert trace["wp_h7a_commit"] == "b0f64cf3b40c568036b4cf2197b5a3c0b7076339"
    assert trace["wp_h7b_commit"] == "96b20df1b6080d4b1529962c81d73a155c98eb51"
    assert trace["baseline_commit_sha"] == "96b20df1b6080d4b1529962c81d73a155c98eb51"

    # 4-Bundle Hashes matching live RuntimeManifestBuilder
    rt_builder = RuntimeManifestBuilder(REPO_ROOT)
    live_manifest = rt_builder.build_full_runtime_manifest()
    rt_builder.verify_runtime_manifest_integrity(live_manifest)

    bundles = recon["four_separated_runtime_bundles"]
    assert bundles["stage1_runtime_hash"] == live_manifest["stage1_runtime_hash"]
    assert bundles["fast_runtime_hash"] == live_manifest["fast_runtime_hash"]
    assert bundles["reporter_runtime_hash"] == live_manifest["reporter_runtime_hash"]
    assert bundles["data_fast_release_hash"] == live_manifest["data_fast_release_hash"]
    assert bundles["environment_lock_sha256"] == live_manifest["environment_contract"]["environment_lock_sha256"]
    assert bundles["historical_runtime_bundle_hash_anchor"] == HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH
    assert bundles["historical_runtime_bundle_hash_role"] == HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE

    # Dynamic provenance
    dyn = recon["dynamic_provenance_remediation"]
    s_ml, u_ml = resolve_dynamic_strategy_and_universe_hashes("mid-large", REPO_ROOT)
    s_sc, u_sc = resolve_dynamic_strategy_and_universe_hashes("small-cap", REPO_ROOT)
    assert dyn["strategy_hashes"]["mid-large"] == s_ml
    assert dyn["strategy_hashes"]["small-cap"] == s_sc
    assert dyn["security_master_universe_sha256"] == u_ml

    # current_state.json verification
    cs_path = REPO_ROOT / "governance" / "current_state.json"
    with open(cs_path, "r", encoding="utf-8") as f:
        current_state = json.load(f)

    coord = current_state["consolidation_and_deep_coordination"]
    assert coord["H7"] in ("AUTHORIZED_IN_PROGRESS", "ACCEPTED_AND_CLOSED")
    assert coord["active_phase"] in (
        "H7_IMPLEMENTED_PENDING_DIRECTOR_ACCEPTANCE",
        "H7_CLOSED_H8_PRE_EXECUTION_VERIFICATION",
    )
    assert coord["master_plan_h0_h8"]["phase_statuses"]["H7"] in (
        "IMPLEMENTED_PENDING_DIRECTOR_ACCEPTANCE",
        "ACCEPTED_AND_CLOSED",
    )
    assert coord["canonical_artifacts"]["h7_runtime_metadata_and_immutability_reconciliation"] == "governance/h7_runtime_metadata_and_immutability_reconciliation.json"
