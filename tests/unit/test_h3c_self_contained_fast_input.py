# -*- coding: utf-8 -*-
"""Unit tests for WP-H3C: Self-Contained fast_input.parquet and Zero Raw SEC Access in FAST Scoring.

Verifies:
1. FAST_INPUT_PARQUET_SCHEMA has zero pa.null() columns and exactly 90 explicit typed columns.
2. FastInputBuilder.build_fast_input_parquet builds valid self-contained fast_input.parquet.
3. PreliminaryParquetToFastInputAdapter with forbid_raw_sec_access=True scores candidates
   from fast_input.parquet with ZERO raw SEC access (/nonexistent/companyfacts.zip).
4. 100% mathematical equivalence (0.00 delta, identical hashes, identical gate statuses)
   between self-contained fast_input scoring and legacy scoring on representative candidates.
5. PreliminaryParquetToFastInputAdapter raises RuntimeError if passed legacy rows when
   forbid_raw_sec_access=True.
"""

import os
import sys
import json
import tempfile
import pytest
import pyarrow as pa
import pyarrow.parquet as pq

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.stage1.fast_input_builder import (
    FastInputBuilder,
    FAST_INPUT_PARQUET_SCHEMA,
    compute_fast_input_row_sha256,
)
from src.engine.scoring.preliminary_parquet_adapter import PreliminaryParquetToFastInputAdapter
from src.engine.scoring.fast_scoring_engine_v2 import FastScoringEngineV2
from src.engine.contracts.fast_scoring import FastScoringPolicyV2
from src.engine.security_master import SecurityMaster


@pytest.fixture(autouse=True)
def _setup_production_security_master():
    """Ensures SecurityMaster uses canonical production snapshot for evaluating 50 candidates."""
    prev_env = os.environ.get("SECURITY_MASTER_ENV")
    os.environ["SECURITY_MASTER_ENV"] = "PRODUCTION"
    SecurityMaster.load_and_validate_snapshot(require_production=True)
    yield
    if prev_env is not None:
        os.environ["SECURITY_MASTER_ENV"] = prev_env
    else:
        os.environ.pop("SECURITY_MASTER_ENV", None)


def test_fast_input_parquet_schema_zero_null_columns():
    """Test 1: FAST_INPUT_PARQUET_SCHEMA has 0 pa.null() columns and matches contract."""
    assert len(FAST_INPUT_PARQUET_SCHEMA) == 90
    null_cols = [f.name for f in FAST_INPUT_PARQUET_SCHEMA if pa.types.is_null(f.type)]
    assert null_cols == [], f"Prohibited pa.null() columns found: {null_cols}"

    field_map = {f.name: f.type for f in FAST_INPUT_PARQUET_SCHEMA}
    # Verify core identity and stage 1 columns
    assert field_map["ticker"] == pa.string()
    assert field_map["cik"] == pa.string()
    assert field_map["revenue_ttm"] == pa.float64()
    assert field_map["revenue_ttm_status"] == pa.string()
    assert field_map["operating_income_ttm"] == pa.float64()
    assert field_map["stage1_enrichment_status"] == pa.string()

    # Verify self-contained FAST columns
    assert field_map["is_self_contained_fast_input"] == pa.bool_()
    assert field_map["legal_entity_name"] == pa.string()
    assert field_map["financial_series_json"] == pa.string()
    assert field_map["fast_metric_pack_json"] == pa.string()
    assert field_map["series_continuity_status"] == pa.string()
    assert field_map["precomputed_result_status"] == pa.string()
    assert field_map["precomputed_population_bucket"] == pa.string()
    assert field_map["precomputed_final_gate_status"] == pa.string()
    assert field_map["input_bundle_hash"] == pa.string()
    assert field_map["fast_input_row_sha256"] == pa.string()

    # Verify H4 distress columns
    assert field_map["distress_evidence_coverage"] == pa.string()
    assert field_map["distress_gate_result"] == pa.string()
    assert field_map["distress_lifecycle_status"] == pa.string()
    assert field_map["distress_evidence_ledger_json"] == pa.string()
    assert field_map["distress_snapshot_sha256"] == pa.string()


def test_fast_input_builder_builds_valid_parquet():
    """Test 2: FastInputBuilder builds valid self-contained fast_input.parquet."""
    source_pq = os.path.join(FEDERALES_DIR, "outputs", "candidates_enriched_mid-large.parquet")
    assert os.path.exists(source_pq), f"Missing source parquet: {source_pq}"

    with tempfile.TemporaryDirectory() as tmp_dir:
        out_pq = os.path.join(tmp_dir, "fast_input.parquet")
        manifest = FastInputBuilder.build_fast_input_parquet(
            source_parquet_path=source_pq,
            output_parquet_path=out_pq,
            data_cutoff="2026-10-08",
            strategy_hash="STRATEGY_TEST_HASH",
            universe_hash="UNIVERSE_TEST_HASH",
            preliminary_output_hash="PRELIM_TEST_HASH",
            staging_dir=os.path.join(tmp_dir, "adapter_staging"),
        )

        assert manifest["rows_count"] == 50
        assert manifest["eligible_rows_count"] == 48
        assert manifest["blocked_rows_count"] == 2
        assert manifest["schema_columns_count"] == 90
        assert manifest["compression"] == "SNAPPY"
        assert os.path.exists(out_pq)

        table = pq.read_table(out_pq)
        assert len(table) == 50
        assert len(table.column_names) == 90
        assert table.schema == FAST_INPUT_PARQUET_SCHEMA

        df = table.to_pandas()
        assert df["is_self_contained_fast_input"].all() == True
        assert (df["fast_input_row_sha256"].str.len() == 64).all()


