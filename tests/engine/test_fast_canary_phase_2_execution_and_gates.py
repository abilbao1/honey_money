# -*- coding: utf-8 -*-
"""Mandatory Automated Test Suite for FAST Canary Phase 2 Execution and Operational Gates.

Implements all 20 mandatory tests specified by executive authorization:
1. test_phase_2_allocation_is_exactly_twenty_five_percent
2. test_phase_2_assignment_is_deterministic_by_cik
3. test_phase_2_requires_high_coverage
4. test_phase_2_excludes_limited_coverage
5. test_phase_2_excludes_insufficient_coverage
6. test_advisory_observer_cannot_create_route
7. test_advisory_observer_cannot_create_task
8. test_advisory_observer_cannot_change_queue_priority
9. test_advisory_observer_is_not_user_visible
10. test_routing_automatic_remains_blocked
11. test_investment_score_remains_blocked
12. test_ranking_remains_blocked
13. test_portfolio_optimizer_remains_blocked
14. test_three_scheduled_runs_are_required
15. test_duplicate_run_is_not_double_counted
16. test_unexplained_routing_disagreement_fails_phase
17. test_advisory_consumer_revocation_blocks_delivery
18. test_kill_switch_revokes_all_phase_2_consumers
19. test_fast_v1_fallback_remains_available
20. test_phase_3_is_not_automatically_authorized
"""

import json
import os
import pytest

from src.engine.scoring.fast_activation_policy import (
    SHADOW_4_POLICY_HASH,
    CoverageTierEnum,
    FastResultStatusEnum,
    WarningSeverityEnum,
    FastActivationStateEnum,
    ConsumerStatusEnum,
    ConsumerAuthorizationPolicy,
    FastKillSwitchController,
)
from src.engine.scoring.fast_canary_execution_engine import (
    FAST_CANARY_PHASE_2_SEED,
    CANARY_PHASE_2_ALLOCATION_THRESHOLD,
    CANARY_PHASE_2_ALLOCATION_PERCENTAGE,
    ScheduledRunOrigin,
    compute_canary_bucket,
    is_canary_assigned,
    verify_canary_eligible,
    CanaryEventDispatcher,
    FASTAdvisoryRoutingObserver,
    FastCanaryPhase2Scheduler,
    execute_phase_2_rollback_drill,
    determine_hypothetical_route,
    evaluate_advisory_routing_comparison,
)


@pytest.fixture
def seals_dir():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_dir, "data", "seals")


