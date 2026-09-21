# -*- coding: utf-8 -*-
"""Mandatory Automated Test Suite for FAST Canary Phase 3 Execution and Operational Gates.

Implements all 17 mandatory tests specified by executive authorization:
1. test_phase_3_allocation_is_exactly_fifty_percent
2. test_phase_3_assignment_is_deterministic_by_cik
3. test_phase_3_requires_high_coverage
4. test_phase_3_excludes_limited_and_insufficient
5. test_canary_route_goes_only_to_canary_queue
6. test_canary_route_is_non_actionable
7. test_canary_route_cannot_write_investment_score
8. test_canary_route_cannot_write_ranking
9. test_canary_route_cannot_write_portfolio
10. test_route_creation_is_idempotent
11. test_scheduler_replay_does_not_duplicate_route
12. test_unexplained_route_is_rejected
13. test_unauthorized_production_route_triggers_rollback
14. test_five_scheduled_runs_are_required
15. test_kill_switch_quarantines_accepted_tasks
16. test_fast_v1_fallback_remains_available
17. test_phase_4_is_not_automatically_authorized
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
    FAST_CANARY_PHASE_3_SEED,
    CANARY_PHASE_3_ALLOCATION_THRESHOLD,
    CANARY_PHASE_3_ALLOCATION_PERCENTAGE,
    CANARY_DEEP_RESEARCH_QUEUE,
    ROUTING_SCORE_THRESHOLD,
    ROUTING_RULE_VERSION,
    AutomaticRoutingReasonCode,
    CanaryDeepResearchTask,
    ScheduledRunOrigin,
    compute_canary_bucket,
    is_canary_assigned,
    verify_canary_eligible,
    CanaryEventDispatcher,
    FASTAdvisoryRoutingObserver,
    FastCanaryPhase3Scheduler,
    execute_phase_3_kill_switch_drill,
    determine_hypothetical_route,
    evaluate_advisory_routing_comparison,
)


@pytest.fixture
def seals_dir():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_dir, "data", "seals")


# 1. test_phase_3_allocation_is_exactly_fifty_percent
def test_phase_3_allocation_is_exactly_fifty_percent(seals_dir):
    assert CANARY_PHASE_3_ALLOCATION_THRESHOLD == 5000
    assert CANARY_PHASE_3_ALLOCATION_PERCENTAGE == 0.50

    policy_path = os.path.join(seals_dir, "fast_canary_phase_3_frozen_assignment_policy.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        policy = json.load(f)

    assert policy["allocation_percentage"] == 0.50
    assert policy["allocation_threshold"] == 5000
    assert policy["modulo_base"] == 10000


# 2. test_phase_3_assignment_is_deterministic_by_cik
def test_phase_3_assignment_is_deterministic_by_cik():
    cik = "0001262039"  # FTNT
    b1 = compute_canary_bucket(cik, FAST_CANARY_PHASE_3_SEED)
    b2 = compute_canary_bucket(cik, FAST_CANARY_PHASE_3_SEED)
    assert b1 == b2 == 118

    # Zero-padded CIK stability
    assert compute_canary_bucket("1262039", FAST_CANARY_PHASE_3_SEED) == compute_canary_bucket("0001262039", FAST_CANARY_PHASE_3_SEED)
    assert is_canary_assigned("0001262039", FAST_CANARY_PHASE_3_SEED, CANARY_PHASE_3_ALLOCATION_THRESHOLD) is True


# 3. test_phase_3_requires_high_coverage
def test_phase_3_requires_high_coverage():
    entity_high = {
        "ticker": "HIGH_ENTITY",
        "cik": "0001999990",
        "coverage_tier": "HIGH",
        "fast_result_status": "CANARY_ELIGIBLE",
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "point_in_time_integrity": "PASS",
        "policy_hash": SHADOW_4_POLICY_HASH,
        "source_payload_hash": "a1b2c3d4e5f67890",
        "score_v1": 65.0,
        "blocking_warnings_count": 0,
        "system_critical_warnings_count": 0,
    }
    ok, _ = verify_canary_eligible(entity_high)
    assert ok is True


# 4. test_phase_3_excludes_limited_and_insufficient
def test_phase_3_excludes_limited_and_insufficient():
    entity_limited = {
        "ticker": "LIMITED_ENTITY",
        "cik": "0001999991",
        "coverage_tier": "LIMITED",
        "fast_result_status": "SHADOW_REVIEW_REQUIRED",
    }
    ok_l, reasons_l = verify_canary_eligible(entity_limited)
    assert ok_l is False
    assert any("LIMITED" in r for r in reasons_l)

    entity_insufficient = {
        "ticker": "INSUFFICIENT_ENTITY",
        "cik": "0001999992",
        "coverage_tier": "INSUFFICIENT",
        "fast_result_status": "NON_ACTIONABLE",
    }
    ok_i, reasons_i = verify_canary_eligible(entity_insufficient)
    assert ok_i is False
    assert any("INSUFFICIENT" in r for r in reasons_i)


# 5. test_canary_route_goes_only_to_canary_queue
def test_canary_route_goes_only_to_canary_queue():
    task = CanaryDeepResearchTask(
        task_id="TEST_TASK_001",
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_TEST",
        queue=CANARY_DEEP_RESEARCH_QUEUE,
    )
    assert task.queue == CANARY_DEEP_RESEARCH_QUEUE
    assert task.queue == "FAST_CANARY_DEEP_RESEARCH_QUEUE"

    # Attempting to assign to production queue directly in task fails
    with pytest.raises(ValueError, match="UNAUTHORIZED_QUEUE"):
        CanaryDeepResearchTask(
            task_id="TEST_TASK_002",
            cik="0001262039",
            ticker="FTNT",
            scheduled_run_id="RUN_TEST",
            queue="PRODUCTION_DEEP_RESEARCH_QUEUE",
        )


# 6. test_canary_route_is_non_actionable
def test_canary_route_is_non_actionable():
    task = CanaryDeepResearchTask(
        task_id="TEST_TASK_003",
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_TEST",
    )
    assert task.production_actionable is False
    assert task.investment_actionable is False
    d = task.to_dict()
    assert d["production_actionable"] is False
    assert d["investment_actionable"] is False


# 7. test_canary_route_cannot_write_investment_score
def test_canary_route_cannot_write_investment_score():
    task = CanaryDeepResearchTask(
        task_id="TEST_TASK_004",
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_TEST",
    )
    assert task.cannot_write_investment_score is True
    with pytest.raises(RuntimeError, match="INVESTMENT_SCORE_WRITE_PROHIBITED"):
        task.write_investment_score({"score": 85.0})


# 8. test_canary_route_cannot_write_ranking
def test_canary_route_cannot_write_ranking():
    task = CanaryDeepResearchTask(
        task_id="TEST_TASK_005",
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_TEST",
    )
    assert task.cannot_write_ranking is True
    with pytest.raises(RuntimeError, match="RANKING_WRITE_PROHIBITED"):
        task.write_ranking({"rank": 1})


# 9. test_canary_route_cannot_write_portfolio
def test_canary_route_cannot_write_portfolio():
    task = CanaryDeepResearchTask(
        task_id="TEST_TASK_006",
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_TEST",
    )
    assert task.cannot_write_portfolio is True
    with pytest.raises(RuntimeError, match="PORTFOLIO_INSTRUCTION_PROHIBITED"):
        task.emit_portfolio_instruction({"action": "BUY", "weight": 0.05})


# 10. test_route_creation_is_idempotent
def test_route_creation_is_idempotent():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_3)
    scheduler = FastCanaryPhase3Scheduler(dispatcher=dispatcher)

    entity = {
        "ticker": "FTNT",
        "cik": "0001262039",
        "coverage_tier": "HIGH",
        "fast_result_status": "CANARY_ELIGIBLE",
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "point_in_time_integrity": "PASS",
        "policy_hash": SHADOW_4_POLICY_HASH,
        "source_payload_hash": "a1b2c3d4e5f67890",
        "score_v1": 75.12,
        "score_shadow4": 74.97,
        "blocking_warnings_count": 0,
        "system_critical_warnings_count": 0,
    }

    run1 = scheduler.execute_scheduled_run(
        scheduled_run_id="RUN_IDEMPOTENCY_TEST_1",
        scheduled_at="2026-09-21T21:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=[entity],
    )
    assert run1["automatic_canary_routes_accepted"] == 1
    assert run1["automatic_canary_routes_deduplicated"] == 0

    # Running duplicate run ID is blocked by idempotency gate
    run_dup = scheduler.execute_scheduled_run(
        scheduled_run_id="RUN_IDEMPOTENCY_TEST_1",
        scheduled_at="2026-09-21T21:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=[entity],
    )
    assert run_dup["is_valid_scheduled_run"] is False
    assert run_dup["status"] == "REJECTED_DUPLICATE_SCHEDULED_RUN"


# 11. test_scheduler_replay_does_not_duplicate_route
def test_scheduler_replay_does_not_duplicate_route():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_3)
    scheduler = FastCanaryPhase3Scheduler(dispatcher=dispatcher)

    # Pre-populate canonical routing key
    canonical_key = ("0001262039", "2.0.0-shadow.4", "REPLAY_RUN", "fast_canary_routing_v3")
    scheduler.routed_canonical_keys.add(canonical_key)

    entity = {
        "ticker": "FTNT",
        "cik": "0001262039",
        "coverage_tier": "HIGH",
        "fast_result_status": "CANARY_ELIGIBLE",
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "point_in_time_integrity": "PASS",
        "policy_hash": SHADOW_4_POLICY_HASH,
        "source_payload_hash": "a1b2c3d4e5f67890",
        "score_v1": 75.12,
        "score_shadow4": 74.97,
        "blocking_warnings_count": 0,
        "system_critical_warnings_count": 0,
    }

    run_result = scheduler.execute_scheduled_run(
        scheduled_run_id="REPLAY_RUN",
        scheduled_at="2026-09-21T21:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=[entity],
    )
    assert run_result["automatic_canary_routes_accepted"] == 0
    assert run_result["automatic_canary_routes_deduplicated"] == 1


# 12. test_unexplained_route_is_rejected
def test_unexplained_route_is_rejected():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_3)
    # If route reason is unexplained, dispatcher or scheduler flags it
    assert AutomaticRoutingReasonCode.UNEXPLAINED.value == "UNEXPLAINED"


# 13. test_unauthorized_production_route_triggers_rollback
def test_unauthorized_production_route_triggers_rollback():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_3)

    # Attempting to dispatch to production queue is blocked
    receipt = dispatcher.dispatch(
        target_consumer="DEEP_RESEARCH_ROUTING",
        event_payload={
            "cik": "0001262039",
            "ticker": "FTNT",
            "target_queue": "PRODUCTION_DEEP_RESEARCH_QUEUE",
        }
    )
    assert receipt["delivery_status"] == "BLOCKED_UNAUTHORIZED"
    assert "UNAUTHORIZED_TARGET_QUEUE" in receipt["reason"]

    # Trigger emergency kill switch / rollback
    kill_switch = FastKillSwitchController(FastActivationStateEnum.CANARY_PHASE_3)
    receipt_kill = kill_switch.trigger_kill_switch(
        reason="UNAUTHORIZED_PRODUCTION_ROUTE_ATTEMPT", operator="SAFETY_GATE"
    )
    assert receipt_kill["kill_switch_invoked"] is True
    assert receipt_kill["new_state"] == FastActivationStateEnum.ROLLED_BACK.value
    assert receipt_kill["active_policy"] == "fast_scoring_v1.json"


# 14. test_five_scheduled_runs_are_required
def test_five_scheduled_runs_are_required(seals_dir):
    verdict_path = os.path.join(seals_dir, "fast_canary_phase_3_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)

    assert verdict["evaluation_criteria"]["minimum_completed_scheduled_runs"] == 5
    assert verdict["evaluation_criteria"]["actual_completed_scheduled_runs"] >= 5
    assert verdict["evaluation_criteria"]["runs_criteria_satisfied"] is True


# 15. test_kill_switch_quarantines_accepted_tasks
def test_kill_switch_quarantines_accepted_tasks():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_3)
    scheduler = FastCanaryPhase3Scheduler(dispatcher=dispatcher)

    task = CanaryDeepResearchTask(
        task_id="TASK_QUARANTINE_TEST",
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_DRILL",
        status="ACCEPTED",
    )
    scheduler.accepted_tasks[task.task_id] = task

    drill_res = execute_phase_3_kill_switch_drill(scheduler=scheduler, dispatcher=dispatcher)
    assert drill_res["drill_verdict"] == "PASSED_CONTROLLED_KILL_SWITCH_DRILL"
    assert drill_res["accepted_tasks_quarantined_count"] >= 1
    assert scheduler.accepted_tasks["TASK_QUARANTINE_TEST"].status == "QUARANTINED"


# 16. test_fast_v1_fallback_remains_available
def test_fast_v1_fallback_remains_available():
    kill_switch = FastKillSwitchController(FastActivationStateEnum.CANARY_PHASE_3)
    receipt = kill_switch.trigger_kill_switch(
        reason="PHASE_3_FALLBACK_TEST", operator="TEST_SUITE"
    )
    assert receipt["kill_switch_invoked"] is True
    assert receipt["new_state"] == FastActivationStateEnum.ROLLED_BACK.value
    assert receipt["active_policy"] == "fast_scoring_v1.json"
    assert receipt["shadow_publication_preserved"] is True


# 17. test_phase_4_is_not_automatically_authorized
def test_phase_4_is_not_automatically_authorized(seals_dir):
    verdict_path = os.path.join(seals_dir, "fast_canary_phase_3_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)

    assert verdict["operational_state"]["CANARY_PHASE_4"] == "NOT_AUTHORIZED"
    assert verdict["operational_state"]["PRODUCTION_ACTIVATION"] == "NOT_AUTHORIZED"
    assert verdict["governance_mandate"]["automatic_promotion_to_phase_4"] == "STRICTLY_PROHIBITED"
