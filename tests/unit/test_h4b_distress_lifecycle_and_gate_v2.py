# -*- coding: utf-8 -*-
"""Comprehensive Unit Tests for FastDistressGate v2.0.0 and Precedence Integration.

Mandate: DEC-20261026-038 (H4 Governance)
Validates:
1. Terminal Blocking: Active Chapter 11, receivership/Chapter 7, liquidation, cessation of operations.
2. Non-Blocking Warnings: Affirmative & alleviated going concern, covenant breach, active debt default,
   Form 8-K Item 4.02, negative equity (FICO/HPQ), negative cash flow, reduced interest coverage.
3. Clean Opinions: Clean/negated going-concern language emits NO_BLOCKING_EVIDENCE_FOUND with zero warnings.
4. Cured Warnings: Debt default cured before cutoff marks signal RESOLVED without active warning.
5. Q-Suffix Disambiguation: Standard 1-to-4 character tickers ending in Q (NDAQ, IONQ, HPQ, QQQ) never emit
   Q-suffix warnings; 5-character OTC tickers (CMLSQ) emit corroborating warning.
6. Multi-Cutoff Lifecycle Transitions: Real sealed snapshot evaluation of HTZ, CHK, and CMLSQ across
   historical bankruptcy, emergence, and subsequent refiling.
7. Missing Evidence Enforcement: Incomplete distress evidence resolves to BLOCKED_INPUT_FAILED /
   DISTRESS_EVIDENCE_INCOMPLETE when enforce_complete_distress_evidence=True.
8. Precedence Order Integration: Deterministic precedence between FastDistressGate and FastApplicabilityGate
   verifying terminal blocks > out-of-scope > input failed > eligible standard.
"""

import os
import sys
import pytest

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.engine.scoring.fast_distress_gate import FastDistressGate, DistressGateResult
from src.engine.scoring.fast_gate_precedence import FastGatePrecedenceResolver, CombinedGateResolution
from src.engine.contracts.distress_evidence import (
    DistressCoverageEnum,
    DistressGateResultEnum,
    DistressLifecycleStatusEnum,
    DistressEvidenceSignal,
    DistressEvidenceLedger,
)


# =============================================================================
# 1. Terminal Blocking Tests
# =============================================================================

def test_terminal_block_active_chapter_11():
    """Test that active Chapter 11 bankruptcy triggers BLOCKED_BANKRUPTCY."""
    candidate = {
        "cik": "0000886158",
        "ticker": "BBBY",
        "company_name": "BED BATH & BEYOND INC",
        "bankruptcy_filed": True,
        "bankruptcy_filing_date": "2023-04-23",
    }
    res = FastDistressGate.evaluate(candidate, data_cutoff="2023-05-01")
    assert res.is_blocked is True
    assert res.result_status == "BLOCKED_BANKRUPTCY"
    assert res.distress_gate_result == "DISTRESS_BLOCKED"
    assert res.distress_lifecycle_status == "ACTIVE"
    assert len(res.active_blocking_signals) >= 1
    assert any("Chapter 11" in s.get("description", "") or "bankruptcy" in s.get("description", "").lower() for s in res.active_blocking_signals)


def test_terminal_block_receivership_and_chapter_7():
    """Test that court-appointed receivership and Chapter 7 trigger BLOCKED_BANKRUPTCY."""
    cand_receivership = {
        "cik": "0000099991",
        "ticker": "RCVR",
        "company_name": "RECEIVERSHIP ASSETS INC",
        "receivership": True,
        "filing_date": "2024-01-15",
    }
    res_rcv = FastDistressGate.evaluate(cand_receivership, data_cutoff="2024-02-01")
    assert res_rcv.is_blocked is True
    assert res_rcv.result_status == "BLOCKED_BANKRUPTCY"
    assert res_rcv.distress_gate_result == "DISTRESS_BLOCKED"

    cand_ch7 = {
        "cik": "0000099992",
        "ticker": "LIQC",
        "company_name": "CHAPTER SEVEN CORP",
        "chapter_7": True,
        "filing_date": "2024-01-15",
    }
    res_ch7 = FastDistressGate.evaluate(cand_ch7, data_cutoff="2024-02-01")
    assert res_ch7.is_blocked is True
    assert res_ch7.result_status == "BLOCKED_BANKRUPTCY"
    assert res_ch7.distress_gate_result == "DISTRESS_BLOCKED"


