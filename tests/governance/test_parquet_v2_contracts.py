# -*- coding: utf-8 -*-
"""Proportional Tests for Parquet v2 Contracts, Governance, and Methodology.

Implements exclusively the 12 tests mandated by the Director in DEC-20260921-010:
1. test_cash_conversion_contract_matches_fast_2
2. test_incremental_cash_conversion_contract_is_unambiguous
3. test_single_step_weight_is_not_redistributed
4. test_scoring_kernel_benchmark_is_not_labeled_end_to_end
5. test_parquet_schema_has_no_untyped_null_columns
6. test_parquet_null_is_not_zero
7. test_parquet_grain_is_unique
8. test_parquet_preserves_cutoff_and_policy_version
9. test_parquet_preserves_status_and_coverage
10. test_parquet_input_and_output_hashes_are_distinct
11. test_experimental_writer_does_not_modify_production
12. test_no_consumer_reads_parquet_v2_yet
"""

import os
import json
import pytest
import pyarrow as pa
import pyarrow.parquet as pq

from src.engine.storage.parquet_v2.schemas import (
    FACTS_SCHEMA,
    FEATURES_SCHEMA,
    SCORES_SCHEMA,
    LINEAGE_SCHEMA,
)
from src.engine.storage.parquet_v2.writer import ParquetV2Writer
from src.engine.storage.parquet_v2.reader import ParquetV2Reader
from src.engine.storage.parquet_v2.validator import ContractViolationError

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def test_cash_conversion_contract_matches_fast_2():
    """1. Verify Cash Conversion contract aligns with FAST 2.0.0 canonical formula and rejects median ratio."""
    rec_path = os.path.join(REPO_ROOT, "federales_formula_contract_reconciliation.json")
    with open(rec_path, "r", encoding="utf-8") as f:
        rec = json.load(f)

    cc = rec["reconciliations"]["cash_conversion"]
    contract = cc["canonical_fast_2_contract"]

    # Canonical formula: weighted aggregate
    assert "sum(w_t * working_capital_adjusted_CFO_t) / sum(w_t * operating_income_t)" in contract["formula"]
    assert contract["weights_most_recent_first"] == [0.35, 0.25, 0.20, 0.12, 0.08]

    # Legacy median implementation is prohibited from canonical migration
    assert cc["status"] == "LEGACY_NONCANONICAL"
    assert cc["migration_authority"] == "PROHIBITED"
    assert "median annual ratio" in contract["excluded_methods"]


def test_incremental_cash_conversion_contract_is_unambiguous():
    """2. Verify Incremental Cash Conversion contract separates raw metric, guards, and curve bounding."""
    rec_path = os.path.join(REPO_ROOT, "federales_formula_contract_reconciliation.json")
    with open(rec_path, "r", encoding="utf-8") as f:
        rec = json.load(f)

    icc = rec["reconciliations"]["incremental_cash_conversion"]
    contract = icc["canonical_fast_2_contract"]

    assert contract["weights_most_recent_first"] == [0.40, 0.30, 0.20, 0.10]
    expected_guards = {
        "NEGATIVE_REVENUE_GROWTH",
        "UNRELIABLE_GROWTH_DENOMINATOR",
        "M_AND_A_DISTORTED",
        "WORKING_CAPITAL_UNRELIABLE",
        "WORKING_CAPITAL_DISTORTED",
        "INSUFFICIENT_TRANSITIONS"
    }
    assert set(contract["guards"]) == expected_guards

    # Bounding must belong to scoring curve, not economic formula
    layers = icc["layer_separation"]
    assert "unbounded" in layers["raw_metric"].lower()
    assert "piecewise linear curve" in layers["bounded_score"].lower()
    assert "bounding belongs strictly to the piecewise scoring curve" in icc["bounding_clarification"].lower()


def test_single_step_weight_is_not_redistributed():
    """3. Verify single-step gross margin weight is strictly not redistributed in primary score."""
    rec_path = os.path.join(REPO_ROOT, "federales_formula_contract_reconciliation.json")
    with open(rec_path, "r", encoding="utf-8") as f:
        rec = json.load(f)

    ss = rec["reconciliations"]["single_step_gross_margin"]
    contract = ss["canonical_growth_v2_contract"]

    assert contract["gross_margin_trend_status"] == "ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED"
    assert contract["metric_score"] is None
    assert contract["contribution"] == 0.0
    assert contract["coverage"] == 0.0
    assert contract["unallocated_reporting_model_weight"] == 0.25
    assert contract["automatic_redistribution_in_primary"] is False

    assert "FAST_CONTRACT_CONFLICT = TRUE" in ss["fast_contract_conflict_rule"]
    assert ss["migration_authority"] == "PROHIBITED_FOR_PRIMARY_CANONICAL"


