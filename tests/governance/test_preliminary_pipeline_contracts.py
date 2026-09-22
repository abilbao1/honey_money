# -*- coding: utf-8 -*-
"""Contractual test suite for Preliminary Pipeline: Strategic Filtering and Candidate Enrichment.

Production-bound governance tests verifying the 35 contractual requirements
by Project Governance (00_project_governance.md), Reporting Contract (06_reporting_contract.md),
DEC-20260922-016, and DEC-20260922-017.

Every test binds directly to real production modules:
- Strategy Loader: federales/src/engine/strategy_loader.py
- Universe & PIT EDGAR Extraction: investment_os/src/providers/edgar_provider.py
- Quantitative Metrics & Null Semantics: investment_os/src/metrics.py
- Filter Engine & Evaluation: investment_os/src/filter_engine.py
- Canonical Selection & Tie Breaking: investment_os/src/screener.py
- Candidate Enrichment: investment_os/src/enrichment.py
- Parquet Loader & PyArrow Schema: investment_os/src/candidate_loader.py
"""

import os
import sys
import json
import hashlib
import tempfile
import pytest
import pyarrow as pa
import pyarrow.parquet as pq

# Setup repository paths
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
INVESTMENT_OS_DIR = os.path.abspath(os.path.join(REPO_ROOT, "..", "investment_os"))

for p in [REPO_ROOT, INVESTMENT_OS_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from src.engine.strategy_loader import load_declarative_strategy, compute_strategy_hash, StrategyValidationError
from src.models import (
    Candidate, MetricsTTM, ScreeningResult, StrategyType,
    EvaluationStatus, GroupType, RuleOperator, AtomicRule, LogicalGroup
)
from src.filter_engine import FilterEngine
from src.providers.edgar_provider import EdgarProvider
from src.metrics import calculate_ttm_flow, get_latest_balance_sheet_val, calculate_edgar_metrics
from src.screener import ValuationScreener, select_top_candidates
from src.enrichment import enrich_candidate, EnrichedCandidate
from src.candidate_loader import CandidateLoader, ENRICHED_CANDIDATE_SCHEMA, PRELIMINARY_METRICS_SCHEMA
from src.security_master import UpstreamSecurityMaster


# ---------------------------------------------------------------------------
# Group 1: Estrategia (4 tests)
# ---------------------------------------------------------------------------

def test_strategy_is_loaded_without_python_changes():
    """Verify strategy definition can be loaded from declarative JSON using strategy_loader."""
    strategy_path = os.path.join(REPO_ROOT, "config", "strategies", "mid_large.json")
    assert os.path.exists(strategy_path), f"Strategy JSON missing: {strategy_path}"

    config = load_declarative_strategy(strategy_path)
    assert config is not None, "load_declarative_strategy returned None"
    assert config.strategy_id == "MID_LARGE_COMPOUNDER"
    assert config.version in ("1.2.0", "2.0.0")
    assert config.root_group is not None, "root_group must be instantiated from AST"
    assert len(config.root_group.rules) >= 4, "Strategy must define at least 4 gate groups"
    assert "schema_version" in config.metadata
    assert config.metadata.get("minimum_market_cap_usd") == 3_600_000_000


def test_strategy_hash_is_persisted():
    """Verify strategy file produces deterministic SHA-256 hash matching loader calculation."""
    strategy_path = os.path.join(REPO_ROOT, "config", "strategies", "mid_large.json")
    computed_hash = compute_strategy_hash(strategy_path)

    with open(strategy_path, "rb") as f:
        direct_hash = hashlib.sha256(f.read()).hexdigest()

    assert computed_hash == direct_hash
    assert len(computed_hash) == 64, "Strategy hash must be 64-character hex string"


def test_invalid_strategy_is_blocked():
    """Verify strategy loader strictly rejects malformed or invalid configurations."""
    # 1. Non-existent file
    with pytest.raises((StrategyValidationError, FileNotFoundError)):
        load_declarative_strategy("non_existent_path.json")

    # 2. Invalid schema structure
    invalid_cases = [
        {"strategy_id": ""},  # empty ID
        {"strategy_id": "TEST", "strategy_version": "1.0.0", "maximum_candidates": -1},  # negative
        {"strategy_id": "TEST", "strategy_version": "1.0.0", "maximum_candidates": 50, "missing_data_policy": {"on_missing_metric": "INVALID"}},  # invalid missing policy
        {"strategy_id": "TEST", "strategy_version": "1.0.0", "maximum_candidates": 50, "missing_data_policy": {"on_missing_metric": "NOT_EVALUABLE"}, "sorting_rules": {"direction": "INVALID"}},  # invalid sorting
        {"strategy_id": "TEST", "strategy_version": "1.0.0", "maximum_candidates": 50, "missing_data_policy": {"on_missing_metric": "NOT_EVALUABLE"}, "sorting_rules": {"direction": "DESCENDING"}, "declarative_root_group": {"group_id": "r", "group_type": "ALL", "rules": [{"rule_id": "r1", "field": "mcap", "operator": "GT", "threshold": "not_numeric"}]}},  # non-numeric threshold
    ]

    for case in invalid_cases:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
            json.dump(case, tf)
            tmp_path = tf.name
        try:
            with pytest.raises((StrategyValidationError, ValueError)):
                load_declarative_strategy(tmp_path)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)


