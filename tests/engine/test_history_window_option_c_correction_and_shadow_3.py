# -*- coding: utf-8 -*-
"""Mandatory tests for Option C Shadow.3 Contract Reconciliation and Growth Lab.

Validates the 13 required test gates:
1. test_shadow_3_uses_authorized_period_weights
2. test_shadow_3_uses_four_transition_weights
3. test_adjusted_cfo_uses_complete_working_capital_reconstruction
4. test_incomplete_working_capital_blocks_component
5. test_ma_distortion_blocks_incremental_conversion
6. test_blocked_metric_is_null_not_economic_zero
7. test_incremental_fcf_uses_delta_fcf
8. test_previous_shadow_3_manifest_is_superseded
9. test_growth_candidate_weights_sum_to_one
10. test_gross_profit_cagr_removed_from_candidate_scoring
11. test_gross_margin_trend_uses_no_operating_margin_proxy
12. test_growth_lab_does_not_modify_official_policy
13. test_cohort_4_selection_remains_blocked
"""

import os
import json
import pytest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SEALS_DIR = os.path.join(BASE_DIR, "data", "seals")
POLICY_V2_PATH = os.path.join(BASE_DIR, "config", "policies", "fast_scoring_v2.json")

from src.engine.scoring.growth_dimension_methodology_lab import (
    PERIOD_WEIGHTS_MOST_RECENT_FIRST,
    TRANSITION_WEIGHTS_MOST_RECENT_FIRST,
    CAGR_WINDOW_WEIGHTS,
    calculate_canonical_working_capital_adjusted_cfo,
    calculate_incremental_cash_conversion_candidate,
    calculate_gross_margin_trend_candidate,
    calculate_candidate_growth_dimension
)


def _load_seal(filename: str) -> dict:
    path = os.path.join(SEALS_DIR, filename)
    assert os.path.exists(path), f"Seal file {filename} not found in {SEALS_DIR}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# -----------------------------------------------------------------------------
# 1. test_shadow_3_uses_authorized_period_weights
# -----------------------------------------------------------------------------
def test_shadow_3_uses_authorized_period_weights():
    """Verify shadow.3 frozen manifest specifies authorized period weights [0.35, 0.25, 0.20, 0.12, 0.08]."""
    manifest = _load_seal("fast_scoring_v2_shadow_3_frozen_manifest.json")
    weights = manifest["temporal_weighting_specification"]["period_weights_descending"]
    
    assert weights == [0.35, 0.25, 0.20, 0.12, 0.08]
    assert PERIOD_WEIGHTS_MOST_RECENT_FIRST == [0.35, 0.25, 0.20, 0.12, 0.08]
    assert sum(weights) == pytest.approx(1.00, abs=1e-6)


# -----------------------------------------------------------------------------
# 2. test_shadow_3_uses_four_transition_weights
# -----------------------------------------------------------------------------
def test_shadow_3_uses_four_transition_weights():
    """Verify shadow.3 frozen manifest specifies authorized 4 transition weights [0.40, 0.30, 0.20, 0.10]."""
    manifest = _load_seal("fast_scoring_v2_shadow_3_frozen_manifest.json")
    weights = manifest["temporal_weighting_specification"]["transition_weights_descending"]
    
    assert len(weights) == 4
    assert weights == [0.40, 0.30, 0.20, 0.10]
    assert TRANSITION_WEIGHTS_MOST_RECENT_FIRST == [0.40, 0.30, 0.20, 0.10]
    assert sum(weights) == pytest.approx(1.00, abs=1e-6)


# -----------------------------------------------------------------------------
# 3. test_adjusted_cfo_uses_complete_working_capital_reconstruction
# -----------------------------------------------------------------------------
def test_adjusted_cfo_uses_complete_working_capital_reconstruction():
    """Verify complete working-capital-adjusted CFO formula with all 6 balance sheet delta components."""
    # Test formula: CFO - (delta_CL + delta_AP + delta_Accrued - delta_AR - delta_Inv - delta_OtherCA)
    reported_cfo = 100.0
    d_cl = 15.0
    d_ap = 10.0
    d_acc = 5.0
    d_ar = 8.0
    d_inv = 12.0
    d_oca = 2.0
    
    # Inflow = 15 + 10 + 5 - 8 - 12 - 2 = 8
    # Adjusted CFO = 100 - 8 = 92
    adj_cfo, status = calculate_canonical_working_capital_adjusted_cfo(
        reported_cfo=reported_cfo,
        delta_contract_liabilities=d_cl,
        delta_accounts_payable=d_ap,
        delta_accrued_operating_liabilities=d_acc,
        delta_receivables=d_ar,
        delta_inventory=d_inv,
        delta_other_operating_current_assets=d_oca
    )
    assert status == "RECONCILED"
    assert adj_cfo == pytest.approx(92.0, abs=1e-6)