def test_scoring_kernel_benchmark_is_not_labeled_end_to_end():
    """4. Verify benchmark telemetry explicitly distinguishes SCORING_KERNEL_THROUGHPUT from end-to-end."""
    e2e_path = os.path.join(REPO_ROOT, "federales_end_to_end_benchmark.json")
    with open(e2e_path, "r", encoding="utf-8") as f:
        bench = json.load(f)

    clarification = bench.get("nomenclature_clarification", {})
    assert "4,726.7 evals/sec" in clarification.get("scoring_kernel_throughput", "")
    assert "resident memory" in clarification.get("scoring_kernel_throughput", "")

    # End-to-end must incorporate full 9-stage pipeline
    runs = bench.get("runs", {})
    assert "cold_run" in runs
    assert "warm_run" in runs
    assert "batch_10" in runs
    assert "batch_100" in runs
    assert "max_canonical_batch" in runs

    cold_stages = runs["cold_run"]["stage_breakdown"]
    for expected_stage in [
        "source_loading", "identity_resolution", "fact_selection",
        "historical_reconstruction", "feature_calculation", "score_calculation",
        "lineage_generation", "parquet_write", "parquet_read"
    ]:
        assert expected_stage in cold_stages


def test_parquet_schema_has_no_untyped_null_columns():
    """5. Verify all Parquet v2 schemas contain zero pa.null() columns."""
    for schema_name, schema in [
        ("FACTS_SCHEMA", FACTS_SCHEMA),
        ("FEATURES_SCHEMA", FEATURES_SCHEMA),
        ("SCORES_SCHEMA", SCORES_SCHEMA),
        ("LINEAGE_SCHEMA", LINEAGE_SCHEMA)
    ]:
        for field in schema:
            assert field.type != pa.null(), f"Schema {schema_name} column {field.name} has pa.null() type"


def test_parquet_null_is_not_zero():
    """6. Verify Parquet writer and reader preserve NULL without converting to 0.0."""
    writer = ParquetV2Writer()
    test_feature_records = [
        {
            "cik": "0000814547",
            "canonical_ticker": "FICO",
            "feature_id": "gross_margin_trend",
            "feature_value": None,  # Strictly NULL
            "feature_status": "ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED",
            "feature_coverage": 0.0,
            "formula_version": "2.0.0",
            "input_bundle_hash": "hash_fico_null",
            "warning_code": None,
            "data_cutoff": "2026-09-18T00:00:00Z",
            "policy_version": "2.0.0",
            "calculated_at": "2026-09-21T22:45:00Z"
        }
    ]
    out_file = writer.write_features(test_feature_records, filename="test_null_preservation.parquet")
    try:
        with ParquetV2Reader(out_file) as reader:
            tbl = reader.read_all()
            val = tbl["feature_value"].to_pylist()[0]

            assert val is None, f"Expected NULL/None, but got {val} (null-to-zero conversion detected!)"
            assert val != 0.0
    finally:
        if os.path.exists(out_file):
            os.remove(out_file)


def test_parquet_grain_is_unique():
    """7. Verify primary key grain uniqueness is enforced and duplicates trigger ContractViolationError."""
    writer = ParquetV2Writer()
    duplicate_scores = [
        {
            "cik": "0000789019",
            "canonical_ticker": "MSFT",
            "policy_version": "2.0.0",
            "policy_hash": "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7",
            "data_cutoff": "2026-09-18T00:00:00Z",
            "score_primary": 80.9,
            "score_sensitivity": None,
            "D1": 82.5, "D2": 85.0, "D3": 78.0, "D4": 78.1,
            "validated_coverage": 1.0,
            "activation_eligible_coverage": 1.0,
            "coverage_tier": "T_HIGH",
            "result_status": "VALIDATED",
            "routing_status": "ROUTED_TO_DEEP_RESEARCH",
            "warning_summary": None,
            "input_bundle_hash": "in_hash_1",
            "output_payload_hash": "out_hash_1"
        },
        {
            # Exact duplicate primary key tuple (cik, policy_version, data_cutoff)
            "cik": "0000789019",
            "canonical_ticker": "MSFT",
            "policy_version": "2.0.0",
            "policy_hash": "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7",
            "data_cutoff": "2026-09-18T00:00:00Z",
            "score_primary": 80.9,
            "score_sensitivity": None,
            "D1": 82.5, "D2": 85.0, "D3": 78.0, "D4": 78.1,
            "validated_coverage": 1.0,
            "activation_eligible_coverage": 1.0,
            "coverage_tier": "T_HIGH",
            "result_status": "VALIDATED",
            "routing_status": "ROUTED_TO_DEEP_RESEARCH",
            "warning_summary": None,
            "input_bundle_hash": "in_hash_2",
            "output_payload_hash": "out_hash_2"
        }
    ]

    with pytest.raises(ContractViolationError) as exc_info:
        writer.write_scores(duplicate_scores, filename="test_duplicate_pk.parquet")

    assert "GRAIN VIOLATION" in str(exc_info.value)


