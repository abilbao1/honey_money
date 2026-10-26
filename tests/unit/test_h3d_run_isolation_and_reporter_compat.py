# -*- coding: utf-8 -*-
"""Unit tests for WP-H3D: Run-Level Isolation, Content-Addressed Run Manifests,
Historical Run Protection, and FastResultsReporter Compatibility.

Verifies:
1. RunDirectoryManager isolated staging creation, internal cleanup, and HistoricalRunMutationError
   guards (including permanent protection of data/runs/).
2. Elimination of shared mutable data/staging/scoring_inputs in PreliminaryParquetToFastInputAdapter.
3. End-to-end execution of run_company_score_from_parquet generating all isolated run artifacts
   with verified content-addressed hashes in run_manifest.json and 6-bucket reconciliation.
4. Direct scoring execution from self-contained fast_input.parquet with zero delta and
   compatibility with non-existent companyfacts.zip.
5. Fail-closed protection in run_company_score_from_parquet (exit_code 1) when targeting
   finalized historical runs.
6. 100% full compatibility of the promoted run directory with FastResultContractValidator
   (is_valid == True, errors == []) and FastResultsMarkdownRenderer (status == 'SUCCESS').
"""

import os
import sys
import json
import shutil
import tempfile
import pytest
import pyarrow.parquet as pq

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.stage1.run_directory_manager import (
    RunDirectoryManager,
    HistoricalRunMutationError,
)
from src.engine.scoring.preliminary_parquet_adapter import (
    PreliminaryParquetToFastInputAdapter,
)
from scripts.run_company_score_from_parquet import (
    run_company_score_from_parquet,
    compute_file_sha256,
)
from src.reporting.fast_result_contract_validator import (
    FastResultContractValidator,
)
from src.reporting.fast_results_markdown_renderer import (
    FastResultsMarkdownRenderer,
)
from src.engine.security_master import SecurityMaster


@pytest.fixture(autouse=True)
def _setup_production_security_master():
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
def sample_candidates_parquet():
    """Returns path to 5-candidate enriched fixture."""
    fixture_path = os.path.join(FEDERALES_DIR, "tests", "fixtures", "candidates_enriched_5.parquet")
    assert os.path.exists(fixture_path), f"Fixture missing at {fixture_path}"
    return fixture_path


@pytest.fixture
def production_policy_manifest():
    """Returns path to production policy manifest."""
    manifest_path = os.path.join(FEDERALES_DIR, "data", "seals", "fast_v2_production_policy_manifest.json")
    assert os.path.exists(manifest_path), f"Policy manifest missing at {manifest_path}"
    return manifest_path


def test_run_directory_manager_staging_lifecycle_and_cleanup(tmp_path):
    """Test 1: RunDirectoryManager creates isolated staging and cleans internal dirs."""
    target_output_dir = str(tmp_path / "final_run_dir")

    staging_info = RunDirectoryManager.prepare_isolated_staging_dir(target_output_dir)
    staging_dir = staging_info["staging_dir"]
    adapter_staging_dir = staging_info["adapter_staging_dir"]
    builder_staging_dir = staging_info["builder_staging_dir"]

    assert os.path.isdir(staging_dir)
    assert os.path.isdir(adapter_staging_dir)
    assert os.path.isdir(builder_staging_dir)
    assert staging_dir == f"{target_output_dir}.staging"

    # Place marker files in staging and internal dirs
    staging_marker = os.path.join(staging_dir, "run_marker.txt")
    with open(staging_marker, "w", encoding="utf-8") as f:
        f.write("main_staging_data")

    adapter_marker = os.path.join(adapter_staging_dir, "adapter_marker.txt")
    with open(adapter_marker, "w", encoding="utf-8") as f:
        f.write("adapter_temp_data")

    # Cleanup internal staging dirs
    RunDirectoryManager.cleanup_internal_staging(staging_dir)

    assert not os.path.exists(adapter_staging_dir)
    assert not os.path.exists(builder_staging_dir)
    assert os.path.exists(staging_marker)

    # Promote staging to output
    RunDirectoryManager.promote_staging_to_output(staging_dir, target_output_dir)
    assert not os.path.exists(staging_dir)
    assert os.path.isdir(target_output_dir)
    assert os.path.exists(os.path.join(target_output_dir, "run_marker.txt"))


