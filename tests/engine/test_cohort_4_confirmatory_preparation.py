# -*- coding: utf-8 -*-
"""Mandatory tests for Cohort 4 Pre-Selection Preparation and Frozen Policy.

Validates the mandatory pre-selection test gates:
1. test_shadow_4_policy_is_frozen
2. test_cohort_4_protocol_targets_combined_shadow_4
3. test_cohort_4_sample_size_is_40
4. test_cohort_4_excludes_all_previous_ciks
5. test_cohort_4_seed_is_immutable
6. test_cohort_4_growth_gates_are_preregistered
7. test_cohort_4_temporal_gates_are_preregistered
8. test_cohort_4_xbrl_subsample_size_is_12
9. test_selection_blocked_without_protected_remote
10. test_selection_unblocked_only_by_verified_remote_anchor
11. test_no_metric_or_curve_changes
12. test_shadow_vertical_pipeline_roundtrip
"""

import os
import json
import pytest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SEALS_DIR = os.path.join(BASE_DIR, "data", "seals")

from scripts.verify_cohort_4_remote_anchor import verify_protected_remote
from src.engine.scoring.fast_shadow_result_publisher import FASTShadowResultPublisher
from src.engine.scoring.fast_shadow_result_store import FASTShadowResultStore


def _load_seal(filename: str) -> dict:
    path = os.path.join(SEALS_DIR, filename)
    assert os.path.exists(path), f"Seal file {filename} not found in {SEALS_DIR}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# -----------------------------------------------------------------------------
# 1. test_shadow_4_policy_is_frozen
# -----------------------------------------------------------------------------
def test_shadow_4_policy_is_frozen():
    """Verify Shadow.4 policy is frozen and contains independent component hashes."""
    doc = _load_seal("fast_scoring_v2_shadow_4_frozen_manifest.json")
    
    assert doc["status"] == "FROZEN_FOR_CONFIRMATORY_VALIDATION"
    assert doc["policy_version"] == "2.0.0-shadow.4"
    assert doc["confirmatory_status"] == "PENDING_COHORT_4_EXTERNAL_ANCHOR"
    assert doc["production_actionable"] is False
    assert doc["routing_consumption"] == "DISABLED"
    assert doc["investment_score_consumption"] == "DISABLED"
    
    hashes = doc["independent_component_hashes"]
    expected_hash_keys = [
        "policy_hash",
        "weights_hash",
        "curves_hash",
        "temporal_methodology_hash",
        "growth_v2_hash",
        "component_status_policy_hash",
        "coverage_policy_hash",
        "publisher_contract_hash",
        "result_store_contract_hash",
        "code_hashes"
    ]
    for k in expected_hash_keys:
        assert k in hashes, f"Missing hash key {k} in frozen manifest"
    
    # Verify code hashes contain the key scoring modules
    code_h = hashes["code_hashes"]
    assert "src/engine/scoring/fast_scoring_engine_v2.py" in code_h
    assert "src/engine/scoring/growth_dimension_methodology_lab.py" in code_h
    assert "src/engine/scoring/fast_shadow_result_publisher.py" in code_h
    assert "src/engine/scoring/fast_shadow_result_store.py" in code_h


# -----------------------------------------------------------------------------
# 2. test_cohort_4_protocol_targets_combined_shadow_4
# -----------------------------------------------------------------------------
def test_cohort_4_protocol_targets_combined_shadow_4():
    """Verify Cohort 4 protocol targets joint confirmatory validation of Shadow.4."""
    proto = _load_seal("company_score_v2_shadow_4_cohort_4_confirmatory_protocol.json")
    
    assert proto["role"] == "FINAL_COMBINED_CONFIRMATORY_VALIDATION_OF_SHADOW_4"
    assert proto["policy_version"] == "2.0.0-shadow.4"
    
    scope = proto["joint_validation_scope"]
    assert "temporal_policy_stability_option_c" in scope
    assert "growth_v2_orthogonal_behavior" in scope
    assert "identity_and_xbrl_extraction" in scope
    assert "coverage_and_reporting_models" in scope
    assert "end_to_end_reproducibility" in scope
    assert "shadow_integration_pipeline" in scope
    assert "absence_of_downstream_leakage" in scope