def test_terminal_block_confirmed_liquidation():
    """Test that confirmed plan of complete liquidation triggers BLOCKED_LIQUIDATION."""
    candidate = {
        "cik": "0000099993",
        "ticker": "WIND",
        "company_name": "DK-BUTTERFLY LIQUIDATING TRUST",
        "liquidation_plan_confirmed": True,
        "liquidation_date": "2023-09-29",
    }
    res = FastDistressGate.evaluate(candidate, data_cutoff="2023-10-01")
    assert res.is_blocked is True
    assert res.result_status == "BLOCKED_LIQUIDATION"
    assert res.distress_gate_result == "DISTRESS_BLOCKED"
    assert "liquidation" in res.blocking_reason.lower()


def test_terminal_block_cessation_of_operations():
    """Test that permanent cessation of operations triggers BLOCKED_CESSATION."""
    candidate = {
        "cik": "0000099994",
        "ticker": "SHUT",
        "company_name": "CEASED OPERATIONS CORP",
        "cessation_of_operations": True,
        "cessation_date": "2024-03-01",
    }
    res = FastDistressGate.evaluate(candidate, data_cutoff="2024-03-15")
    assert res.is_blocked is True
    assert res.result_status == "BLOCKED_CESSATION"
    assert res.distress_gate_result == "DISTRESS_BLOCKED"
    assert "cessation" in res.blocking_reason.lower()


# =============================================================================
# 2. Non-Blocking Severe Warnings (DEC-20261026-038)
# =============================================================================

def test_going_concern_affirmative_auditor_qualification_is_non_blocking():
    """Mandate DEC-20261026-038: Affirmative PCAOB AS 2415 going concern is a non-blocking warning."""
    candidate = {
        "cik": "0000099995",
        "ticker": "WARN",
        "company_name": "STRUGGLING OPERATING CORP",
        "going_concern_status": "AUDITOR_GOING_CONCERN_QUALIFICATION",
        "audit_report_date": "2024-03-01",
    }
    res = FastDistressGate.evaluate(candidate, data_cutoff="2024-03-15")
    assert res.is_blocked is False
    assert res.result_status is None
    assert res.distress_gate_result == "DISTRESS_WARNING_NON_BLOCKING"
    assert res.distress_lifecycle_status == "ACTIVE"
    assert any("PCAOB AS 2415" in w or "going concern" in w.lower() for w in res.warnings)
    assert len(res.active_warning_signals) == 1
    assert res.active_warning_signals[0]["rule_id"] == "RULE_WARN_GOING_CONCERN_DOUBT"


def test_going_concern_alleviated_by_management_plan_is_non_blocking():
    """Mandate DEC-20261026-038: ASC 205-40 alleviated doubt is a non-blocking warning."""
    candidate = {
        "cik": "0000099996",
        "ticker": "ALVI",
        "company_name": "PLAN ALLEVIATED CORP",
        "going_concern_status": "SUBSTANTIAL_DOUBT_ALLEVIATED_BY_MANAGEMENT_PLAN",
    }
    res = FastDistressGate.evaluate(candidate, data_cutoff="2024-03-15")
    assert res.is_blocked is False
    assert res.result_status is None
    assert res.distress_gate_result == "DISTRESS_WARNING_NON_BLOCKING"
    assert any("alleviated" in w.lower() for w in res.warnings)


def test_going_concern_clean_unmodified_opinion_emits_no_warning():
    """Mandate DEC-20261026-038: Clean/negated going concern produces zero warnings."""
    candidate = {
        "cik": "0000320193",
        "ticker": "AAPL",
        "company_name": "APPLE INC",
        "going_concern_status": "CLEAN_UNMODIFIED_OPINION",
    }
    res = FastDistressGate.evaluate(candidate, data_cutoff="2024-03-15")
    assert res.is_blocked is False
    assert res.result_status is None
    assert res.distress_gate_result == "NO_BLOCKING_EVIDENCE_FOUND"
    assert len(res.warnings) == 0
    assert len(res.active_warning_signals) == 0


def test_covenant_breach_without_insolvency():
    """Test that financial covenant breach is a non-blocking warning."""
    candidate = {
        "cik": "0000099997",
        "ticker": "COVN",
        "company_name": "COVENANT DRIFT CORP",
        "covenant_breach": True,
        "covenant_breach_date": "2024-02-10",
    }
    res = FastDistressGate.evaluate(candidate, data_cutoff="2024-03-01")
    assert res.is_blocked is False
    assert res.result_status is None
    assert res.distress_gate_result == "DISTRESS_WARNING_NON_BLOCKING"
    assert any("covenant breach" in w.lower() for w in res.warnings)
    assert any(s["rule_id"] == "RULE_WARN_COVENANT_BREACH_NO_INSOLVENCY" for s in res.active_warning_signals)


