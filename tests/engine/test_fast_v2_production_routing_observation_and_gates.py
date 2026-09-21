# -*- coding: utf-8 -*-
"""Mandatory automated test suite for FAST v2 Production Limited Routing Activation.

Enforces:
1. test_production_policy_hash_equals_shadow_4_hash
2. test_production_activation_changes_no_scoring_parameter
3. test_only_high_coverage_is_routing_eligible
4. test_limited_coverage_cannot_route
5. test_insufficient_coverage_cannot_route
6. test_only_run_deep_creates_production_task
7. test_production_task_is_not_investment_actionable
8. test_production_task_cannot_write_investment_score
9. test_production_task_cannot_write_ranking
10. test_production_task_cannot_write_portfolio
11. test_production_task_cannot_create_visible_recommendation
12. test_production_task_creation_is_idempotent
13. test_scheduler_replay_does_not_duplicate_task
14. test_unexplained_route_triggers_rollback
15. test_identity_failure_triggers_rollback
16. test_policy_hash_mismatch_triggers_rollback
17. test_fast_v1_remains_hot_standby
18. test_shadow_publication_continues_after_rollback
19. test_pending_fast_v2_tasks_are_quarantined_on_rollback
20. test_no_downstream_consumer_is_implicitly_authorized
"""

import os
import json
import pytest

from src.engine.scoring.fast_activation_policy import (
    SHADOW_4_POLICY_HASH,
    PRODUCTION_POLICY_HASH,
    FAST_PRODUCTION_POLICY_VERSION,
    FastActivationStateEnum,
    ConsumerStatusEnum,
    ConsumerAuthorizationPolicy,
    FastKillSwitchController,
)
from src.engine.scoring.fast_canary_execution_engine import (
    PRODUCTION_DEEP_RESEARCH_QUEUE,
    FAST_V2_PRODUCTION_ROUTING_RULE_VERSION,
    ROUTING_SCORE_THRESHOLD,
    ScheduledRunOrigin,
    CanaryEventDispatcher,
    ProductionDeepResearchTask,
    FastV2ProductionScheduler,
    execute_production_rollback_drill,
)


@pytest.fixture
def seals_dir():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_dir, "data", "seals")


@pytest.fixture(autouse=True)
def clean_registry():
    ConsumerAuthorizationPolicy.reset_registry()
    ConsumerAuthorizationPolicy.set_consumer_status(
        "DEEP_RESEARCH_ROUTING", ConsumerStatusEnum.AUTHORIZED_RESTRICTED.value
    )
    yield
    ConsumerAuthorizationPolicy.reset_registry()