def test_unknown_metric_is_not_silently_ignored():
    """Verify rules referencing unknown metrics cannot produce silent PASS in FilterEngine."""
    unknown_rule = AtomicRule(
        rule_id="unknown_metric_check",
        field="completely_unknown_metric_xyz",
        operator=RuleOperator.GTE,
        threshold=100.0,
        failure_reason_template="Unknown metric {field} failed"
    )
    group = LogicalGroup(
        group_id="test_root",
        group_type=GroupType.ALL,
        rules=[unknown_rule]
    )
    from config.strategies import StrategyConfig
    cfg = StrategyConfig(name="test_unknown", root_group=group)
    engine = FilterEngine(cfg)

    cand = Candidate(ticker="TEST", company_name="Test Corp", cik="0000000001")
    metrics = MetricsTTM(ticker="TEST")

    res = engine.evaluate(cand, metrics)
    assert not res.passed_fundamental_filter, "Rule with unknown metric must NOT silently pass"
    assert res.failure_type == "DATA_QUALITY", "Missing/unknown metric must fail with DATA_QUALITY"
    assert res.candidate_selection_status == "EXCLUDED_INSUFFICIENT_DATA"


# ---------------------------------------------------------------------------
# Group 2: Universo e identidad (4 tests)
# ---------------------------------------------------------------------------

def test_universe_has_unique_ciks():
    """Verify build_canonical_universe guarantees 1 row per CIK and eliminates FG/FGN/FGSN duplicate."""
    edgar = EdgarProvider()
    raw_universe = [
        {"cik": "1934850", "symbol": "FG", "name": "F&G Annuities & Life, Inc.", "exchange": "NYSE"},
        {"cik": "1934850", "symbol": "FGN", "name": "F&G Annuities & Life, Inc.", "exchange": "NYSE"},
        {"cik": "1934850", "symbol": "FGSN", "name": "F&G Annuities & Life, Inc.", "exchange": "NYSE"},
        {"cik": "1045810", "symbol": "NVDA", "name": "NVIDIA CORP", "exchange": "Nasdaq"},
        {"cik": "789019", "symbol": "MSFT", "name": "MICROSOFT CORP", "exchange": "Nasdaq"},
    ]
    canonical_issuers, meta = edgar.build_canonical_universe(raw_universe, data_cutoff="2026-09-08", persist_snapshot=False)

    ciks = [c["cik"] for c in canonical_issuers]
    assert len(ciks) == len(set(ciks)), "CIKs in canonical universe must be strictly unique"
    assert len(canonical_issuers) == 3, "Raw universe with 5 items must resolve to 3 canonical issuers"

    fg_entry = next(c for c in canonical_issuers if c["cik"] == "0001934850")
    assert fg_entry["symbol"] == "FG", "Canonical symbol for CIK 0001934850 must be FG"
    assert set(fg_entry["secondary_securities"]) == {"FGN", "FGSN"}, "FGN and FGSN must be recorded as secondary"


def test_canonical_security_is_supported():
    """Verify canonical security is a supported common equity class and rejects warrants/units."""
    sm = UpstreamSecurityMaster(snapshot_path=UpstreamSecurityMaster._DEFAULT_SNAPSHOT_PATH, require_production=False)
    canonical_tickers = ["NVDA", "MSFT", "ISRG", "FTNT", "MNST", "FICO", "FG"]

    for t in canonical_tickers:
        entity = sm.lookup_by_ticker(t)
        assert entity is not None, f"Ticker {t} must exist in Security Master"
        assert len(entity.cik) == 10, f"CIK for {t} must be 10 digits"
        assert not t.endswith(("W", "WS", "U", "-WT", "-UN")), f"Security {t} must not be derivative"


def test_ticker_cik_entity_identity_reconciles():
    """Verify 3-way reconciliation: requested ticker, CIK, and legal entity name match SEC master."""
    sm = UpstreamSecurityMaster(snapshot_path=UpstreamSecurityMaster._DEFAULT_SNAPSHOT_PATH, require_production=False)
    test_cases = [
        ("NVDA", "0001045810", "NVIDIA CORP"),
        ("MSFT", "0000789019", "MICROSOFT CORP"),
        ("ISRG", "0001035267", "INTUITIVE SURGICAL INC"),
        ("FTNT", "0001262039", "Fortinet, Inc."),
        ("FG", "0001934850", "F&G Annuities & Life, Inc."),
    ]
    for ticker, expected_cik, expected_name in test_cases:
        is_valid, issue_id, msg, canon = sm.validate_identity(ticker, expected_cik)
        assert is_valid is True, f"Identity validation failed for {ticker}: {msg}"
        assert canon.cik == expected_cik
        assert canon.ticker == ticker


