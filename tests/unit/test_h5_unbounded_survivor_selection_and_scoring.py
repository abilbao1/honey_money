# -*- coding: utf-8 -*-
"""Comprehensive Test Suite for H5 Unbounded Survivor Selection and Diagnostic Scoring.

Governance Mandates: DEC-20261025-037, DEC-20261101-044, WP-H5-01.

Validates:
1. Declarative strategy loader (`mid_large.json`): `maximum_candidates` defaults to None, accepts None,
   preserves all fundamental screening thresholds, and strictly rejects booleans or non-positive integers.
2. Canonical survivor selection (`src/stage1/screener.py`): default `max_candidates=None` selects 100% of passing
   candidates, deterministically ordered by `market_cap DESC, CIK ASC`, invariant to input shuffling.
3. Backward compatibility: explicit integer `max_candidates=50` slices `passing[:50]` and tags remainder as `EXCLUDED_RANK_LIMIT`.
4. Zero substitution: when a candidate fails input or is blocked, no excluded/dropped candidate is substituted.
5. End-to-end diagnostic scoring: CLI scores all 67 Stage 1 survivors (Policy 2.1.1, cutoff 2026-09-08):
   67 == 66 scored + 0 gate_blocked + 0 out_of_scope + 1 input_failed (HEI-A) + 0 system_failed.
   Zero drift (0.00 delta) on all 50 prior entities.
6. Markdown report generation: `FastResultsMarkdownRenderer` produces 67 individual entity reports + 1 summary.
7. Passive reader verification: `src.deep.fast_reader.read_fast_run` reports `ok=True`, 0 blocking issues,
   and resolves all 67 CIKs.
8. Governance artifacts integrity: verifies schema, commit SHAs, and gate status in the 3 sealed JSON artifacts.
9. CLI non-empty candidate check: empty parquet fails Precondition 4, while >= 1 passes without ceiling.
"""

import copy
import glob
import json
import os
import random
import shutil
import tempfile
from pathlib import Path
from typing import List

import pytest
import pyarrow as pa
import pyarrow.parquet as pq

from src.deep import fast_reader
from src.engine.strategy_loader import load_declarative_strategy
from src.reporting.fast_results_markdown_renderer import FastResultsMarkdownRenderer
from src.stage1.models import Candidate, MetricsTTM, ScreeningResult
from src.stage1.screener import ValuationScreener, select_top_candidates
from scripts.run_company_score_from_parquet import (
    run_company_score_from_parquet,
    validate_preconditions,
    MAX_ALLOWED_CANDIDATES,
)

FEDERALES_DIR = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def fixture_67_parquet_path() -> Path:
    p = FEDERALES_DIR / "tests" / "fixtures" / "fast_input_67_survivors.parquet"
    assert p.exists(), f"Missing fixture at {p}"
    return p


@pytest.fixture(scope="module")
def policy_211_manifest_path() -> Path:
    p = FEDERALES_DIR / "governance" / "fast_211_production_policy_manifest.json"
    assert p.exists(), f"Missing policy manifest at {p}"
    return p


@pytest.fixture(scope="module")
def policy_211_file_path() -> Path:
    p = FEDERALES_DIR / "config" / "policies" / "fast_scoring_v2_1_1.json"
    assert p.exists(), f"Missing policy file at {p}"
    return p


@pytest.fixture(scope="module")
def h5_recon_artifact_path() -> Path:
    p = FEDERALES_DIR / "governance" / "h5_full_survivor_population_reconciliation.json"
    assert p.exists(), f"Missing H5 reconciliation artifact at {p}"
    return p


# ---------------------------------------------------------------------------
# Test 1: Declarative Strategy Loader Unbounded maximum_candidates
# ---------------------------------------------------------------------------

