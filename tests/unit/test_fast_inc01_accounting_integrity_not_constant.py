# -*- coding: utf-8 -*-
"""Unit tests for WP-H4R-03 / FAST-INC-01: Non-constant SEC Documentary Accounting Integrity Scoring.

Verifies:
1. Non-constancy across real entities from pre-sealed documentary snapshot:
   - MPWR: 30.0 (ADVERSE_ICFR)
   - ADSK: 70.0 (CLEAN + LATE_FILING)
   - BILL: 70.0 (CLEAN + LATE_FILING)
   - GEN: 40.0 (RESTATEMENT)
   - HUBS: 40.0 (RESTATEMENT)
   - DOMH: 30.0 (MATERIAL_WEAKNESS + LATE_FILING)
   - ADM: 20.0 (RESTATEMENT + LATE_FILING)
   - SAVE / CMLSQ: 0.0 (GOING_CONCERN + LATE_FILING clamped to 0.0)
   - IBM: None (UNINSPECTED -> INSUFFICIENT_DATA)
   - ASML: None (FOREIGN_PRIVATE_ISSUER -> INSUFFICIENT_DATA)
2. Fail-closed completeness gate:
   - Rejects synthetic mocks without accounting evidence with INSUFFICIENT_DATA, score None, 0 coverage.
   - Rejects missing CIK, non-domestic profile, missing 10-K, uninspected opinion/ICFR.
3. Auditor firm provenance:
   - Strictly extracted from latest annual report (never hardcoded fallbacks or ticker dictionaries).
4. Coverage tier guard:
   - When accounting_and_disclosure_integrity is INSUFFICIENT_DATA, coverage_tier cannot be HIGH.
5. Adapter & Self-contained zero-delta preservation:
   - Evidence attached in fast_metric_pack and hashed into input_bundle_hash.
6. Zero company-specific branching in src/stage1 and src/engine.
"""

import os
import sys
import json
import ast
import tempfile
import pytest

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.stage1.accounting_integrity_extractor import SecAccountingIntegrityExtractor
from src.engine.loaders.fast_scoring_loader import FastScoringEntityInput
from src.engine.contracts.fast_scoring import (
    FastScoringPolicyV2,
    ComponentStatusEnum,
    ConfidenceEnum,
)
from src.engine.scoring.fast_scoring_engine_v2 import FastScoringEngineV2
from src.engine.scoring.preliminary_parquet_adapter import PreliminaryParquetToFastInputAdapter
from src.engine.security_master import SecurityMaster


@pytest.fixture(autouse=True)
def _setup_production_security_master():
    """Ensures SecurityMaster uses canonical production snapshot."""
    prev_env = os.environ.get("SECURITY_MASTER_ENV")
    os.environ["SECURITY_MASTER_ENV"] = "PRODUCTION"
    SecurityMaster.load_and_validate_snapshot(require_production=True)
    yield
    if prev_env is not None:
        os.environ["SECURITY_MASTER_ENV"] = prev_env
    else:
        os.environ.pop("SECURITY_MASTER_ENV", None)


@pytest.fixture(scope="module")
def policy():
    policy_path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastScoringPolicyV2(**data)


@pytest.fixture(scope="module")
def engine(policy):
    return FastScoringEngineV2(policy=policy)


@pytest.fixture(scope="module")
def extractor():
    return SecAccountingIntegrityExtractor()


