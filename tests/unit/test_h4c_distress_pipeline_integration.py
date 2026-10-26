# -*- coding: utf-8 -*-
"""Comprehensive Unit Tests for WP-H4C: Distress Pipeline Integration.

Mandate: DEC-20261026-038 (H4 Governance)
Closed Contract: governance/contracts/h4/WP-H4C.contract.json

Verifies:
1. FAST_INPUT_PARQUET_SCHEMA extension to exactly 90 typed columns with zero pa.null() columns.
2. Sensitivity of compute_fast_input_row_sha256 to all 5 distress columns.
3. PreliminaryParquetToFastInputAdapter preservation of distress fields under forbid_raw_sec_access=True.
4. Gate status and population bucket mapping for terminal distress, incomplete evidence, and non-blocking warnings.
5. End-to-end execution of run_company_score_from_parquet with 6-bucket population reconciliation,
   distress_blocked_count tracking, and distress metadata in JSON/Parquet outputs.
6. 100% compatibility with FastResultsReporter (FastResultContractValidator and FastResultsMarkdownRenderer).
"""

import os
import sys
import json
import pytest
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.stage1.fast_input_builder import (
    FAST_INPUT_PARQUET_SCHEMA,
    FAST_INPUT_ADDITIONAL_COLUMNS,
    FastInputBuilder,
    compute_fast_input_row_sha256,
)
from src.engine.scoring.preliminary_parquet_adapter import (
    PreliminaryParquetToFastInputAdapter,
)
from scripts.run_company_score_from_parquet import (
    run_company_score_from_parquet,
)
from src.reporting.fast_result_contract_validator import (
    FastResultContractValidator,
)
from src.reporting.fast_results_markdown_renderer import (
    FastResultsMarkdownRenderer,
)
from src.engine.security_master import SecurityMaster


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
def production_policy_manifest():
    """Returns path to production policy manifest."""
    manifest_path = os.path.join(FEDERALES_DIR, "data", "seals", "fast_v2_production_policy_manifest.json")
    assert os.path.exists(manifest_path), f"Policy manifest missing at {manifest_path}"
    return manifest_path


def test_schema_90_columns_and_zero_pa_null():
    """Test 1: FAST_INPUT_PARQUET_SCHEMA has 90 columns, zero pa.null(), and 5 string distress columns."""
    assert len(FAST_INPUT_PARQUET_SCHEMA) == 90

    # Strict invariant: zero pa.null() columns in schema
    for field in FAST_INPUT_PARQUET_SCHEMA:
        assert not pa.types.is_null(field.type), f"Field {field.name} has prohibited pa.null() type!"

    distress_fields = [
        "distress_evidence_coverage",
        "distress_gate_result",
        "distress_lifecycle_status",
        "distress_evidence_ledger_json",
        "distress_snapshot_sha256",
    ]

    schema_field_map = {f.name: f for f in FAST_INPUT_PARQUET_SCHEMA}
    for df_name in distress_fields:
        assert df_name in schema_field_map, f"Missing distress column: {df_name}"
        assert schema_field_map[df_name].type == pa.string(), f"Column {df_name} must be pa.string()"

    # Also verify FAST_INPUT_ADDITIONAL_COLUMNS definitions
    add_col_names = [c[0] for c in FAST_INPUT_ADDITIONAL_COLUMNS]
    for df_name in distress_fields:
        assert df_name in add_col_names, f"Column {df_name} missing from FAST_INPUT_ADDITIONAL_COLUMNS"


def test_compute_fast_input_row_sha256_distress_sensitivity():
    """Test 2: compute_fast_input_row_sha256 changes digest when any distress field changes."""
    base_row = {f.name: f"val_{f.name}" for f in FAST_INPUT_PARQUET_SCHEMA}
    base_row["fast_input_row_sha256"] = ""
    base_hash = compute_fast_input_row_sha256(base_row)
    assert len(base_hash) == 64

    distress_fields = [
        "distress_evidence_coverage",
        "distress_gate_result",
        "distress_lifecycle_status",
        "distress_evidence_ledger_json",
        "distress_snapshot_sha256",
    ]

    for df_name in distress_fields:
        mutated_row = dict(base_row)
        mutated_row[df_name] = f"mutated_{df_name}_value"
        mutated_hash = compute_fast_input_row_sha256(mutated_row)
        assert mutated_hash != base_hash, f"Hash did not change when mutating {df_name}!"


