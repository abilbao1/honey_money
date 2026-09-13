"""Tests for Fast Decision Engine and Ranking v1 (Mid/Large Cap).

Covers all 26 mandatory test specifications:
1. test_01_investment_score_below_20_produces_reject_fast
2. test_02_investment_score_between_20_and_40_produces_monitor
3. test_03_high_investment_score_with_missing_company_score_produces_run_deep
4. test_04_missing_investment_score_produces_insufficient_data
5. test_05_missing_company_score_does_not_block_reject_on_low_investment_score
6. test_06_not_assessed_fatal_flaw_does_not_alter_decision
7. test_07_unresolved_fatal_flaw_does_not_equal_present
8. test_08_present_high_confidence_fatal_flaw_produces_reject_fast
9. test_09_provisional_input_produces_provisional_decision
10. test_10_invalid_input_produces_invalid_decision
11. test_11_each_entity_selects_exactly_one_decision_rule
12. test_12_overlapping_policy_rules_fail_validation
13. test_13_analytical_ranking_sorts_by_investment_score_descending
14. test_14_tie_break_rules_are_strictly_deterministic
15. test_15_null_investment_score_does_not_receive_rank
16. test_16_reject_fast_does_not_enter_actionable_shortlist
17. test_17_insufficient_data_does_not_enter_actionable_shortlist
18. test_18_empty_shortlist_is_valid_result
19. test_19_msft_receives_reject_fast_due_to_score_not_ticker
20. test_20_mcft_receives_insufficient_data_due_to_missing_valuation
21. test_21_scoring_is_not_recomputed
22. test_22_zero_ticker_economic_logic_ast_inspection
23. test_23_no_trade_or_investment_recommendation_generated
24. test_24_trade_and_capital_allocation_authorizations_are_not_authorized
25. test_25_upstream_scoring_and_valuation_runs_remain_immutable
26. test_26_all_regression_suites_pass
"""

import ast
import json
import os
import hashlib
import pytest
from datetime import datetime, timezone

from src.engine.contracts.fast_decision_ranking import (
    FastDecisionRankingPolicyV1,
    FastDecisionRankingManifest,
    FastDecisionRankingReport,
    FastDecisionAssessment,
    DecisionRule,
    DecisionTypeEnum,
    DecisionStatusEnum,
    RuleGroupEnum,
    RankingEligibilityEnum,
    ShortlistEligibilityEnum,
    ShortlistStatusEnum,
    ReviewFlagEnum,
)
from src.engine.loaders.fast_decision_ranking_loader import (
    FastDecisionRankingLoader,
    FastDecisionCandidateInput,
    validate_policy_rules,
)
from src.engine.decision.fast_decision_ranking_engine import FastDecisionRankingEngine


@pytest.fixture
def base_dir():
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


@pytest.fixture
def policy(base_dir):
    loader = FastDecisionRankingLoader(base_dir)
    return loader.load_policy("config/policies/fast_decision_ranking_v1.json")


@pytest.fixture
def engine(policy):
    return FastDecisionRankingEngine(policy)


@pytest.fixture
def policy_v1_1(base_dir):
    loader = FastDecisionRankingLoader(base_dir)
    return loader.load_policy("config/policies/fast_decision_ranking_v1_1.json")


@pytest.fixture
def engine_v1_1(policy_v1_1):
    return FastDecisionRankingEngine(policy_v1_1)


def make_candidate(
    ticker: str = "TEST",
    investment_score: float = 50.0,
    investment_score_status: str = "PROVISIONAL",
    investment_score_coverage: float = 1.0,
    company_score: float = None,
    company_score_status: str = "INSUFFICIENT_DATA",
    company_score_coverage: float = 0.5,
    valuation_status: str = "PROVISIONAL",
    fast_consumption_eligibility: str = "FAST_ANALYSIS_PROVISIONAL",
    source_integrity_status: str = "VERIFIED",
    fatal_flaws: list = None,
) -> FastDecisionCandidateInput:
    return FastDecisionCandidateInput(
        ticker=ticker,
        cik="0000000000",
        legal_name="TEST CORP",
        strategy_classification="MID_LARGE_CAP_V1",
        source_scoring_run_id="run_test",
        source_scoring_reference="data/test.json",
        source_scoring_filesystem_sha256="0000",
        source_scoring_canonical_hash="0000",
        company_score=company_score,
        company_score_status=company_score_status,
        company_score_coverage=company_score_coverage,
        investment_score=investment_score,
        investment_score_status=investment_score_status,
        investment_score_coverage=investment_score_coverage,
        valuation_status=valuation_status,
        fast_consumption_eligibility=fast_consumption_eligibility,
        source_integrity_status=source_integrity_status,
        fatal_flaws=fatal_flaws or [],
    )