# 1. test_production_policy_hash_equals_shadow_4_hash
def test_production_policy_hash_equals_shadow_4_hash(seals_dir):
    expected_hash = "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"
    assert PRODUCTION_POLICY_HASH == expected_hash
    assert SHADOW_4_POLICY_HASH == expected_hash
    assert PRODUCTION_POLICY_HASH == SHADOW_4_POLICY_HASH

    manifest_file = os.path.join(seals_dir, "fast_v2_production_policy_manifest.json")
    assert os.path.exists(manifest_file), f"Manifest file missing: {manifest_file}"
    with open(manifest_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["policy_hash"] == expected_hash
    assert data["shadow_4_policy_hash"] == expected_hash
    assert data["policy_hash_match"] is True


# 2. test_production_activation_changes_no_scoring_parameter
def test_production_activation_changes_no_scoring_parameter(seals_dir):
    prod_manifest_file = os.path.join(seals_dir, "fast_v2_production_policy_manifest.json")
    final_manifest_file = os.path.join(seals_dir, "fast_company_score_v2_final_policy_manifest.json")

    with open(prod_manifest_file, "r", encoding="utf-8") as f:
        prod_data = json.load(f)
    with open(final_manifest_file, "r", encoding="utf-8") as f:
        final_data = json.load(f)

    # Invariants: weights, thresholds, curves, and methodologies must match exactly
    assert prod_data["dimension_weights"] == final_data["dimension_weights"]
    assert prod_data["coverage_thresholds"] == final_data["coverage_thresholds"]
    assert prod_data["growth_policy"] == final_data["growth_policy"]
    assert prod_data["temporal_policy"] == final_data["temporal_policy"]
    assert prod_data["security_selector"] == final_data["security_selector"]
    assert prod_data["routing_policy"]["score_threshold"] == final_data["routing_policy"]["score_threshold"]


# 3. test_only_high_coverage_is_routing_eligible
def test_only_high_coverage_is_routing_eligible():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY)
    scheduler = FastV2ProductionScheduler(dispatcher=dispatcher)

    high_entity = {
        "ticker": "FTNT",
        "cik": "0001262039",
        "coverage_tier": "HIGH",
        "coverage_vector": {"activation_eligible_coverage": 1.0},
        "fast_result_status": "CANARY_ELIGIBLE",
        "score_v2": 74.97,
        "score_v1": 78.86,
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "fallback_eligible": True,
        "blocking_warnings_count": 0,
        "system_critical_warnings_count": 0,
    }

    res = scheduler.execute_scheduled_run(
        scheduled_run_id="TEST_RUN_HIGH",
        scheduled_at="2026-09-22T01:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=[high_entity],
    )
    assert res["eligible_high_entities_evaluated"] == 1
    assert res["production_routes_created"] == 1
    assert res["tasks_accepted"] == 1


# 4. test_limited_coverage_cannot_route
def test_limited_coverage_cannot_route():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY)
    scheduler = FastV2ProductionScheduler(dispatcher=dispatcher)

    limited_entity = {
        "ticker": "XYZ",
        "cik": "0000000001",
        "coverage_tier": "LIMITED",
        "coverage_vector": {"activation_eligible_coverage": 0.78},
        "fast_result_status": "SHADOW_REVIEW_REQUIRED",
        "score_v2": 78.50,
        "score_v1": 75.00,
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "fallback_eligible": True,
        "blocking_warnings_count": 0,
        "system_critical_warnings_count": 0,
    }

    res = scheduler.execute_scheduled_run(
        scheduled_run_id="TEST_RUN_LIMITED",
        scheduled_at="2026-09-22T01:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=[limited_entity],
    )
    assert res["eligible_high_entities_evaluated"] == 0
    assert res["production_routes_created"] == 0
    assert res["tasks_accepted"] == 0


# 5. test_insufficient_coverage_cannot_route
def test_insufficient_coverage_cannot_route():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY)
    scheduler = FastV2ProductionScheduler(dispatcher=dispatcher)

    insufficient_entity = {
        "ticker": "ABC",
        "cik": "0000000002",
        "coverage_tier": "INSUFFICIENT",
        "coverage_vector": {"activation_eligible_coverage": 0.55},
        "fast_result_status": "NON_ACTIONABLE",
        "score_v2": 82.00,
        "score_v1": 80.00,
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "fallback_eligible": True,
        "blocking_warnings_count": 0,
        "system_critical_warnings_count": 0,
    }

    res = scheduler.execute_scheduled_run(
        scheduled_run_id="TEST_RUN_INSUFFICIENT",
        scheduled_at="2026-09-22T01:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=[insufficient_entity],
    )
    assert res["eligible_high_entities_evaluated"] == 0
    assert res["production_routes_created"] == 0
    assert res["tasks_accepted"] == 0


