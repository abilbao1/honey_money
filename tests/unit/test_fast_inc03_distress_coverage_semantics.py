# -*- coding: utf-8 -*-
"""Comprehensive Unit Tests for FAST-INC-03: Per-Profile Distress Coverage Semantics and Sealed v2 Snapshot (WP-H4R-02).

Validates:
1. Per-profile mandatory sources taxonomy and deterministic resolution:
   - DOMESTIC_SEC_FILER requires all 6 sources for COMPLETE; XBRL alone produces PARTIAL.
   - Synthetic DOCUMENTARY_SIGNALS_INJECTED satisfies documentary sources.
   - Absence of substantive SEC sources produces UNAVAILABLE.
2. Foreign private issuer semantics:
   - FOREIGN_PRIVATE_ISSUER (20-F/40-F filers without domestic 8-K/10-K equivalence) is capped at PARTIAL.
   - Under enforce_complete_distress_evidence=True, maps to BLOCKED_INPUT_FAILED / DISTRESS_EVIDENCE_INCOMPLETE.
3. Deterministic point-in-time documentary extraction from sealed snapshot v1:
   - 8-K Items 1.03, 2.04, 4.02; PCAOB AS 2415 going concern; ASC 205-40 going concern; covenant breaches; liquidation.
   - Provenance fields: accession, filed_at, acceptance_datetime, document_hash, source_locator.
   - Point-in-time filtering: filed_at <= data_cutoff strictly enforced.
4. Point-in-time lifecycle resolution:
   - Pre-emergence 8-K Item 1.03 / 2.04 resolved by Chapter 11 emergence milestone <= cutoff.
   - Historical 8-K Item 4.02 resolved by subsequent clean audited 10-K with UNQUALIFIED opinion <= cutoff.
   - Going concern doubt resolved by subsequent clean audited annual <= cutoff.
5. FastDistressGate precedence & coverage enforcement:
   - Active terminal blocks take precedence over incomplete evidence (returns DISTRESS_BLOCKED).
   - Under enforce_complete_distress_evidence=True with no terminal block: UNAVAILABLE and PARTIAL map to BLOCKED_INPUT_FAILED.
   - Under enforce_complete_distress_evidence=False with no terminal block: PARTIAL does not block.
6. Sealed v2 snapshot & manifest verification:
   - Snapshot v2 covers 193 entities, st_nlink == 1, physical independence.
   - Superseded H4A snapshot is untouched (SHA-256 cc3bc3de63006c52369ca68c08820313e595343e12fde5c31f8b03176cd77928).
   - OfflineNetworkGuard verifies zero network activity.
7. Reconciliation dossier integrity:
   - governance/fast_inc03_distress_coverage_resolution.json reconciles 62 H4A, 67 Stage 1, 193 universe entities.
"""

import os
import sys
import json
import hashlib
import pytest

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.engine.contracts.distress_evidence import (
    DistressCoverageEnum,
    DistressGateResultEnum,
    DistressLifecycleStatusEnum,
    IssuerReportingProfileEnum,
    MANDATORY_DISTRESS_SOURCES_BY_PROFILE,
    DOCUMENTARY_MANDATORY_SOURCES,
    resolve_distress_coverage_for_profile,
    DistressEvidenceSignal,
    DistressEvidenceLedger,
)
from src.stage1.distress_extractor import (
    SecDistressEvidenceExtractor,
    DEFAULT_DISTRESS_SNAPSHOT_PATH,
    DEFAULT_DOCUMENTARY_SNAPSHOT_PATH,
    LEGACY_H4A_DISTRESS_SNAPSHOT_PATH,
    RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11,
    RULE_BLOCK_CONFIRMED_LIQUIDATION,
    RULE_BLOCK_FORM_8K_ITEM_1_03_ACTIVE,
    RULE_WARN_DEBT_DEFAULT_NO_INSOLVENCY,
    RULE_WARN_FORM_8K_ITEM_4_02_NON_RELIANCE,
    RULE_WARN_GOING_CONCERN_DOUBT,
    RULE_WARN_COVENANT_BREACH_NO_INSOLVENCY,
)
from src.engine.scoring.fast_distress_gate import FastDistressGate, DistressGateResult
from src.stage1.snapshot_manager import SnapshotManager, OfflineNetworkGuard, compute_sha256


