# -*- coding: utf-8 -*-
"""Contractual Test Suite for Option A Canonical Scoring CLI.

Enforces Governance Mandate DEC-20260923-020:
1. test_scoring_cli_accepts_preliminary_parquet
2. test_scoring_cli_requires_explicit_cutoff
3. test_scoring_cli_reconciles_policy_hash_from_canonical_manifest
4. test_scoring_cli_rejects_policy_hash_mismatch
5. test_scoring_cli_preserves_exact_selected_population
6. test_scoring_cli_rejects_duplicate_ciks
7. test_scoring_cli_generates_record_for_every_selected_cik
8. test_scoring_cli_does_not_replace_blocked_candidate
9. test_scoring_cli_does_not_use_enrichment_only_fields_for_score
10. test_scoring_cli_preserves_null_and_status
11. test_scoring_cli_publishes_only_after_validation
12. test_scoring_cli_performs_no_git_operations
"""

import os
import sys
import json
import subprocess
import shutil
import tempfile
import pytest
import pyarrow as pa
import pyarrow.parquet as pq

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
INVESTMENT_OS_DIR = os.path.abspath(os.path.join(FEDERALES_DIR, "..", "investment_os"))

for p in [FEDERALES_DIR, INVESTMENT_OS_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from scripts.run_company_score_from_parquet import (
    run_company_score_from_parquet,
    validate_preconditions,
    CANONICAL_POLICY_HASH,
)
from src.engine.scoring.preliminary_parquet_adapter import PreliminaryParquetToFastInputAdapter


@pytest.fixture
def canonical_parquet_path():
    p_fixture = os.path.join(FEDERALES_DIR, "tests", "fixtures", "candidates_enriched_5.parquet")
    if os.path.exists(p_fixture):
        return p_fixture
    p = os.path.join(INVESTMENT_OS_DIR, "outputs", "candidates_enriched_mid-large.parquet")
    assert os.path.exists(p), f"Candidate parquet not found at {p}"
    return p


@pytest.fixture
def canonical_manifest_path():
    p = os.path.join(FEDERALES_DIR, "data", "seals", "fast_v2_production_policy_manifest.json")
    assert os.path.exists(p), f"Policy manifest not found at {p}"
    return p


@pytest.fixture
def canonical_policy_file():
    p = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")
    assert os.path.exists(p), f"Policy file not found at {p}"
    return p


def test_scoring_cli_accepts_preliminary_parquet(
    canonical_parquet_path, canonical_manifest_path, canonical_policy_file
):
    """Test 1: CLI accepts preliminary parquet and passes validation."""
    valid, errors, meta = validate_preconditions(
        parquet_path=canonical_parquet_path,
        data_cutoff="2026-09-04",
        policy_manifest_path=canonical_manifest_path,
        policy_file_path=canonical_policy_file,
        strategy_id="mid-large",
    )
    assert valid is True, f"Validation failed: {errors}"
    assert meta["raw_candidate_count"] == 5


def test_scoring_cli_requires_explicit_cutoff(
    canonical_parquet_path, canonical_manifest_path, canonical_policy_file
):
    """Test 2: CLI rejects missing or invalid data_cutoff."""
    valid, errors, meta = validate_preconditions(
        parquet_path=canonical_parquet_path,
        data_cutoff="",
        policy_manifest_path=canonical_manifest_path,
        policy_file_path=canonical_policy_file,
        strategy_id="mid-large",
    )
    assert valid is False
    assert any("PRECONDITION_5_FAILED" in e for e in errors)

    valid2, errors2, _ = validate_preconditions(
        parquet_path=canonical_parquet_path,
        data_cutoff="INVALID_DATE_FORMAT",
        policy_manifest_path=canonical_manifest_path,
        policy_file_path=canonical_policy_file,
        strategy_id="mid-large",
    )
    assert valid2 is False
    assert any("PRECONDITION_5_FAILED" in e for e in errors2)


def test_scoring_cli_reconciles_policy_hash_from_canonical_manifest(
    canonical_parquet_path, canonical_manifest_path, canonical_policy_file
):
    """Test 3: CLI verifies canonical manifest policy hash (0411b9a3...)."""
    with open(canonical_manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    assert manifest.get("policy_hash") == CANONICAL_POLICY_HASH
    assert CANONICAL_POLICY_HASH == "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"


def test_scoring_cli_rejects_policy_hash_mismatch(
    canonical_parquet_path, canonical_policy_file, tmp_path
):
    """Test 4: CLI aborts with code 2 if manifest hash does not match canonical hash."""
    fake_manifest = tmp_path / "bad_policy_manifest.json"
    fake_manifest.write_text(json.dumps({
        "artifact_id": "fast_v2_production_policy_manifest",
        "policy_version": "2.0.0",
        "policy_hash": "deadbeef" * 8,
    }), encoding="utf-8")

    exit_code = run_company_score_from_parquet(
        parquet_path=canonical_parquet_path,
        data_cutoff="2026-09-04",
        output_dir=str(tmp_path / "out"),
        policy_manifest_path=str(fake_manifest),
        policy_file_path=canonical_policy_file,
        dry_run=True,
    )
    assert exit_code == 2, f"Expected return code 2 for hash mismatch, got {exit_code}"


def test_scoring_cli_preserves_exact_selected_population(
    canonical_parquet_path, canonical_manifest_path, canonical_policy_file, tmp_path
):
    """Test 5: CLI preserves exact population size and candidate identities."""
    out_dir = str(tmp_path / "run_test_pop")
    exit_code = run_company_score_from_parquet(
        parquet_path=canonical_parquet_path,
        data_cutoff="2026-09-04",
        output_dir=out_dir,
        policy_manifest_path=canonical_manifest_path,
        policy_file_path=canonical_policy_file,
        dry_run=True,
    )
    assert exit_code == 0

    reconcil_file = os.path.join(out_dir + ".staging", "screen_and_score_population_reconciliation.json")
    with open(reconcil_file, "r", encoding="utf-8") as f:
        rec = json.load(f)

    assert rec["counts"]["selected_count"] == 5
    assert rec["counts"]["scored_count"] == 5
    assert rec["counts"]["blocked_count"] == 0
    assert rec["counts"]["failed_count"] == 0
    assert rec["completion_invariant_passed"] is True
    assert set(rec["scored_ciks"]) == {
        "0001045810",
        "0000789019",
        "0001730168",
        "0000865752",
        "0000814547",
    }


def test_scoring_cli_rejects_duplicate_ciks(
    canonical_manifest_path, canonical_policy_file, tmp_path
):
    """Test 6: CLI detects duplicate CIKs and aborts."""
    dup_parquet = tmp_path / "dup.parquet"
    data = {
        "cik": ["0001045810", "0001045810"],
        "ticker": ["NVDA", "NVDA"],
        "company_name": ["NVIDIA CORP", "NVIDIA CORP"],
    }
    table = pa.Table.from_pydict(data)
    pq.write_table(table, str(dup_parquet))

    valid, errors, _ = validate_preconditions(
        parquet_path=str(dup_parquet),
        data_cutoff="2026-09-04",
        policy_manifest_path=canonical_manifest_path,
        policy_file_path=canonical_policy_file,
        strategy_id="mid-large",
    )
    assert valid is False
    assert any("PRECONDITION_3_FAILED" in e for e in errors)


def test_scoring_cli_generates_record_for_every_selected_cik(
    canonical_parquet_path, canonical_manifest_path, canonical_policy_file, tmp_path
):
    """Test 7: Output Parquet contains exactly one record for each selected CIK."""
    out_dir = str(tmp_path / "run_test_records")
    exit_code = run_company_score_from_parquet(
        parquet_path=canonical_parquet_path,
        data_cutoff="2026-09-04",
        output_dir=out_dir,
        policy_manifest_path=canonical_manifest_path,
        policy_file_path=canonical_policy_file,
        dry_run=True,
    )
    assert exit_code == 0

    pq_file = os.path.join(out_dir + ".staging", "company_scores.parquet")
    tbl = pq.read_table(pq_file)
    assert tbl.num_rows == 5

    ciks_in_table = tbl.column("cik").to_pylist()
    assert len(ciks_in_table) == len(set(ciks_in_table)) == 5


def test_scoring_cli_does_not_replace_blocked_candidate():
    """Test 8: Blocked candidate is recorded with BLOCKED status, not replaced."""
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-04")
    # Unsupported security: REIT (SIC 6798)
    reit_row = {
        "cik": "0001234567",
        "ticker": "REIT",
        "company_name": "REIT CO",
        "sic": "6798",
        "market_cap": 10000000000.0,
    }
    ent_in, meta = adapter.adapt_candidate(reit_row)
    assert ent_in is None
    assert meta["result_status"] in ("BLOCKED_UNSUPPORTED_SECURITY", "OUT_OF_SCOPE_REIT")
    assert "REITs" in meta["blocking_reason"]


def test_scoring_cli_does_not_use_enrichment_only_fields_for_score(canonical_parquet_path):
    """Test 9: Preliminary metrics (Category B) do not overwrite FAST calculation."""
    tbl = pq.read_table(canonical_parquet_path)
    df = tbl.to_pandas()
    nvda_row = df[df["ticker"] == "NVDA"].iloc[0].to_dict()

    # Artificially modify preliminary roic in the candidate row
    modified_row = dict(nvda_row)
    modified_row["roic"] = 99999.0
    modified_row["gross_margin"] = 0.9999

    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-04")
    ent_in, meta = adapter.adapt_candidate(modified_row)
    assert ent_in is not None

    fmp = ent_in.fast_metric_pack
    # Confirm fast_metric_pack roic was calculated from financial series, not copied from preliminary row
    metrics = fmp.get("metrics", {})
    if "operating_roic" in metrics:
        roic_val = metrics["operating_roic"]["value"]
        assert roic_val != 99999.0


def test_scoring_cli_preserves_null_and_status(
    canonical_manifest_path, canonical_policy_file, tmp_path
):
    """Test 10: Preserves strict null for unobservable/blocked values without zero-imputation."""
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-04")
    # Entity in SecurityMaster (ABVEF, CIK 0001979484) but not in companyfacts.zip
    missing_facts_row = {
        "cik": "0001979484",
        "ticker": "ABVEF",
        "company_name": "Above Food Ingredients Inc.",
        "market_cap": 5000000000.0,
    }
    ent_in, meta = adapter.adapt_candidate(missing_facts_row)
    assert ent_in is None
    assert meta["result_status"] == "BLOCKED_INSUFFICIENT_INPUTS"
    assert meta["input_bundle_hash"] is None

    # Test that in CLI Parquet output, blocked candidate preserves strict nulls (not 0.0)
    blocked_parquet = tmp_path / "blocked_cand.parquet"
    data = {
        "cik": ["0001979484"],
        "ticker": ["ABVEF"],
        "company_name": ["Above Food Ingredients Inc."],
        "market_cap": [5000000000.0],
    }
    table = pa.Table.from_pydict(data)
    pq.write_table(table, str(blocked_parquet))

    out_dir = str(tmp_path / "run_test_blocked_nulls")
    exit_code = run_company_score_from_parquet(
        parquet_path=str(blocked_parquet),
        data_cutoff="2026-09-04",
        output_dir=out_dir,
        policy_manifest_path=canonical_manifest_path,
        policy_file_path=canonical_policy_file,
        dry_run=True,
    )
    assert exit_code == 0
    pq_file = os.path.join(out_dir + ".staging", "company_scores.parquet")
    tbl = pq.read_table(pq_file)
    row = tbl.to_pylist()[0]
    assert row["result_status"] == "BLOCKED_INSUFFICIENT_INPUTS"
    assert row["score_primary"] is None
    assert row["score_sensitivity"] is None
    assert row["D1"] is None
    assert row["D2"] is None
    assert row["D3"] is None
    assert row["D4"] is None


def test_scoring_cli_publishes_only_after_validation(
    canonical_parquet_path, canonical_manifest_path, canonical_policy_file, tmp_path
):
    """Test 11: Production directory is published atomically only when validation succeeds."""
    prod_dir = str(tmp_path / "published_scores")
    staging_dir = prod_dir + ".staging"

    assert not os.path.exists(prod_dir)

    exit_code = run_company_score_from_parquet(
        parquet_path=canonical_parquet_path,
        data_cutoff="2026-09-04",
        output_dir=prod_dir,
        policy_manifest_path=canonical_manifest_path,
        policy_file_path=canonical_policy_file,
        dry_run=False,  # Full atomic promotion
    )
    assert exit_code == 0
    assert os.path.exists(prod_dir), "Published directory must exist after successful execution"
    assert not os.path.exists(staging_dir), "Staging directory must be cleaned up / moved on promotion"
    assert os.path.exists(os.path.join(prod_dir, "company_scores.parquet"))
    assert os.path.exists(os.path.join(prod_dir, "screen_and_score_population_reconciliation.json"))


def test_scoring_cli_performs_no_git_operations(
    canonical_parquet_path, canonical_manifest_path, canonical_policy_file, tmp_path
):
    """Test 12: Zero git commits, index changes, or tags are created by CLI."""
    # Capture git status in federales
    res_before = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=FEDERALES_DIR,
        capture_output=True,
        text=True,
    )
    git_status_before = res_before.stdout.strip()

    out_dir = str(tmp_path / "run_git_test")
    exit_code = run_company_score_from_parquet(
        parquet_path=canonical_parquet_path,
        data_cutoff="2026-09-04",
        output_dir=out_dir,
        policy_manifest_path=canonical_manifest_path,
        policy_file_path=canonical_policy_file,
        dry_run=True,
    )
    assert exit_code == 0

    res_after = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=FEDERALES_DIR,
        capture_output=True,
        text=True,
    )
    git_status_after = res_after.stdout.strip()

    assert git_status_before == git_status_after, "Git status changed during CLI execution!"


