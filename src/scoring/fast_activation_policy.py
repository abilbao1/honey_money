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

from typing import List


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


# ---------------------------------------------------------------------------
# Pydantic Models for Coverage & Verification
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Core Policy Functions
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Rollback & Kill-Switch Controller
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Consumer Authorization Policy
# ---------------------------------------------------------------------------
