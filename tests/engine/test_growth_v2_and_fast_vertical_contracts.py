# -*- coding: utf-8 -*-
"""Mandatory tests for Growth Candidate V2 and FAST Vertical Integration Contracts.

Enforces the 14 mandatory test gates:
1. test_growth_v2_weights_sum_to_one
2. test_growth_v2_revenue_curve_matches_director_nodes
3. test_growth_v2_preserves_margin_curve
4. test_growth_v2_preserves_incremental_cash_curve
5. test_growth_v2_preserves_persistence_curve
6. test_missing_gross_margin_weight_is_not_redistributed
7. test_raw_observed_is_primary
8. test_available_component_score_is_sensitivity_only
9. test_blocked_incremental_conversion_remains_null
10. test_growth_v2_changes_no_non_growth_component
11. test_routing_adapter_is_interface_only
12. test_routing_consumption_remains_disabled
13. test_fast_v1_fallback_is_preserved
14. test_cohort_4_selection_remains_blocked
"""

import os
import json
import pytest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SEALS_DIR = os.path.join(BASE_DIR, "data", "seals")
POLICY_V2_PATH = os.path.join(BASE_DIR, "config", "policies", "fast_scoring_v2.json")

from src.engine.scoring.growth_dimension_methodology_lab import (
    GROWTH_V2_INTERNAL_WEIGHTS,
    REVENUE_GROWTH_CURVE_V2,
    GROSS_MARGIN_TREND_CURVE,
    INCREMENTAL_CASH_CONVERSION_CURVE,
    PERSISTENCE_CURVE,
    interpolate_piecewise_linear,
    evaluate_growth_dimension_candidate_v2
)


def _load_seal(filename: str) -> dict:
    path = os.path.join(SEALS_DIR, filename)
    assert os.path.exists(path), f"Seal file {filename} not found in {SEALS_DIR}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def test_growth_v2_weights_sum_to_one():
    """Verify Candidate V2 internal weights: 0.30, 0.25, 0.30, 0.15 sum exactly to 1.00."""
    spec = _load_seal("growth_dimension_director_candidate_v2_specification.json")
    weights = spec["internal_weights"]
    
    assert weights["revenue_growth"] == 0.30
    assert weights["gross_margin_trend"] == 0.25
    assert weights["incremental_cash_conversion"] == 0.30
    assert weights["positive_revenue_growth_persistence"] == 0.15
    assert sum(weights.values()) == pytest.approx(1.00, abs=1e-6)
    
    assert GROWTH_V2_INTERNAL_WEIGHTS == weights
    assert sum(GROWTH_V2_INTERNAL_WEIGHTS.values()) == pytest.approx(1.00, abs=1e-6)


def test_growth_v2_revenue_curve_matches_director_nodes():
    """Verify Candidate V2 revenue_growth curve matches exact director nodes with upper bound 25%."""
    spec = _load_seal("growth_dimension_director_candidate_v2_specification.json")
    curve = spec["curves"]["revenue_growth"]
    
    expected_nodes = [
        [-0.05, 0.0],
        [0.0, 20.0],
        [0.03, 40.0],
        [0.06, 60.0],
        [0.10, 78.0],
        [0.15, 90.0],
        [0.25, 100.0]
    ]
    assert curve == expected_nodes
    
    assert interpolate_piecewise_linear(-0.10, REVENUE_GROWTH_CURVE_V2) == 0.0
    assert interpolate_piecewise_linear(-0.05, REVENUE_GROWTH_CURVE_V2) == 0.0
    assert interpolate_piecewise_linear(0.0, REVENUE_GROWTH_CURVE_V2) == 20.0
    assert interpolate_piecewise_linear(0.03, REVENUE_GROWTH_CURVE_V2) == 40.0
    assert interpolate_piecewise_linear(0.06, REVENUE_GROWTH_CURVE_V2) == 60.0
    assert interpolate_piecewise_linear(0.10, REVENUE_GROWTH_CURVE_V2) == 78.0
    assert interpolate_piecewise_linear(0.15, REVENUE_GROWTH_CURVE_V2) == 90.0
    assert interpolate_piecewise_linear(0.20, REVENUE_GROWTH_CURVE_V2) == pytest.approx(95.0, abs=1e-2)
    assert interpolate_piecewise_linear(0.25, REVENUE_GROWTH_CURVE_V2) == 100.0
    assert interpolate_piecewise_linear(0.40, REVENUE_GROWTH_CURVE_V2) == 100.0