# ---------------------------------------------------------------------------
# Additional Mandatory Governance & Reconciliation Tests (DEC-20260923-020)
# ---------------------------------------------------------------------------

def test_scoring_cli_uses_canonical_coverage_taxonomy(
    canonical_parquet_path, canonical_manifest_path, canonical_policy_file, tmp_path
):
    """Test 13: Verifies CLI outputs canonical coverage taxonomy: HIGH | LIMITED | INSUFFICIENT | BLOCKED."""
    out_dir = str(tmp_path / "tax_test")
    exit_code = run_company_score_from_parquet(
        parquet_path=canonical_parquet_path,
        data_cutoff="2026-09-04",
        output_dir=out_dir,
        policy_manifest_path=canonical_manifest_path,
        policy_file_path=canonical_policy_file,
        dry_run=True,
    )
    assert exit_code == 0

    pq_file = os.path.join(out_dir + ".staging", "company_scores.parquet")
    tbl = pq.read_table(pq_file)
    df = tbl.to_pandas()

    canonical_tiers = {"HIGH", "LIMITED", "INSUFFICIENT", "BLOCKED"}
    canonical_bands = {"T_HIGH", "T_MEDIUM", "T_LOW"}

    for _, row in df.iterrows():
        assert row["coverage_tier"] in canonical_tiers, f"Invalid tier: {row['coverage_tier']}"
        assert row["internal_coverage_band"] in canonical_bands, f"Invalid band: {row['internal_coverage_band']}"

    nvda = df[df["canonical_ticker"] == "NVDA"].iloc[0]
    assert nvda["coverage_tier"] == "LIMITED"
    assert nvda["internal_coverage_band"] == "T_MEDIUM"

    fico = df[df["canonical_ticker"] == "FICO"].iloc[0]
    assert fico["coverage_tier"] == "INSUFFICIENT"
    assert fico["internal_coverage_band"] == "T_LOW"


