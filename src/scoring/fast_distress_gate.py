# -*- coding: utf-8 -*-
"""FastDistressGate: Independent SEC evidence-based distress evaluation.

Mandates: DEC-20260925-031, DEC-20261026-038 (H4 Governance)
Operates as a pre-scoring gate separate from the ApplicabilityGate.
Evaluates affirmative, verifiable SEC filings and audit disclosures at point-in-time cutoff.

Terminal Evidence (Immediate Block, result_status = BLOCKED_BANKRUPTCY | BLOCKED_LIQUIDATION | BLOCKED_CESSATION):
- Form 8-K Item 1.03: Bankruptcy or Receivership -> BLOCKED_BANKRUPTCY
- Court-supervised insolvency / Chapter 11 / Chapter 7 -> BLOCKED_BANKRUPTCY
- Confirmed Liquidation Plan / LiquidationBasisOfAccounting / Liquidating Trust -> BLOCKED_LIQUIDATION
- Confirmed Cessation of Operations -> BLOCKED_CESSATION

Non-Blocking Severe Warnings (is_blocked = False, result_status = None, distress_gate_result = DISTRESS_WARNING_NON_BLOCKING):
- Going concern doubt (affirmative PCAOB AS 2415 auditor explanatory paragraph AND ASC 205-40 alleviated doubt)
  Under DEC-20261026-038, going concern is a non-blocking warning unless accompanied by active bankruptcy,
  receivership, liquidation, or cessation of operations! Clean/negated opinion produces NO_BLOCKING_EVIDENCE_FOUND.
- Covenant breach without insolvency
- Active debt default (Form 8-K Item 2.04 or DebtDefaultAmount > 0) without active insolvency
  (cured/waived on or before cutoff is marked RESOLVED)
- Form 8-K Item 4.02 non-reliance on prior financial statements
- Negative stockholders' equity (e.g. FICO, HPQ)
- Negative free cash flow or operating cash flow
- Reduced interest coverage (0 < IC < 1.5) or working capital deficit (Current Ratio < 1.0)
- OTC 5-character ticker ending in Q (len(ticker) == 5 and ticker.endswith("Q"))
  Standard tickers of length <= 4 ending in Q (e.g. NDAQ, IONQ, HPQ) never emit Q-suffix warnings.

Missing / Incomplete Evidence (When enforce_complete_distress_evidence = True):
- Resolves to is_blocked = True, result_status = "BLOCKED_INPUT_FAILED",
  blocking_reason = "DISTRESS_EVIDENCE_INCOMPLETE", distress_evidence_coverage = "UNAVAILABLE",
  distress_gate_result = "DISTRESS_EVIDENCE_INCOMPLETE".
"""

from typing import Dict, Any, Optional, List, Tuple, Union
from dataclasses import dataclass, field
import json
import logging
import os

from src.scoring.contracts.distress_evidence import (
    DistressCoverageEnum,
    DistressGateResultEnum,
    DistressLifecycleStatusEnum,
    DistressEvidenceSignal,
    DistressEvidenceLedger,
)
from src.screening.distress_extractor import (
    SecDistressEvidenceExtractor,
    RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11,
    RULE_BLOCK_CHAPTER_7_OR_RECEIVERSHIP,
    RULE_BLOCK_CONFIRMED_LIQUIDATION,
    RULE_BLOCK_CONFIRMED_CESSATION_OF_OPERATIONS,
    RULE_BLOCK_FORM_8K_ITEM_1_03_ACTIVE,
    RULE_BLOCK_ACTIVE_INSOLVENCY_PROCEEDING,
    RULE_SIGNAL_OTC_5CHAR_Q_SUFFIX,
    RULE_WARN_GOING_CONCERN_DOUBT,
    RULE_WARN_COVENANT_BREACH_NO_INSOLVENCY,
    RULE_WARN_DEBT_DEFAULT_NO_INSOLVENCY,
    RULE_WARN_FORM_8K_ITEM_4_02_NON_RELIANCE,
    RULE_WARN_NEGATIVE_STOCKHOLDERS_EQUITY,
    RULE_WARN_NEGATIVE_CASH_FLOW,
    RULE_WARN_WEAK_LIQUIDITY_OR_COVERAGE,
)

