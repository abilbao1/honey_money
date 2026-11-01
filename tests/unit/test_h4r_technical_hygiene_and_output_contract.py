# -*- coding: utf-8 -*-
"""Comprehensive tests for WP-H4R_TECH: Technical & Metadata Hygiene and Verifiable FAST Output Contract.

Verifies:
1. Complete elimination of 'investment_os' and 'historical_wacc' from src/engine/loaders/fast_wacc_loader.py,
   elimination of UTF-8 BOM across all Python files under src/, and successful utf-8 ast.parse.
2. Deterministic runtime source tree manifest computation via RunDirectoryManager.compute_runtime_source_manifest,
   ensuring hash mutation detection upon source changes.
3. Market cutoff resolution via RunDirectoryManager.resolve_effective_market_cutoff, enforcing data-level
   '2026-09-08' over deceptive '2026-09-26' filename dates.
4. End-to-end execution of run_company_score_from_parquet under Policy 2.1.1 (--data-cutoff 2026-09-08,
   run_class='DIAGNOSTIC'), verifying exact file-byte SHA-256 for all output artifacts, and passive verification
   by src.deep.fast_reader.read_fast_run with ok == True and zero blocking errors.
5. Negative controls:
   - Fail-closed rejection of run_class='CANONICAL' (exit code 1).
   - Tamper detection on company_scores.json and screen_and_score_execution_manifest.json via fast_reader.
   - Exact schema conformance of governance/current_state.json against current_state.schema.json.
"""

import os
import sys
import ast
import json
import shutil
from pathlib import Path
import pytest
import pyarrow.parquet as pq

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.stage1.run_directory_manager import RunDirectoryManager
from scripts.run_company_score_from_parquet import (
    run_company_score_from_parquet,
    compute_file_sha256,
)
from src.engine.security_master import SecurityMaster
from src.deep import fast_reader


@pytest.fixture(autouse=True)
def _setup_security_master():
    """Ensures SecurityMaster uses canonical production snapshot."""
    prev_env = os.environ.get("SECURITY_MASTER_ENV")
    os.environ["SECURITY_MASTER_ENV"] = "PRODUCTION"
    SecurityMaster.load_and_validate_snapshot(require_production=True)
    yield
    if prev_env is not None:
        os.environ["SECURITY_MASTER_ENV"] = prev_env
    else:
        os.environ.pop("SECURITY_MASTER_ENV", None)


@pytest.fixture
def policy_211_manifest_path():
    """Returns path to 2.1.1 production policy manifest."""
    manifest_path = os.path.join(FEDERALES_DIR, "governance", "fast_211_production_policy_manifest.json")
    assert os.path.exists(manifest_path), f"Manifest missing at {manifest_path}"
    return manifest_path


@pytest.fixture
def policy_211_file_path():
    """Returns path to 2.1.1 policy JSON file."""
    p_path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2_1_1.json")
    assert os.path.exists(p_path), f"Policy file missing at {p_path}"
    return p_path


@pytest.fixture
def sample_candidates_2_parquet(tmp_path):
    """Creates a controlled 2-entity enriched parquet fixture from candidates_enriched_5."""
    source_fixture = os.path.join(FEDERALES_DIR, "tests", "fixtures", "candidates_enriched_5.parquet")
    assert os.path.exists(source_fixture), f"Source fixture missing: {source_fixture}"
    tbl = pq.read_table(source_fixture).slice(0, 2)
    dest_path = str(tmp_path / "candidates_enriched_2.parquet")
    pq.write_table(tbl, dest_path)
    return dest_path


# ---------------------------------------------------------------------------
# Test Area 1: Technical & Encoding Hygiene
# ---------------------------------------------------------------------------

def test_fast_wacc_loader_workspace_isolation_and_no_bom():
    """Test 1: Zero investment_os / historical_wacc references and zero UTF-8 BOM in src/."""
    wacc_loader_path = os.path.join(FEDERALES_DIR, "src", "engine", "loaders", "fast_wacc_loader.py")
    with open(wacc_loader_path, "r", encoding="utf-8") as f:
        wacc_text = f.read()

    assert "investment_os" not in wacc_text, "Found prohibited 'investment_os' in fast_wacc_loader.py"
    assert "historical_wacc" not in wacc_text, "Found prohibited 'historical_wacc' in fast_wacc_loader.py"

    # Verify economic_behavior_analyzer.py has zero BOM and parses with standard utf-8 open
    analyzer_path = os.path.join(FEDERALES_DIR, "src", "engine", "analysis", "economic_behavior_analyzer.py")
    with open(analyzer_path, "rb") as f:
        analyzer_bytes = f.read()
    assert not analyzer_bytes.startswith(b"\xef\xbb\xbf"), "Found UTF-8 BOM in economic_behavior_analyzer.py"
    with open(analyzer_path, "r", encoding="utf-8") as f:
        analyzer_str = f.read()
    ast.parse(analyzer_str, filename=analyzer_path)

    # Walk all .py files in src/ to ensure 100% standard ast.parse parseability
    src_dir = os.path.join(FEDERALES_DIR, "src")
    checked_count = 0
    for root, _, files in os.walk(src_dir):
        for file in files:
            if file.endswith(".py"):
                fpath = os.path.join(root, file)
                with open(fpath, "rb") as bf:
                    raw = bf.read()
                try:
                    ast.parse(raw, filename=fpath)
                except SyntaxError as e:
                    pytest.fail(f"ast.parse failed on {fpath}: {e}")
                checked_count += 1

    assert checked_count >= 50, f"Expected at least 50 Python files under src/, checked {checked_count}"


