# -*- coding: utf-8 -*-
"""
test_cohort_5_confirmatory_validation.py
========================================
Comprehensive test suite validating the final confirmatory execution of Cohort 5.

Covers:
1.  test_cohort_5_triple_identity_gate_all_40_pass
2.  test_cohort_5_zero_overlap_with_126_prior_ciks
3.  test_cohort_5_all_40_securities_are_common_equity
4.  test_cohort_5_cryptographic_reproducibility
5.  test_cohort_5_temporal_stability_option_c
6.  test_cohort_5_growth_v2_gates
7.  test_cohort_5_xbrl_fact_audit
8.  test_cohort_5_shadow_integration_negative_isolation
9.  test_cohort_5_validation_verdict
10. test_cohort_5_activation_state_remains_shadow_only
"""

import os
import json
import pytest

SEALS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data", "seals"
)

def _load_seal(filename: str):
    path = os.path.join(SEALS_DIR, filename)
    assert os.path.exists(path), f"Artifact missing: {path}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def test_cohort_5_triple_identity_gate_all_40_pass():
    """1. Verify all 40 entities pass the 3 separated hard identity gates with 100% fidelity."""
    id_gate = _load_seal("cohort_5_identity_gate.json")
    assert id_gate["total_cohort_size"] == 40
    assert id_gate["verified_count"] == 40
    assert id_gate["blocked_count"] == 0
    assert id_gate["gate_results"]["LEGAL_ISSUER_IDENTITY"] == "40_OF_40"
    assert id_gate["gate_results"]["CANONICAL_SECURITY_IDENTITY"] == "40_OF_40"
    assert id_gate["gate_results"]["SUPPORTED_COMMON_EQUITY_ELIGIBILITY"] == "40_OF_40"
    assert id_gate["gate_results"]["IDENTITY_GATE_STATUS"] == "PASSED"

    for r in id_gate["results"]:
        assert r["is_valid"] is True
        assert r["legal_issuer_identity_gate"] == "PASS"
        assert r["canonical_security_identity_gate"] == "PASS"
        assert r["supported_common_equity_eligibility_gate"] == "PASS"
        assert r["blocking_reason"] is None

def test_cohort_5_zero_overlap_with_126_prior_ciks():
    """2. Verify 0 selected CIKs were previously observed (0 overlap with the 126 prior CIKs)."""
    sel = _load_seal("cohort_5_selection.json")
    excl = _load_seal("cohort_5_previous_cik_exclusion_manifest.json")
    
    selected_ciks = set(e["cik"] for e in sel["selected_entities"])
    assert len(selected_ciks) == 40
    
    excluded_ciks = set(excl["previously_observed_CIKs"])
    assert len(excluded_ciks) == 126
    
    overlap = selected_ciks & excluded_ciks
    assert len(overlap) == 0, f"Detected CIK overlap: {overlap}"

def test_cohort_5_all_40_securities_are_common_equity():
    """3. Verify all 40 resolved securities are supported common equity (zero warrants/units/rights)."""
    sec_res = _load_seal("cohort_5_security_resolution.json")
    assert sec_res["total_cohort_size"] == 40
    assert sec_res["resolved_common_equity_count"] == 40
    assert sec_res["ineligible_securities_count"] == 0
    
    for r in sec_res["resolution_records"]:
        assert r["security_type"] == "COMMON_EQUITY"
        assert r["common_equity_eligibility_status"] == "PASS"
        assert r["issuer_identity_status"] == "PASS"
        assert r["security_identity_status"] == "PASS"

def test_cohort_5_cryptographic_reproducibility():
    """4. Verify zero residual clean rerun reproducibility from raw SEC facts."""
    repro = _load_seal("cohort_5_reproducibility.json")
    assert repro["reproducibility_gate_status"] == "PASSED"
    assert repro["max_clean_rerun_difference"] <= 0.0001
    assert repro["total_entities_evaluated"] == 40
    for r in repro["audit_records"]:
        assert r["cryptographic_match"] is True
        assert r["score_difference"] <= 0.0001