def test_debt_default_active_vs_cured():
    """Test that active debt default emits warning, while cured default marks RESOLVED."""
    # Active default
    cand_active = {
        "cik": "0000099998",
        "ticker": "DFLT",
        "company_name": "DEFAULTED CORP",
        "debt_default": True,
        "default_amount": 25_000_000,
        "default_date": "2024-01-10",
    }
    res_active = FastDistressGate.evaluate(cand_active, data_cutoff="2024-02-01")
    assert res_active.is_blocked is False
    assert res_active.distress_gate_result == "DISTRESS_WARNING_NON_BLOCKING"
    assert len(res_active.active_warning_signals) == 1

    # Cured default on or before cutoff
    cand_cured = {
        "cik": "0000099998",
        "ticker": "DFLT",
        "company_name": "DEFAULTED CORP",
        "debt_default": True,
        "default_amount": 25_000_000,
        "default_date": "2024-01-10",
        "default_cured_date": "2024-01-25",
        "debt_default_cured": True,
    }
    res_cured = FastDistressGate.evaluate(cand_cured, data_cutoff="2024-02-01")
    assert res_cured.is_blocked is False
    assert res_cured.distress_gate_result == "NO_BLOCKING_EVIDENCE_FOUND"
    assert len(res_cured.active_warning_signals) == 0
    assert len(res_cured.resolved_historical_signals) == 1
    assert res_cured.resolved_historical_signals[0]["lifecycle_status"] == "RESOLVED"


def test_form_8k_item_4_02_non_reliance():
    """Test that Form 8-K Item 4.02 non-reliance emits warning."""
    candidate = {
        "cik": "0000099999",
        "ticker": "RSTT",
        "company_name": "RESTATEMENT INC",
        "sec_8k_item_4_02": True,
        "item_4_02_date": "2024-02-15",
    }
    res = FastDistressGate.evaluate(candidate, data_cutoff="2024-03-01")
    assert res.is_blocked is False
    assert res.distress_gate_result == "DISTRESS_WARNING_NON_BLOCKING"
    assert any("4.02" in w for w in res.warnings)


def test_negative_equity_does_not_block():
    """Test that negative stockholders' equity (e.g. FICO, HPQ) does NOT block."""
    candidate = {
        "cik": "0000814547",
        "ticker": "FICO",
        "company_name": "FAIR ISAAC CORP",
        "stockholders_equity": -1_200_000_000.0,
    }
    res = FastDistressGate.evaluate(candidate, data_cutoff="2024-03-01")
    assert res.is_blocked is False
    assert res.result_status is None
    assert res.distress_gate_result == "DISTRESS_WARNING_NON_BLOCKING"
    assert any("Negative book equity" in w for w in res.warnings)


def test_negative_cash_flow_and_weak_coverage_warning():
    """Test that negative cash flow and reduced coverage emit warnings without blocking."""
    candidate = {
        "cik": "0000099900",
        "ticker": "BURN",
        "company_name": "CASH BURN CORP",
        "fcf": -20_000_000.0,
        "interest_coverage": 1.15,
        "current_ratio": 0.90,
    }
    res = FastDistressGate.evaluate(candidate, data_cutoff="2024-03-01")
    assert res.is_blocked is False
    assert res.distress_gate_result == "DISTRESS_WARNING_NON_BLOCKING"
    assert len(res.active_warning_signals) >= 3


# =============================================================================
# 3. Deterministic Q-Suffix Disambiguation
# =============================================================================

@pytest.mark.parametrize("ticker", ["NDAQ", "IONQ", "HPQ", "QQQ"])
def test_short_tickers_ending_in_q_never_emit_distress_warning(ticker):
    """Mandate DEC-20261026-038: Tickers <= 4 characters ending in Q MUST NOT emit Q-suffix warnings."""
    candidate = {
        "ticker": ticker,
        "company_name": f"{ticker} CORP",
    }
    res = FastDistressGate.evaluate(candidate)
    assert res.is_blocked is False
    assert res.distress_gate_result == "NO_BLOCKING_EVIDENCE_FOUND"
    assert len(res.warnings) == 0
    assert len(res.active_warning_signals) == 0
    assert not any("Q suffix" in w for w in res.warnings)


def test_otc_5_character_q_suffix_emits_corroborating_warning():
    """Mandate DEC-20261026-038: 5-character OTC ticker ending in Q emits corroborating warning."""
    candidate = {
        "ticker": "CMLSQ",
        "company_name": "CUMULUS MEDIA INC",
    }
    res = FastDistressGate.evaluate(candidate)
    assert res.is_blocked is False  # Q-suffix by itself requires primary SEC evidence to terminally block
    assert res.distress_gate_result == "DISTRESS_WARNING_NON_BLOCKING"
    assert any("Q suffix: True" in w or "5-character Q suffix" in w for w in res.warnings)
    assert any(s["rule_id"] == "RULE_SIGNAL_OTC_5CHAR_Q_SUFFIX" for s in res.active_warning_signals)


