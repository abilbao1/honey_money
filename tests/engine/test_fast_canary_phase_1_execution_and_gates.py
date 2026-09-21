# -*- coding: utf-8 -*-
"""Mandatory Automated Test Suite for FAST Canary Phase 1 Execution and Operational Gates.

Implements all 16 mandatory tests specified by executive authorization:
1. test_phase_1_allocation_is_exactly_five_percent
2. test_canary_assignment_is_deterministic_by_cik
3. test_limited_entities_cannot_enter_phase_1
4. test_insufficient_entities_cannot_enter_phase_1
5. test_only_technical_comparison_consumer_is_authorized
6. test_routing_receives_zero_canary_events
7. test_investment_score_receives_zero_canary_events
8. test_ranking_receives_zero_canary_events
9. test_portfolio_optimizer_receives_zero_canary_events
10. test_manual_run_does_not_count_as_scheduled_run
11. test_duplicate_scheduled_run_is_not_double_counted
12. test_payload_hash_is_verified_before_delivery
13. test_consumer_revocation_blocks_subsequent_delivery
14. test_fast_v1_fallback_remains_available
15. test_system_critical_event_suspends_canary
16. test_phase_2_is_not_automatically_authorized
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
    FAST_CANARY_PHASE_1_SEED,
    CANARY_ALLOCATION_THRESHOLD,
    CANARY_ALLOCATION_PERCENTAGE,
    ScheduledRunOrigin,
    compute_canary_bucket,
    is_canary_assigned,
    verify_canary_eligible,
    CanaryEventDispatcher,
    FastCanaryPhase1Scheduler,
    execute_revocation_drill,
)


@pytest.fixture
def seals_dir():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_dir, "data", "seals")


# 1. test_phase_1_allocation_is_exactly_five_percent
def test_phase_1_allocation_is_exactly_five_percent(seals_dir):
    assert CANARY_ALLOCATION_THRESHOLD == 500
    assert CANARY_ALLOCATION_PERCENTAGE == 0.05

    policy_path = os.path.join(seals_dir, "fast_canary_phase_1_frozen_assignment_policy.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        policy = json.load(f)

    assert policy["allocation_percentage"] == 0.05
    assert policy["allocation_threshold"] == 500
    assert policy["modulo_base"] == 10000


# 2. test_canary_assignment_is_deterministic_by_cik
def test_canary_assignment_is_deterministic_by_cik():
    cik = "0001730168"
    b1 = compute_canary_bucket(cik, FAST_CANARY_PHASE_1_SEED)
    b2 = compute_canary_bucket(cik, FAST_CANARY_PHASE_1_SEED)
    assert b1 == b2 == 223

    cik2 = "0001877322"
    assert compute_canary_bucket(cik2, FAST_CANARY_PHASE_1_SEED) == 475

    # Zero-padded CIK stability
    assert compute_canary_bucket("1730168") == compute_canary_bucket("0001730168")


# 3. test_limited_entities_cannot_enter_phase_1
def test_limited_entities_cannot_enter_phase_1():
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


# 4. test_insufficient_entities_cannot_enter_phase_1
def test_insufficient_entities_cannot_enter_phase_1():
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


# 5. test_only_technical_comparison_consumer_is_authorized
def test_only_technical_comparison_consumer_is_authorized():
    state = FastActivationStateEnum.CANARY_PHASE_1
    allowed, msg = ConsumerAuthorizationPolicy.verify_consumption_allowed(
        "TECHNICAL_COMPARISON_CONSUMER", state
    )
    assert allowed is True

    for blocked_consumer in [
        "DEEP_RESEARCH_ROUTING",
        "INVESTMENT_SCORE_ENGINE",
        "FAST_DECISION_RANKING",
        "PORTFOLIO_OPTIMIZER",
    ]:
        b_allowed, b_msg = ConsumerAuthorizationPolicy.verify_consumption_allowed(
            blocked_consumer, state
        )
        assert b_allowed is False
        assert "BLOCKED" in b_msg or "UNAUTHORIZED" in b_msg


# 6. test_routing_receives_zero_canary_events
def test_routing_receives_zero_canary_events(seals_dir):
    audit_path = os.path.join(seals_dir, "fast_canary_phase_1_consumer_isolation_audit.json")
    with open(audit_path, "r", encoding="utf-8") as f:
        audit = json.load(f)

    assert audit["downstream_consumers_audit"]["DEEP_RESEARCH_ROUTING"]["events_received"] == 0
    assert audit["downstream_consumers_audit"]["DEEP_RESEARCH_ROUTING"]["authorized"] is False

    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_1)
    receipt = dispatcher.dispatch("DEEP_RESEARCH_ROUTING", {"test": 123})
    assert receipt["delivery_status"] == "BLOCKED_UNAUTHORIZED"


# 7. test_investment_score_receives_zero_canary_events
def test_investment_score_receives_zero_canary_events(seals_dir):
    audit_path = os.path.join(seals_dir, "fast_canary_phase_1_consumer_isolation_audit.json")
    with open(audit_path, "r", encoding="utf-8") as f:
        audit = json.load(f)

    assert audit["downstream_consumers_audit"]["INVESTMENT_SCORE_ENGINE"]["events_received"] == 0
    assert audit["downstream_consumers_audit"]["INVESTMENT_SCORE_ENGINE"]["authorized"] is False

    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_1)
    receipt = dispatcher.dispatch("INVESTMENT_SCORE_ENGINE", {"test": 123})
    assert receipt["delivery_status"] == "BLOCKED_UNAUTHORIZED"


# 8. test_ranking_receives_zero_canary_events
def test_ranking_receives_zero_canary_events(seals_dir):
    audit_path = os.path.join(seals_dir, "fast_canary_phase_1_consumer_isolation_audit.json")
    with open(audit_path, "r", encoding="utf-8") as f:
        audit = json.load(f)

    assert audit["downstream_consumers_audit"]["FAST_DECISION_RANKING"]["events_received"] == 0
    assert audit["downstream_consumers_audit"]["FAST_DECISION_RANKING"]["authorized"] is False

    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_1)
    receipt = dispatcher.dispatch("FAST_DECISION_RANKING", {"test": 123})
    assert receipt["delivery_status"] == "BLOCKED_UNAUTHORIZED"


# 9. test_portfolio_optimizer_receives_zero_canary_events
def test_portfolio_optimizer_receives_zero_canary_events(seals_dir):
    audit_path = os.path.join(seals_dir, "fast_canary_phase_1_consumer_isolation_audit.json")
    with open(audit_path, "r", encoding="utf-8") as f:
        audit = json.load(f)

    assert audit["downstream_consumers_audit"]["PORTFOLIO_OPTIMIZER"]["events_received"] == 0
    assert audit["downstream_consumers_audit"]["PORTFOLIO_OPTIMIZER"]["authorized"] is False

    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_1)
    receipt = dispatcher.dispatch("PORTFOLIO_OPTIMIZER", {"test": 123})
    assert receipt["delivery_status"] == "BLOCKED_UNAUTHORIZED"


# 10. test_manual_run_does_not_count_as_scheduled_run
def test_manual_run_does_not_count_as_scheduled_run():
    scheduler = FastCanaryPhase1Scheduler()
    res = scheduler.execute_scheduled_run(
        scheduled_run_id="CANARY_TEST_MANUAL",
        scheduled_at="2026-09-21T19:00:00Z",
        run_origin=ScheduledRunOrigin.MANUAL_CLI,
        candidate_entities=[],
    )
    assert res["is_valid_scheduled_run"] is False
    assert res["status"] == "REJECTED_INVALID_ORIGIN"


# 11. test_duplicate_scheduled_run_is_not_double_counted
def test_duplicate_scheduled_run_is_not_double_counted():
    scheduler = FastCanaryPhase1Scheduler()
    sample_candidate = [{
        "ticker": "TEST",
        "cik": "0001730168",
        "coverage_tier": "HIGH",
        "fast_result_status": "CANARY_ELIGIBLE",
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "source_payload_hash": "eb003cf6ca6d3c3b",
        "fallback_eligible": True,
    }]
    r1 = scheduler.execute_scheduled_run(
        scheduled_run_id="RUN_IDEMPOTENCY_CHECK",
        scheduled_at="2026-09-21T19:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=sample_candidate,
    )
    assert r1["is_valid_scheduled_run"] is True

    # Duplicate execution attempt with same run ID
    r2 = scheduler.execute_scheduled_run(
        scheduled_run_id="RUN_IDEMPOTENCY_CHECK",
        scheduled_at="2026-09-21T19:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=sample_candidate,
    )
    assert r2["is_valid_scheduled_run"] is False
    assert r2["status"] == "REJECTED_DUPLICATE_SCHEDULED_RUN"


# 12. test_payload_hash_is_verified_before_delivery
def test_payload_hash_is_verified_before_delivery():
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.CANARY_PHASE_1)
    corrupted_event = {
        "cik": "0001730168",
        "ticker": "AVGO",
        "payload_hash": "corrupted_hash_value",
    }
    receipt = dispatcher.dispatch(
        target_consumer="TECHNICAL_COMPARISON_CONSUMER",
        event_payload=corrupted_event,
        expected_payload_hash="eb003cf6ca6d3c3b",
    )
    assert receipt["delivery_status"] == "REJECTED_PAYLOAD_HASH_MISMATCH"


# 13. test_consumer_revocation_blocks_subsequent_delivery
def test_consumer_revocation_blocks_subsequent_delivery():
    drill = execute_revocation_drill()
    assert drill["drill_verdict"] == "PASSED_CONTROLLED_REVOCATION"
    assert drill["subsequent_delivery_blocked"] is True
    assert drill["control_plane_acknowledgement_latency_ms"] < 1000.0


# 14. test_fast_v1_fallback_remains_available
def test_fast_v1_fallback_remains_available():
    controller = FastKillSwitchController(FastActivationStateEnum.CANARY_PHASE_1)
    receipt = controller.trigger_kill_switch(reason="TEST_FALLBACK_INTEGRITY")
    assert receipt["kill_switch_invoked"] is True
    assert receipt["active_policy"] == "fast_scoring_v1.json"
    assert receipt["shadow_publication_preserved"] is True
    assert controller.shadow_publication_allowed is True


# 15. test_system_critical_event_suspends_canary
def test_system_critical_event_suspends_canary():
    controller = FastKillSwitchController(FastActivationStateEnum.CANARY_PHASE_1)
    receipt = controller.trigger_kill_switch(
        reason="SYSTEM_CRITICAL: DOWNSTREAM_LEAKAGE_DETECTED",
        operator="WATCHDOG_EMERGENCY",
    )
    assert receipt["new_state"] == FastActivationStateEnum.ROLLED_BACK.value
    assert receipt["consumer_authorization_revoked"] is True


# 16. test_phase_2_is_not_automatically_authorized
def test_phase_2_is_not_automatically_authorized(seals_dir):
    verdict_path = os.path.join(seals_dir, "fast_canary_phase_1_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)

    assert verdict["operational_state"]["CANARY_PHASE_2"] == "NOT_AUTHORIZED"
    assert verdict["operational_state"]["PRODUCTION_ACTIVATION"] == "NOT_AUTHORIZED"
    assert verdict["governance_mandate"]["automatic_promotion_to_phase_2"] == "STRICTLY_PROHIBITED"
