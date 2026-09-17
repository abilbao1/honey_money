# -*- coding: utf-8 -*-
"""Mandatory tests for Option C Incremental Cash Conversion Correction and Shadow.3 Manifest.

Validates:
1. test_incremental_cash_conversion_uses_adjusted_cfo_not_fcf
2. test_incremental_fcf_conversion_is_diagnostic_only
3. test_capex_does_not_enter_incremental_cash_conversion
4. test_negative_weighted_revenue_growth_blocks_score
5. test_small_weighted_revenue_growth_denominator_blocks_score
6. test_missing_cagr_windows_are_not_zero_imputed
7. test_available_cagr_window_weights_renormalize
8. test_option_c_correction_changes_no_unrelated_component
9. test_shadow_3_policy_contains_option_c_only
10. test_growth_policy_not_yet_implemented
11. test_cohort_4_not_selected_before_authorization
"""

import os
import json
import pytest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SEALS_DIR = os.path.join(BASE_DIR, "data", "seals")
POLICY_V2_PATH = os.path.join(BASE_DIR, "config", "policies", "fast_scoring_v2.json")


def _load_seal(filename: str) -> dict:
    path = os.path.join(SEALS_DIR, filename)
    assert os.path.exists(path), f"Seal file {filename} not found in {SEALS_DIR}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# -----------------------------------------------------------------------------
# 1. test_incremental_cash_conversion_uses_adjusted_cfo_not_fcf
# -----------------------------------------------------------------------------
def test_incremental_cash_conversion_uses_adjusted_cfo_not_fcf():
    """Verify that incremental_cash_conversion numerator uses adjusted CFO, not FCF."""
    doc = _load_seal("option_c_incremental_cash_conversion_correction.json")
    spec = doc["canonical_specifications"]["incremental_cash_conversion"]
    
    assert "delta_working_capital_adjusted_CFO" in spec["numerator"]
    assert "FCF" not in spec["numerator"]
    assert spec["scoring_status"] == "SCORING_COMPONENT"


# -----------------------------------------------------------------------------
# 2. test_incremental_fcf_conversion_is_diagnostic_only
# -----------------------------------------------------------------------------
def test_incremental_fcf_conversion_is_diagnostic_only():
    """Verify that incremental FCF conversion is retained strictly as diagnostic-only."""
    doc = _load_seal("option_c_incremental_cash_conversion_correction.json")
    spec = doc["canonical_specifications"]["incremental_fcf_conversion"]
    
    assert spec["status"] == "DIAGNOSTIC_ONLY"
    assert spec["scoring_contribution"] == 0.0
    assert spec["scoring_status"] == "DIAGNOSTIC_ONLY"


# -----------------------------------------------------------------------------
# 3. test_capex_does_not_enter_incremental_cash_conversion
# -----------------------------------------------------------------------------
def test_capex_does_not_enter_incremental_cash_conversion():
    """Verify that Capex is explicitly excluded from the incremental cash conversion formula."""
    doc = _load_seal("option_c_incremental_cash_conversion_correction.json")
    spec = doc["canonical_specifications"]["incremental_cash_conversion"]
    
    assert spec["capex_included"] is False
    assert "Capex" not in spec["formula"]
    assert "capex" not in spec["formula"].lower()


# -----------------------------------------------------------------------------
# 4. test_negative_weighted_revenue_growth_blocks_score
# -----------------------------------------------------------------------------
def test_negative_weighted_revenue_growth_blocks_score():
    """Verify that delta revenue <= 0 triggers NEGATIVE_REVENUE_GROWTH and blocks score (0 score, 0 coverage)."""
    doc = _load_seal("option_c_incremental_cash_conversion_correction.json")
    guards = doc["canonical_specifications"]["incremental_cash_conversion"]["validity_guards"]
    
    guard = guards["weighted_delta_revenue_le_0"]
    assert guard["status"] == "NEGATIVE_REVENUE_GROWTH"
    assert guard["contribution"] == 0.0
    assert guard["coverage"] == 0.0


# -----------------------------------------------------------------------------
# 5. test_small_weighted_revenue_growth_denominator_blocks_score
# -----------------------------------------------------------------------------
def test_small_weighted_revenue_growth_denominator_blocks_score():
    """Verify that |delta revenue| / base revenue < 0.05 triggers UNRELIABLE_GROWTH_DENOMINATOR."""
    doc = _load_seal("option_c_incremental_cash_conversion_correction.json")
    guards = doc["canonical_specifications"]["incremental_cash_conversion"]["validity_guards"]
    
    guard = guards["small_weighted_delta_revenue"]
    assert guard["status"] == "UNRELIABLE_GROWTH_DENOMINATOR"
    assert guard["contribution"] == 0.0
    assert guard["coverage"] == 0.0