def test_cohort_5_temporal_stability_option_c():
    """5. Verify Option C temporal stability gates (Spearman, Kendall, severe change rate, drift)."""
    temp = _load_seal("cohort_5_temporal_stability.json")
    assert temp["status"] == "TEMPORAL_STABILITY_VALIDATED"
    stats = temp["statistical_metrics"]
    assert stats["spearman_rank_correlation"] >= 0.85
    assert stats["kendall_tau_correlation"] >= 0.70
    assert stats["severe_change_rate"] <= 0.10
    assert stats["median_absolute_drift"] <= 5.0
    assert stats["median_rank_movement"] <= 4.0
    assert stats["p90_rank_movement"] <= 10.0

def test_cohort_5_growth_v2_gates():
    """6. Verify Growth V2 orthogonal behavior, dimension dispersion, and ceiling rate."""
    growth = _load_seal("cohort_5_growth_v2_validation.json")
    assert growth["status"] == "GROWTH_V2_VALIDATION_PASSED"
    dist = growth["dimension_distribution"]
    assert dist["std_dev"] >= 10.0
    assert dist["ceiling_rate"] <= 0.10
    
    gates = growth["protocol_gates"]
    assert gates["max_component_pair_abs_pearson"]["passed"] is True
    assert gates["max_component_pair_abs_pearson"]["observed"] <= 0.80

def test_cohort_5_xbrl_fact_audit():
    """7. Verify primary XBRL fact audit on 12-entity subsample across 19 concepts."""
    xbrl = _load_seal("cohort_5_xbrl_fact_audit.json")
    assert xbrl["audit_verdict"] in ["PASSED_SUBSAMPLE", "PASSED_WITH_DISCLOSURE_LIMITATIONS"]
    assert xbrl["subsample_size"] == 12
    assert xbrl["primary_concepts_audited_count"] == 19
    assert xbrl["total_facts_evaluated"] == 228
    assert xbrl["value_match_rate_among_compared"] == 1.0
    assert xbrl["unresolved_discrepancies_count"] == 0
    assert xbrl["material_mismatches_count"] == 0

def test_cohort_5_shadow_integration_negative_isolation():
    """8. Verify Shadow integration and strict zero-leakage negative isolation."""
    shadow = _load_seal("cohort_5_shadow_integration_audit.json")
    assert shadow["status"] == "SHADOW_INTEGRATION_VERIFIED"
    gates = shadow["negative_isolation_gates"]
    assert gates["shadow_events_generated"]["observed"] == 40
    assert gates["routing_consumption_events"]["observed"] == 0
    assert gates["investment_score_consumption_events"]["observed"] == 0
    assert gates["portfolio_optimizer_consumption_events"]["observed"] == 0
    assert gates["production_actionable_state"]["observed"] is False
    assert gates["fast_v1_fallback_preserved"]["observed"] is True

def test_cohort_5_validation_verdict():
    """9. Verify authoritative validation verdict and closure of analytical validation."""
    verdict = _load_seal("cohort_5_validation_verdict.json")
    assert verdict["validation_verdict"] == "SHADOW_4_COHORT_5_CONFIRMATORY_VALIDATION_PASSED_WITH_LIMITATIONS"
    assert verdict["readiness_status"] == "ANALYTICAL_VALIDATION_CLOSED_PROCEED_TO_ACTIVATION_DESIGN"
    assert verdict["is_final_planned_cohort"] is True

def test_cohort_5_activation_state_remains_shadow_only():
    """10. Verify production activation remains unauthorized and system remains in SHADOW_ONLY."""
    protocol = _load_seal("company_score_v2_shadow_4_cohort_5_confirmatory_protocol.json")
    posture = protocol["activation_policy_posture"]
    assert posture["state"] == "SHADOW_ONLY"
    assert posture["production_activation"] == "NOT_AUTHORIZED"
    assert posture["routing_consumption"] == "DISABLED"
    assert posture["investment_score_consumption"] == "DISABLED"
    assert posture["fast_v1_fallback"] == "AVAILABLE"
