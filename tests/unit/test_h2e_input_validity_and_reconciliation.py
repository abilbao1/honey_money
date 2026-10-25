# -*- coding: utf-8 -*-
"""Unit and contractual tests for WP-H2E: Input Validity Pre-Gates and Population Reconciliation Invariant.

Verifies:
1. test_stage1_enrichment_status_field_and_parquet_schema:
   EnrichedCandidate populates stage1_enrichment_status = "SUCCESS" / "FAILED",
   and CandidateLoader.save_enriched_candidates persists without pa.null() columns.
2. test_input_validity_pre_gate_blocks_failed_and_degraded_before_gates:
   PreliminaryParquetToFastInputAdapter evaluates Stage 1 input validity BEFORE
   FastGatePrecedenceResolver, EntityIdentityGate, and FastScoringEngineV2.
3. test_cli_produces_null_score_not_routed_and_exact_population_reconciliation_invariant:
   run_company_score_from_parquet on mixed synthetic Parquet enforces exact 6-bucket invariant,
   HEI-A receives BLOCKED_INPUT_FAILED, score_primary = null, production_route = "NOT_ROUTED".
4. test_fast_results_reporter_compatibility_with_blocked_input_failed:
   FastResultContractValidator and FastResultsMarkdownRenderer succeed with 0 errors,
   rendering "BLOCKED_INPUT_FAILED" and "No calculado" without modifying src/reporting/.
5. test_real_mid_large_50_reconciliation_and_zero_company_specific_rules:
   governance/h2_closure_reconciliation_evidence.json exists with 0 unexplained changes,
   and AST scan confirms zero company-specific ticker/CIK conditionals in src/ and scripts/.
"""

import ast
import json
import os
import sys
import tempfile
from unittest.mock import patch, MagicMock

import pytest
import pyarrow as pa
import pyarrow.parquet as pq

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.stage1.enrichment import EnrichedCandidate, enrich_candidate
from src.stage1.candidate_loader import (
    CandidateLoader,
    ENRICHED_CANDIDATE_SCHEMA,
)
from src.engine.scoring.preliminary_parquet_adapter import PreliminaryParquetToFastInputAdapter
from src.engine.identity_gate import EntityIdentityGate
from src.engine.scoring.fast_gate_precedence import FastGatePrecedenceResolver
from src.engine.scoring.fast_scoring_engine_v2 import FastScoringEngineV2
from scripts.run_company_score_from_parquet import run_company_score_from_parquet
from src.reporting.fast_result_contract_validator import FastResultContractValidator
from src.reporting.fast_results_markdown_renderer import FastResultsMarkdownRenderer


