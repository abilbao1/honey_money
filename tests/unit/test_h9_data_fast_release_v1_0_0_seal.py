"""Unit and integration verification tests for WP-H9A: DATA_FAST_RELEASE_VERSION = 1.0.0 Seal."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from scripts.verify_h9_data_fast_release_seal import (
    DATA_FAST_RELEASE_VERSION,
    EXPECTED_FAST_RUN_REGISTRY_SHA256,
    EXPECTED_POLICY_200_SHA256,
    EXPECTED_POLICY_211_SHA256,
    verify_persisted_manifest,
)
from src.engine.runtime_manifest_builder import (
    RuntimeManifestBuilder,
    compute_canonical_json_sha256,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = REPO_ROOT / "governance" / "data_fast_release_v1_0_0_seal_manifest.json"
VERIFIER_SCRIPT = REPO_ROOT / "scripts" / "verify_h9_data_fast_release_seal.py"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def test_h9a_live_seal_verifier_cli_and_persisted_manifest() -> None:
    """verify_h9_data_fast_release_seal.py --verify passes end-to-end with exit_code=0."""
    assert VERIFIER_SCRIPT.is_file()
    assert MANIFEST_PATH.is_file()

    proc = subprocess.run(
        [sys.executable, str(VERIFIER_SCRIPT), "--verify"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, f"Verifier CLI failed: {proc.stdout}\n{proc.stderr}"
    cli_out = json.loads(proc.stdout)
    assert cli_out["verified"] is True
    assert cli_out["failures"] == []
    assert cli_out["data_fast_release_version"] == DATA_FAST_RELEASE_VERSION
    assert cli_out["fast_system_fully_closed"] is False

    ok, failures, live = verify_persisted_manifest(REPO_ROOT, MANIFEST_PATH)
    assert ok is True, f"Persisted seal verification failed: {failures}"
    assert failures == []
    assert live["seal_verification_passed"] is True


def test_h9a_exit_criteria_isolation_scripts_and_bundles() -> None:
    """All 10 H0/Q21 exit criteria, zero shims/overrides, script classification, and 4 bundle hashes reconcile."""
    persisted = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    assert persisted["data_fast_release_version"] == "1.0.0"
    assert persisted["release_seal_status"] == "SEALED_PENDING_POST_H9_FINAL_GLOBAL_AUDIT"
    assert persisted["fast_final_global_audit_status"] == "PENDING_POST_H9_FINAL_GLOBAL_AUDIT"
    assert persisted["fast_system_fully_closed"] is False

    # All 10 H0/Q21 exit criteria must pass
    ec = persisted["exit_criteria_q21"]
    assert len(ec) == 10
    assert all(ec.values())

    # Monorepo isolation & D-04 zero overrides
    iso = persisted["monorepo_isolation"]
    assert iso["cross_repo_shims_count"] == 0
    assert iso["ambiguous_src_namespace_count"] == 0
    assert persisted["d04_zero_overrides_audit"]["d04_invariant_passed"] is True
    assert persisted["d04_zero_overrides_audit"]["production_overrides_count"] == 0

    # Complete classification of scripts/*.py with zero legacy reachability in production bundles
    sc = persisted["scripts_classification"]
    disk_scripts = sorted(p.relative_to(REPO_ROOT).as_posix() for p in (REPO_ROOT / "scripts").glob("*.py"))
    assert sc["total_scripts_count"] == len(disk_scripts)
    assert [item["path"] for item in sc["scripts"]] == disk_scripts
    assert sc["legacy_scripts_reachable_from_production_ast_count"] == 0
    assert sc["active_production_scripts_in_bundles"] == [
        "scripts/run_company_score_from_parquet.py",
        "scripts/run_stage1_pipeline.py",
    ]

    # Exact 4 runtime hashes match Run 002 and live RuntimeManifestBuilder
    rt_live = RuntimeManifestBuilder(REPO_ROOT).build_full_runtime_manifest()
    rm2 = json.loads(
        (REPO_ROOT / "data" / "runs" / "SCREEN_AND_SCORE_CANONICAL_20261008_H8_002" / "run_manifest.json").read_text(
            encoding="utf-8"
        )
    )
    prov = persisted["runtime_bundle_provenance"]
    assert prov["bundle_file_counts"] == {"stage1_runtime": 24, "fast_runtime": 42, "reporter_runtime": 7}
    assert prov["hashes_reconciled_across_run002_h7_h8a_h8d"] is True
    for k in ("stage1_runtime_hash", "fast_runtime_hash", "reporter_runtime_hash", "data_fast_release_hash"):
        assert prov[k] == rt_live[k]
        assert prov[k] == rm2["input_hashes"][k]


def test_h9a_policy_immutability_and_governance_guards() -> None:
    """Policies, historical runs, DEEP registry, and current_state.json remain protected and aligned."""
    assert compute_canonical_json_sha256(REPO_ROOT / "config" / "policies" / "fast_scoring_v2_1_1.json") == EXPECTED_POLICY_211_SHA256
    assert compute_canonical_json_sha256(REPO_ROOT / "config" / "policies" / "fast_scoring_v2.json") == EXPECTED_POLICY_200_SHA256
    assert _sha256(REPO_ROOT / "config" / "deep" / "fast_run_registry.json") == EXPECTED_FAST_RUN_REGISTRY_SHA256

    persisted = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    hist = persisted["historical_and_canonical_runs_immutability"]
    assert len(hist) == 8
    assert all(entry["exists"] and entry["fail_closed_guard_active"] for entry in hist.values())

    cs = json.loads((REPO_ROOT / "governance" / "current_state.json").read_text(encoding="utf-8"))
    coord = cs["consolidation_and_deep_coordination"]
    assert coord["H7"] == "ACCEPTED_AND_CLOSED"
    assert coord["H8"] == "ACCEPTED_AND_CLOSED"
    assert coord["H9"] == "IMPLEMENTED_PENDING_FINAL_GLOBAL_FAST_AUDIT"
    assert coord["master_plan_h0_h8"]["phase_statuses"]["H8"] == "ACCEPTED_AND_CLOSED"
    assert coord["master_plan_h0_h8"]["phase_statuses"]["H9"] == "IMPLEMENTED_PENDING_FINAL_GLOBAL_FAST_AUDIT"
    assert coord["data_fast_release_version"] == "1.0.0"
    assert coord["data_fast_release_seal_status"] == "SEALED_PENDING_POST_H9_FINAL_GLOBAL_AUDIT"
    assert coord["fast_final_global_audit_status"] == "PENDING_POST_H9_FINAL_GLOBAL_AUDIT"
    assert coord["fast_system_fully_closed"] is False
    assert coord["routing_status"] == "DISABLED"
    assert coord["deep_company_execution"] == "BLOCKED"
    assert coord["new_canonical_scoring_run"] == "NOT_AUTHORIZED"
    assert coord["canonical_artifacts"]["data_fast_release_v1_0_0_seal_manifest"] == "governance/data_fast_release_v1_0_0_seal_manifest.json"
    assert coord["wp_h9a_release_seal"]["fast_system_fully_closed"] is False