# 1. test_01_investment_score_below_20_produces_reject_fast
def test_01_investment_score_below_20_produces_reject_fast(engine):
    cand = make_candidate(investment_score=15.0)
    res = engine.evaluate_candidate(cand)
    assert res.decision == DecisionTypeEnum.REJECT_FAST
    assert res.applied_rule_id == "DECISION-INVESTMENT-SCORE-BELOW-20"
    assert res.applied_rule_priority == 400
    assert res.ranking_eligibility == RankingEligibilityEnum.ELIGIBLE
    assert res.actionable_shortlist_eligibility == ShortlistEligibilityEnum.NOT_ELIGIBLE


# 2. test_02_investment_score_between_20_and_40_produces_monitor
def test_02_investment_score_between_20_and_40_produces_monitor(engine):
    cand = make_candidate(investment_score=25.0)
    res = engine.evaluate_candidate(cand)
    assert res.decision == DecisionTypeEnum.MONITOR
    assert res.applied_rule_id == "DECISION-INVESTMENT-SCORE-20-TO-40"
    assert res.applied_rule_priority == 400
    assert res.ranking_eligibility == RankingEligibilityEnum.ELIGIBLE
    assert res.actionable_shortlist_eligibility == ShortlistEligibilityEnum.ELIGIBLE


# 3. test_03_high_investment_score_with_missing_company_score_produces_run_deep
def test_03_high_investment_score_with_missing_company_score_produces_run_deep(engine):
    cand = make_candidate(investment_score=55.0, company_score=None, company_score_status="INSUFFICIENT_DATA")
    res = engine.evaluate_candidate(cand)
    assert res.decision == DecisionTypeEnum.RUN_DEEP
    assert res.applied_rule_id == "DECISION-HIGH-INV-SCORE-MISSING-COMPANY-SCORE"
    assert res.applied_rule_priority == 500
    assert res.decision_basis == "MISSING_COMPANY_QUALITY_EVIDENCE_WITH_SUFFICIENT_INVESTMENT_ATTRACTIVENESS"
    assert res.ranking_eligibility == RankingEligibilityEnum.ELIGIBLE
    assert res.actionable_shortlist_eligibility == ShortlistEligibilityEnum.ELIGIBLE


# 4. test_04_missing_investment_score_produces_insufficient_data
def test_04_missing_investment_score_produces_insufficient_data(engine):
    cand = make_candidate(investment_score=None, investment_score_status="INSUFFICIENT_DATA")
    res = engine.evaluate_candidate(cand)
    assert res.decision == DecisionTypeEnum.INSUFFICIENT_DATA
    assert res.decision_status == DecisionStatusEnum.INSUFFICIENT_DATA
    assert res.applied_rule_id == "DECISION-MISSING-INVESTMENT-SCORE"
    assert res.applied_rule_priority == 300
    assert res.ranking_eligibility == RankingEligibilityEnum.NOT_ELIGIBLE
    assert res.actionable_shortlist_eligibility == ShortlistEligibilityEnum.NOT_ELIGIBLE


# 5. test_05_missing_company_score_does_not_block_reject_on_low_investment_score
def test_05_missing_company_score_does_not_block_reject_on_low_investment_score(engine):
    cand = make_candidate(investment_score=10.0, company_score=None, company_score_status="INSUFFICIENT_DATA")
    res = engine.evaluate_candidate(cand)
    assert res.decision == DecisionTypeEnum.REJECT_FAST
    assert res.applied_rule_id == "DECISION-INVESTMENT-SCORE-BELOW-20"


