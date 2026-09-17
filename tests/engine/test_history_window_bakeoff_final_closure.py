# -*- coding: utf-8 -*-
"""Mandatory tests for History Window Bake-off Final Closure.

Validates:
1. test_incremental_cash_conversion_not_replaced_by_cash_conversion
2. test_option_c_incremental_conversion_preserves_guards
3. test_option_c_spearman_uses_option_c_scores
4. test_option_a_and_c_rank_inputs_are_separately_hashed
5. test_pooled_results_are_secondary_diagnostic_only
6. test_option_d_excessive_smoothing_is_reported
7. test_option_e_downstream_change_is_reported
8. test_confirmatory_execution_remains_blocked
"""

import os
import json
import pytest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SEALS_DIR = os.path.join(BASE_DIR, "data", "seals")


def _load_seal(filename: str) -> dict:
    path = os.path.join(SEALS_DIR, filename)
    assert os.path.exists(path), f"Seal file {filename} not found in {SEALS_DIR}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# -----------------------------------------------------------------------------
# 1. test_incremental_cash_conversion_not_replaced_by_cash_conversion
# -----------------------------------------------------------------------------
def test_incremental_cash_conversion_not_replaced_by_cash_conversion():
    """Verify that incremental_cash_conversion (cash_conversion_of_growth) is separated from cash_conversion."""
    audit = _load_seal("history_window_option_c_component_contract_final_audit.json")
    contracts = audit["separated_component_contracts"]
    
    assert "working_capital_adjusted_cash_conversion" in contracts
    assert "cash_conversion_of_growth" in contracts
    
    cc = contracts["working_capital_adjusted_cash_conversion"]
    inc_cc = contracts["cash_conversion_of_growth"]
    
    # Assert formulas and denominators are distinct
    assert "operating_income" in cc["option_c_cash_conversion_formula"]
    assert "delta_revenue" in inc_cc["option_c_incremental_cash_conversion_formula"]
    assert cc["option_c_cash_conversion_formula"] != inc_cc["option_c_incremental_cash_conversion_formula"]
    
    # Assert prior defect documented
    defect = audit["prior_audit_defect"]
    assert defect["verdict"] == "OPTION_C_RESULTS = INVALID_COMPONENT_CONTRACT_MUTATION"


# -----------------------------------------------------------------------------
# 2. test_option_c_incremental_conversion_preserves_guards
# -----------------------------------------------------------------------------
def test_option_c_incremental_conversion_preserves_guards():
    """Verify that incremental cash conversion strictly preserves the 4 mandatory guards."""
    audit = _load_seal("history_window_option_c_component_contract_final_audit.json")
    inc_cc = audit["separated_component_contracts"]["cash_conversion_of_growth"]
    guards = inc_cc["validity_guards"]
    
    guard_ids = {g["guard_id"] for g in guards}
    assert "NON_POSITIVE_GROWTH" in guard_ids
    assert "UNRELIABLE_DENOMINATOR" in guard_ids
    assert "WORKING_CAPITAL_DISTORTION" in guard_ids
    assert "M_AND_A_DISTORTION" in guard_ids
    
    # Verify that only VALID status can score
    assert "Only VALID status can receive scoring points" in inc_cc["scoring_rule"]


# -----------------------------------------------------------------------------
# 3. test_option_c_spearman_uses_option_c_scores
# -----------------------------------------------------------------------------
def test_option_c_spearman_uses_option_c_scores():
    """Verify that Option C Spearman is calculated from dedicated Option C scores, not reusing A."""
    rec = _load_seal("history_window_option_c_spearman_input_reconciliation.json")
    integrity = rec["array_integrity_audit"]
    
    # Assert separate array object
    assert integrity["shared_array_object"] is False
    
    # Verify that Spearman values of C diverge from A across cohorts
    divergence = rec["correlation_divergence_summary"]
    for cohort_key in ["COHORT_1_EXPLORATORY", "COHORT_2_DIAGNOSTIC_FAILURE", "COHORT_3_DIAGNOSTIC_HISTORY_WINDOW"]:
        stat = divergence[cohort_key]
        assert stat["option_A_spearman"] != stat["option_C_spearman"]
        assert stat["spearman_divergence"] > 0.0