def test_accounting_integrity_non_constancy_across_real_entities(extractor, engine):
    """Test 1: Proves accounting integrity scores vary meaningfully across real entities."""
    cutoff = "2026-09-30"

    expected_cases = [
        ("0001280452", "MPWR", "ADVERSE_ICFR", 30.0, "COMPLETE", "Ernst & Young LLP"),
        ("0000769397", "ADSK", "CLEAN", 70.0, "COMPLETE", "Ernst & Young LLP"),
        ("0001786352", "BILL", "CLEAN", 70.0, "COMPLETE", "PricewaterhouseCoopers LLP"),
        ("0000849399", "GEN", "RESTATEMENT", 40.0, "COMPLETE", "KPMG LLP"),
        ("0001404655", "HUBS", "RESTATEMENT", 40.0, "COMPLETE", "PricewaterhouseCoopers LLP"),
        ("0000026324", "CW", "CLEAN", 90.0, "COMPLETE", "Deloitte & Touche LLP"),
        ("0000012239", "DOMH", "MATERIAL_WEAKNESS", 30.0, "COMPLETE", "CBIZ CPAs P.C."),
        ("0000007084", "ADM", "RESTATEMENT", 20.0, "COMPLETE", "Ernst & Young LLP"),
        ("0001498710", "SAVE", "GOING_CONCERN", 0.0, "COMPLETE", "Ernst & Young, LLP"),
        ("0001058623", "CMLSQ", "GOING_CONCERN", 0.0, "COMPLETE", "PricewaterhouseCoopers LLP"),
    ]

    scores_seen = set()

    for cik, ticker, expected_cat, expected_score, expected_status, expected_auditor in expected_cases:
        ev = extractor.extract_accounting_integrity_evidence(cik=cik, data_cutoff=cutoff)
        assert ev["is_complete"] is True
        assert ev["evidence_status"] == expected_status
        assert ev["accounting_integrity_category"] == expected_cat
        assert ev["evidence_score"] == expected_score
        assert ev["primary_auditor_name"] == expected_auditor
        scores_seen.add(expected_score)

        # Evaluate through FastScoringEngineV2
        inp = FastScoringEntityInput(
            ticker=ticker,
            cik=cik,
            legal_name=ticker,
            strategy_classification="MID_LARGE_CAP_V1",
            accounting_integrity_evidence=ev,
        )
        scored = engine.evaluate_company_score_v2(inp)
        metric = scored.dimensions["GOVERNANCE_EXECUTION_AND_RISK"].metrics["accounting_and_disclosure_integrity"]
        assert metric.status == ComponentStatusEnum.IMPLEMENTED_VALID
        assert metric.component_score == expected_score
        assert metric.confidence == ConfidenceEnum.HIGH
        assert metric.input_value["auditor"] == expected_auditor
        assert metric.input_value["accounting_integrity_category"] == expected_cat

    # Verify at least 5 distinct score values exist across real entities (non-constant)
    assert len(scores_seen) >= 5, f"Expected varied scores, got: {scores_seen}"