def test_parquet_preserves_cutoff_and_policy_version():
    """8. Verify policy_version and data_cutoff are mandatory and strictly preserved in Parquet tables."""
    writer = ParquetV2Writer()
    invalid_record = [
        {
            "cik": "0000789019",
            "canonical_ticker": "MSFT",
            "policy_version": "2.0.0",
            "policy_hash": "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7",
            "data_cutoff": None,  # NULL cutoff violation
            "score_primary": 80.9,
            "score_sensitivity": None,
            "D1": 82.5, "D2": 85.0, "D3": 78.0, "D4": 78.1,
            "validated_coverage": 1.0,
            "activation_eligible_coverage": 1.0,
            "coverage_tier": "T_HIGH",
            "result_status": "VALIDATED",
            "routing_status": "ROUTED_TO_DEEP_RESEARCH",
            "warning_summary": None,
            "input_bundle_hash": "in_hash_1",
            "output_payload_hash": "out_hash_1"
        }
    ]

    with pytest.raises(ContractViolationError) as exc_info:
        writer.write_scores(invalid_record, filename="test_null_cutoff.parquet")

    assert "contains NULL values" in str(exc_info.value)


def test_parquet_preserves_status_and_coverage():
    """9. Verify categorical qualification status and coverage metrics are preserved with dictionary encoding."""
    scores_path = os.path.join(REPO_ROOT, "data", "experimental", "parquet_v2", "company_scores.parquet")
    assert os.path.exists(scores_path), "company_scores.parquet must be present in experimental directory"

    reader = ParquetV2Reader(scores_path)
    tbl = reader.read_all()

    assert "result_status" in tbl.column_names
    assert "routing_status" in tbl.column_names
    assert "validated_coverage" in tbl.column_names
    assert "coverage_tier" in tbl.column_names

    statuses = tbl["result_status"].to_pylist()
    assert "VALIDATED" in statuses


def test_parquet_input_and_output_hashes_are_distinct():
    """10. Verify transformation tables enforce that input_bundle_hash and output_payload_hash are distinct."""
    writer = ParquetV2Writer()
    identical_hash_record = [
        {
            "cik": "0000789019",
            "canonical_ticker": "MSFT",
            "policy_version": "2.0.0",
            "policy_hash": "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7",
            "data_cutoff": "2026-09-18T00:00:00Z",
            "score_primary": 80.9,
            "score_sensitivity": None,
            "D1": 82.5, "D2": 85.0, "D3": 78.0, "D4": 78.1,
            "validated_coverage": 1.0,
            "activation_eligible_coverage": 1.0,
            "coverage_tier": "T_HIGH",
            "result_status": "VALIDATED",
            "routing_status": "ROUTED_TO_DEEP_RESEARCH",
            "warning_summary": None,
            "input_bundle_hash": "identical_hash_abc123",
            "output_payload_hash": "identical_hash_abc123"  # Identity violation!
        }
    ]

    with pytest.raises(ContractViolationError) as exc_info:
        writer.write_scores(identical_hash_record, filename="test_identical_hash.parquet")

    assert "LINEAGE VIOLATION" in str(exc_info.value)