def test_stage1_enrichment_status_field_and_parquet_schema():
    """Test 1: EnrichedCandidate populates stage1_enrichment_status and saves to Parquet without pa.null()."""
    # 1. EnrichedCandidate dataclass default
    cand_default = EnrichedCandidate(
        ticker="TEST",
        company_name="Test Company",
        cik="0001234567",
        is_valid_for_analysis=True,
    )
    assert hasattr(cand_default, "stage1_enrichment_status")
    assert cand_default.stage1_enrichment_status == "SUCCESS"

    # 2. Simulated enrich_candidate execution: valid vs failed
    cand_valid = EnrichedCandidate(
        ticker="VALD",
        company_name="Valid Inc",
        cik="0001000001",
        quantitative_baseline={"metadata": {}},
        validation_error_count=0,
    )
    cand_valid.is_valid_for_analysis = (cand_valid.validation_error_count == 0)
    cand_valid.stage1_enrichment_status = "SUCCESS" if cand_valid.is_valid_for_analysis else "FAILED"
    if isinstance(cand_valid.quantitative_baseline, dict) and "metadata" in cand_valid.quantitative_baseline:
        cand_valid.quantitative_baseline["metadata"]["stage1_enrichment_status"] = cand_valid.stage1_enrichment_status

    assert cand_valid.stage1_enrichment_status == "SUCCESS"
    assert cand_valid.quantitative_baseline["metadata"]["stage1_enrichment_status"] == "SUCCESS"

    cand_failed = EnrichedCandidate(
        ticker="FAIL",
        company_name="Failed Inc",
        cik="0001000002",
        quantitative_baseline={"metadata": {}},
        validation_error_count=1,
    )
    cand_failed.is_valid_for_analysis = (cand_failed.validation_error_count == 0)
    cand_failed.stage1_enrichment_status = "SUCCESS" if cand_failed.is_valid_for_analysis else "FAILED"
    if isinstance(cand_failed.quantitative_baseline, dict) and "metadata" in cand_failed.quantitative_baseline:
        cand_failed.quantitative_baseline["metadata"]["stage1_enrichment_status"] = cand_failed.stage1_enrichment_status

    assert cand_failed.stage1_enrichment_status == "FAILED"
    assert cand_failed.quantitative_baseline["metadata"]["stage1_enrichment_status"] == "FAILED"

    # 3. ENRICHED_CANDIDATE_SCHEMA field check
    schema_fields = {f.name: f.type for f in ENRICHED_CANDIDATE_SCHEMA}
    assert "stage1_enrichment_status" in schema_fields
    assert schema_fields["stage1_enrichment_status"] == pa.string()
    assert not any(pa.types.is_null(f.type) for f in ENRICHED_CANDIDATE_SCHEMA)

    # 4. Save and reload via CandidateLoader
    with tempfile.TemporaryDirectory() as tmp_dir:
        loader = CandidateLoader()
        loader.output_dir = tmp_dir

        loader.save_enriched_candidates([cand_valid, cand_failed], strategy="test_h2e")
        saved_file = os.path.join(tmp_dir, "candidates_enriched_test_h2e.parquet")
        assert os.path.exists(saved_file)

        tbl = pq.read_table(saved_file)
        assert "stage1_enrichment_status" in tbl.column_names
        assert tbl.schema.field("stage1_enrichment_status").type == pa.string()

        rows = tbl.to_pylist()
        assert len(rows) == 2
        assert rows[0]["stage1_enrichment_status"] == "SUCCESS"
        assert rows[0]["enrichment_status"] == "VALID"
        assert rows[1]["stage1_enrichment_status"] == "FAILED"
        assert rows[1]["enrichment_status"] == "FAILED"


def test_input_validity_pre_gate_blocks_failed_and_degraded_before_gates():
    """Test 2: Stage 1 Input Validity Pre-Gate blocks FAILED and DEGRADED BEFORE downstream gates."""
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-04")

    # A. Row with explicit stage1_enrichment_status = "FAILED"
    row_failed = {
        "cik": "0000046619",
        "ticker": "HEI-A",
        "stage1_enrichment_status": "FAILED",
        "is_valid_for_analysis": False,
        "market_cap_reconciliation_status": "INSUFFICIENT_MULTI_CLASS_DATA",
    }
    with patch.object(FastGatePrecedenceResolver, "resolve") as mock_resolve, \
         patch.object(EntityIdentityGate, "validate_entity") as mock_identity, \
         patch.object(FastScoringEngineV2, "evaluate_company_score_v2") as mock_engine:

        ent_in, meta = adapter.adapt_candidate(row_failed)
        assert ent_in is None
        assert meta["result_status"] == "BLOCKED_INPUT_FAILED"
        assert meta["population_bucket"] == "INPUT_FAILED"
        assert meta["final_status_authority"] == "Stage1InputValidityPreGate"
        assert meta["profile_applicability_status"] is None
        assert meta["distress_status"] is None
        assert "STAGE1_INVALID_FOR_ANALYSIS" in meta["blocking_reason"] or "STAGE1_ENRICHMENT_FAILED" in meta["blocking_reason"]

        mock_resolve.assert_not_called()
        mock_identity.assert_not_called()
        mock_engine.assert_not_called()

    # B. Row with stage1_enrichment_status = "DEGRADED"
    row_degraded = {
        "cik": "0001045810",
        "ticker": "NVDA",
        "stage1_enrichment_status": "DEGRADED",
        "is_valid_for_analysis": True,
    }
    with patch.object(FastGatePrecedenceResolver, "resolve") as mock_resolve, \
         patch.object(EntityIdentityGate, "validate_entity") as mock_identity:

        ent_in, meta = adapter.adapt_candidate(row_degraded)
        assert ent_in is None
        assert meta["result_status"] == "BLOCKED_INPUT_FAILED"
        assert meta["population_bucket"] == "INPUT_FAILED"
        assert meta["blocking_reason"] == "STAGE1_ENRICHMENT_DEGRADED_UNCONTRACTED"
        mock_resolve.assert_not_called()
        mock_identity.assert_not_called()

    # C. Row with is_valid_for_analysis = False
    row_invalid = {
        "cik": "0001045810",
        "ticker": "NVDA",
        "is_valid_for_analysis": False,
        "enrichment_status": "FAILED",
    }
    with patch.object(FastGatePrecedenceResolver, "resolve") as mock_resolve:
        ent_in, meta = adapter.adapt_candidate(row_invalid)
        assert ent_in is None
        assert meta["result_status"] == "BLOCKED_INPUT_FAILED"
        assert meta["population_bucket"] == "INPUT_FAILED"
        mock_resolve.assert_not_called()


