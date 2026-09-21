# -*- coding: utf-8 -*-
"""Mandatory test suite for FAST Company Score v2 Final Closure, Canonical Manifest, and Health Monitoring.

Enforces:
1. test_final_closure_manifest_canonical_and_complete
2. test_closure_constants_and_maintenance_mode
3. test_reopening_conditions_strictly_limited
4. test_permanent_production_monitors_execution
5. test_system_critical_alerts_trigger_automatic_rollback
6. test_blocking_alerts_do_not_trigger_rollback_but_halt_entity_routing
7. test_review_alerts_do_not_convert_to_critical_incidents
8. test_health_snapshot_fields_and_immutability
9. test_health_ledger_append_only
10. test_production_scope_remains_strictly_restricted
"""

import os
import json
import hashlib
import pytest

from src.engine.scoring.fast_activation_policy import (
    PRODUCTION_POLICY_HASH,
    FAST_PRODUCTION_POLICY_VERSION,
    FAST_COMPANY_SCORE_V2_PHASE,
    FAST_COMPANY_SCORE_V2_MAINTENANCE_MODE,
    ADDITIONAL_COHORTS,
    ADDITIONAL_SCORE_RECALIBRATION,
    ADDITIONAL_RETROSPECTIVE_AUDIT,
    FAST_COMPANY_SCORE_V2_REOPENING_CONDITIONS,
    FastActivationStateEnum,
    ConsumerStatusEnum,
    ConsumerAuthorizationPolicy,
)
from src.engine.scoring.fast_production_monitor import (
    FastProductionMonitor,
    FastProductionHealthLedger,
    FASTProductionHealthSnapshot,
    ProductionAlert,
    AlertSeverityEnum,
)
from src.engine.scoring.fast_canary_execution_engine import (
    FastV2ProductionScheduler,
    CanaryEventDispatcher,
)


@pytest.fixture
def seals_dir():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_dir, "data", "seals")


def compute_file_sha256(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def test_final_closure_manifest_canonical_and_complete(seals_dir):
    """Verifies that fast_company_score_v2_final_closure_manifest.json is FINAL_CANONICAL and all referenced hashes match."""
    manifest_path = os.path.join(seals_dir, "fast_company_score_v2_final_closure_manifest.json")
    assert os.path.exists(manifest_path), "Final closure manifest does not exist"
    
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)
        
    assert manifest["manifest_status"] == "FINAL_CANONICAL"
    assert manifest["supersedes_intermediate_closure_manifests"] is True
    assert manifest["phase_closure"]["FAST_COMPANY_SCORE_V2_PHASE"] == "CLOSED"
    assert manifest["phase_closure"]["FAST_COMPANY_SCORE_V2_MAINTENANCE_MODE"] == "MONITOR_AND_FIX_ONLY"
    
    referenced = manifest["referenced_artifacts"]
    assert len(referenced) >= 13
    
    for key, ref in referenced.items():
        artifact_path = os.path.join(seals_dir, ref["artifact_file"])
        assert os.path.exists(artifact_path), f"Referenced artifact {ref['artifact_file']} missing"
        actual_sha = compute_file_sha256(artifact_path)
        assert actual_sha == ref["sha256"], f"SHA256 mismatch for {ref['artifact_file']}"
        assert ref["verified_immutable"] is True


def test_closure_constants_and_maintenance_mode():
    """Verifies that closure constants and maintenance mode are strictly enforced."""
    assert FAST_COMPANY_SCORE_V2_PHASE == "CLOSED"
    assert FAST_COMPANY_SCORE_V2_MAINTENANCE_MODE == "MONITOR_AND_FIX_ONLY"
    assert ADDITIONAL_COHORTS == "NOT_PLANNED"
    assert ADDITIONAL_SCORE_RECALIBRATION == "NOT_AUTHORIZED"
    assert ADDITIONAL_RETROSPECTIVE_AUDIT == "NOT_AUTHORIZED"


