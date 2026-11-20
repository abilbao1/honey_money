# -*- coding: utf-8 -*-
"""FAST Activation Policy, Coverage Classification, and Canary Contracts.

Implements the formal governance and execution gates for Company Score v2:
- Dual threshold coverage classification (T_HIGH=0.85, T_LOW=0.70)
- Strict activation-eligible coverage accounting and 1.00 reconciliation
- Independent critical gate evaluation
- 4-level warning severity framework (INFO, REVIEW, BLOCKING, SYSTEM_CRITICAL)
- Canary rollout phase machine (0% -> 5% -> 25% -> 50% -> 100%)
- Kill-switch and rollback contract with <1000ms acknowledgement
- Consumer authorization registry enforcing non-consumer isolation
"""

import hashlib
import json
import time
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Constants and Thresholds
# ---------------------------------------------------------------------------
T_HIGH: float = 0.85
T_LOW: float = 0.70
TOLERANCE_RESIDUAL: float = 0.0001
SHADOW_4_POLICY_HASH: str = "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"
PRODUCTION_POLICY_HASH: str = "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"
FAST_SCORING_POLICY_VERSION: str = "2.0.0"
FAST_PRODUCTION_POLICY_VERSION: str = "2.0.0"
FAST_SHADOW_POLICY_VERSION: str = "2.0.0-shadow.4"

# Formal Company Score v2 Phase Closure & Maintenance Controls
FAST_COMPANY_SCORE_V2_PHASE: str = "CLOSED"
FAST_COMPANY_SCORE_V2_MAINTENANCE_MODE: str = "MONITOR_AND_FIX_ONLY"
ADDITIONAL_COHORTS: str = "NOT_PLANNED"
ADDITIONAL_SCORE_RECALIBRATION: str = "NOT_AUTHORIZED"
ADDITIONAL_RETROSPECTIVE_AUDIT: str = "NOT_AUTHORIZED"

FAST_COMPANY_SCORE_V2_REOPENING_CONDITIONS: List[str] = [
    "SYSTEM_CRITICAL_PRODUCTION_INCIDENT",
    "IDENTITY_FALSE_NEGATIVE",
    "SECURITY_CLASS_FALSE_NEGATIVE",
    "POINT_IN_TIME_VIOLATION",
    "POLICY_OR_PAYLOAD_CORRUPTION",
    "UNEXPLAINED_REPRODUCIBILITY_FAILURE",
    "MATERIAL_XBRL_EXTRACTION_DEFECT",
    "DIRECTOR_AUTHORIZED_VERSION_REDESIGN",
]


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------
class CoverageTierEnum(str, Enum):
    HIGH = "HIGH"
    LIMITED = "LIMITED"
    INSUFFICIENT = "INSUFFICIENT"


class FastResultStatusEnum(str, Enum):
    CANARY_ELIGIBLE = "CANARY_ELIGIBLE"
    PRODUCTION_ELIGIBLE = "PRODUCTION_ELIGIBLE"
    SHADOW_REVIEW_REQUIRED = "SHADOW_REVIEW_REQUIRED"
    NON_ACTIONABLE = "NON_ACTIONABLE"
    BLOCKED = "BLOCKED"


class WarningSeverityEnum(str, Enum):
    INFO = "INFO"
    REVIEW = "REVIEW"
    BLOCKING = "BLOCKING"
    SYSTEM_CRITICAL = "SYSTEM_CRITICAL"


class CriticalGateReasonEnum(str, Enum):
    ISSUER_IDENTITY_FAILED = "ISSUER_IDENTITY_FAILED"
    SECURITY_IDENTITY_FAILED = "SECURITY_IDENTITY_FAILED"
    UNSUPPORTED_SECURITY_CLASS = "UNSUPPORTED_SECURITY_CLASS"
    POINT_IN_TIME_VIOLATION = "POINT_IN_TIME_VIOLATION"
    POLICY_HASH_MISMATCH = "POLICY_HASH_MISMATCH"
    PAYLOAD_HASH_MISMATCH = "PAYLOAD_HASH_MISMATCH"
    ARITHMETIC_RESIDUAL = "ARITHMETIC_RESIDUAL"
    MATERIAL_XBRL_MISMATCH = "MATERIAL_XBRL_MISMATCH"
    STALE_DATA_BLOCKING = "STALE_DATA_BLOCKING"
    UNSUPPORTED_ENTITY = "UNSUPPORTED_ENTITY"
    CORRUPTED_RECORD = "CORRUPTED_RECORD"