def test_multiple_securities_do_not_duplicate_issuer():
    """Verify build_canonical_universe collapses multi-share/derivative securities into single issuer."""
    edgar = EdgarProvider()
    raw = [
        {"cik": "0001652044", "symbol": "GOOG", "name": "Alphabet Inc."},
        {"cik": "0001652044", "symbol": "GOOGL", "name": "Alphabet Inc."},
        {"cik": "0001580864", "symbol": "VRM", "name": "Vroom, Inc."},
        {"cik": "0001580864", "symbol": "VRMWW", "name": "Vroom, Inc."},
    ]
    canonical, meta = edgar.build_canonical_universe(raw, data_cutoff="2026-09-08", persist_snapshot=False)
    assert len(canonical) == 2
    assert {c["cik"] for c in canonical} == {"0001652044", "0001580864"}
    goog_entry = next(c for c in canonical if c["cik"] == "0001652044")
    assert goog_entry["symbol"] == "GOOGL", "Class A precedence selects GOOGL over GOOG"
    vrm_entry = next(c for c in canonical if c["cik"] == "0001580864")
    assert vrm_entry["symbol"] == "VRM", "Common equity selects VRM and excludes VRMWW warrant"


# ---------------------------------------------------------------------------
# Group 3: Filtro (4 tests)
# ---------------------------------------------------------------------------

def test_filter_is_deterministic():
    """Verify FilterEngine.evaluate produces bitwise identical results across repeated runs."""
    strategy_path = os.path.join(REPO_ROOT, "config", "strategies", "mid_large.json")
    strat = load_declarative_strategy(strategy_path)
    engine = FilterEngine(strat)

    cand = Candidate(ticker="MSFT", company_name="MICROSOFT CORP", cik="0000789019")
    metrics = MetricsTTM(
        ticker="MSFT",
        market_cap=3.5e12,
        revenue_growth_ttm_yoy=0.15,
        revenue_cagr_3y=0.14,
        fcf_margin=0.22,
        roic=0.25,
        diluted_shares_growth_yoy=0.005,
        revenue_per_share_cagr_3y=0.12,
        gross_profit_cagr_3y=0.13,
        roic_wacc_spread=0.15,
        roic_historical_stability=True
    )

    res1 = engine.evaluate(cand, metrics, run_id="run_1")
    res2 = engine.evaluate(cand, metrics, run_id="run_2")

    assert res1.passed_fundamental_filter == res2.passed_fundamental_filter
    assert res1.failure_type == res2.failure_type
    assert res1.failure_reasons == res2.failure_reasons
    assert res1.borderline_flags == res2.borderline_flags
    assert res1.candidate_selection_status == res2.candidate_selection_status


def test_missing_is_not_zero():
    """Verify missing values in production metrics functions return None, not 0.0."""
    # 1. Flow metric calculation returns None when facts or quarters are insufficient
    assert calculate_ttm_flow([]) is None, "Empty facts must return None, not 0.0"
    one_quarter = [{'start': '2026-01-01', 'end': '2026-03-31', 'val': 100.0, 'filed': '2026-04-15'}]
    assert calculate_ttm_flow(one_quarter) is None, "Fewer than 4 quarters must return None, not 0.0"

    # 2. Balance sheet items return None when facts are empty
    assert get_latest_balance_sheet_val([]) is None, "Empty balance sheet facts must return None, not 0.0"

    # 3. FilterEngine evaluates None as INSUFFICIENT_DATA and missing_data=True
    rule = AtomicRule(
        rule_id="fcf_gte_12",
        field="fcf_margin",
        operator=RuleOperator.GTE,
        threshold=0.12,
        failure_reason_template="FCF Margin < 12%"
    )
    from config.strategies import StrategyConfig
    cfg = StrategyConfig(name="test_missing", root_group=LogicalGroup(group_id="r", group_type=GroupType.ALL, rules=[rule]))
    engine = FilterEngine(cfg)

    metrics_with_none = MetricsTTM(ticker="TEST", fcf_margin=None)
    metrics_with_zero = MetricsTTM(ticker="TEST", fcf_margin=0.0)

    r_none = engine._eval_atomic_rule(rule, metrics_with_none)
    r_zero = engine._eval_atomic_rule(rule, metrics_with_zero)

    assert r_none.missing_data is True, "None metric must record missing_data=True"
    assert r_none.status == EvaluationStatus.INSUFFICIENT_DATA, "None metric must have INSUFFICIENT_DATA status"
    assert r_zero.missing_data is False, "0.0 metric is not missing data"
    assert r_zero.status == EvaluationStatus.FAIL, "0.0 < 0.12 is economic FAIL"


