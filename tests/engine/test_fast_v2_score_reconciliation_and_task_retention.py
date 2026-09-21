# -*- coding: utf-8 -*-
"""Mandatory test suite for FAST v2 score reconciliation, input lineage, and task retention contracts.

Enforces:
1. test_same_policy_and_same_inputs_reproduce_same_output
2. test_policy_hash_is_distinct_from_input_hash
3. test_input_hash_is_distinct_from_output_hash
4. test_score_change_has_complete_input_attribution
5. test_unexplained_score_change_triggers_rollback
6. test_threshold_crossing_has_authorized_filing_lineage
7. test_point_in_time_cutoff_is_respected
8. test_pending_tasks_are_quarantined_not_deleted
9. test_completed_task_audit_records_are_immutable
10. test_kill_switch_cannot_purge_audit_evidence
11. test_fast_v1_remains_hot_standby
12. test_no_new_consumer_is_authorized
"""

import os
import json
import pytest

from src.engine.scoring.fast_activation_policy import (
    PRODUCTION_POLICY_HASH,
    SHADOW_4_POLICY_HASH,
    FAST_PRODUCTION_POLICY_VERSION,
    FastActivationStateEnum,
    ConsumerStatusEnum,
    ConsumerAuthorizationPolicy,
)
from src.engine.scoring.fast_canary_execution_engine import (
    PRODUCTION_DEEP_RESEARCH_QUEUE,
    FAST_V2_PRODUCTION_ROUTING_RULE_VERSION,
    ROUTING_SCORE_THRESHOLD,
    ScheduledRunOrigin,
    CanaryEventDispatcher,
    ProductionDeepResearchTask,
    FastV2ProductionScheduler,
    compute_input_bundle_hash,
    compute_output_payload_hash,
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
    ConsumerAuthorizationPolicy.set_consumer_status(
        "INVESTMENT_SCORE_ENGINE", ConsumerStatusEnum.BLOCKED.value
    )
    ConsumerAuthorizationPolicy.set_consumer_status(
        "FAST_DECISION_RANKING", ConsumerStatusEnum.BLOCKED.value
    )
    ConsumerAuthorizationPolicy.set_consumer_status(
        "PORTFOLIO_OPTIMIZER", ConsumerStatusEnum.BLOCKED.value
    )
    ConsumerAuthorizationPolicy.set_consumer_status(
        "PORTFOLIO_ACTIONS", ConsumerStatusEnum.BLOCKED.value
    )
    ConsumerAuthorizationPolicy.set_consumer_status(
        "USER_VISIBLE_INVESTMENT_RECOMMENDATIONS", ConsumerStatusEnum.BLOCKED.value
    )
    yield
    ConsumerAuthorizationPolicy.reset_registry()


def test_same_policy_and_same_inputs_reproduce_same_output(seals_dir):
    """Verifies that identical policy hash and identical input bundle produce identical output payload hash and score."""
    sample_entity = {
        "cik": "0000789019",
        "ticker": "MSFT",
        "canonical_cohort": "COHORT_1",
        "reporting_model": "STANDARD_GROSS_MARGIN_REPORTED",
        "history_length": "5P_COMPLETE",
        "security_type": "COMMON_EQUITY",
        "coverage_vector": {"activation_eligible_coverage": 1.0},
    }
    cutoff = "2026-09-18T00:00:00Z"
    
    inp_hash_1 = compute_input_bundle_hash(sample_entity, cutoff=cutoff)
    inp_hash_2 = compute_input_bundle_hash(sample_entity, cutoff=cutoff)
    assert inp_hash_1 == inp_hash_2
    
    out_hash_1 = compute_output_payload_hash(
        policy_version=FAST_PRODUCTION_POLICY_VERSION,
        policy_hash=PRODUCTION_POLICY_HASH,
        input_bundle_hash=inp_hash_1,
        score=80.90,
        executed_route="RUN_DEEP",
        coverage_tier="HIGH",
        status="PRODUCTION_ELIGIBLE",
    )
    out_hash_2 = compute_output_payload_hash(
        policy_version=FAST_PRODUCTION_POLICY_VERSION,
        policy_hash=PRODUCTION_POLICY_HASH,
        input_bundle_hash=inp_hash_2,
        score=80.90,
        executed_route="RUN_DEEP",
        coverage_tier="HIGH",
        status="PRODUCTION_ELIGIBLE",
    )
    assert out_hash_1 == out_hash_2

    # Verify reconciliation artifact has 100% reproducibility
    rec_path = os.path.join(seals_dir, "fast_v2_canary_to_production_score_reconciliation.json")
    with open(rec_path, "r", encoding="utf-8") as f:
        rec_data = json.load(f)
    assert rec_data["summary"]["score_reproducibility_rate"] == 1.0
    assert rec_data["summary"]["max_reconciliation_residual"] <= 0.0001
    assert rec_data["summary"]["same_input_reproducibility_failures"] == 0


def test_policy_hash_is_distinct_from_input_hash(seals_dir):
    """Verifies that policy_hash and input_bundle_hash are strictly distinct."""
    ledger_path = os.path.join(seals_dir, "fast_v2_policy_input_output_hash_ledger.json")
    with open(ledger_path, "r", encoding="utf-8") as f:
        ledger_data = json.load(f)
    
    assert ledger_data["summary"]["policy_vs_input_distinct_rate"] == 1.0
    for r in ledger_data["records"]:
        assert r["policy_hash"] != r["input_bundle_hash"]
        assert r["policy_vs_input_distinct"] is True


def test_input_hash_is_distinct_from_output_hash(seals_dir):
    """Verifies that input_bundle_hash and output_payload_hash are strictly distinct."""
    ledger_path = os.path.join(seals_dir, "fast_v2_policy_input_output_hash_ledger.json")
    with open(ledger_path, "r", encoding="utf-8") as f:
        ledger_data = json.load(f)
    
    assert ledger_data["summary"]["input_vs_output_distinct_rate"] == 1.0
    for r in ledger_data["records"]:
        assert r["input_bundle_hash"] != r["output_payload_hash"]
        assert r["input_vs_output_distinct"] is True


def test_score_change_has_complete_input_attribution(seals_dir):
    """Verifies that every score comparison has complete input attribution and zero unexplained residuals."""
    rec_path = os.path.join(seals_dir, "fast_v2_canary_to_production_score_reconciliation.json")
    with open(rec_path, "r", encoding="utf-8") as f:
        rec_data = json.load(f)
    
    assert rec_data["summary"]["unexplained_score_changes"] == 0
    for ent in rec_data["entities"]:
        assert ent["reconciliation_residual"] <= 0.0001
        assert "delta_attribution" in ent
        assert ent["input_change_classification"] in {
            "IDENTICAL_INPUT_BUNDLE",
            "NEW_AUTHORIZED_FILING",
            "AUTHORIZED_POINT_IN_TIME_ADVANCE",
            "CORPORATE_ACTION_CHANGE",
            "COMPONENT_STATUS_CHANGE",
            "COVERAGE_CHANGE",
        }


def test_unexplained_score_change_triggers_rollback():
    """Verifies that an unexplained route or score change triggers automatic rollback."""
    dispatcher = CanaryEventDispatcher(FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY)
    scheduler = FastV2ProductionScheduler(dispatcher=dispatcher)
    
    entity_anomaly = {
        "cik": "0000789019",
        "ticker": "MSFT",
        "score_shadow4": 80.90,
        "score_v1": 82.51,
        "coverage_tier": "HIGH",
        "fast_result_status": "PRODUCTION_ELIGIBLE",
        "coverage_vector": {"activation_eligible_coverage": 1.0},
        "critical_gates_passed": True,
        "security_type": "COMMON_EQUITY",
        "force_unexplained_route": True,
    }
    
    res = scheduler.execute_scheduled_run(
        scheduled_run_id="RUN_ANOMALY",
        scheduled_at="2026-09-22T01:00:00Z",
        run_origin=ScheduledRunOrigin.SYSTEM_SCHEDULER,
        candidate_entities=[entity_anomaly],
    )
    assert res["status"] == "ROLLED_BACK_UNEXPLAINED_ROUTE"
    assert scheduler.kill_switch_controller.current_state == FastActivationStateEnum.ROLLED_BACK
    assert ConsumerAuthorizationPolicy.get_consumer_status("DEEP_RESEARCH_ROUTING") == ConsumerStatusEnum.BLOCKED.value


def test_threshold_crossing_has_authorized_filing_lineage(seals_dir):
    """Verifies that priority entities (NVDA, AAPL, ADSK, ISRG, MSFT) have verified cutoff compliance and zero unexplained crossings."""
    tc_path = os.path.join(seals_dir, "fast_v2_production_threshold_crossing_audit.json")
    with open(tc_path, "r", encoding="utf-8") as f:
        tc_data = json.load(f)
    
    priority_tickers = {"NVDA", "AAPL", "ADSK", "ISRG", "MSFT"}
    found_priority = set()
    
    for r in tc_data["records"]:
        if r["ticker"] in priority_tickers:
            found_priority.add(r["ticker"])
            assert r["canary_route"] == "RUN_DEEP"
            assert r["production_route"] == "RUN_DEEP"
            assert r["threshold_crossing"] is False
            assert r["cutoff_compliance"] == "COMPLIANT"
            assert r["score_at_production_cutoff"] >= ROUTING_SCORE_THRESHOLD
    
    assert found_priority == priority_tickers
    assert tc_data["verdict"] == "ZERO_UNEXPLAINED_CROSSINGS"


def test_point_in_time_cutoff_is_respected(seals_dir):
    """Verifies that all evaluated entities comply strictly with point-in-time cutoff (zero forward leakage)."""
    lineage_path = os.path.join(seals_dir, "fast_v2_production_input_lineage_audit.json")
    with open(lineage_path, "r", encoding="utf-8") as f:
        lineage_data = json.load(f)
    
    assert lineage_data["lineage_verification_verdict"] == "VERIFIED_UNCONTAMINATED"
    assert lineage_data["summary"]["forward_looking_leaks"] == 0
    for r in lineage_data["records"]:
        assert r["point_in_time_cutoff"] == "2026-09-18T00:00:00Z"
        assert r["cutoff_compliance"] == "COMPLIANT_PRE_CUTOFF_ONLY"
        assert r["source_filings_lineage"]["forward_looking_contamination"] is False


def test_pending_tasks_are_quarantined_not_deleted():
    """Verifies that pending tasks transition to QUARANTINED during rollback and cannot be deleted."""
    scheduler = FastV2ProductionScheduler()
    task = ProductionDeepResearchTask(
        task_id="PROD_TASK_PENDING_001",
        cik="0001262039",
        canonical_ticker="FTNT",
        legal_entity="Fortinet, Inc.",
        scheduled_run_id="RUN_001",
        score=74.97,
        coverage=1.0,
        status="ACCEPTED",
    )
    scheduler.accepted_tasks[task.task_id] = task
    
    # Trigger rollback
    scheduler.trigger_automatic_rollback("SIMULATED_TEST_ROLLBACK")
    
    assert task.status == "QUARANTINED"
    assert task.task_id in scheduler.quarantined_tasks
    assert task.cancellation_lineage is not None
    assert task.cancellation_lineage["previous_status"] == "ACCEPTED_AND_PENDING"
    
    # Verify deletion is strictly prohibited
    with pytest.raises(RuntimeError, match="TASK_DELETION_PROHIBITED"):
        task.delete()
    with pytest.raises(RuntimeError, match="TASK_DELETION_PROHIBITED"):
        scheduler.delete_task(task.task_id)


def test_completed_task_audit_records_are_immutable():
    """Verifies that completed tasks retain immutable audit records and are not modified by rollback."""
    scheduler = FastV2ProductionScheduler()
    completed_task = ProductionDeepResearchTask(
        task_id="PROD_TASK_COMPLETED_001",
        cik="0000789019",
        canonical_ticker="MSFT",
        legal_entity="Microsoft Corporation",
        scheduled_run_id="RUN_001",
        score=80.90,
        coverage=1.0,
        status="COMPLETED",
    )
    scheduler.accepted_tasks[completed_task.task_id] = completed_task
    scheduler.completed_tasks[completed_task.task_id] = completed_task
    
    scheduler.quarantine_all_pending_tasks(cancellation_reason="TEST_ROLLBACK")
    
    assert completed_task.status == "COMPLETED"
    assert completed_task.immutable_audit_record is True
    assert completed_task.task_id not in scheduler.quarantined_tasks
    assert completed_task.task_id in scheduler.completed_tasks


def test_kill_switch_cannot_purge_audit_evidence():
    """Verifies that kill switch and scheduler prohibit purging task evidence."""
    scheduler = FastV2ProductionScheduler()
    task = ProductionDeepResearchTask(
        task_id="PROD_TASK_NO_PURGE",
        cik="0001045810",
        canonical_ticker="NVDA",
        legal_entity="NVIDIA Corporation",
        scheduled_run_id="RUN_001",
        score=73.75,
        coverage=1.0,
        status="COMPLETED",
    )
    with pytest.raises(RuntimeError, match="TASK_PURGE_PROHIBITED"):
        task.purge()
    with pytest.raises(RuntimeError, match="TASK_PURGE_PROHIBITED"):
        scheduler.purge_evidence()


def test_fast_v1_remains_hot_standby():
    """Verifies that FAST v1 remains available as hot active standby."""
    scheduler = FastV2ProductionScheduler()
    assert scheduler.fast_v1_fallback_available is True
    
    drill = execute_production_rollback_drill(scheduler)
    assert drill["drill_verdict"] == "PASSED_PRODUCTION_ROLLBACK_DRILL"
    assert drill["active_routing_policy"] == "FAST_V1"
    assert drill["acknowledgement_guarantee_met"] is True


def test_no_new_consumer_is_authorized():
    """Verifies that no new consumers beyond DEEP_RESEARCH_ROUTING are authorized in production routing mode."""
    ConsumerAuthorizationPolicy.reset_registry()
    ConsumerAuthorizationPolicy.set_consumer_status(
        "DEEP_RESEARCH_ROUTING", ConsumerStatusEnum.AUTHORIZED_RESTRICTED.value
    )
    
    allowed, status = ConsumerAuthorizationPolicy.verify_consumption_allowed(
        "DEEP_RESEARCH_ROUTING",
        FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY.value
    )
    assert allowed is True
    assert status == ConsumerStatusEnum.AUTHORIZED_RESTRICTED.value
    
    blocked_consumers = [
        "INVESTMENT_SCORE_ENGINE",
        "FAST_DECISION_RANKING",
        "PORTFOLIO_OPTIMIZER",
        "PORTFOLIO_ACTIONS",
        "PRODUCTION_ACTIONS",
        "USER_VISIBLE_INVESTMENT_RECOMMENDATIONS",
        "UNREGISTERED_NEW_CONSUMER",
    ]
    for cons in blocked_consumers:
        allowed, status = ConsumerAuthorizationPolicy.verify_consumption_allowed(
            cons,
            FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY.value
        )
        assert allowed is False
        assert ("BLOCKED" in status or "UNKNOWN_CONSUMER" in status)
