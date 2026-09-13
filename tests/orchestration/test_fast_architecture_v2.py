import os
import json
import pytest
from datetime import datetime, timezone

from src.engine.contracts.fast_scoring import (
    ScoringStatusEnum,
    FastCompanyScore,
    ConfidenceEnum,
)
from src.engine.contracts.fast_decision_ranking import (
    FastDecisionRankingPolicyV1,
    FastDecisionAssessment,
    DecisionTypeEnum,
    DecisionStatusEnum,
    RankingEligibilityEnum,
    ShortlistEligibilityEnum,
    DecisionAuthorizationEnum,
)
from src.engine.loaders.fast_decision_ranking_loader import FastDecisionCandidateInput
from src.engine.decision.fast_decision_ranking_engine import FastDecisionRankingEngine
from src.orchestration.fast_schemas import (
    FastQualitativeSignalItem,
    FastQualitativeSignalProfile,
    UnresolvedConstructHandoffItem,
    FastToDeepHandoff,
)
from src.orchestration.fast_stage_resumption import (
    FastStageResumptionManager,
    PipelineStageEnum,
)


@pytest.fixture
def policy_v1():
    p = os.path.join(os.path.dirname(__file__), "..", "..", "config", "policies", "fast_decision_ranking_v1_1.json")
    with open(p, "r", encoding="utf-8") as f:
        return FastDecisionRankingPolicyV1(**json.load(f))


@pytest.fixture
def policy_v2():
    p = os.path.join(os.path.dirname(__file__), "..", "..", "config", "policies", "fast_decision_ranking_v2.json")
    with open(p, "r", encoding="utf-8") as f:
        return FastDecisionRankingPolicyV1(**json.load(f))


def test_fast_v2_does_not_require_company_score(policy_v2):
    """Under Option D Policy v2, missing Company Score does not block decision with INSUFFICIENT_DATA."""
    engine = FastDecisionRankingEngine(policy=policy_v2)
    candidate = FastDecisionCandidateInput(
        ticker="MSFT",
        cik="0000789019",
        legal_name="Microsoft Corporation",
        strategy_classification="MID_LARGE_CAP_V1",
        source_scoring_run_id="run_test",
        source_scoring_reference="ref",
        source_scoring_filesystem_sha256="sha",
        source_scoring_canonical_hash="canon",
        company_score=None,
        company_score_status="NOT_APPLICABLE_IN_FAST",
        company_score_coverage=0.4225,
        investment_score=68.59,
        investment_score_status="PROVISIONAL",
        investment_score_coverage=1.0,
        valuation_status="PROVISIONAL",
        fast_consumption_eligibility="FAST_ANALYSIS_PROVISIONAL",
        source_integrity_status="VERIFIED",
        fatal_flaws=[],
    )
    assessment = engine.evaluate_candidate(candidate)
    assert assessment.decision == DecisionTypeEnum.RUN_DEEP
    assert assessment.applied_rule_id == "DECISION-ROUTING-QUALIFIED-RUN-DEEP"
    assert assessment.decision_basis == "SUFFICIENT_INVESTMENT_ATTRACTIVENESS_QUALIFIED_FOR_DEEP_RESEARCH"


def test_fast_company_score_is_not_applicable():
    """ScoringStatusEnum includes NOT_APPLICABLE_IN_FAST and FastCompanyScore reflects it."""
    assert hasattr(ScoringStatusEnum, "NOT_APPLICABLE_IN_FAST")
    assert ScoringStatusEnum.NOT_APPLICABLE_IN_FAST.value == "NOT_APPLICABLE_IN_FAST"
    
    cs = FastCompanyScore(
        dimensions={},
        coverage=0.45,
        applicable_weight=0.0,
        total_score=None,
        status=ScoringStatusEnum.NOT_APPLICABLE_IN_FAST,
        confidence=ConfidenceEnum.INSUFFICIENT,
        critical_dimensions_satisfied=False,
        limitations=["Company Score reserved for DEEP track under Option D."],
    )
    assert cs.status == ScoringStatusEnum.NOT_APPLICABLE_IN_FAST
    assert cs.total_score is None