class FastActivationStateEnum(str, Enum):
    SHADOW_ONLY = "SHADOW_ONLY"
    CANARY_PHASE_1 = "CANARY_PHASE_1"
    CANARY_PHASE_2 = "CANARY_PHASE_2"
    CANARY_PHASE_3 = "CANARY_PHASE_3"
    CANARY_PHASE_4 = "CANARY_PHASE_4"
    CANARY_ACTIVE_PHASE_4 = "CANARY_ACTIVE_PHASE_4"
    PRODUCTION_ELIGIBLE = "PRODUCTION_ELIGIBLE"
    PRODUCTION_ACTIVE_ROUTING_ONLY = "PRODUCTION_ACTIVE_ROUTING_ONLY"
    PRODUCTION_ACTIVE = "PRODUCTION_ACTIVE"
    SUSPENDED = "SUSPENDED"
    ROLLED_BACK = "ROLLED_BACK"


class ConsumerStatusEnum(str, Enum):
    AUTHORIZED_FOR_SIMULATION_ONLY = "AUTHORIZED_FOR_SIMULATION_ONLY"
    AUTHORIZED = "AUTHORIZED"
    AUTHORIZED_RESTRICTED = "AUTHORIZED_RESTRICTED"
    AUTHORIZED_CANARY_RESTRICTED = "AUTHORIZED_CANARY_RESTRICTED"
    BLOCKED = "BLOCKED"
    SUSPENDED = "SUSPENDED"


# ---------------------------------------------------------------------------
# Pydantic Models for Coverage & Verification
# ---------------------------------------------------------------------------
class CoverageVector(BaseModel):
    """Rigorous coverage partition reconciling strictly to 1.0000 (+/- 0.0001)."""
    validated_coverage: float = Field(..., ge=0.0, le=1.0)
    provisional_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    authorized_provisional_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    rule_based_unvalidated_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    unreliable_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    missing_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    unallocated_reporting_model_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    blocked_component_weight: float = Field(default=0.0, ge=0.0, le=1.0)

    @property
    def total_partition_sum(self) -> float:
        return round(
            self.validated_coverage
            + self.provisional_coverage
            + self.rule_based_unvalidated_coverage
            + self.unreliable_coverage
            + self.missing_coverage
            + self.unallocated_reporting_model_coverage,
            6,
        )

    @property
    def reconciliation_residual(self) -> float:
        return round(abs(self.total_partition_sum - 1.0), 6)

    @property
    def is_reconciled(self) -> bool:
        return self.reconciliation_residual <= TOLERANCE_RESIDUAL

    @property
    def activation_eligible_coverage(self) -> float:
        """Strict definition: validated_coverage + authorized_provisional_coverage.
        In initial activation, authorized_provisional_coverage == 0,
        so activation_eligible_coverage == validated_coverage.
        """
        return round(self.validated_coverage + self.authorized_provisional_coverage, 4)


class WarningItem(BaseModel):
    code: str
    severity: WarningSeverityEnum
    message: str
    details: Optional[Dict[str, Any]] = None


class CriticalGateEvaluation(BaseModel):
    passed: bool
    failures: List[CriticalGateReasonEnum] = Field(default_factory=list)
    details: Dict[str, Any] = Field(default_factory=dict)


class FastEntityActivationEvaluation(BaseModel):
    ticker: str
    cik: str
    coverage_vector: CoverageVector
    coverage_tier: CoverageTierEnum
    fast_result_status: FastResultStatusEnum
    critical_gate_evaluation: CriticalGateEvaluation
    warnings: List[WarningItem] = Field(default_factory=list)
    actionable: bool = False
    routing_eligible: bool = False
    investment_score_eligible: bool = False
    ranking_eligible: bool = False
    canary_phase_1_eligible: bool = False
    fallback_invoked: bool = False
    fallback_reason: Optional[str] = None
    fallback_policy_version: Optional[str] = None
    fallback_timestamp: Optional[str] = None


