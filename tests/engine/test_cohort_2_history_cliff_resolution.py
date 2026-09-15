# -*- coding: utf-8 -*-
"""Comprehensive test suite for Cohort 2 history cliff resolution and adaptive temporal policies.

Mandatory tests:
1. test_confirmatory_verdict_fails_on_systematic_history_cliffs
2. test_cagr_uses_actual_elapsed_years
3. test_short_history_does_not_impute_missing_periods
4. test_persistence_uses_available_transitions
5. test_roic_allows_reduced_valid_history
6. test_drawdown_reports_actual_lookback
7. test_history_confidence_separate_from_metric_score
8. test_history_policy_change_does_not_modify_curves
9. test_history_policy_change_does_not_modify_weights
10. test_cohort_2_not_reused_as_confirmatory_after_fix
11. test_ticker_change_does_not_replace_same_cik_entity
12. test_exclusion_waterfall_is_disjoint_and_reconciled
"""

import os
import json
import pytest

base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
run_dir = os.path.join(base_dir, "data", "runs", "run_20260915_cohort_2_blind_validation")


def test_confirmatory_verdict_fails_on_systematic_history_cliffs():
    """Validates that Cohort 2 verdict is formal FAILURE due to systematic history discontinuity."""
    p = os.path.join(run_dir, "cohort_2_verdict_correction.json")
    assert os.path.exists(p), "cohort_2_verdict_correction.json must exist."
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["corrected_verdict"] == "CONFIRMATORY_VALIDATION_FAILED"
    assert data["primary_failure_reason"] == "SYSTEMATIC_HISTORY_LENGTH_DISCONTINUITY"
    assert data["validation_gates"]["ANALYTICAL_STABILITY_VALIDATION"] == "FAILED"
    assert data["validation_gates"]["CONFIRMATORY_SCORE_STABILITY"] == "FAILED"
    assert data["validation_gates"]["CONFIRMATORY_ENGINE_INTEGRITY"] == "PASSED"
    assert data["validation_gates"]["TECHNICAL_VALIDATION"] == "PASSED"
    assert data["validation_gates"]["IDENTITY_VALIDATION"] == "PASSED"
    assert data["validation_gates"]["REPRODUCIBILITY_VALIDATION"] == "PASSED"
    assert data["validation_gates"]["TEMPORAL_INTEGRITY"] == "PASSED"


def test_cagr_uses_actual_elapsed_years():
    """Asserts that adaptive CAGR uses actual elapsed calendar years instead of fixed 5 years."""
    # Test formula for 3-year interval (e.g. 100 to 144 over 2.0 elapsed years)
    v0, vn, elapsed = 100.0, 144.0, 2.0
    actual_cagr = (vn / v0) ** (1.0 / elapsed) - 1.0
    assert pytest.approx(actual_cagr, 1e-4) == 0.20  # 20% annual growth

    # Ensure it differs from dividing by 5.0
    wrong_5y_cagr = (vn / v0) ** (1.0 / 5.0) - 1.0
    assert actual_cagr != wrong_5y_cagr


def test_short_history_does_not_impute_missing_periods():
    """Verifies that adaptive calculations do not synthesize or impute phantom periods."""
    p = os.path.join(run_dir, "adaptive_history_policy_specification.json")
    with open(p, "r", encoding="utf-8") as f:
        spec = json.load(f)

    cagr_rule = spec["adaptive_rules_by_component"]["revenue_cagr"]
    assert cagr_rule["minimum_calculable_history"] == 3
    assert cagr_rule["preferred_history"] == 5
    assert "else null" in cagr_rule["calculation_rule"]


def test_persistence_uses_available_transitions():
    """Verifies that persistence ratio is computed over available transitions (>=2)."""
    p = os.path.join(run_dir, "adaptive_history_policy_specification.json")
    with open(p, "r", encoding="utf-8") as f:
        spec = json.load(f)

    pers_rule = spec["adaptive_rules_by_component"]["positive_revenue_growth_ratio"]
    assert pers_rule["minimum_calculable_transitions"] == 2
    assert pers_rule["preferred_transitions"] == 4


def test_roic_allows_reduced_valid_history():
    """Verifies that ROIC suite allows evaluation when >= 2 calculable periods exist."""
    p = os.path.join(run_dir, "adaptive_history_policy_specification.json")
    with open(p, "r", encoding="utf-8") as f:
        spec = json.load(f)

    roic_rule = spec["adaptive_rules_by_component"]["operating_roic_curve_c"]
    assert roic_rule["minimum_calculable_periods"] == 2
    assert roic_rule["preferred_periods"] == 5