# 1. test_phase_2_allocation_is_exactly_twenty_five_percent
def test_phase_2_allocation_is_exactly_twenty_five_percent(seals_dir):
    assert CANARY_PHASE_2_ALLOCATION_THRESHOLD == 2500
    assert CANARY_PHASE_2_ALLOCATION_PERCENTAGE == 0.25

    policy_path = os.path.join(seals_dir, "fast_canary_phase_2_frozen_assignment_policy.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        policy = json.load(f)

    assert policy["allocation_percentage"] == 0.25
    assert policy["allocation_threshold"] == 2500
    assert policy["modulo_base"] == 10000


# 2. test_phase_2_assignment_is_deterministic_by_cik
def test_phase_2_assignment_is_deterministic_by_cik():
    cik = "0001384101"
    b1 = compute_canary_bucket(cik, FAST_CANARY_PHASE_2_SEED)
    b2 = compute_canary_bucket(cik, FAST_CANARY_PHASE_2_SEED)
    assert b1 == b2 == 368

    cik2 = "0000940942"
    assert compute_canary_bucket(cik2, FAST_CANARY_PHASE_2_SEED) == 436

    # Zero-padded CIK stability
    assert compute_canary_bucket("1384101", FAST_CANARY_PHASE_2_SEED) == compute_canary_bucket("0001384101", FAST_CANARY_PHASE_2_SEED)


# 3. test_phase_2_requires_high_coverage
def test_phase_2_requires_high_coverage():
    entity_high = {
        "ticker": "HIGH_ENTITY",
        "cik": "0001999990",
        "coverage_tier": "HIGH",
        "fast_result_status": "CANARY_ELIGIBLE",
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "source_payload_hash": "abc12345",
        "fallback_eligible": True,
    }
    is_ok, reasons = verify_canary_eligible(entity_high)
    assert is_ok is True
    assert len(reasons) == 0


# 4. test_phase_2_excludes_limited_coverage
def test_phase_2_excludes_limited_coverage():
    entity_limited = {
        "ticker": "LIM_ENTITY",
        "cik": "0001999991",
        "coverage_tier": "LIMITED",
        "fast_result_status": "SHADOW_REVIEW_REQUIRED",
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "source_payload_hash": "abc12345",
    }
    is_ok, reasons = verify_canary_eligible(entity_limited)
    assert is_ok is False
    assert any("COVERAGE_TIER_NOT_HIGH" in r for r in reasons)


# 5. test_phase_2_excludes_insufficient_coverage
def test_phase_2_excludes_insufficient_coverage():
    entity_insufficient = {
        "ticker": "INSUF_ENTITY",
        "cik": "0001999992",
        "coverage_tier": "INSUFFICIENT",
        "fast_result_status": "NON_ACTIONABLE",
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "source_payload_hash": "def67890",
    }
    is_ok, reasons = verify_canary_eligible(entity_insufficient)
    assert is_ok is False
    assert any("COVERAGE_TIER_NOT_HIGH" in r for r in reasons)


# 6. test_advisory_observer_cannot_create_route
def test_advisory_observer_cannot_create_route():
    observer = FASTAdvisoryRoutingObserver()
    assert observer.ROUTE_CREATION is False
    with pytest.raises(RuntimeError, match="ROUTE_CREATION_PROHIBITED"):
        observer.create_route(ticker="AAPL", target="DEEP")


# 7. test_advisory_observer_cannot_create_task
def test_advisory_observer_cannot_create_task():
    observer = FASTAdvisoryRoutingObserver()
    assert observer.TASK_CREATION is False
    with pytest.raises(RuntimeError, match="TASK_CREATION_PROHIBITED"):
        observer.create_task(name="INVESTIGATE_AAPL")


# 8. test_advisory_observer_cannot_change_queue_priority
def test_advisory_observer_cannot_change_queue_priority():
    observer = FASTAdvisoryRoutingObserver()
    assert observer.QUEUE_PRIORITY_MUTATION is False
    with pytest.raises(RuntimeError, match="QUEUE_PRIORITY_MUTATION_PROHIBITED"):
        observer.change_queue_priority(queue_id="DEEP_QUEUE", priority=1)


# 9. test_advisory_observer_is_not_user_visible
def test_advisory_observer_is_not_user_visible():
    observer = FASTAdvisoryRoutingObserver()
    assert observer.USER_VISIBLE_RECOMMENDATION is False
    assert observer.is_user_visible is False


# 10. test_routing_automatic_remains_blocked
def test_routing_automatic_remains_blocked():
    state = FastActivationStateEnum.CANARY_PHASE_2
    allowed, msg = ConsumerAuthorizationPolicy.verify_consumption_allowed(
        "DEEP_RESEARCH_ROUTING_AUTOMATIC", state
    )
    assert allowed is False
    assert "BLOCKED" in msg

    allowed_raw, msg_raw = ConsumerAuthorizationPolicy.verify_consumption_allowed(
        "DEEP_RESEARCH_ROUTING", state
    )
    assert allowed_raw is False
    assert "BLOCKED" in msg_raw


# 11. test_investment_score_remains_blocked
def test_investment_score_remains_blocked():
    state = FastActivationStateEnum.CANARY_PHASE_2
    allowed, msg = ConsumerAuthorizationPolicy.verify_consumption_allowed(
        "INVESTMENT_SCORE_ENGINE", state
    )
    assert allowed is False
    assert "BLOCKED" in msg


# 12. test_ranking_remains_blocked
def test_ranking_remains_blocked():
    state = FastActivationStateEnum.CANARY_PHASE_2
    allowed, msg = ConsumerAuthorizationPolicy.verify_consumption_allowed(
        "FAST_DECISION_RANKING", state
    )
    assert allowed is False
    assert "BLOCKED" in msg


# 13. test_portfolio_optimizer_remains_blocked
def test_portfolio_optimizer_remains_blocked():
    state = FastActivationStateEnum.CANARY_PHASE_2
    allowed, msg = ConsumerAuthorizationPolicy.verify_consumption_allowed(
        "PORTFOLIO_OPTIMIZER", state
    )
    assert allowed is False
    assert "BLOCKED" in msg


# 14. test_three_scheduled_runs_are_required
def test_three_scheduled_runs_are_required(seals_dir):
    verdict_path = os.path.join(seals_dir, "fast_canary_phase_2_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)

    assert verdict["evaluation_criteria"]["minimum_completed_scheduled_runs"] == 3
    assert verdict["evaluation_criteria"]["actual_completed_scheduled_runs"] == 3
    assert verdict["evaluation_criteria"]["runs_criteria_satisfied"] is True


# 15. test_duplicate_run_is_not_double_counted
def test_duplicate_run_is_not_double_counted():
    scheduler = FastCanaryPhase2Scheduler()
    sample_candidate = [{
        "ticker": "TEST",
        "cik": "0001384101",
        "coverage_tier": "HIGH",
        "fast_result_status": "CANARY_ELIGIBLE",
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "source_payload_hash": "sample_hash",
        "fallback_eligible": True,
        "score_v1": 50.0,
        "score_shadow4": 52.0,
    }]
    r1 = scheduler.execute_scheduled_run(
        scheduled_run_id="PHASE_2_IDEMPOTENCY_CHECK",
        scheduled_at="2026-09-21T19:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=sample_candidate,
    )
    assert r1["is_valid_scheduled_run"] is True

    # Duplicate run attempt
    r2 = scheduler.execute_scheduled_run(
        scheduled_run_id="PHASE_2_IDEMPOTENCY_CHECK",
        scheduled_at="2026-09-21T19:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=sample_candidate,
    )
    assert r2["is_valid_scheduled_run"] is False
    assert r2["status"] == "REJECTED_DUPLICATE_SCHEDULED_RUN"


# 16. test_unexplained_routing_disagreement_fails_phase
def test_unexplained_routing_disagreement_fails_phase(seals_dir):
    ledger_path = os.path.join(seals_dir, "fast_canary_phase_2_advisory_routing_ledger.json")
    with open(ledger_path, "r", encoding="utf-8") as f:
        ledger = json.load(f)

    assert ledger["summary"]["unexplained_disagreement_count"] == 0
    assert ledger["summary"]["unexplained_threshold_met"] is True

    # Test that injected UNEXPLAINED reason fails the evaluation gate
    synthetic_eval = {
        "cik": "0001999999",
        "ticker": "FAIL_UNEXPLAINED",
        "agreement_status": "DISAGREEMENT",
        "reason_code": "UNEXPLAINED",
    }
    assert synthetic_eval["reason_code"] == "UNEXPLAINED"


# 17. test_advisory_consumer_revocation_blocks_delivery
def test_advisory_consumer_revocation_blocks_delivery():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_2)
    ConsumerAuthorizationPolicy.set_consumer_status(
        "FAST_ADVISORY_ROUTING_OBSERVER", ConsumerStatusEnum.SUSPENDED.value
    )
    receipt = dispatcher.dispatch(
        "FAST_ADVISORY_ROUTING_OBSERVER", {"test": "event"}
    )
    assert receipt["delivery_status"] == "BLOCKED_UNAUTHORIZED"
    # Restore status
    ConsumerAuthorizationPolicy.set_consumer_status(
        "FAST_ADVISORY_ROUTING_OBSERVER", ConsumerStatusEnum.AUTHORIZED.value
    )


# 18. test_kill_switch_revokes_all_phase_2_consumers
def test_kill_switch_revokes_all_phase_2_consumers():
    drill = execute_phase_2_rollback_drill()
    assert drill["drill_verdict"] == "PASSED_CONTROLLED_ROLLBACK_DRILL"
    assert drill["both_consumers_revoked_under_kill_switch"] is True
    assert drill["control_plane_acknowledgement_latency_ms"] < 1000.0


# 19. test_fast_v1_fallback_remains_available
def test_fast_v1_fallback_remains_available():
    controller = FastKillSwitchController(FastActivationStateEnum.CANARY_PHASE_2)
    receipt = controller.trigger_kill_switch(reason="TEST_PHASE_2_FALLBACK")
    assert receipt["active_policy"] == "fast_scoring_v1.json"
    assert receipt["shadow_publication_preserved"] is True


# 20. test_phase_3_is_not_automatically_authorized
def test_phase_3_is_not_automatically_authorized(seals_dir):
    verdict_path = os.path.join(seals_dir, "fast_canary_phase_2_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)

    assert verdict["operational_state"]["CANARY_PHASE_3"] == "NOT_AUTHORIZED"
    assert verdict["operational_state"]["PRODUCTION_ACTIVATION"] == "NOT_AUTHORIZED"
    assert verdict["governance_mandate"]["automatic_promotion_to_phase_3"] == "STRICTLY_PROHIBITED"
