# -*- coding: utf-8 -*-
"""Comprehensive Unit Test Suite for WP-H7A: AST Runtime Manifest Builder and 4 Bundles.

Authority: DEC-20261017-034, DEC-20261025-037, DEC-20261114-046.
Contract: governance/contracts/WP-H7A.contract.json.

Verifies:
- H7A-AC1: 4 separated cryptographic bundles resolved via AST dependency analysis:
  (1) stage1_runtime_hash, (2) fast_runtime_hash, (3) reporter_runtime_hash, (4) data_fast_release_hash.
- H7A-AC2: Relative POSIX paths, exact raw-byte SHA-256, Git-blob SHA parity against git rev-parse,
  and canonical deterministic bundle hashing.
- H7A-AC3: Strict bundle isolation across Stage 1, FAST scoring, and Markdown reporting.
- H7A-AC4: Fail-closed manifest verification, environment lock contract, Git provenance,
  and Level-2 canonical semantic hashing with ephemeral field stripping.
"""

import copy
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict

import pytest

from src.engine.runtime_manifest_builder import (
    DEFAULT_EPHEMERAL_KEYS,
    HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH,
    HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE,
    RUNTIME_MANIFEST_SCHEMA_VERSION,
    RuntimeManifestBuilder,
    RuntimeManifestIntegrityError,
    compute_canonical_json_sha256,
    compute_canonical_semantic_hash,
    compute_raw_file_hashes,
    resolve_transitive_python_imports,
    strip_ephemeral_execution_fields,
)

FEDERALES_DIR = Path(__file__).resolve().parents[2]


# -----------------------------------------------------------------------------
# Fixtures
# -----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def repo_builder() -> RuntimeManifestBuilder:
    return RuntimeManifestBuilder(repo_root=FEDERALES_DIR)


@pytest.fixture(scope="module")
def real_manifest(repo_builder: RuntimeManifestBuilder) -> Dict[str, Any]:
    return repo_builder.build_full_runtime_manifest()


# -----------------------------------------------------------------------------
# Test 1: 4 Bundle Hashes Validity, Distinction & Compatibility Anchor
# -----------------------------------------------------------------------------

def test_h7a_ac1_four_bundle_hashes_validity_and_anchor(real_manifest: Dict[str, Any]):
    """Verify all 4 bundle hashes are 64-char lowercase hex strings, distinct, and anchor is preserved."""
    assert real_manifest["schema_version"] == RUNTIME_MANIFEST_SCHEMA_VERSION

    h_s1 = real_manifest["stage1_runtime_hash"]
    h_fast = real_manifest["fast_runtime_hash"]
    h_rep = real_manifest["reporter_runtime_hash"]
    h_rel = real_manifest["data_fast_release_hash"]

    for name, h_val in [
        ("stage1_runtime_hash", h_s1),
        ("fast_runtime_hash", h_fast),
        ("reporter_runtime_hash", h_rep),
        ("data_fast_release_hash", h_rel),
    ]:
        assert isinstance(h_val, str), f"{name} must be a string"
        assert len(h_val) == 64, f"{name} length must be 64, got {len(h_val)}"
        assert h_val == h_val.lower(), f"{name} must be lowercase hex"
        int(h_val, 16)  # verifies valid hex

    # All 4 bundle hashes must be mutually distinct
    all_hashes = {h_s1, h_fast, h_rep, h_rel}
    assert len(all_hashes) == 4, f"All 4 bundle hashes must be distinct, got: {all_hashes}"

    # Historical compatibility anchor
    assert real_manifest["runtime_bundle_hash"] == HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH
    assert real_manifest["runtime_bundle_hash_role"] == HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE


# -----------------------------------------------------------------------------
# Test 2: Relative POSIX Paths & Git Blob SHA Parity on Committed Files
# -----------------------------------------------------------------------------