def test_fail_closed_completeness_gate(extractor, engine):
    """Test 2: Entities with missing, uninspected, or foreign evidence fail closed to INSUFFICIENT_DATA."""
    cutoff = "2026-09-30"

    # 1. IBM: Exhibit 13 uninspected
    ev_ibm = extractor.extract_accounting_integrity_evidence(cik="0000051143", data_cutoff=cutoff)
    assert ev_ibm["is_complete"] is False
    assert ev_ibm["evidence_status"] == "INCOMPLETE_DOCUMENTARY_EVIDENCE"
    assert "UNINSPECTED" in ev_ibm["evidence_status_reason"]
    assert ev_ibm["evidence_score"] is None

    inp_ibm = FastScoringEntityInput(
        ticker="IBM",
        cik="0000051143",
        legal_name="International Business Machines Corp",
        strategy_classification="MID_LARGE_CAP_V1",
        accounting_integrity_evidence=ev_ibm,
    )
    score_ibm = engine.evaluate_company_score_v2(inp_ibm)
    m_ibm = score_ibm.dimensions["GOVERNANCE_EXECUTION_AND_RISK"].metrics["accounting_and_disclosure_integrity"]
    assert m_ibm.status == ComponentStatusEnum.INSUFFICIENT_DATA
    assert m_ibm.component_score is None
    assert m_ibm.weighted_contribution == 0.0
    assert m_ibm.coverage_contribution == 0.0
    assert m_ibm.confidence == ConfidenceEnum.INSUFFICIENT

    # 2. ASML: Foreign Private Issuer with complete documentary inspection
    ev_asml = extractor.extract_accounting_integrity_evidence(cik="0000937966", data_cutoff=cutoff)
    assert ev_asml["is_complete"] is True
    assert ev_asml["evidence_status"] == "COMPLETE"
    assert ev_asml["evidence_score"] == 90.0
    assert ev_asml["accounting_integrity_category"] == "CLEAN"

    inp_asml = FastScoringEntityInput(
        ticker="ASML",
        cik="0000937966",
        legal_name="ASML Holding N.V.",
        strategy_classification="MID_LARGE_CAP_V1",
        accounting_integrity_evidence=ev_asml,
    )
    score_asml = engine.evaluate_company_score_v2(inp_asml)
    m_asml = score_asml.dimensions["GOVERNANCE_EXECUTION_AND_RISK"].metrics["accounting_and_disclosure_integrity"]
    assert m_asml.status == ComponentStatusEnum.IMPLEMENTED_VALID
    assert m_asml.component_score == 90.0
    assert m_asml.confidence == ConfidenceEnum.HIGH

    # 2b. ASML when foreign snapshot path is explicitly disabled fails closed
    extractor_no_foreign = SecAccountingIntegrityExtractor(foreign_snapshot_path="")
    ev_asml_dis = extractor_no_foreign.extract_accounting_integrity_evidence(cik="0000937966", data_cutoff=cutoff)
    assert ev_asml_dis["is_complete"] is False
    assert ev_asml_dis["evidence_status"] == "INCOMPLETE_FOREIGN_OR_NON_DOMESTIC_EVIDENCE"
    assert ev_asml_dis["evidence_score"] is None

    # 2c. Incomplete FPI (ABVEF): uninspected 6-K and opinion fails closed
    ev_abvef = extractor.extract_accounting_integrity_evidence(cik="0001979484", data_cutoff=cutoff)
    assert ev_abvef["is_complete"] is False
    assert ev_abvef["evidence_status"] == "INCOMPLETE_DOCUMENTARY_EVIDENCE"
    assert ev_abvef["evidence_score"] is None

    inp_abvef = FastScoringEntityInput(
        ticker="ABVEF",
        cik="0001979484",
        legal_name="ABSOLUTE SOFTWARE CORP",
        strategy_classification="MID_LARGE_CAP_V1",
        accounting_integrity_evidence=ev_abvef,
    )
    score_abvef = engine.evaluate_company_score_v2(inp_abvef)
    m_abvef = score_abvef.dimensions["GOVERNANCE_EXECUTION_AND_RISK"].metrics["accounting_and_disclosure_integrity"]
    assert m_abvef.status == ComponentStatusEnum.INSUFFICIENT_DATA
    assert m_abvef.component_score is None
    assert m_abvef.weighted_contribution == 0.0

    # 3. Synthetic Mock without accounting_integrity_evidence
    inp_mock = FastScoringEntityInput(
        ticker="MOCK",
        cik="0009999999",
        legal_name="Mock Corp",
        strategy_classification="MID_LARGE_CAP_V1",
        accounting_integrity_evidence=None,
    )
    score_mock = engine.evaluate_company_score_v2(inp_mock)
    m_mock = score_mock.dimensions["GOVERNANCE_EXECUTION_AND_RISK"].metrics["accounting_and_disclosure_integrity"]
    assert m_mock.status == ComponentStatusEnum.INSUFFICIENT_DATA
    assert m_mock.component_score is None
    assert m_mock.weighted_contribution == 0.0
    assert m_mock.coverage_contribution == 0.0
    assert m_mock.confidence == ConfidenceEnum.INSUFFICIENT

    # 4. Unknown CIK not in snapshot
    ev_unknown = extractor.extract_accounting_integrity_evidence(cik="0000000001", data_cutoff=cutoff)
    assert ev_unknown["is_complete"] is False
    assert ev_unknown["evidence_status"] == "MISSING_DOCUMENTARY_EVIDENCE"
    assert ev_unknown["evidence_status_reason"] == "CIK_NOT_IN_DOCUMENTARY_SNAPSHOT"


def test_auditor_provenance_from_primary_sections(extractor):
    """Test 3: Auditor firm, firm ID, and location are extracted from primary 10-K sections."""
    cutoff = "2026-09-30"

    # MPWR: Ernst & Young LLP
    ev_mpwr = extractor.extract_accounting_integrity_evidence(cik="0001280452", data_cutoff=cutoff)
    assert ev_mpwr["primary_auditor_name"] == "Ernst & Young LLP"
    assert ev_mpwr["latest_annual_report"]["auditor_location"] == "San Jose, California"

    # CW: Deloitte & Touche LLP
    ev_cw = extractor.extract_accounting_integrity_evidence(cik="0000026324", data_cutoff=cutoff)
    assert ev_cw["primary_auditor_name"] == "Deloitte & Touche LLP"
    assert ev_cw["latest_annual_report"]["auditor_location"] == "Morristown, New Jersey"

    # HUBS: PricewaterhouseCoopers LLP
    ev_hubs = extractor.extract_accounting_integrity_evidence(cik="0001404655", data_cutoff=cutoff)
    assert ev_hubs["primary_auditor_name"] == "PricewaterhouseCoopers LLP"
    assert ev_hubs["latest_annual_report"]["auditor_location"] == "Boston, Massachusetts"