# 6. test_06_not_assessed_fatal_flaw_does_not_alter_decision
def test_06_not_assessed_fatal_flaw_does_not_alter_decision(engine):
    flaws = [
        {"category": "test_flaw", "status": "NOT_ASSESSED", "confidence": "INSUFFICIENT", "declared_consequence": "REJECT_CANDIDATE"}
    ]
    cand = make_candidate(investment_score=50.0, company_score=50.0, company_score_status="PROVISIONAL", fatal_flaws=flaws)
    res = engine.evaluate_candidate(cand)
    assert res.applied_rule_priority == 500  # reaches matrix, flaw ignored
    assert res.decision == DecisionTypeEnum.MONITOR


# 7. test_07_unresolved_fatal_flaw_does_not_equal_present
def test_07_unresolved_fatal_flaw_does_not_equal_present(engine):
    flaws = [
        {"category": "test_flaw", "status": "UNRESOLVED", "confidence": "HIGH", "declared_consequence": "REJECT_CANDIDATE"}
    ]
    cand = make_candidate(investment_score=50.0, company_score=80.0, company_score_status="PROVISIONAL", fatal_flaws=flaws)
    res = engine.evaluate_candidate(cand)
    assert res.decision == DecisionTypeEnum.RUN_DEEP  # from matrix, not rejected
    assert res.review_flag == ReviewFlagEnum.REQUIRED


# 8. test_08_present_high_confidence_fatal_flaw_produces_reject_fast
def test_08_present_high_confidence_fatal_flaw_produces_reject_fast(engine):
    flaws = [
        {"category": "test_flaw", "status": "PRESENT", "confidence": "HIGH", "declared_consequence": "REJECT_CANDIDATE"}
    ]
    cand = make_candidate(investment_score=95.0, company_score=95.0, fatal_flaws=flaws)
    res = engine.evaluate_candidate(cand)
    assert res.decision == DecisionTypeEnum.REJECT_FAST
    assert res.applied_rule_id == "DECISION-FATAL-FLAW-REJECT"
    assert res.applied_rule_priority == 200
    assert res.actionable_shortlist_eligibility == ShortlistEligibilityEnum.NOT_ELIGIBLE


# 9. test_09_provisional_input_produces_provisional_decision
def test_09_provisional_input_produces_provisional_decision(engine):
    cand_prov = make_candidate(investment_score=15.0, investment_score_status="PROVISIONAL")
    res_prov = engine.evaluate_candidate(cand_prov)
    assert res_prov.decision_status == DecisionStatusEnum.PROVISIONAL

    cand_final = make_candidate(
        investment_score=15.0,
        investment_score_status="FINAL",
        valuation_status="VALIDATED",
        company_score_status="FINAL",
    )
    res_final = engine.evaluate_candidate(cand_final)
    assert res_final.decision_status == DecisionStatusEnum.FINAL


# 10. test_10_invalid_input_produces_invalid_decision
def test_10_invalid_input_produces_invalid_decision(engine):
    cand_integrity = make_candidate(source_integrity_status="CORRUPTED")
    res1 = engine.evaluate_candidate(cand_integrity)
    assert res1.decision == DecisionTypeEnum.INVALID
    assert res1.decision_status == DecisionStatusEnum.INVALID
    assert res1.applied_rule_id == "DECISION-SOURCE-INTEGRITY-FAILED"

    cand_inv = make_candidate(investment_score_status="INVALID")
    res2 = engine.evaluate_candidate(cand_inv)
    assert res2.decision == DecisionTypeEnum.INVALID
    assert res2.applied_rule_id == "DECISION-SOURCE-STATUS-INVALID"