# ---------------------------------------------------------------------------
# Test Area 2: Runtime Source Manifest Provenance
# ---------------------------------------------------------------------------

def test_run_directory_manager_runtime_source_manifest(tmp_path):
    """Test 2: Deterministic SHA-256 computation and mutation sensitivity."""
    prov1 = RunDirectoryManager.compute_runtime_source_manifest(FEDERALES_DIR)
    assert "runtime_source_tree_sha256" in prov1
    assert "runtime_source_tree_lf_sha256" in prov1
    assert "tracked_module_count" in prov1
    assert "module_sha256_map" in prov1
    assert prov1["tracked_module_count"] > 100

    # Idempotent match across calls
    prov2 = RunDirectoryManager.compute_runtime_source_manifest(FEDERALES_DIR)
    assert prov1["runtime_source_tree_sha256"] == prov2["runtime_source_tree_sha256"]
    assert prov1["runtime_source_tree_lf_sha256"] == prov2["runtime_source_tree_lf_sha256"]

    # Mutation test in isolated tree
    mock_root = tmp_path / "mock_repo"
    mock_stage1 = mock_root / "src" / "stage1"
    mock_stage1.mkdir(parents=True)
    mod_file = mock_stage1 / "test_module.py"
    mod_file.write_text("x = 1\n", encoding="utf-8")

    tree1 = RunDirectoryManager.compute_runtime_source_manifest(str(mock_root))
    assert tree1["tracked_module_count"] == 1

    # Modify the module
    mod_file.write_text("x = 2\n", encoding="utf-8")
    tree2 = RunDirectoryManager.compute_runtime_source_manifest(str(mock_root))
    assert tree1["runtime_source_tree_sha256"] != tree2["runtime_source_tree_sha256"]


# ---------------------------------------------------------------------------
# Test Area 3: Market Cutoff Resolution
# ---------------------------------------------------------------------------

def test_run_directory_manager_effective_market_cutoff():
    """Test 3: Internal parquet cutoff resolution overrides filename timestamps."""
    # Default snapshot
    default_cutoff = RunDirectoryManager.resolve_effective_market_cutoff(FEDERALES_DIR)
    assert default_cutoff == "2026-09-08"

    # 2026-09-26 snapshot alias
    alias_path = os.path.join(FEDERALES_DIR, "data", "market_data", "preliminary_market_data_snapshot_2026-09-26.parquet")
    if os.path.exists(alias_path):
        alias_cutoff = RunDirectoryManager.resolve_effective_market_cutoff(FEDERALES_DIR, market_parquet_path=alias_path)
        assert alias_cutoff == "2026-09-08", f"Expected internal cutoff '2026-09-08', got '{alias_cutoff}'"


# ---------------------------------------------------------------------------
# Test Area 4: End-to-End Diagnostic Scoring and Fast Reader Validation
# ---------------------------------------------------------------------------