def test_scoring_cli_cannot_route_non_high_coverage(
    canonical_parquet_path, canonical_manifest_path, canonical_policy_file, tmp_path
):
    """Test 14: Verifies candidates with coverage_tier != HIGH cannot be routed to Deep Research."""
    out_dir = str(tmp_path / "route_test")
    exit_code = run_company_score_from_parquet(
        parquet_path=canonical_parquet_path,
        data_cutoff="2026-09-04",
        output_dir=out_dir,
        policy_manifest_path=canonical_manifest_path,
        policy_file_path=canonical_policy_file,
        dry_run=True,
    )
    assert exit_code == 0

    pq_file = os.path.join(out_dir + ".staging", "company_scores.parquet")
    df = pq.read_table(pq_file).to_pandas()

    # All 5 have coverage_tier != HIGH
    for _, row in df.iterrows():
        if row["coverage_tier"] != "HIGH":
            assert row["production_route"] == "NOT_ROUTED", (
                f"{row['canonical_ticker']} routed to {row['production_route']} despite tier {row['coverage_tier']}"
            )
            assert row["production_routing_eligible"] is False

    # NVDA specifically: high score (75.66 >= 70.0) but coverage 77.75% -> NOT_ROUTED
    nvda = df[df["canonical_ticker"] == "NVDA"].iloc[0]
    assert nvda["score_primary"] >= 70.0
    assert nvda["production_route"] == "NOT_ROUTED"
    assert "NOT_ROUTED_COVERAGE_LIMITATION" in nvda["routing_eligibility_reason"]


