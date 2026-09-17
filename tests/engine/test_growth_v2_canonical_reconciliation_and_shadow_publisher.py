# -*- coding: utf-8 -*-
"""Mandatory tests for Growth V2 Canonical Population Reconciliation and FAST Shadow Publisher.

Validates the 15 mandatory test gates:
1. test_design_cohort_matches_canonical_five
2. test_each_cik_belongs_to_one_cohort
3. test_growth_evaluation_contains_86_unique_ciks
4. test_noncanonical_entities_are_excluded
5. test_incremental_cash_status_counts_reconcile
6. test_incremental_cash_available_count_is_consistent
7. test_primary_correlation_uses_valid_metrics_only
8. test_blocked_raw_values_do_not_enter_primary_correlation
9. test_growth_methodology_is_not_recalibrated
10. test_coverage_contract_has_no_unauthorized_thresholds
11. test_shadow_publisher_is_shadow_only
12. test_shadow_publisher_cannot_feed_routing
13. test_shadow_publisher_cannot_feed_investment_score
14. test_shadow_4_draft_changes_only_growth_and_policy_version
15. test_cohort_4_selection_remains_blocked
"""

import os
import json
import pytest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SEALS_DIR = os.path.join(BASE_DIR, "data", "seals")

from src.engine.scoring.fast_shadow_result_publisher import FASTShadowResultPublisher
from src.engine.scoring.growth_dimension_methodology_lab import GROWTH_V2_INTERNAL_WEIGHTS


def _load_seal(filename: str) -> dict:
    path = os.path.join(SEALS_DIR, filename)
    assert os.path.exists(path), f"Seal file {filename} not found in {SEALS_DIR}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# -----------------------------------------------------------------------------
# 1. test_design_cohort_matches_canonical_five
# -----------------------------------------------------------------------------
def test_design_cohort_matches_canonical_five():
    """Verify DESIGN cohort contains exactly MSFT, FTNT, FICO, MNST, MCFT (N=5)."""
    doc = _load_seal("growth_v2_canonical_population_reconciliation.json")
    design_entities = [e["ticker"] for e in doc["canonical_entities"] if e["canonical_cohort"] == "DESIGN"]
    
    assert len(design_entities) == 5
    assert sorted(design_entities) == sorted(["FTNT", "MSFT", "FICO", "MNST", "MCFT"])


# -----------------------------------------------------------------------------
# 2. test_each_cik_belongs_to_one_cohort
# -----------------------------------------------------------------------------
def test_each_cik_belongs_to_one_cohort():
    """Verify 1 CIK = 1 cohort, no duplicate CIKs across the 86 canonical entities."""
    doc = _load_seal("growth_v2_canonical_population_reconciliation.json")
    entities = doc["canonical_entities"]
    
    ciks = [e["cik"] for e in entities]
    assert len(ciks) == 86
    assert len(set(ciks)) == 86
    
    allowed_cohorts = {"DESIGN", "COHORT_1", "COHORT_2", "COHORT_3"}
    for e in entities:
        assert e["canonical_cohort"] in allowed_cohorts


# -----------------------------------------------------------------------------
# 3. test_growth_evaluation_contains_86_unique_ciks
# -----------------------------------------------------------------------------
def test_growth_evaluation_contains_86_unique_ciks():
    """Verify canonical Growth V2 evaluation contains exactly 86 unique CIKs."""
    results = _load_seal("growth_v2_canonical_86_results.json")
    items = results["results"]
    
    assert len(items) == 86
    ciks = [r["cik"] for r in items]
    assert len(set(ciks)) == 86


# -----------------------------------------------------------------------------
# 4. test_noncanonical_entities_are_excluded
# -----------------------------------------------------------------------------
def test_noncanonical_entities_are_excluded():
    """Verify non-canonical entities (e.g. GOOGL, AMZN) are excluded and audited."""
    recon = _load_seal("growth_v2_canonical_population_reconciliation.json")
    audit = recon["non_canonical_audit"]
    
    for item in audit:
        assert item["status"] == "NON_CANONICAL_ENTITY"
        assert item["excluded_from_growth_diagnostics"] is True
        
    results = _load_seal("growth_v2_canonical_86_results.json")
    result_tickers = [r["ticker"] for r in results["results"]]
    assert "GOOGL" not in result_tickers
    assert "AMZN" not in result_tickers


