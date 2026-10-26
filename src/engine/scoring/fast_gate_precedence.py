# -*- coding: utf-8 -*-
"""FastGatePrecedenceResolver: Unified Precedence and State Preservation for FAST Gates.

Mandates: DEC-20260925-031, DEC-20261026-038 (H4 Governance)
Resolves explicit deterministic precedence between FastDistressGate and FastApplicabilityGate.
Preserves both axes on every evaluated entity:
- profile_applicability_status
- distress_status
- final_gate_status
- final_status_authority
- secondary_statuses
- distress_evidence_coverage
- distress_gate_result
- distress_lifecycle_status
- distress_evidence_ledger
"""

from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field

from src.engine.scoring.fast_distress_gate import FastDistressGate, DistressGateResult
from src.engine.scoring.fast_applicability_gate import FastApplicabilityGate, ApplicabilityGateResult


@dataclass
class CombinedGateResolution:
    profile_applicability_status: str
    distress_status: Optional[str]
    final_gate_status: str
    final_status_authority: str
    secondary_statuses: List[str]
    is_eligible_for_fast_standard: bool
    blocking_reason: Optional[str] = None
    resolved_profile: str = "GENERAL_OPERATING"
    business_stage: Optional[str] = None
    evidence_trail: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    distress_evidence_coverage: str = "COMPLETE"
    distress_gate_result: str = "NO_BLOCKING_EVIDENCE_FOUND"
    distress_lifecycle_status: str = "UNKNOWN"
    distress_evidence_ledger: Optional[Any] = None


class FastGatePrecedenceResolver:
    """Authoritative gate precedence and multi-axis status resolution engine."""

    # Explicit canonical precedence order (lower index = higher priority)
    PRECEDENCE_ORDER = [
        "BLOCKED_BANKRUPTCY",
        "BLOCKED_LIQUIDATION",
        "BLOCKED_CESSATION",
        "OUT_OF_SCOPE_COMMERCIAL_BANK",
        "OUT_OF_SCOPE_INSURER",
        "OUT_OF_SCOPE_REIT",
        "OUT_OF_SCOPE_PRE_REVENUE_BIOTECH",
        "BLOCKED_UNSUPPORTED_PROFILE",
        "PROFILE_UNRESOLVED",
        "BLOCKED_INPUT_FAILED",
        "ELIGIBLE_FAST_STANDARD",
    ]

    @classmethod
    def resolve(
        cls,
        candidate_data: Dict[str, Any],
        sec_facts: Optional[Dict[str, Any]] = None,
        financial_metrics: Optional[Dict[str, Any]] = None,
        data_cutoff: Optional[str] = None,
        distress_ledger: Optional[Any] = None,
        enforce_complete_distress_evidence: bool = False,
        **kwargs: Any,
    ) -> CombinedGateResolution:
        """Evaluates both FastDistressGate and FastApplicabilityGate, applying deterministic precedence."""
        # 1. Evaluate both gates independently
        distress_res = FastDistressGate.evaluate(
            candidate_data,
            sec_facts=sec_facts,
            data_cutoff=data_cutoff,
            distress_ledger=distress_ledger,
            enforce_complete_distress_evidence=enforce_complete_distress_evidence,
        )
        app_res = FastApplicabilityGate.evaluate(candidate_data, sec_facts, financial_metrics, data_cutoff)

        profile_app_status = app_res.result_status
        distress_status = distress_res.result_status if distress_res.is_blocked else None

        secondary_statuses: List[str] = []
        combined_warnings: List[str] = []
        combined_warnings.extend(distress_res.warnings)
        combined_warnings.extend(app_res.warnings)

        combined_evidence: Dict[str, Any] = {
            "distress_evidence": distress_res.evidence_trail,
            "applicability_evidence": app_res.evidence_trail,
        }

        # 2. Determine final status and authority via PRECEDENCE_ORDER
        if distress_res.is_blocked and distress_status:
            # Entity has terminal distress or input failure
            d_idx = cls.PRECEDENCE_ORDER.index(distress_status) if distress_status in cls.PRECEDENCE_ORDER else 0
            p_idx = cls.PRECEDENCE_ORDER.index(profile_app_status) if profile_app_status in cls.PRECEDENCE_ORDER else 999

            if d_idx <= p_idx:
                final_status = distress_status
                if distress_status == "BLOCKED_INPUT_FAILED":
                    final_authority = "FastDistressGate (Incomplete Evidence Precedence)"
                else:
                    final_authority = "FastDistressGate (Terminal Insolvency Precedence)"
                if profile_app_status != "ELIGIBLE_FAST_STANDARD":
                    secondary_statuses.append(profile_app_status)
                blocking_reason = distress_res.blocking_reason
            else:
                final_status = profile_app_status
                final_authority = "FastApplicabilityGate"
                secondary_statuses.append(distress_status)
                blocking_reason = app_res.blocking_reason
        else:
            # Entity has no terminal distress
            final_status = profile_app_status
            final_authority = "FastApplicabilityGate"
            blocking_reason = app_res.blocking_reason

        is_eligible = (final_status == "ELIGIBLE_FAST_STANDARD")

        return CombinedGateResolution(
            profile_applicability_status=profile_app_status,
            distress_status=distress_status,
            final_gate_status=final_status,
            final_status_authority=final_authority,
            secondary_statuses=secondary_statuses,
            is_eligible_for_fast_standard=is_eligible,
            blocking_reason=blocking_reason,
            resolved_profile=app_res.resolved_profile,
            business_stage=app_res.business_stage,
            evidence_trail=combined_evidence,
            warnings=combined_warnings,
            distress_evidence_coverage=distress_res.distress_evidence_coverage,
            distress_gate_result=distress_res.distress_gate_result,
            distress_lifecycle_status=distress_res.distress_lifecycle_status,
            distress_evidence_ledger=distress_res.distress_evidence_ledger,
        )