def test_h7a_ac2_relative_posix_paths_and_git_blob_parity(real_manifest: Dict[str, Any]):
    """Verify POSIX paths (no :, no \\, no leading /) and Git-blob SHA parity against git rev-parse."""
    bundles = real_manifest["bundles"]
    committed_sample_files = [
        "scripts/run_stage1_pipeline.py",
        "scripts/run_company_score_from_parquet.py",
        "src/reporting/fast_results_reporter_cli.py",
        "config/policies/fast_scoring_v2_1_1.json",
    ]

    seen_committed = set()

    for b_name, b_dict in bundles.items():
        assert b_dict["bundle_name"] == b_name
        assert b_dict["bundle_hash"] == real_manifest[f"{b_name}_hash"]
        assert len(b_dict["files"]) == b_dict["file_count"]
        assert b_dict["file_count"] > 0

        for f_entry in b_dict["files"]:
            rel_p = f_entry["relative_posix_path"]
            # Enforce strict POSIX format
            assert ":" not in rel_p, f"Found drive letter or ':' in path: {rel_p}"
            assert "\\" not in rel_p, f"Found backslash in path: {rel_p}"
            assert not rel_p.startswith("/"), f"Found leading slash in path: {rel_p}"

            # Verify size and sha256
            assert isinstance(f_entry["size_bytes"], int) and f_entry["size_bytes"] >= 0
            assert len(f_entry["source_file_sha256"]) == 64
            assert len(f_entry["git_blob_sha"]) == 40

            if rel_p in committed_sample_files:
                seen_committed.add(rel_p)
                # Verify git blob sha matches canonical git rev-parse HEAD:<rel_p> and git hash-object
                git_blob = subprocess.check_output(
                    ["git", "rev-parse", f"HEAD:{rel_p}"],
                    cwd=FEDERALES_DIR,
                    text=True,
                ).strip()
                assert f_entry["git_blob_sha"] == git_blob, (
                    f"Git blob SHA mismatch for {rel_p}: manifest has {f_entry['git_blob_sha']}, git HEAD has {git_blob}"
                )

    assert seen_committed == set(committed_sample_files), (
        f"Missing committed sample files in manifest: {set(committed_sample_files) - seen_committed}"
    )


# -----------------------------------------------------------------------------
# Test 3: Contractual Byte Fidelity (CRLF invariance by default + raw option)
# -----------------------------------------------------------------------------

def test_h7a_ac2_raw_byte_fidelity_crlf_vs_lf(tmp_path: Path):
    """Verify default contractual LF normalization makes hashes invariant to CRLF filters, while normalize_text_eol=False distinguishes raw bytes."""
    file_lf = tmp_path / "sample_lf.py"
    file_crlf = tmp_path / "sample_crlf.py"

    content_lf = b"def test_func():\n    return 42\n"
    content_crlf = b"def test_func():\r\n    return 42\r\n"

    file_lf.write_bytes(content_lf)
    file_crlf.write_bytes(content_crlf)

    # Default contractual mode: CRLF and LF produce identical hashes matching Git canonical blobs
    hashes_lf_canon = compute_raw_file_hashes(file_lf, tmp_path)
    hashes_crlf_canon = compute_raw_file_hashes(file_crlf, tmp_path)
    assert hashes_lf_canon["source_file_sha256"] == hashes_crlf_canon["source_file_sha256"]
    assert hashes_lf_canon["git_blob_sha"] == hashes_crlf_canon["git_blob_sha"]
    assert hashes_lf_canon["size_bytes"] == hashes_crlf_canon["size_bytes"]

    # Raw unnormalized mode: distinguishes LF vs CRLF
    hashes_lf_raw = compute_raw_file_hashes(file_lf, tmp_path, normalize_text_eol=False)
    hashes_crlf_raw = compute_raw_file_hashes(file_crlf, tmp_path, normalize_text_eol=False)
    assert hashes_lf_raw["source_file_sha256"] != hashes_crlf_raw["source_file_sha256"]
    assert hashes_lf_raw["git_blob_sha"] != hashes_crlf_raw["git_blob_sha"]
    assert hashes_lf_raw["size_bytes"] != hashes_crlf_raw["size_bytes"]


# -----------------------------------------------------------------------------
# Helper for Isolated Mock Repository Setup
# -----------------------------------------------------------------------------

