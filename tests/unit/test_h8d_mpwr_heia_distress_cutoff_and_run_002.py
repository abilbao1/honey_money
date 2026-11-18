"""Unit and integration verification tests for WP-H8D (DEC-20261118-050)."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from scripts.run_h8b_canonical_20261008 import (
    EXPECTED_POLICY_HASH,
    SUCCESSOR_RUN_ID,
    TARGET_RUN_ID,
    verify_canonical_run_dir,
)
from scripts.verify_h8c_deep_reader_handoff import (
    SUCCESSOR_CANONICAL_RUN_REGISTRY_SNIPPET,
    verify_passive_deep_reader_handoff,
)
from scripts.verify_wp_delivery import scan_python_ast_invariants
from src.engine.runtime_manifest_builder import RuntimeManifestBuilder
from src.engine.strategy_loader import load_declarative_strategy
from src.stage1.candidate_loader import CandidateLoader
from src.stage1.filter_engine import FilterEngine
from src.stage1.foreign_issuer_support import resolve_canonical_monetary_unit
from src.stage1.metrics import calculate_edgar_metrics, resolve_ttm_and_annual_flow
from src.stage1.models import Candidate, EvaluationStatus
from src.stage1.multiclass_capitalization import (
    resolve_common_share_classes_from_universe_entry,
    resolve_same_root_common_classes,
)
from src.stage1.providers.edgar_provider import EdgarProvider
from src.stage1.providers.yfinance_provider import YFinanceProvider
from src.stage1.run_directory_manager import RunDirectoryManager

REPO_ROOT = Path(__file__).resolve().parents[2]
RUN_001_DIR = REPO_ROOT / "data" / "runs" / TARGET_RUN_ID
RUN_002_DIR = REPO_ROOT / "data" / "runs" / SUCCESSOR_RUN_ID


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def test_h8d_general_unit_selection_and_mpwr_real_sec() -> None:
    """General monetary unit resolution clears shadowed/stale outliers while preserving genuine UNIT_CONFLICT."""
    # 1. Shadowed duplicate period in unsupported unit -> safely excluded, USD retained
    shadowed_q = [
        {"start": "2025-10-01", "end": "2025-12-31", "val": 140.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
        {"start": "2025-07-01", "end": "2025-09-30", "val": 130.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
        {"start": "2025-04-01", "end": "2025-06-30", "val": 120.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
        {"start": "2025-01-01", "end": "2025-03-31", "val": 110.0, "unit": "USD", "filed": "2025-04-15", "form": "10-Q"},
        {"start": "2025-01-01", "end": "2025-12-31", "val": 500.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
        {"start": "2025-01-01", "end": "2025-12-31", "val": 500.0, "unit": "ZZZ", "filed": "2026-02-15", "form": "10-K"},
    ]
    shadowed_a = [
        {"start": "2025-01-01", "end": "2025-12-31", "val": 500.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
    ]
    res_shadow = resolve_ttm_and_annual_flow(shadowed_q, shadowed_a, data_cutoff="2026-10-08")
    assert res_shadow["ttm_value"] == 500.0
    assert res_shadow["ttm_status"] == "VALID_REPORTED"

    # 2. Isolated stale unsupported outlier before >= 8 continuous USD observations -> excluded
    stale_pool = [
        {"start": "2012-01-01", "end": "2012-12-31", "val": 99.0, "unit": "QQQ", "filed": "2013-03-01", "form": "10-K"},
    ] + [
        {
            "start": f"{2020 + i // 4}-{((i % 4) * 3) + 1:02d}-01",
            "end": f"{2020 + i // 4}-{((i % 4) * 3) + 3:02d}-28",
            "val": 100.0 + i,
            "unit": "USD",
            "filed": f"{2020 + i // 4}-{((i % 4) * 3) + 3:02d}-29",
            "form": "10-Q",
        }
        for i in range(9)
    ]
    res_stale = resolve_canonical_monetary_unit(stale_pool, data_cutoff="2026-10-08")
    assert res_stale["unit_conflict"] is False
    assert res_stale["primary_currency"] == "USD"
    assert res_stale["exclusion_reasons"].get("QQQ") == "ISOLATED_STALE_UNSUPPORTED_OUTLIER"

    # 3. Genuine non-overlapping USD + EUR conflict must still fail closed with UNIT_CONFLICT
    genuine_mixed_q = [
        {"start": "2025-10-01", "end": "2025-12-31", "val": 140.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
        {"start": "2025-07-01", "end": "2025-09-30", "val": 130.0, "unit": "EUR", "filed": "2025-10-15", "form": "10-Q"},
    ]
    res_conflict = resolve_ttm_and_annual_flow(genuine_mixed_q, shadowed_a, data_cutoff="2026-10-08")
    assert res_conflict["ttm_value"] is None
    assert res_conflict["ttm_status"] == "UNIT_CONFLICT"

    # 4. Real SEC data for MPWR (CIK 0001280452) at 2026-10-08
    ed = EdgarProvider(offline_mode=True)
    yf = YFinanceProvider(offline_mode=True)
    univ = ed.get_us_universe(data_cutoff="2026-10-08")
    mpwr_u = next(u for u in univ if u["cik"] == "0001280452")
    sec_map = ed.process_company_facts_bulk([mpwr_u], data_cutoff="2026-10-08")
    mkt_map = yf.get_market_data(["MPWR"], data_cutoff="2026-10-08")
    metrics = calculate_edgar_metrics("MPWR", sec_map["MPWR"], mkt_map["MPWR"], data_cutoff="2026-10-08")
    assert metrics.revenue_ttm is not None and metrics.revenue_ttm > 3_000_000_000.0
    assert metrics.revenue_ttm_status in ("VALID_REPORTED", "VALID_DERIVED")
    assert metrics.revenue_growth_yoy is not None and metrics.revenue_growth_yoy > 0.15
    assert metrics.fcf_margin is not None and metrics.fcf_margin > 0.12

    strat = load_declarative_strategy(str(REPO_ROOT / "config" / "strategies" / "mid_large.json"))
    fe = FilterEngine(strat)
    eval_res = fe.evaluate(
        Candidate(ticker="MPWR", company_name=mpwr_u["name"], market_cap=metrics.market_cap, cik="0001280452"),
        metrics,
        run_id="h8d_unit_test",
    )
    assert eval_res.passed_fundamental_filter is True
    assert eval_res.reasons_failed == []

    # 5. AST scanner remains clean across all touched src/ files
    for src_rel in (
        "src/stage1/foreign_issuer_support.py",
        "src/stage1/metrics.py",
        "src/stage1/multiclass_capitalization.py",
        "src/stage1/providers/edgar_provider.py",
        "src/stage1/filter_engine.py",
        "src/stage1/enrichment.py",
        "src/stage1/screener.py",
        "src/stage1/models.py",
        "src/stage1/candidate_loader.py",
        "src/stage1/run_directory_manager.py",
        "src/stage1/h8_pre_execution_gate.py",
        "src/engine/scoring/preliminary_parquet_adapter.py",
    ):
        assert scan_python_ast_invariants(src_rel) == [], src_rel


def test_h8d_multiclass_same_root_symmetry_and_explicit_exclusion() -> None:
    """Multi-class same-root classes resolve symmetrically without 0.0 / 'Market Cap < $3.6B' coercion."""
    # Order symmetry [A, B] vs [B, A]
    assert set(resolve_same_root_common_classes(["HEI-A", "HEI"])) == {"HEI-A", "HEI"}
    assert set(resolve_same_root_common_classes(["HEI", "HEI-A"])) == {"HEI-A", "HEI"}
    assert set(resolve_same_root_common_classes(["GOOGL", "GOOG", "GOOGM", "GOOGN"])) == {"GOOGL", "GOOG"}
    assert set(resolve_same_root_common_classes(["GOOG", "GOOGL", "GOOGM", "GOOGN"])) == {"GOOGL", "GOOG"}
    assert resolve_same_root_common_classes(["BMY", "CELG-RI"]) == ["BMY"]
    assert resolve_same_root_common_classes(["DTE", "DTB", "DTG"]) == ["DTE"]

    ed = EdgarProvider(offline_mode=True)
    yf = YFinanceProvider(offline_mode=True)
    univ = ed.get_us_universe(data_cutoff="2026-10-08")
    hei_u = next(u for u in univ if u["cik"] == "0000046619")
    assert set(resolve_common_share_classes_from_universe_entry(hei_u)) == {"HEI-A", "HEI"}

    # Reversed class order symmetry check on universe entry
    hei_reversed = dict(hei_u, symbol="HEI", secondary_securities=["HEI-A"], classes_included=None)
    assert set(resolve_common_share_classes_from_universe_entry(hei_reversed)) == {"HEI-A", "HEI"}

    sec_fwd = ed.process_company_facts_bulk([hei_u], data_cutoff="2026-10-08")
    sec_rev = ed.process_company_facts_bulk([hei_reversed], data_cutoff="2026-10-08")
    mkt = yf.get_market_data(["HEI-A"], data_cutoff="2026-10-08")
    strat = load_declarative_strategy(str(REPO_ROOT / "config" / "strategies" / "mid_large.json"))
    fe = FilterEngine(strat)

    results = []
    for sym, sec_rec in (("HEI-A", sec_fwd["HEI-A"]), ("HEI", sec_rev["HEI"])):
        m = calculate_edgar_metrics(sym, sec_rec, mkt["HEI-A"], data_cutoff="2026-10-08")
        assert m.market_cap_reconciliation_status == "INSUFFICIENT_MULTI_CLASS_DATA"
        assert m.issuer_market_cap is None
        assert set(m.classes_included) == {"HEI-A", "HEI"}
        cand = Candidate(ticker=sym, company_name=hei_u["name"], market_cap=None, cik="0000046619")
        r = fe.evaluate(cand, m, run_id="h8d_multiclass_test")
        assert r.passed_fundamental_filter is False
        assert r.failure_type == "DATA_QUALITY"
        assert r.candidate_selection_status == "EXCLUDED_INSUFFICIENT_MULTI_CLASS_DATA"
        assert r.strategy_evaluation.overall_status == EvaluationStatus.INSUFFICIENT_DATA
        assert r.strategy_evaluation.metrics_used.get("market_cap") is None
        assert len(r.reasons_failed) == 1
        assert r.reasons_failed[0].startswith("INSUFFICIENT_MULTI_CLASS_DATA:")
        assert all("Market Cap < $3.6B" not in reason for reason in r.reasons_failed)
        results.append(r)

    with tempfile.TemporaryDirectory() as tmp_dir:
        loader = CandidateLoader(output_dir=tmp_dir)
        out_p = loader.save_stage1_candidates(results, "mid-large", data_cutoff="2026-10-08")
        rows = pq.read_table(out_p).to_pylist()
        assert len(rows) == 2
        for row in rows:
            assert row["market_cap"] is None
            assert row["candidate_selection_status"] == "EXCLUDED_INSUFFICIENT_MULTI_CLASS_DATA"


def test_h8d_distress_snapshot_cutoff_provenance_and_schema() -> None:
    """Distress snapshot cutoff provenance is exposed in precomputed_meta_json (90 cols) and manifests."""
    snap_p = REPO_ROOT / "data" / "sec_edgar" / "distress_evidence_snapshot_2026-10-08.json"
    prov = RunDirectoryManager.build_distress_snapshot_provenance(
        str(snap_p),
        data_cutoff="2026-10-08",
        federales_dir=str(REPO_ROOT),
    )
    assert prov["snapshot_path"] == "data/sec_edgar/distress_evidence_snapshot_2026-10-08.json"
    assert prov["snapshot_raw_file_sha256"] == _sha256(snap_p)
    assert prov["effective_cutoff"] == "2026-10-08"
    assert prov["max_evidence_date_included"] == "2026-09-03"
    assert prov["artifact_authority"] == "SEALED_CUTOFF_SNAPSHOT"
    assert prov["parent_snapshot_path"] == "data/sec_edgar/distress_evidence_snapshot_v2.json"
    assert prov["post_cutoff_signals_excluded_count"] == 1
    assert prov["post_cutoff_signals_remaining_count"] == 0
    assert prov["entities_count"] == 202
    assert prov["signals_count"] == 629

    fi_tbl = pq.read_table(RUN_002_DIR / "fast_input.parquet")
    assert len(fi_tbl.schema) == 90
    assert all(not pa.types.is_null(f.type) for f in fi_tbl.schema)
    fi_rows = fi_tbl.to_pylist()
    assert len(fi_rows) == 77
    for r in fi_rows:
        meta = json.loads(r["precomputed_meta_json"])
        assert meta["distress_snapshot_provenance"] == prov

    rm2 = json.loads((RUN_002_DIR / "run_manifest.json").read_text(encoding="utf-8"))
    em2 = json.loads((RUN_002_DIR / "screen_and_score_execution_manifest.json").read_text(encoding="utf-8"))
    assert rm2["distress_snapshot_provenance"] == prov
    assert em2["distress_snapshot_provenance"] == prov


def test_h8d_run_002_succession_run_001_immutability_and_addendum() -> None:
    """Run 002 completes cleanly (74 SCORED + 3 OUT_OF_SCOPE), Run 001 is immutable, and addendum reconciles."""
    summary_002 = verify_canonical_run_dir(RUN_002_DIR, expected_run_id=SUCCESSOR_RUN_ID)
    assert summary_002["verified"] is True
    assert summary_002["selected_count"] == 77
    assert summary_002["entity_reports_count"] == 77
    assert (RUN_002_DIR / "reports" / "run_summary.md").is_file()

    rec_002 = json.loads((RUN_002_DIR / "screen_and_score_population_reconciliation.json").read_text(encoding="utf-8"))
    assert rec_002["counts"] == {
        "selected_count": 77,
        "scored_count": 74,
        "gate_blocked_count": 0,
        "distress_blocked_count": 0,
        "out_of_scope_count": 3,
        "input_failed_count": 0,
        "system_failed_count": 0,
        "unscored_eligible_count": 0,
        "blocked_count": 3,
        "failed_count": 0,
    }

    s1 = {r["cik"]: r for r in json.loads((RUN_001_DIR / "company_scores.json").read_text(encoding="utf-8"))["scores"]}
    s2 = {r["cik"]: r for r in json.loads((RUN_002_DIR / "company_scores.json").read_text(encoding="utf-8"))["scores"]}
    assert set(s1) < set(s2)
    assert sorted(set(s2) - set(s1)) == ["0001280452"]
    for cik in s1:
        assert s1[cik]["result_status"] == s2[cik]["result_status"]
        assert s1[cik]["score_primary"] == s2[cik]["score_primary"]
        assert s1[cik]["coverage_tier"] == s2[cik]["coverage_tier"]

    mpwr = s2["0001280452"]
    assert mpwr["canonical_ticker"] == "MPWR"
    assert mpwr["result_status"] == "SCORED"
    assert mpwr["score_primary"] == 69.52
    assert mpwr["coverage_tier"] == "LIMITED"
    assert all(r["production_routing_eligible"] is False for r in s2.values())

    # Passive DEEP reader compatibility on Run 002 preserves R-DISTRESS-SNAPSHOT-CUTOFF-ASSUMED
    proof_002 = verify_passive_deep_reader_handoff(REPO_ROOT, run_id=SUCCESSOR_RUN_ID)
    assert proof_002["temp_registry_read_ok"] is True
    assert proof_002["build_fast_layer_scored_passed_count"] == 74
    assert proof_002["build_deep0_scored_passed_count"] == 74
    assert proof_002["build_deep0_warning_codes"] == ["R-DISTRESS-SNAPSHOT-CUTOFF-ASSUMED"]
    assert proof_002["build_deep0_eligibility_verdicts"] == ["ELIGIBLE_WITH_LIMITATIONS"]
    assert proof_002["tree_unchanged"] is True
    assert proof_002["fast_run_registry_unchanged"] is True

    # Addendum resolves PENDING_FINAL_H8C_COMMIT -> 65cb1fea4fe841f5cd6e97a6b0d486db33035d40
    addendum = json.loads(
        (REPO_ROOT / "governance" / "h8_closure_addendum_and_run_succession_reconciliation.json").read_text(
            encoding="utf-8"
        )
    )
    res_h8c = addendum["h8c_external_commit_resolution"]
    assert res_h8c["source_placeholder_value"] == "PENDING_FINAL_H8C_COMMIT"
    assert res_h8c["resolved_wp_h8c_commit_sha"] == "65cb1fea4fe841f5cd6e97a6b0d486db33035d40"
    assert addendum["superseded_run_001_immutability"]["tree_unchanged"] is True
    assert addendum["superseded_run_001_immutability"]["run_directory_file_count"] == 90
    assert (
        addendum["documented_limitation_and_claude_proposals"]["claude_fast_run_registry_proposal"][
            "runs_entry_to_insert"
        ]
        == SUCCESSOR_CANONICAL_RUN_REGISTRY_SNIPPET
    )

    rt_live = RuntimeManifestBuilder(REPO_ROOT).build_full_runtime_manifest()
    assert addendum["runtime_bundle_hashes"]["bundle_file_counts"] == {
        "stage1_runtime": 24,
        "fast_runtime": 42,
        "reporter_runtime": 7,
    }
    for k in ("stage1_runtime_hash", "fast_runtime_hash", "reporter_runtime_hash", "data_fast_release_hash"):
        assert addendum["runtime_bundle_hashes"][k] == rt_live[k]
        assert json.loads((RUN_002_DIR / "run_manifest.json").read_text(encoding="utf-8"))["input_hashes"][k] == rt_live[k]
    assert addendum["canonical_successor_run_002"]["policy_payload_hash"] == EXPECTED_POLICY_HASH