def test_cli_produces_null_score_not_routed_and_exact_population_reconciliation_invariant():
    """Test 3: CLI enforces exact 6-bucket population reconciliation and null score / NOT_ROUTED for HEI-A."""
    synthetic_data = {
        "cik": ["0001045810", "0000046619", "0001234567", "0001979484"],
        "ticker": ["NVDA", "HEI-A", "REIT", "ABVEF"],
        "company_name": ["NVIDIA CORP", "HEICO CORP", "REAL ESTATE CORP", "Above Food Ingredients Inc."],
        "market_cap": [3000000000000.0, 12000000000.0, 5000000000.0, 5000000000.0],
        "current_price": [120.0, 220.0, 50.0, 10.0],
        "sic": ["3674", "3724", "6798", "2000"],
        "stage1_enrichment_status": ["SUCCESS", "FAILED", "SUCCESS", "SUCCESS"],
        "is_valid_for_analysis": [True, False, True, True],
        "market_cap_reconciliation_status": [
            "RECONCILED_SINGLE_CLASS",
            "INSUFFICIENT_MULTI_CLASS_DATA",
            "RECONCILED_SINGLE_CLASS",
            "RECONCILED_SINGLE_CLASS",
        ],
    }
    table = pa.Table.from_pydict(synthetic_data)

    with tempfile.TemporaryDirectory() as tmp_dir:
        input_parquet = os.path.join(tmp_dir, "synthetic_input.parquet")
        pq.write_table(table, input_parquet)

        out_dir = os.path.join(tmp_dir, "run_h2e_output")
        manifest_path = os.path.join(FEDERALES_DIR, "data", "seals", "fast_v2_production_policy_manifest.json")
        policy_path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")

        exit_code = run_company_score_from_parquet(
            parquet_path=input_parquet,
            data_cutoff="2026-09-04",
            output_dir=out_dir,
            policy_manifest_path=manifest_path,
            policy_file_path=policy_path,
            dry_run=False,
        )
        assert exit_code == 0

        # Read Parquet output
        pq_out_file = os.path.join(out_dir, "company_scores.parquet")
        assert os.path.exists(pq_out_file)
        tbl_out = pq.read_table(pq_out_file)
        assert "population_bucket" in tbl_out.column_names

        records_by_ticker = {r["canonical_ticker"]: r for r in tbl_out.to_pylist()}

        # Verify HEI-A strict contract
        heia = records_by_ticker["HEI-A"]
        assert heia["result_status"] == "BLOCKED_INPUT_FAILED"
        assert heia["population_bucket"] == "INPUT_FAILED"
        assert heia["score_primary"] is None
        assert heia["production_route"] == "NOT_ROUTED"
        assert heia["routing_status"] == "NOT_ROUTED"
        assert "STAGE1_INVALID_FOR_ANALYSIS" in heia["blocking_reason"]

        # Verify NVDA scored
        nvda = records_by_ticker["NVDA"]
        assert nvda["result_status"] == "SCORED"
        assert nvda["population_bucket"] == "SCORED"
        assert nvda["score_primary"] is not None

        # Verify REIT out of scope
        reit = records_by_ticker["REIT"]
        assert str(reit["result_status"]).startswith("OUT_OF_SCOPE")
        assert reit["population_bucket"] == "OUT_OF_SCOPE"
        assert reit["score_primary"] is None

        # Verify ABVEF gate blocked
        abvef = records_by_ticker["ABVEF"]
        assert abvef["result_status"] == "BLOCKED_INSUFFICIENT_INPUTS"
        assert abvef["population_bucket"] == "GATE_BLOCKED"
        assert abvef["score_primary"] is None

        # Verify population reconciliation JSON
        recon_path = os.path.join(out_dir, "screen_and_score_population_reconciliation.json")
        with open(recon_path, "r", encoding="utf-8") as f:
            recon_data = json.load(f)

        counts = recon_data["counts"]
        assert counts["selected_count"] == 4
        assert counts["scored_count"] == 1
        assert counts["gate_blocked_count"] == 1
        assert counts["out_of_scope_count"] == 1
        assert counts["input_failed_count"] == 1
        assert counts["system_failed_count"] == 0
        assert counts["unscored_eligible_count"] == 0
        assert counts["blocked_count"] == 3
        assert counts["failed_count"] == 0

        # Exact invariant formula check
        assert counts["selected_count"] == (
            counts["scored_count"]
            + counts["gate_blocked_count"]
            + counts["out_of_scope_count"]
            + counts["input_failed_count"]
            + counts["system_failed_count"]
            + counts["unscored_eligible_count"]
        )
        assert recon_data["completion_invariant_passed"] is True
        assert recon_data["reconciliation_formula"] == "selected_count == scored_count + gate_blocked_count + out_of_scope_count + input_failed_count + system_failed_count + unscored_eligible_count"


