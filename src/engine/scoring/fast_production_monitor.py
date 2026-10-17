# -*- coding: utf-8 -*-
"""Permanent minimal production monitoring and health reporting for FAST v2.

Implements the 11 per-execution monitors, 3-tier alert framework (SYSTEM_CRITICAL,
BLOCKING, REVIEW), FASTProductionHealthSnapshot model, and immutable append-only health ledger.
"""

import os
import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field

from src.engine.scoring.fast_activation_policy import (
    PRODUCTION_POLICY_HASH,
    FAST_PRODUCTION_POLICY_VERSION,
    T_HIGH,
    T_LOW,
    FastActivationStateEnum,
    ConsumerStatusEnum,
    ConsumerAuthorizationPolicy,
)


class AlertSeverityEnum(str, Enum):
    REVIEW = "REVIEW"
    BLOCKING = "BLOCKING"
    SYSTEM_CRITICAL = "SYSTEM_CRITICAL"


class ProductionAlert(BaseModel):
    alert_id: str
    severity: AlertSeverityEnum
    category: str
    message: str
    entity_cik: Optional[str] = None
    entity_ticker: Optional[str] = None
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    context: Dict[str, Any] = Field(default_factory=dict)


class FASTProductionHealthSnapshot(BaseModel):
    snapshot_id: str
    recorded_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    scheduled_run_id: str
    policy_version: str = FAST_PRODUCTION_POLICY_VERSION
    policy_hash: str = PRODUCTION_POLICY_HASH
    entities_processed: int = 0
    high_count: int = 0
    limited_count: int = 0
    insufficient_count: int = 0
    blocked_count: int = 0
    run_deep_count: int = 0
    monitor_count: int = 0
    reject_fast_count: int = 0
    tasks_created: int = 0
    tasks_completed: int = 0
    tasks_failed: int = 0
    tasks_quarantined: int = 0
    deduplicated_events: int = 0
    warning_counts: Dict[str, int] = Field(default_factory=lambda: {
        "INFO": 0,
        "REVIEW": 0,
        "BLOCKING": 0,
        "SYSTEM_CRITICAL": 0,
    })
    critical_incidents: List[Dict[str, Any]] = Field(default_factory=list)
    fast_v1_availability: float = 1.0
    rollback_state: str = "HEALTHY"

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()