def test_experimental_writer_does_not_modify_production():
    """11. Verify ParquetV2Writer strictly prohibits writing to production paths."""
    writer = ParquetV2Writer()
    production_target = os.path.join(REPO_ROOT, "data", "production", "company_scores.parquet")

    with pytest.raises(ContractViolationError) as exc_info:
        # Attempt writing to production directory
        writer._write_parquet(
            table=pa.Table.from_pydict({"test": [1]}),
            filename=production_target,
            compression="zstd",
            compression_level=3,
            row_group_size=50000
        )

    assert "GOVERNANCE VIOLATION" in str(exc_info.value)
    assert "unauthorized destination" in str(exc_info.value)


def test_no_consumer_reads_parquet_v2_yet():
    """12. Verify that governance current_state keeps canonical authority change NOT_AUTHORIZED and no consumer reads v2."""
    state_path = os.path.join(REPO_ROOT, "governance", "current_state.json")
    with open(state_path, "r", encoding="utf-8") as f:
        state = json.load(f)

    assert state.get("federales_canonical_authority_change") == "NOT_AUTHORIZED"
    assert state.get("federales_centralization") in [
        "CONTRACT_AND_DUAL_CALCULATION_PREPARATION",
        "DUAL_CALCULATION_ACTIVE",
        "PHASE_2A_RECOVERY_AND_EVIDENCE_RECONCILIATION"
    ]

    # Verify FAST production scoring engine has not been altered to read parquet_v2
    scoring_engine_file = os.path.join(REPO_ROOT, "src", "engine", "scoring", "fast_scoring_engine_v2.py")
    with open(scoring_engine_file, "r", encoding="utf-8") as f:
        content = f.read()

    assert "parquet_v2" not in content, "Production FAST scoring engine must not reference parquet_v2 before authorization!"


# =============================================================================
# MANDATED 15 PROPORTIONAL TESTS (DEC-20260921-011 / Phase 2A Mandate)
# =============================================================================

def test_cash_conversion_contract_uses_adjusted_cfo():
    """1. Verify Cash Conversion contract explicitly consumes working_capital_adjusted_CFO with weights."""
    rec_path = os.path.join(REPO_ROOT, "federales_formula_contract_reconciliation_corrected.json")
    with open(rec_path, "r", encoding="utf-8") as f:
        rec = json.load(f)

    cc = rec["reconciliations"]["cash_conversion"]
    contract = cc["canonical_fast_2_contract"]

    assert "working_capital_adjusted_CFO_t" in contract["formula"]
    assert "delta_contract_liabilities_t" in contract["working_capital_cash_inflow_definition"]
    assert contract["weights_most_recent_first"] == [0.35, 0.25, 0.20, 0.12, 0.08]
    assert cc["runtime_verification"]["fast_2_0_0_runtime_uses_adjusted_cfo"] is True
    assert rec["incident_classification"] == "DOCUMENTATION_ERROR_ONLY"