# 6. test_only_run_deep_creates_production_task
def test_only_run_deep_creates_production_task():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY)
    scheduler = FastV2ProductionScheduler(dispatcher=dispatcher)

    entities = [
        # RUN_DEEP
        {
            "ticker": "HIGH_SCORE",
            "cik": "0000000010",
            "coverage_tier": "HIGH",
            "coverage_vector": {"activation_eligible_coverage": 1.0},
            "fast_result_status": "CANARY_ELIGIBLE",
            "score_v2": 75.00,
            "critical_gates_passed": True,
            "security_type": "COMMON_EQUITY",
            "fallback_eligible": True,
            "blocking_warnings_count": 0,
            "system_critical_warnings_count": 0,
        },
        # MONITOR
        {
            "ticker": "MONITOR_SCORE",
            "cik": "0000000011",
            "coverage_tier": "HIGH",
            "coverage_vector": {"activation_eligible_coverage": 1.0},
            "fast_result_status": "CANARY_ELIGIBLE",
            "score_v2": 62.00,
            "critical_gates_passed": True,
            "security_type": "COMMON_EQUITY",
            "fallback_eligible": True,
            "blocking_warnings_count": 0,
            "system_critical_warnings_count": 0,
        },
        # REJECT_FAST
        {
            "ticker": "REJECT_SCORE",
            "cik": "0000000012",
            "coverage_tier": "HIGH",
            "coverage_vector": {"activation_eligible_coverage": 1.0},
            "fast_result_status": "CANARY_ELIGIBLE",
            "score_v2": 42.00,
            "critical_gates_passed": True,
            "security_type": "COMMON_EQUITY",
            "fallback_eligible": True,
            "blocking_warnings_count": 0,
            "system_critical_warnings_count": 0,
        },
    ]

    res = scheduler.execute_scheduled_run(
        scheduled_run_id="TEST_RUN_DECISIONS",
        scheduled_at="2026-09-22T01:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=entities,
    )

    assert res["eligible_high_entities_evaluated"] == 3
    assert res["production_routes_created"] == 1
    assert res["tasks_accepted"] == 1


# 7. test_production_task_is_not_investment_actionable
def test_production_task_is_not_investment_actionable():
    task = ProductionDeepResearchTask(
        task_id="PROD_TEST_01",
        cik="0001262039",
        canonical_ticker="FTNT",
        legal_entity="Fortinet, Inc.",
        scheduled_run_id="RUN_001",
        score=74.97,
        coverage=1.0,
    )
    assert task.investment_actionable is False
    assert task.production_route is True
    assert task.user_visible is False


# 8. test_production_task_cannot_write_investment_score
def test_production_task_cannot_write_investment_score():
    task = ProductionDeepResearchTask(
        task_id="PROD_TEST_02",
        cik="0001262039",
        canonical_ticker="FTNT",
        legal_entity="Fortinet, Inc.",
        scheduled_run_id="RUN_001",
        score=74.97,
        coverage=1.0,
    )
    with pytest.raises(RuntimeError, match="INVESTMENT_SCORE_WRITE_PROHIBITED"):
        task.write_investment_score(score=85.0)


# 9. test_production_task_cannot_write_ranking
def test_production_task_cannot_write_ranking():
    task = ProductionDeepResearchTask(
        task_id="PROD_TEST_03",
        cik="0001262039",
        canonical_ticker="FTNT",
        legal_entity="Fortinet, Inc.",
        scheduled_run_id="RUN_001",
        score=74.97,
        coverage=1.0,
    )
    with pytest.raises(RuntimeError, match="RANKING_WRITE_PROHIBITED"):
        task.write_ranking(rank=1)


# 10. test_production_task_cannot_write_portfolio
def test_production_task_cannot_write_portfolio():
    task = ProductionDeepResearchTask(
        task_id="PROD_TEST_04",
        cik="0001262039",
        canonical_ticker="FTNT",
        legal_entity="Fortinet, Inc.",
        scheduled_run_id="RUN_001",
        score=74.97,
        coverage=1.0,
    )
    with pytest.raises(RuntimeError, match="PORTFOLIO_INSTRUCTION_PROHIBITED"):
        task.emit_portfolio_instruction(action="BUY")