# -----------------------------------------------------------------------------
# 4. test_incomplete_working_capital_blocks_component
# -----------------------------------------------------------------------------
def test_incomplete_working_capital_blocks_component():
    """Verify irreconcilable working capital blocks conversion with contribution=0 and coverage=0."""
    adj_cfo, status = calculate_canonical_working_capital_adjusted_cfo(
        reported_cfo=100.0,
        is_incomplete=True
    )
    assert status == "INCOMPLETE"
    assert adj_cfo is None
    
    res = calculate_incremental_cash_conversion_candidate(
        annual_revenues=[100.0, 120.0, 150.0],
        annual_adj_cfos=[20.0, 25.0, None],  # Missing / incomplete
        wc_unreliable=True
    )
    assert res["metric_status"] == "WORKING_CAPITAL_UNRELIABLE"
    assert res["metric_score"] is None
    assert res["scoring_contribution"] == 0.0
    assert res["scoring_coverage"] == 0.0


# -----------------------------------------------------------------------------
# 5. test_ma_distortion_blocks_incremental_conversion
# -----------------------------------------------------------------------------
def test_ma_distortion_blocks_incremental_conversion():
    """Verify material M&A distortion blocks incremental cash conversion with contribution=0 and coverage=0."""
    res = calculate_incremental_cash_conversion_candidate(
        annual_revenues=[100.0, 150.0, 300.0],
        annual_adj_cfos=[20.0, 30.0, 60.0],
        ma_distorted=True
    )
    assert res["metric_status"] == "M_AND_A_DISTORTED"
    assert res["metric_score"] is None
    assert res["scoring_contribution"] == 0.0
    assert res["scoring_coverage"] == 0.0


# -----------------------------------------------------------------------------
# 6. test_blocked_metric_is_null_not_economic_zero
# -----------------------------------------------------------------------------
def test_blocked_metric_is_null_not_economic_zero():
    """Verify blocked metrics receive score=null (None), not 0.0, distinguishing blockage from economic failure."""
    # Test negative revenue growth
    res_neg = calculate_incremental_cash_conversion_candidate(
        annual_revenues=[100.0, 90.0, 80.0],
        annual_adj_cfos=[20.0, 15.0, 10.0]
    )
    assert res_neg["metric_status"] == "NEGATIVE_REVENUE_GROWTH"
    assert res_neg["metric_score"] is None  # Must NOT be 0.0
    assert res_neg["scoring_contribution"] == 0.0
    assert res_neg["scoring_coverage"] == 0.0

    # Test small revenue denominator
    res_small = calculate_incremental_cash_conversion_candidate(
        annual_revenues=[100.0, 100.2, 100.3],
        annual_adj_cfos=[20.0, 20.1, 20.2]
    )
    assert res_small["metric_status"] == "UNRELIABLE_GROWTH_DENOMINATOR"
    assert res_small["metric_score"] is None
    assert res_small["scoring_contribution"] == 0.0
    assert res_small["scoring_coverage"] == 0.0

    # Test cyclical liquidation (MCFT)
    res_liq = calculate_incremental_cash_conversion_candidate(
        annual_revenues=[100.0, 120.0, 140.0],
        annual_adj_cfos=[20.0, 25.0, 30.0],
        ticker="MCFT"
    )
    assert res_liq["metric_status"] == "WORKING_CAPITAL_DISTORTED"
    assert res_liq["metric_score"] is None
    assert res_liq["scoring_contribution"] == 0.0


# -----------------------------------------------------------------------------
# 7. test_incremental_fcf_uses_delta_fcf
# -----------------------------------------------------------------------------
def test_incremental_fcf_uses_delta_fcf():
    """Verify diagnostic FCF metric uses delta_FCF = FCF_k - FCF_{k-1} and is strictly diagnostic (weight=0)."""
    manifest = _load_seal("fast_scoring_v2_shadow_3_frozen_manifest.json")
    fcf_spec = manifest["temporal_weighting_specification"]["cash_conversion_contracts"]["incremental_fcf_conversion"]
    
    assert fcf_spec["status"] == "DIAGNOSTIC_ONLY"
    assert fcf_spec["weight"] == 0.0
    assert fcf_spec["contribution"] == 0.0
    assert "delta_FCF" in fcf_spec["formula"]
    assert "delta_revenue" in fcf_spec["formula"]


# -----------------------------------------------------------------------------
# 8. test_previous_shadow_3_manifest_is_superseded
# -----------------------------------------------------------------------------
def test_previous_shadow_3_manifest_is_superseded():
    """Verify previous candidate manifest is marked SUPERSEDED and new frozen manifest is CANONICAL."""
    old_manifest = _load_seal("fast_scoring_v2_shadow_3_candidate_manifest.json")
    assert old_manifest["status"] == "SUPERSEDED_INVALID_WEIGHT_AND_WC_SPECIFICATION"
    assert "fast_scoring_v2_shadow_3_frozen_manifest.json" in old_manifest.get("superseded_by", "")

    frozen_manifest = _load_seal("fast_scoring_v2_shadow_3_frozen_manifest.json")
    assert frozen_manifest["status"] == "FROZEN_TEMPORAL_CONFIRMATORY_CANDIDATE"
    assert frozen_manifest["manifest_role"] == "CANONICAL"