def _create_isolated_mock_repo(tmp_path: Path) -> Path:
    """Copies all tracked bundle files and configs to an isolated temporary directory."""
    mock_root = tmp_path / "mock_federales"
    mock_root.mkdir(parents=True, exist_ok=True)

    builder = RuntimeManifestBuilder(repo_root=FEDERALES_DIR)
    manifest = builder.build_full_runtime_manifest()

    # Collect all unique files across all bundles + environment lock
    files_to_copy = set()
    for b_dict in manifest["bundles"].values():
        for f_entry in b_dict["files"]:
            files_to_copy.add(f_entry["relative_posix_path"])
    files_to_copy.add("requirements.lock")

    for rel_p in files_to_copy:
        src = FEDERALES_DIR / rel_p
        dst = mock_root / rel_p
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    return mock_root


# -----------------------------------------------------------------------------
# Test 4: Strict Bundle Isolation (H7A-AC3)
# -----------------------------------------------------------------------------

def test_h7a_ac3_bundle_isolation(tmp_path: Path):
    """Verify modifying one bundle's files never alters the hashes of unaffected bundles."""
    mock_root = _create_isolated_mock_repo(tmp_path)
    mock_builder = RuntimeManifestBuilder(repo_root=mock_root)

    # Baseline manifest
    m_base = mock_builder.build_full_runtime_manifest()
    h_s1_base = m_base["stage1_runtime_hash"]
    h_fast_base = m_base["fast_runtime_hash"]
    h_rep_base = m_base["reporter_runtime_hash"]
    h_rel_base = m_base["data_fast_release_hash"]

    # -------------------------------------------------------------------------
    # Mutation 1: Modify a reporter template
    # -------------------------------------------------------------------------
    # Pick a template in src/reporting/templates
    templates = list((mock_root / "src" / "reporting" / "templates").glob("*.j2"))
    assert len(templates) > 0, "No templates found in mock repo"
    target_tmpl = templates[0]
    target_tmpl.write_bytes(target_tmpl.read_bytes() + b"\n{# MODIFIED_FOR_TEST #}\n")

    m_mut1 = mock_builder.build_full_runtime_manifest()
    assert m_mut1["reporter_runtime_hash"] != h_rep_base, "reporter_runtime_hash must change"
    assert m_mut1["data_fast_release_hash"] != h_rel_base, "data_fast_release_hash must change"
    assert m_mut1["stage1_runtime_hash"] == h_s1_base, "stage1_runtime_hash must be 100% invariant"
    assert m_mut1["fast_runtime_hash"] == h_fast_base, "fast_runtime_hash must be 100% invariant"

    # Restore template
    shutil.copy2(FEDERALES_DIR / target_tmpl.relative_to(mock_root), target_tmpl)
    m_restored = mock_builder.build_full_runtime_manifest()
    assert m_restored["reporter_runtime_hash"] == h_rep_base

    # -------------------------------------------------------------------------
    # Mutation 2: Modify a Stage 1 module not imported by FAST scoring
    # (src/stage1/screener.py or filter_engine.py)
    # -------------------------------------------------------------------------
    target_s1 = mock_root / "src" / "stage1" / "screener.py"
    assert target_s1.is_file(), f"Missing {target_s1}"
    target_s1.write_bytes(target_s1.read_bytes() + b"\n# STAGE1_MUTATION_TEST\n")

    m_mut2 = mock_builder.build_full_runtime_manifest()
    assert m_mut2["stage1_runtime_hash"] != h_s1_base, "stage1_runtime_hash must change"
    assert m_mut2["data_fast_release_hash"] != h_rel_base, "data_fast_release_hash must change"
    assert m_mut2["fast_runtime_hash"] == h_fast_base, "fast_runtime_hash must be 100% invariant"
    assert m_mut2["reporter_runtime_hash"] == h_rep_base, "reporter_runtime_hash must be 100% invariant"

    # Restore stage1 file
    shutil.copy2(FEDERALES_DIR / target_s1.relative_to(mock_root), target_s1)
    m_restored2 = mock_builder.build_full_runtime_manifest()
    assert m_restored2["stage1_runtime_hash"] == h_s1_base

    # -------------------------------------------------------------------------
    # Mutation 3: Modify a FAST scoring engine module not in Stage 1 or Reporter
    # (src/engine/scoring/fast_scoring_engine_v2.py)
    # -------------------------------------------------------------------------
    target_fast = mock_root / "src" / "engine" / "scoring" / "fast_scoring_engine_v2.py"
    assert target_fast.is_file(), f"Missing {target_fast}"
    target_fast.write_bytes(target_fast.read_bytes() + b"\n# FAST_ENGINE_MUTATION_TEST\n")

    m_mut3 = mock_builder.build_full_runtime_manifest()
    assert m_mut3["fast_runtime_hash"] != h_fast_base, "fast_runtime_hash must change"
    assert m_mut3["data_fast_release_hash"] != h_rel_base, "data_fast_release_hash must change"
    assert m_mut3["stage1_runtime_hash"] == h_s1_base, "stage1_runtime_hash must be 100% invariant"
    assert m_mut3["reporter_runtime_hash"] == h_rep_base, "reporter_runtime_hash must be 100% invariant"

    # Restore FAST file
    shutil.copy2(FEDERALES_DIR / target_fast.relative_to(mock_root), target_fast)
    assert mock_builder.build_full_runtime_manifest()["fast_runtime_hash"] == h_fast_base

    # -------------------------------------------------------------------------
    # Mutation 4: Modify policy JSON (config/policies/fast_scoring_v2_1_1.json)
    # -------------------------------------------------------------------------
    target_policy = mock_root / "config" / "policies" / "fast_scoring_v2_1_1.json"
    pol_data = json.loads(target_policy.read_text(encoding="utf-8"))
    pol_data["_test_sensitivity_probe"] = "POLICY_MUTATION_TEST"
    target_policy.write_text(json.dumps(pol_data, indent=2), encoding="utf-8")

    m_mut4 = mock_builder.build_full_runtime_manifest()
    assert m_mut4["fast_runtime_hash"] != h_fast_base, "fast_runtime_hash must change on policy edit"
    assert m_mut4["data_fast_release_hash"] != h_rel_base, "data_fast_release_hash must change on policy edit"
    assert m_mut4["stage1_runtime_hash"] == h_s1_base, "stage1_runtime_hash must be 100% invariant"
    assert m_mut4["reporter_runtime_hash"] == h_rep_base, "reporter_runtime_hash must be 100% invariant"

    shutil.copy2(FEDERALES_DIR / target_policy.relative_to(mock_root), target_policy)
    assert mock_builder.build_full_runtime_manifest()["data_fast_release_hash"] == h_rel_base

    # -------------------------------------------------------------------------
    # Mutation 5: Modify requirements.lock
    # -------------------------------------------------------------------------
    target_lock = mock_root / "requirements.lock"
    target_lock.write_bytes(target_lock.read_bytes() + b"\n# LOCKFILE_MUTATION_TEST\n")

    m_mut5 = mock_builder.build_full_runtime_manifest()
    assert m_mut5["data_fast_release_hash"] != h_rel_base, "data_fast_release_hash must change on lockfile edit"
    assert m_mut5["stage1_runtime_hash"] == h_s1_base, "stage1_runtime_hash must be 100% invariant"
    assert m_mut5["fast_runtime_hash"] == h_fast_base, "fast_runtime_hash must be 100% invariant"
    assert m_mut5["reporter_runtime_hash"] == h_rep_base, "reporter_runtime_hash must be 100% invariant"

    # -------------------------------------------------------------------------
    # Strict AST Boundary Check: stage1_runtime has no unreferenced DCF barrel files
    # -------------------------------------------------------------------------
    s1_files = {f["relative_posix_path"] for f in m_base["bundles"]["stage1_runtime"]["files"]}
    s1_engine_files = {p for p in s1_files if p.startswith("src/engine/")}
    assert s1_engine_files == {
        "src/engine/runtime_manifest_builder.py",
        "src/engine/strategy_loader.py",
    }, f"Unexpected src/engine files in stage1_runtime: {s1_engine_files}"