def test_growth_v2_preserves_margin_curve():
    """Verify Candidate V2 preserves the authorized gross_margin_trend curve."""
    spec = _load_seal("growth_dimension_director_candidate_v2_specification.json")
    curve = spec["curves"]["gross_margin_trend"]
    
    expected_nodes = [
        [-3.0, 0.0],
        [-2.0, 15.0],
        [-1.0, 35.0],
        [0.0, 60.0],
        [0.5, 75.0],
        [1.0, 88.0],
        [2.0, 100.0]
    ]
    assert curve == expected_nodes
    assert GROSS_MARGIN_TREND_CURVE == [(n[0], n[1]) for n in expected_nodes]


def test_growth_v2_preserves_incremental_cash_curve():
    """Verify Candidate V2 preserves the authorized incremental_cash_conversion curve."""
    spec = _load_seal("growth_dimension_director_candidate_v2_specification.json")
    curve = spec["curves"]["incremental_cash_conversion"]
    
    expected_nodes = [
        [0.0, 0.0],
        [0.05, 15.0],
        [0.10, 30.0],
        [0.20, 50.0],
        [0.35, 70.0],
        [0.50, 85.0],
        [0.75, 100.0]
    ]
    assert curve == expected_nodes
    assert INCREMENTAL_CASH_CONVERSION_CURVE == [(n[0], n[1]) for n in expected_nodes]


def test_growth_v2_preserves_persistence_curve():
    """Verify Candidate V2 preserves the authorized persistence curve."""
    spec = _load_seal("growth_dimension_director_candidate_v2_specification.json")
    curve = spec["curves"]["positive_revenue_growth_persistence"]
    
    expected_nodes = [
        [0.0, 0.0],
        [0.25, 25.0],
        [0.50, 50.0],
        [0.75, 75.0],
        [1.0, 100.0]
    ]
    assert curve == expected_nodes
    assert PERSISTENCE_CURVE == [(n[0], n[1]) for n in expected_nodes]


def test_missing_gross_margin_weight_is_not_redistributed():
    """Verify that unallocated gross margin weight (0.25) is not redistributed to other components."""
    res = evaluate_growth_dimension_candidate_v2(
        annual_revenues=[100.0, 110.0, 120.0, 130.0, 140.0],
        annual_gross_profits=None,
        annual_adj_cfos=[15.0, 18.0, 21.0, 24.0, 27.0],
        annual_capex=[5.0, 5.0, 5.0, 5.0, 5.0]
    )
    
    assert res["unallocated_reporting_model_weight"] == 0.25
    c_gm = res["components"]["gross_margin_trend"]
    assert c_gm["status"] == "ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED"
    assert c_gm["score"] is None
    assert c_gm["contribution"] == 0.0
    assert c_gm["coverage"] == 0.0
    
    assert res["components"]["revenue_growth"]["weight"] == 0.30
    assert res["components"]["incremental_cash_conversion"]["weight"] == 0.30
    assert res["components"]["positive_revenue_growth_persistence"]["weight"] == 0.15
    assert res["validated_coverage_dim"] == pytest.approx(0.75, abs=1e-6)


def test_raw_observed_is_primary():
    """Verify raw_observed_growth_score is the primary unscaled score across all evaluated entities."""
    results = _load_seal("growth_dimension_candidate_v1_v2_results.json")
    table = results["comparison_table"]
    assert len(table) == 86
    
    for row in table:
        raw_score = row["candidate_v2_raw_observed_growth_score"]
        assert raw_score is not None
        assert 0.0 <= raw_score <= 100.0
        
        comps = row["components_v2"]
        contrib_sum = (
            comps["revenue_growth"]["contribution"] +
            comps["gross_margin_trend"]["contribution"] +
            comps["incremental_cash_conversion"]["contribution"] +
            comps["positive_revenue_growth_persistence"]["contribution"]
        )
        assert raw_score == pytest.approx(contrib_sum, abs=0.02)


def test_available_component_score_is_sensitivity_only():
    """Verify growth_score_on_available_components is strictly diagnostic sensitivity."""
    sens_doc = _load_seal("growth_dimension_reporting_model_sensitivity.json")
    disclosure = sens_doc["normative_disclosure"]
    
    assert disclosure["primary_metric"] == "candidate_v2_raw_observed_growth_score"
    assert disclosure["diagnostic_sensitivity"] == "candidate_v2_available_component_sensitivity"
    assert disclosure["unallocated_weight"] == 0.25
    
    res = evaluate_growth_dimension_candidate_v2(
        annual_revenues=[100.0, 110.0, 120.0, 130.0, 140.0],
        annual_gross_profits=None,
        annual_adj_cfos=[15.0, 18.0, 21.0, 24.0, 27.0]
    )
    assert res["growth_score_on_available_components"] == pytest.approx(
        round(res["raw_observed_growth_score"] / res["validated_coverage_dim"], 2),
        abs=0.05
    )