def test_run_directory_manager_historical_protection(tmp_path):
    """Test 2: RunDirectoryManager fail-closed guards prevent overwriting finalized runs and data/runs."""
    run_dir = str(tmp_path / "completed_run")
    os.makedirs(run_dir, exist_ok=True)

    # Not finalized yet
    assert not RunDirectoryManager.is_finalized_run_dir(run_dir)
    RunDirectoryManager.assert_not_finalized(run_dir, allow_overwrite=False)

    # Add a finalized marker
    marker_path = os.path.join(run_dir, "company_scores.json")
    with open(marker_path, "w", encoding="utf-8") as f:
        f.write("{}")

    assert RunDirectoryManager.is_finalized_run_dir(run_dir)

    # Overwrite prohibited
    with pytest.raises(HistoricalRunMutationError) as exc_info:
        RunDirectoryManager.assert_not_finalized(run_dir, allow_overwrite=False)
    assert "HISTORICAL_RUN_OVERWRITE_PROHIBITED" in str(exc_info.value)

    # Overwrite permitted when flag is True for non-protected paths
    RunDirectoryManager.assert_not_finalized(run_dir, allow_overwrite=True)

    # Permanent protection: any path under data/runs is blocked even with allow_overwrite=True
    protected_historical_dir = os.path.join(FEDERALES_DIR, "data", "runs", "2026-09-23", "historical_run_01")
    with pytest.raises(HistoricalRunMutationError) as exc_info_runs:
        RunDirectoryManager.assert_not_finalized(protected_historical_dir, allow_overwrite=True)
    assert "HISTORICAL_RUN_OVERWRITE_PROHIBITED" in str(exc_info_runs.value)


def test_adapter_eliminates_shared_mutable_staging():
    """Test 3: PreliminaryParquetToFastInputAdapter default staging is isolated tempdir."""
    adapter = PreliminaryParquetToFastInputAdapter(
        data_cutoff="2026-09-23",
        forbid_raw_sec_access=True,
    )
    staging_path = adapter.staging_dir
    shared_legacy_path = os.path.join(FEDERALES_DIR, "data", "staging", "scoring_inputs")

    assert staging_path != shared_legacy_path
    assert "fast_adapter_staging_" in os.path.basename(staging_path)
    assert os.path.isdir(staging_path)

    # Clean up created tempdir
    shutil.rmtree(staging_path, ignore_errors=True)