def test_fast_results_reporter_compatibility_with_blocked_input_failed():
    """Test 4: FastResultContractValidator and FastResultsMarkdownRenderer compatibility with BLOCKED_INPUT_FAILED."""
    synthetic_data = {
        "cik": ["0001045810", "0000046619", "0001234567", "0001979484"],
        "ticker": ["NVDA", "HEI-A", "REIT", "ABVEF"],
        "company_name": ["NVIDIA CORP", "HEICO CORP", "REAL ESTATE CORP", "Above Food Ingredients Inc."],
        "market_cap": [3000000000000.0, 12000000000.0, 5000000000.0, 5000000000.0],
        "current_price": [120.0, 220.0, 50.0, 10.0],
        "sic": ["3674", "3724", "6798", "2000"],
        "stage1_enrichment_status": ["SUCCESS", "FAILED", "SUCCESS", "SUCCESS"],
        "is_valid_for_analysis": [True, False, True, True],
        "market_cap_reconciliation_status": [
            "RECONCILED_SINGLE_CLASS",
            "INSUFFICIENT_MULTI_CLASS_DATA",
            "RECONCILED_SINGLE_CLASS",
            "RECONCILED_SINGLE_CLASS",
        ],
    }
    table = pa.Table.from_pydict(synthetic_data)

    with tempfile.TemporaryDirectory() as tmp_dir:
        input_parquet = os.path.join(tmp_dir, "synthetic_input.parquet")
        pq.write_table(table, input_parquet)

        out_dir = os.path.join(tmp_dir, "run_reporter_output")
        manifest_path = os.path.join(FEDERALES_DIR, "data", "seals", "fast_v2_production_policy_manifest.json")
        policy_path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")

        exit_code = run_company_score_from_parquet(
            parquet_path=input_parquet,
            data_cutoff="2026-09-04",
            output_dir=out_dir,
            policy_manifest_path=manifest_path,
            policy_file_path=policy_path,
            dry_run=False,
        )
        assert exit_code == 0

        # Validate with contract validator
        validator = FastResultContractValidator(out_dir)
        val_res = validator.validate()
        assert val_res.is_valid is True
        assert len(val_res.errors) == 0

        # Render reports without StrictUndefined error
        renderer = FastResultsMarkdownRenderer()
        summary_md = renderer.render_run_summary(val_res)
        assert len(summary_md) > 100
        assert "Resumen de Corrida FAST" in summary_md

        heia_rec = [r for r in val_res.scores_data if r.get("canonical_ticker") == "HEI-A"][0]
        heia_md = renderer.render_entity_report(heia_rec, val_res)
        assert len(heia_md) > 100
        assert "BLOCKED_INPUT_FAILED" in heia_md
        assert "No calculado" in heia_md