# ---------------------------------------------------------------------------
# Core Policy Functions
# ---------------------------------------------------------------------------
def evaluate_coverage_tier(activation_eligible_coverage: float) -> CoverageTierEnum:
    """Classify coverage tier based on dual thresholds:
    >= 0.85 -> HIGH
    >= 0.70 and < 0.85 -> LIMITED
    < 0.70 -> INSUFFICIENT
    """
    if activation_eligible_coverage >= T_HIGH:
        return CoverageTierEnum.HIGH
    elif activation_eligible_coverage >= T_LOW:
        return CoverageTierEnum.LIMITED
    else:
        return CoverageTierEnum.INSUFFICIENT


def classify_warning_severity(code: str) -> WarningSeverityEnum:
    """Map warning code to its mandatory 4-level severity."""
    code_upper = code.upper()

    # SYSTEM_CRITICAL: identity false negative, policy mutation, hash-chain failure,
    # downstream leakage, corrupted store, point-in-time violation, reproducibility failure.
    system_critical_codes = {
        "IDENTITY_FALSE_NEGATIVE",
        "POLICY_MUTATION",
        "HASH_CHAIN_FAILURE",
        "DOWNSTREAM_LEAKAGE_WHILE_UNAUTHORIZED",
        "CORRUPTED_RESULT_STORE",
        "POINT_IN_TIME_VIOLATION",
        "REPRODUCIBILITY_FAILURE",
        "POLICY_HASH_MISMATCH",
        "PAYLOAD_HASH_MISMATCH",
    }
    if code_upper in system_critical_codes or "SYSTEM_CRITICAL" in code_upper:
        return WarningSeverityEnum.SYSTEM_CRITICAL

    # BLOCKING: coverage below T_LOW, critical component unavailable,
    # unsupported security, stale blocking data, unresolved corporate action.
    blocking_codes = {
        "COVERAGE_BELOW_T_LOW",
        "CRITICAL_COMPONENT_UNAVAILABLE",
        "UNSUPPORTED_SECURITY",
        "UNSUPPORTED_SECURITY_CLASS",
        "STALE_BLOCKING_DATA",
        "UNRESOLVED_CORPORATE_ACTION",
        "ISSUER_IDENTITY_FAILED",
        "SECURITY_IDENTITY_FAILED",
        "ARITHMETIC_RESIDUAL_BLOCKING",
        "CORRUPTED_RECORD",
        "MATERIAL_XBRL_MISMATCH",
    }
    if code_upper in blocking_codes or "BLOCKING" in code_upper:
        return WarningSeverityEnum.BLOCKING

    # REVIEW: coverage tier LIMITED, gross margin not separately reported,
    # ICC blocked by economic guard, material policy-version delta, unusual reporting model.
    review_codes = {
        "COVERAGE_TIER_LIMITED",
        "REPORTING_MODEL_LIMITATION",
        "GROSS_MARGIN_NOT_SEPARATELY_REPORTED",
        "ICC_BLOCKED_BY_ECONOMIC_GUARD",
        "INCREMENTAL_CASH_CONVERSION_BLOCKED",
        "MATERIAL_POLICY_VERSION_DELTA",
        "UNUSUAL_REPORTING_MODEL",
        "HIGH_AMORTIZATION_NON_TECH",
        "EXTREME_CAPITAL_INTENSITY",
    }
    if code_upper in review_codes or "REVIEW" in code_upper:
        return WarningSeverityEnum.REVIEW

    # INFO: historical window < 5P, diagnostic sensitivity available, minor disclosure limitation.
    return WarningSeverityEnum.INFO