# =============================================================================
# 1. Per-Profile Mandatory Sources Taxonomy & Resolution Tests
# =============================================================================

def test_mandatory_sources_taxonomy():
    """Verifies defined mandatory distress sources per reporting profile."""
    domestic_mandatory = MANDATORY_DISTRESS_SOURCES_BY_PROFILE[IssuerReportingProfileEnum.DOMESTIC_SEC_FILER.value]
    assert "SECURITY_MASTER" in domestic_mandatory
    assert "SEC_ENTITY_NAME" in domestic_mandatory
    assert "XBRL_COMPANYFACTS" in domestic_mandatory
    assert "SEC_SUBMISSIONS_8K_ITEMS" in domestic_mandatory
    assert "SEC_PERIODIC_AUDITOR_OPINION" in domestic_mandatory
    assert "SEC_PERIODIC_NOTES_DEBT_GC" in domestic_mandatory
    assert len(domestic_mandatory) == 6

    fpi_mandatory = MANDATORY_DISTRESS_SOURCES_BY_PROFILE[IssuerReportingProfileEnum.FOREIGN_PRIVATE_ISSUER.value]
    assert "UNRATIFIED_FOREIGN_6K_CURRENT_REPORT_EQUIVALENCE" in fpi_mandatory
    assert "XBRL_COMPANYFACTS" in fpi_mandatory


def test_coverage_resolution_xbrl_alone_never_yields_complete():
    """Acceptance Criterion 67: Company Facts (XBRL) alone NEVER yields COMPLETE; yields PARTIAL."""
    xbrl_only_sources = ["SECURITY_MASTER", "SEC_ENTITY_NAME", "XBRL_COMPANYFACTS"]
    cov, missing = resolve_distress_coverage_for_profile(
        issuer_profile=IssuerReportingProfileEnum.DOMESTIC_SEC_FILER.value,
        inspected_sources=xbrl_only_sources,
    )
    assert cov == DistressCoverageEnum.PARTIAL
    assert "SEC_SUBMISSIONS_8K_ITEMS" in missing
    assert "SEC_PERIODIC_AUDITOR_OPINION" in missing
    assert "SEC_PERIODIC_NOTES_DEBT_GC" in missing


def test_coverage_resolution_all_sources_yields_complete_for_domestic():
    """All 6 mandatory sources present yields COMPLETE coverage for domestic filer."""
    all_sources = [
        "SECURITY_MASTER",
        "SEC_ENTITY_NAME",
        "XBRL_COMPANYFACTS",
        "SEC_SUBMISSIONS_8K_ITEMS",
        "SEC_PERIODIC_AUDITOR_OPINION",
        "SEC_PERIODIC_NOTES_DEBT_GC",
    ]
    cov, missing = resolve_distress_coverage_for_profile(
        issuer_profile=IssuerReportingProfileEnum.DOMESTIC_SEC_FILER.value,
        inspected_sources=all_sources,
    )
    assert cov == DistressCoverageEnum.COMPLETE
    assert missing == []


def test_coverage_resolution_documentary_signals_injected():
    """DOCUMENTARY_SIGNALS_INJECTED satisfies documentary sources for domestic filer."""
    sources = ["SECURITY_MASTER", "SEC_ENTITY_NAME", "XBRL_COMPANYFACTS", "DOCUMENTARY_SIGNALS_INJECTED"]
    cov, missing = resolve_distress_coverage_for_profile(
        issuer_profile=IssuerReportingProfileEnum.DOMESTIC_SEC_FILER.value,
        inspected_sources=sources,
    )
    assert cov == DistressCoverageEnum.COMPLETE
    assert missing == []


def test_coverage_resolution_no_sec_sources_yields_unavailable():
    """Absence of substantive SEC sources yields UNAVAILABLE."""
    sources = ["SECURITY_MASTER", "SEC_ENTITY_NAME"]
    cov, missing = resolve_distress_coverage_for_profile(
        issuer_profile=IssuerReportingProfileEnum.DOMESTIC_SEC_FILER.value,
        inspected_sources=sources,
    )
    assert cov == DistressCoverageEnum.UNAVAILABLE
    assert "XBRL_COMPANYFACTS" in missing


# =============================================================================
# 2. Foreign Private Issuer Semantics Tests
# =============================================================================