# -----------------------------------------------------------------------------
# 5. test_incremental_cash_status_counts_reconcile
# -----------------------------------------------------------------------------
def test_incremental_cash_status_counts_reconcile():
    """Verify valid_count + blocked_count + missing_count + not_applicable_count == 86."""
    doc = _load_seal("growth_v2_incremental_cash_status_reconciliation.json")
    counts = doc["mutually_exclusive_counts"]
    
    total = (
        counts["valid_count"] +
        counts["blocked_count"] +
        counts["missing_count"] +
        counts["not_applicable_count"]
    )
    assert total == 86
    assert counts["total_count"] == 86


# -----------------------------------------------------------------------------
# 6. test_incremental_cash_available_count_is_consistent
# -----------------------------------------------------------------------------
def test_incremental_cash_available_count_is_consistent():
    """Verify available_count == valid_count + blocked_count and accounts for all 86."""
    doc = _load_seal("growth_v2_incremental_cash_status_reconciliation.json")
    counts = doc["mutually_exclusive_counts"]
    avail = doc["availability_reconciliation"]["available_count"]
    
    assert avail == counts["valid_count"] + counts["blocked_count"]
    assert avail + counts["missing_count"] + counts["not_applicable_count"] == 86


# -----------------------------------------------------------------------------
# 7. test_primary_correlation_uses_valid_metrics_only
# -----------------------------------------------------------------------------
def test_primary_correlation_uses_valid_metrics_only():
    """Verify primary independence correlation uses metric_status = VALID pairs only."""
    doc = _load_seal("growth_v2_valid_only_correlation_audit.json")
    gm_icc = doc["correlation_pairs"]["gross_margin_trend_vs_incremental_cash_conversion"]
    
    primary = gm_icc["primary_valid_only_independence"]
    # Valid only N must be 41
    assert primary["pairwise_N_valid_only"] == 41
    # Pearson raw valid only must be ~0.1134 (NOT 0.9999)
    assert primary["pearson_raw_valid_only"] == pytest.approx(0.1134, abs=0.01)
    assert primary["pearson_scored_valid_only"] == pytest.approx(0.2092, abs=0.01)
    assert primary["independence_verdict"] == "ORTHOGONAL_CONFIRMED"


# -----------------------------------------------------------------------------
# 8. test_blocked_raw_values_do_not_enter_primary_correlation
# -----------------------------------------------------------------------------
def test_blocked_raw_values_do_not_enter_primary_correlation():
    """Verify blocked raw values (such as KWR with UNRELIABLE_GROWTH_DENOMINATOR) are segregated."""
    doc = _load_seal("growth_v2_valid_only_correlation_audit.json")
    gm_icc = doc["correlation_pairs"]["gross_margin_trend_vs_incremental_cash_conversion"]
    diag = gm_icc["diagnostic_all_computable_guard_audit"]
    
    assert "KWR" in diag["excluded_tickers"]
    assert diag["excluded_due_to_status"] == 17
    # All computable raw Pearson is contaminated by KWR raw ratio
    assert diag["pearson_raw_all_computable"] == pytest.approx(0.9999, abs=0.001)


# -----------------------------------------------------------------------------
# 9. test_growth_methodology_is_not_recalibrated
# -----------------------------------------------------------------------------
def test_growth_methodology_is_not_recalibrated():
    """Verify Growth V2 weights and methodology were not altered in response to results."""
    status_doc = _load_seal("growth_v2_director_acceptance_status.json")
    assert status_doc["acceptance_status"] == "GROWTH_V2 = APPROVED_FOR_INTEGRATION_IN_NEXT_SHADOW_POLICY"
    assert status_doc["recalibration_authorized"] is False
    
    # Internal weights remain exactly 0.30, 0.25, 0.30, 0.15
    assert GROWTH_V2_INTERNAL_WEIGHTS == {
        "revenue_growth": 0.30,
        "gross_margin_trend": 0.25,
        "incremental_cash_conversion": 0.30,
        "positive_revenue_growth_persistence": 0.15
    }