def test_preliminary_adapter_offline_mode_preserves_distress_columns(tmp_path):
    """Test 3: PreliminaryParquetToFastInputAdapter preserves distress columns when forbid_raw_sec_access=True."""
    src_pq = os.path.join(FEDERALES_DIR, "outputs", "candidates_enriched_mid-large.parquet")
    df = pq.read_table(src_pq).to_pandas()
    sub_df = df[df["ticker"] == "NVDA"]

    sub_pq = str(tmp_path / "nvda_sub.parquet")
    sub_df.to_parquet(sub_pq)

    fast_pq = str(tmp_path / "fast_input.parquet")
    FastInputBuilder.build_fast_input_parquet(
        source_parquet_path=sub_pq,
        output_parquet_path=fast_pq,
        data_cutoff="2026-10-08",
        staging_dir=str(tmp_path / "staging"),
    )

    df_fast = pq.read_table(fast_pq).to_pandas()
    row_fast = df_fast.iloc[0]

    adapter = PreliminaryParquetToFastInputAdapter(
        data_cutoff="2026-10-08",
        companyfacts_zip_path=str(tmp_path / "nonexistent_companyfacts.zip"),
        forbid_raw_sec_access=True,
    )

    entity_input, meta = adapter.adapt_candidate(row_fast)
    assert entity_input is not None
    assert meta["distress_evidence_coverage"] == "COMPLETE"
    assert meta["distress_gate_result"] == "NO_BLOCKING_EVIDENCE_FOUND"
    assert meta["distress_lifecycle_status"] == "UNKNOWN"
    assert meta.get("distress_evidence_ledger_json") is not None
    assert meta.get("distress_snapshot_sha256") is not None


def test_preliminary_adapter_gate_mapping_terminal_and_incomplete():
    """Test 4: Adapter maps terminal distress and incomplete evidence to correct status and bucket."""
    adapter = PreliminaryParquetToFastInputAdapter(
        data_cutoff="2026-10-08",
        forbid_raw_sec_access=False,
    )

    # 1. Terminal Chapter 11 bankruptcy candidate
    cand_ch11 = {
        "cik": "0000886158",
        "ticker": "BBBY",
        "company_name": "BED BATH & BEYOND INC",
        "bankruptcy_filed": True,
        "bankruptcy_filing_date": "2023-04-23",
        "is_valid_for_analysis": True,
    }
    ent_ch11, meta_ch11 = adapter.adapt_candidate(cand_ch11)
    assert ent_ch11 is None
    assert meta_ch11["result_status"] == "BLOCKED_BANKRUPTCY"
    assert meta_ch11["population_bucket"] == "GATE_BLOCKED"
    assert meta_ch11["distress_gate_result"] == "DISTRESS_BLOCKED"
    assert "bankruptcy" in meta_ch11["blocking_reason"].lower() or "chapter 11" in meta_ch11["blocking_reason"].lower()

    # 2. Terminal Liquidation candidate
    cand_liq = {
        "cik": "0000099993",
        "ticker": "WIND",
        "company_name": "DK-BUTTERFLY LIQUIDATING TRUST",
        "liquidation_plan_confirmed": True,
        "liquidation_date": "2023-09-29",
        "is_valid_for_analysis": True,
    }
    ent_liq, meta_liq = adapter.adapt_candidate(cand_liq)
    assert ent_liq is None
    assert meta_liq["result_status"] == "BLOCKED_LIQUIDATION"
    assert meta_liq["population_bucket"] == "GATE_BLOCKED"
    assert meta_liq["distress_gate_result"] == "DISTRESS_BLOCKED"
    assert "liquidation" in meta_liq["blocking_reason"].lower()

    # 3. Terminal Cessation of operations candidate
    cand_cess = {
        "cik": "0000099994",
        "ticker": "SHUT",
        "company_name": "CEASED OPERATIONS CORP",
        "cessation_of_operations": True,
        "cessation_date": "2024-03-01",
        "is_valid_for_analysis": True,
    }
    ent_cess, meta_cess = adapter.adapt_candidate(cand_cess)
    assert ent_cess is None
    assert meta_cess["result_status"] == "BLOCKED_CESSATION"
    assert meta_cess["population_bucket"] == "GATE_BLOCKED"
    assert meta_cess["distress_gate_result"] == "DISTRESS_BLOCKED"
    assert "cessation" in meta_cess["blocking_reason"].lower()

    # 4. Incomplete Distress Evidence candidate (self-contained row mapping)
    row_incomplete = {
        "is_self_contained_fast_input": True,
        "ticker": "MISS",
        "cik": "0001999999",
        "company_name": "Missing Evidence Corp",
        "precomputed_result_status": "BLOCKED_INPUT_FAILED",
        "precomputed_final_gate_status": "BLOCKED_INPUT_FAILED",
        "precomputed_blocking_reason": "DISTRESS_EVIDENCE_INCOMPLETE",
        "distress_evidence_coverage": "UNAVAILABLE",
        "distress_gate_result": "DISTRESS_EVIDENCE_INCOMPLETE",
        "distress_lifecycle_status": "UNKNOWN",
        "precomputed_meta_json": json.dumps({
            "result_status": "BLOCKED_INPUT_FAILED",
            "population_bucket": "INPUT_FAILED",
            "blocking_reason": "DISTRESS_EVIDENCE_INCOMPLETE",
            "final_status_authority": "FastDistressGate",
        }),
    }
    ent_inc, meta_inc = adapter.adapt_candidate(row_incomplete)
    assert ent_inc is None
    assert meta_inc["result_status"] == "BLOCKED_INPUT_FAILED"
    assert meta_inc["population_bucket"] == "INPUT_FAILED"
    assert meta_inc["blocking_reason"] == "DISTRESS_EVIDENCE_INCOMPLETE"
    assert meta_inc["final_status_authority"] == "FastDistressGate"


