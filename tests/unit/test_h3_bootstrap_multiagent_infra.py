# -*- coding: utf-8 -*-
"""Unit tests for H3-BOOTSTRAP: H2 Carry-Forward Checks & Multi-Agent Trust Infrastructure (DEC-20261025-037)."""

import os
import json
import pytest
import pandas as pd

from src.stage1.historical_exporter import TAG_PRECEDENCE
from src.stage1.providers.edgar_provider import EdgarProvider
from src.engine.scoring.fast_applicability_gate import FastApplicabilityGate
from src.engine.scoring.preliminary_parquet_adapter import PreliminaryParquetToFastInputAdapter
from src.engine.security_master import SecurityMaster
from scripts.wp_mutex import (
    acquire_for_implementer,
    mark_ready_for_audit,
    acquire_for_auditor,
    record_audit_verdict,
    load_mutex,
    save_mutex,
    get_git_head,
)
from scripts.verify_wp_delivery import (
    CANONICAL_FAST_2_1_1_POLICY_PATH,
    CANONICAL_FAST_2_1_1_POLICY_SHA256,
    STRUCTURAL_FAST_V2_POLICY_PATH,
    STRUCTURAL_FAST_V2_POLICY_SHA256,
    compute_canonical_json_sha256,
    scan_python_ast_invariants,
)

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def test_carry_forward_check_1_biopharma_revenue_resolution():
    """Verifies AMGN, EXEL, and CORT resolve as ELIGIBLE_FAST_STANDARD (COMMERCIAL_STAGE_BIOPHARMA) without company-specific rules."""
    if os.path.exists(SecurityMaster._DEFAULT_SNAPSHOT_PATH):
        SecurityMaster.load_and_validate_snapshot(snapshot_path=SecurityMaster._DEFAULT_SNAPSHOT_PATH)

    parquet_path = os.path.join(FEDERALES_DIR, "outputs", "candidates_enriched_mid-large.parquet")
    df = pd.read_parquet(parquet_path)
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-10-08")

    for ticker in ("AMGN", "EXEL", "CORT"):
        row = df[df["ticker"] == ticker].iloc[0]
        ent_in, meta = adapter.adapt_candidate(row)
        assert ent_in is not None, f"{ticker} should not be blocked: {meta}"
        assert meta["final_gate_status"] == "ELIGIBLE_FAST_STANDARD"
        assert meta["resolved_profile"] == "COMMERCIAL_STAGE_BIOPHARMA"


def test_carry_forward_check_1_applicability_gate_annual_revenue_fallback():
    """Verifies FastApplicabilityGate falls back to revenue_latest_annual when revenue_ttm is None."""
    res = FastApplicabilityGate.evaluate(
        candidate_data={
            "ticker": "TESTBIO",
            "cik": "0000123456",
            "company_name": "TEST BIOPHARMA INC",
            "sic": "2834",
            "revenue_ttm": None,
            "revenue_ttm_status": "ANNUAL_FALLBACK_AVAILABLE",
            "revenue_latest_annual": 450_000_000.0,
            "revenue_latest_annual_status": "VALID_REPORTED",
        }
    )
    assert res.is_eligible is True
    assert res.result_status == "ELIGIBLE_FAST_STANDARD"
    assert res.resolved_profile == "COMMERCIAL_STAGE_BIOPHARMA"
    assert res.evidence_trail["revenue_basis"] == "revenue_latest_annual"


def test_carry_forward_check_2_short_term_investments_no_illiquid_or_double_count():
    """Verifies short_term_investments includes current marketable debt securities and excludes 'otherinvestments'."""
    st_tags_exporter = TAG_PRECEDENCE["short_term_investments"]
    assert "availableforsalesecuritiesdebtsecuritiescurrent" in st_tags_exporter
    assert "otherinvestments" not in st_tags_exporter

    provider = EdgarProvider()
    assert provider.tag_to_concept.get("availableforsalesecuritiesdebtsecuritiescurrent") == "short_term_investments"
    assert provider.tag_to_concept.get("otherinvestments") != "short_term_investments"