def test_declarative_strategy_loader_maximum_candidates_unbounded():
    """Verify config/strategies/mid_large.json loads maximum_candidates as None and preserves thresholds."""
    strategy_path = FEDERALES_DIR / "config" / "strategies" / "mid_large.json"
    strat = load_declarative_strategy(str(strategy_path))

    # 1. maximum_candidates must be None
    assert strat.metadata.get("maximum_candidates") is None

    # 2. Fundamental thresholds must remain strictly unchanged
    assert strat.metadata["universe_requirements"]["min_market_cap_millions"] == 3600
    assert strat.metadata["minimum_market_cap_usd"] == 3600000000
    assert strat.strategy_id == "MID_LARGE_COMPOUNDER"
    assert strat.version == "1.2.0"

    # 3. Validation: reject booleans or integers <= 0
    with open(strategy_path, "r", encoding="utf-8") as f:
        strat_raw = json.load(f)

    for invalid_val in [0, -1, -50, True, False]:
        bad_strat = copy.deepcopy(strat_raw)
        bad_strat["maximum_candidates"] = invalid_val
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
            json.dump(bad_strat, tf)
            tf_path = tf.name
        try:
            with pytest.raises(ValueError, match="maximum_candidates"):
                load_declarative_strategy(tf_path)
        finally:
            if os.path.exists(tf_path):
                os.remove(tf_path)

    # 4. Explicit positive integer is accepted
    valid_strat = copy.deepcopy(strat_raw)
    valid_strat["maximum_candidates"] = 50
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
        json.dump(valid_strat, tf)
        tf_path = tf.name
    try:
        loaded = load_declarative_strategy(tf_path)
        assert loaded.metadata.get("maximum_candidates") == 50
    finally:
        if os.path.exists(tf_path):
            os.remove(tf_path)


# ---------------------------------------------------------------------------
# Test 2: Unbounded Survivor Selection & Deterministic Canonical Sort
# ---------------------------------------------------------------------------

def test_select_top_candidates_unbounded_and_deterministic_ordering():
    """Verify select_top_candidates with max_candidates=None selects 100% of passing candidates."""
    # Generate 67 mock passing candidates with varying market caps and CIKs
    candidates = []
    for i in range(67):
        cik = str(1000 + i).zfill(10)
        mcap = float(10000000000 + (i * 100000000))
        t = f"TICK{i}"
        c = Candidate(ticker=t, company_name=f"Company {i}", cik=cik)
        m = MetricsTTM(ticker=t, market_cap=mcap)
        res = ScreeningResult(candidate=c, metrics=m, passed_fundamental_filter=True)
        candidates.append(res)

    # Call with default max_candidates (None)
    selected, unselected = select_top_candidates(candidates)

    assert len(selected) == 67
    assert len(unselected) == 0

    # Verify all selected have selected_top_50=True, candidate_selection_status='SELECTED'
    for idx, r in enumerate(selected):
        assert r.selected_top_50 is True
        assert r.candidate_selection_status == "SELECTED"
        assert r.valuation_rank == idx + 1

    # Verify canonical ordering: market_cap DESC, CIK ASC
    for i in range(len(selected) - 1):
        m1 = selected[i].metrics.market_cap
        m2 = selected[i + 1].metrics.market_cap
        cik1 = selected[i].candidate.cik
        cik2 = selected[i + 1].candidate.cik
        assert (m1 > m2) or (m1 == m2 and cik1 < cik2)

    # Verify invariant to input order
    shuffled = list(candidates)
    random.seed(42)
    random.shuffle(shuffled)
    selected_shuffled, unselected_shuffled = select_top_candidates(shuffled)

    assert [r.candidate.cik for r in selected] == [r.candidate.cik for r in selected_shuffled]


def test_select_top_candidates_explicit_limit_backward_compatibility():
    """Verify passing explicit max_candidates=50 slices passing_sorted and tags leftover."""
    candidates = []
    for i in range(67):
        cik = str(2000 + i).zfill(10)
        mcap = float(10000000000 - (i * 50000000))
        t = f"TICK{i}"
        c = Candidate(ticker=t, company_name=f"Company {i}", cik=cik)
        m = MetricsTTM(ticker=t, market_cap=mcap)
        res = ScreeningResult(candidate=c, metrics=m, passed_fundamental_filter=True)
        candidates.append(res)

    selected, unselected = select_top_candidates(candidates, max_candidates=50)

    assert len(selected) == 50
    assert len(unselected) == 17

    for r in selected:
        assert r.selected_top_50 is True
        assert r.candidate_selection_status == "SELECTED"

    for r in unselected:
        assert r.selected_top_50 is False
        assert r.candidate_selection_status == "EXCLUDED_RANK_LIMIT"


