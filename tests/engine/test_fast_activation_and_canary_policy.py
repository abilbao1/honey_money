# -*- coding: utf-8 -*-
"""Mandatory Automated Test Suite for FAST Activation, Coverage, and Canary Policy.

Implements all 22 required tests:
1. test_t_high_is_085
2. test_t_low_is_070
3. test_activation_coverage_excludes_unvalidated_categories
4. test_coverage_categories_reconcile_to_one
5. test_high_coverage_is_canary_eligible
6. test_limited_coverage_requires_review
7. test_insufficient_coverage_is_non_actionable
8. test_critical_identity_failure_blocks_consumption
9. test_unsupported_security_blocks_consumption
10. test_system_critical_warning_triggers_rollback
11. test_missing_gross_margin_reduces_coverage
12. test_missing_weight_is_not_redistributed
13. test_phase_one_allows_only_high_coverage
14. test_phase_promotion_requires_director_authorization
15. test_phase_four_is_not_automatic
16. test_consumer_cannot_infer_authorization
17. test_investment_score_remains_blocked
18. test_routing_remains_blocked
19. test_kill_switch_preserves_shadow_publication
20. test_fast_v1_fallback_remains_available
21. test_no_new_cohort_is_created
22. test_shadow_4_policy_hash_is_unchanged
"""

import json
import os
import pytest

from src.engine.scoring.fast_activation_policy import (
    T_HIGH,
    T_LOW,
    TOLERANCE_RESIDUAL,
    SHADOW_4_POLICY_HASH,
    FAST_SCORING_POLICY_VERSION,
    CoverageTierEnum,
    FastResultStatusEnum,
    WarningSeverityEnum,
    CriticalGateReasonEnum,
    FastActivationStateEnum,
    ConsumerStatusEnum,
    CoverageVector,
    WarningItem,
    CriticalGateEvaluation,
    evaluate_coverage_tier,
    classify_warning_severity,
    evaluate_critical_gates,
    evaluate_entity_activation,
    FastKillSwitchController,
    ConsumerAuthorizationPolicy,
)


@pytest.fixture
def seals_dir():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_dir, "data", "seals")