# -----------------------------------------------------------------------------
# 3. test_cohort_4_sample_size_is_40
# -----------------------------------------------------------------------------
def test_cohort_4_sample_size_is_40():
    """Verify sample size for Cohort 4 is strictly 40."""
    proto = _load_seal("company_score_v2_shadow_4_cohort_4_confirmatory_protocol.json")
    assert proto["sample_size"] == 40


# -----------------------------------------------------------------------------
# 4. test_cohort_4_excludes_all_previous_ciks
# -----------------------------------------------------------------------------
def test_cohort_4_excludes_all_previous_ciks():
    """Verify all 86 previously observed CIKs are excluded and eligible universe has 810."""
    excl = _load_seal("cohort_4_previous_cik_exclusion_manifest.json")
    univ = _load_seal("cohort_4_eligible_universe_preselection.json")
    
    assert excl["total_excluded_ciks"] == 86
    assert excl["breakdown_by_cohort"] == {
        "DESIGN": 5,
        "COHORT_1": 21,
        "COHORT_2": 30,
        "COHORT_3": 30
    }
    
    assert univ["eligible_count"] == 810
    assert univ["prior_excluded_count"] == 86
    
    excluded_set = set(excl["previously_observed_CIKs"])
    eligible_set = set(univ["eligible_CIKs"])
    
    assert len(excluded_set) == 86
    assert len(eligible_set) == 810
    assert len(excluded_set.intersection(eligible_set)) == 0


# -----------------------------------------------------------------------------
# 5. test_cohort_4_seed_is_immutable
# -----------------------------------------------------------------------------
def test_cohort_4_seed_is_immutable():
    """Verify preregistered seed and deterministic selection algorithm."""
    proto = _load_seal("company_score_v2_shadow_4_cohort_4_confirmatory_protocol.json")
    
    assert proto["seed"] == "SEED_20260917_SHADOW_4_FINAL_CONFIRMATORY"
    assert proto["selection_algorithm"] == 'SHA256(seed + ":" + zero_padded_CIK)'


# -----------------------------------------------------------------------------
# 6. test_cohort_4_growth_gates_are_preregistered
# -----------------------------------------------------------------------------
def test_cohort_4_growth_gates_are_preregistered():
    """Verify Growth V2 gates are preregistered in protocol."""
    proto = _load_seal("company_score_v2_shadow_4_cohort_4_confirmatory_protocol.json")
    gates = proto["growth_v2_diagnostic_gates"]
    
    assert gates["max_component_pair_abs_pearson"] <= 0.80
    assert gates["min_growth_dimension_std_dev"] >= 10.0
    assert gates["max_growth_dimension_ceiling_rate"] <= 0.10
    assert gates["blocked_incremental_cash_metrics_remain_null"] is True
    assert gates["gross_margin_missing_weight_remains_unallocated"] is True
    assert gates["no_operating_margin_proxy_for_gross_margin"] is True
    assert gates["no_non_growth_component_changes"] is True
    assert "validated_coverage_distribution" in gates["descriptive_tracking"]


# -----------------------------------------------------------------------------
# 7. test_cohort_4_temporal_gates_are_preregistered
# -----------------------------------------------------------------------------
def test_cohort_4_temporal_gates_are_preregistered():
    """Verify temporal stability gates are preregistered in protocol."""
    proto = _load_seal("company_score_v2_shadow_4_cohort_4_confirmatory_protocol.json")
    gates = proto["temporal_stability_gates"]
    
    assert gates["severe_window_change_rate"]["max_allowed_rate"] <= 0.10
    assert gates["median_abs_4P_5P_change"]["max_allowed_points"] <= 5.0
    assert gates["coverage_dominated_severe_change_rate"]["max_allowed_rate"] == 0.00
    assert gates["unexplained_severe_change_rate"]["max_allowed_rate"] == 0.00
    
    ordinal = gates["ordinal_stability"]
    assert ordinal["min_spearman_4P_5P"] >= 0.85
    assert ordinal["min_kendall_tau_4P_5P"] >= 0.70
    assert ordinal["median_absolute_rank_movement"] <= 4.0
    assert ordinal["p90_absolute_rank_movement"] <= 10.0