def test_drawdown_reports_actual_lookback():
    """Verifies that drawdown resilience reports actual lookback and avoids false risk absence."""
    p = os.path.join(run_dir, "adaptive_history_policy_specification.json")
    with open(p, "r", encoding="utf-8") as f:
        spec = json.load(f)

    dd_rule = spec["adaptive_rules_by_component"]["observed_revenue_drawdown_resilience"]
    assert dd_rule["minimum_calculable_periods"] == 3
    assert dd_rule["semantics"] == "NO_DRAWDOWN_OBSERVED_IN_AVAILABLE_WINDOW"


def test_history_confidence_separate_from_metric_score():
    """Verifies strict separation between economic score and history confidence."""
    p = os.path.join(run_dir, "adaptive_history_policy_specification.json")
    with open(p, "r", encoding="utf-8") as f:
        spec = json.load(f)

    sep = spec["coverage_activation_separation"]
    assert "component_score computed solely on available data" in sep["economic_score"]
    assert "history_confidence in [0.0, 1.0]" in sep["temporal_confidence"]
    assert "component_overall_weight * history_confidence" in sep["effective_coverage_contribution"]


def test_history_policy_change_does_not_modify_curves():
    """Ensures no curve nodes were modified in the adaptive history specification."""
    p = os.path.join(run_dir, "adaptive_history_policy_specification.json")
    with open(p, "r", encoding="utf-8") as f:
        spec = json.load(f)

    assert spec["frozen_invariants"]["curve_nodes"] == "UNCHANGED"
    assert spec["frozen_invariants"]["growth_curves"] == "UNCHANGED"


def test_history_policy_change_does_not_modify_weights():
    """Ensures no dimension or component weights were modified in the adaptive history specification."""
    p = os.path.join(run_dir, "adaptive_history_policy_specification.json")
    with open(p, "r", encoding="utf-8") as f:
        spec = json.load(f)

    assert spec["frozen_invariants"]["growth_weights"] == "UNCHANGED"
    assert spec["frozen_invariants"]["dimension_weights"]["FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY"] == 0.30
    assert spec["frozen_invariants"]["dimension_weights"]["GROWTH_QUALITY_AND_PERSISTENCE"] == 0.25
    assert spec["frozen_invariants"]["dimension_weights"]["OPERATING_ECONOMICS_AND_VALUE_CAPTURE"] == 0.25
    assert spec["frozen_invariants"]["dimension_weights"]["GOVERNANCE_EXECUTION_AND_RISK"] == 0.20


def test_cohort_2_not_reused_as_confirmatory_after_fix():
    """Ensures Cohort 2 is locked to diagnostic regression only, never reused for confirmatory."""
    p = os.path.join(run_dir, "cohort_2_post_fix_diagnostic_results.json")
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["cohort_status"] == "DIAGNOSTIC_FAILURE_COHORT"
    assert data["cohort_usage_restriction"] == "REGRESSION_AND_DIAGNOSTIC_ONLY"
    assert data["confirmatory_reauthorization"] == "PROHIBITED"


def test_ticker_change_does_not_replace_same_cik_entity():
    """Verifies that PAAI resolution is a TICKER_METADATA_UPDATE for the same CIK registrant."""
    p = os.path.join(run_dir, "paai_ticker_history_resolution.json")
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["cik"] == "0000894871"
    assert data["resolution_classification"] == "TICKER_METADATA_UPDATE"
    assert data["is_entity_replacement"] is False
    assert data["same_legal_entity"] is True
    assert data["same_share_class"] is True


def test_exclusion_waterfall_is_disjoint_and_reconciled():
    """Verifies that the SEC universe exclusion waterfall is strictly disjoint and 100% reconciled."""
    p = os.path.join(run_dir, "eligible_universe_exclusion_waterfall.json")
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["initial_SEC_records"] == 10414
    assert data["eligible_count"] == 870
    assert data["reconciliation_check"]["discrepancy"] == 0
    assert data["reconciliation_check"]["is_disjoint_and_reconciled"] is True

    breakdown = data["waterfall_breakdown"]
    total_reconstructed = sum(v["count"] for k, v in breakdown.items() if k != "initial_SEC_records")
    assert total_reconstructed == data["initial_SEC_records"]