# -----------------------------------------------------------------------------
# Test 5: Fail-Closed Integrity Verification (H7A-AC4)
# -----------------------------------------------------------------------------

def test_h7a_ac4_verify_manifest_integrity_fail_closed(tmp_path: Path):
    """Verify verify_runtime_manifest_integrity passes on clean repo and fails closed on tampering."""
    mock_root = _create_isolated_mock_repo(tmp_path)
    mock_builder = RuntimeManifestBuilder(repo_root=mock_root)

    manifest = mock_builder.build_full_runtime_manifest()
    verification = mock_builder.verify_runtime_manifest_integrity(manifest)
    assert verification["verified"] is True
    assert verification["recalculated_release_hash"] == manifest["data_fast_release_hash"]

    # 1. Tamper with a file byte
    fast_file = mock_root / "src" / "engine" / "scoring" / "fast_scoring_engine_v2.py"
    fast_file.write_bytes(fast_file.read_bytes() + b"\n# TAMPER\n")
    with pytest.raises(RuntimeManifestIntegrityError):
        mock_builder.verify_runtime_manifest_integrity(manifest)
    shutil.copy2(FEDERALES_DIR / fast_file.relative_to(mock_root), fast_file)

    # 2. Delete a tracked file
    screener_file = mock_root / "src" / "stage1" / "screener.py"
    screener_file.unlink()
    with pytest.raises(RuntimeManifestIntegrityError):
        mock_builder.verify_runtime_manifest_integrity(manifest)
    shutil.copy2(FEDERALES_DIR / screener_file.relative_to(mock_root), screener_file)

    # 3. Tamper with requirements.lock
    lock_file = mock_root / "requirements.lock"
    lock_file.write_bytes(b"# tampered lock\n")
    with pytest.raises(RuntimeManifestIntegrityError):
        mock_builder.verify_runtime_manifest_integrity(manifest)
    shutil.copy2(FEDERALES_DIR / lock_file.relative_to(mock_root), lock_file)

    # 4. Tamper with manifest top-level hash
    m_tampered = copy.deepcopy(manifest)
    m_tampered["stage1_runtime_hash"] = "0" * 64
    with pytest.raises(RuntimeManifestIntegrityError):
        mock_builder.verify_runtime_manifest_integrity(m_tampered)

    # 5. Tamper with runtime_bundle_hash
    m_tampered2 = copy.deepcopy(manifest)
    m_tampered2["runtime_bundle_hash"] = "f" * 64
    with pytest.raises(RuntimeManifestIntegrityError):
        mock_builder.verify_runtime_manifest_integrity(m_tampered2)