def test_real_mid_large_50_reconciliation_and_zero_company_specific_rules():
    """Test 5: Verifies h2_closure_reconciliation_evidence.json and zero company-specific rules in src/ and scripts/."""
    # 1. Reconciliation evidence exists and has 0 unexplained changes and 0 company-specific rules
    evidence_file = os.path.join(FEDERALES_DIR, "governance", "h2_closure_reconciliation_evidence.json")
    assert os.path.exists(evidence_file), f"Evidence file not found: {evidence_file}"

    with open(evidence_file, "r", encoding="utf-8") as f:
        evidence = json.load(f)

    assert evidence["hito"] == "H2"
    assert evidence["governance_mandate"] == "DEC-20261017-036"
    assert evidence["fast_policy_version"] == "2.1.1"
    assert evidence["unexplained_changes_count"] == 0
    assert evidence["company_specific_rules_count"] == 0

    replay = evidence["fast_50_mid_large_replay_reconciliation"]
    assert replay["selected_count"] == 50
    assert replay["scored_count"] == 46
    assert replay["gate_blocked_count"] == 3
    assert replay["out_of_scope_count"] == 0
    assert replay["input_failed_count"] == 1
    assert replay["system_failed_count"] == 0
    assert replay["unscored_eligible_count"] == 0
    assert replay["invariant_verified"] is True
    assert replay["unexplained_changes"] == 0

    # 2. AST scan confirming zero company-specific ticker/CIK conditionals in src/ and scripts/
    governed_files = [
        "src/stage1/enrichment.py",
        "src/stage1/candidate_loader.py",
        "src/engine/scoring/preliminary_parquet_adapter.py",
        "scripts/run_company_score_from_parquet.py",
    ]

    disallowed_literals = {
        "NVDA", "AAPL", "MSFT", "GOOGL", "GOOG", "AMZN", "META", "TSLA",
        "HEI", "HEI-A", "HEIA", "APH", "MNST", "ALSN", "BRZE", "MCFT",
        "GCT", "DUOL", "FRSH", "CIEN", "MPWR", "UI", "AMGN", "EXEL", "CORT",
        "0001045810", "0000046619", "0000820313", "0000865752", "0001411207",
    }

    suspicious_nodes = []
    for rel_path in governed_files:
        full_path = os.path.join(FEDERALES_DIR, rel_path)
        with open(full_path, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=full_path)

        for node in ast.walk(tree):
            if isinstance(node, ast.If):
                # Inspect test condition
                for sub in ast.walk(node.test):
                    if isinstance(sub, ast.Compare):
                        names = [n.id for n in ast.walk(sub) if isinstance(n, ast.Name)]
                        constants = [n.value for n in ast.walk(sub) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
                        if any(name in ("ticker", "cik", "raw_cik", "canonical_ticker", "symbol") for name in names):
                            for c in constants:
                                if c.upper() in disallowed_literals:
                                    suspicious_nodes.append((rel_path, ast.unparse(sub)))

    assert len(suspicious_nodes) == 0, f"Found company-specific conditionals: {suspicious_nodes}"