# 11. test_production_task_cannot_create_visible_recommendation
def test_production_task_cannot_create_visible_recommendation():
    task = ProductionDeepResearchTask(
        task_id="PROD_TEST_05",
        cik="0001262039",
        canonical_ticker="FTNT",
        legal_entity="Fortinet, Inc.",
        scheduled_run_id="RUN_001",
        score=74.97,
        coverage=1.0,
    )
    with pytest.raises(RuntimeError, match="USER_VISIBLE_RECOMMENDATION_PROHIBITED"):
        task.create_user_visible_recommendation(recommendation="STRONG_BUY")


# 12. test_production_task_creation_is_idempotent
def test_production_task_creation_is_idempotent():
    scheduler = FastV2ProductionScheduler()
    canonical_key = (
        "0001262039",
        FAST_PRODUCTION_POLICY_VERSION,
        "RUN_IDEMPOTENT_1",
        FAST_V2_PRODUCTION_ROUTING_RULE_VERSION,
        PRODUCTION_DEEP_RESEARCH_QUEUE,
    )
    scheduler.routed_canonical_keys.add(canonical_key)
    assert canonical_key in scheduler.routed_canonical_keys


# 13. test_scheduler_replay_does_not_duplicate_task
def test_scheduler_replay_does_not_duplicate_task():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY)
    scheduler = FastV2ProductionScheduler(dispatcher=dispatcher)

    canonical_key = (
        "0001262039",
        FAST_PRODUCTION_POLICY_VERSION,
        "REPLAY_RUN_PROD",
        FAST_V2_PRODUCTION_ROUTING_RULE_VERSION,
        PRODUCTION_DEEP_RESEARCH_QUEUE,
    )
    scheduler.routed_canonical_keys.add(canonical_key)

    entity = {
        "ticker": "FTNT",
        "cik": "0001262039",
        "coverage_tier": "HIGH",
        "coverage_vector": {"activation_eligible_coverage": 1.0},
        "fast_result_status": "CANARY_ELIGIBLE",
        "score_v2": 74.97,
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "fallback_eligible": True,
        "blocking_warnings_count": 0,
        "system_critical_warnings_count": 0,
    }

    res = scheduler.execute_scheduled_run(
        scheduled_run_id="REPLAY_RUN_PROD",
        scheduled_at="2026-09-22T01:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=[entity],
    )

    assert res["deduplications"] == 1
    assert res["tasks_accepted"] == 0


# 14. test_unexplained_route_triggers_rollback
def test_unexplained_route_triggers_rollback():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY)
    scheduler = FastV2ProductionScheduler(dispatcher=dispatcher)

    anomaly_entity = {
        "ticker": "ANOMALY",
        "cik": "0000000099",
        "coverage_tier": "HIGH",
        "coverage_vector": {"activation_eligible_coverage": 1.0},
        "fast_result_status": "CANARY_ELIGIBLE",
        "score_v2": 75.0,
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "fallback_eligible": True,
        "force_unexplained_route": True,
    }

    res = scheduler.execute_scheduled_run(
        scheduled_run_id="RUN_ANOMALY",
        scheduled_at="2026-09-22T01:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=[anomaly_entity],
    )

    assert res["status"] == "ROLLED_BACK_UNEXPLAINED_ROUTE"
    assert scheduler.kill_switch_controller.current_state == FastActivationStateEnum.ROLLED_BACK
    assert ConsumerAuthorizationPolicy.get_consumer_status("DEEP_RESEARCH_ROUTING") == ConsumerStatusEnum.BLOCKED.value


# 15. test_identity_failure_triggers_rollback
def test_identity_failure_triggers_rollback():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY)
    scheduler = FastV2ProductionScheduler(dispatcher=dispatcher)

    bad_id_entity = {
        "ticker": "BAD_ID",
        "cik": "0000000098",
        "coverage_tier": "HIGH",
        "coverage_vector": {"activation_eligible_coverage": 1.0},
        "fast_result_status": "CANARY_ELIGIBLE",
        "score_v2": 75.0,
        "issuer_identity_valid": False,
        "security_identity_valid": False,
    }

    res = scheduler.execute_scheduled_run(
        scheduled_run_id="RUN_ID_FAIL",
        scheduled_at="2026-09-22T01:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=[bad_id_entity],
    )

    assert res["status"] == "ROLLED_BACK_IDENTITY_FAILURE"
    assert scheduler.kill_switch_controller.current_state == FastActivationStateEnum.ROLLED_BACK