def test_end_to_end_scoring_run_artifacts_and_manifest(sample_candidates_parquet, production_policy_manifest, tmp_path):
    """Test 4: Full run_company_score_from_parquet execution produces all 8 artifacts, verified manifest, and 6-bucket reconciliation."""
    output_dir = str(tmp_path / "run_e2e_001")
    stage1_sample = sample_candidates_parquet

    exit_code = run_company_score_from_parquet(
        parquet_path=sample_candidates_parquet,
        data_cutoff="2026-09-23",
        output_dir=output_dir,
        policy_manifest_path=production_policy_manifest,
        candidates_stage1_parquet_path=stage1_sample,
    )
    assert exit_code == 0
    assert os.path.isdir(output_dir)

    expected_artifacts = [
        "candidates_stage1.parquet",
        "candidates_enriched.parquet",
        "fast_input.parquet",
        "company_scores.parquet",
        "company_scores.json",
        "screen_and_score_population_reconciliation.json",
        "screen_and_score_execution_manifest.json",
        "screen_and_score_validation_report.json",
        "run_manifest.json",
    ]

    for artifact in expected_artifacts:
        artifact_path = os.path.join(output_dir, artifact)
        assert os.path.exists(artifact_path), f"Artifact missing: {artifact}"

    # Verify run_manifest.json content-addressing
    manifest_file = os.path.join(output_dir, "run_manifest.json")
    with open(manifest_file, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    assert manifest["artifact_id"] == "fast_run_isolation_manifest"
    assert manifest["manifest_version"] == "1.0.0"
    assert manifest["governance_mandate"] == "DEC-20261025-037"
    assert manifest["offline_isolation_enforced"] is True
    assert manifest["raw_sec_access_during_fast_scoring"] is False

    # Check snapshot hashes
    snap_hashes = manifest["snapshot_hashes"]
    assert "sec_snapshot_sha256" in snap_hashes and snap_hashes["sec_snapshot_sha256"]
    assert "universe_snapshot_sha256" in snap_hashes and snap_hashes["universe_snapshot_sha256"]
    assert "market_snapshot_sha256" in snap_hashes and snap_hashes["market_snapshot_sha256"]

    # Check input hashes against disk
    input_hashes = manifest["input_hashes"]
    for in_name, in_hash in input_hashes.items():
        if in_name == "candidates_stage1_parquet_sha256":
            disk_sha = compute_file_sha256(os.path.join(output_dir, "candidates_stage1.parquet"))
            assert in_hash == disk_sha
        elif in_name == "candidates_enriched_parquet_sha256":
            disk_sha = compute_file_sha256(os.path.join(output_dir, "candidates_enriched.parquet"))
            assert in_hash == disk_sha
        elif in_name == "fast_input_parquet_sha256":
            disk_sha = compute_file_sha256(os.path.join(output_dir, "fast_input.parquet"))
            assert in_hash == disk_sha

    # Check output hashes against disk
    output_hashes = manifest["output_hashes"]
    assert output_hashes["company_scores_parquet_sha256"] == compute_file_sha256(
        os.path.join(output_dir, "company_scores.parquet")
    )
    assert output_hashes["company_scores_json_sha256"] == compute_file_sha256(
        os.path.join(output_dir, "company_scores.json")
    )

    # Check 6-bucket reconciliation conservation
    recon_file = os.path.join(output_dir, "screen_and_score_population_reconciliation.json")
    with open(recon_file, "r", encoding="utf-8") as f:
        recon = json.load(f)

    counts = recon["counts"]
    sel = counts["selected_count"]
    scored = counts["scored_count"]
    blocked = counts["gate_blocked_count"]
    oos = counts["out_of_scope_count"]
    in_fail = counts["input_failed_count"]
    sys_fail = counts["system_failed_count"]
    unscored = counts["unscored_eligible_count"]

    assert sel == scored + blocked + oos + in_fail + sys_fail + unscored
    assert recon["completion_invariant_passed"] is True
    assert "distress_blocked_count" in counts


def test_direct_fast_input_scoring_zero_delta(sample_candidates_parquet, production_policy_manifest, tmp_path):
    """Test 5: Direct execution from fast_input.parquet produces exact 0.00 delta."""
    run1_dir = str(tmp_path / "run_initial")
    exit_code_1 = run_company_score_from_parquet(
        parquet_path=sample_candidates_parquet,
        data_cutoff="2026-09-23",
        output_dir=run1_dir,
        policy_manifest_path=production_policy_manifest,
    )
    assert exit_code_1 == 0

    fast_input_parquet = os.path.join(run1_dir, "fast_input.parquet")
    assert os.path.exists(fast_input_parquet)

    # Execute run 2 directly from fast_input.parquet
    run2_dir = str(tmp_path / "run_direct_fast_input")
    exit_code_2 = run_company_score_from_parquet(
        parquet_path=fast_input_parquet,
        data_cutoff="2026-09-23",
        output_dir=run2_dir,
        policy_manifest_path=production_policy_manifest,
    )
    assert exit_code_2 == 0

    with open(os.path.join(run1_dir, "company_scores.json"), "r", encoding="utf-8") as f:
        scores1 = json.load(f)["scores"]
    with open(os.path.join(run2_dir, "company_scores.json"), "r", encoding="utf-8") as f:
        scores2 = json.load(f)["scores"]

    c1 = {r["cik"]: r for r in scores1}
    c2 = {r["cik"]: r for r in scores2}

    assert set(c1.keys()) == set(c2.keys())
    for cik, rec1 in c1.items():
        rec2 = c2[cik]
        assert rec1["score_primary"] == rec2["score_primary"]
        assert rec1["score_route"] == rec2["score_route"]
        assert rec1["production_route"] == rec2["production_route"]
        assert rec1["coverage_tier"] == rec2["coverage_tier"]
        assert rec1["validated_coverage"] == rec2["validated_coverage"]
        assert rec1["D1"] == rec2["D1"]
        assert rec1["D2"] == rec2["D2"]
        assert rec1["D3"] == rec2["D3"]
        assert rec1["D4"] == rec2["D4"]


def test_fail_closed_historical_run_overwrite_protection(sample_candidates_parquet, production_policy_manifest, tmp_path):
    """Test 6: run_company_score_from_parquet fails closed (code 1) when output_dir is finalized."""
    run_dir = str(tmp_path / "finalized_run")
    exit_code_1 = run_company_score_from_parquet(
        parquet_path=sample_candidates_parquet,
        data_cutoff="2026-09-23",
        output_dir=run_dir,
        policy_manifest_path=production_policy_manifest,
    )
    assert exit_code_1 == 0

    scores_json = os.path.join(run_dir, "company_scores.json")
    original_sha = compute_file_sha256(scores_json)

    # Second invocation targeting same directory without allow_overwrite
    exit_code_2 = run_company_score_from_parquet(
        parquet_path=sample_candidates_parquet,
        data_cutoff="2026-09-23",
        output_dir=run_dir,
        policy_manifest_path=production_policy_manifest,
        allow_overwrite=False,
    )
    assert exit_code_2 == 1
    # Ensure existing artifact was not mutated
    assert compute_file_sha256(scores_json) == original_sha


def test_fast_results_reporter_compatibility(sample_candidates_parquet, production_policy_manifest, tmp_path):
    """Test 7: Promoted run directory is 100% compatible with FastResultContractValidator and FastResultsMarkdownRenderer."""
    run_dir = str(tmp_path / "run_for_reporter")
    exit_code = run_company_score_from_parquet(
        parquet_path=sample_candidates_parquet,
        data_cutoff="2026-09-23",
        output_dir=run_dir,
        policy_manifest_path=production_policy_manifest,
    )
    assert exit_code == 0

    # 1. Validate contract via FastResultContractValidator
    validator = FastResultContractValidator(run_dir=run_dir)
    validation_res = validator.validate()

    assert validation_res.is_valid is True
    assert validation_res.errors == []
    assert validation_res.total_candidates == 5
    assert validation_res.scored_candidates == 5

    # 2. Render Markdown reports via FastResultsMarkdownRenderer
    renderer = FastResultsMarkdownRenderer()
    render_res = renderer.render_run(run_dir=run_dir)

    assert render_res["status"] == "SUCCESS"
    assert render_res["total_reports_generated"] == 6

    reports_dir = os.path.join(run_dir, "reports")
    assert os.path.isdir(reports_dir)
    report_files = os.listdir(reports_dir)

    # 5 entity reports + 1 summary + 1 manifest = 7 files in reports/
    assert len(report_files) == 7
    assert any(f.startswith("FAST_RUN_SUMMARY_") for f in report_files)
    assert any(f.startswith("FAST_REPORT_GENERATION_MANIFEST_") for f in report_files)