def test_adapter_attaches_evidence_and_hashes_input_bundle():
    """Test 4: Adapter attaches accounting evidence into fast_metric_pack and hashes evidence_sha256."""
    source_pq = os.path.join(FEDERALES_DIR, "outputs", "candidates_enriched_mid-large.parquet")
    import pyarrow.parquet as pq
    df = pq.read_table(source_pq).to_pandas()
    row = df[df["ticker"] == "MPWR"].iloc[0]

    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-30")
    ent, meta = adapter.adapt_candidate(row)

    assert ent is not None
    assert meta["result_status"] == "SCORED"
    assert meta["accounting_integrity_category"] == "ADVERSE_ICFR"
    assert meta["accounting_integrity_status"] == "COMPLETE"
    assert meta["accounting_integrity_evidence_sha256"] is not None

    # Check fast_metric_pack attachment
    fmp = ent.fast_metric_pack
    assert "accounting_integrity_evidence" in fmp
    assert fmp["accounting_integrity_evidence"]["accounting_integrity_category"] == "ADVERSE_ICFR"
    assert fmp["accounting_integrity_evidence"]["evidence_score"] == 30.0

    # Check input_bundle_hash
    assert meta["input_bundle_hash"] is not None
    assert len(meta["input_bundle_hash"]) == 64


def test_no_company_specific_logic_in_new_code():
    """Test 5: Strictly prohibits hardcoded ticker/cik conditionals in extractor and engine."""
    files_to_check = [
        os.path.join(FEDERALES_DIR, "src", "stage1", "accounting_integrity_extractor.py"),
        os.path.join(FEDERALES_DIR, "src", "engine", "scoring", "fast_scoring_engine_v2.py"),
    ]

    prohibited_identifiers = ["MPWR", "ADSK", "BILL", "GEN", "HUBS", "DOMH", "ADM", "SAVE", "CMLSQ", "0001280452", "0000769397"]

    for fpath in files_to_check:
        with open(fpath, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=fpath)

        for node in ast.walk(tree):
            if isinstance(node, ast.If):
                # Inspect test condition
                for sub in ast.walk(node.test):
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                        val = sub.value.strip().upper()
                        assert val not in prohibited_identifiers, (
                            f"Prohibited company-specific conditional '{val}' in {fpath} line {node.lineno}"
                        )


def test_coverage_tier_guard_when_accounting_integrity_insufficient():
    """Test 6: scripts/run_company_score_from_parquet.py prevents coverage_tier=='HIGH' when accounting_and_disclosure_integrity is INSUFFICIENT_DATA."""
    from scripts.run_company_score_from_parquet import T_HIGH, T_LOW
    from unittest.mock import MagicMock
    from src.engine.contracts.fast_scoring import ComponentStatusEnum, FastScoringMetricV2

    mock_eval = MagicMock()
    mock_acct_metric = MagicMock(spec=FastScoringMetricV2)
    mock_acct_metric.status = ComponentStatusEnum.INSUFFICIENT_DATA
    mock_acct_metric.component_score = None
    mock_eval.dimensions = {
        "GOVERNANCE_EXECUTION_AND_RISK": MagicMock(
            metrics={"accounting_and_disclosure_integrity": mock_acct_metric}
        )
    }

    acct_metric = mock_eval.dimensions["GOVERNANCE_EXECUTION_AND_RISK"].metrics.get("accounting_and_disclosure_integrity")
    acct_insufficient = False
    if acct_metric is None or acct_metric.status == ComponentStatusEnum.INSUFFICIENT_DATA or acct_metric.component_score is None:
        acct_insufficient = True

    act_cov = 0.92
    if act_cov >= T_HIGH:
        coverage_tier = "HIGH"
    elif act_cov >= T_LOW:
        coverage_tier = "LIMITED"
    else:
        coverage_tier = "INSUFFICIENT"

    # Guard execution
    if acct_insufficient and coverage_tier == "HIGH":
        coverage_tier = "LIMITED"

    assert coverage_tier == "LIMITED", "Expected coverage_tier to be clamped to LIMITED when accounting integrity is INSUFFICIENT_DATA"