def evaluate_critical_gates(
    issuer_identity_valid: bool = True,
    security_identity_valid: bool = True,
    security_class: str = "COMMON_EQUITY",
    point_in_time_valid: bool = True,
    policy_hash_matches: bool = True,
    payload_hash_matches: bool = True,
    arithmetic_residual: float = 0.0,
    material_xbrl_mismatch: bool = False,
    stale_data_blocking: bool = False,
    is_supported_entity: bool = True,
    record_corrupted: bool = False,
    critical_components_present: bool = True,
) -> CriticalGateEvaluation:
    """Evaluate independent critical gates. Any failure blocks the result."""
    failures: List[CriticalGateReasonEnum] = []

    if not issuer_identity_valid:
        failures.append(CriticalGateReasonEnum.ISSUER_IDENTITY_FAILED)
    if not security_identity_valid:
        failures.append(CriticalGateReasonEnum.SECURITY_IDENTITY_FAILED)
    if security_class not in {"COMMON_EQUITY", "ORDINARY_SHARES"}:
        failures.append(CriticalGateReasonEnum.UNSUPPORTED_SECURITY_CLASS)
    if not point_in_time_valid:
        failures.append(CriticalGateReasonEnum.POINT_IN_TIME_VIOLATION)
    if not policy_hash_matches:
        failures.append(CriticalGateReasonEnum.POLICY_HASH_MISMATCH)
    if not payload_hash_matches:
        failures.append(CriticalGateReasonEnum.PAYLOAD_HASH_MISMATCH)
    if abs(arithmetic_residual) > TOLERANCE_RESIDUAL:
        failures.append(CriticalGateReasonEnum.ARITHMETIC_RESIDUAL)
    if material_xbrl_mismatch:
        failures.append(CriticalGateReasonEnum.MATERIAL_XBRL_MISMATCH)
    if stale_data_blocking:
        failures.append(CriticalGateReasonEnum.STALE_DATA_BLOCKING)
    if not is_supported_entity:
        failures.append(CriticalGateReasonEnum.UNSUPPORTED_ENTITY)
    if record_corrupted:
        failures.append(CriticalGateReasonEnum.CORRUPTED_RECORD)

    passed = (len(failures) == 0) and critical_components_present
    return CriticalGateEvaluation(
        passed=passed,
        failures=failures,
        details={
            "failure_count": len(failures),
            "critical_components_present": critical_components_present,
        },
    )


def evaluate_entity_activation(
    ticker: str,
    cik: str,
    coverage_vector: CoverageVector,
    critical_gates: CriticalGateEvaluation,
    warnings: List[WarningItem],
    security_type: str = "COMMON_EQUITY",
    fast_v1_available: bool = True,
) -> FastEntityActivationEvaluation:
    """Full operational evaluation for an entity following the activation policy."""
    # 1. Coverage reconciliation check
    if not coverage_vector.is_reconciled:
        critical_gates.failures.append(CriticalGateReasonEnum.ARITHMETIC_RESIDUAL)
        critical_gates.passed = False

    eligible_cov = coverage_vector.activation_eligible_coverage
    tier = evaluate_coverage_tier(eligible_cov)

    has_system_critical = any(w.severity == WarningSeverityEnum.SYSTEM_CRITICAL for w in warnings)
    has_blocking = any(w.severity == WarningSeverityEnum.BLOCKING for w in warnings)

    # 2. Critical Gate Override:
    # If any critical gate fails or record corrupted or system-critical warning -> BLOCKED
    if not critical_gates.passed or has_system_critical:
        status = FastResultStatusEnum.BLOCKED
        canary_eligible = False
    elif has_blocking or tier == CoverageTierEnum.INSUFFICIENT:
        status = (
            FastResultStatusEnum.BLOCKED
            if has_blocking and any(f in critical_gates.failures for f in [CriticalGateReasonEnum.UNSUPPORTED_SECURITY_CLASS])
            else FastResultStatusEnum.NON_ACTIONABLE
        )
        canary_eligible = False
    elif tier == CoverageTierEnum.LIMITED:
        status = FastResultStatusEnum.SHADOW_REVIEW_REQUIRED
        canary_eligible = False
    else:  # HIGH coverage and passed all critical gates and no blocking/critical warnings
        if security_type == "COMMON_EQUITY" and fast_v1_available:
            status = FastResultStatusEnum.CANARY_ELIGIBLE
            canary_eligible = True
        else:
            status = FastResultStatusEnum.SHADOW_REVIEW_REQUIRED
            canary_eligible = False

    return FastEntityActivationEvaluation(
        ticker=ticker,
        cik=cik,
        coverage_vector=coverage_vector,
        coverage_tier=tier,
        fast_result_status=status,
        critical_gate_evaluation=critical_gates,
        warnings=warnings,
        actionable=False,  # Global invariant in SHADOW_ONLY: FALSE
        routing_eligible=False,  # Global invariant: DISABLED
        investment_score_eligible=False,  # Global invariant: DISABLED
        ranking_eligible=False,  # Global invariant: DISABLED
        canary_phase_1_eligible=canary_eligible,
        fallback_invoked=False,
    )