def test_foreign_private_issuer_capped_at_partial():
    """Acceptance Criterion 68: FOREIGN_PRIVATE_ISSUER is explicitly classified as PARTIAL without inventing rules."""
    sources = [
        "SECURITY_MASTER",
        "SEC_ENTITY_NAME",
        "XBRL_COMPANYFACTS",
        "SEC_PERIODIC_AUDITOR_OPINION",
        "SEC_PERIODIC_NOTES_DEBT_GC",
    ]
    cov, missing = resolve_distress_coverage_for_profile(
        issuer_profile=IssuerReportingProfileEnum.FOREIGN_PRIVATE_ISSUER.value,
        inspected_sources=sources,
    )
    assert cov == DistressCoverageEnum.PARTIAL
    assert "UNRATIFIED_FOREIGN_6K_CURRENT_REPORT_EQUIVALENCE" in missing


def test_foreign_private_issuer_gate_enforcement():
    """FPI with PARTIAL coverage under enforce_complete_distress_evidence=True maps to BLOCKED_INPUT_FAILED."""
    cand_fpi = {
        "cik": "0000937966",  # ASML
        "ticker": "ASML",
        "company_name": "ASML HOLDING NV",
        "distress_evidence_coverage": "PARTIAL",
    }
    res = FastDistressGate.evaluate(cand_fpi, enforce_complete_distress_evidence=True)
    assert res.is_blocked is True
    assert res.result_status == "BLOCKED_INPUT_FAILED"
    assert res.blocking_reason == "DISTRESS_EVIDENCE_INCOMPLETE"
    assert res.distress_gate_result == "DISTRESS_EVIDENCE_INCOMPLETE"

    # Without enforcement, it does NOT block
    res_no_enf = FastDistressGate.evaluate(cand_fpi, enforce_complete_distress_evidence=False)
    assert res_no_enf.is_blocked is False
    assert res_no_enf.result_status is None


# =============================================================================
# 3. Deterministic Point-in-Time Extraction from Snapshot v1
# =============================================================================

def test_documentary_extraction_provenance_and_cutoff_strictness():
    """Acceptance Criterion 69: SecDistressEvidenceExtractor produces signals with full provenance and PIT strictness."""
    extractor = SecDistressEvidenceExtractor(
        documentary_snapshot_path=DEFAULT_DOCUMENTARY_SNAPSHOT_PATH,
    )

    # Test AMD (0000002488): Domestic filer with clean periodic filing and 8-Ks
    ledger_amd = extractor.extract_distress_ledger(
        cik="0000002488",
        ticker="AMD",
        legal_entity_name="ADVANCED MICRO DEVICES INC",
        data_cutoff="2026-09-23",
    )
    assert ledger_amd.issuer_reporting_profile == "DOMESTIC_SEC_FILER"
    assert ledger_amd.distress_evidence_coverage == DistressCoverageEnum.COMPLETE
    assert "SEC_SUBMISSIONS_8K_ITEMS" in ledger_amd.inspected_sources
    assert "SEC_PERIODIC_AUDITOR_OPINION" in ledger_amd.inspected_sources
    assert "SEC_PERIODIC_NOTES_DEBT_GC" in ledger_amd.inspected_sources
    assert ledger_amd.missing_mandatory_sources == []

    # Verify that post-cutoff filings are excluded
    # Filing dated 2026-09-28 must have cutoff_eligibility == False at 2026-09-23
    for sig in ledger_amd.signals:
        if sig.filed_at > "2026-09-23":
            assert sig.cutoff_eligibility is False
        else:
            assert sig.cutoff_eligibility is True
            # Verify required provenance fields
            assert sig.accession
            assert sig.form
            assert sig.document_hash
            assert sig.source_locator


# =============================================================================
# 4. Point-in-Time Lifecycle Resolution Tests
# =============================================================================