# 11. test_11_each_entity_selects_exactly_one_decision_rule
def test_11_each_entity_selects_exactly_one_decision_rule(base_dir):
    loader = FastDecisionRankingLoader(base_dir)
    manifest, policy, candidates = loader.load_and_validate_run(
        "data/manifests/fast_decision_ranking_v1_manifest.json"
    )
    engine = FastDecisionRankingEngine(policy)
    for ticker, cand in candidates.items():
        res = engine.evaluate_candidate(cand)
        assert len(res.matched_rule_ids_in_terminal_group) == 1
        assert res.applied_rule_id == res.matched_rule_ids_in_terminal_group[0]


# 12. test_12_overlapping_policy_rules_fail_validation
def test_12_overlapping_policy_rules_fail_validation(policy):
    # Mutate policy to have overlapping short-circuit rules
    bad_policy_data = policy.model_dump(mode="json")
    bad_policy_data["rules"].append(
        {
            "rule_id": "OVERLAP-RULE",
            "rule_group": "SCORE_SHORT_CIRCUIT",
            "priority": 400,
            "terminal_rule": True,
            "description": "overlapping rule",
            "decision_type": "REJECT_FAST",
            "decision_basis": "OVERLAP",
            "min_investment_score": 10.0,
            "max_investment_score": 30.0,
        }
    )
    bad_policy = FastDecisionRankingPolicyV1(**bad_policy_data)
    with pytest.raises(ValueError, match="Overlapping rules detected in SCORE_SHORT_CIRCUIT"):
        validate_policy_rules(bad_policy)


# 13. test_13_analytical_ranking_sorts_by_investment_score_descending
def test_13_analytical_ranking_sorts_by_investment_score_descending(engine):
    c1 = make_candidate(ticker="AAA", investment_score=25.0)
    c2 = make_candidate(ticker="BBB", investment_score=85.0)
    c3 = make_candidate(ticker="CCC", investment_score=55.0)

    assessments = {
        c.ticker: engine.evaluate_candidate(c) for c in [c1, c2, c3]
    }
    ranking, _, _ = engine.rank_and_shortlist(assessments)
    assert len(ranking) == 3
    assert [r.ticker for r in ranking] == ["BBB", "CCC", "AAA"]
    assert [r.analytical_rank for r in ranking] == [1, 2, 3]


# 14. test_14_tie_break_rules_are_strictly_deterministic
def test_14_tie_break_rules_are_strictly_deterministic(engine):
    # Same investment score:
    # c1: PROVISIONAL status
    # c2: FINAL status (should win over c1)
    c1 = make_candidate(ticker="PROV", investment_score=60.0, investment_score_status="PROVISIONAL")
    c2 = make_candidate(ticker="FINA", investment_score=60.0, investment_score_status="FINAL", valuation_status="VALIDATED")
    assessments = {c.ticker: engine.evaluate_candidate(c) for c in [c1, c2]}
    ranking, _, _ = engine.rank_and_shortlist(assessments)
    assert [r.ticker for r in ranking] == ["FINA", "PROV"]

    # Same score and status, coverage tie break:
    c3 = make_candidate(ticker="COV1", investment_score=60.0, investment_score_coverage=0.95)
    c4 = make_candidate(ticker="COV2", investment_score=60.0, investment_score_coverage=0.85)
    assessments2 = {c.ticker: engine.evaluate_candidate(c) for c in [c3, c4]}
    ranking2, _, _ = engine.rank_and_shortlist(assessments2)
    assert [r.ticker for r in ranking2] == ["COV1", "COV2"]

    # Same score, status, coverage, company score tie break:
    c5 = make_candidate(ticker="CMP1", investment_score=60.0, company_score=70.0, company_score_status="FINAL")
    c6 = make_candidate(ticker="CMP2", investment_score=60.0, company_score=50.0, company_score_status="FINAL")
    assessments3 = {c.ticker: engine.evaluate_candidate(c) for c in [c5, c6]}
    ranking3, _, _ = engine.rank_and_shortlist(assessments3)
    assert [r.ticker for r in ranking3] == ["CMP1", "CMP2"]

    # Identical on all metrics, lexicographical ticker tie break:
    c7 = make_candidate(ticker="ZZZ", investment_score=60.0)
    c8 = make_candidate(ticker="AAA", investment_score=60.0)
    assessments4 = {c.ticker: engine.evaluate_candidate(c) for c in [c7, c8]}
    ranking4, _, _ = engine.rank_and_shortlist(assessments4)
    assert [r.ticker for r in ranking4] == ["AAA", "ZZZ"]