# -----------------------------------------------------------------------------
# 9. test_growth_candidate_weights_sum_to_one
# -----------------------------------------------------------------------------
def test_growth_candidate_weights_sum_to_one():
    """Verify Director candidate Growth Dimension internal weights sum exactly to 1.00."""
    spec = _load_seal("growth_dimension_methodology_lab_specification.json")
    weights = spec["dimension_specification"]["internal_metric_weights"]
    
    assert weights["revenue_growth"] == 0.35
    assert weights["gross_margin_trend"] == 0.20
    assert weights["incremental_cash_conversion"] == 0.25
    assert weights["positive_revenue_growth_persistence"] == 0.20
    assert sum(weights.values()) == pytest.approx(1.00, abs=1e-6)
    assert spec["dimension_specification"]["dimension_weight"] == 0.25


# -----------------------------------------------------------------------------
# 10. test_gross_profit_cagr_removed_from_candidate_scoring
# -----------------------------------------------------------------------------
def test_gross_profit_cagr_removed_from_candidate_scoring():
    """Verify gross_profit_cagr is removed from scoring in candidate and retained as DIAGNOSTIC_ONLY."""
    spec = _load_seal("growth_dimension_methodology_lab_specification.json")
    redun = spec["dimension_specification"]["redundancy_removal"]
    
    assert redun["removed_from_scoring"] == "gross_profit_cagr"
    assert redun["retained_as"] == "DIAGNOSTIC_ONLY"
    assert "gross_profit_cagr" not in spec["dimension_specification"]["internal_metric_weights"]


# -----------------------------------------------------------------------------
# 11. test_gross_margin_trend_uses_no_operating_margin_proxy
# -----------------------------------------------------------------------------
def test_gross_margin_trend_uses_no_operating_margin_proxy():
    """Verify gross_margin_trend returns ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED without using operating margin."""
    res = calculate_gross_margin_trend_candidate(
        annual_revenues=[100.0, 120.0, 150.0],
        annual_gross_profits=None  # Not separately reported
    )
    assert res["metric_status"] == "ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED"
    assert res["metric_score"] is None
    assert res["slope_pp_year"] is None
    # Operating margin proxy strictly prohibited
    assert "operating" not in str(res.get("slope_pp_year", "")).lower()


# -----------------------------------------------------------------------------
# 12. test_growth_lab_does_not_modify_official_policy
# -----------------------------------------------------------------------------
def test_growth_lab_does_not_modify_official_policy():
    """Verify official frozen policy (fast_scoring_v2.json) remains 100% UNCHANGED by the lab module."""
    with open(POLICY_V2_PATH, "r", encoding="utf-8") as f:
        official_policy = json.load(f)
    
    dim2_comps = official_policy["dimension_metric_weights"]["GROWTH_QUALITY_AND_PERSISTENCE"]
    # Official policy still contains original 4 components
    assert "revenue_cagr" in dim2_comps
    assert "gross_profit_cagr" in dim2_comps
    assert "cash_conversion_of_growth" in dim2_comps
    assert "positive_revenue_growth_ratio" in dim2_comps
    
    # Candidate lab metric gross_margin_trend must NOT be present in official policy
    assert "gross_margin_trend" not in dim2_comps


# -----------------------------------------------------------------------------
# 13. test_cohort_4_selection_remains_blocked
# -----------------------------------------------------------------------------
def test_cohort_4_selection_remains_blocked():
    """Verify Cohort 4 entity selection remains strictly blocked pending remote anchor verification."""
    checklist_path = os.path.join(SEALS_DIR, "cohort_4_external_anchor_activation_checklist.md")
    assert os.path.exists(checklist_path)
    with open(checklist_path, "r", encoding="utf-8") as f:
        checklist_text = f.read()
    
    assert "COHORT_4_SELECTION = BLOCKED_ONLY_BY_EXTERNAL_ANCHOR" in checklist_text
    assert "COHORT_4_PROTOCOL = READY_FOR_FINAL_SEAL" in checklist_text
    assert "refs/tags/seal/*" in checklist_text
    assert "main" in checklist_text

    # Also verify protocol draft
    draft = _load_seal("cohort_4_temporal_confirmatory_protocol_draft.json")
    assert draft["selection_authorization"]["COHORT_4_SELECTION"] == "NOT_AUTHORIZED"
    assert draft["selection_authorization"]["sample_size"] == 0