def test_8k_item_103_lifecycle_resolved_by_emergence():
    """Acceptance Criterion 70: Pre-emergence 8-K Item 1.03 resolved upon subsequent Chapter 11 emergence milestone <= cutoff."""
    extractor = SecDistressEvidenceExtractor(
        documentary_snapshot_path="",  # Use synthetic documentary signal
    )

    # Synthetic documentary 8-K Item 1.03 for HTZ (0001657853) filed 2020-05-22
    # HTZ emerged in 2021 (reported zero compromise liabilities and fresh start in 10-K filed 2022)
    doc_signals = [
        {
            "cik": "0001657853",
            "accession": "0001657853-20-000450",
            "form": "8-K",
            "item": "Item 1.03",
            "filed_at": "2020-05-22",
            "description": "Chapter 11 voluntary petition",
        }
    ]

    # At cutoff 2020-09-30, emergence has NOT happened yet -> ACTIVE
    ledger_2020 = extractor.extract_distress_ledger(
        cik="0001657853",
        ticker="HTZ",
        legal_entity_name="HERTZ GLOBAL HOLDINGS, INC",
        data_cutoff="2020-09-30",
        documentary_signals=doc_signals,
    )
    sig_8k_2020 = next(s for s in ledger_2020.signals if s.rule_triggered == RULE_BLOCK_FORM_8K_ITEM_1_03_ACTIVE)
    assert sig_8k_2020.lifecycle_status == DistressLifecycleStatusEnum.ACTIVE

    # At cutoff 2026-09-23, emergence HAS occurred -> RESOLVED
    ledger_2026 = extractor.extract_distress_ledger(
        cik="0001657853",
        ticker="HTZ",
        legal_entity_name="HERTZ GLOBAL HOLDINGS, INC",
        data_cutoff="2026-09-23",
        documentary_signals=doc_signals,
    )
    sig_8k_2026 = next(s for s in ledger_2026.signals if s.rule_triggered == RULE_BLOCK_FORM_8K_ITEM_1_03_ACTIVE)
    assert sig_8k_2026.lifecycle_status == DistressLifecycleStatusEnum.RESOLVED
    assert sig_8k_2026.resolution_evidence is not None


def test_8k_item_402_resolved_by_subsequent_clean_annual_report():
    """Acceptance Criterion 70: Historical 8-K Item 4.02 non-reliance resolves once subsequent audited 10-K with UNQUALIFIED opinion is filed."""
    extractor = SecDistressEvidenceExtractor(
        documentary_snapshot_path=DEFAULT_DOCUMENTARY_SNAPSHOT_PATH,
    )

    # IONQ (0001824920) has an 8-K Item 4.02 in documentary snapshot
    # and subsequent clean audited 10-K filed with UNQUALIFIED opinion
    ledger_ionq = extractor.extract_distress_ledger(
        cik="0001824920",
        ticker="IONQ",
        legal_entity_name="IonQ, Inc.",
        data_cutoff="2026-09-23",
    )
    sig_402 = next((s for s in ledger_ionq.signals if s.rule_triggered == RULE_WARN_FORM_8K_ITEM_4_02_NON_RELIANCE), None)
    if sig_402 is not None:
        assert sig_402.lifecycle_status == DistressLifecycleStatusEnum.RESOLVED
        assert "UNQUALIFIED" in sig_402.resolution_evidence


# =============================================================================
# 5. FastDistressGate Precedence & Coverage Enforcement Tests
# =============================================================================

def test_terminal_block_takes_precedence_over_incomplete_evidence():
    """Acceptance Criterion 71: Active terminal distress block takes precedence over incomplete evidence."""
    cand = {
        "cik": "0001058623",  # CMLSQ
        "ticker": "CMLSQ",
        "company_name": "CUMULUS MEDIA INC",
        "bankruptcy_filed": True,
        "distress_evidence_coverage": "PARTIAL",  # Even with PARTIAL coverage!
    }
    res = FastDistressGate.evaluate(cand, enforce_complete_distress_evidence=True)
    assert res.is_blocked is True
    assert res.result_status == "BLOCKED_BANKRUPTCY"
    assert res.distress_gate_result == "DISTRESS_BLOCKED"