# -----------------------------------------------------------------------------
# Test 6: Level-2 Canonical Semantic Hash Reproducibility
# -----------------------------------------------------------------------------

def test_h7a_ac4_canonical_semantic_hash_invariance_and_sensitivity():
    """Verify compute_canonical_semantic_hash strips ephemeral keys and catches economic diffs."""
    payload_base = {
        "run_id": "RUN-20261114-001",
        "created_at_utc": "2026-11-14T10:00:00Z",
        "generated_at_utc": "2026-11-14T10:00:01Z",
        "calculated_at": "2026-11-14T10:00:02Z",
        "execution_timestamp_utc": "2026-11-14T10:00:00Z",
        "execution_duration_ms": 12450,
        "output_dir": "/tmp/diagnostic_runs/run1",
        "manifest_path": "/tmp/diagnostic_runs/run1/manifest.json",
        "source_run_dir": "/tmp/runs/prelim",
        "report_dir": "/tmp/reports/run1",
        "updated_at_utc": "2026-11-14T10:05:00Z",
        "policy_version": "2.1.1",
        "policy_hash": "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5",
        "scores": [
            {
                "ticker": "ASML",
                "cik": "0000937966",
                "result_status": "SCORED",
                "score_primary": 78.11,
                "coverage_tier": "HIGH",
                "blocking_reason": None,
                "dimensions": {
                    "profitability": 85.5,
                    "growth": 72.0,
                    "financial_health": 80.0,
                },
            },
            {
                "ticker": "NEM",
                "cik": "0001164727",
                "result_status": "BLOCKED_UNSUPPORTED_PROFILE",
                "score_primary": None,
                "coverage_tier": "BLOCKED",
                "blocking_reason": "Mining / commodity producer (SIC 1000-1499, 2911)",
            },
        ],
    }

    # Payload 2: identical economics, different ephemeral fields
    payload_diff_ephemeral = copy.deepcopy(payload_base)
    payload_diff_ephemeral["run_id"] = "RUN-20261114-999"
    payload_diff_ephemeral["created_at_utc"] = "2026-11-14T22:33:44Z"
    payload_diff_ephemeral["execution_duration_ms"] = 99999
    payload_diff_ephemeral["output_dir"] = "/production/runs/run999"

    hash_base = compute_canonical_semantic_hash(payload_base)
    hash_ephem = compute_canonical_semantic_hash(payload_diff_ephemeral)
    assert hash_base == hash_ephem, "Semantic hash must be 100% identical when only ephemeral fields differ"

    # Payload 3: score_primary changed from 78.11 to 78.12
    payload_diff_score = copy.deepcopy(payload_base)
    payload_diff_score["scores"][0]["score_primary"] = 78.12
    hash_score = compute_canonical_semantic_hash(payload_diff_score)
    assert hash_base != hash_score, "Semantic hash must change when score_primary changes"

    # Payload 4: None changed to 0.0 (Missing is NOT zero invariant)
    payload_diff_none = copy.deepcopy(payload_base)
    payload_diff_none["scores"][1]["score_primary"] = 0.0
    hash_none = compute_canonical_semantic_hash(payload_diff_none)
    assert hash_base != hash_none, "Semantic hash must distinguish None from 0.0"

    # Payload 5: blocking_reason changed
    payload_diff_gate = copy.deepcopy(payload_base)
    payload_diff_gate["scores"][1]["result_status"] = "OUT_OF_SCOPE_COMMERCIAL_BANK"
    hash_gate = compute_canonical_semantic_hash(payload_diff_gate)
    assert hash_base != hash_gate, "Semantic hash must change when gate status changes"