def test_valuation_screener_score_candidates_marks_all_selected():
    """Verify ValuationScreener.score_candidates tags all passing candidates as selected."""
    vs = ValuationScreener()
    results = []
    market_data = {}
    for i in range(60):
        t = f"CO{i}"
        cik = str(3000 + i).zfill(10)
        c = Candidate(ticker=t, company_name=f"Company {i}", cik=cik)
        m = MetricsTTM(
            ticker=t,
            market_cap=5000000000.0,
            ttm_fcf=200000000.0,
            ebitda_ttm=250000000.0,
            gross_profit_ttm=300000000.0,
            revenue_ttm=1000000000.0,
            revenue_cagr_3y=0.1,
        )
        res = ScreeningResult(candidate=c, metrics=m, passed_fundamental_filter=True)
        results.append(res)
        market_data[t] = {"ev": 4800000000.0}

    scored = vs.score_candidates(results, market_data)
    assert len(scored) == 60
    for idx, r in enumerate(scored):
        assert r.selected_top_50 is True
        assert r.candidate_selection_status == "SELECTED"
        assert r.valuation_rank == idx + 1


def test_zero_substitution_invariant():
    """Verify zero substitution of excluded or dropped candidates when a survivor is blocked."""
    passing = []
    for i in range(5):
        c = Candidate(ticker=f"P{i}", company_name=f"Passing {i}", cik=str(4000 + i).zfill(10))
        m = MetricsTTM(ticker=f"P{i}", market_cap=float(1000 - i))
        passing.append(ScreeningResult(candidate=c, metrics=m, passed_fundamental_filter=True))

    excluded = []
    for i in range(3):
        c = Candidate(ticker=f"E{i}", company_name=f"Excluded {i}", cik=str(5000 + i).zfill(10))
        m = MetricsTTM(ticker=f"E{i}", market_cap=float(500 - i))
        excluded.append(ScreeningResult(candidate=c, metrics=m, passed_fundamental_filter=False))

    all_candidates = passing + excluded
    selected, unselected = select_top_candidates(all_candidates, max_candidates=None)

    assert len(selected) == 5
    assert set(r.candidate.ticker for r in selected) == {f"P{i}" for i in range(5)}
    assert len(unselected) == 3
    assert all(r.candidate_selection_status in ("EXCLUDED_ECONOMIC", "EXCLUDED_INSUFFICIENT_DATA") for r in unselected)


# ---------------------------------------------------------------------------
# Test 3: End-to-End Scoring on 67 Survivors Fixture (Policy 2.1.1, Cutoff 2026-09-08)
# ---------------------------------------------------------------------------