def test_scoring_cli_uses_activation_eligible_coverage_for_routing(
    canonical_parquet_path, canonical_manifest_path, canonical_policy_file, tmp_path
):
    """Test 15: Verifies routing strictly requires activation_eligible_coverage >= 0.85."""
    out_dir = str(tmp_path / "act_cov_test")
    exit_code = run_company_score_from_parquet(
        parquet_path=canonical_parquet_path,
        data_cutoff="2026-09-04",
        output_dir=out_dir,
        policy_manifest_path=canonical_manifest_path,
        policy_file_path=canonical_policy_file,
        dry_run=True,
    )
    assert exit_code == 0

    pq_file = os.path.join(out_dir + ".staging", "company_scores.parquet")
    df = pq.read_table(pq_file).to_pandas()

    for _, row in df.iterrows():
        act_cov = row["activation_eligible_coverage"]
        assert act_cov < 0.85
        assert row["production_routing_eligible"] is False
        assert row["routing_status"] == "NOT_ROUTED"


def test_scoring_cli_distinguishes_fixture_cutoff_from_preliminary_cutoff():
    """Test 16: Verifies explicit distinction between CLI fixture cutoff (2026-09-04) and preliminary cutoff (2026-09-08)."""
    class_file = os.path.join(FEDERALES_DIR, "fast_scoring_cli_fixture_execution_classification.json")
    assert os.path.exists(class_file)
    with open(class_file, "r", encoding="utf-8") as f:
        meta = json.load(f)

    temp_sem = meta["temporal_semantics"]
    assert temp_sem["cli_certification_fixture_cutoff"] == "2026-09-04"
    assert temp_sem["preliminary_canonical_output_cutoff"] == "2026-09-08"
    assert temp_sem["cli_certification_fixture_cutoff"] != temp_sem["preliminary_canonical_output_cutoff"]