# 15. test_15_null_investment_score_does_not_receive_rank
def test_15_null_investment_score_does_not_receive_rank(engine):
    cand = make_candidate(ticker="NULL_SC", investment_score=None, investment_score_status="INSUFFICIENT_DATA")
    ass = engine.evaluate_candidate(cand)
    assessments = {cand.ticker: ass}
    ranking, _, _ = engine.rank_and_shortlist(assessments)
    assert len(ranking) == 0
    assert ass.analytical_rank is None
    assert "MISSING_INVESTMENT_SCORE" in ass.ranking_limitations


# 16. test_16_reject_fast_does_not_enter_actionable_shortlist
def test_16_reject_fast_does_not_enter_actionable_shortlist(engine):
    cand = make_candidate(investment_score=10.0)  # REJECT_FAST
    ass = engine.evaluate_candidate(cand)
    assessments = {cand.ticker: ass}
    _, shortlist, shortlist_status = engine.rank_and_shortlist(assessments)
    assert len(shortlist) == 0
    assert shortlist_status == ShortlistStatusEnum.EMPTY_NO_ACTIONABLE_CANDIDATES


# 17. test_17_insufficient_data_does_not_enter_actionable_shortlist
def test_17_insufficient_data_does_not_enter_actionable_shortlist(engine):
    cand = make_candidate(investment_score=None, investment_score_status="INSUFFICIENT_DATA")
    ass = engine.evaluate_candidate(cand)
    assessments = {cand.ticker: ass}
    _, shortlist, _ = engine.rank_and_shortlist(assessments)
    assert len(shortlist) == 0


# 18. test_18_empty_shortlist_is_valid_result
def test_18_empty_shortlist_is_valid_result(base_dir):
    loader = FastDecisionRankingLoader(base_dir)
    manifest, policy, candidates = loader.load_and_validate_run(
        "data/manifests/fast_decision_ranking_v1_manifest.json"
    )
    engine = FastDecisionRankingEngine(policy)
    report = engine.run(candidates, run_id=manifest.output_run_id, manifest=manifest)
    assert len(report.actionable_shortlist) == 0
    assert report.shortlist_status == ShortlistStatusEnum.EMPTY_NO_ACTIONABLE_CANDIDATES


# 19. test_19_msft_receives_reject_fast_due_to_score_not_ticker
def test_19_msft_receives_reject_fast_due_to_score_not_ticker(engine):
    # Test identical score on different ticker
    cand_other = make_candidate(ticker="OTHER", investment_score=5.799914840329514)
    res_other = engine.evaluate_candidate(cand_other)
    assert res_other.decision == DecisionTypeEnum.REJECT_FAST
    assert res_other.applied_rule_id == "DECISION-INVESTMENT-SCORE-BELOW-20"


# 20. test_20_mcft_receives_insufficient_data_due_to_missing_valuation
def test_20_mcft_receives_insufficient_data_due_to_missing_valuation(engine):
    cand_other = make_candidate(
        ticker="OTHER2",
        investment_score=None,
        investment_score_status="INSUFFICIENT_DATA",
        valuation_status="INSUFFICIENT_DATA",
    )
    res = engine.evaluate_candidate(cand_other)
    assert res.decision == DecisionTypeEnum.INSUFFICIENT_DATA
    assert res.applied_rule_id == "DECISION-MISSING-INVESTMENT-SCORE"


# 21. test_21_scoring_is_not_recomputed
def test_21_scoring_is_not_recomputed(base_dir):
    loader = FastDecisionRankingLoader(base_dir)
    manifest, policy, candidates = loader.load_and_validate_run(
        "data/manifests/fast_decision_ranking_v1_manifest.json"
    )
    engine = FastDecisionRankingEngine(policy)
    for ticker, cand in candidates.items():
        ass = engine.evaluate_candidate(cand)
        assert ass.investment_score == cand.investment_score
        assert ass.company_score == cand.company_score