def test_amd_distress_lifecycle_status_superseded():
    """Test 5: Explicitly verify that AMD (0000002488) has distress_lifecycle_status == 'SUPERSEDED',
    distress_gate_result == 'NO_BLOCKING_EVIDENCE_FOUND', and precomputed_result_status == 'SCORED'."""
    src_pq = os.path.join(FEDERALES_DIR, "outputs", "candidates_enriched_mid-large.parquet")
    df = pq.read_table(src_pq).to_pandas()
    row_amd = df[df["ticker"] == "AMD"].iloc[0]

    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-10-08")
    ent, meta = adapter.adapt_candidate(row_amd)

    assert ent is not None, "Expected AMD to be eligible and adapted"
    assert meta.get("result_status") == "SCORED"
    assert meta.get("distress_gate_result") == "NO_BLOCKING_EVIDENCE_FOUND"
    assert meta.get("distress_lifecycle_status") == "SUPERSEDED"


def test_end_to_end_pipeline_reconciliation_and_distress_tracking(production_policy_manifest, tmp_path):
    """Test 6: Full pipeline execution verifying distress columns, 6-bucket reconciliation, and distress counts."""
    src_pq = os.path.join(FEDERALES_DIR, "outputs", "candidates_enriched_mid-large.parquet")
    df = pq.read_table(src_pq).to_pandas()

    # Select representative subset:
    # 1. NVDA: Scored clean entity
    # 2. FICO: Scored entity with non-blocking distress warning (negative equity)
    # 3. HEI-A: Input failed entity (BLOCKED_INPUT_FAILED due to multi-class share data)
    # 4. CMLSQ: Terminal Chapter 11 bankruptcy entity (BLOCKED_BANKRUPTCY)
    sub_df = df[df["ticker"].isin(["NVDA", "FICO", "HEI-A"])].copy()

    cmlsq_row = dict(sub_df.iloc[0])
    cmlsq_row["ticker"] = "CMLSQ"
    cmlsq_row["canonical_ticker"] = "CMLSQ"
    cmlsq_row["cik"] = "0001058623"
    cmlsq_row["company_name"] = "Cumulus Media Inc."
    cmlsq_row["is_valid_for_analysis"] = True
    sub_df = pd.concat([sub_df, pd.DataFrame([cmlsq_row])], ignore_index=True)
    assert len(sub_df) == 4

    input_pq = str(tmp_path / "sub_candidates.parquet")
    sub_df.to_parquet(input_pq)

    run_dir = str(tmp_path / "distress_integrated_run")
    exit_code = run_company_score_from_parquet(
        parquet_path=input_pq,
        data_cutoff="2026-10-08",
        output_dir=run_dir,
        policy_manifest_path=production_policy_manifest,
    )
    assert exit_code == 0

    # 1. Inspect company_scores.parquet
    scores_pq_path = os.path.join(run_dir, "company_scores.parquet")
    assert os.path.exists(scores_pq_path)
    tbl = pq.read_table(scores_pq_path)
    col_names = tbl.column_names
    assert "distress_evidence_coverage" in col_names
    assert "distress_gate_result" in col_names
    assert "distress_lifecycle_status" in col_names
    assert "distress_status" in col_names

    # 2. Inspect company_scores.json
    scores_json_path = os.path.join(run_dir, "company_scores.json")
    assert os.path.exists(scores_json_path)
    with open(scores_json_path, "r", encoding="utf-8") as f:
        scores_payload = json.load(f)

    scores_by_ticker = {r["canonical_ticker"]: r for r in scores_payload["scores"]}
    assert len(scores_by_ticker) == 4

    # Scored Clean: NVDA
    nvda_rec = scores_by_ticker["NVDA"]
    assert nvda_rec["result_status"] == "SCORED"
    assert nvda_rec["population_bucket"] == "SCORED"
    assert nvda_rec["distress_gate_result"] == "NO_BLOCKING_EVIDENCE_FOUND"
    assert nvda_rec["score_primary"] is not None

    # Scored Warning: FICO (negative equity)
    fico_rec = scores_by_ticker["FICO"]
    assert fico_rec["result_status"] == "SCORED"
    assert fico_rec["population_bucket"] == "SCORED"
    assert fico_rec["distress_gate_result"] == "DISTRESS_WARNING_NON_BLOCKING"
    assert fico_rec["distress_lifecycle_status"] == "ACTIVE"
    assert fico_rec["score_primary"] is not None
    assert "DISTRESS_WARNING" in fico_rec["warning_summary"]
    assert "Negative stockholders equity" in fico_rec["warning_summary"]

    # Terminal Distress: CMLSQ
    cmlsq_rec = scores_by_ticker["CMLSQ"]
    assert cmlsq_rec["result_status"] == "BLOCKED_BANKRUPTCY"
    assert cmlsq_rec["population_bucket"] == "GATE_BLOCKED"
    assert cmlsq_rec["distress_gate_result"] == "DISTRESS_BLOCKED"
    assert cmlsq_rec["distress_lifecycle_status"] == "ACTIVE"
    assert cmlsq_rec["score_primary"] is None

    # Input Failed: HEI-A
    hei_rec = scores_by_ticker["HEI-A"]
    assert hei_rec["result_status"] == "BLOCKED_INPUT_FAILED"
    assert hei_rec["population_bucket"] == "INPUT_FAILED"
    assert hei_rec["score_primary"] is None

    # 3. Population reconciliation verification
    recon_path = os.path.join(run_dir, "screen_and_score_population_reconciliation.json")
    assert os.path.exists(recon_path)
    with open(recon_path, "r", encoding="utf-8") as f:
        recon = json.load(f)

    counts = recon["counts"]
    assert counts["selected_count"] == 4
    assert counts["scored_count"] == 2
    assert counts["gate_blocked_count"] == 1
    assert counts["out_of_scope_count"] == 0
    assert counts["input_failed_count"] == 1
    assert counts["system_failed_count"] == 0
    assert counts["unscored_eligible_count"] == 0
    assert counts["distress_blocked_count"] == 1
    assert recon["completion_invariant_passed"] is True

    # 4. Check run manifest inputs
    run_manifest_path = os.path.join(run_dir, "run_manifest.json")
    with open(run_manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    assert "distress_snapshot_sha256" in manifest["input_hashes"]


def test_fast_results_reporter_full_compatibility(production_policy_manifest, tmp_path):
    """Test 7: Promoted run containing scored warnings, terminal distress, and input failed validates and renders 100%."""
    src_pq = os.path.join(FEDERALES_DIR, "outputs", "candidates_enriched_mid-large.parquet")
    df = pq.read_table(src_pq).to_pandas()
    sub_df = df[df["ticker"].isin(["NVDA", "FICO", "HEI-A"])].copy()

    cmlsq_row = dict(sub_df.iloc[0])
    cmlsq_row["ticker"] = "CMLSQ"
    cmlsq_row["canonical_ticker"] = "CMLSQ"
    cmlsq_row["cik"] = "0001058623"
    cmlsq_row["company_name"] = "Cumulus Media Inc."
    cmlsq_row["is_valid_for_analysis"] = True
    sub_df = pd.concat([sub_df, pd.DataFrame([cmlsq_row])], ignore_index=True)

    input_pq = str(tmp_path / "sub_candidates.parquet")
    sub_df.to_parquet(input_pq)

    run_dir = str(tmp_path / "reporter_run")
    exit_code = run_company_score_from_parquet(
        parquet_path=input_pq,
        data_cutoff="2026-10-08",
        output_dir=run_dir,
        policy_manifest_path=production_policy_manifest,
    )
    assert exit_code == 0

    # 1. Validate contract via FastResultContractValidator
    validator = FastResultContractValidator(run_dir=run_dir)
    validation_res = validator.validate()
    assert validation_res.is_valid is True
    assert validation_res.errors == []
    assert validation_res.total_candidates == 4
    assert validation_res.scored_candidates == 2

    # 2. Render Markdown reports via FastResultsMarkdownRenderer
    renderer = FastResultsMarkdownRenderer()
    render_res = renderer.render_run(run_dir=run_dir)
    assert render_res["status"] == "SUCCESS"
    assert render_res["total_reports_generated"] == 5

    reports_dir = os.path.join(run_dir, "reports")
    assert os.path.isdir(reports_dir)
    report_files = os.listdir(reports_dir)

    # 4 entity reports + 1 summary + 1 generation manifest = 6 files in reports/
    assert len(report_files) == 6
    assert any(f.startswith("FAST_RUN_SUMMARY_") for f in report_files)
    assert any(f.startswith("FAST_REPORT_GENERATION_MANIFEST_") for f in report_files)
