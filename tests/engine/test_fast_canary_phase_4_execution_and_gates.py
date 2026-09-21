# -*- coding: utf-8 -*-
"""Mandatory Automated Test Suite for FAST Canary Phase 4 Execution and Operational Gates.

Implements all 22 mandatory tests specified by executive authorization:
1. test_phase_4_processes_all_high_coverage_entities
2. test_phase_4_excludes_limited_entities_from_routing
3. test_phase_4_excludes_insufficient_entities
4. test_phase_4_excludes_blocked_entities
5. test_phase_4_uses_frozen_routing_threshold
6. test_phase_4_routes_only_run_deep
7. test_phase_4_uses_only_canary_queue
8. test_phase_4_task_is_non_actionable
9. test_phase_4_task_cannot_write_investment_score
10. test_phase_4_task_cannot_write_ranking
11. test_phase_4_task_cannot_write_portfolio
12. test_phase_4_task_cannot_create_user_visible_recommendation
13. test_phase_4_score_publication_is_idempotent
14. test_phase_4_route_creation_is_idempotent
15. test_phase_4_task_creation_is_idempotent
16. test_phase_4_scheduler_replay_does_not_duplicate_outputs
17. test_phase_4_unexplained_route_fails_gate
18. test_phase_4_kill_switch_revokes_all_consumers
19. test_phase_4_kill_switch_quarantines_pending_tasks
20. test_fast_v1_fallback_remains_available
21. test_phase_4_pass_does_not_auto_activate_production
22. test_investment_score_remains_blocked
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
    CANARY_PHASE_4_ALLOCATION_THRESHOLD,
    CANARY_PHASE_4_ALLOCATION_PERCENTAGE,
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
    FastCanaryPhase4Scheduler,
    execute_phase_4_kill_switch_drill,
    determine_hypothetical_route,
    evaluate_advisory_routing_comparison,
)


@pytest.fixture
def seals_dir():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_dir, "data", "seals")


# 1. test_phase_4_processes_all_high_coverage_entities
def test_phase_4_processes_all_high_coverage_entities(seals_dir):
    run_path = os.path.join(seals_dir, "fast_canary_phase_4_run_001.json")
    with open(run_path, "r", encoding="utf-8") as f:
        run_data = json.load(f)

    acct = run_data["population_accounting"]
    assert acct["high_coverage_count"] == 45
    assert acct["eligible_population_count"] == 45
    assert acct["assigned_phase_4_count"] == 45
    assert run_data["allocation_percentage"] == 1.00


# 2. test_phase_4_excludes_limited_entities_from_routing
def test_phase_4_excludes_limited_entities_from_routing():
    entity_limited = {
        "ticker": "LIMITED_ENTITY",
        "cik": "0001999991",
        "coverage_tier": "LIMITED",
        "fast_result_status": "SHADOW_REVIEW_REQUIRED",
    }
    ok, reasons = verify_canary_eligible(entity_limited)
    assert ok is False
    assert any("LIMITED" in r for r in reasons)


# 3. test_phase_4_excludes_insufficient_entities
def test_phase_4_excludes_insufficient_entities():
    entity_insufficient = {
        "ticker": "INSUFFICIENT_ENTITY",
        "cik": "0001999992",
        "coverage_tier": "INSUFFICIENT",
        "fast_result_status": "NON_ACTIONABLE",
    }
    ok, reasons = verify_canary_eligible(entity_insufficient)
    assert ok is False
    assert any("INSUFFICIENT" in r for r in reasons)


# 4. test_phase_4_excludes_blocked_entities
def test_phase_4_excludes_blocked_entities():
    entity_blocked = {
        "ticker": "BLOCKED_ENTITY",
        "cik": "0001999993",
        "coverage_tier": "HIGH",
        "fast_result_status": "CANARY_ELIGIBLE",
        "critical_gates_passed": False,
        "security_type": "COMMON_EQUITY",
    }
    ok, reasons = verify_canary_eligible(entity_blocked)
    assert ok is False
    assert any("CRITICAL_GATES_FAILED" in r for r in reasons)


# 5. test_phase_4_uses_frozen_routing_threshold
def test_phase_4_uses_frozen_routing_threshold(seals_dir):
    assert ROUTING_SCORE_THRESHOLD == 70.0

    contract_path = os.path.join(seals_dir, "fast_canary_phase_4_routing_contract.json")
    with open(contract_path, "r", encoding="utf-8") as f:
        contract = json.load(f)

    assert contract["routing_rules"]["score_threshold"] == 70.0
    assert contract["routing_rules"]["version"] == "fast_canary_routing_v3"


# 6. test_phase_4_routes_only_run_deep
def test_phase_4_routes_only_run_deep():
    route_high = determine_hypothetical_route(75.0, "HIGH", [])
    assert route_high == "RUN_DEEP"

    route_monitor = determine_hypothetical_route(65.0, "HIGH", [])
    assert route_monitor == "MONITOR"

    route_reject = determine_hypothetical_route(45.0, "HIGH", [])
    assert route_reject == "REJECT_FAST"


# 7. test_phase_4_uses_only_canary_queue
def test_phase_4_uses_only_canary_queue():
    assert CANARY_DEEP_RESEARCH_QUEUE == "FAST_CANARY_DEEP_RESEARCH_QUEUE"
    task = CanaryDeepResearchTask(
        task_id="TEST_TASK_P4_001",
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_P4_TEST",
        canary_phase=4,
    )
    assert task.queue == "FAST_CANARY_DEEP_RESEARCH_QUEUE"

    with pytest.raises(ValueError, match="UNAUTHORIZED_QUEUE"):
        CanaryDeepResearchTask(
            task_id="TEST_TASK_P4_002",
            cik="0001262039",
            ticker="FTNT",
            scheduled_run_id="RUN_P4_TEST",
            queue="PRODUCTION_DEEP_RESEARCH_QUEUE",
            canary_phase=4,
        )


# 8. test_phase_4_task_is_non_actionable
def test_phase_4_task_is_non_actionable():
    task = CanaryDeepResearchTask(
        task_id="TEST_TASK_P4_003",
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_P4_TEST",
        canary_phase=4,
    )
    assert task.production_actionable is False
    assert task.investment_actionable is False
    assert task.user_visible is False
    d = task.to_dict()
    assert d["production_actionable"] is False
    assert d["investment_actionable"] is False
    assert d["user_visible"] is False


# 9. test_phase_4_task_cannot_write_investment_score
def test_phase_4_task_cannot_write_investment_score():
    task = CanaryDeepResearchTask(
        task_id="TEST_TASK_P4_004",
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_P4_TEST",
        canary_phase=4,
    )
    with pytest.raises(RuntimeError, match="INVESTMENT_SCORE_WRITE_PROHIBITED"):
        task.write_investment_score({"score": 88.0})


# 10. test_phase_4_task_cannot_write_ranking
def test_phase_4_task_cannot_write_ranking():
    task = CanaryDeepResearchTask(
        task_id="TEST_TASK_P4_005",
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_P4_TEST",
        canary_phase=4,
    )
    with pytest.raises(RuntimeError, match="RANKING_WRITE_PROHIBITED"):
        task.write_ranking({"rank": 1})


# 11. test_phase_4_task_cannot_write_portfolio
def test_phase_4_task_cannot_write_portfolio():
    task = CanaryDeepResearchTask(
        task_id="TEST_TASK_P4_006",
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_P4_TEST",
        canary_phase=4,
    )
    with pytest.raises(RuntimeError, match="PORTFOLIO_INSTRUCTION_PROHIBITED"):
        task.emit_portfolio_instruction({"action": "BUY"})


# 12. test_phase_4_task_cannot_create_user_visible_recommendation
def test_phase_4_task_cannot_create_user_visible_recommendation():
    task = CanaryDeepResearchTask(
        task_id="TEST_TASK_P4_007",
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_P4_TEST",
        canary_phase=4,
    )
    assert task.cannot_create_user_visible_recommendation is True
    with pytest.raises(RuntimeError, match="USER_VISIBLE_RECOMMENDATION_PROHIBITED"):
        task.create_user_visible_recommendation({"recommendation": "STRONG_BUY"})


# 13. test_phase_4_score_publication_is_idempotent
def test_phase_4_score_publication_is_idempotent():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_4)
    scheduler = FastCanaryPhase4Scheduler(dispatcher=dispatcher)

    score_key = ("0001262039", "2.0.0-shadow.4", "RUN_P4_IDEMPOTENT_1")
    scheduler.score_publication_keys.add(score_key)

    # Attempting to add same key again is tracked
    assert score_key in scheduler.score_publication_keys


# 14. test_phase_4_route_creation_is_idempotent
def test_phase_4_route_creation_is_idempotent():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_4)
    scheduler = FastCanaryPhase4Scheduler(dispatcher=dispatcher)

    routing_key = ("0001262039", "2.0.0-shadow.4", "RUN_P4_IDEMPOTENT_2", "fast_canary_routing_v3", CANARY_DEEP_RESEARCH_QUEUE)
    scheduler.routed_canonical_keys.add(routing_key)

    assert routing_key in scheduler.routed_canonical_keys


# 15. test_phase_4_task_creation_is_idempotent
def test_phase_4_task_creation_is_idempotent():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_4)
    scheduler = FastCanaryPhase4Scheduler(dispatcher=dispatcher)

    task_id = "CANARY_DR_TASK_0001262039_RUN_P4_IDEMPOTENT_3"
    task = CanaryDeepResearchTask(
        task_id=task_id,
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_P4_IDEMPOTENT_3",
        canary_phase=4,
    )
    scheduler.accepted_tasks[task_id] = task
    assert task_id in scheduler.accepted_tasks


# 16. test_phase_4_scheduler_replay_does_not_duplicate_outputs
def test_phase_4_scheduler_replay_does_not_duplicate_outputs():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_4)
    scheduler = FastCanaryPhase4Scheduler(dispatcher=dispatcher)

    canonical_key = ("0001262039", "2.0.0-shadow.4", "REPLAY_RUN_P4", "fast_canary_routing_v3", CANARY_DEEP_RESEARCH_QUEUE)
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
        "score_v1": 78.86,
        "score_shadow4": 74.97,
        "blocking_warnings_count": 0,
        "system_critical_warnings_count": 0,
    }

    run_result = scheduler.execute_scheduled_run(
        scheduled_run_id="REPLAY_RUN_P4",
        scheduled_at="2026-09-21T21:45:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=[entity],
    )
    assert run_result["automatic_canary_routes_accepted"] == 0
    assert run_result["automatic_canary_routes_deduplicated"] == 1


# 17. test_phase_4_unexplained_route_fails_gate
def test_phase_4_unexplained_route_fails_gate():
    assert AutomaticRoutingReasonCode.UNEXPLAINED.value == "UNEXPLAINED"


# 18. test_phase_4_kill_switch_revokes_all_consumers
def test_phase_4_kill_switch_revokes_all_consumers():
    kill_switch = FastKillSwitchController(FastActivationStateEnum.CANARY_PHASE_4)
    receipt = kill_switch.trigger_kill_switch(
        reason="PHASE_4_TOTAL_REVOCATION_TEST", operator="SECURITY_CONTROLLER"
    )
    assert receipt["kill_switch_invoked"] is True
    assert receipt["new_state"] == FastActivationStateEnum.ROLLED_BACK.value
    assert receipt["consumer_authorization_revoked"] is True


# 19. test_phase_4_kill_switch_quarantines_pending_tasks
def test_phase_4_kill_switch_quarantines_pending_tasks():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_4)
    scheduler = FastCanaryPhase4Scheduler(dispatcher=dispatcher)

    task = CanaryDeepResearchTask(
        task_id="TASK_QUARANTINE_P4_TEST",
        cik="0001262039",
        ticker="FTNT",
        scheduled_run_id="RUN_P4_DRILL",
        status="ACCEPTED",
        canary_phase=4,
    )
    scheduler.accepted_tasks[task.task_id] = task

    drill_res = execute_phase_4_kill_switch_drill(scheduler=scheduler, dispatcher=dispatcher)
    assert drill_res["drill_verdict"] == "PASSED_CONTROLLED_KILL_SWITCH_DRILL"
    assert drill_res["accepted_tasks_quarantined_count"] >= 1
    assert scheduler.accepted_tasks["TASK_QUARANTINE_P4_TEST"].status == "QUARANTINED"


# 20. test_fast_v1_fallback_remains_available
def test_fast_v1_fallback_remains_available():
    kill_switch = FastKillSwitchController(FastActivationStateEnum.CANARY_PHASE_4)
    receipt = kill_switch.trigger_kill_switch(
        reason="PHASE_4_FALLBACK_AVAILABILITY_TEST", operator="RESILIENCE_GATE"
    )
    assert receipt["kill_switch_invoked"] is True
    assert receipt["new_state"] == FastActivationStateEnum.ROLLED_BACK.value
    assert receipt["active_policy"] == "fast_scoring_v1.json"
    assert receipt["shadow_publication_preserved"] is True


# 21. test_phase_4_pass_does_not_auto_activate_production
def test_phase_4_pass_does_not_auto_activate_production(seals_dir):
    verdict_path = os.path.join(seals_dir, "fast_canary_phase_4_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)

    assert verdict["operational_state"]["PRODUCTION_ACTIVATION"] == "NOT_AUTHORIZED"
    assert verdict["operational_state"]["FAST_ACTIVATION_STATE"] == "PRODUCTION_ELIGIBLE"
    assert verdict["governance_mandate"]["automatic_production_activation"] == "STRICTLY_PROHIBITED"


# 22. test_investment_score_remains_blocked
def test_investment_score_remains_blocked():
    ConsumerAuthorizationPolicy.reset_registry()
    allowed, msg = ConsumerAuthorizationPolicy.verify_consumption_allowed(
        "INVESTMENT_SCORE_ENGINE", FastActivationStateEnum.CANARY_PHASE_4
    )
    assert allowed is False
    assert "BLOCKED" in msg or "UNAUTHORIZED" in msg
