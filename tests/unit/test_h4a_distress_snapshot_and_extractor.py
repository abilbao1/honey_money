# -*- coding: utf-8 -*-
"""Comprehensive Unit Tests for WP-H4A: Distress Evidence Contracts, SEC Distress Extractor,
and Sealed Content-Addressed Distress Evidence Snapshot (DEC-20261026-038).

Verifies:
1. All 13 mandatory fields on every DistressEvidenceSignal and contract typing.
2. Real SEC primary evidence extraction and accession/date reconciliation across the
   14-company real SEC validation cohort.
3. Negative controls: NDAQ (4-letter Q-ending ticker + post-cutoff filing 2026-10-22 excluded
   at 2026-09-04), IONQ, HPQ, and FICO have zero active terminal blocking signals.
4. Multi-cutoff point-in-time lifecycle: CMLSQ (RESOLVED at 2025-12-31 vs ACTIVE at 2026-09-04);
   HTZ & CHK (ACTIVE at 2020-09-30 vs RESOLVED at 2026-09-04).
5. Content-addressed SHA-256 verification of distress_evidence_snapshot.json, manifest registration,
   physical independence (st_nlink == 1), and full OfflineNetworkGuard compliance.
6. Governed documentary signals integration (8-K Items 1.03, 2.04, 4.02, going-concern, etc.).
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
    DistressEvidenceSignal,
    DistressEvidenceLedger,
)
from src.stage1.distress_extractor import (
    SecDistressEvidenceExtractor,
    RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11,
    RULE_BLOCK_CONFIRMED_LIQUIDATION,
    RULE_BLOCK_FORM_8K_ITEM_1_03_ACTIVE,
    RULE_SIGNAL_OTC_5CHAR_Q_SUFFIX,
    RULE_WARN_DEBT_DEFAULT_NO_INSOLVENCY,
    RULE_WARN_NEGATIVE_STOCKHOLDERS_EQUITY,
    RULE_WARN_GOING_CONCERN_DOUBT,
    RULE_WARN_FORM_8K_ITEM_4_02_NON_RELIANCE,
    RULE_WARN_COVENANT_BREACH_NO_INSOLVENCY,
    RULE_BLOCK_CONFIRMED_CESSATION_OF_OPERATIONS,
)
from src.stage1.snapshot_manager import (
    SnapshotManager,
    OfflineNetworkGuard,
    compute_sha256,
)

VALIDATION_COHORT = [
    {"cik": "0001058623", "ticker": "CMLSQ", "legal_entity_name": "Cumulus Media Inc."},
    {"cik": "0001498710", "ticker": "SAVE", "legal_entity_name": "Spirit Aviation Holdings, Inc."},
    {"cik": "0001657853", "ticker": "HTZ", "legal_entity_name": "HERTZ GLOBAL HOLDINGS, INC"},
    {"cik": "0000895126", "ticker": "CHK", "legal_entity_name": "EXPAND ENERGY Corp"},
    {"cik": "0000886158", "ticker": "BBBY", "legal_entity_name": "20230930-DK-BUTTERFLY-1, INC."},
    {"cik": "0000040730", "ticker": "MTLQQ", "legal_entity_name": "MOTORS LIQUIDATION CO"},
    {"cik": "0000037008", "ticker": "WINTR", "legal_entity_name": "WINTHROP REALTY LIQUIDATING TRUST"},
    {"cik": "0000012239", "ticker": "DOMH", "legal_entity_name": "Dominari Holdings Inc."},
    {"cik": "0000008504", "ticker": "UAVS", "legal_entity_name": "AgEagle Aerial Systems Inc."},
    {"cik": "0000003197", "ticker": "CECO", "legal_entity_name": "CECO ENVIRONMENTAL CORP."},
    {"cik": "0000814547", "ticker": "FICO", "legal_entity_name": "FAIR ISAAC CORP"},
    {"cik": "0000047217", "ticker": "HPQ", "legal_entity_name": "HP INC."},
    {"cik": "0001120193", "ticker": "NDAQ", "legal_entity_name": "Nasdaq, Inc."},
    {"cik": "0001824920", "ticker": "IONQ", "legal_entity_name": "IonQ, Inc."},
]


def test_distress_evidence_signal_and_ledger_contracts():
    """Test 1: DistressEvidenceSignal has all 13 mandatory fields and DistressEvidenceLedger serializes correctly."""
    # 1. Check Enum definitions
    assert set(DistressCoverageEnum) == {"COMPLETE", "PARTIAL", "UNAVAILABLE"}
    assert set(DistressGateResultEnum) == {
        "NO_BLOCKING_EVIDENCE_FOUND",
        "DISTRESS_WARNING_NON_BLOCKING",
        "DISTRESS_BLOCKED",
        "DISTRESS_EVIDENCE_INCOMPLETE",
    }
    assert set(DistressLifecycleStatusEnum) == {"ACTIVE", "RESOLVED", "SUPERSEDED", "UNKNOWN"}

    # 2. Check DistressEvidenceSignal with 13 mandatory fields
    sig = DistressEvidenceSignal(
        cik="0001058623",
        accession="0001058623-26-000042",
        form="10-Q",
        item=None,
        filed_at="2026-08-14",
        report_date="2026-06-30",
        document_hash="a" * 64,
        source_section="XBRL_FACTS",
        source_locator="us-gaap:LiabilitiesSubjectToCompromise",
        extraction_method="XBRL_COMPANYFACTS",
        cutoff_eligibility=True,
        lifecycle_status=DistressLifecycleStatusEnum.ACTIVE,
        rule_triggered=RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11,
        numeric_value=1044026000.0,
        unit="USD",
        severity_class="BLOCKING",
        description="Chapter 11 LiabilitiesSubjectToCompromise",
    )
    sig_dict = sig.model_dump() if hasattr(sig, "model_dump") else sig.dict()
    mandatory_fields = [
        "cik", "accession", "form", "item", "filed_at", "report_date",
        "document_hash", "source_section", "source_locator", "extraction_method",
        "cutoff_eligibility", "lifecycle_status", "rule_triggered"
    ]
    for mf in mandatory_fields:
        assert mf in sig_dict, f"Mandatory field {mf} missing"

    # 3. Check DistressEvidenceLedger serialization and hashing
    ledger = DistressEvidenceLedger(
        cik="0001058623",
        ticker="CMLSQ",
        legal_entity_name="Cumulus Media Inc.",
        data_cutoff="2026-09-04",
        distress_evidence_coverage=DistressCoverageEnum.COMPLETE,
        signals=[sig],
        inspected_sources=["XBRL_COMPANYFACTS"],
    )
    h1 = ledger.compute_sha256()
    assert len(h1) == 64
    ledger.ledger_sha256 = h1

    # Roundtrip to JSON
    json_str = ledger.to_json()
    loaded = DistressEvidenceLedger.from_json(json_str)
    assert loaded.cik == "0001058623"
    assert loaded.ticker == "CMLSQ"
    assert loaded.ledger_sha256 == h1
    assert len(loaded.signals) == 1
    assert loaded.signals[0].rule_triggered == RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11


def test_real_sec_distress_evidence_extraction():
    """Test 2: Real SEC primary evidence extraction and gate verdicts for validation cohort."""
    extractor = SecDistressEvidenceExtractor()
    data_cutoff = "2026-09-04"

    results = {}
    for ent in VALIDATION_COHORT:
        ledger = extractor.extract_distress_ledger(
            cik=ent["cik"],
            ticker=ent["ticker"],
            legal_entity_name=ent["legal_entity_name"],
            data_cutoff=data_cutoff,
        )
        gate_res, reason, warnings = extractor.evaluate_distress_gate(ledger)
        results[ent["ticker"]] = (gate_res, reason, warnings, ledger)

    # 1. SAVE: Active Chapter 11
    save_res, save_reason, _, save_ledger = results["SAVE"]
    assert save_res == DistressGateResultEnum.DISTRESS_BLOCKED
    assert save_reason == "BANKRUPTCY_OR_RECEIVERSHIP"
    assert any(s.source_locator == "us-gaap:LiabilitiesSubjectToCompromise" for s in save_ledger.signals)

    # 2. BBBY: Confirmed Liquidation via DK-BUTTERFLY entity name
    bbby_res, bbby_reason, _, _ = results["BBBY"]
    assert bbby_res == DistressGateResultEnum.DISTRESS_BLOCKED
    assert bbby_reason == "LIQUIDATION"

    # 3. MTLQQ: Confirmed Liquidation via entity name and LiquidationBasisOfAccounting tags
    mtl_res, mtl_reason, _, mtl_ledger = results["MTLQQ"]
    assert mtl_res == DistressGateResultEnum.DISTRESS_BLOCKED
    assert mtl_reason == "LIQUIDATION"
    assert any("LiquidationBasisOfAccounting" in s.source_locator for s in mtl_ledger.signals)

    # 4. WINTR: Confirmed Liquidation via LIQUIDATING TRUST entity name & tags
    wintr_res, wintr_reason, _, _ = results["WINTR"]
    assert wintr_res == DistressGateResultEnum.DISTRESS_BLOCKED
    assert wintr_reason == "LIQUIDATION"

    # 5. Dominari (DOMH), AgEagle (UAVS), CECO: Debt Default Non-Blocking Warnings
    for tick in ["DOMH", "UAVS", "CECO"]:
        res, reason, wrns, ledg = results[tick]
        assert res == DistressGateResultEnum.DISTRESS_WARNING_NON_BLOCKING
        assert reason is None
        assert RULE_WARN_DEBT_DEFAULT_NO_INSOLVENCY in wrns

    # 6. FICO & HPQ: Negative Equity Non-Blocking Warnings
    for tick in ["FICO", "HPQ"]:
        res, reason, wrns, _ = results[tick]
        assert res == DistressGateResultEnum.DISTRESS_WARNING_NON_BLOCKING
        assert reason is None
        assert RULE_WARN_NEGATIVE_STOCKHOLDERS_EQUITY in wrns

    # 7. NDAQ & IONQ: Negative Controls
    for tick in ["NDAQ", "IONQ"]:
        res, reason, wrns, _ = results[tick]
        assert res == DistressGateResultEnum.NO_BLOCKING_EVIDENCE_FOUND
        assert reason is None
        assert wrns == []


def test_negative_controls_ndaq_ionq_hpq_fico():
    """Test 3: Negative controls proving NDAQ, IONQ, HPQ, and FICO have zero active blocking signals."""
    extractor = SecDistressEvidenceExtractor()
    data_cutoff = "2026-09-04"

    # NDAQ has a post-cutoff filing on 2026-10-22 (10-Q accn 0001120193-26-000020)
    ndaq_ledger = extractor.extract_distress_ledger(
        cik="0001120193",
        ticker="NDAQ",
        legal_entity_name="Nasdaq, Inc.",
        data_cutoff=data_cutoff,
    )
    # Check that any post-cutoff facts have cutoff_eligibility == False
    for s in ndaq_ledger.signals:
        if s.filed_at > data_cutoff:
            assert s.cutoff_eligibility is False

    # Check 4-character Q ticker rule: NDAQ, IONQ, HPQ never trigger OTC Q-suffix rule
    for tick, cik, name in [("NDAQ", "0001120193", "Nasdaq, Inc."), ("IONQ", "0001824920", "IonQ, Inc."), ("HPQ", "0000047217", "HP INC.")]:
        ledg = extractor.extract_distress_ledger(cik=cik, ticker=tick, legal_entity_name=name, data_cutoff=data_cutoff)
        q_sigs = [s for s in ledg.signals if s.rule_triggered == RULE_SIGNAL_OTC_5CHAR_Q_SUFFIX]
        assert len(q_sigs) == 0, f"Ticker {tick} unexpectedly triggered OTC Q-suffix signal"

    # Confirm gate evaluation never produces terminal block
    for tick, cik, name in [
        ("NDAQ", "0001120193", "Nasdaq, Inc."),
        ("IONQ", "0001824920", "IonQ, Inc."),
        ("HPQ", "0000047217", "HP INC."),
        ("FICO", "0000814547", "FAIR ISAAC CORP"),
    ]:
        ledg = extractor.extract_distress_ledger(cik=cik, ticker=tick, legal_entity_name=name, data_cutoff=data_cutoff)
        gate_res, blocking_reason, _ = extractor.evaluate_distress_gate(ledg)
        assert gate_res != DistressGateResultEnum.DISTRESS_BLOCKED
        assert blocking_reason is None


def test_multi_cutoff_point_in_time_lifecycle():
    """Test 4: Multi-cutoff lifecycle resolution for CMLSQ, HTZ, and CHK."""
    extractor = SecDistressEvidenceExtractor()

    # --- Case A: CMLSQ ---
    # At 2025-12-31: 2018 bankruptcy was resolved by 2020 fresh start; 2026 bankruptcy is post-cutoff!
    cmlsq_2025 = extractor.extract_distress_ledger(
        cik="0001058623",
        ticker="CMLSQ",
        legal_entity_name="Cumulus Media Inc.",
        data_cutoff="2025-12-31",
    )
    res_2025, blk_2025, _ = extractor.evaluate_distress_gate(cmlsq_2025)
    assert res_2025 != DistressGateResultEnum.DISTRESS_BLOCKED
    assert blk_2025 is None
    # Verify that prior 2018 bankruptcy signals are RESOLVED
    pre_2025_bankruptcies = [
        s for s in cmlsq_2025.signals
        if s.rule_triggered == RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11 and s.cutoff_eligibility
    ]
    assert all(s.lifecycle_status == DistressLifecycleStatusEnum.RESOLVED for s in pre_2025_bankruptcies)

    # At 2026-09-04: new 2026 10-Q filing on 2026-08-14 (accn 0001058623-26-000042) is ACTIVE!
    cmlsq_2026 = extractor.extract_distress_ledger(
        cik="0001058623",
        ticker="CMLSQ",
        legal_entity_name="Cumulus Media Inc.",
        data_cutoff="2026-09-04",
    )
    res_2026, blk_2026, _ = extractor.evaluate_distress_gate(cmlsq_2026)
    assert res_2026 == DistressGateResultEnum.DISTRESS_BLOCKED
    assert blk_2026 == "BANKRUPTCY_OR_RECEIVERSHIP"
    active_sigs = [
        s for s in cmlsq_2026.signals
        if s.rule_triggered == RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11
        and s.cutoff_eligibility
        and s.lifecycle_status == DistressLifecycleStatusEnum.ACTIVE
    ]
    assert len(active_sigs) >= 1
    assert any(s.accession == "0001058623-26-000042" for s in active_sigs)

    # --- Case B: HTZ ---
    # At 2020-09-30: In active Chapter 11 ($4.9B LiabilitiesSubjectToCompromise) -> BLOCKED
    htz_2020 = extractor.extract_distress_ledger(
        cik="0001657853",
        ticker="HTZ",
        legal_entity_name="HERTZ GLOBAL HOLDINGS, INC",
        data_cutoff="2020-09-30",
    )
    res_htz_2020, blk_htz_2020, _ = extractor.evaluate_distress_gate(htz_2020)
    assert res_htz_2020 == DistressGateResultEnum.DISTRESS_BLOCKED

    # At 2026-09-04: Emerged in 2021 (zero compromise liabilities) -> NOT BLOCKED
    htz_2026 = extractor.extract_distress_ledger(
        cik="0001657853",
        ticker="HTZ",
        legal_entity_name="HERTZ GLOBAL HOLDINGS, INC",
        data_cutoff="2026-09-04",
    )
    res_htz_2026, blk_htz_2026, _ = extractor.evaluate_distress_gate(htz_2026)
    assert res_htz_2026 != DistressGateResultEnum.DISTRESS_BLOCKED
    assert blk_htz_2026 is None

    # --- Case C: CHK ---
    # At 2020-09-30: In active Chapter 11 ($8.1B LiabilitiesSubjectToCompromise) -> BLOCKED
    chk_2020 = extractor.extract_distress_ledger(
        cik="0000895126",
        ticker="CHK",
        legal_entity_name="EXPAND ENERGY Corp",
        data_cutoff="2020-09-30",
    )
    res_chk_2020, blk_chk_2020, _ = extractor.evaluate_distress_gate(chk_2020)
    assert res_chk_2020 == DistressGateResultEnum.DISTRESS_BLOCKED

    # At 2026-09-04: Emerged in 2021 (zero compromise liabilities + fresh start) -> NOT BLOCKED
    chk_2026 = extractor.extract_distress_ledger(
        cik="0000895126",
        ticker="CHK",
        legal_entity_name="EXPAND ENERGY Corp",
        data_cutoff="2026-09-04",
    )
    res_chk_2026, blk_chk_2026, _ = extractor.evaluate_distress_gate(chk_2026)
    assert res_chk_2026 != DistressGateResultEnum.DISTRESS_BLOCKED
    assert blk_chk_2026 is None


def test_distress_snapshot_manifest_and_offline_guard():
    """Test 5: Content-addressed SHA-256 verification, st_nlink == 1, and OfflineNetworkGuard."""
    snapshot_path = os.path.join(FEDERALES_DIR, "data", "sec_edgar", "distress_evidence_snapshot.json")
    manifest_path = os.path.join(FEDERALES_DIR, "governance", "h4a_distress_snapshot_manifest.json")

    assert os.path.exists(snapshot_path), f"Distress snapshot missing at {snapshot_path}"
    assert os.path.exists(manifest_path), f"Manifest missing at {manifest_path}"

    # 1. Physical independence
    st = os.stat(snapshot_path)
    assert st.st_nlink == 1, f"Expected st_nlink == 1, got {st.st_nlink}"

    # 2. SHA-256 reconciliation against manifest
    disk_sha256 = compute_sha256(snapshot_path)
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    manifest_sha256 = manifest["distress_snapshot"]["content_sha256"]
    assert disk_sha256 == manifest_sha256, f"SHA-256 mismatch: disk {disk_sha256} != manifest {manifest_sha256}"
    assert manifest["distress_snapshot"]["nlink"] == 1
    assert manifest["distress_snapshot"]["offline_verified"] is True

    # 3. Offline extraction test under OfflineNetworkGuard without companyfacts.zip
    extractor_offline = SecDistressEvidenceExtractor(
        companyfacts_zip_path="/nonexistent/companyfacts.zip",
        distress_snapshot_path=snapshot_path,
    )

    with OfflineNetworkGuard():
        # Should cleanly extract from pre-sealed snapshot without any network or zip access
        ledger_save = extractor_offline.extract_distress_ledger(
            cik="0001498710",
            ticker="SAVE",
            legal_entity_name="Spirit Aviation Holdings, Inc.",
            data_cutoff="2026-09-04",
            forbid_raw_sec_access=True,
        )
        gate_res, blk_reason, _ = SecDistressEvidenceExtractor.evaluate_distress_gate(ledger_save)
        assert gate_res == DistressGateResultEnum.DISTRESS_BLOCKED
        assert blk_reason == "BANKRUPTCY_OR_RECEIVERSHIP"

        ledger_ndaq = extractor_offline.extract_distress_ledger(
            cik="0001120193",
            ticker="NDAQ",
            legal_entity_name="Nasdaq, Inc.",
            data_cutoff="2026-09-04",
            forbid_raw_sec_access=True,
        )
        gate_res_ndaq, blk_ndaq, _ = SecDistressEvidenceExtractor.evaluate_distress_gate(ledger_ndaq)
        assert gate_res_ndaq == DistressGateResultEnum.NO_BLOCKING_EVIDENCE_FOUND
        assert blk_ndaq is None


def test_documentary_signals_integration():
    """Test 6: Governed documentary signals (Form 8-K Items 1.03, 2.04, 4.02, going concern, covenant breach)."""
    extractor = SecDistressEvidenceExtractor()
    test_cik = "0000000001"
    cutoff = "2026-09-23"

    doc_signals = [
        {
            "cik": test_cik,
            "accession": "0000000001-26-000010",
            "form": "8-K",
            "item": "Item 1.03",
            "filed_at": "2026-05-10",
            "description": "Chapter 11 filing in Delaware",
        },
        {
            "cik": test_cik,
            "accession": "0000000001-26-000015",
            "form": "8-K",
            "item": "Item 2.04",
            "filed_at": "2026-04-01",
            "description": "Notice of default under credit agreement",
        },
        {
            "cik": test_cik,
            "accession": "0000000001-26-000020",
            "form": "8-K",
            "item": "Item 4.02",
            "filed_at": "2026-03-15",
            "description": "Non-reliance on prior financials",
        },
        {
            "cik": test_cik,
            "accession": "0000000001-26-000025",
            "form": "10-K",
            "item": "going_concern",
            "filed_at": "2026-03-01",
            "is_alleviated_or_negated": False,
            "description": "Substantial doubt under PCAOB AS 2415",
        },
        {
            "cik": test_cik,
            "accession": "0000000001-26-000030",
            "form": "10-Q",
            "item": "covenant_breach",
            "filed_at": "2026-06-01",
            "description": "Leverage ratio covenant exceeded",
        },
    ]

    ledger = extractor.extract_distress_ledger(
        cik=test_cik,
        ticker="TEST",
        legal_entity_name="Test Company Inc.",
        data_cutoff=cutoff,
        documentary_signals=doc_signals,
    )

    rules_triggered = set(s.rule_triggered for s in ledger.signals)
    assert RULE_BLOCK_FORM_8K_ITEM_1_03_ACTIVE in rules_triggered
    assert RULE_WARN_DEBT_DEFAULT_NO_INSOLVENCY in rules_triggered
    assert RULE_WARN_FORM_8K_ITEM_4_02_NON_RELIANCE in rules_triggered
    assert RULE_WARN_GOING_CONCERN_DOUBT in rules_triggered
    assert RULE_WARN_COVENANT_BREACH_NO_INSOLVENCY in rules_triggered

    gate_res, blk_reason, wrns = extractor.evaluate_distress_gate(ledger)
    assert gate_res == DistressGateResultEnum.DISTRESS_BLOCKED
    assert blk_reason == "BANKRUPTCY_OR_RECEIVERSHIP"
    assert len(wrns) >= 3