# -----------------------------------------------------------------------------
# Test 7: Environment Contract & Git Provenance
# -----------------------------------------------------------------------------

def test_h7a_ac4_environment_contract_and_git_provenance(repo_builder: RuntimeManifestBuilder, tmp_path: Path):
    """Verify environment contract hashing and graceful Git fallback."""
    env_c = repo_builder.compute_environment_contract()
    assert env_c["environment_lock_path"] == "requirements.lock"
    assert len(env_c["environment_lock_sha256"]) == 64
    assert env_c["python_version"]
    assert "pyarrow" in env_c["platform_contract"]
    assert "pandas" in env_c["platform_contract"]
    assert "numpy" in env_c["platform_contract"]
    assert "pydantic" in env_c["platform_contract"]

    # In real repo, git provenance returns valid commit and tree
    git_p = repo_builder.compute_git_repository_provenance()
    assert len(git_p["repository_commit_sha"]) == 40
    assert len(git_p["repository_tree_sha"]) == 40
    assert isinstance(git_p["working_tree_clean"], bool)

    # In mock directory without .git, returns UNAVAILABLE fallback
    mock_builder = RuntimeManifestBuilder(repo_root=tmp_path)
    git_mock = mock_builder.compute_git_repository_provenance()
    assert git_mock["repository_commit_sha"] == "UNAVAILABLE"
    assert git_mock["repository_tree_sha"] == "UNAVAILABLE"
    assert git_mock["working_tree_clean"] is False


# -----------------------------------------------------------------------------
# Test 8: Lazy Import Exclusion in FAST Runtime (post_scoring_hook)
# -----------------------------------------------------------------------------

def test_h7a_ac1_fast_runtime_excludes_lazy_reporting_imports(real_manifest: Dict[str, Any]):
    """Verify scripts/run_company_score_from_parquet.py's lazy import of src.reporting is excluded."""
    fast_files = {
        f["relative_posix_path"]
        for f in real_manifest["bundles"]["fast_runtime"]["files"]
    }

    # Ensure zero src/reporting files are present in fast_runtime
    reporting_files_in_fast = [p for p in fast_files if p.startswith("src/reporting/")]
    assert len(reporting_files_in_fast) == 0, (
        f"FAST runtime must strictly exclude src/reporting/**, found: {reporting_files_in_fast}"
    )

    # Ensure zero src/deep files are present in any technical bundle
    for b_name, b_dict in real_manifest["bundles"].items():
        deep_files = [f["relative_posix_path"] for f in b_dict["files"] if f["relative_posix_path"].startswith("src/deep/")]
        assert len(deep_files) == 0, f"{b_name} must exclude src/deep/**, found: {deep_files}"