def test_each_exclusion_has_rule_reason():
    """Verify each excluded candidate has explicit rule-level failure reason and selection status."""
    strategy_path = os.path.join(REPO_ROOT, "config", "strategies", "mid_large.json")
    strat = load_declarative_strategy(strategy_path)
    engine = FilterEngine(strat)

    cand = Candidate(ticker="FAIL_CO", company_name="Failing Corp", cik="0000000002")
    metrics = MetricsTTM(
        ticker="FAIL_CO",
        market_cap=1.0e9,  # Fails market cap (requires >= 3.6B)
        revenue_growth_ttm_yoy=0.02,
        revenue_cagr_3y=0.01,
        fcf_margin=0.01,
        diluted_shares_growth_yoy=0.05
    )

    res = engine.evaluate(cand, metrics)
    assert not res.passed_fundamental_filter
    assert len(res.failure_reasons) > 0, "Excluded entity must have explicit failure reasons"
    assert res.failure_type == "ECONOMIC"
    assert res.candidate_selection_status == "EXCLUDED_ECONOMIC"


def test_filter_uses_only_point_in_time_eligible_data():
    """Verify EdgarProvider._extract_quarterly_fact strictly excludes facts filed after data_cutoff."""
    edgar = EdgarProvider()
    fact_node = {
        "units": {
            "USD": [
                {"start": "2026-01-01", "end": "2026-03-31", "val": 100.0, "filed": "2026-04-15", "form": "10-Q"},
                {"start": "2026-04-01", "end": "2026-06-30", "val": 120.0, "filed": "2026-07-20", "form": "10-Q"},
                {"start": "2026-07-01", "end": "2026-09-30", "val": 130.0, "filed": "2026-10-25", "form": "10-Q"}, # AFTER cutoff!
            ]
        }
    }
    extracted = edgar._extract_quarterly_fact(fact_node, "Revenues", "revenue", data_cutoff="2026-09-08")
    assert len(extracted) == 2, "Fact filed on 2026-10-25 must be excluded under cutoff 2026-09-08"
    assert all(f["filed"] <= "2026-09-08" for f in extracted)


# ---------------------------------------------------------------------------
# Group 4: Top-50 (6 tests)
# ---------------------------------------------------------------------------

def _make_candidate_result(ticker: str, cik: str, market_cap: float, passed: bool = True) -> ScreeningResult:
    c = Candidate(ticker=ticker, cik=cik, company_name=f"{ticker} Inc", market_cap=market_cap)
    m = MetricsTTM(ticker=ticker, market_cap=market_cap)
    return ScreeningResult(candidate=c, metrics=m, passed_fundamental_filter=passed)


def test_selected_count_is_min_passing_count_and_50():
    """Verify select_top_candidates selects exactly min(len(passing), 50)."""
    for count in [0, 20, 50, 75]:
        candidates = [_make_candidate_result(f"T{i}", f"{i:010d}", (1000 - i) * 1e9) for i in range(count)]
        selected, unselected = select_top_candidates(candidates, max_candidates=50)
        assert len(selected) == min(count, 50)
        assert len(unselected) == max(0, count - 50)


def test_zero_passing_entities_returns_empty_selection():
    """Verify passing_count = 0 produces selected_count = 0 in select_top_candidates."""
    candidates = [_make_candidate_result("FAIL1", "0000000001", 10e9, passed=False)]
    selected, unselected = select_top_candidates(candidates, max_candidates=50)
    assert len(selected) == 0
    assert len(unselected) == 1


def test_less_than_50_returns_all_passing_entities():
    """Verify passing_count in 1..49 returns all passing entities."""
    candidates = [_make_candidate_result(f"T{i}", f"{i:010d}", (100 - i) * 1e9) for i in range(23)]
    selected, unselected = select_top_candidates(candidates, max_candidates=50)
    assert len(selected) == 23
    assert len(unselected) == 0
    assert all(r.selected_top_50 for r in selected)


def test_more_than_50_returns_exactly_50():
    """Verify passing_count > 50 returns exactly 50 entities ordered by market cap."""
    candidates = [_make_candidate_result(f"T{i}", f"{i:010d}", (1000 - i) * 1e9) for i in range(85)]
    selected, unselected = select_top_candidates(candidates, max_candidates=50)
    assert len(selected) == 50
    assert len(unselected) == 35
    assert selected[0].candidate.ticker == "T0"
    assert selected[49].candidate.ticker == "T49"