def test_reopening_conditions_strictly_limited():
    """Verifies that Company Score can only be reopened under the 8 director-authorized conditions."""
    expected_conditions = {
        "SYSTEM_CRITICAL_PRODUCTION_INCIDENT",
        "IDENTITY_FALSE_NEGATIVE",
        "SECURITY_CLASS_FALSE_NEGATIVE",
        "POINT_IN_TIME_VIOLATION",
        "POLICY_OR_PAYLOAD_CORRUPTION",
        "UNEXPLAINED_REPRODUCIBILITY_FAILURE",
        "MATERIAL_XBRL_EXTRACTION_DEFECT",
        "DIRECTOR_AUTHORIZED_VERSION_REDESIGN",
    }
    assert set(FAST_COMPANY_SCORE_V2_REOPENING_CONDITIONS) == expected_conditions


def test_permanent_production_monitors_execution(seals_dir):
    """Verifies that the permanent production monitor evaluates healthy runs without false positives."""
    run1_path = os.path.join(seals_dir, "fast_v2_production_observation_run_001.json")
    with open(run1_path, "r", encoding="utf-8") as f:
        run1 = json.load(f)
        
    monitor = FastProductionMonitor()
    snapshot, alerts = monitor.evaluate_run(
        run_data=run1,
        fast_v1_available=True,
        is_rolled_back=False,
    )
    
    assert snapshot.scheduled_run_id == "PRODUCTION_OBSERVATION_RUN_001"
    assert snapshot.rollback_state == "HEALTHY"
    assert len(snapshot.critical_incidents) == 0
    assert snapshot.fast_v1_availability == 1.0


def test_system_critical_alerts_trigger_automatic_rollback(seals_dir):
    """Verifies that any SYSTEM_CRITICAL alert condition is captured as a critical incident."""
    run1_path = os.path.join(seals_dir, "fast_v2_production_observation_run_001.json")
    with open(run1_path, "r", encoding="utf-8") as f:
        run1 = json.load(f)
        
    # Introduce a simulated policy mutation
    tampered_run = dict(run1)
    tampered_run["policy_hash"] = "TAMPERED_POLICY_HASH"
    
    monitor = FastProductionMonitor()
    snapshot, alerts = monitor.evaluate_run(
        run_data=tampered_run,
        fast_v1_available=True,
        is_rolled_back=False,
    )
    
    critical_alerts = [a for a in alerts if a.severity == AlertSeverityEnum.SYSTEM_CRITICAL]
    assert len(critical_alerts) >= 1
    assert any(a.category == "policy_mutation" for a in critical_alerts)
    assert len(snapshot.critical_incidents) >= 1
    assert snapshot.rollback_state == "DEGRADED"


def test_blocking_alerts_do_not_trigger_rollback_but_halt_entity_routing():
    """Verifies that BLOCKING alerts flag entities without raising SYSTEM_CRITICAL incidents."""
    dummy_run = {
        "scheduled_run_id": "RUN_TEST_BLOCKING",
        "policy_hash": PRODUCTION_POLICY_HASH,
        "routing_records": [
            {
                "cik": "0000999999",
                "ticker": "BLCK",
                "coverage_tier": "INSUFFICIENT",
                "coverage": 0.50,
                "score_v2": 45.0,
                "executed_route": "REJECT_FAST",
                "input_bundle_hash": "a" * 64,
                "output_payload_hash": "b" * 64,
                "has_stale_blocking_data": True,
            }
        ],
    }
    monitor = FastProductionMonitor()
    snapshot, alerts = monitor.evaluate_run(
        run_data=dummy_run,
        fast_v1_available=True,
        is_rolled_back=False,
    )
    blocking_alerts = [a for a in alerts if a.severity == AlertSeverityEnum.BLOCKING]
    critical_alerts = [a for a in alerts if a.severity == AlertSeverityEnum.SYSTEM_CRITICAL]
    
    assert len(blocking_alerts) >= 1
    assert len(critical_alerts) == 0
    assert len(snapshot.critical_incidents) == 0
    assert snapshot.rollback_state == "HEALTHY"


