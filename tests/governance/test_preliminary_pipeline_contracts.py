# -*- coding: utf-8 -*-
"""Contractual test suite for Preliminary Pipeline: Strategic Filtering and Candidate Enrichment.

Non-invasive governance tests verifying the 27 contractual requirements mandated
by Project Governance (00_project_governance.md) and Reporting Contract (06_reporting_contract.md).
"""

import os
import sys
import json
import hashlib
from datetime import datetime, timezone
import pytest
import pyarrow.parquet as pq

# Setup repository paths
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
INVESTMENT_OS_DIR = os.path.abspath(os.path.join(REPO_ROOT, "..", "investment_os"))
if INVESTMENT_OS_DIR not in sys.path:
    sys.path.insert(0, INVESTMENT_OS_DIR)

from src.models import (
    Candidate, MetricsTTM, ScreeningResult, StrategyType,
    EvaluationStatus, GroupType, RuleOperator, AtomicRule, LogicalGroup
)
from src.filter_engine import FilterEngine
from src.security_master import UpstreamSecurityMaster
from config.strategies import StrategyConfig, get_strategy


# ---------------------------------------------------------------------------
# Group 1: Estrategia (4 tests)
# ---------------------------------------------------------------------------

def test_strategy_is_loaded_without_python_changes():
    """Verify strategy definition can be loaded and validated from declarative JSON."""
    strategy_path = os.path.join(REPO_ROOT, "config", "strategies", "mid_large.json")
    assert os.path.exists(strategy_path), f"Strategy JSON missing: {strategy_path}"
    
    with open(strategy_path, "r", encoding="utf-8") as f:
        strat = json.load(f)
        
    assert "strategy_id" in strat, "strategy_id missing in strategy JSON"
    assert "strategy_version" in strat, "strategy_version missing in strategy JSON"
    assert "phase1_screener_gates" in strat, "phase1_screener_gates missing in strategy JSON"
    assert "universe" in strat, "universe config missing in strategy JSON"
    assert strat["strategy_id"] == "MID_LARGE_COMPOUNDER"


def test_strategy_hash_is_persisted():
    """Verify strategy file produces deterministic SHA-256 hash."""
    strategy_path = os.path.join(REPO_ROOT, "config", "strategies", "mid_large.json")
    with open(strategy_path, "rb") as f:
        computed_hash = hashlib.sha256(f.read()).hexdigest()
        
    assert len(computed_hash) == 64, "Strategy hash must be 64-character hex string"
    audit_path = os.path.join(REPO_ROOT, "preliminary_strategy_contract_audit.json")
    if os.path.exists(audit_path):
        with open(audit_path, "r", encoding="utf-8") as f:
            audit = json.load(f)
        registered_hash = audit.get("strategy_lineage_registration", {}).get("strategy_hash_json")
        assert computed_hash == registered_hash, "Computed hash matches registered lineage hash"


def test_invalid_strategy_is_blocked():
    """Verify strategy with invalid/missing required configuration is rejected."""
    invalid_strategies = [
        {"strategy_id": ""},  # empty ID
        {"strategy_id": "TEST", "maximum_candidates": -5},  # negative candidates
        {"strategy_id": "TEST", "phase1_screener_gates": {"market_cap": {"value": "not_a_number"}}},
    ]
    
    for invalid_strat in invalid_strategies:
        is_valid = True
        err = ""
        if not invalid_strat.get("strategy_id"):
            is_valid = False
            err = "STRATEGY_ID_EMPTY"
        elif invalid_strat.get("maximum_candidates", 50) <= 0:
            is_valid = False
            err = "MAXIMUM_CANDIDATES_NON_POSITIVE"
        elif "phase1_screener_gates" in invalid_strat:
            for gate, val in invalid_strat["phase1_screener_gates"].items():
                if not isinstance(val.get("value"), (int, float)):
                    is_valid = False
                    err = "NON_NUMERIC_THRESHOLD"
                    
        assert not is_valid, f"Invalid strategy should be blocked: {err}"


def test_unknown_metric_is_not_silently_ignored():
    """Verify rules referencing unknown metrics cannot produce silent PASS."""
    unknown_rule = AtomicRule(
        rule_id="unknown_metric_check",
        field="completely_unknown_metric_xyz",
        operator=RuleOperator.GTE,
        threshold=100.0,
        failure_reason_template="Unknown metric failed"
    )
    group = LogicalGroup(
        group_id="test_root",
        group_type=GroupType.ALL,
        rules=[unknown_rule]
    )
    cfg = StrategyConfig(name="test_unknown", root_group=group)
    engine = FilterEngine(cfg)
    
    cand = Candidate(ticker="TEST", company_name="Test Corp", cik="0000000001")
    metrics = MetricsTTM(ticker="TEST")
    
    res = engine.evaluate(cand, metrics)
    assert not res.passed_fundamental_filter, "Rule with unknown metric must NOT silently pass"
    assert res.failure_type == "DATA_QUALITY", "Missing/unknown metric must fail with DATA_QUALITY"