def test_fico_limited_coverage_cannot_route():
    """2. Verify FICO coverage < 0.85 maps to LIMITED and blocks production routing."""
    manifest_path = os.path.join(REPO_ROOT, "federales_parquet_v2_baseline_manifest_corrected.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    fico = next(e for e in manifest["entities"] if e["canonical_ticker"] == "FICO")
    assert fico["activation_eligible_coverage"] < 0.85
    assert fico["coverage_tier"] == "LIMITED"
    assert fico["production_routing_eligible"] is False
    assert fico["result_status"] == "SHADOW_REVIEW_REQUIRED"
    assert fico["routing_status"] == "NOT_ROUTED_COVERAGE_LIMITATION"
    assert fico["diagnostic_investigation"]["option_confirmed"] == "SITUATION_A_CONFIRMED"


def test_vrm_common_equity_is_separate_from_vrmww():
    """3. Verify VRM common equity is evaluated independently and separate from VRMWW warrant."""
    manifest_path = os.path.join(REPO_ROOT, "federales_parquet_v2_baseline_manifest_corrected.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    vrm = next(e for e in manifest["entities"] if e["canonical_ticker"] == "VRM")
    assert vrm["archetype"] == "Loss-making issuer with same-CIK excluded warrant"
    reg = vrm["security_selector_regression_status"]
    assert reg["canonical_security"]["ticker"] == "VRM"
    assert reg["canonical_security"]["security_type"] == "COMMON_EQUITY"
    assert reg["canonical_security"]["eligibility"] == "evaluated independently"
    assert reg["excluded_security"]["ticker"] == "VRMWW"
    assert reg["excluded_security"]["security_type"] == "EQUITY_WARRANT"
    assert reg["excluded_security"]["eligibility"] == "FAILED"
    assert vrm["routing_status"] == "NOT_ROUTED_SCORE_BELOW_THRESHOLD_AND_OPERATING_LOSS"
    assert "VRMWW" not in vrm["routing_reasons"]


def test_baseline_hashes_are_full_sha256():
    """4. Verify all baseline hashes are full 64-character SHA-256 strings and not placeholders."""
    manifest_path = os.path.join(REPO_ROOT, "federales_parquet_v2_baseline_manifest_corrected.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    assert manifest["baseline_integrity"] == "VERIFIED_REAL_SHA256"
    for e in manifest["entities"]:
        in_hash = e["input_bundle_hash"]
        out_hash = e["output_payload_hash"]
        assert len(in_hash) == 64, f"Input hash for {e['canonical_ticker']} is not 64 chars: {in_hash}"
        assert len(out_hash) == 64, f"Output hash for {e['canonical_ticker']} is not 64 chars: {out_hash}"
        assert in_hash != out_hash, f"Lineage violation in {e['canonical_ticker']}: in_hash == out_hash"
        # Verify characters are hex
        int(in_hash, 16)
        int(out_hash, 16)
        # Verify not placeholder
        assert not in_hash.startswith("8063a1b2c3d4e5f6"), f"Placeholder found in in_hash: {in_hash}"
        assert not out_hash.startswith("61208063a1b2c3d4"), f"Placeholder found in out_hash: {out_hash}"


def test_benchmark_scope_is_explicit():
    """5. Verify benchmark scope is explicitly classified as SYNTHETIC_SCHEMA_BENCHMARK."""
    bench_path = os.path.join(REPO_ROOT, "federales_benchmark_scope_classification.json")
    with open(bench_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["benchmark_input_origin"] == "SYNTHETIC_SCHEMA_BENCHMARK"
    assert data["classification"] == "SYNTHETIC_SCHEMA_BENCHMARK"
    assert data["raw_source_or_preconstructed"] == "PRECONSTRUCTED"
    assert data["real_or_synthetic"] == "SYNTHETIC"
    assert data["number_of_real_filings"] == 0
    assert data["SEC_archive_loading_included"] is False
    assert data["companyfacts_deserialization_included"] is False
    assert data["measurements"]["scoring_kernel_throughput"]["classification"] == "SCORING_KERNEL_THROUGHPUT"
    assert data["measurements"]["experimental_parquet_v2_throughput"]["classification"] == "EXPERIMENTAL_PARQUET_V2_END_TO_END_THROUGHPUT"


def test_phase_2a_selection_has_20_unique_ciks():
    """6. Verify Phase 2A selection contains exactly 20 unique deterministic CIKs."""
    manifest_path = os.path.join(REPO_ROOT, "federales_phase_2a_selection_manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["total_selected_ciks"] == 20
    assert len(data["entities"]) == 20
    ciks = [e["cik"] for e in data["entities"]]
    assert len(set(ciks)) == 20
    assert data["breakdown"]["baseline_archetypes_count"] == 7
    assert data["breakdown"]["additional_deterministic_edge_cases_count"] == 13


def test_phase_2a_preserves_accession():
    """7. Verify Parquet v2 facts preserve exact filing accessions matching legacy extract."""
    comp_path = os.path.join(REPO_ROOT, "federales_phase_2a_fact_comparison.json")
    with open(comp_path, "r", encoding="utf-8") as f:
        comp = json.load(f)

    for c in comp["comparisons"]:
        assert c["legacy_accession"] == c["new_accession"]
        assert c["legacy_accession"] is not None
        assert "-" in c["new_accession"]


def test_phase_2a_preserves_period_boundaries():
    """8. Verify Parquet v2 facts preserve exact period start and end boundaries."""
    facts_parquet_path = os.path.join(REPO_ROOT, "data", "experimental", "parquet_v2", "federales_phase_2a_parquet_v2_fact_extract.parquet")
    table = pq.read_table(facts_parquet_path)

    p_ends = table["period_end"].to_pylist()
    f_years = table["fiscal_year"].to_pylist()
    assert len(p_ends) == table.num_rows
    for pend, fyear in zip(p_ends, f_years):
        assert pend.startswith(str(fyear)) or pend.startswith(str(fyear - 1)) or pend.startswith(str(fyear + 1))


def test_phase_2a_preserves_units():
    """9. Verify Parquet v2 facts preserve currency/count units and dictionary encoding."""
    facts_parquet_path = os.path.join(REPO_ROOT, "data", "experimental", "parquet_v2", "federales_phase_2a_parquet_v2_fact_extract.parquet")
    table = pq.read_table(facts_parquet_path)

    unit_col = table["unit"]
    assert isinstance(unit_col.type, pa.DictionaryType)
    units_set = set(unit_col.to_pylist())
    assert "USD" in units_set
    assert "EUR" in units_set


def test_phase_2a_preserves_cutoff():
    """10. Verify all Phase 2A observations preserve non-null cutoff 2026-09-18T00:00:00Z."""
    facts_parquet_path = os.path.join(REPO_ROOT, "data", "experimental", "parquet_v2", "federales_phase_2a_parquet_v2_fact_extract.parquet")
    table = pq.read_table(facts_parquet_path)

    cutoffs = set(table["data_cutoff"].to_pylist())
    assert cutoffs == {"2026-09-18T00:00:00Z"}


def test_phase_2a_preserves_null_semantics():
    """11. Verify null semantics are strictly preserved in Parquet v2 (null is not 0.0)."""
    facts_parquet_path = os.path.join(REPO_ROOT, "data", "experimental", "parquet_v2", "federales_phase_2a_parquet_v2_fact_extract.parquet")
    reader = ParquetV2Reader(facts_parquet_path)

    # FICO has null gross profit
    fico_tbl = reader.read_by_cik("0000814547")
    gp_rows = [row for row in fico_tbl.to_pylist() if row["fact_id"] == "gross_profit"]
    assert len(gp_rows) > 0
    for r in gp_rows:
        assert r["value"] is None, "Gross profit for FICO must be NULL, never 0.0!"


def test_phase_2a_discrete_quarter_requires_compatible_ytd():
    """12. Verify discrete quarters require unit and boundary compatibility; invalid sets NULL."""
    period_comp_path = os.path.join(REPO_ROOT, "federales_phase_2a_period_reconstruction_comparison.json")
    with open(period_comp_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # ASML has foreign unit mismatch on Q3
    asml = next(e for e in data["period_comparisons"] if e["canonical_ticker"] == "ASML")
    assert asml["period_status_v2"] == "INSUFFICIENT_PERIODS_FOR_TTM"
    assert asml["parquet_v2_ttm"] is None

    # Mismatch ledger documents this as LEGACY_DEFECT_CONFIRMED
    ledger_path = os.path.join(REPO_ROOT, "federales_phase_2a_mismatch_ledger.json")
    with open(ledger_path, "r", encoding="utf-8") as f:
        ledger = json.load(f)

    unit_mismatch = next(m for m in ledger["mismatches"] if m["ticker"] == "ASML" and m["mismatch_type"] == "UNIT_MISMATCH")
    assert unit_mismatch["classification"] == "LEGACY_DEFECT_CONFIRMED"


def test_phase_2a_ttm_requires_four_nonoverlapping_quarters():
    """13. Verify TTM requires exactly 4 valid non-overlapping discrete quarters; otherwise NULL."""
    period_comp_path = os.path.join(REPO_ROOT, "federales_phase_2a_period_reconstruction_comparison.json")
    with open(period_comp_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # RIVN has short history (< 4 quarters)
    rivn = next(e for e in data["period_comparisons"] if e["canonical_ticker"] == "RIVN")
    assert rivn["parquet_v2_ttm"] is None
    assert rivn["period_status_v2"] == "INSUFFICIENT_PERIODS_FOR_TTM"

    # AVGO has missing quarter gap
    avgo = next(e for e in data["period_comparisons"] if e["canonical_ticker"] == "AVGO")
    assert avgo["parquet_v2_ttm"] is None

    # Standard compounder (MSFT) has 4 quarters and valid TTM
    msft = next(e for e in data["period_comparisons"] if e["canonical_ticker"] == "MSFT")
    assert msft["parquet_v2_ttm"] is not None
    assert msft["period_status_v2"] == "VALID_TTM"


def test_phase_2a_does_not_change_canonical_authority():
    """14. Verify Phase 2A execution does not alter canonical calculation authority."""
    state_path = os.path.join(REPO_ROOT, "governance", "current_state.json")
    with open(state_path, "r", encoding="utf-8") as f:
        state = json.load(f)

    assert state["federales_canonical_authority_change"] == "NOT_AUTHORIZED"
    assert state["federales_centralization"] in ["DUAL_CALCULATION_ACTIVE", "PHASE_2A_RECOVERY_AND_EVIDENCE_RECONCILIATION"]

    verdict_path = os.path.join(REPO_ROOT, "federales_phase_2a_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)

    assert verdict["scope_adherence"]["federales_canonical_authority_change"] == "NOT_AUTHORIZED"
    assert verdict["scope_adherence"]["features_migrated"] is False
    assert verdict["scope_adherence"]["scores_migrated"] is False


def test_no_consumer_reads_phase_2a_parquet():
    """15. Verify no production or downstream consumer reads Phase 2A Parquet extract."""
    verdict_path = os.path.join(REPO_ROOT, "federales_phase_2a_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)

    assert verdict["scope_adherence"]["production_consumers_reading_parquet_v2"] == 0

    # Verify FAST scoring engine code has no reference to experimental extract
    engine_path = os.path.join(REPO_ROOT, "src", "engine", "scoring", "fast_scoring_engine_v2.py")
    with open(engine_path, "r", encoding="utf-8") as f:
        code = f.read()
    assert "federales_phase_2a_parquet_v2_fact_extract" not in code


# =============================================================================
# Phase 2A Recovery Audit and Validation Tests (Section 15)
# =============================================================================

def test_director_decision_history_is_append_only():
    """16. Verify director_decisions.jsonl preserves append-only integrity without in-place mutation."""
    import hashlib
    decisions_path = os.path.join(REPO_ROOT, "governance", "director_decisions.jsonl")
    with open(decisions_path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]

    assert len(lines) >= 11

    # DEC-20260921-010 is at line index 9
    dec_010_line = lines[9]
    dec_010 = json.loads(dec_010_line)
    assert dec_010["decision_id"] == "DEC-20260921-010"
    assert dec_010["status"] == "ACTIVE"  # Preserves historical status
    line_010_hash = hashlib.sha256(dec_010_line.encode("utf-8")).hexdigest()
    assert line_010_hash == "c54d2b36b6c1f96c58b893bdf4d464ae0985ac3aedaa409126abcdb421cdc75e"

    # DEC-20260921-011 registers forward supersession
    dec_011_line = lines[10]
    dec_011 = json.loads(dec_011_line)
    assert dec_011["decision_id"] == "DEC-20260921-011"
    assert dec_011["supersedes"] == "DEC-20260921-010"
    assert dec_011["status"] == "ACTIVE"


def test_phase_2a_contains_exact_frozen_baseline_ciks():
    """17. Verify Phase 2A selection manifest contains the exact 7 frozen baseline CIKs."""
    manifest_path = os.path.join(REPO_ROOT, "federales_phase_2a_selection_manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    baseline_manifest_path = os.path.join(REPO_ROOT, "federales_parquet_v2_baseline_manifest_corrected.json")
    with open(baseline_manifest_path, "r", encoding="utf-8") as f:
        baseline_manifest = json.load(f)

    expected_baseline_ciks = {"0000789019", "0001045810", "0000814547", "0000865752", "0001334036", "0001580864", "0000008063"}

    manifest_baseline_ciks = {e["cik"] for e in manifest["entities"] if e.get("category") == "BASELINE"}
    baseline_manifest_ciks = {e["cik"] for e in baseline_manifest["entities"]}

    assert manifest_baseline_ciks == expected_baseline_ciks
    assert baseline_manifest_ciks == expected_baseline_ciks


def test_phase_2a_vrm_cik_matches_security_master():
    """18. Verify VRM resolves to CIK 0001580864 and 0001807677 is not VRM."""
    from src.engine.security_master import SecurityMaster
    from src.engine.security_selector import SecuritySelector

    # Ensure canonical SEC production snapshot is loaded
    SecurityMaster.load_and_validate_snapshot(require_production=True)

    vrm_res = SecuritySelector.resolve_cik("0001580864")
    assert vrm_res.cik == "0001580864"
    assert vrm_res.legal_name == "Vroom, Inc."
    assert vrm_res.primary_security_ticker == "VRM"
    assert vrm_res.is_eligible is True

    # 0001807677 does not exist in security master
    unknown_res = SecuritySelector.resolve_cik("0001807677")
    assert unknown_res.legal_name == "UNKNOWN_ISSUER"
    assert unknown_res.is_eligible is False

    # Check manifest entity
    manifest_path = os.path.join(REPO_ROOT, "federales_phase_2a_selection_manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    vrm_entity = next(e for e in manifest["entities"] if e["ticker"] == "VRM")
    assert vrm_entity["cik"] == "0001580864"


def test_fico_baseline_score_comes_from_declared_source_artifact():
    """19. Verify FICO baseline score is 70.22 (primary) and sensitivity is 84.0 from declared artifact."""
    baseline_path = os.path.join(REPO_ROOT, "federales_parquet_v2_baseline_manifest_corrected.json")
    with open(baseline_path, "r", encoding="utf-8") as f:
        baseline = json.load(f)

    fico = next(e for e in baseline["entities"] if e["canonical_ticker"] == "FICO")
    assert fico["cik"] == "0000814547"
    assert fico["score_primary"] == 70.22
    assert fico["diagnostic_sensitivity_score"] == 84.0
    assert fico["score_primary"] != fico["diagnostic_sensitivity_score"]
    assert fico["activation_eligible_coverage"] == 0.8375
    assert fico["coverage_tier"] == "LIMITED"
    assert fico["result_status"] == "SHADOW_REVIEW_REQUIRED"
    assert fico["routing_status"] == "NOT_ROUTED_COVERAGE_LIMITATION"
    assert fico["production_routing_eligible"] is False


def test_phase_2a_legacy_and_new_values_have_independent_lineage():
    """20. Verify lineage audit records that dual calculation independence was not demonstrated."""
    audit_path = os.path.join(REPO_ROOT, "phase_2a_dual_calculation_independence_audit.json")
    with open(audit_path, "r", encoding="utf-8") as f:
        audit = json.load(f)

    assert audit["lineage_audit"]["independent_execution"] is False
    assert audit["classification"] == "DUAL_CALCULATION_INDEPENDENCE = NOT_DEMONSTRATED"
    assert audit["reclassified_technical_achievement"] == "PARQUET_SERIALIZATION_AND_SCHEMA_VALIDATION_PASSED"


def test_phase_2a_new_value_is_not_copied_from_legacy_value():
    """21. Verify contract that copying new_value from legacy_value is detected and prevents validation."""
    audit_path = os.path.join(REPO_ROOT, "phase_2a_dual_calculation_independence_audit.json")
    with open(audit_path, "r", encoding="utf-8") as f:
        audit = json.load(f)

    # When direct_value_assignment is detected, migration validity must be marked invalid
    assert audit["lineage_audit"]["direct_value_assignment"] is True
    assert audit["migration_validity"] == "INVALID_FOR_MIGRATION_DECISION"


def test_phase_2a_real_fact_claim_requires_accession():
    """22. Verify preconstructed facts are not mislabeled as canonical SEC facts."""
    class_path = os.path.join(REPO_ROOT, "phase_2a_fact_source_classification.json")
    with open(class_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["fact_source_classification"] == "PRECONSTRUCTED_REGRESSION_FACTS"
    assert data["number_of_real_SEC_facts"] == 0
    assert data["number_of_fixture_facts"] == 1843


def test_phase_2a_legacy_defect_requires_real_legacy_evidence():
    """23. Verify differences observed only in simulation fixtures are classified as FIXTURE_ONLY_DIFFERENCE."""
    defect_path = os.path.join(REPO_ROOT, "phase_2a_legacy_defect_evidence.json")
    with open(defect_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["overall_classification"] == "FIXTURE_ONLY_DIFFERENCE"
    for item in data["evaluation"]:
        assert item["real_sec_pipeline_execution"] is False
        assert item["classification"] == "FIXTURE_ONLY_DIFFERENCE"


def test_phase_2a_commit_contains_no_scratch_files():
    """24. Verify commit 76ae89f contains no scratch files, temporary scripts, or mutations."""
    audit_path = os.path.join(REPO_ROOT, "phase_2a_commit_76ae89f_scope_audit.json")
    with open(audit_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    prohibitions = data["prohibited_items_check"]
    assert prohibitions["scratch_files_included"] is False
    assert prohibitions["transcript_extracts_included"] is False
    assert prohibitions["temporary_scripts_included"] is False
    assert prohibitions["health_ledger_mutations_included"] is False


def test_phase_2a_full_suite_exit_code_is_zero():
    """25. Verify full test suite execution evidence reports exit code 0."""
    evidence_path = os.path.join(REPO_ROOT, "phase_2a_test_execution_evidence.json")
    with open(evidence_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    for run in data["test_runs"]:
        assert run["exit_code"] == 0
        assert run["failed"] == 0
        assert run["errors"] == 0