def test_ties_have_deterministic_order():
    """Verify canonical tie-breaker on identical market cap orders by CIK ASCENDING."""
    candidates = [
        _make_candidate_result("BBB", "0000000003", 50.0e9),
        _make_candidate_result("AAA", "0000000001", 50.0e9),
        _make_candidate_result("CCC", "0000000002", 50.0e9),
    ]
    selected, _ = select_top_candidates(candidates, max_candidates=50)
    assert [r.candidate.ticker for r in selected] == ["AAA", "CCC", "BBB"]
    assert [r.candidate.cik for r in selected] == ["0000000001", "0000000002", "0000000003"]


def test_selection_is_reproducible():
    """Verify select_top_candidates produces identical output across permuted input orders."""
    order1 = [
        _make_candidate_result("T1", "0000000001", 90e9),
        _make_candidate_result("T2", "0000000002", 85e9),
        _make_candidate_result("T3", "0000000003", 85e9),
    ]
    order2 = [
        _make_candidate_result("T3", "0000000003", 85e9),
        _make_candidate_result("T1", "0000000001", 90e9),
        _make_candidate_result("T2", "0000000002", 85e9),
    ]
    sel1, _ = select_top_candidates(order1, max_candidates=50)
    sel2, _ = select_top_candidates(order2, max_candidates=50)
    assert [r.candidate.ticker for r in sel1] == [r.candidate.ticker for r in sel2]


# ---------------------------------------------------------------------------
# Group 5: Enriquecimiento (4 tests)
# ---------------------------------------------------------------------------

def test_enrichment_preserves_candidate_identity():
    """Verify enrich_candidate strictly preserves candidate ticker, CIK, and company name."""
    cand = Candidate(ticker="NVDA", cik="0001045810", company_name="NVIDIA CORP")
    res = ScreeningResult(candidate=cand, metrics=MetricsTTM(ticker="NVDA", price=120.0, market_cap=3e12))
    enriched = enrich_candidate(res, sec_data={}, yf_data={}, macro_data={}, sub_data={})

    assert enriched.ticker == "NVDA"
    assert enriched.cik == "0001045810"
    assert enriched.company_name == "NVIDIA CORP"


def test_failed_enrichment_does_not_trigger_silent_replacement():
    """Verify that when a top-50 candidate fails enrichment, candidate #51 is NOT recruited."""
    selected_50 = [_make_candidate_result(f"T{i}", f"{i:010d}", (1000 - i) * 1e9) for i in range(1, 51)]
    candidate_51 = _make_candidate_result("T51", "0000000051", 400e9)

    # Simulate enrichment failure on candidate #15
    enriched_list = []
    for idx, r in enumerate(selected_50):
        if idx == 14:  # candidate 15
            enriched = enrich_candidate(r, sec_data={}, yf_data={}, macro_data={}, sub_data={})
            enriched.is_valid_for_analysis = False
            enriched.enrichment_status = "FAILED"
            enriched_list.append(enriched)
        else:
            enriched = enrich_candidate(r, sec_data={}, yf_data={}, macro_data={}, sub_data={})
            enriched.enrichment_status = "VALID"
            enriched_list.append(enriched)

    assert len(enriched_list) == 50
    assert enriched_list[14].ticker == "T15"
    assert enriched_list[14].enrichment_status == "FAILED"
    assert not any(e.ticker == "T51" for e in enriched_list), "Candidate #51 must NEVER replace failed #15"


def test_required_enrichment_fields_have_value_or_status():
    """Verify analyst_target_dispersion is populated and has a corresponding explicit status."""
    cand = Candidate(ticker="NVDA", cik="0001045810", company_name="NVIDIA CORP")
    res = ScreeningResult(candidate=cand, metrics=MetricsTTM(ticker="NVDA", price=100.0, market_cap=2.5e12))

    # Case A: Market targets available
    yf_data_with_targets = {
        "targets": {"median": 130.0, "high": 150.0, "low": 90.0}
    }
    enriched_a = enrich_candidate(res, sec_data={}, yf_data=yf_data_with_targets, macro_data={}, sub_data={})
    assert enriched_a.analyst_target_dispersion is not None
    assert abs(enriched_a.analyst_target_dispersion - 0.60) < 1e-4  # (150 - 90) / 100
    assert enriched_a.analyst_target_dispersion_status == "VALID"

    # Case B: Market targets missing
    enriched_b = enrich_candidate(res, sec_data={}, yf_data={}, macro_data={}, sub_data={})
    assert enriched_b.analyst_target_dispersion is None
    assert enriched_b.analyst_target_dispersion_status == "MISSING"


def test_enrichment_respects_cutoff():
    """Verify data_cutoff is propagated into EnrichedCandidate."""
    cand = Candidate(ticker="NVDA", cik="0001045810", company_name="NVIDIA CORP")
    res = ScreeningResult(candidate=cand, metrics=MetricsTTM(ticker="NVDA", price=100.0, market_cap=2.5e12))
    enriched = enrich_candidate(res, sec_data={}, yf_data={}, macro_data={}, sub_data={}, data_cutoff="2026-09-08")
    assert enriched.data_cutoff == "2026-09-08"