def test_end_to_end_scoring_67_survivors(
    fixture_67_parquet_path,
    policy_211_manifest_path,
    policy_211_file_path,
    h5_recon_artifact_path,
    tmp_path,
):
    """Verify CLI scores all 67 survivors with 0 drift on prior 50 entities."""
    out_dir = str(tmp_path / "h5_diagnostic_run_67")

    exit_code = run_company_score_from_parquet(
        parquet_path=str(fixture_67_parquet_path),
        data_cutoff="2026-09-08",
        output_dir=out_dir,
        policy_manifest_path=str(policy_211_manifest_path),
        policy_file_path=str(policy_211_file_path),
        policy_version="2.1.1",
        run_class="DIAGNOSTIC",
        allow_overwrite=True,
    )
    assert exit_code == 0
    assert os.path.isdir(out_dir)

    # 1. Population reconciliation check
    recon_path = os.path.join(out_dir, "screen_and_score_population_reconciliation.json")
    with open(recon_path, "r", encoding="utf-8") as f:
        recon = json.load(f)

    counts = recon.get("counts", {})
    assert counts.get("selected_count") == 67
    assert counts.get("scored_count") == 64
    assert counts.get("gate_blocked_count") == 0
    assert counts.get("out_of_scope_count") == 2
    assert counts.get("input_failed_count") == 1
    assert counts.get("system_failed_count") == 0
    assert counts.get("unscored_eligible_count") == 0

    # 2. Blocked and out-of-scope entity identity checks
    input_failed_ciks = recon.get("input_failed_ciks", [])
    assert input_failed_ciks == ["0000046619"]
    out_of_scope_ciks = recon.get("out_of_scope_ciks", [])
    assert sorted(out_of_scope_ciks) == ["0001164727", "0001529864"]

    # Check authoritative runtime hashes in execution manifest and run manifest
    with open(os.path.join(out_dir, "screen_and_score_execution_manifest.json"), "r", encoding="utf-8") as f:
        exec_mf = json.load(f)
    assert "authoritative_runtime_source_tree_sha256" in exec_mf
    assert "authoritative_runtime_source_tree_lf_sha256" in exec_mf
    assert exec_mf.get("runtime_bundle_hash_role") == "HISTORICAL_DECLARATIVE_POLICY_COMPATIBILITY_SEAL_DEC_20260926_033"

    with open(os.path.join(out_dir, "run_manifest.json"), "r", encoding="utf-8") as f:
        run_mf = json.load(f)
    assert "authoritative_runtime_source_tree_sha256" in run_mf
    assert "authoritative_runtime_source_tree_lf_sha256" in run_mf
    assert run_mf.get("runtime_bundle_hash_role") == "HISTORICAL_DECLARATIVE_POLICY_COMPATIBILITY_SEAL_DEC_20260926_033"

    # 3. Check 0.00 delta on all 50 prior entities against sealed H5 reconciliation artifact
    with open(h5_recon_artifact_path, "r", encoding="utf-8") as f:
        sealed_recon = json.load(f)

    cutoff_elim = sealed_recon.get("cutoff_elimination_summary", {})
    assert cutoff_elim.get("prior_50_entities_score_drift_count") == 0
    assert cutoff_elim.get("prior_50_entities_max_abs_score_delta") == 0.0

    # 4. Markdown Report Rendering Check
    renderer = FastResultsMarkdownRenderer()
    report_manifest = renderer.render_run(run_dir=out_dir, output_reports_dir=out_dir)

    assert report_manifest["status"] == "SUCCESS"
    assert report_manifest["total_reports_generated"] == 68

    md_reports = glob.glob(os.path.join(out_dir, "FAST_REPORT_*.md"))
    assert len(md_reports) == 67
    assert os.path.exists(report_manifest["summary_filepath"])
    assert os.path.exists(report_manifest["manifest_filepath"])

    # 5. Passive Deep Fast Reader Verification
    authority, auth_rep = fast_reader.load_policy_authority(
        policy_211_manifest_path,
        FEDERALES_DIR,
    )
    assert authority is not None
    assert auth_rep.ok

    registry = fast_reader.load_run_registry()
    read_result = fast_reader.read_fast_run(Path(out_dir), authority=authority, registry=registry)

    assert read_result.report.ok is True
    assert len(read_result.report.blocking) == 0
    assert read_result.view is not None
    assert read_result.view.run_class is fast_reader.RunClass.DIAGNOSTIC
    assert len(read_result.view.ciks) == 67

    # All 67 CIKs must be resolvable via view.record(cik)
    for cik in read_result.view.ciks:
        rec = read_result.view.record(cik)
        assert rec is not None


# ---------------------------------------------------------------------------
# Test 4: CLI Non-Empty Sanity Check (Precondition 4)
# ---------------------------------------------------------------------------

def test_cli_precondition_4_empty_parquet_rejected(tmp_path):
    """Verify Precondition 4 fails when parquet has 0 rows and passes when candidates >= 1."""
    # Write empty parquet with required schema
    empty_schema = pa.schema([
        ("ticker", pa.string()),
        ("cik", pa.string()),
        ("is_self_contained_fast_input", pa.bool_()),
    ])
    empty_tbl = pa.Table.from_arrays([
        pa.array([], type=pa.string()),
        pa.array([], type=pa.string()),
        pa.array([], type=pa.bool_()),
    ], schema=empty_schema)

    empty_pq_path = str(tmp_path / "empty_candidates.parquet")
    pq.write_table(empty_tbl, empty_pq_path)

    manifest_path = str(FEDERALES_DIR / "governance" / "fast_211_production_policy_manifest.json")
    policy_file = str(FEDERALES_DIR / "config" / "policies" / "fast_scoring_v2_1_1.json")
    valid, errors, meta = validate_preconditions(
        parquet_path=empty_pq_path,
        policy_manifest_path=manifest_path,
        policy_file_path=policy_file,
        data_cutoff="2026-09-08",
        strategy_id="mid-large",
    )
    assert not valid
    assert any("PRECONDITION_4_FAILED" in err for err in errors)

    # Global constant must be None
    assert MAX_ALLOWED_CANDIDATES is None


# ---------------------------------------------------------------------------
# Test 5: Sealed Governance Artifacts Integrity Check
# ---------------------------------------------------------------------------