def test_carry_forward_check_3_protected_policy_hashes():
    """Verifies canonical policy hash of fast_scoring_v2_1_1.json is 1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5."""
    p211 = os.path.join(FEDERALES_DIR, CANONICAL_FAST_2_1_1_POLICY_PATH)
    assert os.path.exists(p211)
    assert compute_canonical_json_sha256(p211) == CANONICAL_FAST_2_1_1_POLICY_SHA256

    pv2 = os.path.join(FEDERALES_DIR, STRUCTURAL_FAST_V2_POLICY_PATH)
    assert os.path.exists(pv2)
    assert compute_canonical_json_sha256(pv2) == STRUCTURAL_FAST_V2_POLICY_SHA256


def test_ast_scanner_detects_company_specific_rules_and_pa_null(tmp_path):
    """Verifies AST scanner flags company-specific ticker/CIK conditionals and pa.null()."""
    bad_py = tmp_path / "bad_module.py"
    bad_py.write_text(
        "import pyarrow as pa\n"
        "def f(ticker, cik):\n"
        "    if ticker == 'NVDA':\n"
        "        return pa.null()\n"
        "    if cik in ('0001045810', '0000318154'):\n"
        "        return 1\n",
        encoding="utf-8",
    )
    errs = scan_python_ast_invariants(str(bad_py))
    assert any("COMPANY_SPECIFIC_RULE_VIOLATION" in e and "'NVDA'" in e for e in errs)
    assert any("COMPANY_SPECIFIC_RULE_VIOLATION" in e and "'0001045810'" in e for e in errs)
    assert any("PYARROW_NULL_VIOLATION" in e for e in errs)