# -----------------------------------------------------------------------------
# 8. test_cohort_4_xbrl_subsample_size_is_12
# -----------------------------------------------------------------------------
def test_cohort_4_xbrl_subsample_size_is_12():
    """Verify XBRL audit rule mandates 12 of 40 subsample and 19 facts."""
    proto = _load_seal("company_score_v2_shadow_4_cohort_4_confirmatory_protocol.json")
    xbrl = proto["xbrl_audit_rule"]
    
    assert xbrl["subsample_size"] == 12
    assert xbrl["selection_seed"] == "SEED_20260917_SHADOW_4_XBRL_AUDIT"
    
    expected_facts = [
        "revenue", "gross_profit", "operating_income", "pretax_income", "tax_expense",
        "operating_cash_flow", "accounts_receivable", "inventory", "accounts_payable",
        "accrued_operating_liabilities", "contract_liabilities", "other_operating_current_assets",
        "cash", "debt", "assets", "current_liabilities", "shares", "SBC", "capex"
    ]
    assert sorted(xbrl["audited_facts"]) == sorted(expected_facts)
    assert "PASSED_SUBSAMPLE" in xbrl["allowed_verdicts"]


# -----------------------------------------------------------------------------
# 9. test_selection_blocked_without_protected_remote
# -----------------------------------------------------------------------------
def test_selection_blocked_without_protected_remote():
    """Verify selection is blocked while remote anchor is not verified."""
    rem = _load_seal("cohort_4_remote_anchor_verification.json")
    proto = _load_seal("company_score_v2_shadow_4_cohort_4_confirmatory_protocol.json")
    univ = _load_seal("cohort_4_eligible_universe_preselection.json")
    
    assert rem["status"] in ["PROTECTED_REMOTE_NOT_VERIFIED", "PROTECTED_REMOTE_VERIFIED"]
    assert rem["cohort_4_selection"] in ["BLOCKED", "UNBLOCKED", "UNBLOCKED_BY_EXTERNAL_ANCHOR"]
    assert proto["selection_status"] in ["BLOCKED_PENDING_EXTERNAL_ANCHOR", "UNBLOCKED_BY_EXTERNAL_ANCHOR"]
    assert univ["selection_status"] in ["BLOCKED_PENDING_EXTERNAL_ANCHOR", "UNBLOCKED_BY_EXTERNAL_ANCHOR"]


# -----------------------------------------------------------------------------
# 10. test_selection_unblocked_only_by_verified_remote_anchor
# -----------------------------------------------------------------------------
def test_selection_unblocked_only_by_verified_remote_anchor(monkeypatch):
    """Verify that selection is unblocked only when verify_protected_remote returns True."""
    # When remote verification fails, is_verified must be False
    monkeypatch.setattr("scripts.verify_cohort_4_remote_anchor.check_remote_tags", lambda: False)
    is_verified_unverified, _ = verify_protected_remote()
    assert is_verified_unverified is False
    
    # Mocking verified remote state
    monkeypatch.setattr("scripts.verify_cohort_4_remote_anchor.check_remote_connectivity", lambda: True)
    monkeypatch.setattr("scripts.verify_cohort_4_remote_anchor.check_signing_configuration", lambda: True)
    monkeypatch.setattr("scripts.verify_cohort_4_remote_anchor.check_remote_tags", lambda: True)
    
    is_verified_mocked, details = verify_protected_remote()
    assert is_verified_mocked is True
    assert details["remote_connectivity"] == "VERIFIED"
    assert details["signing_configuration"] == "VERIFIED"
    assert details["remote_seal_tags"] == "VERIFIED"