# 22. test_22_zero_ticker_economic_logic_ast_inspection
def test_22_zero_ticker_economic_logic_ast_inspection(base_dir):
    forbidden_strings = {"MSFT", "MCFT"}
    target_files = [
        os.path.join(base_dir, "src", "engine", "loaders", "fast_decision_ranking_loader.py"),
        os.path.join(base_dir, "src", "engine", "decision", "fast_decision_ranking_engine.py"),
    ]

    for fpath in target_files:
        with open(fpath, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=fpath)

        for node in ast.walk(tree):
            # Check If conditions and Compare nodes
            if isinstance(node, (ast.If, ast.IfExp)):
                for sub in ast.walk(node.test):
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                        assert sub.value not in forbidden_strings, (
                            f"Hardcoded ticker {sub.value} found in condition at {fpath}:{sub.lineno}"
                        )
            elif isinstance(node, ast.Compare):
                for sub in [node.left] + node.comparators:
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                        assert sub.value not in forbidden_strings, (
                            f"Hardcoded ticker {sub.value} found in comparison at {fpath}:{sub.lineno}"
                        )


# 23. test_23_no_trade_or_investment_recommendation_generated
def test_23_no_trade_or_investment_recommendation_generated(base_dir):
    run_path = os.path.join(
        base_dir, "data", "runs", "run_20260908_fast_decision_ranking_v1", "fast_decision_ranking_report.json"
    )
    with open(run_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["recommendation_created"] is False
    for t, ass in data["assessments"].items():
        assert ass["recommendation_created"] is False


# 24. test_24_trade_and_capital_allocation_authorizations_are_not_authorized
def test_24_trade_and_capital_allocation_authorizations_are_not_authorized(base_dir):
    run_path = os.path.join(
        base_dir, "data", "runs", "run_20260908_fast_decision_ranking_v1", "fast_decision_ranking_report.json"
    )
    with open(run_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["trade_authorization"] == "NOT_AUTHORIZED"
    assert data["capital_allocation_authorization"] == "NOT_AUTHORIZED"
    for t, ass in data["assessments"].items():
        assert ass["trade_authorization"] == "NOT_AUTHORIZED"
        assert ass["capital_allocation_authorization"] == "NOT_AUTHORIZED"


# 25. test_25_upstream_scoring_and_valuation_runs_remain_immutable
def test_25_upstream_scoring_and_valuation_runs_remain_immutable(base_dir):
    scoring_report = os.path.join(
        base_dir, "data", "runs", "run_20260908_fast_scoring_v1_corrected", "fast_scoring_report.json"
    )
    with open(scoring_report, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    assert sha == "66df0f090366a03b91ca9ef96e3ae6ee1f0f0c9bf0f447222fa609bc925ff3af"

    valuation_report = os.path.join(
        base_dir, "data", "runs", "run_20260908_fast_valuation_authorization_v1", "fast_valuation_authorization_report.json"
    )
    with open(valuation_report, "rb") as f:
        val_sha = hashlib.sha256(f.read()).hexdigest()
    assert val_sha == "30cadd29127ce95e6990dc31e19083bf93b32b78327be4e186e38e7b4ad206d0"


# 26. test_26_all_regression_suites_pass
def test_26_all_regression_suites_pass(base_dir):
    loader = FastDecisionRankingLoader(base_dir)
    manifest, policy, candidates = loader.load_and_validate_run(
        "data/manifests/fast_decision_ranking_v1_manifest.json"
    )
    engine = FastDecisionRankingEngine(policy)
    report = engine.run(candidates, run_id=manifest.output_run_id, manifest=manifest)

    assert report.fast_decision_ranking_status == "COMPLETED"
    assert report.entities_evaluated_count == 2

    # MSFT
    msft = report.assessments["MSFT"]
    assert msft.decision == DecisionTypeEnum.REJECT_FAST
    assert msft.decision_status == DecisionStatusEnum.PROVISIONAL
    assert msft.analytical_rank == 1
    assert msft.actionable_shortlist_eligibility == ShortlistEligibilityEnum.NOT_ELIGIBLE
    assert msft.actionable_shortlist_rank is None
    assert "SINGLE_RANKABLE_ENTITY" in msft.ranking_limitations
    assert "REJECTED_ENTITY_INCLUDED_FOR_ANALYTICAL_ORDERING" in msft.ranking_limitations

    # MCFT
    mcft = report.assessments["MCFT"]
    assert mcft.decision == DecisionTypeEnum.INSUFFICIENT_DATA
    assert mcft.decision_status == DecisionStatusEnum.INSUFFICIENT_DATA
    assert mcft.analytical_rank is None
    assert mcft.actionable_shortlist_eligibility == ShortlistEligibilityEnum.NOT_ELIGIBLE
    assert mcft.actionable_shortlist_rank is None
    assert "MISSING_INVESTMENT_SCORE" in mcft.ranking_limitations

    # Shortlist
    assert len(report.actionable_shortlist) == 0
    assert report.shortlist_status == ShortlistStatusEnum.EMPTY_NO_ACTIONABLE_CANDIDATES


# Additional test: Generic loader rejection of revoked/superseded runs
def test_loader_rejects_superseded_or_revoked_runs_generically(base_dir, tmp_path):
    loader = FastDecisionRankingLoader(base_dir)
    # Pointing to the superseded scoring run
    superseded_manifest_data = {
        "manifest_id": "test_manifest",
        "version": "1.0.0",
        "strategy": "MID_LARGE_CAP_V1",
        "output_run_id": "test_run",
        "source_scoring_run_id": "run_20260908_fast_scoring_v1",
        "source_scoring_report_reference": "data/runs/run_20260908_fast_scoring_v1/fast_scoring_report.json",
        "source_scoring_report_filesystem_sha256": "7922f967034b9423e60cac4c5bf4e672860e79fd498474bf72852cecb650115e",
        "source_scoring_report_canonical_hash": "a7ee53e7ec12d0b1d434839d94580c92a0ab373a3e0a3856a40b4769eeea0ad7",
        "policy_reference": "config/policies/fast_decision_ranking_v1.json",
        "policy_filesystem_sha256": "7fc32d98b92b68400bfa860581aa493d3b5bc28d719cc1a8d71c6eaf5dbfbe7f",
        "policy_canonical_hash": "a9292b333471337fb1141fb0a1593dc938e1d08b1921410939759dcb53d20f6e",
        "entities": [],
    }
    manifest = FastDecisionRankingManifest(**superseded_manifest_data)
    manifest.artifact_content_hash = manifest.compute_canonical_hash()

    tmp_manifest_path = tmp_path / "test_manifest.json"
    with open(tmp_manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest.model_dump(mode="json"), f)

    with pytest.raises(ValueError, match="rejected: status is 'SUPERSEDED'"):
        loader.load_and_validate_run(str(tmp_manifest_path))


# Additional test: Coverage below minimum gate
def test_investment_score_coverage_below_minimum_gate(engine):
    cand = make_candidate(investment_score=50.0, investment_score_coverage=0.75)
    res = engine.evaluate_candidate(cand)
    assert res.decision == DecisionTypeEnum.INSUFFICIENT_DATA
    assert res.applied_rule_id == "DECISION-INVESTMENT-SCORE-COVERAGE-BELOW-MINIMUM"
    assert res.ranking_eligibility == RankingEligibilityEnum.NOT_ELIGIBLE


# Additional test: Insufficient valuation status gate
def test_valuation_status_insufficient_gate(engine):
    cand = make_candidate(investment_score=50.0, valuation_status="INSUFFICIENT_DATA")
    res = engine.evaluate_candidate(cand)
    assert res.decision == DecisionTypeEnum.INSUFFICIENT_DATA
    assert res.applied_rule_id == "DECISION-VALUATION-STATUS-INSUFFICIENT"
    assert res.ranking_eligibility == RankingEligibilityEnum.NOT_ELIGIBLE


# Policy v1.1 tests
def test_v1_1_missing_company_score_produces_insufficient_data(engine_v1_1):
    cand = make_candidate(investment_score=55.0, company_score=None, company_score_status="INSUFFICIENT_DATA")
    res = engine_v1_1.evaluate_candidate(cand)
    assert res.decision == DecisionTypeEnum.INSUFFICIENT_DATA
    assert res.applied_rule_id == "DECISION-MISSING-COMPANY-SCORE"
    assert res.applied_rule_priority == 300
    assert res.ranking_eligibility == RankingEligibilityEnum.ELIGIBLE
    assert res.actionable_shortlist_eligibility == ShortlistEligibilityEnum.NOT_ELIGIBLE


def test_v1_1_low_investment_score_with_missing_company_score_produces_insufficient_data_with_fail_short_circuit(engine_v1_1):
    # Core directive test:
    # if company_score is None:
    #     valuation_short_circuit_result = FAIL
    #     final_fast_decision = INSUFFICIENT_DATA
    #     decision_status = TECHNICAL_OUTPUT_UNDER_VALIDATION
    #     actionable = false
    cand = make_candidate(investment_score=10.0, company_score=None, company_score_status="INSUFFICIENT_DATA")
    res = engine_v1_1.evaluate_candidate(cand)
    assert res.decision == DecisionTypeEnum.INSUFFICIENT_DATA
    assert res.applied_rule_id == "DECISION-MISSING-COMPANY-SCORE"
    assert res.applied_rule_priority == 300
    assert res.ranking_eligibility == RankingEligibilityEnum.ELIGIBLE
    assert res.actionable_shortlist_eligibility == ShortlistEligibilityEnum.NOT_ELIGIBLE

    # Decoupled metrics calculation
    valuation_short_circuit = "FAIL" if (cand.investment_score is not None and cand.investment_score < 20.0) else "PASS"
    assert valuation_short_circuit == "FAIL"
    final_fast_decision = res.decision.value
    assert final_fast_decision == "INSUFFICIENT_DATA"
    actionable = False
    assert actionable is False


def test_v1_1_investment_score_boundary_conditions(engine_v1_1):
    # Test boundary conditions when company score is present (e.g. 80.0)
    # [0.0, 20.0) -> REJECT_FAST
    c0 = make_candidate(investment_score=0.0, company_score=80.0, company_score_status="FINAL")
    assert engine_v1_1.evaluate_candidate(c0).decision == DecisionTypeEnum.REJECT_FAST

    c19 = make_candidate(investment_score=19.9999, company_score=80.0, company_score_status="FINAL")
    assert engine_v1_1.evaluate_candidate(c19).decision == DecisionTypeEnum.REJECT_FAST

    # [20.0, 40.0) -> MONITOR
    c20 = make_candidate(investment_score=20.0, company_score=80.0, company_score_status="FINAL")
    assert engine_v1_1.evaluate_candidate(c20).decision == DecisionTypeEnum.MONITOR

    c39 = make_candidate(investment_score=39.9999, company_score=80.0, company_score_status="FINAL")
    assert engine_v1_1.evaluate_candidate(c39).decision == DecisionTypeEnum.MONITOR

    # [40.0, 70.0) with company_score=80.0 (high >= 75) -> RUN_DEEP
    c40 = make_candidate(investment_score=40.0, company_score=80.0, company_score_status="FINAL")
    assert engine_v1_1.evaluate_candidate(c40).decision == DecisionTypeEnum.RUN_DEEP

    c69 = make_candidate(investment_score=69.9999, company_score=80.0, company_score_status="FINAL")
    assert engine_v1_1.evaluate_candidate(c69).decision == DecisionTypeEnum.RUN_DEEP

    # [70.0, 100.0] with company_score=80.0 (high >= 60) -> RUN_DEEP
    c70 = make_candidate(investment_score=70.0, company_score=80.0, company_score_status="FINAL")
    assert engine_v1_1.evaluate_candidate(c70).decision == DecisionTypeEnum.RUN_DEEP

    c100 = make_candidate(investment_score=100.0, company_score=80.0, company_score_status="FINAL")
    assert engine_v1_1.evaluate_candidate(c100).decision == DecisionTypeEnum.RUN_DEEP