# ---------------------------------------------------------------------------
# Rollback & Kill-Switch Controller
# ---------------------------------------------------------------------------
class FastKillSwitchController:
    """Implements the formal Kill Switch and Rollback protocol.
    Guarantees acknowledgement latency < 1000ms.
    Reverts active policy to FAST v1 while preserving Shadow.4 query/publication.
    """

    def __init__(self, current_state: FastActivationStateEnum = FastActivationStateEnum.SHADOW_ONLY):
        self.current_state = current_state
        self.active_policy = FAST_SCORING_POLICY_VERSION
        self.shadow_publication_allowed = True
        self.consumer_authorization = False
        self.rollback_history: List[Dict[str, Any]] = []

    def trigger_kill_switch(self, reason: str, operator: str = "SYSTEM_WATCHDOG") -> Dict[str, Any]:
        """Trigger emergency rollback to FAST v1."""
        start_time = time.perf_counter()
        timestamp_utc = datetime.now(timezone.utc).isoformat()

        # Execute rollback state transition
        prev_state = self.current_state
        self.current_state = FastActivationStateEnum.ROLLED_BACK
        self.active_policy = "fast_scoring_v1.json"
        self.consumer_authorization = False
        # Shadow publication remains enabled for observability and post-mortem
        self.shadow_publication_allowed = True

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0

        receipt = {
            "kill_switch_invoked": True,
            "previous_state": prev_state.value,
            "new_state": self.current_state.value,
            "active_policy": self.active_policy,
            "reason": reason,
            "operator": operator,
            "timestamp_utc": timestamp_utc,
            "acknowledgement_latency_ms": round(elapsed_ms, 3),
            "acknowledgement_guarantee_met": elapsed_ms < 1000.0,
            "shadow_publication_preserved": self.shadow_publication_allowed,
            "consumer_authorization_revoked": not self.consumer_authorization,
        }
        self.rollback_history.append(receipt)
        return receipt


