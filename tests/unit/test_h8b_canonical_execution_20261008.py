"""Verification tests for WP-H8B: Full Offline Canonical Execution at 2026-10-08."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from scripts.run_company_score_from_parquet import run_company_score_from_parquet
from scripts.run_h8b_canonical_20261008 import (
    EXPECTED_POLICY_HASH,
    REQUIRED_RUN_FILES,
    TARGET_CUTOFF,
    TARGET_RUN_ID,
    execute_canonical_h8b_run,
    verify_canonical_run_dir,
)
from scripts.verify_wp_delivery import scan_python_ast_invariants
from src.engine.runtime_manifest_builder import RuntimeManifestBuilder
from src.stage1.run_directory_manager import HistoricalRunMutationError, RunDirectoryManager

REPO_ROOT = Path(__file__).resolve().parents[2]
RUN_DIR = REPO_ROOT / "data" / "runs" / TARGET_RUN_ID


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def test_h8b_canonical_run_artifacts_and_reports_exist() -> None:
    """All 11 required run artifacts and 76 entity Markdown reports exist in the canonical run directory."""
    assert RUN_DIR.is_dir()
    for rel in REQUIRED_RUN_FILES:
        assert (RUN_DIR / rel).is_file(), f"Missing required run artifact: {rel}"

    summary = verify_canonical_run_dir(RUN_DIR)
    assert summary["verified"] is True
    assert summary["selected_count"] == 76
    assert summary["entity_reports_count"] == 76


def test_h8b_manifests_hash_parity_and_20261008_provenance() -> None:
    """run_manifest.json and execution manifest reconcile 2026-10-08 inputs, outputs, and runtime hashes."""
    run_manifest = json.loads((RUN_DIR / "run_manifest.json").read_text(encoding="utf-8"))
    exec_manifest = json.loads((RUN_DIR / "screen_and_score_execution_manifest.json").read_text(encoding="utf-8"))
    h7_recon = json.loads(
        (REPO_ROOT / "governance" / "h7_runtime_metadata_and_immutability_reconciliation.json").read_text(
            encoding="utf-8"
        )
    )
    live_rt = RuntimeManifestBuilder(REPO_ROOT).build_full_runtime_manifest()

    for m in (run_manifest, exec_manifest):
        assert m["data_cutoff"] == TARGET_CUTOFF
        assert m["policy_version"] == "2.1.1"
        assert m["strategy_id"] == "mid-large"
        assert m["primary_weight_set"] == "B1"

    assert run_manifest["run_id"] == TARGET_RUN_ID
    assert run_manifest["run_class"] == "CANONICAL"
    assert run_manifest["max_effective_input_date"] == "2026-10-08"
    assert run_manifest["market_snapshot_effective_cutoff"] == "2026-10-08"
    assert run_manifest["offline_isolation_enforced"] is True
    assert run_manifest["raw_sec_access_during_fast_scoring"] is False

    snap_hashes = run_manifest["snapshot_hashes"]
    assert snap_hashes["sec_snapshot_sha256"]
    assert snap_hashes["universe_snapshot_sha256"] == _sha256(
        REPO_ROOT / "data" / "universe" / "universe_snapshot_2026-10-08.json"
    )
    assert snap_hashes["market_snapshot_sha256"] == _sha256(
        REPO_ROOT / "data" / "market_data" / "preliminary_market_data_snapshot_2026-10-08.parquet"
    )

    in_hashes = run_manifest["input_hashes"]
    assert in_hashes["policy_payload_hash"] == EXPECTED_POLICY_HASH
    assert in_hashes["distress_snapshot_sha256"] == _sha256(
        REPO_ROOT / "data" / "sec_edgar" / "distress_evidence_snapshot_2026-10-08.json"
    )
    assert in_hashes["sec_documentary_snapshot_sha256"] == _sha256(
        REPO_ROOT / "data" / "sec_edgar" / "sec_documentary_evidence_snapshot_2026-10-08.json"
    )
    assert in_hashes["candidates_enriched_parquet_sha256"] == _sha256(RUN_DIR / "candidates_enriched.parquet")
    assert in_hashes["fast_input_parquet_sha256"] == _sha256(RUN_DIR / "fast_input.parquet")

    out_hashes = run_manifest["output_hashes"]
    assert out_hashes["company_scores_parquet_sha256"] == _sha256(RUN_DIR / "company_scores.parquet")
    assert out_hashes["company_scores_json_sha256"] == _sha256(RUN_DIR / "company_scores.json")
    assert out_hashes["population_reconciliation_json_sha256"] == _sha256(
        RUN_DIR / "screen_and_score_population_reconciliation.json"
    )
    assert out_hashes["execution_manifest_json_sha256"] == _sha256(
        RUN_DIR / "screen_and_score_execution_manifest.json"
    )
    assert out_hashes["validation_report_json_sha256"] == _sha256(
        RUN_DIR / "screen_and_score_validation_report.json"
    )

    pre_h8d_bundles = h7_recon["pre_h8d_closure_runtime_bundles"]
    four_bundles = h7_recon["four_separated_runtime_bundles"]
    for key in ("stage1_runtime_hash", "fast_runtime_hash", "reporter_runtime_hash", "data_fast_release_hash"):
        assert in_hashes[key] == pre_h8d_bundles[key]
        assert four_bundles[key] == live_rt[key]


def test_h8b_six_bucket_conservation_and_routing_disabled() -> None:
    """76 Stage 1 survivors reconcile strictly across 6 buckets (73 SCORED + 3 OUT_OF_SCOPE) with routing disabled."""
    rec = json.loads((RUN_DIR / "screen_and_score_population_reconciliation.json").read_text(encoding="utf-8"))
    counts = rec["counts"]

    assert counts["selected_count"] == 76
    assert counts["scored_count"] == 73
    assert counts["gate_blocked_count"] == 0
    assert counts["out_of_scope_count"] == 3
    assert counts["input_failed_count"] == 0
    assert counts["system_failed_count"] == 0
    assert counts["unscored_eligible_count"] == 0
    assert (
        counts["selected_count"]
        == counts["scored_count"]
        + counts["gate_blocked_count"]
        + counts["out_of_scope_count"]
        + counts["input_failed_count"]
        + counts["system_failed_count"]
        + counts["unscored_eligible_count"]
    )
    assert set(rec["out_of_scope_ciks"]) == {"0001001838", "0001164727", "0001529864"}

    scores_json = json.loads((RUN_DIR / "company_scores.json").read_text(encoding="utf-8"))
    scores = scores_json["scores"]
    assert len(scores) == 76
    assert all(r["production_routing_eligible"] is False for r in scores)
    assert all(r["production_route"] == "NOT_ROUTED" for r in scores if r["population_bucket"] == "SCORED")
    assert all(r["production_route"] in ("NOT_ROUTED", "BLOCKED") for r in scores)

    scores_pq = pq.read_table(RUN_DIR / "company_scores.parquet").to_pandas()
    assert len(scores_pq) == 76


def test_h8b_historical_immutability_ast_and_negative_controls(tmp_path: Path) -> None:
    """Historical outputs/runs are untouched, AST stays clean, and unauthorized CANONICAL fails closed."""
    hist_ml = REPO_ROOT / "outputs" / "candidates_mid-large.parquet"
    assert _sha256(hist_ml) == "ae9b2ecb8b4ffe18b2222e2826d752d782991a1a22bb35879ea79a1a8dfd34d1"
    assert len(pq.read_table(hist_ml)) == 67

    for hist_run in (
        "FAST_COVERAGE_RECOVERY_20260924_001",
        "SCREEN_AND_SCORE_MANUAL_20260923_001",
        "SCREEN_AND_SCORE_MANUAL_20260927_001",
        "SCREEN_AND_SCORE_MANUAL_20260929_001",
        "SCREEN_AND_SCORE_MANUAL_20261008_001",
        "fast_run_001",
    ):
        assert (REPO_ROOT / "data" / "runs" / hist_run).is_dir()

    if (REPO_ROOT / ".git").exists():
        git_runs = subprocess.check_output(
            ["git", "status", "--porcelain", "data/runs"],
            cwd=str(REPO_ROOT),
            text=True,
        ).strip()
        assert git_runs == ""

    with pytest.raises(HistoricalRunMutationError):
        RunDirectoryManager.assert_not_finalized(str(RUN_DIR), allow_overwrite=False)

    # Re-executing script fails closed when destination exists
    assert execute_canonical_h8b_run() == 1

    # Negative control: unauthorized CANONICAL dir/cutoff rejected fail-closed with exit code 1
    unauth_dir = tmp_path / "unauthorized_canonical_run"
    rc_bad_dir = run_company_score_from_parquet(
        parquet_path=str(RUN_DIR / "candidates_enriched.parquet"),
        data_cutoff=TARGET_CUTOFF,
        output_dir=str(unauth_dir),
        policy_manifest_path=str(REPO_ROOT / "governance" / "fast_211_production_policy_manifest.json"),
        policy_file_path=str(REPO_ROOT / "config" / "policies" / "fast_scoring_v2_1_1.json"),
        policy_version="2.1.1",
        run_class="CANONICAL",
    )
    assert rc_bad_dir == 1
    assert not unauth_dir.exists()

    rc_bad_cutoff = run_company_score_from_parquet(
        parquet_path=str(RUN_DIR / "candidates_enriched.parquet"),
        data_cutoff="2026-09-08",
        output_dir=str(tmp_path / TARGET_RUN_ID),
        policy_manifest_path=str(REPO_ROOT / "governance" / "fast_211_production_policy_manifest.json"),
        policy_file_path=str(REPO_ROOT / "config" / "policies" / "fast_scoring_v2_1_1.json"),
        policy_version="2.1.1",
        run_class="CANONICAL",
    )
    assert rc_bad_cutoff == 1

    for src_rel in (
        "src/stage1/run_directory_manager.py",
        "src/engine/scoring/preliminary_parquet_adapter.py",
        "src/stage1/h8_pre_execution_gate.py",
    ):
        assert scan_python_ast_invariants(src_rel) == []
