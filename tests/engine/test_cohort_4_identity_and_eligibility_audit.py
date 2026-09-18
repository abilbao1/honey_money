# -*- coding: utf-8 -*-
"""
test_cohort_4_identity_and_eligibility_audit.py
===============================================
Comprehensive test suite validating the closed contractual identity, eligibility,
and reporting reconciliation audit for Cohort 4.

Covers the 12 contractual specifications:
1.  test_opln_identity_tuple_is_canonical
2.  test_vrmww_security_class_is_explicit
3.  test_non_common_equity_cannot_pass_eligibility
4.  test_same_cik_does_not_imply_same_security_class
5.  test_all_40_selected_securities_match_cutoff_identity
6.  test_display_rank_is_not_confused_with_score_rank
7.  test_score_rank_is_descending
8.  test_temporal_rank_arrays_use_explicit_convention
9.  test_gate_table_contains_all_observed_values
10. test_xbrl_not_disclosed_is_not_numeric_match
11. test_identity_false_negative_fails_confirmatory_validation
12. test_production_activation_remains_unauthorized
"""

import os
import json
import pytest

SEALS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data", "seals"
)

def _load_json(filename: str):
    path = os.path.join(SEALS_DIR, filename)
    assert os.path.exists(path), f"Artifact missing: {path}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def test_opln_identity_tuple_is_canonical():
    """1. Reconcile OPLN: verify canonical CIK 0001395942, OPENLANE, Inc., and REPORTING_ERROR_ONLY classification."""
    data = _load_json("cohort_4_opln_identity_reconciliation.json")
    assert data["selected_CIK"] == "0001395942"
    assert data["selected_ticker"] == "OPLN"
    assert data["SEC_legal_name"] == "OPENLANE, Inc."
    assert data["security_master_ticker"] == "OPLN"
    assert data["security_type"] == "COMMON_EQUITY"
    assert data["exchange"] == "NYSE"
    assert data["share_class"] == "Common Stock"
    assert data["metric_pack_CIK"] == "0001395942"
    assert data["companyfacts_CIK"] == "0001395942"
    assert data["filing_CIK"] == "0001395942"
    assert data["identity_gate_result"] == "PASS"
    assert data["classification"] == "REPORTING_ERROR_ONLY"
    
    # Verify OppFi was never in underlying artifacts
    oppfi_info = data["audit_proof"]["oppfi_inc_registry_facts"]
    assert oppfi_info["oppfi_present_in_selection"] is False
    assert oppfi_info["oppfi_present_in_results"] is False
    assert oppfi_info["oppfi_facts_scored"] is False

def test_vrmww_security_class_is_explicit():
    """2. Reconcile VRMWW: audit title, security_type, common_stock_ticker, warrant_ticker, and share class."""
    data = _load_json("cohort_4_vrmww_security_class_reconciliation.json")
    assert data["selected_ticker"] == "VRMWW"
    assert data["selected_CIK"] == "0001580864"
    assert data["legal_entity"] == "Vroom, Inc."
    assert data["security_type"] == "EQUITY_WARRANT"
    assert data["common_stock_ticker"] == "VRM"
    assert data["warrant_ticker"] == "VRMWW"
    assert data["share_class"] == "WARRANT"
    assert "warrant" in data["title_of_security"].lower()

def test_non_common_equity_cannot_pass_eligibility():
    """3. Verify non-common equity cannot pass eligibility gate."""
    data = _load_json("cohort_4_vrmww_security_class_reconciliation.json")
    assert data["common_equity_eligible"] is False
    assert data["non_common_equity_exclusion_result"] == "FAILED_GATE"
    assert data["ELIGIBILITY_GATE"] == "FAILED"
    assert data["SECURITY_IDENTITY"] == "WRONG_CLASS"

def test_same_cik_does_not_imply_same_security_class():
    """4. Sharing CIK with underlying issuer does not imply eligible share class."""
    data = _load_json("cohort_4_vrmww_security_class_reconciliation.json")
    assert data["same_CIK"] is True
    assert data["same_share_class"] is False
    assert data["ENTITY_IDENTITY"] == "SAME_ISSUER"
    assert data["SECURITY_IDENTITY"] == "WRONG_CLASS"

def test_all_selected_ciks_match_legal_issuer_identity():
    """5a. Decoupled test 1: verify all 40 selected CIKs match SEC legal issuer identity (40/40 PASS)."""
    data = _load_json("cohort_4_full_security_identity_audit.json")
    records = data["audit_records"]
    assert len(records) == 40
    assert data["summary"]["total_audited_securities"] == 40
    for r in records:
        assert r["active_at_cutoff"] is True
        assert r["selection_identity_match"] is True
        assert r["score_identity_match"] is True

def test_all_selected_securities_match_canonical_security_identity():
    """5b. Decoupled test 2: verify canonical security match fails historically (VRMWW selected instead of canonical VRM)."""
    data = _load_json("cohort_4_full_security_identity_audit.json")
    records = data["audit_records"]
    vrmww_records = [r for r in records if r["reported_ticker"] == "VRMWW"]
    assert len(vrmww_records) == 1
    assert vrmww_records[0]["canonical_ticker_at_cutoff"] == "VRM"
    assert data["summary"]["identity_gate_status"] == "FAILED"

def test_all_selected_securities_are_supported_common_equity():
    """5c. Decoupled test 3: verify common equity eligibility (39/40 pass, 1 fails because VRMWW is an EQUITY_WARRANT)."""
    data = _load_json("cohort_4_full_security_identity_audit.json")
    records = data["audit_records"]
    eligible_records = [r for r in records if r["common_equity_eligible"] is True]
    ineligible_records = [r for r in records if r["common_equity_eligible"] is False]
    
    assert len(eligible_records) == 39
    assert len(ineligible_records) == 1
    assert ineligible_records[0]["reported_ticker"] == "VRMWW"
    assert ineligible_records[0]["security_type"] == "EQUITY_WARRANT"
    assert ineligible_records[0]["identity_audit_status"] == "FAIL_INELIGIBLE_SECURITY_CLASS"
    assert data["summary"]["common_equity_eligible_count"] == 39
    assert data["summary"]["ineligible_security_count"] == 1