# ---------------------------------------------------------------------------
# Consumer Authorization Policy
# ---------------------------------------------------------------------------
class ConsumerAuthorizationPolicy:
    """Enforces consumer registration and explicit authorization tokens.
    No consumer can infer authorization from the presence of a score.
    """

    DEFAULT_REGISTRY = {
        "TECHNICAL_COMPARISON_CONSUMER": {
            "consumer_id": "TECHNICAL_COMPARISON_CONSUMER",
            "minimum_activation_state": FastActivationStateEnum.SHADOW_ONLY.value,
            "accepted_policy_versions": ["2.0.0-shadow.4", "2.0.0"],
            "accepted_coverage_tiers": [CoverageTierEnum.HIGH.value, CoverageTierEnum.LIMITED.value],
            "allowed_warning_severities": [WarningSeverityEnum.INFO.value, WarningSeverityEnum.REVIEW.value],
            "fallback_allowed": True,
            "decision_authority": "TECHNICAL_BENCHMARK_ONLY",
            "status": ConsumerStatusEnum.AUTHORIZED.value,
            "audit_log_required": True,
            "kill_switch_subscription": True,
        },
        "DEEP_RESEARCH_ROUTING": {
            "consumer_id": "DEEP_RESEARCH_ROUTING",
            "minimum_activation_state": FastActivationStateEnum.CANARY_PHASE_3.value,
            "accepted_policy_versions": ["2.0.0-shadow.4", "2.0.0"],
            "accepted_coverage_tiers": [CoverageTierEnum.HIGH.value],
            "allowed_warning_severities": [WarningSeverityEnum.INFO.value],
            "fallback_allowed": False,
            "decision_authority": "QUALIFIED_ROUTING",
            "status": ConsumerStatusEnum.BLOCKED.value,
            "audit_log_required": True,
            "kill_switch_subscription": True,
        },
        "INVESTMENT_SCORE_ENGINE": {
            "consumer_id": "INVESTMENT_SCORE_ENGINE",
            "minimum_activation_state": FastActivationStateEnum.PRODUCTION_ACTIVE.value,
            "accepted_policy_versions": ["2.0.0-shadow.4", "2.0.0"],
            "accepted_coverage_tiers": [CoverageTierEnum.HIGH.value],
            "allowed_warning_severities": [WarningSeverityEnum.INFO.value],
            "fallback_allowed": False,
            "decision_authority": "INVESTMENT_SYNTHESIS",
            "status": ConsumerStatusEnum.BLOCKED.value,
            "audit_log_required": True,
            "kill_switch_subscription": True,
        },
        "FAST_DECISION_RANKING": {
            "consumer_id": "FAST_DECISION_RANKING",
            "minimum_activation_state": FastActivationStateEnum.PRODUCTION_ACTIVE.value,
            "accepted_policy_versions": ["2.0.0-shadow.4", "2.0.0"],
            "accepted_coverage_tiers": [CoverageTierEnum.HIGH.value],
            "allowed_warning_severities": [WarningSeverityEnum.INFO.value],
            "fallback_allowed": False,
            "decision_authority": "CROSS_SECTIONAL_RANKING",
            "status": ConsumerStatusEnum.BLOCKED.value,
            "audit_log_required": True,
            "kill_switch_subscription": True,
        },
        "PORTFOLIO_OPTIMIZER": {
            "consumer_id": "PORTFOLIO_OPTIMIZER",
            "minimum_activation_state": FastActivationStateEnum.PRODUCTION_ACTIVE.value,
            "accepted_policy_versions": ["2.0.0-shadow.4", "2.0.0"],
            "accepted_coverage_tiers": [CoverageTierEnum.HIGH.value],
            "allowed_warning_severities": [WarningSeverityEnum.INFO.value],
            "fallback_allowed": False,
            "decision_authority": "PORTFOLIO_ALLOCATION",
            "status": ConsumerStatusEnum.BLOCKED.value,
            "audit_log_required": True,
            "kill_switch_subscription": True,
        },
        "PORTFOLIO_ACTIONS": {
            "consumer_id": "PORTFOLIO_ACTIONS",
            "minimum_activation_state": FastActivationStateEnum.PRODUCTION_ACTIVE.value,
            "accepted_policy_versions": ["2.0.0-shadow.4", "2.0.0"],
            "accepted_coverage_tiers": [CoverageTierEnum.HIGH.value],
            "allowed_warning_severities": [WarningSeverityEnum.INFO.value],
            "fallback_allowed": False,
            "decision_authority": "PORTFOLIO_EXECUTION",
            "status": ConsumerStatusEnum.BLOCKED.value,
            "audit_log_required": True,
            "kill_switch_subscription": True,
        },
        "USER_VISIBLE_INVESTMENT_RECOMMENDATIONS": {
            "consumer_id": "USER_VISIBLE_INVESTMENT_RECOMMENDATIONS",
            "minimum_activation_state": FastActivationStateEnum.PRODUCTION_ACTIVE.value,
            "accepted_policy_versions": ["2.0.0-shadow.4", "2.0.0"],
            "accepted_coverage_tiers": [CoverageTierEnum.HIGH.value],
            "allowed_warning_severities": [WarningSeverityEnum.INFO.value],
            "fallback_allowed": False,
            "decision_authority": "EXTERNAL_REPORTING",
            "status": ConsumerStatusEnum.BLOCKED.value,
            "audit_log_required": True,
            "kill_switch_subscription": True,
        },
        "FAST_ADVISORY_ROUTING_OBSERVER": {
            "consumer_id": "FAST_ADVISORY_ROUTING_OBSERVER",
            "minimum_activation_state": FastActivationStateEnum.CANARY_PHASE_2.value,
            "accepted_policy_versions": ["2.0.0-shadow.4", "2.0.0"],
            "accepted_coverage_tiers": [CoverageTierEnum.HIGH.value],
            "allowed_warning_severities": [WarningSeverityEnum.INFO.value, WarningSeverityEnum.REVIEW.value],
            "fallback_allowed": False,
            "decision_authority": "ADVISORY_OBSERVABILITY_ONLY",
            "status": ConsumerStatusEnum.AUTHORIZED.value,
            "audit_log_required": True,
            "kill_switch_subscription": True,
        },
    }

    _registry = None

    @classmethod
    def get_registry(cls) -> Dict[str, Dict[str, Any]]:
        if cls._registry is None:
            cls._registry = {k: dict(v) for k, v in cls.DEFAULT_REGISTRY.items()}
        return cls._registry

    @classmethod
    def reset_registry(cls):
        cls._registry = {k: dict(v) for k, v in cls.DEFAULT_REGISTRY.items()}

    @classmethod
    def set_consumer_status(cls, consumer_id: str, status: str):
        registry = cls.get_registry()
        if consumer_id in registry:
            registry[consumer_id]["status"] = status

    @classmethod
    def get_consumer_status(cls, consumer_id: str) -> str:
        registry = cls.get_registry()
        consumer = registry.get(consumer_id)
        if not consumer:
            return ConsumerStatusEnum.BLOCKED.value
        return consumer["status"]

    @classmethod
    def verify_consumption_allowed(
        cls, consumer_id: str, current_state: FastActivationStateEnum
    ) -> Tuple[bool, str]:
        # Handle aliases
        if consumer_id == "DEEP_RESEARCH_ROUTING_AUTOMATIC":
            consumer_id = "DEEP_RESEARCH_ROUTING"
        if consumer_id in {"USER_VISIBLE_RECOMMENDATIONS", "USER_VISIBLE_INVESTMENT_RECOMMENDATION"}:
            consumer_id = "USER_VISIBLE_INVESTMENT_RECOMMENDATIONS"
        if consumer_id == "PRODUCTION_ACTIONS":
            consumer_id = "PORTFOLIO_ACTIONS"

        # Explicitly block unauthorized downstream consumers in all pre-production and routing-only states
        if consumer_id in {
            "INVESTMENT_SCORE_ENGINE",
            "FAST_DECISION_RANKING",
            "PORTFOLIO_OPTIMIZER",
            "PORTFOLIO_ACTIONS",
            "USER_VISIBLE_INVESTMENT_RECOMMENDATIONS",
            "PRODUCTION_ACTIONS",
        }:
            if current_state in {
                FastActivationStateEnum.SHADOW_ONLY,
                FastActivationStateEnum.CANARY_PHASE_1,
                FastActivationStateEnum.CANARY_PHASE_2,
                FastActivationStateEnum.CANARY_PHASE_3,
                FastActivationStateEnum.CANARY_PHASE_4,
                FastActivationStateEnum.CANARY_ACTIVE_PHASE_4,
                FastActivationStateEnum.PRODUCTION_ELIGIBLE,
                FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY,
                FastActivationStateEnum.ROLLED_BACK,
                FastActivationStateEnum.SUSPENDED,
            }:
                return False, f"CONSUMER_BLOCKED: {consumer_id} consumption is explicitly BLOCKED in state {current_state}."

        registry = cls.get_registry()
        consumer = registry.get(consumer_id)
        if not consumer:
            return False, f"UNKNOWN_CONSUMER: {consumer_id} is not registered."

        if consumer["status"] == ConsumerStatusEnum.SUSPENDED.value:
            return False, f"CONSUMER_SUSPENDED: {consumer_id} consumption is SUSPENDED."

        if consumer["status"] == ConsumerStatusEnum.AUTHORIZED_FOR_SIMULATION_ONLY.value:
            if current_state == FastActivationStateEnum.SHADOW_ONLY:
                return True, "AUTHORIZED_FOR_SIMULATION_ONLY"
            return False, f"SIMULATION_ONLY_CONSUMER: Not permitted in state {current_state}."

        # Production Active Routing Only state
        if current_state == FastActivationStateEnum.PRODUCTION_ACTIVE_ROUTING_ONLY:
            if consumer_id in {"DEEP_RESEARCH_ROUTING", "DEEP_RESEARCH_ROUTING_AUTOMATIC"}:
                if consumer["status"] in {
                    ConsumerStatusEnum.AUTHORIZED.value,
                    ConsumerStatusEnum.AUTHORIZED_RESTRICTED.value,
                    ConsumerStatusEnum.AUTHORIZED_CANARY_RESTRICTED.value,
                    "AUTHORIZED_RESTRICTED",
                } and consumer["status"] != ConsumerStatusEnum.SUSPENDED.value:
                    return True, "AUTHORIZED_RESTRICTED"
                return False, f"ROUTING_CONSUMER_BLOCKED: Deep Research routing is {consumer['status']}."
            return False, f"UNAUTHORIZED_CONSUMER: {consumer_id} is not authorized in current state {current_state}."

        is_authorized = (
            consumer["status"] in {
                ConsumerStatusEnum.AUTHORIZED.value,
                ConsumerStatusEnum.AUTHORIZED_CANARY_RESTRICTED.value,
                ConsumerStatusEnum.AUTHORIZED_RESTRICTED.value,
            }
            or (
                current_state in {
                    FastActivationStateEnum.CANARY_PHASE_3,
                    FastActivationStateEnum.CANARY_PHASE_4,
                    FastActivationStateEnum.CANARY_ACTIVE_PHASE_4,
                }
                and consumer_id in {"DEEP_RESEARCH_ROUTING", "DEEP_RESEARCH_ROUTING_AUTOMATIC"}
                and consumer["status"] != ConsumerStatusEnum.SUSPENDED.value
            )
        )

        if is_authorized:
            if consumer_id == "TECHNICAL_COMPARISON_CONSUMER":
                if current_state in {
                    FastActivationStateEnum.SHADOW_ONLY,
                    FastActivationStateEnum.CANARY_PHASE_1,
                    FastActivationStateEnum.CANARY_PHASE_2,
                    FastActivationStateEnum.CANARY_PHASE_3,
                    FastActivationStateEnum.CANARY_PHASE_4,
                    FastActivationStateEnum.CANARY_ACTIVE_PHASE_4,
                }:
                    return True, "AUTHORIZED_TECHNICAL_COMPARISON"
                return False, f"TECHNICAL_CONSUMER_STATE_MISMATCH: Not authorized in state {current_state}."

            if consumer_id == "FAST_ADVISORY_ROUTING_OBSERVER":
                if current_state in {
                    FastActivationStateEnum.CANARY_PHASE_2,
                    FastActivationStateEnum.CANARY_PHASE_3,
                    FastActivationStateEnum.CANARY_PHASE_4,
                    FastActivationStateEnum.CANARY_ACTIVE_PHASE_4,
                }:
                    return True, "AUTHORIZED_ADVISORY_ROUTING_OBSERVER"
                return False, f"ADVISORY_CONSUMER_STATE_MISMATCH: Not authorized in state {current_state}."

            if consumer_id in {"DEEP_RESEARCH_ROUTING", "DEEP_RESEARCH_ROUTING_AUTOMATIC"}:
                if current_state in {
                    FastActivationStateEnum.CANARY_PHASE_3,
                    FastActivationStateEnum.CANARY_PHASE_4,
                    FastActivationStateEnum.CANARY_ACTIVE_PHASE_4,
                }:
                    return True, "AUTHORIZED_CANARY_RESTRICTED"
                return False, f"ROUTING_CONSUMER_BLOCKED: Deep Research routing is BLOCKED in state {current_state}."

            return False, f"UNAUTHORIZED_CONSUMER: {consumer_id} is not authorized in current state {current_state}."

        if consumer["status"] == ConsumerStatusEnum.BLOCKED.value:
            return False, f"CONSUMER_BLOCKED: {consumer_id} consumption is explicitly BLOCKED."

        return False, f"UNAUTHORIZED_CONSUMER: {consumer_id} is not authorized in current state {current_state}."