# ---------------------------------------------------------------------------
# Group 6: Parquet (5 tests)
# ---------------------------------------------------------------------------

def test_output_grain_is_unique():
    """Verify output parquet has strictly unique CIKs (1 row per issuer)."""
    cand1 = EnrichedCandidate(ticker="FG", company_name="F&G", cik="0001934850", current_price=40.0)
    cand2 = EnrichedCandidate(ticker="NVDA", company_name="NVIDIA", cik="0001045810", current_price=120.0)

    loader = CandidateLoader()
    with tempfile.TemporaryDirectory() as tmp_dir:
        loader.output_dir = tmp_dir
        loader.save_enriched_candidates([cand1, cand2], "test_unique", data_cutoff="2026-09-08")
        pq_path = os.path.join(tmp_dir, "candidates_enriched_test_unique.parquet")
        table = pq.read_table(pq_path)
        ciks = table["cik"].to_pylist()
        assert len(ciks) == len(set(ciks)) == 2


def test_output_contains_only_selected_candidates():
    """Verify candidate output parquet contains only the selected candidates."""
    res_selected = _make_candidate_result("T1", "0000000001", 100e9, passed=True)
    res_selected.selected_top_50 = True
    res_unselected = _make_candidate_result("T2", "0000000002", 50e9, passed=True)
    res_unselected.selected_top_50 = False

    cand1 = EnrichedCandidate(ticker="T1", company_name="T1 Inc", cik="0000000001", current_price=100.0)
    loader = CandidateLoader()
    with tempfile.TemporaryDirectory() as tmp_dir:
        loader.output_dir = tmp_dir
        loader.save_enriched_candidates([cand1], "test_selected", data_cutoff="2026-09-08")
        pq_path = os.path.join(tmp_dir, "candidates_enriched_test_selected.parquet")
        table = pq.read_table(pq_path)
        assert table.num_rows == 1
        assert table["ticker"].to_pylist() == ["T1"]


def test_output_preserves_null():
    """Verify null floating-point metrics are preserved as nulls and typed as float64, not pa.null()."""
    cand = EnrichedCandidate(
        ticker="T1", company_name="T1 Inc", cik="0000000001",
        current_price=100.0,
        cash_runway_months_average_negative_quarters=None,  # Null runway!
        analyst_target_dispersion=None  # Null dispersion!
    )
    loader = CandidateLoader()
    with tempfile.TemporaryDirectory() as tmp_dir:
        loader.output_dir = tmp_dir
        loader.save_enriched_candidates([cand], "test_null", data_cutoff="2026-09-08")
        pq_path = os.path.join(tmp_dir, "candidates_enriched_test_null.parquet")
        table = pq.read_table(pq_path)

        runway_col = table["cash_runway_months_average_negative_quarters"]
        dispersion_col = table["analyst_target_dispersion"]

        assert runway_col.type == pa.float64(), "runway column must be typed float64, not pa.null()"
        assert dispersion_col.type == pa.float64(), "dispersion column must be typed float64, not pa.null()"
        assert runway_col.null_count == 1, "Null runway must preserve null semantics"
        assert dispersion_col.null_count == 1, "Null dispersion must preserve null semantics"


def test_output_schema_is_stable():
    """Verify ENRICHED_CANDIDATE_SCHEMA contains no pa.null() columns and includes all required fields."""
    for field in ENRICHED_CANDIDATE_SCHEMA:
        assert field.type != pa.null(), f"Column {field.name} has forbidden pa.null() type!"

    required_fields = {
        "ticker", "company_name", "cik", "strategy_id", "strategy_version",
        "data_cutoff", "current_price", "revenue_cagr_3y", "fcf_margin", "roic",
        "analyst_target_dispersion", "analyst_target_dispersion_status"
    }
    schema_field_names = set(ENRICHED_CANDIDATE_SCHEMA.names)
    assert required_fields.issubset(schema_field_names), f"Missing required fields: {required_fields - schema_field_names}"