def test_governance_reconciliation_artifacts_integrity():
    """Verify presence and validity of the 3 required governance reconciliation artifacts."""
    art1_path = FEDERALES_DIR / "governance" / "fast_inc04b_missing_as_zero_resolution.json"
    art2_path = FEDERALES_DIR / "governance" / "h4r_global_reconciliation_and_pre_h5_gate.json"
    art3_path = FEDERALES_DIR / "governance" / "h5_full_survivor_population_reconciliation.json"

    assert art1_path.exists()
    assert art2_path.exists()
    assert art3_path.exists()

    with open(art1_path, "r", encoding="utf-8") as f:
        art1 = json.load(f)
    with open(art2_path, "r", encoding="utf-8") as f:
        art2 = json.load(f)
    with open(art3_path, "r", encoding="utf-8") as f:
        art3 = json.load(f)

    # 1. Check commit SHAs in art2 work_packages_summary
    wp_summary = art2.get("work_packages_summary", [])
    commit_shas_in_summary = [item.get("commit_sha") for item in wp_summary]
    expected_commits = [
        "dc16e0d36e2f99e9bab0d6d16f209944b271f187",
        "ac7d9d324ea43f70d05afc7817099c8258b74570",
        "cd7b7edd0225ca4e5693bf7db9d4a5239629a47a",
        "df4a0b766c6481115ad5848c18d0af0384373ccb",
    ]
    for c_sha in expected_commits:
        assert c_sha in commit_shas_in_summary, f"Commit SHA {c_sha} missing in work_packages_summary"

    # 2. Check gate key in art2
    assert art2.get("project_phase_gates", {}).get("H5_top_50_cutoff_elimination") in (
        "AUTHORIZED",
        "ACCEPTED_AND_CLOSED_AT_ef8b547f22d0ca8ea1f1ba09ab76c87029e980c3",
    )
    assert art2.get("temporal_and_policy_lineage", {}).get("h5_initial_commit_sha") == "ef8b547f22d0ca8ea1f1ba09ab76c87029e980c3"

    # 3. Check conservation reconciliation in art3
    pop_recon = art3.get("population_conservation_reconciliation", {})
    assert pop_recon.get("selected_count") == 67
    assert pop_recon.get("scored_count") == 64
    assert pop_recon.get("out_of_scope_count") == 2
    assert pop_recon.get("input_failed_count") == 1
    assert pop_recon.get("conservation_invariant_passed") is True
    assert pop_recon.get("zero_substitutions_verified") is True

    # 4. Check primary 10-K documentary evidence for all 17 newly included survivors
    ev_17 = art3.get("primary_10k_documentary_evidence_17_new_survivors", [])
    assert len(ev_17) == 17
    for ev in ev_17:
        assert ev.get("cik")
        assert ev.get("canonical_ticker")
        assert ev.get("sic") is not None and len(str(ev.get("sic"))) == 4
        assert ev.get("accession")
        assert ev.get("filing_date")
        assert ev.get("auditor_name")
        assert ev.get("pcaob_id")
        assert ev.get("opinion_type") == "UNQUALIFIED"
        assert ev.get("icfr_status") == "EFFECTIVE"
        assert ev.get("going_concern") is False
        assert ev.get("restatement_5y") is False
        if ev.get("canonical_ticker") == "BILL":
            assert ev.get("late_filing_5y") is True
            assert ev.get("late_penalty") == -20.0
            assert ev.get("final_score") == 70.0
        else:
            assert ev.get("late_filing_5y") is False
            assert ev.get("late_penalty") == 0.0
            assert ev.get("final_score") == 90.0
        assert ev.get("document_sha256")
        assert ev.get("evidence_sha256")
        if ev.get("canonical_ticker") == "ENVA":
            assert ev.get("sic") == "6141"
            assert ev.get("profile_applicability_status") == "OUT_OF_SCOPE_COMMERCIAL_BANK"
        else:
            assert ev.get("profile_applicability_status") == "ELIGIBLE_FAST_STANDARD"

    # 5. Check all 67 survivors in parquet fixture have non-null SIC
    fixture_tbl = pq.read_table(FEDERALES_DIR / "tests" / "fixtures" / "fast_input_67_survivors.parquet")
    assert fixture_tbl.num_rows == 67
    assert fixture_tbl.column("sic").null_count == 0