logger = logging.getLogger(__name__)


@dataclass
class DistressGateResult:
    is_blocked: bool
    result_status: Optional[str] = None  # BLOCKED_BANKRUPTCY, BLOCKED_LIQUIDATION, BLOCKED_CESSATION, BLOCKED_INPUT_FAILED, or None
    blocking_reason: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    evidence_trail: Dict[str, Any] = field(default_factory=dict)
    distress_evidence_coverage: str = "COMPLETE"  # COMPLETE | PARTIAL | UNAVAILABLE
    distress_gate_result: str = "NO_BLOCKING_EVIDENCE_FOUND"  # NO_BLOCKING_EVIDENCE_FOUND | DISTRESS_WARNING_NON_BLOCKING | DISTRESS_BLOCKED | DISTRESS_EVIDENCE_INCOMPLETE
    distress_lifecycle_status: str = "UNKNOWN"  # ACTIVE | RESOLVED | SUPERSEDED | UNKNOWN
    distress_evidence_ledger: Optional[Any] = None
    active_blocking_signals: List[Dict[str, Any]] = field(default_factory=list)
    active_warning_signals: List[Dict[str, Any]] = field(default_factory=list)
    resolved_historical_signals: List[Dict[str, Any]] = field(default_factory=list)


class FastDistressGate:
    """Pre-scoring distress gate evaluating primary SEC filing evidence (DEC-20261026-038)."""

    GATE_VERSION = "2.0.0"

    TERMINAL_BLOCKING_RULES = {
        RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11: "BLOCKED_BANKRUPTCY",
        RULE_BLOCK_CHAPTER_7_OR_RECEIVERSHIP: "BLOCKED_BANKRUPTCY",
        RULE_BLOCK_CONFIRMED_LIQUIDATION: "BLOCKED_LIQUIDATION",
        RULE_BLOCK_CONFIRMED_CESSATION_OF_OPERATIONS: "BLOCKED_CESSATION",
        RULE_BLOCK_FORM_8K_ITEM_1_03_ACTIVE: "BLOCKED_BANKRUPTCY",
        RULE_BLOCK_ACTIVE_INSOLVENCY_PROCEEDING: "BLOCKED_BANKRUPTCY",
    }

    WARNING_RULES = {
        RULE_SIGNAL_OTC_5CHAR_Q_SUFFIX,
        RULE_WARN_GOING_CONCERN_DOUBT,
        RULE_WARN_COVENANT_BREACH_NO_INSOLVENCY,
        RULE_WARN_DEBT_DEFAULT_NO_INSOLVENCY,
        RULE_WARN_FORM_8K_ITEM_4_02_NON_RELIANCE,
        RULE_WARN_NEGATIVE_STOCKHOLDERS_EQUITY,
        RULE_WARN_NEGATIVE_CASH_FLOW,
        RULE_WARN_WEAK_LIQUIDITY_OR_COVERAGE,
    }

    @classmethod
    def evaluate(
        cls,
        candidate_data: Dict[str, Any],
        sec_facts: Optional[Dict[str, Any]] = None,
        data_cutoff: Optional[str] = None,
        distress_ledger: Optional[Any] = None,
        enforce_complete_distress_evidence: bool = False,
    ) -> DistressGateResult:
        """Evaluates candidate data and SEC distress facts for point-in-time triggers."""
        ticker = str(candidate_data.get("ticker", "")).strip().upper()
        raw_cik = candidate_data.get("cik")
        cik = str(raw_cik).strip().zfill(10) if raw_cik is not None and str(raw_cik).strip() != "" else ""
        legal_name = str(
            candidate_data.get("legal_entity_name", candidate_data.get("company_name", ticker))
        ).strip()
        norm_cutoff = str(data_cutoff or candidate_data.get("data_cutoff", "2099-12-31"))[:10]
        enforce_complete = bool(
            enforce_complete_distress_evidence
            or candidate_data.get("enforce_complete_distress_evidence", False)
        )

        warnings: List[str] = []
        evidence: Dict[str, Any] = {}
        active_blocking_signals: List[Dict[str, Any]] = []
        active_warning_signals: List[Dict[str, Any]] = []
        resolved_historical_signals: List[Dict[str, Any]] = []

        # -------------------------------------------------------------
        # 1. Resolve Distress Evidence Ledger
        # -------------------------------------------------------------
        ledger: Optional[DistressEvidenceLedger] = None
        if distress_ledger is not None:
            if isinstance(distress_ledger, DistressEvidenceLedger):
                ledger = distress_ledger
            elif isinstance(distress_ledger, dict):
                ledger = DistressEvidenceLedger.from_dict(distress_ledger)
        elif candidate_data.get("distress_evidence_ledger") is not None:
            raw_l = candidate_data.get("distress_evidence_ledger")
            if isinstance(raw_l, DistressEvidenceLedger):
                ledger = raw_l
            elif isinstance(raw_l, dict):
                ledger = DistressEvidenceLedger.from_dict(raw_l)
        elif candidate_data.get("distress_evidence_ledger_json") is not None:
            raw_json = candidate_data.get("distress_evidence_ledger_json")
            if isinstance(raw_json, str) and raw_json.strip():
                try:
                    ledger = DistressEvidenceLedger.from_json(raw_json)
                except Exception as e:
                    logger.warning(f"Failed to parse distress_evidence_ledger_json: {e}")

        # If ledger is not provided, attempt extraction from sealed snapshot / facts
        if ledger is None and cik:
            try:
                extractor = SecDistressEvidenceExtractor()
                ledger = extractor.extract_distress_ledger(
                    cik=cik,
                    ticker=ticker,
                    legal_entity_name=legal_name,
                    data_cutoff=norm_cutoff,
                )
            except Exception as e:
                logger.debug(f"SecDistressEvidenceExtractor extraction skipped for CIK {cik}: {e}")

        # Determine evidence coverage
        declared_coverage = candidate_data.get("distress_evidence_coverage")
        if declared_coverage:
            coverage_val = str(declared_coverage).upper()
        elif ledger is not None:
            cov = getattr(ledger, "distress_evidence_coverage", None) or getattr(ledger, "coverage", DistressCoverageEnum.COMPLETE)
            coverage_val = cov.value if hasattr(cov, "value") else str(cov).upper()
        else:
            coverage_val = "PARTIAL" if candidate_data else "UNAVAILABLE"

        # Ingest signals from ledger if available
        if ledger is not None and getattr(ledger, "signals", None):
            for sig in ledger.signals:
                s_dict = sig.model_dump() if hasattr(sig, "model_dump") else (sig.dict() if hasattr(sig, "dict") else dict(sig))
                sig_filed = str(s_dict.get("filed_at") or "")[:10]
                is_pit_eligible = bool(s_dict.get("cutoff_eligibility", True)) and (not sig_filed or sig_filed <= norm_cutoff)
                if not is_pit_eligible:
                    continue

                l_status = s_dict.get("lifecycle_status")
                l_status_str = l_status.value if hasattr(l_status, "value") else str(l_status).upper()
                rule_id = s_dict.get("rule_triggered")

                if l_status_str in ("RESOLVED", "SUPERSEDED"):
                    resolved_historical_signals.append(s_dict)
                elif l_status_str == "ACTIVE":
                    if rule_id in cls.TERMINAL_BLOCKING_RULES:
                        active_blocking_signals.append(s_dict)
                    elif rule_id in cls.WARNING_RULES or s_dict.get("severity_class") == "WARNING":
                        active_warning_signals.append(s_dict)
                        desc = s_dict.get("description") or rule_id
                        warnings.append(f"DISTRESS_WARNING: {desc}")
                else:
                    if rule_id in cls.TERMINAL_BLOCKING_RULES:
                        active_blocking_signals.append(s_dict)
                    elif rule_id in cls.WARNING_RULES:
                        active_warning_signals.append(s_dict)

        # -------------------------------------------------------------
        # 2. Form 8-K Item 1.03 / Active Bankruptcy / Receivership
        # -------------------------------------------------------------
        has_8k_103 = bool(
            candidate_data.get("sec_8k_item_1_03")
            or candidate_data.get("bankruptcy_filed")
            or candidate_data.get("is_in_bankruptcy")
            or candidate_data.get("court_supervised_insolvency")
            or candidate_data.get("chapter_11")
            or candidate_data.get("chapter_7")
            or candidate_data.get("receivership")
        )
        if has_8k_103:
            filing_date = str(candidate_data.get("bankruptcy_filing_date") or candidate_data.get("filing_date") or "Audited point-in-time")
            is_pit = (filing_date == "Audited point-in-time") or (filing_date[:10] <= norm_cutoff)
            if is_pit:
                resolved_date = candidate_data.get("bankruptcy_resolved_date") or candidate_data.get("plan_effective_date") or candidate_data.get("emergence_date")
                is_resolved = bool(
                    candidate_data.get("is_bankruptcy_resolved")
                    or (resolved_date and str(resolved_date)[:10] <= norm_cutoff)
                )
                sig_data = {
                    "rule_id": RULE_BLOCK_FORM_8K_ITEM_1_03_ACTIVE if candidate_data.get("sec_8k_item_1_03") else (
                        RULE_BLOCK_CHAPTER_7_OR_RECEIVERSHIP if (candidate_data.get("chapter_7") or candidate_data.get("receivership")) else RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11
                    ),
                    "category": "BANKRUPTCY",
                    "filed_at": filing_date,
                    "lifecycle_status": "RESOLVED" if is_resolved else "ACTIVE",
                    "severity_class": "RESOLVED" if is_resolved else "BLOCKING",
                    "description": f"Form 8-K Item 1.03 (Bankruptcy or Receivership) filed on {filing_date}" if candidate_data.get("sec_8k_item_1_03") else f"Active bankruptcy or receivership proceeding filed on {filing_date}",
                }
                if is_resolved:
                    resolved_historical_signals.append(sig_data)
                    evidence["8k_item_1_03_resolved"] = True
                    evidence["filing_date"] = filing_date
                    evidence["resolved_date"] = str(resolved_date)
                else:
                    active_blocking_signals.append(sig_data)
                    evidence["8k_item_1_03"] = True
                    evidence["filing_date"] = filing_date

        # -------------------------------------------------------------
        # 3. Confirmed Liquidation / Cessation of Operations
        # -------------------------------------------------------------
        has_liquidation = bool(
            candidate_data.get("liquidation_plan_confirmed")
            or candidate_data.get("is_liquidating")
            or candidate_data.get("liquidation_basis_of_accounting")
        )
        if has_liquidation:
            liq_date = str(candidate_data.get("liquidation_date") or "Audited point-in-time")
            is_pit = (liq_date == "Audited point-in-time") or (liq_date[:10] <= norm_cutoff)
            if is_pit:
                sig_data = {
                    "rule_id": RULE_BLOCK_CONFIRMED_LIQUIDATION,
                    "category": "LIQUIDATION",
                    "filed_at": liq_date,
                    "lifecycle_status": "ACTIVE",
                    "severity_class": "BLOCKING",
                    "description": "Confirmed plan of complete liquidation or liquidation basis of accounting",
                }
                active_blocking_signals.append(sig_data)
                evidence["liquidation"] = True

        has_cessation = bool(candidate_data.get("cessation_of_operations"))
        if has_cessation:
            cess_date = str(candidate_data.get("cessation_date") or "Audited point-in-time")
            is_pit = (cess_date == "Audited point-in-time") or (cess_date[:10] <= norm_cutoff)
            if is_pit:
                sig_data = {
                    "rule_id": RULE_BLOCK_CONFIRMED_CESSATION_OF_OPERATIONS,
                    "category": "CESSATION_OF_OPERATIONS",
                    "filed_at": cess_date,
                    "lifecycle_status": "ACTIVE",
                    "severity_class": "BLOCKING",
                    "description": "Confirmed permanent cessation of operations",
                }
                active_blocking_signals.append(sig_data)
                evidence["cessation_of_operations"] = True

        # -------------------------------------------------------------
        # 4. Going Concern Doubt (DEC-20261026-038)
        # Non-blocking severe warning unless accompanied by terminal bankruptcy/liquidation/cessation!
        # Clean/negated language produces NO_BLOCKING_EVIDENCE_FOUND.
        # -------------------------------------------------------------
        going_concern_status = candidate_data.get("going_concern_status")
        is_clean_opinion = (
            going_concern_status in ("CLEAN_UNMODIFIED_OPINION", "NEGATED_NO_GOING_CONCERN_DOUBT")
            or candidate_data.get("clean_unmodified_opinion") is True
            or candidate_data.get("going_concern_negated") is True
        )
        if is_clean_opinion:
            evidence["auditor_going_concern"] = "CLEAN_UNMODIFIED_OPINION"
        else:
            has_auditor_qualification = (
                going_concern_status == "AUDITOR_GOING_CONCERN_QUALIFICATION"
                or candidate_data.get("auditor_going_concern_qualification") is True
            )
            is_alleviated = (
                going_concern_status == "SUBSTANTIAL_DOUBT_ALLEVIATED_BY_MANAGEMENT_PLAN"
                or candidate_data.get("going_concern_alleviated") is True
            )

            if has_auditor_qualification:
                msg = "DISTRESS_WARNING: Independent auditor report contains going concern explanatory paragraph (PCAOB AS 2415). Non-blocking severe warning under DEC-20261026-038."
                warnings.append(msg)
                evidence["auditor_going_concern"] = "AUDITOR_GOING_CONCERN_QUALIFICATION"
                active_warning_signals.append({
                    "rule_id": RULE_WARN_GOING_CONCERN_DOUBT,
                    "category": "GOING_CONCERN",
                    "filed_at": str(candidate_data.get("audit_report_date") or norm_cutoff),
                    "lifecycle_status": "ACTIVE",
                    "severity_class": "WARNING",
                    "description": msg,
                })
            elif is_alleviated:
                msg = "DISTRESS_WARNING: Substantial doubt was raised in notes but management's plan alleviated doubt prior to cutoff."
                warnings.append(msg)
                evidence["auditor_going_concern"] = "SUBSTANTIAL_DOUBT_ALLEVIATED_BY_MANAGEMENT_PLAN"
                active_warning_signals.append({
                    "rule_id": RULE_WARN_GOING_CONCERN_DOUBT,
                    "category": "GOING_CONCERN",
                    "filed_at": str(candidate_data.get("audit_report_date") or norm_cutoff),
                    "lifecycle_status": "ACTIVE",
                    "severity_class": "WARNING",
                    "description": msg,
                })

        # -------------------------------------------------------------
        # 5. Debt Default (Item 2.04 / DebtDefaultAmount)
        # -------------------------------------------------------------
        has_default = bool(
            candidate_data.get("debt_default")
            or candidate_data.get("sec_8k_item_2_04")
            or (candidate_data.get("default_amount") is not None and candidate_data.get("default_amount", 0) > 0)
        )
        if has_default:
            default_date = str(candidate_data.get("default_date") or "Audited point-in-time")
            is_pit = (default_date == "Audited point-in-time") or (default_date[:10] <= norm_cutoff)
            if is_pit:
                cured_date = candidate_data.get("default_cured_date")
                is_cured = bool(
                    candidate_data.get("debt_default_cured")
                    or (cured_date and str(cured_date)[:10] <= norm_cutoff)
                )
                sig_data = {
                    "rule_id": RULE_WARN_DEBT_DEFAULT_NO_INSOLVENCY,
                    "category": "DEBT_DEFAULT",
                    "filed_at": default_date,
                    "lifecycle_status": "RESOLVED" if is_cured else "ACTIVE",
                    "severity_class": "RESOLVED" if is_cured else "WARNING",
                    "description": f"Debt default cured/waived on {cured_date}" if is_cured else "Form 8-K Item 2.04 or active debt default disclosed without active insolvency",
                }
                if is_cured:
                    resolved_historical_signals.append(sig_data)
                    evidence["debt_default_cured"] = True
                else:
                    active_warning_signals.append(sig_data)
                    warnings.append("DISTRESS_WARNING: Form 8-K Item 2.04 or active debt default disclosed without active insolvency.")
                    evidence["debt_default"] = True

        # -------------------------------------------------------------
        # 6. Covenant Breach
        # -------------------------------------------------------------
        has_covenant_breach = bool(candidate_data.get("covenant_breach") or candidate_data.get("covenant_breach_disclosed"))
        if has_covenant_breach:
            cov_date = str(candidate_data.get("covenant_breach_date") or "Audited point-in-time")
            is_pit = (cov_date == "Audited point-in-time") or (cov_date[:10] <= norm_cutoff)
            if is_pit:
                sig_data = {
                    "rule_id": RULE_WARN_COVENANT_BREACH_NO_INSOLVENCY,
                    "category": "COVENANT_BREACH",
                    "filed_at": cov_date,
                    "lifecycle_status": "ACTIVE",
                    "severity_class": "WARNING",
                    "description": "Financial covenant breach disclosed in periodic filing without active insolvency proceeding",
                }
                active_warning_signals.append(sig_data)
                warnings.append("DISTRESS_WARNING: Financial covenant breach disclosed in periodic filing without active insolvency proceeding.")
                evidence["covenant_breach"] = True

        # -------------------------------------------------------------
        # 7. Form 8-K Item 4.02 Non-Reliance
        # -------------------------------------------------------------
        has_item_402 = bool(candidate_data.get("sec_8k_item_4_02") or candidate_data.get("item_4_02_non_reliance"))
        if has_item_402:
            item_date = str(candidate_data.get("item_4_02_date") or "Audited point-in-time")
            is_pit = (item_date == "Audited point-in-time") or (item_date[:10] <= norm_cutoff)
            if is_pit:
                sig_data = {
                    "rule_id": RULE_WARN_FORM_8K_ITEM_4_02_NON_RELIANCE,
                    "category": "ACCOUNTING_NON_RELIANCE",
                    "filed_at": item_date,
                    "lifecycle_status": "ACTIVE",
                    "severity_class": "WARNING",
                    "description": "Form 8-K Item 4.02 non-reliance on previously issued financial statements",
                }
                active_warning_signals.append(sig_data)
                warnings.append("DISTRESS_WARNING: Form 8-K Item 4.02 non-reliance on previously issued financial statements.")
                evidence["sec_8k_item_4_02"] = True

        # -------------------------------------------------------------
        # 8. Financial Ratio Deficits (Non-terminal)
        # -------------------------------------------------------------
        # Current ratio < 1.0
        current_ratio = candidate_data.get("current_ratio")
        if current_ratio is not None and current_ratio < 1.0:
            msg = f"DISTRESS_WARNING: Working capital deficit (current ratio {current_ratio:.2f} < 1.0)."
            warnings.append(msg)
            evidence["current_ratio_deficit"] = current_ratio
            active_warning_signals.append({
                "rule_id": RULE_WARN_WEAK_LIQUIDITY_OR_COVERAGE,
                "category": "WEAK_COVERAGE_OR_LIQUIDITY",
                "filed_at": norm_cutoff,
                "lifecycle_status": "ACTIVE",
                "severity_class": "WARNING",
                "description": msg,
            })

        # Negative equity (e.g. FICO, HPQ)
        equity = candidate_data.get("stockholders_equity") if candidate_data.get("stockholders_equity") is not None else candidate_data.get("total_equity")
        if equity is not None and equity < 0:
            msg = "DISTRESS_WARNING: Negative book equity detected."
            warnings.append(msg)
            evidence["negative_equity"] = equity
            active_warning_signals.append({
                "rule_id": RULE_WARN_NEGATIVE_STOCKHOLDERS_EQUITY,
                "category": "NEGATIVE_EQUITY",
                "filed_at": norm_cutoff,
                "lifecycle_status": "ACTIVE",
                "severity_class": "WARNING",
                "description": msg,
            })

        # Negative FCF / Operating Cash Flow
        fcf = candidate_data.get("fcf") if candidate_data.get("fcf") is not None else candidate_data.get("free_cash_flow")
        ocf = candidate_data.get("operating_cash_flow")
        if (fcf is not None and fcf < 0) or (ocf is not None and ocf < 0):
            msg = "DISTRESS_WARNING: Negative free cash flow reported."
            warnings.append(msg)
            evidence["negative_fcf"] = fcf if fcf is not None else ocf
            active_warning_signals.append({
                "rule_id": RULE_WARN_NEGATIVE_CASH_FLOW,
                "category": "NEGATIVE_CASH_FLOW",
                "filed_at": norm_cutoff,
                "lifecycle_status": "ACTIVE",
                "severity_class": "WARNING",
                "description": msg,
            })

        # Reduced Interest Coverage (0 < IC < 1.5)
        ic = candidate_data.get("interest_coverage")
        if ic is not None and 0 < ic < 1.5:
            msg = f"DISTRESS_WARNING: Reduced interest coverage ({ic:.2f} < 1.5)."
            warnings.append(msg)
            evidence["reduced_interest_coverage"] = ic
            active_warning_signals.append({
                "rule_id": RULE_WARN_WEAK_LIQUIDITY_OR_COVERAGE,
                "category": "WEAK_COVERAGE_OR_LIQUIDITY",
                "filed_at": norm_cutoff,
                "lifecycle_status": "ACTIVE",
                "severity_class": "WARNING",
                "description": msg,
            })

        # -------------------------------------------------------------
        # 9. Market listing / Ticker Q suffix Disambiguation (DEC-20261026-038)
        # Standard tickers of length <= 4 ending in Q (e.g. NDAQ, IONQ, HPQ, QQQ)
        # MUST NOT trigger has_q_suffix or emit any Q-suffix warning!
        # -------------------------------------------------------------
        has_q_suffix = (len(ticker) == 5 and ticker.endswith("Q")) or bool(candidate_data.get("ticker_has_q_suffix"))
        is_delisted = bool(candidate_data.get("is_delisted") or candidate_data.get("exchange_status") == "DELISTED")

        if has_q_suffix or is_delisted:
            msg = (
                f"DISTRESS_WARNING: Ticker indicates OTC/Delisted trading status (Q suffix: {has_q_suffix}, Delisted: {is_delisted}). "
                "Requires positive SEC filing corroboration before terminal action."
            )
            warnings.append(msg)
            evidence["market_distress_corroboration"] = {"has_q_suffix": has_q_suffix, "is_delisted": is_delisted}
            if has_q_suffix:
                active_warning_signals.append({
                    "rule_id": RULE_SIGNAL_OTC_5CHAR_Q_SUFFIX,
                    "category": "SECURITY_STATUS",
                    "filed_at": norm_cutoff,
                    "lifecycle_status": "ACTIVE",
                    "severity_class": "WARNING",
                    "description": msg,
                })

        # -------------------------------------------------------------
        # 10. Deduplicate and Finalize Signals
        # -------------------------------------------------------------
        def _dedup(signals_list):
            seen = set()
            deduped = []
            for s in signals_list:
                key = (s.get("rule_id") or s.get("rule_triggered"), s.get("filed_at"), s.get("description"))
                if key not in seen:
                    seen.add(key)
                    deduped.append(s)
            return deduped

        active_blocking_signals = _dedup(active_blocking_signals)
        active_warning_signals = _dedup(active_warning_signals)
        resolved_historical_signals = _dedup(resolved_historical_signals)

        warnings = list(dict.fromkeys(warnings))

        # -------------------------------------------------------------
        # 11. Determine Final Gate Status and Lifecycle
        # -------------------------------------------------------------
        if active_blocking_signals:
            primary_sig = active_blocking_signals[0]
            rule = primary_sig.get("rule_triggered") or primary_sig.get("rule_id")

            if rule == RULE_BLOCK_CONFIRMED_LIQUIDATION:
                res_status = "BLOCKED_LIQUIDATION"
                reason = primary_sig.get("description") or "Confirmed plan of complete liquidation or liquidation basis of accounting"
            elif rule == RULE_BLOCK_CONFIRMED_CESSATION_OF_OPERATIONS:
                res_status = "BLOCKED_CESSATION"
                reason = primary_sig.get("description") or "Confirmed permanent cessation of operations"
            else:
                res_status = "BLOCKED_BANKRUPTCY"
                reason = primary_sig.get("description") or "Active bankruptcy or receivership proceeding"

            # Preserve canonical text if explicit candidate flags triggered
            if evidence.get("8k_item_1_03"):
                filing_date_disp = evidence.get("filing_date", "Audited point-in-time")
                reason = f"Form 8-K Item 1.03 (Bankruptcy or Receivership) filed on {filing_date_disp}"
            elif evidence.get("liquidation"):
                reason = "Confirmed plan of complete liquidation or cessation of substantially all operations"

            return DistressGateResult(
                is_blocked=True,
                result_status=res_status,
                blocking_reason=reason,
                warnings=warnings,
                evidence_trail=evidence,
                distress_evidence_coverage=coverage_val,
                distress_gate_result="DISTRESS_BLOCKED",
                distress_lifecycle_status="ACTIVE",
                distress_evidence_ledger=ledger,
                active_blocking_signals=active_blocking_signals,
                active_warning_signals=active_warning_signals,
                resolved_historical_signals=resolved_historical_signals,
            )

        # -------------------------------------------------------------
        # 12. Incomplete Distress Evidence Check (DEC-20261026-038 & FAST-INC-03)
        # When no terminal distress block is active:
        # - Declared UNAVAILABLE triggers BLOCKED_INPUT_FAILED
        # - enforce_complete=True and coverage in (UNAVAILABLE, PARTIAL) triggers BLOCKED_INPUT_FAILED
        # -------------------------------------------------------------
        if declared_coverage == "UNAVAILABLE" or (enforce_complete and coverage_val in ("UNAVAILABLE", "PARTIAL")):
            return DistressGateResult(
                is_blocked=True,
                result_status="BLOCKED_INPUT_FAILED",
                blocking_reason="DISTRESS_EVIDENCE_INCOMPLETE",
                warnings=["DISTRESS_BLOCKED: Mandatory primary SEC distress evidence sources are incomplete or unavailable."],
                evidence_trail={"enforce_complete_distress_evidence": True, "coverage": coverage_val},
                distress_evidence_coverage=coverage_val,
                distress_gate_result="DISTRESS_EVIDENCE_INCOMPLETE",
                distress_lifecycle_status="UNKNOWN",
                distress_evidence_ledger=ledger,
                active_blocking_signals=[],
                active_warning_signals=active_warning_signals,
                resolved_historical_signals=resolved_historical_signals,
            )

        # No active blocking signals
        if active_warning_signals or warnings:
            gate_res = "DISTRESS_WARNING_NON_BLOCKING"
            life_status = "ACTIVE"
        else:
            gate_res = "NO_BLOCKING_EVIDENCE_FOUND"
            life_status = "RESOLVED" if resolved_historical_signals else "UNKNOWN"

        return DistressGateResult(
            is_blocked=False,
            result_status=None,
            blocking_reason=None,
            warnings=warnings,
            evidence_trail=evidence,
            distress_evidence_coverage=coverage_val,
            distress_gate_result=gate_res,
            distress_lifecycle_status=life_status,
            distress_evidence_ledger=ledger,
            active_blocking_signals=[],
            active_warning_signals=active_warning_signals,
            resolved_historical_signals=resolved_historical_signals,
        )