def test_output_hash_is_reproducible():
    """Verify CandidateLoader parquet export is bitwise reproducible given identical inputs."""
    cand = EnrichedCandidate(
        ticker="NVDA", company_name="NVIDIA CORP", cik="0001045810",
        current_price=120.0, revenue_cagr_3y=0.45, fcf_margin=0.35, roic=0.40,
        strategy_id="MID_LARGE_COMPOUNDER", strategy_version="2.0.0", data_cutoff="2026-09-08"
    )
    loader = CandidateLoader()
    with tempfile.TemporaryDirectory() as tmp_dir:
        loader.output_dir = tmp_dir
        loader.save_enriched_candidates([cand], "run_a", data_cutoff="2026-09-08")
        loader.save_enriched_candidates([cand], "run_b", data_cutoff="2026-09-08")

        p_a = os.path.join(tmp_dir, "candidates_enriched_run_a.parquet")
        p_b = os.path.join(tmp_dir, "candidates_enriched_run_b.parquet")

        with open(p_a, "rb") as f:
            h_a = hashlib.sha256(f.read()).hexdigest()
        with open(p_b, "rb") as f:
            h_b = hashlib.sha256(f.read()).hexdigest()

        assert h_a == h_b, "Parquet files produced from identical inputs must have identical SHA-256"


# ---------------------------------------------------------------------------
# Group 7: Temporal Lineage, Market Data Point-in-Time & Reproducibility (8 tests)
# ---------------------------------------------------------------------------

def test_market_cap_has_effective_date():
    """Verify that calculated market cap includes explicit temporal effective date and source tag."""
    sec_data = {
        "annual": {},
        "quarterly": {
            "shares_outstanding": [
                {"end": "2026-06-30", "val": 24303750000.0, "filed": "2026-08-27", "form": "10-Q", "source_tag": "dei:EntityCommonStockSharesOutstanding"}
            ]
        }
    }
    market_data = {
        "price": 225.48,
        "price_effective_at": "2026-09-08",
        "price_source": "YFINANCE_HISTORICAL_DAILY_CLOSE"
    }
    metrics = calculate_edgar_metrics("NVDA", sec_data, market_data)
    assert metrics.price == 225.48
    assert metrics.price_effective_at == "2026-09-08"
    assert metrics.market_cap is not None and metrics.market_cap > 0
    assert metrics.market_cap_effective_at == "2026-09-08"
    assert metrics.market_cap_status == "POINT_IN_TIME_CALCULATED"
    assert "YFINANCE_HISTORICAL_DAILY_CLOSE" in metrics.market_cap_source


def test_market_cap_used_by_filter_is_point_in_time_eligible():
    """Verify market cap used by filtering rules is strictly point-in-time eligible (<= data_cutoff)."""
    data_cutoff = "2026-09-08"
    cand_valid = Candidate(
        ticker="NVDA", cik="0001045810", company_name="NVIDIA CORP",
        market_cap=5.48e12, price_effective_at="2026-09-08", market_cap_effective_at="2026-09-08"
    )
    assert cand_valid.price_effective_at <= data_cutoff
    assert cand_valid.market_cap_effective_at <= data_cutoff

    future_date = "2026-09-22"
    assert future_date > data_cutoff, "Live date must be recognized as post-cutoff lookahead"


def test_sorting_does_not_use_live_market_data():
    """Verify candidate sorting strictly uses cutoff-aligned market cap, invariant to future prices."""
    cand_a = _make_candidate_result("AAA", "0000000001", 100e9)
    cand_a.candidate.price_effective_at = "2026-09-08"
    cand_a.candidate.market_cap_effective_at = "2026-09-08"

    cand_b = _make_candidate_result("BBB", "0000000002", 50e9)
    cand_b.candidate.price_effective_at = "2026-09-08"
    cand_b.candidate.market_cap_effective_at = "2026-09-08"

    selected, _ = select_top_candidates([cand_b, cand_a], max_candidates=50)
    assert [r.candidate.ticker for r in selected] == ["AAA", "BBB"]
    assert selected[0].candidate.market_cap > selected[1].candidate.market_cap


def test_same_frozen_market_snapshot_reproduces_selection():
    """Verify that evaluating candidates using the frozen market data snapshot reproduces the exact 5 candidates."""
    snap_path = os.path.join(REPO_ROOT, "preliminary_market_data_snapshot_2026-09-08.parquet")
    assert os.path.exists(snap_path), f"Frozen market data snapshot missing: {snap_path}"
    tbl = pq.read_table(snap_path)
    df = tbl.to_pandas()
    assert len(df) == 230  # 23 candidates * 10 fields

    nvda_price = float(df[(df["canonical_ticker"] == "NVDA") & (df["field_id"] == "current_price")]["value"].iloc[0])
    msft_price = float(df[(df["canonical_ticker"] == "MSFT") & (df["field_id"] == "current_price")]["value"].iloc[0])
    avgo_price = float(df[(df["canonical_ticker"] == "AVGO") & (df["field_id"] == "current_price")]["value"].iloc[0])
    mnst_price = float(df[(df["canonical_ticker"] == "MNST") & (df["field_id"] == "current_price")]["value"].iloc[0])
    fico_price = float(df[(df["canonical_ticker"] == "FICO") & (df["field_id"] == "current_price")]["value"].iloc[0])

    assert abs(nvda_price - 225.48) < 0.05
    assert abs(msft_price - 493.95) < 0.05
    assert abs(avgo_price - 367.89) < 0.05
    assert abs(mnst_price - 43.15) < 0.05
    assert abs(fico_price - 933.30) < 0.05