def test_offline_scoring_zero_sec_access_and_mathematical_equivalence():
    """Test 3: PreliminaryParquetToFastInputAdapter adapts fast_input.parquet with ZERO raw SEC access."""
    source_pq = os.path.join(FEDERALES_DIR, "outputs", "candidates_enriched_mid-large.parquet")
    policy_path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        policy = FastScoringPolicyV2(**json.load(f))
    engine = FastScoringEngineV2(policy=policy)

    with tempfile.TemporaryDirectory() as tmp_dir:
        out_pq = os.path.join(tmp_dir, "fast_input.parquet")
        FastInputBuilder.build_fast_input_parquet(
            source_parquet_path=source_pq,
            output_parquet_path=out_pq,
            data_cutoff="2026-10-08",
            staging_dir=os.path.join(tmp_dir, "adapter_staging"),
        )

        df_source = pq.read_table(source_pq).to_pandas()
        df_fast = pq.read_table(out_pq).to_pandas()

        # Legacy adapter: requires real companyfacts.zip
        adapter_legacy = PreliminaryParquetToFastInputAdapter(
            data_cutoff="2026-10-08",
            forbid_raw_sec_access=False,
        )

        # Offline adapter: explicitly points to non-existent zip and enforces zero raw SEC access
        adapter_offline = PreliminaryParquetToFastInputAdapter(
            data_cutoff="2026-10-08",
            companyfacts_zip_path=os.path.join(tmp_dir, "nonexistent_companyfacts.zip"),
            forbid_raw_sec_access=True,
        )

        # Representative candidate set
        representative_tickers = ["NVDA", "MSFT", "VEEV", "AMGN", "EXEL", "CORT", "HEI-A", "NEM"]

        for ticker in representative_tickers:
            sub_src = df_source[df_source["ticker"] == ticker]
            assert not sub_src.empty, f"Ticker {ticker} not found in source parquet"
            row_src = sub_src.iloc[0]
            row_fast = df_fast[df_fast["ticker"] == ticker].iloc[0]

            ent_leg, meta_leg = adapter_legacy.adapt_candidate(row_src)
            ent_off, meta_off = adapter_offline.adapt_candidate(row_fast)

            # Invariant: identical gate status & population bucket
            assert meta_leg.get("final_gate_status") == meta_off.get("final_gate_status")
            assert meta_leg.get("population_bucket") == meta_off.get("population_bucket")
            assert meta_leg.get("result_status") == meta_off.get("result_status")
            assert meta_leg.get("input_bundle_hash") == meta_off.get("input_bundle_hash")

            if ent_leg is not None:
                assert ent_off is not None, f"Expected {ticker} to be adapted offline"
                score_leg = engine.evaluate_company_score_v2(ent_leg)
                score_off = engine.evaluate_company_score_v2(ent_off)

                # Strict 0.00 score delta
                delta = abs(score_leg.company_score_v2_raw_observed - score_off.company_score_v2_raw_observed)
                assert delta == 0.0, f"{ticker}: raw score delta {delta} != 0.0"

                # Strict dimension equivalence
                for dim_id in score_leg.dimensions:
                    d_leg = score_leg.dimensions[dim_id].raw_dimension_score
                    d_off = score_off.dimensions[dim_id].raw_dimension_score
                    assert d_leg == d_off, f"{ticker}: Dimension {dim_id} {d_leg} != {d_off}"
            else:
                assert ent_off is None, f"Expected {ticker} to be blocked offline"
                assert meta_leg.get("blocking_reason") == meta_off.get("blocking_reason")


def test_forbid_raw_sec_access_prohibits_legacy_rows():
    """Test 4: PreliminaryParquetToFastInputAdapter raises RuntimeError on legacy row when forbid_raw_sec_access=True."""
    adapter = PreliminaryParquetToFastInputAdapter(
        data_cutoff="2026-10-08",
        companyfacts_zip_path="/nonexistent/companyfacts.zip",
        forbid_raw_sec_access=True,
    )
    legacy_row = {
        "ticker": "TEST",
        "cik": "0001000000",
        "company_name": "Test Legacy Corp",
        "is_valid_for_analysis": True,
    }
    with pytest.raises(RuntimeError) as exc_info:
        adapter.adapt_candidate(legacy_row)
    assert "RAW_SEC_ACCESS_PROHIBITED_IN_FAST_SCORING" in str(exc_info.value)