# =============================================================================
# 4. Multi-Cutoff Lifecycle Transitions (Real Sealed Snapshot)
# =============================================================================

@pytest.mark.local_data
def test_htz_multi_cutoff_lifecycle_in_sealed_snapshot():
    """Test Hertz Global (HTZ / 0001657853): Active Chapter 11 at 2020-09-30, emerged at 2026-09-04."""
    cand = {"cik": "0001657853", "ticker": "HTZ", "legal_entity_name": "HERTZ GLOBAL HOLDINGS, INC"}

    # 1. In Chapter 11 at 2020-09-30 ($4.9B LiabilitiesSubjectToCompromise)
    res_2020 = FastDistressGate.evaluate(cand, data_cutoff="2020-09-30")
    assert res_2020.is_blocked is True
    assert res_2020.result_status == "BLOCKED_BANKRUPTCY"
    assert res_2020.distress_gate_result == "DISTRESS_BLOCKED"
    assert res_2020.distress_lifecycle_status == "ACTIVE"

    # 2. Emerged at 2026-09-04 (FreshStartAdjustment reported, LiabilitiesSubjectToCompromise = 0)
    res_2026 = FastDistressGate.evaluate(cand, data_cutoff="2026-09-04")
    assert res_2026.is_blocked is False
    assert res_2026.result_status is None
    # Emergence resolves historical bankruptcy facts
    assert len(res_2026.resolved_historical_signals) >= 1
    assert any(s["lifecycle_status"] == "RESOLVED" for s in res_2026.resolved_historical_signals)


@pytest.mark.local_data
def test_chk_multi_cutoff_lifecycle_in_sealed_snapshot():
    """Test Chesapeake Energy (CHK / 0000895126): Active Chapter 11 at 2020-09-30, emerged at 2026-09-04."""
    cand = {"cik": "0000895126", "ticker": "CHK", "legal_entity_name": "CHESAPEAKE ENERGY CORP"}

    # 1. In Chapter 11 at 2020-09-30 ($8.1B LiabilitiesSubjectToCompromise)
    res_2020 = FastDistressGate.evaluate(cand, data_cutoff="2020-09-30")
    assert res_2020.is_blocked is True
    assert res_2020.result_status == "BLOCKED_BANKRUPTCY"
    assert res_2020.distress_gate_result == "DISTRESS_BLOCKED"

    # 2. Emerged at 2026-09-04
    res_2026 = FastDistressGate.evaluate(cand, data_cutoff="2026-09-04")
    assert res_2026.is_blocked is False
    assert res_2026.result_status is None
    assert len(res_2026.resolved_historical_signals) >= 1


@pytest.mark.local_data
def test_cmlsq_multi_cutoff_lifecycle_in_sealed_snapshot():
    """Test Cumulus Media (CMLSQ / 0001058623): 2026 Chapter 11 refiling is ACTIVE at 2026-09-04."""
    cand = {"cik": "0001058623", "ticker": "CMLSQ", "legal_entity_name": "CUMULUS MEDIA INC"}

    res_2026 = FastDistressGate.evaluate(cand, data_cutoff="2026-09-04")
    assert res_2026.is_blocked is True
    assert res_2026.result_status == "BLOCKED_BANKRUPTCY"
    assert res_2026.distress_gate_result == "DISTRESS_BLOCKED"
    assert res_2026.distress_lifecycle_status == "ACTIVE"


# =============================================================================
# 5. Missing Evidence Enforcement
# =============================================================================

def test_missing_distress_evidence_when_enforced():
    """Test that missing distress evidence resolves to BLOCKED_INPUT_FAILED / DISTRESS_EVIDENCE_INCOMPLETE."""
    candidate = {
        "cik": "0000999999",  # Synthetic CIK not in snapshot
        "ticker": "MISS",
        "company_name": "MISSING EVIDENCE CORP",
    }
    res = FastDistressGate.evaluate(candidate, enforce_complete_distress_evidence=True)
    assert res.is_blocked is True
    assert res.result_status == "BLOCKED_INPUT_FAILED"
    assert res.blocking_reason == "DISTRESS_EVIDENCE_INCOMPLETE"
    assert res.distress_evidence_coverage == "UNAVAILABLE"
    assert res.distress_gate_result == "DISTRESS_EVIDENCE_INCOMPLETE"