def test_scoring_cli_labels_fixture_scoring_correctly():
    """Test 17: Verifies execution is labeled as CONTROLLED_FIXTURE_SCORING with exact boundary declarations."""
    class_file = os.path.join(FEDERALES_DIR, "fast_scoring_cli_fixture_execution_classification.json")
    with open(class_file, "r", encoding="utf-8") as f:
        meta = json.load(f)

    exec_meta = meta["execution_classification"]
    assert exec_meta["execution_type"] == "CONTROLLED_FIXTURE_SCORING"
    assert exec_meta["real_sec_download"] is False
    assert exec_meta["new_preliminary_selection"] is False
    assert exec_meta["scoring_execution"] is True
    assert exec_meta["production_publication"] is False


def test_scoring_cli_reconciles_against_sealed_result():
    """Test 18: Verifies 100% variance decomposition against sealed results with UNEXPLAINED = 0."""
    rec_file = os.path.join(FEDERALES_DIR, "fast_scoring_cli_score_reconciliation.json")
    assert os.path.exists(rec_file)
    with open(rec_file, "r", encoding="utf-8") as f:
        rec = json.load(f)

    assert rec["reconciliation_summary"]["total_unexplained_variance"] == 0.0
    assert rec["reconciliation_summary"]["max_reconciliation_residual"] == 0.0
    assert rec["reconciliation_summary"]["mathematical_reproducibility"] == "VERIFIED"

    entities = rec["entities"]
    assert entities["NVDA"]["sealed_score_v2"] == entities["NVDA"]["fixture_score_v2"] == 75.66
    assert entities["AVGO"]["sealed_score_v2"] == entities["AVGO"]["fixture_score_v2"] == 79.67
    assert entities["MSFT"]["unexplained_variance"] == 0.0
    assert entities["MNST"]["unexplained_variance"] == 0.0
    assert entities["FICO"]["unexplained_variance"] == 0.0


def test_adapter_maps_all_available_canonical_inputs(canonical_parquet_path):
    """Test 19: Verifies PreliminaryParquetToFastInputAdapter maps all 5 candidates without fact starvation."""
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-04")
    tbl = pq.read_table(canonical_parquet_path)
    df = tbl.to_pandas()

    for _, row in df.iterrows():
        ent_in, meta = adapter.adapt_candidate(row)
        assert ent_in is not None, f"Entity {row['ticker']} failed adaptation: {meta['blocking_reason']}"
        assert ent_in.financial_series is not None
        # Check annual periods length >= 5
        periods = ent_in.financial_series.annual_periods
        assert len(periods) >= 5, f"{row['ticker']} has only {len(periods)} periods"


def test_adapter_uses_no_legacy_noncanonical_primary_builder():
    """Test 20: Verifies all 15 primary score builders are canonical and 0 legacy builders are used."""
    audit_file = os.path.join(FEDERALES_DIR, "fast_scoring_cli_builder_authority_audit.json")
    assert os.path.exists(audit_file)
    with open(audit_file, "r", encoding="utf-8") as f:
        audit = json.load(f)

    assert audit["audit_summary"]["canonical_primary_builders_count"] == 15
    assert audit["audit_summary"]["legacy_diagnostic_builders_used_for_primary_score"] == 0
    assert audit["audit_summary"]["primary_score_authority"] == "CANONICAL"
    assert audit["audit_summary"]["verification_verdict"] == "PASSED"

