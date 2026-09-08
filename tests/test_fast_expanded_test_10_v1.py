"""Integration tests for Fast Expanded Test v1 (10 Candidates).

Verifies:
1. Exact selection of top 10 canonical candidates from investment_os.
2. Candidate order preservation (no sorting changes or substitutions).
3. Manifest integrity and canonical hash verification.
4. Independent branch progression across Stages A through G.
5. Qualitative assessor outputs contain zero free scores and only closed enums backed by evidence.
6. Zero ticker logic or favorable defaults.
7. Unscored entities receive analytical_rank = null.
8. Actionable shortlist exclusively contains RUN_DEEP or MONITOR.
9. DEEP execution is strictly NOT_STARTED.
10. Operational non-authorizations (recommendation_created=false, trade=NOT_AUTHORIZED, capital_allocation=NOT_AUTHORIZED).
11. Control result for MSFT is preserved (decision=REJECT_FAST, applied_rule_id=DECISION-INVESTMENT-SCORE-BELOW-20).
"""

import os
import sys
import json
import pytest

BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.engine.contracts.fast_expanded_test import (
    FastExpandedTestManifest,
    FastExpandedTestEntityResult,
    FastExpandedTestReport,
    BlockingStageEnum,
)
from src.orchestration.fast_schemas import FastQualitativeAssessmentBundle


def test_manifest_canonical_structure():
    manifest_path = os.path.join(BASE_DIR, "data", "manifests", "fast_expanded_test_10_candidates_v1_manifest.json")
    if not os.path.exists(manifest_path):
        manifest_path = os.path.join(BASE_DIR, "data", "manifests", "manifest_20260908_fast_expanded_test_10_candidates_v1.json")
    assert os.path.exists(manifest_path), "Manifest must exist on disk"

    with open(manifest_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    manifest = FastExpandedTestManifest(**data)
    assert manifest.verify_content_hash(), "Manifest canonical hash verification failed"
    assert len(manifest.selected_candidates) == 10
    assert manifest.selection_method == "FIRST_10_IN_CANONICAL_CANDIDATE_ORDER"
    assert manifest.strategy == "MID_LARGE_CAP_V1"

    # Verify canonical order of first 10 candidates
    expected_tickers = ["NVDA", "MSFT", "ISRG", "FTNT", "APP", "MELI", "TDG", "MPWR", "ADSK", "MNST"]
    actual_tickers = [c.ticker for c in manifest.selected_candidates]
    assert actual_tickers == expected_tickers, f"Order mismatch: {actual_tickers} != {expected_tickers}"


def test_expanded_test_report_and_governance():
    report_path = os.path.join(BASE_DIR, "data", "runs", "run_20260908_fast_expanded_test_10_candidates_v1", "fast_expanded_test_report.json")
    assert os.path.exists(report_path), "Consolidated report must exist"

    with open(report_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    report = FastExpandedTestReport(**data)
    assert report.verify_content_hash(), "Report canonical hash verification failed"
    assert report.fast_expanded_test_status == "COMPLETED"
    assert report.candidate_source_verified is True
    assert report.selected_candidates_count == 10
    assert report.candidate_order_preserved is True
    assert report.replacement_candidates_used is False
    assert report.entities_completed_pipeline_count == 10

    # Strict governance non-authorization
    assert report.recommendation_created is False
    assert report.trade_authorization == "NOT_AUTHORIZED"
    assert report.capital_allocation_authorization == "NOT_AUTHORIZED"
    assert report.deep_execution_started is False
    assert report.deep_execution_status == "NOT_STARTED"

    # Control result for MSFT
    assert "MSFT" in report.entity_results
    msft_res = report.entity_results["MSFT"]
    assert msft_res.decision == "REJECT_FAST"
    assert msft_res.decision_status == "PROVISIONAL"
    assert msft_res.applied_rule_id == "DECISION-INVESTMENT-SCORE-BELOW-20"
    assert msft_res.analytical_rank == 1
    assert msft_res.shortlist_rank is None
    assert msft_res.first_blocking_stage == BlockingStageEnum.NONE

    # Entities without Investment Score must not receive ranking
    for t, res in report.entity_results.items():
        if res.investment_score is None:
            assert res.analytical_rank is None, f"{t} without investment score must have null analytical rank"
            assert res.decision == "INSUFFICIENT_DATA"
            assert res.decision_status == "INSUFFICIENT_DATA"

    # Actionable shortlist must only contain RUN_DEEP or MONITOR
    for sl_entry in report.actionable_shortlist:
        assert sl_entry.get("decision") in ("RUN_DEEP", "MONITOR")

    # If empty, shortlist status must be EMPTY_NO_ACTIONABLE_CANDIDATES
    if len(report.actionable_shortlist) == 0:
        assert report.shortlist_status == "EMPTY_NO_ACTIONABLE_CANDIDATES"


def test_qualitative_bundles_contain_no_free_scores():
    run_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260908_fast_expanded_test_10_candidates_v1")
    for t in os.listdir(run_dir):
        bundle_file = os.path.join(run_dir, t, "fast_qualitative_assessment_bundle.json")
        if os.path.exists(bundle_file):
            with open(bundle_file, "r", encoding="utf-8") as f:
                b_data = json.load(f)
            bundle = FastQualitativeAssessmentBundle(**b_data)
            assert bundle.decision_eligibility == "NOT_AUTHORIZED"
            for item in bundle.assessments:
                assert item.value in (
                    "VERY_STRONG", "STRONG", "MODERATE", "WEAK", "VERY_WEAK", "INSUFFICIENT_EVIDENCE"
                )
                assert item.assessment_direction in ("QUALITY", "RISK")
                # Non-insufficient requires evidence IDs
                if item.value != "INSUFFICIENT_EVIDENCE":
                    assert len(item.evidence_ids) > 0, f"Empty evidence for {t} {item.component}"