# -----------------------------------------------------------------------------
# 4. test_option_a_and_c_rank_inputs_are_separately_hashed
# -----------------------------------------------------------------------------
def test_option_a_and_c_rank_inputs_are_separately_hashed():
    """Verify that all 4 Spearman score arrays have distinct SHA-256 hashes."""
    rec = _load_seal("history_window_option_c_spearman_input_reconciliation.json")
    integrity = rec["array_integrity_audit"]
    
    h4a = integrity["option_a_spearman_input_hash_4p"]
    h5a = integrity["option_a_spearman_input_hash_5p"]
    h4c = integrity["option_c_spearman_input_hash_4p"]
    h5c = integrity["option_c_spearman_input_hash_5p"]
    
    for h in [h4a, h5a, h4c, h5c]:
        assert isinstance(h, str) and len(h) == 64
        
    assert len({h4a, h5a, h4c, h5c}) == 4, "All 4 input hashes must be mutually unique"
    assert integrity["all_hashes_distinct"] is True


# -----------------------------------------------------------------------------
# 5. test_pooled_results_are_secondary_diagnostic_only
# -----------------------------------------------------------------------------
def test_pooled_results_are_secondary_diagnostic_only():
    """Verify that pooled Spearman is categorized strictly as secondary diagnostic."""
    metrics = _load_seal("history_window_bakeoff_final_metrics.json")
    framework = metrics["epistemological_framework"]
    
    assert framework["POOLED_RESULTS"] == "SECONDARY_DIAGNOSTIC_ONLY"
    
    # Verify that multi-cohort evaluation covers all 8 diagnostic criteria per option
    evals = metrics["options_multi_cohort_evaluation"]
    required_criteria = [
        "cohort_consistency",
        "worst_cohort_result",
        "largest_window_change",
        "severe_change_count",
        "shock_responsiveness",
        "recovery_responsiveness",
        "cycle_retention",
        "short_history_comparability"
    ]
    for opt_key, opt_data in evals.items():
        for crit in required_criteria:
            assert crit in opt_data, f"Criterion {crit} missing from {opt_key}"


# -----------------------------------------------------------------------------
# 6. test_option_d_excessive_smoothing_is_reported
# -----------------------------------------------------------------------------
def test_option_d_excessive_smoothing_is_reported():
    """Verify that Option D is rejected due to excessive smoothing."""
    verdicts = _load_seal("history_window_option_eligibility_final_verdict.json")["final_option_verdicts"]
    
    assert verdicts["OPTION_D"]["verdict"] == "OPTION_REJECTED_EXCESSIVE_SMOOTHING"
    assert "smoothing" in verdicts["OPTION_D"]["justification"].lower()


# -----------------------------------------------------------------------------
# 7. test_option_e_downstream_change_is_reported
# -----------------------------------------------------------------------------
def test_option_e_downstream_change_is_reported():
    """Verify that Option E is eligible but flagged with architectural change and high downstream impact."""
    verdicts = _load_seal("history_window_option_eligibility_final_verdict.json")["final_option_verdicts"]
    opt_e = verdicts["OPTION_E"]
    
    assert opt_e["verdict"] == "OPTION_ELIGIBLE_FOR_CONFIRMATORY_TEST"
    assert opt_e["OPTION_E_REQUIRES_ARCHITECTURAL_CHANGE"] is True
    assert opt_e["OPTION_E_DOWNSTREAM_IMPACT"] == "HIGH"


# -----------------------------------------------------------------------------
# 8. test_confirmatory_execution_remains_blocked
# -----------------------------------------------------------------------------
def test_confirmatory_execution_remains_blocked():
    """Verify that confirmatory execution remains strictly blocked pending remote verification."""
    verdict_doc = _load_seal("history_window_option_eligibility_final_verdict.json")
    states = verdict_doc["system_states"]
    
    assert states["PROTECTED_REMOTE_ANCHOR"] == "PENDING_EFFECTIVE_VERIFICATION"
    assert states["CONFIRMATORY_EXECUTION"] == "BLOCKED"
    assert states["COHORT_4"] == "NOT_AUTHORIZED"
    assert states["HISTORY_WINDOW_POLICY_SELECTION"] == "NOT_AUTHORIZED"
    assert states["GROWTH_REDESIGN"] == "DEFERRED"