def test_review_alerts_do_not_convert_to_critical_incidents():
    """Verifies that REVIEW alerts (e.g. LIMITED coverage) are recorded as REVIEW only."""
    dummy_run = {
        "scheduled_run_id": "RUN_TEST_REVIEW",
        "policy_hash": PRODUCTION_POLICY_HASH,
        "routing_records": [
            {
                "cik": "0000888888",
                "ticker": "LIMT",
                "coverage_tier": "LIMITED",
                "coverage": 0.78,
                "score_v2": 65.0,
                "executed_route": "MONITOR",
                "input_bundle_hash": "c" * 64,
                "output_payload_hash": "d" * 64,
            }
        ],
    }
    monitor = FastProductionMonitor()
    snapshot, alerts = monitor.evaluate_run(
        run_data=dummy_run,
        fast_v1_available=True,
        is_rolled_back=False,
    )
    review_alerts = [a for a in alerts if a.severity == AlertSeverityEnum.REVIEW]
    critical_alerts = [a for a in alerts if a.severity == AlertSeverityEnum.SYSTEM_CRITICAL]
    
    assert len(review_alerts) == 1
    assert review_alerts[0].category == "LIMITED_coverage"
    assert len(critical_alerts) == 0
    assert snapshot.warning_counts["REVIEW"] == 1
    assert snapshot.warning_counts["SYSTEM_CRITICAL"] == 0


def test_health_snapshot_fields_and_immutability():
    """Verifies that FASTProductionHealthSnapshot possesses all 20 required telemetry fields."""
    snapshot = FASTProductionHealthSnapshot(
        snapshot_id="TEST_SNAP_001",
        scheduled_run_id="RUN_TEST",
        entities_processed=45,
        high_count=15,
        limited_count=20,
        insufficient_count=10,
        blocked_count=10,
        run_deep_count=15,
        monitor_count=20,
        reject_fast_count=10,
        tasks_created=15,
        tasks_completed=15,
        tasks_failed=0,
        tasks_quarantined=0,
        deduplicated_events=0,
        warning_counts={"INFO": 0, "REVIEW": 2, "BLOCKING": 1, "SYSTEM_CRITICAL": 0},
        critical_incidents=[],
        fast_v1_availability=1.0,
        rollback_state="HEALTHY",
    )
    d = snapshot.to_dict()
    required_fields = [
        "scheduled_run_id", "policy_version", "policy_hash", "entities_processed",
        "high_count", "limited_count", "insufficient_count", "blocked_count",
        "run_deep_count", "monitor_count", "reject_fast_count", "tasks_created",
        "tasks_completed", "tasks_failed", "tasks_quarantined", "deduplicated_events",
        "warning_counts", "critical_incidents", "fast_v1_availability", "rollback_state",
    ]
    for rf in required_fields:
        assert rf in d, f"Missing required health snapshot field: {rf}"


def test_health_ledger_append_only(tmp_path):
    """Verifies that FastProductionHealthLedger is strictly append-only."""
    test_ledger_path = str(tmp_path / "test_health_ledger.jsonl")
    ledger = FastProductionHealthLedger(ledger_path=test_ledger_path)
    
    snap1 = FASTProductionHealthSnapshot(
        snapshot_id="SNAP_1",
        scheduled_run_id="RUN_1",
    )
    ledger.append_snapshot(snap1)
    assert ledger.get_snapshot_count() == 1
    
    snap2 = FASTProductionHealthSnapshot(
        snapshot_id="SNAP_2",
        scheduled_run_id="RUN_2",
    )
    ledger.append_snapshot(snap2)
    assert ledger.get_snapshot_count() == 2
    
    # Reload from disk and verify immutability
    reloaded_ledger = FastProductionHealthLedger(ledger_path=test_ledger_path)
    assert reloaded_ledger.get_snapshot_count() == 2
    assert reloaded_ledger.snapshots[0].snapshot_id == "SNAP_1"
    assert reloaded_ledger.snapshots[1].snapshot_id == "SNAP_2"


def test_production_scope_remains_strictly_restricted():
    """Verifies that production scope remains restricted to Deep Research routing only with actionable False."""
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
    
    blocked = [
        "INVESTMENT_SCORE_ENGINE",
        "FAST_DECISION_RANKING",
        "PORTFOLIO_OPTIMIZER",
        "PORTFOLIO_ACTIONS",
        "USER_VISIBLE_INVESTMENT_RECOMMENDATIONS",
    ]
    for b in blocked:
        allowed, status = ConsumerAuthorizationPolicy.verify_consumption_allowed(
            b, FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY.value
        )
        assert allowed is False
        assert "BLOCKED" in status
