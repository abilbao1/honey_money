# -*- coding: utf-8 -*-
"""FastDistressGate: Independent SEC evidence-based distress evaluation.

Mandate: DEC-20260925-031
Operates as a pre-scoring gate separate from the ApplicabilityGate.
Evaluates affirmative, verifiable SEC filings and audit disclosures at point-in-time cutoff.

Terminal Evidence (Immediate Block):
- Form 8-K Item 1.03: Bankruptcy or Receivership -> BLOCKED_BANKRUPTCY
- Confirmed Liquidation Plan / Cessation of Operations -> BLOCKED_LIQUIDATION
- Court-supervised insolvency / Chapter 11 / Chapter 7 -> BLOCKED_BANKRUPTCY

Auditor Going Concern Qualifications:
- AUDITOR_GOING_CONCERN_QUALIFICATION: Independent auditor report contains explanatory
  paragraph expressing substantial doubt as to ability to continue as a going concern
  under PCAOB AS 2415 that remains material at cutoff -> BLOCKED_GOING_CONCERN
- SUBSTANTIAL_DOUBT_ALLEVIATED_BY_MANAGEMENT_PLAN: Substantial doubt was raised in notes
  but management's plan alleviated the doubt prior to audit certification -> DISTRESS_WARNING (Not blocked)

Composite Signals (Non-Terminal Warning Only):
- Current ratio < 1, negative FCF, negative equity, delisting, or ticker Q suffix
  can trigger DISTRESS_WARNING, but never terminal block by themselves.
"""

from typing import Dict, Any, Optional, List, Tuple
from dataclasses import dataclass, field


@dataclass
class DistressGateResult:
    is_blocked: bool
    result_status: Optional[str] = None  # BLOCKED_BANKRUPTCY, BLOCKED_LIQUIDATION, BLOCKED_GOING_CONCERN, or None
    blocking_reason: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    evidence_trail: Dict[str, Any] = field(default_factory=dict)


class FastDistressGate:
    """Pre-scoring distress gate evaluating primary SEC filing evidence."""

    GATE_VERSION = "1.0.0"

    @classmethod
    def evaluate(
        cls,
        candidate_data: Dict[str, Any],
        sec_facts: Optional[Dict[str, Any]] = None,
        data_cutoff: Optional[str] = None,
    ) -> DistressGateResult:
        """Evaluates candidate data and SEC facts for affirmative distress triggers."""
        warnings: List[str] = []
        evidence: Dict[str, Any] = {}

        ticker = str(candidate_data.get("ticker", "")).strip().upper()
        cik = str(candidate_data.get("cik", "")).strip().zfill(10)

        # -------------------------------------------------------------
        # 1. Primary Terminal Authority: Form 8-K Item 1.03 (Bankruptcy/Receivership)
        # -------------------------------------------------------------
        has_8k_103 = bool(
            candidate_data.get("sec_8k_item_1_03")
            or candidate_data.get("bankruptcy_filed")
            or candidate_data.get("is_in_bankruptcy")
        )
        if has_8k_103:
            filing_date = candidate_data.get("bankruptcy_filing_date", "Audited point-in-time")
            evidence["8k_item_1_03"] = True
            evidence["filing_date"] = filing_date
            return DistressGateResult(
                is_blocked=True,
                result_status="BLOCKED_BANKRUPTCY",
                blocking_reason=f"Form 8-K Item 1.03 (Bankruptcy or Receivership) filed on {filing_date}",
                warnings=warnings,
                evidence_trail=evidence,
            )

        # -------------------------------------------------------------
        # 2. Primary Terminal Authority: Liquidation / Cessation
        # -------------------------------------------------------------
        has_liquidation = bool(
            candidate_data.get("liquidation_plan_confirmed")
            or candidate_data.get("cessation_of_operations")
            or candidate_data.get("is_liquidating")
        )
        if has_liquidation:
            evidence["liquidation"] = True
            return DistressGateResult(
                is_blocked=True,
                result_status="BLOCKED_LIQUIDATION",
                blocking_reason="Confirmed plan of complete liquidation or cessation of substantially all operations",
                warnings=warnings,
                evidence_trail=evidence,
            )

        # -------------------------------------------------------------
        # 3. Auditor Going Concern Explanatory Paragraph
        # -------------------------------------------------------------
        # Distinguish alleviated doubt vs unmitigated audit qualification
        going_concern_status = candidate_data.get("going_concern_status")
        has_auditor_qualification = (
            going_concern_status == "AUDITOR_GOING_CONCERN_QUALIFICATION"
            or candidate_data.get("auditor_going_concern_qualification") is True
        )
        is_alleviated = (
            going_concern_status == "SUBSTANTIAL_DOUBT_ALLEVIATED_BY_MANAGEMENT_PLAN"
            or candidate_data.get("going_concern_alleviated") is True
        )

        if has_auditor_qualification and not is_alleviated:
            evidence["auditor_going_concern"] = "AUDITOR_GOING_CONCERN_QUALIFICATION"
            return DistressGateResult(
                is_blocked=True,
                result_status="BLOCKED_GOING_CONCERN",
                blocking_reason="Independent auditor report contains unmitigated going concern qualification (PCAOB AS 2415)",
                warnings=warnings,
                evidence_trail=evidence,
            )
        elif is_alleviated:
            warnings.append(
                "DISTRESS_WARNING: Substantial doubt was raised in notes but management's plan alleviated doubt prior to cutoff."
            )
            evidence["auditor_going_concern"] = "SUBSTANTIAL_DOUBT_ALLEVIATED_BY_MANAGEMENT_PLAN"

        # -------------------------------------------------------------
        # 4. Composite Ratios & Corroborating Signals (Non-terminal)
        # -------------------------------------------------------------
        # Current ratio < 1.0
        current_ratio = candidate_data.get("current_ratio")
        if current_ratio is not None and current_ratio < 1.0:
            warnings.append(f"DISTRESS_WARNING: Working capital deficit (current ratio {current_ratio:.2f} < 1.0).")
            evidence["current_ratio_deficit"] = current_ratio

        # Negative equity
        equity = candidate_data.get("stockholders_equity") or candidate_data.get("total_equity")
        if equity is not None and equity < 0:
            warnings.append("DISTRESS_WARNING: Negative book equity detected.")
            evidence["negative_equity"] = equity

        # Negative FCF
        fcf = candidate_data.get("fcf") or candidate_data.get("free_cash_flow")
        if fcf is not None and fcf < 0:
            warnings.append("DISTRESS_WARNING: Negative free cash flow reported.")
            evidence["negative_fcf"] = fcf

        # Market listing / Ticker Q suffix (Corroboration only, never primary block!)
        has_q_suffix = ticker.endswith("Q") or bool(candidate_data.get("ticker_has_q_suffix"))
        is_delisted = bool(candidate_data.get("is_delisted") or candidate_data.get("exchange_status") == "DELISTED")

        if has_q_suffix or is_delisted:
            warnings.append(
                f"DISTRESS_WARNING: Ticker indicates OTC/Delisted trading status (Q suffix: {has_q_suffix}, Delisted: {is_delisted}). "
                "Requires positive SEC filing corroboration before terminal action."
            )
            evidence["market_distress_corroboration"] = {"has_q_suffix": has_q_suffix, "is_delisted": is_delisted}

        # Candidate passed distress gate without terminal block
        return DistressGateResult(
            is_blocked=False,
            result_status=None,
            blocking_reason=None,
            warnings=warnings,
            evidence_trail=evidence,
        )