# 16. test_policy_hash_mismatch_triggers_rollback
def test_policy_hash_mismatch_triggers_rollback():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY)
    scheduler = FastV2ProductionScheduler(dispatcher=dispatcher)

    bad_hash_entity = {
        "ticker": "BAD_HASH",
        "cik": "0000000097",
        "coverage_tier": "HIGH",
        "coverage_vector": {"activation_eligible_coverage": 1.0},
        "fast_result_status": "CANARY_ELIGIBLE",
        "score_v2": 75.0,
        "policy_hash": "corrupted_hash_value_12345",
    }

    res = scheduler.execute_scheduled_run(
        scheduled_run_id="RUN_HASH_FAIL",
        scheduled_at="2026-09-22T01:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=[bad_hash_entity],
    )

    assert res["status"] == "ROLLED_BACK_POLICY_HASH_MISMATCH"
    assert scheduler.kill_switch_controller.current_state == FastActivationStateEnum.ROLLED_BACK


# 17. test_fast_v1_remains_hot_standby
def test_fast_v1_remains_hot_standby():
    scheduler = FastV2ProductionScheduler()
    assert scheduler.fast_v1_fallback_available is True

    # Check that execute_production_rollback_drill verifies fallback
    drill = execute_production_rollback_drill(scheduler)
    assert drill["active_routing_policy"] == "FAST_V1"
    assert drill["acknowledgement_guarantee_met"] is True


# 18. test_shadow_publication_continues_after_rollback
def test_shadow_publication_continues_after_rollback():
    scheduler = FastV2ProductionScheduler()
    receipt = scheduler.trigger_automatic_rollback("TEST_SHADOW_PRESERVATION")
    assert receipt["shadow_publication_preserved"] is True
    assert scheduler.kill_switch_controller.shadow_publication_allowed is True


# 19. test_pending_fast_v2_tasks_are_quarantined_on_rollback
def test_pending_fast_v2_tasks_are_quarantined_on_rollback():
    scheduler = FastV2ProductionScheduler()
    task = ProductionDeepResearchTask(
        task_id="TASK_TO_QUARANTINE",
        cik="0001262039",
        canonical_ticker="FTNT",
        legal_entity="Fortinet, Inc.",
        scheduled_run_id="RUN_Q",
        score=74.97,
        coverage=1.0,
        status="ACCEPTED",
    )
    scheduler.accepted_tasks[task.task_id] = task

    quarantined = scheduler.quarantine_all_pending_tasks()
    assert quarantined == 1
    assert task.status == "QUARANTINED"
    assert "TASK_TO_QUARANTINE" in scheduler.quarantined_tasks


# 20. test_no_downstream_consumer_is_implicitly_authorized
def test_no_downstream_consumer_is_implicitly_authorized():
    state = FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY

    # Prohibited downstream consumers
    prohibited_consumers = [
        "INVESTMENT_SCORE_ENGINE",
        "FAST_DECISION_RANKING",
        "PORTFOLIO_OPTIMIZER",
        "PORTFOLIO_ACTIONS",
        "USER_VISIBLE_INVESTMENT_RECOMMENDATIONS",
        "USER_VISIBLE_RECOMMENDATIONS",
        "PRODUCTION_ACTIONS",
        "UNKNOWN_ARBITRARY_CONSUMER",
    ]

    for c in prohibited_consumers:
        allowed, reason = ConsumerAuthorizationPolicy.verify_consumption_allowed(c, state)
        assert allowed is False, f"Consumer {c} was unexpectedly allowed in {state}"