def test_explicit_unavailable_coverage_triggers_incomplete_block():
    """Test that candidate declaring distress_evidence_coverage='UNAVAILABLE' triggers input failure."""
    candidate = {
        "ticker": "NOEV",
        "distress_evidence_coverage": "UNAVAILABLE",
    }
    res = FastDistressGate.evaluate(candidate)
    assert res.is_blocked is True
    assert res.result_status == "BLOCKED_INPUT_FAILED"
    assert res.blocking_reason == "DISTRESS_EVIDENCE_INCOMPLETE"
    assert res.distress_evidence_coverage == "UNAVAILABLE"
    assert res.distress_gate_result == "DISTRESS_EVIDENCE_INCOMPLETE"


# =============================================================================
# 6. Precedence Order Integration (FastGatePrecedenceResolver)
# =============================================================================

def test_precedence_in_scope_operating_with_missing_evidence():
    """In-scope operating company with incomplete distress evidence resolves to BLOCKED_INPUT_FAILED."""
    cand = {
        "cik": "0000999999",
        "ticker": "INOP",
        "company_name": "IN SCOPE OPERATING CORP",
        "sic": "7372",
        "distress_evidence_coverage": "UNAVAILABLE",
    }
    res = FastGatePrecedenceResolver.resolve(cand)
    assert res.profile_applicability_status == "ELIGIBLE_FAST_STANDARD"
    assert res.distress_status == "BLOCKED_INPUT_FAILED"
    assert res.final_gate_status == "BLOCKED_INPUT_FAILED"
    assert res.blocking_reason == "DISTRESS_EVIDENCE_INCOMPLETE"
    assert res.is_eligible_for_fast_standard is False
    assert "Incomplete Evidence" in res.final_status_authority


def test_precedence_out_of_scope_bank_with_missing_distress_evidence():
    """Out-of-scope bank remains OUT_OF_SCOPE_COMMERCIAL_BANK even if distress evidence is incomplete."""
    cand = {
        "cik": "0000019617",
        "ticker": "JPM",
        "company_name": "JPMORGAN CHASE & CO",
        "sic": "6021",
        "has_deposits": True,
        "distress_evidence_coverage": "UNAVAILABLE",
    }
    res = FastGatePrecedenceResolver.resolve(cand)
    assert res.profile_applicability_status == "OUT_OF_SCOPE_COMMERCIAL_BANK"
    assert res.distress_status == "BLOCKED_INPUT_FAILED"
    # Bank status has higher priority in PRECEDENCE_ORDER than BLOCKED_INPUT_FAILED
    assert res.final_gate_status == "OUT_OF_SCOPE_COMMERCIAL_BANK"
    assert "FastApplicabilityGate" in res.final_status_authority
    assert "BLOCKED_INPUT_FAILED" in res.secondary_statuses


def test_precedence_out_of_scope_bank_with_active_bankruptcy():
    """Terminal bankruptcy takes absolute precedence over out-of-scope bank."""
    cand = {
        "cik": "0000719739",
        "ticker": "SIVB",
        "company_name": "SVB FINANCIAL GROUP",
        "sic": "6022",
        "sec_8k_item_1_03": True,
        "bankruptcy_filing_date": "2023-03-17",
    }
    res = FastGatePrecedenceResolver.resolve(cand)
    assert res.profile_applicability_status == "OUT_OF_SCOPE_COMMERCIAL_BANK"
    assert res.distress_status == "BLOCKED_BANKRUPTCY"
    assert res.final_gate_status == "BLOCKED_BANKRUPTCY"
    assert "Terminal Insolvency" in res.final_status_authority
    assert "OUT_OF_SCOPE_COMMERCIAL_BANK" in res.secondary_statuses


def test_precedence_operating_company_with_going_concern_remains_eligible():
    """Operating company with going concern warning remains ELIGIBLE_FAST_STANDARD."""
    cand = {
        "cik": "0000099995",
        "ticker": "WARN",
        "company_name": "STRUGGLING OPERATING CORP",
        "sic": "7372",
        "going_concern_status": "AUDITOR_GOING_CONCERN_QUALIFICATION",
    }
    res = FastGatePrecedenceResolver.resolve(cand)
    assert res.profile_applicability_status == "ELIGIBLE_FAST_STANDARD"
    assert res.distress_status is None  # Non-blocking warning does not set distress_status
    assert res.final_gate_status == "ELIGIBLE_FAST_STANDARD"
    assert res.is_eligible_for_fast_standard is True
    assert res.distress_gate_result == "DISTRESS_WARNING_NON_BLOCKING"
    assert any("going concern" in w.lower() for w in res.warnings)
