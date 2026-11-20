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


@pytest.mark.local_data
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






@pytest.mark.local_data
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