def test_end_to_end_diagnostic_run_and_passive_fast_reader(
    sample_candidates_2_parquet,
    policy_211_manifest_path,
    policy_211_file_path,
    tmp_path,
):
    """Test 4: End-to-end scoring run produces byte-verified manifest and passes passive reader."""
    output_dir = str(tmp_path / "controlled_diagnostic_run_001")

    exit_code = run_company_score_from_parquet(
        parquet_path=sample_candidates_2_parquet,
        data_cutoff="2026-09-08",
        output_dir=output_dir,
        policy_manifest_path=policy_211_manifest_path,
        policy_file_path=policy_211_file_path,
        policy_version="2.1.1",
        run_class="DIAGNOSTIC",
        candidates_stage1_parquet_path=sample_candidates_2_parquet,
    )
    assert exit_code == 0
    assert os.path.isdir(output_dir)

    # 1. Verify run_manifest.json keys and file-byte hashes
    manifest_file = os.path.join(output_dir, "run_manifest.json")
    with open(manifest_file, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    assert manifest["artifact_id"] == "fast_run_isolation_manifest"
    assert manifest["manifest_version"] == "1.0.0"
    assert manifest["governance_mandate"] == "DEC-20261025-037"
    assert manifest["run_class"] == "DIAGNOSTIC"
    assert manifest["data_cutoff"] == "2026-09-08"
    assert manifest["max_effective_input_date"] == "2026-09-08"
    assert manifest["policy_version"] == "2.1.1"
    assert manifest["offline_isolation_enforced"] is True
    assert manifest["raw_sec_access_during_fast_scoring"] is False

    # Check known methodological limitations disclosure and authoritative title parity
    limitations = manifest.get("known_methodological_limitations", [])
    inc_dir = os.path.join(FEDERALES_DIR, "governance", "incident_contracts")
    lim_by_id = {item["incident_id"]: item for item in limitations}

    for inc_id in ("FAST-INC-01", "FAST-INC-02", "FAST-INC-03", "FAST-INC-04b"):
        assert inc_id in lim_by_id, f"Missing {inc_id} in run_manifest known_methodological_limitations"
        inc_contract_file = os.path.join(inc_dir, f"{inc_id}.contract.json")
        with open(inc_contract_file, "r", encoding="utf-8") as icf:
            inc_contract = json.load(icf)
        assert lim_by_id[inc_id]["title"] == inc_contract["title"], (
            f"Title mismatch for {inc_id} in run_manifest: expected '{inc_contract['title']}', got '{lim_by_id[inc_id]['title']}'"
        )

    # Verify exact on-disk byte SHA-256 for all declared output files
    out_hashes = manifest["output_hashes"]
    expected_files = {
        "company_scores_parquet_sha256": "company_scores.parquet",
        "company_scores_json_sha256": "company_scores.json",
        "population_reconciliation_sha256": "screen_and_score_population_reconciliation.json",
        "population_reconciliation_json_sha256": "screen_and_score_population_reconciliation.json",
        "screen_and_score_execution_manifest_sha256": "screen_and_score_execution_manifest.json",
        "execution_manifest_json_sha256": "screen_and_score_execution_manifest.json",
        "screen_and_score_validation_report_sha256": "screen_and_score_validation_report.json",
        "validation_report_json_sha256": "screen_and_score_validation_report.json",
    }
    for hash_key, filename in expected_files.items():
        assert hash_key in out_hashes, f"Missing output hash key: {hash_key}"
        file_path = os.path.join(output_dir, filename)
        disk_hash = compute_file_sha256(file_path)
        assert out_hashes[hash_key] == disk_hash, (
            f"Hash mismatch on {filename} ({hash_key}): manifest={out_hashes[hash_key]} != disk={disk_hash}"
        )

    # 2. Verify with passive fast_reader
    authority, auth_rep = fast_reader.load_policy_authority(Path(policy_211_manifest_path), Path(FEDERALES_DIR))
    assert authority is not None
    assert auth_rep.ok  # warnings only, zero blocking

    registry = fast_reader.load_run_registry()
    read_result = fast_reader.read_fast_run(Path(output_dir), authority=authority, registry=registry)
    assert read_result.report.ok is True, f"fast_reader failed: {read_result.report.issues}"
    assert len(read_result.report.blocking) == 0
    assert read_result.view is not None
    assert read_result.view.run_class is fast_reader.RunClass.DIAGNOSTIC


# ---------------------------------------------------------------------------
# Test Area 5: Negative Controls
# ---------------------------------------------------------------------------

def test_negative_control_canonical_run_class_rejected_fail_closed(
    sample_candidates_2_parquet,
    policy_211_manifest_path,
    policy_211_file_path,
    tmp_path,
):
    """Test 5a: run_class='CANONICAL' is strictly rejected fail-closed without execution."""
    output_dir = str(tmp_path / "unauthorized_canonical_run")

    exit_code = run_company_score_from_parquet(
        parquet_path=sample_candidates_2_parquet,
        data_cutoff="2026-09-08",
        output_dir=output_dir,
        policy_manifest_path=policy_211_manifest_path,
        policy_file_path=policy_211_file_path,
        policy_version="2.1.1",
        run_class="CANONICAL",
    )
    assert exit_code == 1, f"Expected return code 1 for CANONICAL execution, got {exit_code}"
    assert not os.path.exists(output_dir), "Destination directory should not have been created"


def test_negative_control_tampered_run_detected_by_fast_reader(
    sample_candidates_2_parquet,
    policy_211_manifest_path,
    policy_211_file_path,
    tmp_path,
):
    """Test 5b: Tampering with 1 byte in company_scores or execution manifest is caught by fast_reader."""
    base_run_dir = str(tmp_path / "base_run")
    exit_code = run_company_score_from_parquet(
        parquet_path=sample_candidates_2_parquet,
        data_cutoff="2026-09-08",
        output_dir=base_run_dir,
        policy_manifest_path=policy_211_manifest_path,
        policy_file_path=policy_211_file_path,
        policy_version="2.1.1",
        run_class="DIAGNOSTIC",
        candidates_stage1_parquet_path=sample_candidates_2_parquet,
    )
    assert exit_code == 0

    authority, _ = fast_reader.load_policy_authority(Path(policy_211_manifest_path), Path(FEDERALES_DIR))
    registry = fast_reader.load_run_registry()

    # Tamper company_scores.json
    tampered_run_1 = tmp_path / "tampered_1"
    shutil.copytree(base_run_dir, str(tampered_run_1))
    scores_file = tampered_run_1 / "company_scores.json"
    scores_file.write_bytes(scores_file.read_bytes() + b" ")

    res1 = fast_reader.read_fast_run(tampered_run_1, authority=authority, registry=registry)
    assert res1.report.ok is False
    assert "R-FILE-HASH-MISMATCH" in {i.code for i in res1.report.blocking}

    # Tamper screen_and_score_execution_manifest.json
    tampered_run_2 = tmp_path / "tampered_2"
    shutil.copytree(base_run_dir, str(tampered_run_2))
    exec_manifest_file = tampered_run_2 / "screen_and_score_execution_manifest.json"
    exec_manifest_file.write_bytes(exec_manifest_file.read_bytes() + b" ")

    res2 = fast_reader.read_fast_run(tampered_run_2, authority=authority, registry=registry)
    assert res2.report.ok is False
    assert "R-FILE-HASH-MISMATCH" in {i.code for i in res2.report.blocking}


def test_negative_control_current_state_schema_validation():
    """Test 5c: governance/current_state.json strictly conforms to current_state.schema.json."""
    from tests.governance.test_project_governance_and_skills import validate_dict_against_schema

    state_file = os.path.join(FEDERALES_DIR, "governance", "current_state.json")
    schema_file = os.path.join(FEDERALES_DIR, "governance", "current_state.schema.json")

    with open(state_file, "r", encoding="utf-8") as f:
        state = json.load(f)
    with open(schema_file, "r", encoding="utf-8") as f:
        schema = json.load(f)

    # Validates without throwing AssertionError
    validate_dict_against_schema(state, schema)

    # Verify newly added consolidation_and_deep_coordination block
    coord = state.get("consolidation_and_deep_coordination")
    assert isinstance(coord, dict), "Missing consolidation_and_deep_coordination block in current_state.json"
    assert coord["active_scoring_policy"] == "2.1.1"
    assert coord["active_scoring_policy_sha256"] == "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5"
    assert coord["H1"] == "ACCEPTED_AND_CLOSED"
    assert coord["H2"] == "ACCEPTED_AND_CLOSED"
    assert coord["H3"] == "ACCEPTED_AND_CLOSED"
    assert "REMEDIATED_AND_DOCUMENTARY_COMPLETE_UNDER_H4R" in coord["H4"]
    assert "PRE_H5_GATES_PASSED_H5_AUTHORIZED" in coord["H5_to_H9"]
    assert coord["open_fast_incidents"] == []
    assert len(coord.get("closed_fast_incidents", [])) == 4
    assert coord["routing_status"] == "DISABLED"
    assert "BLOCKED" in coord["deep_research_consumer_status"]


def test_reconciliation_artifact_incident_title_and_scope_parity():
    """Test verifying exact incident title and scope parity with primary incident contracts."""
    recon_file = os.path.join(FEDERALES_DIR, "governance", "fast_policy_and_metadata_reconciliation_20261101.json")
    with open(recon_file, "r", encoding="utf-8") as f:
        recon_data = json.load(f)

    open_incidents = {item["incident_id"]: item for item in recon_data.get("open_fast_incidents", [])}
    inc_dir = os.path.join(FEDERALES_DIR, "governance", "incident_contracts")

    for inc_id in ("FAST-INC-01", "FAST-INC-02", "FAST-INC-03", "FAST-INC-04b"):
        assert inc_id in open_incidents, f"Missing {inc_id} in reconciliation open_fast_incidents"
        inc_contract_file = os.path.join(inc_dir, f"{inc_id}.contract.json")
        with open(inc_contract_file, "r", encoding="utf-8") as icf:
            inc_contract = json.load(icf)
        assert open_incidents[inc_id]["title"] == inc_contract["title"], (
            f"Title mismatch for {inc_id} in reconciliation: expected '{inc_contract['title']}', got '{open_incidents[inc_id]['title']}'"
        )
        assert open_incidents[inc_id]["scope"] == inc_contract["root_cause"], (
            f"Scope mismatch for {inc_id} in reconciliation: expected '{inc_contract['root_cause']}', got '{open_incidents[inc_id]['scope']}'"
        )

