# -*- coding: utf-8 -*-
"""Unit Test Suite for WP-H7B: Dynamic Provenance Metadata and Lockfile & Shim Hygiene.

Authority: DEC-20261017-034, DEC-20261025-037, DEC-20261114-046.
Contract: governance/contracts/WP-H7B.contract.json.

Verifies:
- H7B-AC1: Dynamic resolution of strategy_hash and universe_hash from raw on-disk files.
- H7B-AC2: 4-bundle runtime provenance integration into manifests and historical anchor preservation.
- H7B-AC3: Dynamic execution_classification reflecting cutoff and fast_reader zero-warning verification.
- H7B-AC4: requirements.lock integrity and zero cross-repo sys.path shims to investment_os.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from scripts.run_company_score_from_parquet import (
    ACTIVE_RUNTIME_BUNDLE_HASH,
    build_dynamic_execution_classification,
    resolve_dynamic_strategy_and_universe_hashes,
    run_company_score_from_parquet,
)
from src.deep.fast_reader import (
    load_policy_authority,
    load_run_registry,
    read_fast_run,
)
from src.engine.runtime_manifest_builder import (
    HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH,
    HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE,
    RuntimeManifestBuilder,
)
from src.stage1.run_directory_manager import RunDirectoryManager

FEDERALES_DIR = Path(__file__).resolve().parents[2]


# -----------------------------------------------------------------------------
# Test 1: H7B-AC1 Dynamic Strategy & Universe Hash Resolution
# -----------------------------------------------------------------------------

def test_h7b_ac1_dynamic_strategy_and_universe_hashes():
    """Verify strategy_hash and universe_hash resolve dynamically from on-disk files."""
    s_mid, u_mid = resolve_dynamic_strategy_and_universe_hashes("mid-large", FEDERALES_DIR)
    s_small, u_small = resolve_dynamic_strategy_and_universe_hashes("small-cap", FEDERALES_DIR)

    mid_file = FEDERALES_DIR / "config" / "strategies" / "mid_large.json"
    small_file = FEDERALES_DIR / "config" / "strategies" / "small_cap.json"
    univ_file = FEDERALES_DIR / "data" / "security_master" / "sec_security_master_snapshot_v1.json"

    assert mid_file.is_file(), f"mid_large.json missing at {mid_file}"
    assert small_file.is_file(), f"small_cap.json missing at {small_file}"
    assert univ_file.is_file(), f"sec_security_master_snapshot_v1.json missing at {univ_file}"

    expected_mid = hashlib.sha256(mid_file.read_bytes()).hexdigest()
    expected_small = hashlib.sha256(small_file.read_bytes()).hexdigest()
    expected_univ = hashlib.sha256(univ_file.read_bytes()).hexdigest()

    assert s_mid == expected_mid
    assert s_small == expected_small
    assert u_mid == expected_univ
    assert u_small == expected_univ

    # Confirm neither returns hardcoded placeholder hashes
    prohibited_placeholders = {
        "eb686da2cb95f2e8f53890910796a950b528c88f64b3306d1a4c6b73e16f2a99",
        "d4172b9694b63765249c249899e63250f500b585f99326825551a14c703c1b03",
        "be6800cf50ef62402efe30d925e4c123b9e2b2e53170dde4a61d31e1c5d565ae",
        "32146273e363cc0eeec1f4dca7d891c002ddbc5ad285d7a0be80178d2d3a5ebd",
    }
    assert s_mid not in prohibited_placeholders
    assert u_mid not in prohibited_placeholders

    # Fallback resilience test on empty directory
    with tempfile.TemporaryDirectory() as empty_dir:
        fb_s, fb_u = resolve_dynamic_strategy_and_universe_hashes("unknown", Path(empty_dir))
        assert fb_s == "eb686da2cb95f2e8f53890910796a950b528c88f64b3306d1a4c6b73e16f2a99"
        assert fb_u == "d4172b9694b63765249c249899e63250f500b585f99326825551a14c703c1b03"


# -----------------------------------------------------------------------------
# Test 2: H7B-AC2 & H7B-AC3 Dynamic Provenance and Execution Classification
# -----------------------------------------------------------------------------

def test_h7b_ac2_and_ac3_dynamic_provenance_and_execution_classification():
    """Verify runtime_provenance and dynamic execution_classification without stale labels."""
    fixture_path = FEDERALES_DIR / "tests" / "fixtures" / "candidates_enriched_5.parquet"
    assert fixture_path.is_file()

    with tempfile.TemporaryDirectory() as tmp_out:
        code = run_company_score_from_parquet(
            parquet_path=str(fixture_path),
            output_dir=tmp_out,
            data_cutoff="2026-03-27",
            policy_manifest_path=str(FEDERALES_DIR / "data" / "seals" / "fast_v2_production_policy_manifest.json"),
            policy_file_path=str(FEDERALES_DIR / "config" / "policies" / "fast_scoring_v2.json"),
            strategy_id="mid-large",
            allow_overwrite=True,
        )
        assert code == 0, "run_company_score_from_parquet failed"

        mpath = Path(tmp_out) / "screen_and_score_execution_manifest.json"
        assert mpath.is_file()
        m = json.loads(mpath.read_text(encoding="utf-8"))

        # Anchor verification
        assert m["runtime_bundle_hash"] == HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH
        assert m["runtime_bundle_hash_role"] == HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE

        # 4 runtime bundle hashes verification in runtime_provenance
        rp = m["runtime_provenance"]
        for key in (
            "stage1_runtime_hash",
            "fast_runtime_hash",
            "reporter_runtime_hash",
            "data_fast_release_hash",
            "environment_lock_sha256",
            "repository_commit_sha",
            "repository_tree_sha",
        ):
            val = rp.get(key)
            assert isinstance(val, str), f"{key} missing or not string"
            assert len(val) >= 40, f"{key} invalid hash length: {val}"

        # input_hashes propagation
        inp = m["input_hashes"]
        assert inp["stage1_runtime_hash"] == rp["stage1_runtime_hash"]
        assert inp["fast_runtime_hash"] == rp["fast_runtime_hash"]
        assert inp["reporter_runtime_hash"] == rp["reporter_runtime_hash"]
        assert inp["data_fast_release_hash"] == rp["data_fast_release_hash"]
        assert inp["environment_lock_sha256"] == rp["environment_lock_sha256"]
        assert inp["runtime_bundle_sha256"] == HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH

        # Execution classification dynamic cutoffs (NO stale 2026-09-04 labels)
        ec = m["execution_classification"]
        assert ec["effective_data_cutoff"] == "2026-03-27"
        assert ec["effective_market_cutoff"] == "2026-03-27"
        assert ec["network_access"] == "DISABLED_OFFLINE"
        assert ec["offline_isolation_enforced"] is True
        assert ec["real_sec_download"] is False
        assert ec["input_mode"] == "PRELIMINARY_ENRICHED_PARQUET"
        assert "cli_certification_fixture_cutoff" not in ec
        assert "preliminary_canonical_output_cutoff" not in ec

        # Also verify run_manifest.json has identical execution_classification and runtime_provenance
        rm_path = Path(tmp_out) / "run_manifest.json"
        assert rm_path.is_file()
        rm = json.loads(rm_path.read_text(encoding="utf-8"))
        assert rm["execution_classification"] == ec
        assert rm["runtime_provenance"] == rp
        assert rm["runtime_bundle_hash"] == HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH


def test_h7b_ac3_fixture_cutoff_labels_preserved_only_on_2026_09_04():
    """Verify 2026-09-04 fixture cutoff labels are preserved ONLY when cutoff == '2026-09-04'."""
    ec_fixture = build_dynamic_execution_classification(
        parquet_path="tests/fixtures/candidates_enriched_5.parquet",
        data_cutoff="2026-09-04",
        is_self_contained=False,
    )
    assert ec_fixture["cli_certification_fixture_cutoff"] == "2026-09-04"
    assert ec_fixture["preliminary_canonical_output_cutoff"] == "2026-09-08"
    assert ec_fixture["effective_data_cutoff"] == "2026-09-04"
    assert ec_fixture["effective_market_cutoff"] == "2026-09-04"

    ec_non_fixture = build_dynamic_execution_classification(
        parquet_path="tests/fixtures/candidates_enriched_5.parquet",
        data_cutoff="2026-11-14",
        is_self_contained=True,
    )
    assert "cli_certification_fixture_cutoff" not in ec_non_fixture
    assert "preliminary_canonical_output_cutoff" not in ec_non_fixture
    assert ec_non_fixture["effective_data_cutoff"] == "2026-11-14"
    assert ec_non_fixture["effective_market_cutoff"] == "2026-11-14"
    assert ec_non_fixture["input_mode"] == "SELF_CONTAINED_FAST_INPUT_PARQUET"


# -----------------------------------------------------------------------------
# Test 3: H7B-AC3 Finalize Run & Zero-Warning read_fast_run Compatibility
# -----------------------------------------------------------------------------

def test_h7b_ac3_finalize_run_and_fast_reader_compatibility():
    """Verify finalized run with cutoff > 2026-09-04 reads cleanly in fast_reader with zero warnings."""
    fixture_path = FEDERALES_DIR / "tests" / "fixtures" / "candidates_enriched_5.parquet"

    with tempfile.TemporaryDirectory() as tmp_out:
        code = run_company_score_from_parquet(
            parquet_path=str(fixture_path),
            output_dir=tmp_out,
            data_cutoff="2026-10-15",
            policy_manifest_path=str(FEDERALES_DIR / "governance" / "fast_211_production_policy_manifest.json"),
            policy_file_path=str(FEDERALES_DIR / "config" / "policies" / "fast_scoring_v2_1_1.json"),
            strategy_id="mid-large",
            policy_version="2.1.1",
            allow_overwrite=True,
        )
        assert code == 0

        # Load policy authority & run registry
        auth, auth_rep = load_policy_authority(
            FEDERALES_DIR / "governance" / "fast_211_production_policy_manifest.json",
            base_dir=FEDERALES_DIR,
        )
        assert auth is not None, f"PolicyAuthority load failed: {auth_rep.issues}"
        registry = load_run_registry()

        # Read run via canonical fast_reader
        res = read_fast_run(Path(tmp_out), authority=auth, registry=registry)
        assert res.report.ok is True, f"fast_reader failed: {res.report.blocking}"
        assert len(res.report.blocking) == 0

        # ZERO R-CUTOFF-LABEL-LATER-THAN-DATA issues
        cutoff_issues = [i for i in res.report.issues if i.code == "R-CUTOFF-LABEL-LATER-THAN-DATA"]
        assert len(cutoff_issues) == 0, f"Unexpected cutoff label issues: {cutoff_issues}"
        assert len(res.report.warnings) == 0


def test_h7b_ac2_finalize_run_standalone_defaults():
    """Verify RunDirectoryManager.finalize_run auto-generates runtime_provenance and classification when None."""
    with tempfile.TemporaryDirectory() as tmp_base:
        staging_dir = os.path.join(tmp_base, "test_run.staging")
        output_dir = os.path.join(tmp_base, "test_run")
        os.makedirs(staging_dir, exist_ok=True)

        manifest = RunDirectoryManager.finalize_run(
            staging_dir=staging_dir,
            output_dir=output_dir,
            run_id="test_run",
            data_cutoff="2026-11-01",
            policy_version="2.1.1",
            strategy_id="mid-large",
            primary_weight_set="B1",
            snapshot_hashes={},
            input_hashes={},
            output_hashes={},
            population_reconciliation={},
            runtime_provenance=None,
            execution_classification=None,
            dry_run=True,
        )
        assert "runtime_provenance" in manifest
        assert manifest["runtime_provenance"]["runtime_bundle_hash"] == HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH
        assert "execution_classification" in manifest
        assert manifest["execution_classification"]["effective_data_cutoff"] == "2026-11-01"


# -----------------------------------------------------------------------------
# Test 4: H7B-AC4 Lockfile and Zero Cross-Repo Shims Hygiene
# -----------------------------------------------------------------------------

def test_h7b_ac4_lockfile_and_zero_shims_hygiene():
    """Verify requirements.lock validity, environment_lock_sha256 parity, and zero sys.path shims."""
    lock_path = FEDERALES_DIR / "requirements.lock"
    assert lock_path.is_file(), f"requirements.lock missing at {lock_path}"

    lock_content = lock_path.read_text(encoding="utf-8")
    pinned_lines = [
        line.strip()
        for line in lock_content.splitlines()
        if line.strip() and not line.strip().startswith("#") and "==" in line
    ]
    assert len(pinned_lines) > 10, f"Expected >10 pinned requirements, found {len(pinned_lines)}"

    # Exact hash match against RuntimeManifestBuilder
    raw_lock_hash = hashlib.sha256(lock_path.read_bytes()).hexdigest()
    builder = RuntimeManifestBuilder(FEDERALES_DIR)
    manifest = builder.build_full_runtime_manifest()
    assert manifest["environment_contract"]["environment_lock_sha256"] == raw_lock_hash

    # AST scan for zero sys.path cross-repo shims to investment_os
    target_files = [
        FEDERALES_DIR / "scripts" / "run_stage1_pipeline.py",
        FEDERALES_DIR / "scripts" / "run_company_score_from_parquet.py",
        FEDERALES_DIR / "src" / "reporting" / "fast_results_reporter_cli.py",
    ] + list((FEDERALES_DIR / "src").rglob("*.py"))

    detected_shims: List[str] = []
    for file_path in target_files:
        try:
            content = file_path.read_text(encoding="utf-8-sig").lstrip("\ufeff")
            tree = ast.parse(content, filename=str(file_path))
        except Exception as e:
            pytest.fail(f"Failed to parse {file_path}: {e}")

        for node in ast.walk(tree):
            # Check for direct imports: import investment_os or from investment_os import ...
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                modules = [node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]
                for mod in modules:
                    if mod and "investment_os" in mod:
                        detected_shims.append(f"{file_path}: import {mod}")
            # Check for sys.path manipulation pointing to investment_os
            elif isinstance(node, ast.Call):
                fn_name = ast.unparse(node.func)
                if "sys.path" in fn_name:
                    for arg in node.args:
                        arg_str = ast.unparse(arg)
                        if "investment_os" in arg_str:
                            detected_shims.append(f"{file_path}: {fn_name}({arg_str})")

    assert len(detected_shims) == 0, f"Forbidden investment_os shims detected: {detected_shims}"