def test_mutex_lifecycle_rejection_artifact_and_3_attempt_escalation(tmp_path):
    """Verifies mutex mutual exclusion, artifact-based rejections, and escalation after 3 failed attempts."""
    mutex_file = str(tmp_path / "wp_tree_mutex.json")
    repo_dir = str(tmp_path / "repo")
    os.makedirs(os.path.join(repo_dir, "governance", "contracts"), exist_ok=True)
    os.makedirs(os.path.join(repo_dir, "governance", "receipts"), exist_ok=True)
    os.makedirs(os.path.join(repo_dir, "governance", "audits"), exist_ok=True)

    head_sha = get_git_head(FEDERALES_DIR)
    contract_file = os.path.join(repo_dir, "governance", "contracts", "WP-H3TEST.contract.json")
    with open(contract_file, "w", encoding="utf-8") as f:
        json.dump(
            {
                "contract_version": "1.0.0",
                "work_package_id": "WP-H3TEST",
                "hito_id": "H3",
                "title": "Test WP",
                "baseline_commit_sha": head_sha,
            },
            f,
        )

    save_mutex(load_mutex(mutex_file), mutex_file)

    # Monkeypatch git status check by using FEDERALES_DIR for HEAD and clean status simulation
    # Instead of running git status in tmp_path, test state transitions directly with a clean tree helper:
    import scripts.wp_mutex as wp_mutex_mod
    orig_head = wp_mutex_mod.get_git_head
    orig_porcelain = wp_mutex_mod.get_git_status_porcelain
    wp_mutex_mod.get_git_head = lambda r=repo_dir: head_sha
    wp_mutex_mod.get_git_status_porcelain = lambda r=repo_dir: ""
    try:
        # Attempt 1 acquire
        ok, msg, st = acquire_for_implementer("WP-H3TEST", contract_file, 1, mutex_file, repo_dir)
        assert ok is True
        assert st["status"] == "IMPLEMENTING"
        assert st["active_owner"] == "wp_implementer"

        # Cannot acquire implementer while already IMPLEMENTING
        ok2, msg2, _ = acquire_for_implementer("WP-H3TEST", contract_file, 1, mutex_file, repo_dir)
        assert ok2 is False
        assert "MUTEX_BUSY" in msg2

        # Cannot hand off to audit without receipt
        ok_r, msg_r, _ = mark_ready_for_audit("WP-H3TEST", 1, mutex_file, repo_dir)
        assert ok_r is False
        assert "MISSING_RECEIPT" in msg_r

        # Create receipt for attempt 1
        rec1 = os.path.join(repo_dir, "governance", "receipts", "WP-H3TEST.attempt_1.receipt.json")
        with open(rec1, "w", encoding="utf-8") as f:
            json.dump({"work_package_id": "WP-H3TEST", "attempt": 1}, f)

        ok_r, _, st = mark_ready_for_audit("WP-H3TEST", 1, mutex_file, repo_dir)
        assert ok_r is True
        assert st["status"] == "READY_FOR_AUDIT"

        # Acquire auditor for attempt 1
        ok_a, _, st = acquire_for_auditor("WP-H3TEST", 1, mutex_file, repo_dir)
        assert ok_a is True
        assert st["status"] == "AUDITING"
        assert st["active_owner"] == "wp_auditor"

        # Cannot record REJECTED verdict without persisted audit.json
        ok_v, msg_v, _ = record_audit_verdict("WP-H3TEST", 1, "REJECTED", mutex_file, repo_dir)
        assert ok_v is False
        assert "MISSING_AUDIT_ARTIFACT" in msg_v

        # Persist REJECTED audit for attempt 1
        aud1 = os.path.join(repo_dir, "governance", "audits", "WP-H3TEST.attempt_1.audit.json")
        with open(aud1, "w", encoding="utf-8") as f:
            json.dump({"work_package_id": "WP-H3TEST", "attempt": 1, "verdict": "REJECTED"}, f)

        ok_v, _, st = record_audit_verdict("WP-H3TEST", 1, "REJECTED", mutex_file, repo_dir)
        assert ok_v is True
        assert st["status"] == "AWAITING_CORRECTION"

        # Attempt 2 cycle -> REJECTED
        ok, _, _ = acquire_for_implementer("WP-H3TEST", contract_file, 2, mutex_file, repo_dir)
        assert ok is True
        rec2 = os.path.join(repo_dir, "governance", "receipts", "WP-H3TEST.attempt_2.receipt.json")
        with open(rec2, "w", encoding="utf-8") as f:
            json.dump({"work_package_id": "WP-H3TEST", "attempt": 2}, f)
        mark_ready_for_audit("WP-H3TEST", 2, mutex_file, repo_dir)
        acquire_for_auditor("WP-H3TEST", 2, mutex_file, repo_dir)
        aud2 = os.path.join(repo_dir, "governance", "audits", "WP-H3TEST.attempt_2.audit.json")
        with open(aud2, "w", encoding="utf-8") as f:
            json.dump({"work_package_id": "WP-H3TEST", "attempt": 2, "verdict": "REJECTED"}, f)
        ok_v2, _, st = record_audit_verdict("WP-H3TEST", 2, "REJECTED", mutex_file, repo_dir)
        assert ok_v2 is True
        assert st["status"] == "AWAITING_CORRECTION"

        # Attempt 3 cycle -> REJECTED -> ESCALATED_LOCKED
        ok, _, _ = acquire_for_implementer("WP-H3TEST", contract_file, 3, mutex_file, repo_dir)
        assert ok is True
        rec3 = os.path.join(repo_dir, "governance", "receipts", "WP-H3TEST.attempt_3.receipt.json")
        with open(rec3, "w", encoding="utf-8") as f:
            json.dump({"work_package_id": "WP-H3TEST", "attempt": 3}, f)
        mark_ready_for_audit("WP-H3TEST", 3, mutex_file, repo_dir)
        acquire_for_auditor("WP-H3TEST", 3, mutex_file, repo_dir)
        aud3 = os.path.join(repo_dir, "governance", "audits", "WP-H3TEST.attempt_3.audit.json")
        with open(aud3, "w", encoding="utf-8") as f:
            json.dump({"work_package_id": "WP-H3TEST", "attempt": 3, "verdict": "REJECTED"}, f)
        ok_v3, _, st = record_audit_verdict("WP-H3TEST", 3, "REJECTED", mutex_file, repo_dir)
        assert ok_v3 is True
        assert st["status"] == "ESCALATED_LOCKED"
        assert st["active_owner"] == "ARGON_4_0"

        # Attempt 4 is blocked by ESCALATED_LOCKED
        ok4, msg4, _ = acquire_for_implementer("WP-H3TEST", contract_file, 4, mutex_file, repo_dir)
        assert ok4 is False
        assert "MUTEX_ESCALATED_LOCKED" in msg4
    finally:
        wp_mutex_mod.get_git_head = orig_head
        wp_mutex_mod.get_git_status_porcelain = orig_porcelain