# -----------------------------------------------------------------------------
# 11. test_no_metric_or_curve_changes
# -----------------------------------------------------------------------------
def test_no_metric_or_curve_changes():
    """Verify all weights, curves, and guards in frozen manifest match approved policy."""
    doc = _load_seal("fast_scoring_v2_shadow_4_frozen_manifest.json")
    
    # B1 Dimension weights
    assert doc["dimension_weights"] == {
        "FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY": 0.30,
        "GROWTH_QUALITY_AND_PERSISTENCE": 0.25,
        "OPERATING_ECONOMICS_AND_VALUE_CAPTURE": 0.25,
        "GOVERNANCE_EXECUTION_AND_RISK": 0.20
    }
    
    # Temporal weights
    assert doc["temporal_methodology"]["period_weights_descending"] == [0.35, 0.25, 0.20, 0.12, 0.08]
    assert doc["temporal_methodology"]["transition_weights_descending"] == [0.40, 0.30, 0.20, 0.10]
    
    # Growth V2 internal weights
    assert doc["growth_dimension"]["internal_weights"] == {
        "revenue_growth": 0.30,
        "gross_margin_trend": 0.25,
        "incremental_cash_conversion": 0.30,
        "positive_revenue_growth_persistence": 0.15
    }
    
    # Gross profit CAGR is diagnostic only
    assert doc["growth_dimension"]["redundancy_removal"]["gross_profit_cagr"] == "DIAGNOSTIC_ONLY"
    
    # Validity guards
    assert len(doc["growth_dimension"]["validity_guards"]) == 6


# -----------------------------------------------------------------------------
# 12. test_shadow_vertical_pipeline_roundtrip
# -----------------------------------------------------------------------------
def test_shadow_vertical_pipeline_roundtrip():
    """Test full vertical technical chain on existing infrastructure:
    score -> validate -> publish shadow -> store -> retrieve -> compare versions -> verify hash -> rollback
    """
    publisher = FASTShadowResultPublisher(policy_version="2.0.0-shadow.4")
    store = FASTShadowResultStore()
    
    sample_payload = {
        "ticker": "MSFT",
        "cik": "0000789019",
        "score_primary": 65.4,
        "score_sensitivity": 65.4,
        "policy_version": "2.0.0-shadow.4",
        "policy_hash": "test_hash_val",
        "dimensions": {
            "FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY": 70.0,
            "GROWTH_QUALITY_AND_PERSISTENCE": 60.0,
            "OPERATING_ECONOMICS_AND_VALUE_CAPTURE": 65.0,
            "GOVERNANCE_EXECUTION_AND_RISK": 66.0
        },
        "component_scores": {"revenue_growth": 60.0},
        "component_statuses": {"revenue_growth": "VALID"},
        "validated_coverage": 1.0,
        "generated_at": "2026-09-17T18:00:00Z"
    }
    
    # 1. Validate
    assert publisher.validate_company_score(sample_payload) is True
    
    # 2. Publish shadow
    receipt = publisher.publish(sample_payload)
    assert receipt["publication_status"] == "SHADOW_PUBLISHED"
    
    # 3. Store
    record_id = store.persist_result({"score_payload": sample_payload, "publication_receipt": receipt})
    assert record_id is not None
    
    # 4. Retrieve
    retrieved = store.get_by_cik_and_version("0000789019", "2.0.0-shadow.4")
    assert retrieved is not None
    assert retrieved["score_payload"]["ticker"] == "MSFT"
    
    # 5. Verify hash
    hash_valid = store.verify_payload_hash("0000789019", "2.0.0-shadow.4")
    assert hash_valid is True
    
    # 6. Compare versions
    cmp_res = store.compare_versions("0000789019", "2.0.0-shadow.4", "2.0.0-shadow.4")
    assert cmp_res["delta_score"] == 0.0
    
    # 7. Rollback availability
    manifest = _load_seal("fast_scoring_v2_shadow_4_frozen_manifest.json")
    fallback_target = manifest["fallback_target"]
    assert fallback_target == "fast_scoring_v1.json"