# 1. test_t_high_is_085
def test_t_high_is_085(seals_dir):
    assert T_HIGH == 0.85
    policy_path = os.path.join(seals_dir, "fast_activation_coverage_policy.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        policy = json.load(f)
    assert policy["coverage_thresholds"]["t_high"] == 0.85


# 2. test_t_low_is_070
def test_t_low_is_070(seals_dir):
    assert T_LOW == 0.70
    policy_path = os.path.join(seals_dir, "fast_activation_coverage_policy.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        policy = json.load(f)
    assert policy["coverage_thresholds"]["t_low"] == 0.70


# 3. test_activation_coverage_excludes_unvalidated_categories
def test_activation_coverage_excludes_unvalidated_categories():
    cov = CoverageVector(
        validated_coverage=0.60,
        authorized_provisional_coverage=0.0,
        provisional_coverage=0.15,
        rule_based_unvalidated_coverage=0.10,
        unreliable_coverage=0.05,
        missing_coverage=0.05,
        unallocated_reporting_model_coverage=0.05,
    )
    # Total partition reconciles to 1.00
    assert cov.is_reconciled is True
    # activation_eligible_coverage must strictly equal validated_coverage (0.60)
    # and exclude provisional, rule-based, unreliable, missing, unallocated
    assert cov.activation_eligible_coverage == 0.60
    assert cov.activation_eligible_coverage != cov.total_partition_sum


# 4. test_coverage_categories_reconcile_to_one
def test_coverage_categories_reconcile_to_one():
    # Exactly 1.00
    cov_exact = CoverageVector(
        validated_coverage=0.75,
        unallocated_reporting_model_coverage=0.25,
        missing_coverage=0.0,
    )
    assert cov_exact.is_reconciled is True
    assert cov_exact.reconciliation_residual <= TOLERANCE_RESIDUAL

    # Slightly off within tolerance
    cov_tol = CoverageVector(
        validated_coverage=0.75005,
        unallocated_reporting_model_coverage=0.24998,
        missing_coverage=0.0,
    )
    assert cov_tol.reconciliation_residual <= TOLERANCE_RESIDUAL
    assert cov_tol.is_reconciled is True

    # Exceeding tolerance
    cov_bad = CoverageVector(
        validated_coverage=0.75,
        unallocated_reporting_model_coverage=0.20,
        missing_coverage=0.0,
    )
    assert cov_bad.is_reconciled is False
    assert cov_bad.reconciliation_residual > TOLERANCE_RESIDUAL


# 5. test_high_coverage_is_canary_eligible
def test_high_coverage_is_canary_eligible():
    cov = CoverageVector(validated_coverage=0.88, missing_coverage=0.12)
    assert evaluate_coverage_tier(cov.activation_eligible_coverage) == CoverageTierEnum.HIGH

    cg = evaluate_critical_gates(issuer_identity_valid=True, security_identity_valid=True)
    eval_res = evaluate_entity_activation(
        ticker="TEST_HIGH",
        cik="0001000001",
        coverage_vector=cov,
        critical_gates=cg,
        warnings=[],
        security_type="COMMON_EQUITY",
        fast_v1_available=True,
    )
    assert eval_res.coverage_tier == CoverageTierEnum.HIGH
    assert eval_res.fast_result_status == FastResultStatusEnum.CANARY_ELIGIBLE
    assert eval_res.canary_phase_1_eligible is True


# 6. test_limited_coverage_requires_review
def test_limited_coverage_requires_review():
    cov = CoverageVector(validated_coverage=0.75, unallocated_reporting_model_coverage=0.25)
    assert evaluate_coverage_tier(cov.activation_eligible_coverage) == CoverageTierEnum.LIMITED

    cg = evaluate_critical_gates(issuer_identity_valid=True, security_identity_valid=True)
    eval_res = evaluate_entity_activation(
        ticker="TEST_LIM",
        cik="0001000002",
        coverage_vector=cov,
        critical_gates=cg,
        warnings=[WarningItem(code="COVERAGE_TIER_LIMITED", severity=WarningSeverityEnum.REVIEW, message="Limited")],
        security_type="COMMON_EQUITY",
        fast_v1_available=True,
    )
    assert eval_res.coverage_tier == CoverageTierEnum.LIMITED
    assert eval_res.fast_result_status == FastResultStatusEnum.SHADOW_REVIEW_REQUIRED
    assert eval_res.canary_phase_1_eligible is False
    assert eval_res.routing_eligible is False


# 7. test_insufficient_coverage_is_non_actionable
def test_insufficient_coverage_is_non_actionable():
    cov = CoverageVector(validated_coverage=0.55, missing_coverage=0.45)
    assert evaluate_coverage_tier(cov.activation_eligible_coverage) == CoverageTierEnum.INSUFFICIENT

    cg = evaluate_critical_gates(issuer_identity_valid=True, security_identity_valid=True)
    eval_res = evaluate_entity_activation(
        ticker="TEST_INSUF",
        cik="0001000003",
        coverage_vector=cov,
        critical_gates=cg,
        warnings=[WarningItem(code="COVERAGE_BELOW_T_LOW", severity=WarningSeverityEnum.BLOCKING, message="Low cov")],
        security_type="COMMON_EQUITY",
        fast_v1_available=True,
    )
    assert eval_res.coverage_tier == CoverageTierEnum.INSUFFICIENT
    assert eval_res.fast_result_status == FastResultStatusEnum.NON_ACTIONABLE
    assert eval_res.canary_phase_1_eligible is False
    assert eval_res.actionable is False
    assert eval_res.routing_eligible is False
    assert eval_res.ranking_eligible is False
    assert eval_res.investment_score_eligible is False


# 8. test_critical_identity_failure_blocks_consumption
def test_critical_identity_failure_blocks_consumption():
    cov = CoverageVector(validated_coverage=1.0, missing_coverage=0.0)
    # Issuer identity mismatch
    cg = evaluate_critical_gates(issuer_identity_valid=False, security_identity_valid=True)
    assert cg.passed is False
    assert CriticalGateReasonEnum.ISSUER_IDENTITY_FAILED in cg.failures

    eval_res = evaluate_entity_activation(
        ticker="TEST_ID_FAIL",
        cik="0001000004",
        coverage_vector=cov,
        critical_gates=cg,
        warnings=[],
        security_type="COMMON_EQUITY",
    )
    # Critical gate failure overrides 100% coverage
    assert eval_res.fast_result_status == FastResultStatusEnum.BLOCKED
    assert eval_res.canary_phase_1_eligible is False
    assert eval_res.actionable is False


# 9. test_unsupported_security_blocks_consumption
def test_unsupported_security_blocks_consumption():
    cov = CoverageVector(validated_coverage=0.95, missing_coverage=0.05)
    # Non-common equity: Warrant
    cg = evaluate_critical_gates(
        issuer_identity_valid=True,
        security_identity_valid=True,
        security_class="EQUITY_WARRANT",
    )
    assert cg.passed is False
    assert CriticalGateReasonEnum.UNSUPPORTED_SECURITY_CLASS in cg.failures

    eval_res = evaluate_entity_activation(
        ticker="VRMWW",
        cik="0001580864",
        coverage_vector=cov,
        critical_gates=cg,
        warnings=[WarningItem(code="UNSUPPORTED_SECURITY", severity=WarningSeverityEnum.BLOCKING, message="Warrant")],
        security_type="EQUITY_WARRANT",
    )
    assert eval_res.fast_result_status == FastResultStatusEnum.BLOCKED
    assert eval_res.canary_phase_1_eligible is False


# 10. test_system_critical_warning_triggers_rollback
def test_system_critical_warning_triggers_rollback():
    assert classify_warning_severity("IDENTITY_FALSE_NEGATIVE") == WarningSeverityEnum.SYSTEM_CRITICAL
    assert classify_warning_severity("POLICY_MUTATION") == WarningSeverityEnum.SYSTEM_CRITICAL

    controller = FastKillSwitchController(current_state=FastActivationStateEnum.CANARY_PHASE_1)
    receipt = controller.trigger_kill_switch(
        reason="IDENTITY_FALSE_NEGATIVE: Warrant detected in active pipeline",
        operator="SYSTEM_WATCHDOG",
    )
    assert receipt["kill_switch_invoked"] is True
    assert receipt["new_state"] == FastActivationStateEnum.ROLLED_BACK.value
    assert receipt["active_policy"] == "fast_scoring_v1.json"
    assert receipt["acknowledgement_latency_ms"] < 1000.0
    assert receipt["acknowledgement_guarantee_met"] is True


# 11. test_missing_gross_margin_reduces_coverage
def test_missing_gross_margin_reduces_coverage(seals_dir):
    with open(os.path.join(seals_dir, "fast_activation_coverage_policy.json"), "r", encoding="utf-8") as f:
        policy = json.load(f)
    unalloc_w = policy["reporting_model_unallocated_weight_policy"]["unallocated_growth_weight"]
    assert unalloc_w == 0.25

    # Single-step entity (e.g. FICO) has validated coverage reduced by unallocated weight
    cov = CoverageVector(
        validated_coverage=0.75,
        unallocated_reporting_model_coverage=0.25,
        missing_coverage=0.0,
    )
    assert cov.activation_eligible_coverage == 0.75
    assert cov.activation_eligible_coverage < 1.0


# 12. test_missing_weight_is_not_redistributed
def test_missing_weight_is_not_redistributed(seals_dir):
    with open(os.path.join(seals_dir, "fast_activation_coverage_policy.json"), "r", encoding="utf-8") as f:
        policy = json.load(f)
    redist_policy = policy["reporting_model_unallocated_weight_policy"]["redistribution_policy"]
    assert redist_policy == "NO_REDISTRIBUTION_TO_OTHER_COMPONENTS"

    # Verify reconciliation remains strictly 1.00 without inflation
    cov = CoverageVector(validated_coverage=0.75, unallocated_reporting_model_coverage=0.25)
    assert cov.total_partition_sum == 1.00


# 13. test_phase_one_allows_only_high_coverage
def test_phase_one_allows_only_high_coverage(seals_dir):
    with open(os.path.join(seals_dir, "fast_canary_phase_policy.json"), "r", encoding="utf-8") as f:
        canary_policy = json.load(f)
    p1 = next(p for p in canary_policy["phases"] if p["phase"] == "PHASE_1")
    assert "COVERAGE_TIER == HIGH" in p1["admissibility_criteria"]
    assert "FAST_RESULT_STATUS == CANARY_ELIGIBLE" in p1["admissibility_criteria"]

    # LIMITED entity cannot enter Phase 1
    cov_limited = CoverageVector(validated_coverage=0.75, unallocated_reporting_model_coverage=0.25)
    cg = evaluate_critical_gates()
    eval_limited = evaluate_entity_activation(
        ticker="LIM", cik="0001000005", coverage_vector=cov_limited, critical_gates=cg, warnings=[]
    )
    assert eval_limited.canary_phase_1_eligible is False


# 14. test_phase_promotion_requires_director_authorization
def test_phase_promotion_requires_director_authorization(seals_dir):
    with open(os.path.join(seals_dir, "fast_canary_promotion_gate_policy.json"), "r", encoding="utf-8") as f:
        gate_policy = json.load(f)
    assert gate_policy["governance_mandate"]["explicit_director_authorization_required"] is True
    assert gate_policy["governance_mandate"]["automatic_promotion_by_elapsed_time"] == "STRICTLY_PROHIBITED"


# 15. test_phase_four_is_not_automatic
def test_phase_four_is_not_automatic(seals_dir):
    with open(os.path.join(seals_dir, "fast_canary_phase_policy.json"), "r", encoding="utf-8") as f:
        canary_policy = json.load(f)
    p4 = next(p for p in canary_policy["phases"] if p["phase"] == "PHASE_4")
    assert "Requires explicit director decision; NOT automatic upon Phase 3 completion" in p4["minimum_observation_window"]


# 16. test_consumer_cannot_infer_authorization
def test_consumer_cannot_infer_authorization():
    # In SHADOW_ONLY state, no production consumer can infer authorization
    for c_id in ["DEEP_RESEARCH_ROUTING", "INVESTMENT_SCORE_ENGINE", "FAST_DECISION_RANKING", "PORTFOLIO_OPTIMIZER"]:
        allowed, msg = ConsumerAuthorizationPolicy.verify_consumption_allowed(
            c_id, FastActivationStateEnum.SHADOW_ONLY
        )
        assert allowed is False
        assert "BLOCKED" in msg or "UNAUTHORIZED" in msg


# 17. test_investment_score_remains_blocked
def test_investment_score_remains_blocked(seals_dir):
    assert ConsumerAuthorizationPolicy.get_consumer_status("INVESTMENT_SCORE_ENGINE") == ConsumerStatusEnum.BLOCKED.value
    with open(os.path.join(seals_dir, "company_score_v2_analytical_closure_manifest.json"), "r", encoding="utf-8") as f:
        manifest = json.load(f)
    assert manifest["activation_state_machine"]["INVESTMENT_SCORE_CONSUMPTION"] == "DISABLED"


# 18. test_routing_remains_blocked
def test_routing_remains_blocked(seals_dir):
    assert ConsumerAuthorizationPolicy.get_consumer_status("DEEP_RESEARCH_ROUTING") == ConsumerStatusEnum.BLOCKED.value
    with open(os.path.join(seals_dir, "company_score_v2_analytical_closure_manifest.json"), "r", encoding="utf-8") as f:
        manifest = json.load(f)
    assert manifest["activation_state_machine"]["ROUTING_CONSUMPTION"] == "DISABLED"


# 19. test_kill_switch_preserves_shadow_publication
def test_kill_switch_preserves_shadow_publication():
    controller = FastKillSwitchController(current_state=FastActivationStateEnum.CANARY_PHASE_1)
    receipt = controller.trigger_kill_switch(reason="EMERGENCY_HALT")
    assert receipt["shadow_publication_preserved"] is True
    assert controller.shadow_publication_allowed is True
    assert controller.consumer_authorization is False


# 20. test_fast_v1_fallback_remains_available
def test_fast_v1_fallback_remains_available(seals_dir):
    controller = FastKillSwitchController(current_state=FastActivationStateEnum.SHADOW_ONLY)
    receipt = controller.trigger_kill_switch(reason="TEST_FALLBACK")
    assert receipt["active_policy"] == "fast_scoring_v1.json"

    with open(os.path.join(seals_dir, "fast_activation_simulation_results.json"), "r", encoding="utf-8") as f:
        sim = json.load(f)
    assert sim["fallback_summary"]["fallback_availability_rate"] == 1.0
    assert sim["fallback_summary"]["fallback_eligible_count"] == 126


# 21. test_no_new_cohort_is_created
def test_no_new_cohort_is_created(seals_dir):
    with open(os.path.join(seals_dir, "fast_activation_simulation_results.json"), "r", encoding="utf-8") as f:
        sim = json.load(f)
    assert sim["population_summary"]["total_entities"] == 126
    assert sim["population_summary"]["canonical_historical_count"] == 86
    assert sim["population_summary"]["cohort_5_count"] == 40

    with open(os.path.join(seals_dir, "company_score_v2_analytical_closure_manifest.json"), "r", encoding="utf-8") as f:
        manifest = json.load(f)
    assert manifest["analytical_verdict"]["ADDITIONAL_CONFIRMATORY_COHORTS"] == "NOT_PLANNED"


# 22. test_shadow_4_policy_hash_is_unchanged
def test_shadow_4_policy_hash_is_unchanged(seals_dir):
    expected_hash = "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"
    assert SHADOW_4_POLICY_HASH == expected_hash

    with open(os.path.join(seals_dir, "company_score_v2_analytical_closure_manifest.json"), "r", encoding="utf-8") as f:
        manifest = json.load(f)
    assert manifest["analytical_verdict"]["SHADOW_4_POLICY_HASH"] == expected_hash