def test_blocked_incremental_conversion_remains_null():
    """Verify blocked incremental cash conversion receives score=null, contribution=0, coverage=0."""
    res_neg = evaluate_growth_dimension_candidate_v2(
        annual_revenues=[100.0, 90.0, 80.0, 70.0, 60.0],
        annual_gross_profits=[40.0, 36.0, 32.0, 28.0, 24.0],
        annual_adj_cfos=[15.0, 13.0, 11.0, 9.0, 7.0]
    )
    c_icc_neg = res_neg["components"]["incremental_cash_conversion"]
    assert c_icc_neg["status"] == "NEGATIVE_REVENUE_GROWTH"
    assert c_icc_neg["score"] is None
    assert c_icc_neg["contribution"] == 0.0
    assert c_icc_neg["coverage"] == 0.0

    res_mcft = evaluate_growth_dimension_candidate_v2(
        annual_revenues=[100.0, 110.0, 120.0, 130.0, 140.0],
        annual_gross_profits=[30.0, 33.0, 36.0, 39.0, 42.0],
        annual_adj_cfos=[15.0, 18.0, 21.0, 24.0, 27.0],
        ticker="MCFT",
        wc_distorted=True
    )
    c_icc_mcft = res_mcft["components"]["incremental_cash_conversion"]
    assert c_icc_mcft["status"] == "WORKING_CAPITAL_DISTORTED"
    assert c_icc_mcft["score"] is None
    assert c_icc_mcft["contribution"] == 0.0
    assert c_icc_mcft["coverage"] == 0.0


def test_growth_v2_changes_no_non_growth_component():
    """Verify Dimensions 1, 3, 4 are 100% invariant and untouched by Candidate V2."""
    with open(POLICY_V2_PATH, "r", encoding="utf-8") as f:
        official_policy = json.load(f)
    
    weights = official_policy["dimension_metric_weights"]
    assert "FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY" in weights
    assert "OPERATING_ECONOMICS_AND_VALUE_CAPTURE" in weights
    assert "GOVERNANCE_EXECUTION_AND_RISK" in weights
    
    diagnostics = _load_seal("growth_dimension_candidate_v2_component_diagnostics.json")
    c4 = diagnostics["criteria_evaluation"]["criterion_4_unrelated_components_unchanged"]
    assert c4["passed"] is True


def test_routing_adapter_is_interface_only():
    """Verify FAST routing adapter contract status is INTERFACE_ONLY."""
    contract = _load_seal("fast_routing_adapter_interface.json")
    assert contract["status"] == "INTERFACE_ONLY"
    assert "interface_definition" in contract


def test_routing_consumption_remains_disabled():
    """Verify routing and investment score consumptions are strictly DISABLED."""
    contract = _load_seal("fast_routing_adapter_interface.json")
    assert contract["routing_consumption"] == "DISABLED"
    assert contract["investment_score_consumption"] == "DISABLED"


def test_fast_v1_fallback_is_preserved():
    """Verify fast_fallback_and_rollback_contract preserves FAST v1 fallback."""
    contract = _load_seal("fast_fallback_and_rollback_contract.json")
    assert contract["fallback_rules"]["FAST_V1_FALLBACK"] == "PRESERVED"
    assert len(contract["fallback_rules"]["fallback_trigger_conditions"]) >= 3
    assert len(contract["fallback_rules"]["deterministic_rollback_procedure"]) >= 3


def test_cohort_4_selection_remains_blocked():
    """Verify Cohort 4 entity selection remains blocked and external anchor action is PENDING_USER."""
    checklist_path = os.path.join(SEALS_DIR, "cohort_4_external_anchor_activation_checklist.md")
    assert os.path.exists(checklist_path)
    with open(checklist_path, "r", encoding="utf-8") as f:
        text = f.read()
        
    assert "COHORT_4_SELECTION = BLOCKED_ONLY_BY_EXTERNAL_ANCHOR" in text
    assert "EXTERNAL_ANCHOR_ADMIN_ACTION = PENDING_USER" in text