# -----------------------------------------------------------------------------
# 6. test_missing_cagr_windows_are_not_zero_imputed
# -----------------------------------------------------------------------------
def test_missing_cagr_windows_are_not_zero_imputed():
    """Verify that missing CAGR windows are never zero-imputed in Policy shadow.3."""
    doc = _load_seal("fast_scoring_v2_shadow_3_candidate_manifest.json")
    treatment = doc["temporal_weighting_specification"]["cagr_formulation"]["missing_window_treatment"]
    
    assert treatment["zero_imputation_prohibited"] is True


# -----------------------------------------------------------------------------
# 7. test_available_cagr_window_weights_renormalize
# -----------------------------------------------------------------------------
def test_available_cagr_window_weights_renormalize():
    """Verify that CAGR span weights renormalize strictly across available windows."""
    doc = _load_seal("fast_scoring_v2_shadow_3_candidate_manifest.json")
    treatment = doc["temporal_weighting_specification"]["cagr_formulation"]["missing_window_treatment"]
    
    assert treatment["available_window_weight_sum_persisted"] is True
    assert "available_window_weight_sum" in treatment["renormalization_rule"]


# -----------------------------------------------------------------------------
# 8. test_option_c_correction_changes_no_unrelated_component
# -----------------------------------------------------------------------------
def test_option_c_correction_changes_no_unrelated_component():
    """Verify that Option C correction modifies only incremental conversion and preserves all other components."""
    doc = _load_seal("option_c_corrected_86_entity_results.json")
    invariants = doc["verification_invariants"]
    
    assert invariants["all_other_component_contributions_unchanged"] is True
    assert invariants["all_weights_unchanged"] is True
    assert invariants["all_curve_nodes_unchanged"] is True
    assert invariants["all_facts_unchanged"] is True
    
    # Check coverage delta is 0 for all 86 entities
    for e in doc["entities"]:
        assert e["coverage_delta"] == 0.0


# -----------------------------------------------------------------------------
# 9. test_shadow_3_policy_contains_option_c_only
# -----------------------------------------------------------------------------
def test_shadow_3_policy_contains_option_c_only():
    """Verify that shadow.3 candidate policy contains Option C only, rejecting A, B, D and deferring E."""
    doc = _load_seal("fast_scoring_v2_shadow_3_candidate_manifest.json")
    
    assert doc["policy_version"] == "2.0.0-shadow.3"
    assert doc["change_type"] == "RECENCY_WEIGHTED_HISTORY_POLICY"
    
    arch = doc["architecture_compatibility"]
    assert arch["candidate_methodology"] == "OPTION_C_RECENCY_WEIGHTED"
    assert set(arch["rejected_methodologies"]) == {"OPTION_A", "OPTION_B", "OPTION_D"}
    assert "OPTION_E_DECOUPLED_DURABILITY" in arch["deferred_methodologies"]


# -----------------------------------------------------------------------------
# 10. test_growth_policy_not_yet_implemented
# -----------------------------------------------------------------------------
def test_growth_policy_not_yet_implemented():
    """Verify that Growth director proposal is registered as proposal only and not yet implemented in code/policy."""
    doc = _load_seal("growth_dimension_director_proposal.json")
    
    assert doc["proposal_status"] == "DEFINED_NOT_IMPLEMENTED"
    assert doc["implementation_gate"] == "GROWTH_REDESIGN = DEFERRED_UNTIL_TEMPORAL_VALIDATION"
    
    # Verify that current fast_scoring_v2 policy still contains gross_profit_cagr (has not removed it yet)
    with open(POLICY_V2_PATH, "r", encoding="utf-8") as f:
        policy_v2 = json.load(f)
    
    dim2_comps = policy_v2["dimension_metric_weights"]["GROWTH_QUALITY_AND_PERSISTENCE"]
    assert "gross_profit_cagr" in dim2_comps, "Current policy must still contain gross_profit_cagr until temporal validation closes"
    assert "gross_margin_trend" not in dim2_comps, "gross_margin_trend must not be active in current frozen policy"


# -----------------------------------------------------------------------------
# 11. test_cohort_4_not_selected_before_authorization
# -----------------------------------------------------------------------------
def test_cohort_4_not_selected_before_authorization():
    """Verify that Cohort 4 protocol is a draft only and entity selection remains strictly not authorized."""
    doc = _load_seal("cohort_4_temporal_confirmatory_protocol_draft.json")
    
    assert doc["status"] == "PROTOCOL_DRAFT_AUTHORIZED_SELECTION_BLOCKED"
    auth = doc["selection_authorization"]
    assert auth["COHORT_4_SELECTION"] == "NOT_AUTHORIZED"
    assert auth["sample_size"] == 0
    assert len(auth["entities_selected"]) == 0