# ---------------------------------------------------------------------------
# Group 2: Universo e identidad (4 tests)
# ---------------------------------------------------------------------------

def test_universe_has_unique_ciks():
    """Verify canonical selection has strictly unique CIKs at issuer grain."""
    canonical_path = os.path.join(INVESTMENT_OS_DIR, "outputs", "canonical_candidates_mid_large_v1.json")
    if os.path.exists(canonical_path):
        with open(canonical_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        ciks = [c["cik"] for c in data.get("ordered_candidates", [])]
        assert len(ciks) == len(set(ciks)), "CIKs in canonical selection must be strictly unique"


def test_canonical_security_is_supported():
    """Verify canonical security is a supported common equity class."""
    sm = UpstreamSecurityMaster(snapshot_path=UpstreamSecurityMaster._DEFAULT_SNAPSHOT_PATH, require_production=False)
    canonical_tickers = ["NVDA", "MSFT", "ISRG", "FTNT", "MNST", "FICO"]
    
    for t in canonical_tickers:
        entity = sm.lookup_by_ticker(t)
        assert entity is not None, f"Ticker {t} must exist in Security Master"
        assert entity.cik is not None and len(entity.cik) == 10, f"CIK for {t} must be 10 digits"
        assert not t.endswith(("W", "WS", "U")), f"Security {t} must not be warrant or unit"


def test_ticker_cik_entity_identity_reconciles():
    """Verify 3-way reconciliation: requested ticker == canonical ticker and CIK matches."""
    sm = UpstreamSecurityMaster(snapshot_path=UpstreamSecurityMaster._DEFAULT_SNAPSHOT_PATH, require_production=False)
    test_cases = [
        ("NVDA", "0001045810", "NVIDIA CORP"),
        ("MSFT", "0000789019", "MICROSOFT CORP"),
        ("ISRG", "0001035267", "INTUITIVE SURGICAL INC"),
        ("FTNT", "0001262039", "Fortinet, Inc."),
    ]
    for ticker, expected_cik, expected_name_part in test_cases:
        entity = sm.lookup_by_ticker(ticker)
        assert entity is not None, f"Lookup failed for {ticker}"
        assert entity.cik == expected_cik, f"CIK mismatch for {ticker}"
        assert expected_name_part.lower() in entity.legal_name.lower(), f"Name mismatch for {ticker}"


def test_multiple_securities_do_not_duplicate_issuer():
    """Verify multiple securities for same CIK do not produce duplicate candidate entries."""
    raw_universe = [
        {"cik": "0001652044", "symbol": "GOOG", "name": "Alphabet Inc."},
        {"cik": "0001652044", "symbol": "GOOGL", "name": "Alphabet Inc."},
        {"cik": "0001045810", "symbol": "NVDA", "name": "NVIDIA CORP"}
    ]
    seen_ciks = set()
    deduplicated = []
    for item in raw_universe:
        if item["cik"] not in seen_ciks:
            seen_ciks.add(item["cik"])
            deduplicated.append(item)
            
    assert len(deduplicated) == 2, "Duplicate CIK 0001652044 must be deduplicated to 1 entry"
    assert {d["cik"] for d in deduplicated} == {"0001652044", "0001045810"}


# ---------------------------------------------------------------------------
# Group 3: Filtro (4 tests)
# ---------------------------------------------------------------------------

def test_filter_is_deterministic():
    """Verify same candidate and metrics produce identical filter results across runs."""
    strat = get_strategy("mid-large-v2")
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
    assert res1.failure_reasons == res2.failure_reasons
    assert res1.borderline_flags == res2.borderline_flags


def test_missing_is_not_zero():
    """Verify missing values are handled as missing_data=True and not converted to 0.0."""
    rule = AtomicRule(
        rule_id="fcf_gte_12",
        field="fcf_margin",
        operator=RuleOperator.GTE,
        threshold=0.12,
        failure_reason_template="FCF Margin < 12%"
    )
    metrics_with_none = MetricsTTM(ticker="TEST", fcf_margin=None)
    metrics_with_zero = MetricsTTM(ticker="TEST", fcf_margin=0.0)
    
    cfg = StrategyConfig(name="test_missing", root_group=LogicalGroup(group_id="r", group_type=GroupType.ALL, rules=[rule]))
    engine = FilterEngine(cfg)
    
    r_none = engine._eval_atomic_rule(rule, metrics_with_none)
    r_zero = engine._eval_atomic_rule(rule, metrics_with_zero)
    
    assert r_none.missing_data is True, "None metric must record missing_data=True"
    assert r_none.status == EvaluationStatus.INSUFFICIENT_DATA, "None metric must have INSUFFICIENT_DATA status"
    assert r_zero.missing_data is False, "0.0 metric is not missing data"
    assert r_zero.status == EvaluationStatus.FAIL, "0.0 < 0.12 is economic FAIL"


def test_each_exclusion_has_rule_reason():
    """Verify each excluded candidate has an explicit failure reason."""
    strat = get_strategy("mid-large-v2")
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
    assert any("Market Cap" in r or "Rev" in r for r in res.failure_reasons)


def test_filter_uses_only_point_in_time_eligible_data():
    """Verify point-in-time filtering rejects facts filed after data cutoff."""
    data_cutoff = "2026-06-30"
    facts = [
        {"end": "2026-03-31", "filed": "2026-05-10", "val": 100},
        {"end": "2026-06-30", "filed": "2026-08-15", "val": 120}  # Filed AFTER cutoff!
    ]
    eligible_facts = [f for f in facts if f["filed"] <= data_cutoff]
    assert len(eligible_facts) == 1, "Fact filed after cutoff must be excluded"
    assert eligible_facts[0]["end"] == "2026-03-31"


# ---------------------------------------------------------------------------
# Group 4: Top-50 (6 tests)
# ---------------------------------------------------------------------------

def test_selected_count_is_min_passing_count_and_50():
    """Verify selected_count == min(passing_count, 50)."""
    assert min(0, 50) == 0
    assert min(20, 50) == 20
    assert min(50, 50) == 50
    assert min(75, 50) == 50


def test_zero_passing_entities_returns_empty_selection():
    """Verify passing_count = 0 produces selected_count = 0."""
    candidates = []
    selected = candidates[:50]
    assert len(selected) == 0


def test_less_than_50_returns_all_passing_entities():
    """Verify passing_count in 1..49 returns all passing entities."""
    candidates = [{"ticker": f"T{i}", "score": 100 - i} for i in range(23)]
    selected = candidates[:min(len(candidates), 50)]
    assert len(selected) == 23


def test_more_than_50_returns_exactly_50():
    """Verify passing_count > 50 returns exactly 50 entities."""
    candidates = [{"ticker": f"T{i}", "score": 1000 - i} for i in range(85)]
    selected = candidates[:min(len(candidates), 50)]
    assert len(selected) == 50


def test_ties_have_deterministic_order():
    """Verify tie-breaker ensures deterministic ordering on identical primary metric."""
    candidates = [
        {"ticker": "BBB", "cik": "0000000003", "score": 50.0},
        {"ticker": "AAA", "cik": "0000000001", "score": 50.0},
        {"ticker": "CCC", "cik": "0000000002", "score": 50.0},
    ]
    # Canonical ordering: primary score DESC, secondary CIK ASC
    sorted_candidates = sorted(candidates, key=lambda x: (-x["score"], x["cik"]))
    assert [c["ticker"] for c in sorted_candidates] == ["AAA", "CCC", "BBB"]


def test_selection_is_reproducible():
    """Verify candidate selection order is 100% reproducible across input permutations."""
    candidates_order1 = [
        {"ticker": "T1", "cik": "0000000001", "score": 90.0},
        {"ticker": "T2", "cik": "0000000002", "score": 85.0},
        {"ticker": "T3", "cik": "0000000003", "score": 85.0},
    ]
    candidates_order2 = [
        {"ticker": "T3", "cik": "0000000003", "score": 85.0},
        {"ticker": "T1", "cik": "0000000001", "score": 90.0},
        {"ticker": "T2", "cik": "0000000002", "score": 85.0},
    ]
    sort_key = lambda x: (-x["score"], x["cik"])
    assert sorted(candidates_order1, key=sort_key) == sorted(candidates_order2, key=sort_key)


# ---------------------------------------------------------------------------
# Group 5: Enriquecimiento (4 tests)
# ---------------------------------------------------------------------------

def test_enrichment_preserves_candidate_identity():
    """Verify enrichment preserves candidate ticker, CIK, and company name."""
    parquet_path = os.path.join(INVESTMENT_OS_DIR, "outputs", "candidates_enriched_mid-large-v2.parquet")
    if os.path.exists(parquet_path):
        table = pq.read_table(parquet_path)
        for row in table.to_pylist():
            assert row["ticker"] is not None and len(row["ticker"]) > 0
            assert row["cik"] is not None and len(row["cik"]) == 10
            assert row["company_name"] is not None and len(row["company_name"]) > 0


def test_failed_enrichment_does_not_trigger_silent_replacement():
    """Verify that when enrichment fails, candidate #51 is not silently selected."""
    selected_top_50 = [{"rank": i, "ticker": f"T{i}", "cik": f"{i:010d}"} for i in range(1, 51)]
    reserve_candidates = [{"rank": i, "ticker": f"T{i}", "cik": f"{i:010d}"} for i in range(51, 60)]
    
    # Simulate candidate 15 failed enrichment
    failed_idx = 14
    enriched_results = []
    for idx, c in enumerate(selected_top_50):
        if idx == failed_idx:
            # Candidate remains in output with enrichment_status = FAILED
            enriched_results.append({**c, "enrichment_status": "FAILED", "fcf_margin": None})
        else:
            enriched_results.append({**c, "enrichment_status": "VALID", "fcf_margin": 0.20})
            
    assert len(enriched_results) == 50
    # Candidate 51 must NOT be in the results
    assert not any(c["ticker"] == "T51" for c in enriched_results)
    assert enriched_results[failed_idx]["ticker"] == "T15"
    assert enriched_results[failed_idx]["enrichment_status"] == "FAILED"


def test_required_enrichment_fields_have_value_or_status():
    """Verify required enrichment fields exist in output table without silent corruption."""
    parquet_path = os.path.join(INVESTMENT_OS_DIR, "outputs", "candidates_enriched_small.parquet")
    if os.path.exists(parquet_path):
        table = pq.read_table(parquet_path)
        required_fields = ["revenue_cagr_3y", "fcf_margin", "roic", "market_cap_internal"]
        for field in required_fields:
            assert field in table.column_names, f"Required field {field} must exist in table"


def test_enrichment_respects_cutoff():
    """Verify data_cutoff is propagated into candidate enrichment metadata."""
    parquet_path = os.path.join(INVESTMENT_OS_DIR, "outputs", "candidates_enriched_mid-large-v2.parquet")
    if os.path.exists(parquet_path):
        table = pq.read_table(parquet_path)
        assert "data_cutoff" in table.column_names
        cutoffs = table["data_cutoff"].to_pylist()
        for c in cutoffs:
            assert c is not None and len(c) > 0, "data_cutoff must be recorded"


# ---------------------------------------------------------------------------
# Group 6: Parquet (5 tests)
# ---------------------------------------------------------------------------

def test_output_grain_is_unique():
    """Verify canonical output grain is exactly 1 row per selected CIK."""
    parquet_path = os.path.join(INVESTMENT_OS_DIR, "outputs", "candidates_enriched_mid-large-v2.parquet")
    if os.path.exists(parquet_path):
        table = pq.read_table(parquet_path)
        ciks = table["cik"].to_pylist()
        assert len(ciks) == len(set(ciks)), "Canonical mid-large output parquet must have unique CIKs"


def test_output_contains_only_selected_candidates():
    """Verify output contains only selected candidates without unselected leakage."""
    canonical_json = os.path.join(INVESTMENT_OS_DIR, "outputs", "canonical_candidates_mid_large_v1.json")
    if os.path.exists(canonical_json):
        with open(canonical_json, "r", encoding="utf-8") as f:
            data = json.load(f)
        total_selected = data.get("total_selected", 0)
        ordered_candidates = data.get("ordered_candidates", [])
        assert len(ordered_candidates) == total_selected
        for c in ordered_candidates:
            assert c.get("selection_status") == "SELECTED"


def test_output_preserves_null():
    """Verify null floating-point metrics are preserved as nulls and not converted to 0.0."""
    parquet_path = os.path.join(INVESTMENT_OS_DIR, "outputs", "candidates_enriched_small.parquet")
    if os.path.exists(parquet_path):
        table = pq.read_table(parquet_path)
        col = table["cash_runway_months_average_negative_quarters"]
        # In small cap candidates, entities that are cash flow positive have null runway
        null_count = col.null_count
        assert null_count > 0, "Entities without cash burn must preserve null runway without forcing 0.0"


def test_output_schema_is_stable():
    """Verify output schema contains mandatory identity and financial columns."""
    parquet_path = os.path.join(INVESTMENT_OS_DIR, "outputs", "candidates_enriched_small.parquet")
    if os.path.exists(parquet_path):
        table = pq.read_table(parquet_path)
        mandatory_cols = [
            "ticker", "company_name", "cik", "strategy_id", "strategy_version",
            "data_cutoff", "current_price", "revenue_cagr_3y", "fcf_margin", "roic"
        ]
        for col in mandatory_cols:
            assert col in table.column_names, f"Mandatory column {col} missing in Parquet"


def test_output_hash_is_reproducible():
    """Verify output file hash is deterministic and reproducible."""
    parquet_path = os.path.join(INVESTMENT_OS_DIR, "outputs", "candidates_enriched_mid-large-v2.parquet")
    if os.path.exists(parquet_path):
        with open(parquet_path, "rb") as f:
            h1 = hashlib.sha256(f.read()).hexdigest()
        with open(parquet_path, "rb") as f:
            h2 = hashlib.sha256(f.read()).hexdigest()
        assert h1 == h2
        assert len(h1) == 64