def test_display_rank_is_not_confused_with_score_rank():
    """6. Disentangle selection_order from score_rank_descending."""
    data = _load_json("cohort_4_rank_column_reconciliation.json")
    table = data["reconciled_40_results"]
    assert len(table) == 40
    
    # Verify highest score entity is rank 1
    top_score_entity = table[0]
    assert top_score_entity["score_rank_descending"] == 1
    assert top_score_entity["ticker"] == "ANF"
    assert top_score_entity["selection_order"] == 14

    # Verify LMT has selection_order 1 but score_rank_descending 11
    lmt = next(r for r in table if r["ticker"] == "LMT")
    assert lmt["selection_order"] == 1
    assert lmt["score_rank_descending"] == 11

def test_score_rank_is_descending():
    """7. Ensure score_rank_descending is strictly monotonically ordered by score_shadow4."""
    data = _load_json("cohort_4_rank_column_reconciliation.json")
    table = data["reconciled_40_results"]
    for i in range(len(table) - 1):
        assert table[i]["score_shadow4"] >= table[i+1]["score_shadow4"]
        assert table[i]["score_rank_descending"] < table[i+1]["score_rank_descending"]

def test_temporal_rank_arrays_use_explicit_convention():
    """8. Verify temporal rank arrays, absolute rank movements, and correlation statistics."""
    data = _load_json("cohort_4_rank_column_reconciliation.json")
    t_table = data["reconciled_temporal_35_results"]
    assert len(t_table) == 35
    
    for r in t_table:
        expected_movement = abs(r["rank_5p"] - r["rank_4p"])
        assert r["absolute_rank_movement"] == expected_movement

    stats = data["temporal_statistics"]
    assert stats["spearman_rank_correlation"] == 0.9549
    assert stats["kendall_tau"] == 0.8622
    assert stats["pearson_correlation"] == 0.9733
    assert stats["median_rank_movement"] == 1.0
    assert stats["p90_rank_movement"] == 6.0
    assert stats["severe_rank_drift_count"] == 0

def test_gate_table_contains_all_observed_values():
    """9. Complete missing gate values: severe_window_change_rate & maximum_growth_scored_pearson."""
    data = _load_json("cohort_4_gate_value_completion.json")
    sw = data["severe_window_change_metric"]
    assert sw["severe_window_change_count"] == 0
    assert sw["severe_window_change_denominator"] == 35
    assert sw["severe_window_change_rate"] == 0.0
    assert sw["gate_status"] == "PASS"

    mg = data["maximum_growth_scored_pearson_metric"]
    assert mg["maximum_growth_scored_abs_pearson"] == 0.4623
    assert mg["maximum_growth_pairwise_N_abs"] == 25
    assert mg["maximum_growth_scored_positive_pearson"] == 0.3907
    assert mg["maximum_growth_pairwise_N_positive"] == 38
    assert mg["gate_status"] == "PASS"

def test_xbrl_not_disclosed_is_not_numeric_match():
    """10. Verify structural omissions are not conflated with numeric matches."""
    data = _load_json("cohort_4_xbrl_verdict_correction.json")
    assert data["XBRL_LEDGER_CLASSIFICATION"] == "228_OF_228"
    assert data["XBRL_NUMERIC_COMPARISON"] == "207_OF_228"
    assert data["XBRL_COMPARISON_COVERAGE"] == 0.9079
    assert data["XBRL_VALUE_MATCH_AMONG_COMPARED"] == "207_OF_207"
    assert data["XBRL_VALUE_MATCH_RATE"] == 1.0
    assert data["LEGITIMATE_STRUCTURAL_OMISSIONS_COUNT"] == 21
    assert data["UNRESOLVED_DISCREPANCIES_COUNT"] == 0
    assert data["MATERIAL_MISMATCHES_COUNT"] == 0
    assert data["CORRECTED_SUBSAMPLE_VERDICT"] == "PASSED_WITH_DISCLOSURE_LIMITATIONS"

def test_identity_false_negative_fails_confirmatory_validation():
    """11. Hard gate failure: non-common security selected fails confirmatory validation."""
    data = _load_json("cohort_4_confirmatory_verdict_reassessment.json")
    assert data["COHORT_4_HARD_IDENTITY_GATE"] == "FAILED"
    assert data["SHADOW_4_CONFIRMATORY_VALIDATION"] == "FAILED"
    assert data["SHADOW_4_ANALYTICAL_METRICS"] == "PROVISIONALLY_FAVORABLE"
    assert "VRMWW" in data["COHORT_4_FAILURE_REASON"]

def test_production_activation_remains_unauthorized():
    """12. Strict production block: activation unauthorized, routing disabled, score consumption disabled."""
    data = _load_json("cohort_4_confirmatory_verdict_reassessment.json")
    assert data["PRODUCTION_ACTIVATION"] == "NOT_AUTHORIZED"
    assert data["ROUTING_CONSUMPTION"] == "DISABLED"
    assert data["INVESTMENT_SCORE_CONSUMPTION"] == "DISABLED"
    assert data["FAST_OUTPUTS_ACTIONABLE"] is False
    assert data["FAST_V1_FALLBACK"] == "PRESERVED"
    assert "revoked" in data["REVOKED_CERTIFICATION_STATEMENT"].lower()