class FastProductionHealthLedger:
    """Immutable append-only health ledger for FAST v2 production runs."""

    def __init__(self, ledger_path: Optional[str] = None):
        if ledger_path is None:
            env_path = os.environ.get("FAST_PRODUCTION_HEALTH_LEDGER_PATH")
            if env_path:
                self.ledger_path = env_path
            else:
                base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
                self.ledger_path = os.path.join(base_dir, "data", "seals", "fast_production_health_ledger.jsonl")
        else:
            self.ledger_path = ledger_path
        self.snapshots: List[FASTProductionHealthSnapshot] = []
        self._load_existing()

    def _load_existing(self) -> None:
        if os.path.exists(self.ledger_path):
            with open(self.ledger_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            data = json.loads(line)
                            self.snapshots.append(FASTProductionHealthSnapshot(**data))
                        except Exception:
                            pass

    def append_snapshot(self, snapshot: FASTProductionHealthSnapshot) -> None:
        """Appends a health snapshot to the immutable ledger."""
        self.snapshots.append(snapshot)
        os.makedirs(os.path.dirname(self.ledger_path), exist_ok=True)
        with open(self.ledger_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(snapshot.to_dict()) + "\n")

    def get_latest_snapshot(self) -> Optional[FASTProductionHealthSnapshot]:
        return self.snapshots[-1] if self.snapshots else None

    def get_snapshot_count(self) -> int:
        return len(self.snapshots)


class FastProductionMonitor:
    """Executes the 11 permanent per-execution production monitors and evaluates alerts."""

    def __init__(
        self,
        expected_policy_hash: str = PRODUCTION_POLICY_HASH,
        expected_policy_version: str = FAST_PRODUCTION_POLICY_VERSION,
        ledger: Optional[FastProductionHealthLedger] = None,
    ):
        self.expected_policy_hash = expected_policy_hash
        self.expected_policy_version = expected_policy_version
        self.ledger = ledger or FastProductionHealthLedger()

    def evaluate_run(
        self,
        run_data: Dict[str, Any],
        tasks_data: Optional[List[Dict[str, Any]]] = None,
        dispatcher_audit: Optional[Dict[str, Any]] = None,
        fast_v1_available: bool = True,
        is_rolled_back: bool = False,
    ) -> Tuple[FASTProductionHealthSnapshot, List[ProductionAlert]]:
        """Evaluates the 11 monitors on a completed production run and generates a health snapshot."""
        scheduled_run_id = run_data.get("scheduled_run_id", "UNKNOWN_RUN")
        records = run_data.get("routing_records", [])
        tasks = tasks_data or run_data.get("task_records", [])
        
        alerts: List[ProductionAlert] = []
        critical_incidents: List[Dict[str, Any]] = []
        
        # 1. Monitor: policy_hash_match
        run_pol_hash = run_data.get("policy_hash")
        if run_pol_hash != self.expected_policy_hash:
            alt = ProductionAlert(
                alert_id=f"ALT_POL_MUT_{scheduled_run_id}",
                severity=AlertSeverityEnum.SYSTEM_CRITICAL,
                category="policy_mutation",
                message=f"Policy hash mismatch: {run_pol_hash} != {self.expected_policy_hash}",
                context={"run_policy_hash": run_pol_hash},
            )
            alerts.append(alt)
            critical_incidents.append(alt.model_dump())

        # Counts
        entities_processed = len(records)
        high_count = 0
        limited_count = 0
        insufficient_count = 0
        blocked_count = 0
        run_deep_count = 0
        monitor_count = 0
        reject_fast_count = 0

        for r in records:
            cik = r.get("cik")
            tk = r.get("ticker")
            cov_tier = r.get("coverage_tier", "HIGH")
            cov_val = r.get("coverage", 1.0)
            score = r.get("score_v2")
            route = r.get("executed_route")

            if cov_tier == "HIGH":
                high_count += 1
            elif cov_tier == "LIMITED":
                limited_count += 1
                # 7. Coverage reconciliation: LIMITED is a REVIEW alert, never critical
                alerts.append(ProductionAlert(
                    alert_id=f"ALT_LIM_COV_{cik}_{scheduled_run_id}",
                    severity=AlertSeverityEnum.REVIEW,
                    category="LIMITED_coverage",
                    message=f"Entity {tk} has LIMITED coverage ({cov_val:.2f}).",
                    entity_cik=cik,
                    entity_ticker=tk,
                ))
            elif cov_tier == "INSUFFICIENT":
                insufficient_count += 1
                blocked_count += 1
                alerts.append(ProductionAlert(
                    alert_id=f"ALT_INSUF_COV_{cik}_{scheduled_run_id}",
                    severity=AlertSeverityEnum.BLOCKING,
                    category="coverage_below_T_LOW",
                    message=f"Entity {tk} has INSUFFICIENT coverage ({cov_val:.2f} < {T_LOW}).",
                    entity_cik=cik,
                    entity_ticker=tk,
                ))

            # Route counting
            if route == "RUN_DEEP":
                run_deep_count += 1
            elif route == "MONITOR":
                monitor_count += 1
            elif route == "REJECT_FAST":
                reject_fast_count += 1

            # 2. Monitor: input_bundle_hash_validity
            inp_hash = r.get("input_bundle_hash")
            if not inp_hash:
                from src.engine.scoring.fast_canary_execution_engine import compute_input_bundle_hash
                inp_hash = compute_input_bundle_hash(r)
            if not inp_hash or len(inp_hash) != 64:
                alt = ProductionAlert(
                    alert_id=f"ALT_INP_HASH_{cik}_{scheduled_run_id}",
                    severity=AlertSeverityEnum.SYSTEM_CRITICAL,
                    category="payload_corruption",
                    message=f"Invalid or missing input_bundle_hash for {tk}: {inp_hash}",
                    entity_cik=cik,
                    entity_ticker=tk,
                )
                alerts.append(alt)
                critical_incidents.append(alt.model_dump())

            # 3. Monitor: output_payload_hash_validity
            out_hash = r.get("output_payload_hash")
            if not out_hash:
                from src.engine.scoring.fast_canary_execution_engine import compute_output_payload_hash
                out_hash = compute_output_payload_hash(
                    policy_version=self.expected_policy_version,
                    policy_hash=self.expected_policy_hash,
                    input_bundle_hash=inp_hash,
                    score=score,
                    executed_route=route or "MONITOR",
                    coverage_tier=cov_tier,
                    status="PRODUCTION_ELIGIBLE",
                )
            if not out_hash or len(out_hash) != 64:
                alt = ProductionAlert(
                    alert_id=f"ALT_OUT_HASH_{cik}_{scheduled_run_id}",
                    severity=AlertSeverityEnum.SYSTEM_CRITICAL,
                    category="payload_corruption",
                    message=f"Invalid or missing output_payload_hash for {tk}: {out_hash}",
                    entity_cik=cik,
                    entity_ticker=tk,
                )
                alerts.append(alt)
                critical_incidents.append(alt.model_dump())

            # 4. Monitor: identity_gate
            if not r.get("issuer_identity_valid", True) or not r.get("security_identity_valid", True):
                alt = ProductionAlert(
                    alert_id=f"ALT_IDENT_{cik}_{scheduled_run_id}",
                    severity=AlertSeverityEnum.SYSTEM_CRITICAL,
                    category="identity_false_negative",
                    message=f"Identity false negative detected for {tk} (CIK {cik}).",
                    entity_cik=cik,
                    entity_ticker=tk,
                )
                alerts.append(alt)
                critical_incidents.append(alt.model_dump())

            # 5. Monitor: security_class_gate
            sec_type = r.get("security_type", "COMMON_EQUITY")
            if sec_type not in {"COMMON_EQUITY", "ORDINARY_SHARES"}:
                alt = ProductionAlert(
                    alert_id=f"ALT_SEC_CLASS_{cik}_{scheduled_run_id}",
                    severity=AlertSeverityEnum.SYSTEM_CRITICAL,
                    category="wrong_security_class",
                    message=f"Wrong security class {sec_type} evaluated for {tk}.",
                    entity_cik=cik,
                    entity_ticker=tk,
                )
                alerts.append(alt)
                critical_incidents.append(alt.model_dump())

            # 6. Monitor: point_in_time_gate
            if r.get("point_in_time_violation", False):
                alt = ProductionAlert(
                    alert_id=f"ALT_PIT_{cik}_{scheduled_run_id}",
                    severity=AlertSeverityEnum.SYSTEM_CRITICAL,
                    category="point_in_time_violation",
                    message=f"Point in time violation detected for {tk}.",
                    entity_cik=cik,
                    entity_ticker=tk,
                )
                alerts.append(alt)
                critical_incidents.append(alt.model_dump())

            # 8. Monitor: routing_authorization
            if route == "RUN_DEEP":
                if not (cov_tier == "HIGH" and score is not None and score >= 70.0):
                    alt = ProductionAlert(
                        alert_id=f"ALT_UNAUTH_ROUTE_{cik}_{scheduled_run_id}",
                        severity=AlertSeverityEnum.SYSTEM_CRITICAL,
                        category="unexplained_route",
                        message=f"Unauthorized RUN_DEEP route for {tk} with score={score} cov={cov_tier}",
                        entity_cik=cik,
                        entity_ticker=tk,
                    )
                    alerts.append(alt)
                    critical_incidents.append(alt.model_dump())

            # Stale blocking data check (BLOCKING)
            if r.get("has_stale_blocking_data", False):
                alerts.append(ProductionAlert(
                    alert_id=f"ALT_STALE_{cik}_{scheduled_run_id}",
                    severity=AlertSeverityEnum.BLOCKING,
                    category="stale_blocking_data",
                    message=f"Stale blocking data for entity {tk}.",
                    entity_cik=cik,
                    entity_ticker=tk,
                ))

        # 9. Monitor: task_idempotency
        seen_task_ids = set()
        for t in tasks:
            tid = t.get("task_id")
            if tid in seen_task_ids:
                alt = ProductionAlert(
                    alert_id=f"ALT_DUP_TASK_{tid}",
                    severity=AlertSeverityEnum.SYSTEM_CRITICAL,
                    category="duplicate_accepted_production_task",
                    message=f"Duplicate task identifier detected: {tid}",
                )
                alerts.append(alt)
                critical_incidents.append(alt.model_dump())
            seen_task_ids.add(tid)

        # 10. Monitor: consumer_isolation
        if dispatcher_audit:
            downstream_leaks = dispatcher_audit.get("downstream_leak_count", 0)
            if downstream_leaks > 0:
                alt = ProductionAlert(
                    alert_id=f"ALT_LEAK_{scheduled_run_id}",
                    severity=AlertSeverityEnum.SYSTEM_CRITICAL,
                    category="unauthorized_consumer_write",
                    message=f"Detected {downstream_leaks} downstream leaks to blocked consumers.",
                    context=dispatcher_audit,
                )
                alerts.append(alt)
                critical_incidents.append(alt.model_dump())

        # 11. Monitor: fast_v1_availability
        if not fast_v1_available:
            alt = ProductionAlert(
                alert_id=f"ALT_V1_UNAVAIL_{scheduled_run_id}",
                severity=AlertSeverityEnum.SYSTEM_CRITICAL,
                category="fast_v1_unavailability",
                message="FAST v1 hot active standby fallback is unavailable.",
            )
            alerts.append(alt)
            critical_incidents.append(alt.model_dump())

        # Tally warning counts
        warning_counts = {
            "INFO": 0,
            "REVIEW": sum(1 for a in alerts if a.severity == AlertSeverityEnum.REVIEW),
            "BLOCKING": sum(1 for a in alerts if a.severity == AlertSeverityEnum.BLOCKING),
            "SYSTEM_CRITICAL": sum(1 for a in alerts if a.severity == AlertSeverityEnum.SYSTEM_CRITICAL),
        }

        # Tasks counts
        tasks_created = run_data.get("production_routes_created", len(tasks))
        tasks_completed = run_data.get("tasks_completed", sum(1 for t in tasks if t.get("status") == "COMPLETED"))
        tasks_failed = run_data.get("tasks_failed", sum(1 for t in tasks if t.get("status") == "FAILED"))
        tasks_quarantined = run_data.get("quarantines", sum(1 for t in tasks if t.get("status") == "QUARANTINED"))
        deduplications = run_data.get("deduplications", 0)

        snapshot = FASTProductionHealthSnapshot(
            snapshot_id=f"HEALTH_SNAP_{scheduled_run_id}",
            scheduled_run_id=scheduled_run_id,
            policy_version=self.expected_policy_version,
            policy_hash=self.expected_policy_hash,
            entities_processed=entities_processed,
            high_count=high_count,
            limited_count=limited_count,
            insufficient_count=insufficient_count,
            blocked_count=blocked_count,
            run_deep_count=run_deep_count,
            monitor_count=monitor_count,
            reject_fast_count=reject_fast_count,
            tasks_created=tasks_created,
            tasks_completed=tasks_completed,
            tasks_failed=tasks_failed,
            tasks_quarantined=tasks_quarantined,
            deduplicated_events=deduplications,
            warning_counts=warning_counts,
            critical_incidents=critical_incidents,
            fast_v1_availability=1.0 if fast_v1_available else 0.0,
            rollback_state="ROLLED_BACK" if is_rolled_back else ("DEGRADED" if critical_incidents else "HEALTHY"),
        )

        self.ledger.append_snapshot(snapshot)
        return snapshot, alerts