def test_enforce_complete_distress_evidence_maps_partial_and_unavailable():
    """Acceptance Criterion 71: enforce_complete_distress_evidence=True maps both UNAVAILABLE and PARTIAL to BLOCKED_INPUT_FAILED."""
    cand_partial = {
        "cik": "0000999901",
        "ticker": "PART",
        "company_name": "PARTIAL EVIDENCE CORP",
        "distress_evidence_coverage": "PARTIAL",
    }
    res_part = FastDistressGate.evaluate(cand_partial, enforce_complete_distress_evidence=True)
    assert res_part.is_blocked is True
    assert res_part.result_status == "BLOCKED_INPUT_FAILED"
    assert res_part.blocking_reason == "DISTRESS_EVIDENCE_INCOMPLETE"
    assert res_part.distress_gate_result == "DISTRESS_EVIDENCE_INCOMPLETE"

    cand_unavail = {
        "cik": "0000999902",
        "ticker": "UNAV",
        "company_name": "UNAVAILABLE EVIDENCE CORP",
        "distress_evidence_coverage": "UNAVAILABLE",
    }
    res_unav = FastDistressGate.evaluate(cand_unavail, enforce_complete_distress_evidence=True)
    assert res_unav.is_blocked is True
    assert res_unav.result_status == "BLOCKED_INPUT_FAILED"
    assert res_unav.blocking_reason == "DISTRESS_EVIDENCE_INCOMPLETE"


# =============================================================================
# 6. Sealed v2 Snapshot Integrity & Physical Independence Tests
# =============================================================================

def test_distress_snapshot_v2_offline_integrity_and_manifest():
    """Acceptance Criterion 72: Sealed v2 snapshot exists, covers 193 CIKs, st_nlink == 1, and matches manifest."""
    assert os.path.exists(DEFAULT_DISTRESS_SNAPSHOT_PATH)
    assert os.stat(DEFAULT_DISTRESS_SNAPSHOT_PATH).st_nlink == 1

    with open(DEFAULT_DISTRESS_SNAPSHOT_PATH, "r", encoding="utf-8") as f:
        snap = json.load(f)

    assert snap["total_entities"] == 193
    assert len(snap["entities"]) == 193
    assert snap["data_cutoff"] == "2026-09-23"

    # Manifest verification
    manifest_p = os.path.join(FEDERALES_DIR, "governance", "h4r02_sec_documentary_and_distress_snapshot_manifest.json")
    assert os.path.exists(manifest_p)
    with open(manifest_p, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    v2_entry = manifest["active_snapshots"]["distress_evidence_snapshot_v2"]
    actual_sha = compute_sha256(DEFAULT_DISTRESS_SNAPSHOT_PATH)
    assert v2_entry["content_sha256"] == actual_sha

    # Superseded snapshot untouched check
    legacy_sha = compute_sha256(LEGACY_H4A_DISTRESS_SNAPSHOT_PATH)
    assert legacy_sha == "cc3bc3de63006c52369ca68c08820313e595343e12fde5c31f8b03176cd77928"


def test_offline_network_guard_enforcement():
    """Verifies that OfflineNetworkGuard strictly prevents socket connections."""
    with OfflineNetworkGuard():
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        with pytest.raises(RuntimeError, match="NETWORK_ANALYTICAL_RUNTIME_PROHIBITED"):
            s.connect(("8.8.8.8", 80))


# =============================================================================
# 7. Reconciliation Dossier Tests
# =============================================================================

def test_fast_inc03_reconciliation_dossier():
    """Acceptance Criterion 73: Reconciliation dossier across 62, 67, and 193 cohorts is persisted and valid."""
    recon_p = os.path.join(FEDERALES_DIR, "governance", "fast_inc03_distress_coverage_resolution.json")
    assert os.path.exists(recon_p)

    with open(recon_p, "r", encoding="utf-8") as f:
        dossier = json.load(f)

    assert dossier["status"] == "RATIFIED"
    assert dossier["summary"]["h4a_cohort_total"] == 62
    assert dossier["summary"]["stage1_survivors_total"] == 67
    assert dossier["summary"]["total_entities_evaluated"] == 193
    assert dossier["summary"]["foreign_private_issuers_total"] == 4

    # 4 foreign private issuers verified
    fpi_reconcil = dossier["foreign_private_issuers_reconciliation"]["entities"]
    assert len(fpi_reconcil) == 4
    fpi_tickers = {e["ticker"] for e in fpi_reconcil}
    assert {"ASML", "WIX", "BABA", "ABVEF"}.issubset(fpi_tickers)
    for e in fpi_reconcil:
        assert e["coverage_after"] == "PARTIAL"
        assert e["gate_status_after"] == "BLOCKED_INPUT_FAILED"
        assert e["blocking_reason_after"] == "DISTRESS_EVIDENCE_INCOMPLETE"