# -----------------------------------------------------------------------------
# 10. test_coverage_contract_has_no_unauthorized_thresholds
# -----------------------------------------------------------------------------
def test_coverage_contract_has_no_unauthorized_thresholds():
    """Verify unauthorized 65%/70% thresholds are replaced by UNDEFINED_PENDING_ACTIVATION_POLICY."""
    cov = _load_seal("fast_coverage_contract_corrected.json")
    thresh = cov["policy_thresholds"]
    
    assert thresh["valuation_minimum_validated_coverage"] == "UNDEFINED_PENDING_ACTIVATION_POLICY"
    assert thresh["ranking_minimum_validated_coverage"] == "UNDEFINED_PENDING_ACTIVATION_POLICY"
    assert cov["threshold_governance"]["threshold_enforcement_active"] is False


# -----------------------------------------------------------------------------
# 11. test_shadow_publisher_is_shadow_only
# -----------------------------------------------------------------------------
def test_shadow_publisher_is_shadow_only():
    """Verify FASTShadowResultPublisher is configured strictly for SHADOW_ONLY mode."""
    publisher = FASTShadowResultPublisher()
    assert publisher.publisher_mode == "SHADOW_ONLY"
    assert publisher.production_actionable is False


# -----------------------------------------------------------------------------
# 12. test_shadow_publisher_cannot_feed_routing
# -----------------------------------------------------------------------------
def test_shadow_publisher_cannot_feed_routing():
    """Verify FASTShadowResultPublisher strictly blocks routing consumption."""
    publisher = FASTShadowResultPublisher()
    assert publisher.routing_consumption == "DISABLED"
    with pytest.raises(RuntimeError, match="Routing consumption is DISABLED"):
        publisher.route_to_deep_track()


# -----------------------------------------------------------------------------
# 13. test_shadow_publisher_cannot_feed_investment_score
# -----------------------------------------------------------------------------
def test_shadow_publisher_cannot_feed_investment_score():
    """Verify FASTShadowResultPublisher strictly blocks Investment Score consumption."""
    publisher = FASTShadowResultPublisher()
    assert publisher.investment_score_consumption == "DISABLED"
    with pytest.raises(RuntimeError, match="Investment Score consumption is DISABLED"):
        publisher.route_to_investment_score()


# -----------------------------------------------------------------------------
# 14. test_shadow_4_draft_changes_only_growth_and_policy_version
# -----------------------------------------------------------------------------
def test_shadow_4_draft_changes_only_growth_and_policy_version():
    """Verify fast_shadow_4_composition_draft_manifest combines Shadow.3 + Growth V2 with other dimensions invariant."""
    draft = _load_seal("fast_shadow_4_composition_draft_manifest.json")
    
    assert draft["fast_scoring_policy_version"] == "2.0.0-shadow.4-draft"
    assert draft["status"] == "COMPOSITION_ONLY_NOT_EXECUTED"
    assert draft["execution_authorization"] == "NOT_AUTHORIZED"
    
    comps = draft["composition_components"]
    assert comps["temporal_policy"]["history_window_method"] == "OPTION_C_RECENCY_WEIGHTED"
    assert comps["growth_dimension"]["version"] == "GROWTH_DIRECTOR_CANDIDATE_V2"
    assert "100% UNCHANGED" in comps["preserved_dimensions"]["DIMENSION_1_FINANCIAL_HEALTH"]
    assert "100% UNCHANGED" in comps["preserved_dimensions"]["DIMENSION_3_OPERATING_ECONOMICS"]
    assert "100% UNCHANGED" in comps["preserved_dimensions"]["DIMENSION_4_GOVERNANCE_EXECUTION"]


# -----------------------------------------------------------------------------
# 15. test_cohort_4_selection_remains_blocked
# -----------------------------------------------------------------------------
def test_cohort_4_selection_remains_blocked():
    """Verify Cohort 4 entity selection remains strictly blocked pending remote anchor verification."""
    chk_path = os.path.join(SEALS_DIR, "cohort_4_external_anchor_activation_checklist.md")
    assert os.path.exists(chk_path)
    with open(chk_path, "r", encoding="utf-8") as f:
        text = f.read()
        
    assert "COHORT_4_SELECTION = BLOCKED_ONLY_BY_EXTERNAL_ANCHOR" in text
    assert "EXTERNAL_ANCHOR_ADMIN_ACTION = PENDING_USER" in text