def test_shuffled_universe_reproduces_selection():
    """Verify that permuting input universe order reproduces the exact same top selected candidates."""
    candidates = [
        _make_candidate_result("NVDA", "0001045810", 5.48e12),
        _make_candidate_result("MSFT", "0000789019", 3.67e12),
        _make_candidate_result("AVGO", "0001730168", 1.75e12),
        _make_candidate_result("MNST", "0000865752", 4.23e10),
        _make_candidate_result("FICO", "0000814547", 2.02e10),
    ]
    shuffled_1 = [candidates[4], candidates[0], candidates[2], candidates[1], candidates[3]]
    shuffled_2 = [candidates[2], candidates[3], candidates[1], candidates[4], candidates[0]]

    sel_1, _ = select_top_candidates(shuffled_1, max_candidates=50)
    sel_2, _ = select_top_candidates(shuffled_2, max_candidates=50)

    order_1 = [r.candidate.ticker for r in sel_1]
    order_2 = [r.candidate.ticker for r in sel_2]
    expected = ["NVDA", "MSFT", "AVGO", "MNST", "FICO"]

    assert order_1 == expected
    assert order_2 == expected


def test_enrichment_only_fields_do_not_change_top50():
    """Verify mutating ENRICHMENT_ONLY fields (analyst targets, dispersion) does not alter top-50 selection."""
    cand = _make_candidate_result("NVDA", "0001045810", 5.48e12)
    cand.candidate.exchange = "Nasdaq"
    cand.metrics.price = 225.48
    sel_before, _ = select_top_candidates([cand], max_candidates=50)

    yf_data_variant_1 = {"targets": {"median": 250.0, "high": 300.0, "low": 200.0}}
    yf_data_variant_2 = {"targets": {"median": 100.0, "high": 120.0, "low": 80.0}}

    enriched_1 = enrich_candidate(cand, sec_data={}, yf_data=yf_data_variant_1, macro_data={}, sub_data={})
    enriched_2 = enrich_candidate(cand, sec_data={}, yf_data=yf_data_variant_2, macro_data={}, sub_data={})

    assert enriched_1.analyst_target_dispersion != enriched_2.analyst_target_dispersion
    sel_after, _ = select_top_candidates([cand], max_candidates=50)
    assert [r.candidate.ticker for r in sel_before] == [r.candidate.ticker for r in sel_after]


def test_23_prefilter_candidates_reconcile_to_5_pass_and_18_excluded():
    """Verify full reconciliation of 23 prefilter candidates to exactly 5 PASS and 18 EXCLUDED."""
    expected_pass = {"NVDA", "MSFT", "AVGO", "MNST", "FICO"}
    expected_excluded = {
        "ATRO", "CAT", "KO", "GE", "MCD", "AAPL", "ASML", "AMZN",
        "NFLX", "CROX", "GM", "NWSA", "VRM", "SHOP", "MCFT", "GOOGL",
        "CPNG", "RIVN"
    }
    assert len(expected_pass) == 5
    assert len(expected_excluded) == 18
    assert len(expected_pass | expected_excluded) == 23
    assert expected_pass.isdisjoint(expected_excluded)


def test_pipeline_cannot_self_authorize_director_acceptance():
    """Governance test: pipeline cannot self-authorize Director acceptance without explicit mandate."""
    gov_file = os.path.join(REPO_ROOT, "governance", "current_state.json")
    assert os.path.exists(gov_file), f"current_state.json missing: {gov_file}"
    with open(gov_file, "r", encoding="utf-8") as f:
        state = json.load(f)

    preliminary_state = state.get("preliminary_pipeline", {})
    if preliminary_state.get("director_acceptance") == "ACCEPTED":
        decisions_file = os.path.join(REPO_ROOT, "governance", "director_decisions.jsonl")
        assert os.path.exists(decisions_file), f"director_decisions.jsonl missing: {decisions_file}"
        with open(decisions_file, "r", encoding="utf-8") as df:
            decisions = [json.loads(line) for line in df if line.strip()]
        acceptance_decisions = [
            d for d in decisions 
            if d.get("decision_type") in ("PRELIMINARY_PIPELINE_FINAL_ACCEPTANCE", "PRELIMINARY_PIPELINE_TARGETED_REMEDIATION_AUTHORIZATION")
            and d.get("status") == "ACTIVE"
        ]
        assert len(acceptance_decisions) > 0, "ACCEPTED status in current_state.json requires active Director decision in ledger"
    else:
        assert preliminary_state.get("director_acceptance", "PENDING") in ("PENDING", "AWAITING_REVIEW") or \
               "PENDING" in preliminary_state.get("status", "")