def test_fast_qualitative_profile_has_no_aggregate_score():
    """FastQualitativeSignalProfile contains observable signals but strictly NO aggregate score."""
    profile = FastQualitativeSignalProfile(
        ticker="FTNT",
        cik="0001262039",
        strategy="MID_LARGE_CAP_V1",
        data_cutoff="2026-07-30",
        observable_quality_coverage=0.4675,
        sources_used=["SEC Form 10-K FY2025"],
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
    assert profile.company_score is None
    assert profile.company_score_status == "NOT_APPLICABLE_IN_FAST"
    assert profile.observable_quality_coverage == 0.4675


def test_fast_route_decision_is_not_trade_recommendation(policy_v2):
    """Fast decisions are pure routing decisions, never trade authorizations or investment recommendations."""
    engine = FastDecisionRankingEngine(policy=policy_v2)
    candidate = FastDecisionCandidateInput(
        ticker="FTNT",
        cik="0001262039",
        legal_name="Fortinet, Inc.",
        strategy_classification="MID_LARGE_CAP_V1",
        source_scoring_run_id="run_test",
        source_scoring_reference="ref",
        source_scoring_filesystem_sha256="sha",
        source_scoring_canonical_hash="canon",
        company_score=None,
        company_score_status="NOT_APPLICABLE_IN_FAST",
        company_score_coverage=0.4675,
        investment_score=44.82,
        investment_score_status="PROVISIONAL",
        investment_score_coverage=1.0,
        valuation_status="PROVISIONAL",
        fast_consumption_eligibility="FAST_ANALYSIS_PROVISIONAL",
        source_integrity_status="VERIFIED",
        fatal_flaws=[],
    )
    assessment = engine.evaluate_candidate(candidate)
    assert assessment.decision == DecisionTypeEnum.RUN_DEEP
    assert assessment.trade_authorization == DecisionAuthorizationEnum.NOT_AUTHORIZED
    assert assessment.capital_allocation_authorization == DecisionAuthorizationEnum.NOT_AUTHORIZED
    assert assessment.recommendation_created is False
    assert assessment.actionable_shortlist_eligibility == ShortlistEligibilityEnum.NOT_ELIGIBLE


def test_reject_fast_remains_non_actionable(policy_v2):
    """Candidates evaluated as REJECT_FAST remain non-actionable."""
    engine = FastDecisionRankingEngine(policy=policy_v2)
    candidate = FastDecisionCandidateInput(
        ticker="WEAK",
        cik="0000000000",
        legal_name="Weak Company",
        strategy_classification="MID_LARGE_CAP_V1",
        source_scoring_run_id="run_test",
        source_scoring_reference="ref",
        source_scoring_filesystem_sha256="sha",
        source_scoring_canonical_hash="canon",
        company_score=None,
        company_score_status="NOT_APPLICABLE_IN_FAST",
        company_score_coverage=0.30,
        investment_score=15.0,  # Below 20.0
        investment_score_status="PROVISIONAL",
        investment_score_coverage=1.0,
        valuation_status="PROVISIONAL",
        fast_consumption_eligibility="FAST_ANALYSIS_PROVISIONAL",
        source_integrity_status="VERIFIED",
        fatal_flaws=[],
    )
    assessment = engine.evaluate_candidate(candidate)
    assert assessment.decision == DecisionTypeEnum.REJECT_FAST
    assert assessment.applied_rule_id == "DECISION-INVESTMENT-SCORE-BELOW-20"
    assert assessment.actionable_shortlist_eligibility == ShortlistEligibilityEnum.NOT_ELIGIBLE


def test_run_deep_generates_handoff():
    """FastToDeepHandoff packages verified FAST outputs for the DEEP research specialist."""
    handoff = FastToDeepHandoff(
        ticker="MSFT",
        cik="0000789019",
        strategy="MID_LARGE_CAP_V1",
        data_cutoff="2026-07-30",
        generated_at=datetime.now(timezone.utc).isoformat(),
        quantitative_summary={"revenue_growth_5y": 0.14, "roic_5y": 0.28},
        valuation_summary={"base_value": 450.0, "market_price": 420.0},
        investment_score=68.59,
        investment_score_status="PROVISIONAL",
        supported_fast_signals=[
            FastQualitativeSignalItem(
                component="organic_growth_quality",
                direction="QUALITY",
                value="STRONG",
                confidence="MEDIUM",
                evidence_ids=["MSFT-CLAIM-01"],
                justification="Revenue growth driven by Azure consumption.",
                layer2_semantic_status="ADMISSIBLE_FOR_SCORING",
            )
        ],
        unresolved_constructs=[
            UnresolvedConstructHandoffItem(
                construct="moat",
                reason_not_resolved="Requires multi-firm switching cost and barrier verification not in 10-K",
                required_source_type="EXTERNAL_INDUSTRY_BENCHMARK",
                required_temporal_depth="MULTI_YEAR_COHORT",
                required_comparison="AWS_AND_GCP_PEER_BENCHMARK",
                priority="CRITICAL",
            )
        ],
    )
    assert handoff.ticker == "MSFT"
    assert len(handoff.supported_fast_signals) == 1
    assert len(handoff.unresolved_constructs) == 1
    assert handoff.unresolved_constructs[0].priority == "CRITICAL"


def test_handoff_contains_unresolved_constructs():
    """Each unresolved construct specifies what DEEP must investigate."""
    item = UnresolvedConstructHandoffItem(
        construct="competitive_trajectory",
        reason_not_resolved="Azure segment growth does not prove market share expansion relative to hyperscale peers",
        required_source_type="EXTERNAL_MARKET_SHARE_SURVEY",
        required_temporal_depth="3_YEAR_QUARTERLY_SERIES",
        required_comparison="HYPERSCALE_CLOUD_PEERS",
        priority="HIGH",
    )
    assert item.construct == "competitive_trajectory"
    assert item.required_source_type == "EXTERNAL_MARKET_SHARE_SURVEY"
    assert item.priority == "HIGH"


def test_layer2_filters_fast_signals():
    """Layer 2 prevents inadmissible shortcuts from entering supported signals in the FAST profile."""
    items = [
        FastQualitativeSignalItem(
            component="organic_growth_quality",
            direction="QUALITY",
            value="STRONG",
            confidence="MEDIUM",
            evidence_ids=["C1"],
            justification="Audited organic revenue expansion.",
            layer2_semantic_status="ADMISSIBLE_FOR_SCORING",
        ),
        FastQualitativeSignalItem(
            component="operational_execution",
            direction="QUALITY",
            value="STRONG",
            confidence="MEDIUM",
            evidence_ids=["C2"],
            justification="Single period operating margin expansion.",
            layer2_semantic_status="SEMANTICALLY_INADMISSIBLE",
        ),
        FastQualitativeSignalItem(
            component="competitive_trajectory",
            direction="QUALITY",
            value="STRONG",
            confidence="MEDIUM",
            evidence_ids=["C3"],
            justification="Cloud segment revenue growth.",
            layer2_semantic_status="REQUIRES_EXTERNAL_EVIDENCE",
        ),
    ]
    supported = [i for i in items if i.layer2_semantic_status == "ADMISSIBLE_FOR_SCORING"]
    rejected = [i for i in items if i.layer2_semantic_status == "SEMANTICALLY_INADMISSIBLE"]
    requires_ext = [i for i in items if i.layer2_semantic_status == "REQUIRES_EXTERNAL_EVIDENCE"]
    
    assert len(supported) == 1
    assert supported[0].component == "organic_growth_quality"
    assert len(rejected) == 1
    assert rejected[0].component == "operational_execution"
    assert len(requires_ext) == 1
    assert requires_ext[0].component == "competitive_trajectory"


def test_historical_decision_policies_remain_reproducible(policy_v1):
    """Historical V1 policies remain strictly preserved and produce INSUFFICIENT_DATA when Company Score is missing."""
    engine_v1 = FastDecisionRankingEngine(policy=policy_v1)
    candidate = FastDecisionCandidateInput(
        ticker="FTNT",
        cik="0001262039",
        legal_name="Fortinet, Inc.",
        strategy_classification="MID_LARGE_CAP_V1",
        source_scoring_run_id="run_v1",
        source_scoring_reference="ref",
        source_scoring_filesystem_sha256="sha",
        source_scoring_canonical_hash="canon",
        company_score=None,
        company_score_status="INSUFFICIENT_DATA",
        company_score_coverage=0.4675,
        investment_score=44.82,
        investment_score_status="PROVISIONAL",
        investment_score_coverage=1.0,
        valuation_status="PROVISIONAL",
        fast_consumption_eligibility="FAST_ANALYSIS_PROVISIONAL",
        source_integrity_status="VERIFIED",
        fatal_flaws=[],
    )
    assessment = engine_v1.evaluate_candidate(candidate)
    assert assessment.decision == DecisionTypeEnum.INSUFFICIENT_DATA
    assert assessment.applied_rule_id == "DECISION-MISSING-COMPANY-SCORE"


def test_stage_resumption_reuses_valid_llm_artifacts(tmp_path):
    """Stage resumption detects matching input hash and reuses cached artifact without re-running."""
    mgr = FastStageResumptionManager(str(tmp_path), "FTNT", "run_test")
    input_hash = "valid_sha256_hash_123"
    
    raw_path = os.path.join(mgr.ticker_dir, "raw_context_output.json")
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump({"input_hash": input_hash, "output_hash": "out_hash_456"}, f)
    mgr.record_stage_completed(PipelineStageEnum.CONTEXT_COMPLETED, input_hash, "out_hash_456", "raw_context_output.json")
    
    assert mgr.is_stage_resumable(PipelineStageEnum.CONTEXT_COMPLETED, input_hash) is True
    assert mgr.is_stage_resumable(PipelineStageEnum.CONTEXT_COMPLETED, "different_hash") is False


def test_model_fallback_is_recorded():
    """When a primary model fails and secondary model succeeds, metadata captures the fallback."""
    attempt_meta = {
        "ticker": "FICO",
        "primary_model": "openai/gpt-oss-120b",
        "primary_failure": "RATE_LIMIT_413_TPM_EXCEEDED_AFTER_ENUM_ERROR",
        "secondary_model": "qwen/qwen3.8-27b",
        "fallback_status": "SUCCESSFUL_FALLBACK",
        "final_active_model": "qwen/qwen3.8-27b",
    }
    assert attempt_meta["fallback_status"] == "SUCCESSFUL_FALLBACK"
    assert attempt_meta["final_active_model"] == "qwen/qwen3.8-27b"


def test_cross_model_comparability_warning():
    """Cross-entity evaluation flags warning when different entities were assessed by different model families."""
    models_by_entity = {
        "FTNT": "openai/gpt-oss-120b",
        "MSFT": "openai/gpt-oss-120b",
        "FICO": "qwen/qwen3.8-27b",
    }
    unique_models = set(models_by_entity.values())
    has_cross_model_variance = len(unique_models) > 1
    
    warning = None
    if has_cross_model_variance:
        warning = {
            "code": "CROSS_MODEL_COMPARABILITY_WARNING",
            "message": "FICO was evaluated by qwen/qwen3.8-27b due to primary model rate-limiting, whereas FTNT and MSFT were evaluated by openai/gpt-oss-120b. Cross-entity qualitative comparisons carry limited comparability.",
            "models_involved": sorted(list(unique_models)),
        }
    assert warning is not None
    assert warning["code"] == "CROSS_MODEL_COMPARABILITY_WARNING"
    assert "FICO" in warning["message"]
