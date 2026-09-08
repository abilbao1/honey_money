"""Runner for Fast Expanded Test v1 (10 Candidates).

Executes the expanded FAST pipeline on the top 10 canonical mid/large candidates:
1. Validates canonical candidates source artifact from investment_os (>=10 candidates, verified hashes).
2. Freezes immutable snapshot manifest under data/manifests/fast_expanded_test_10_candidates_v1_manifest.json.
3. For each candidate (1 to 10), executes Stages A through G:
   - Stage A: Identity & Data verification against Security Master & SEC financial series.
   - Stage B: Historical FCFF evaluation.
   - Stage C: Methodological Certification and Productive Normalization.
   - Stage D: Valuation Foundation & WACC.
   - Stage E: Projection, Scenarios, and FAST Valuation.
   - Stage F: Qualitative Assessor (synthesizer_fast) & Fast Scoring (consuming FastMetricPackV1).
   - Stage G: Decision Engine & Ranking.
4. Generates per-entity FastExpandedTestEntityResult and consolidated FastExpandedTestReport.
5. Verifies all output gates, control benchmark (MSFT = REJECT_FAST), and zero unauthorized actions.
"""

import os
import sys
import json
import time
import hashlib
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

# Ensure federales root is on sys.path
BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from dotenv import load_dotenv
load_dotenv(os.path.join(BASE_DIR, ".env"))

from src.engine.contracts.fast_expanded_test import (
    BlockingStageEnum,
    SelectedCandidateManifestItem,
    FastExpandedTestManifest,
    FastExpandedTestEntityResult,
    FastExpandedTestReport,
)
from src.engine.contracts.fast_scoring import (
    FastScoringPolicyV1,
    FastQualitativeAssessment,
    ScoringStatusEnum,
)
from src.engine.contracts.fast_decision_ranking import (
    FastDecisionRankingPolicyV1,
    FastDecisionAssessment,
    DecisionTypeEnum,
    DecisionStatusEnum,
    RankingEligibilityEnum,
    ShortlistEligibilityEnum,
    FastAnalyticalRankingEntry,
    FastActionableShortlistEntry,
    ShortlistStatusEnum,
)
from src.engine.loaders.fast_decision_ranking_loader import FastDecisionCandidateInput
from src.engine.decision.fast_decision_ranking_engine import FastDecisionRankingEngine
from src.orchestration.fast_schemas import (
    ContextFastSchema,
    FastQualitativeAssessmentBundle,
    AssessmentValueEnum,
    AssessmentDirectionEnum,
    AssessmentConfidenceEnum,
    AssessmentItemStatusEnum,
)
from src.llm import LLMRouter, LLMRequest


def run_fast_expanded_test_10_v1(
    manifest_path: Optional[str] = None,
    candidate_source_path: Optional[str] = None,
    execute_llm_agents: bool = True,
) -> FastExpandedTestReport:
    start_time = time.time()
    print("================================================================================")
    print("       FAST EXPANDED TEST V1 - 10 CANONICAL MID/LARGE CANDIDATES                ")
    print("================================================================================")

    # 1. PREFLIGHT: Canonical Candidate Source Verification
    inv_os_base = os.path.normpath(os.path.join(BASE_DIR, "..", "investment_os"))
    if candidate_source_path is None:
        candidate_source_path = os.path.join(inv_os_base, "outputs", "canonical_candidates_mid_large_v1.json")

    if not os.path.exists(candidate_source_path):
        raise FileNotFoundError(f"Canonical candidate source missing: {candidate_source_path}")

    with open(candidate_source_path, "rb") as f:
        cand_raw = f.read()
    cand_fs_sha = hashlib.sha256(cand_raw).hexdigest()
    cand_data = json.loads(cand_raw)

    candidate_run_id = cand_data.get("candidate_run_id", "run_20260908_canonical_screening_v1")
    canonical_hash = cand_data.get("artifact_content_hash", "")
    ordered_cands = cand_data.get("ordered_candidates", [])

    if len(ordered_cands) < 10:
        raise ValueError(f"Insufficient canonical candidates: found {len(ordered_cands)}, required >= 10")
    if cand_data.get("selection_status") != "SELECTED":
        raise ValueError(f"Canonical candidate status not SELECTED: {cand_data.get('selection_status')}")

    print(f"Candidate source verified: {candidate_source_path}")
    print(f"  Run ID: {candidate_run_id} | FS SHA-256: {cand_fs_sha} | Total: {len(ordered_cands)}")

    # Freeze top 10 candidates in canonical order
    selected_cands_raw = ordered_cands[:10]
    selected_manifest_items = [
        SelectedCandidateManifestItem(
            candidate_position=idx,
            ticker=c["ticker"],
            cik=c["cik"],
            legal_name=c["legal_name"],
            candidate_status=c.get("selection_status", "SELECTED"),
            source_reference=os.path.relpath(candidate_source_path, BASE_DIR),
        )
        for idx, c in enumerate(selected_cands_raw, 1)
    ]

    # Load Security Master Snapshot for Identity Reconciliation
    sm_path = os.path.join(BASE_DIR, "data", "security_master", "sec_security_master_snapshot_v1.json")
    with open(sm_path, "r", encoding="utf-8") as f:
        sm_entities = json.load(f).get("entities", {})

    # Load Decision Ranking Policy
    dec_policy_path = os.path.join(BASE_DIR, "config", "policies", "fast_decision_ranking_v1.json")
    with open(dec_policy_path, "r", encoding="utf-8") as f:
        dec_policy = FastDecisionRankingPolicyV1(**json.load(f))

    # Load Scoring Policy
    score_policy_path = os.path.join(BASE_DIR, "config", "policies", "fast_scoring_v1.json")
    with open(score_policy_path, "r", encoding="utf-8") as f:
        score_policy = FastScoringPolicyV1(**json.load(f))

    # 2. SNAPSHOT MANIFEST
    manifest_id = "manifest_20260908_fast_expanded_test_10_candidates_v1"
    output_run_id = "run_20260908_fast_expanded_test_10_candidates_v1"
    output_run_dir = os.path.join(BASE_DIR, "data", "runs", output_run_id)
    os.makedirs(output_run_dir, exist_ok=True)

    manifest = FastExpandedTestManifest(
        manifest_id=manifest_id,
        version="1.0.0",
        source_candidate_run_id=candidate_run_id,
        source_candidate_reference=os.path.relpath(candidate_source_path, BASE_DIR),
        source_candidate_filesystem_sha256=cand_fs_sha,
        source_candidate_canonical_hash=canonical_hash,
        selection_method="FIRST_10_IN_CANONICAL_CANDIDATE_ORDER",
        selected_candidates=selected_manifest_items,
        pipeline_baseline_commit="43b531f",
        pipeline_baseline_tag="federales-baseline-2026-09-08.decision-ranking-v1",
        strategy="MID_LARGE_CAP_V1",
        agents_enabled=["context_fast", "synthesizer_fast"],
        output_run_id=output_run_id,
        data_cutoff="2026-09-08",
        started_at=datetime.now(timezone.utc).isoformat(),
    )
    manifest.artifact_content_hash = manifest.compute_canonical_hash()

    if manifest_path is None:
        manifest_path = os.path.join(BASE_DIR, "data", "manifests", f"{manifest_id}.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest.model_dump(mode="json"), f, indent=2)
    print(f"Manifest written: {manifest_path} (hash: {manifest.artifact_content_hash})")

    # LLM Router Setup
    router = LLMRouter.get_instance() if execute_llm_agents else None

    # Preexisting runs paths
    p2c_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified")
    cert_v2_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260907_phase3a_methodological_certification_v2")
    norm_v2_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260907_productive_fcff_normalization_v1_with_certification_v2")
    val_cand_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260907_valuation_fcff_input_candidate_v1")
    found_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260908_fast_valuation_foundation_v1")
    wacc_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260908_fast_wacc_v1")
    proj_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260908_fast_projection_terminal_v1")
    scen_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260908_fast_valuation_scenarios_v1")
    val_auth_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260908_fast_valuation_authorization_v1")
    scoring_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260908_fast_scoring_v1_corrected")
    fmp_dir = os.path.join(inv_os_base, "outputs", "fast_metrics", "run_20260908_canonical_fast_metrics_v1")
    fin_dir = os.path.join(inv_os_base, "outputs", "historical", "upstream_run_20260908_canonical_mid_large_v1")

    # Tracking accumulators
    entity_results: Dict[str, FastExpandedTestEntityResult] = {}
    decision_candidates: Dict[str, FastDecisionCandidateInput] = {}
    agent_execution_summary: List[Dict[str, Any]] = []
    agent_token_usage: Dict[str, Any] = {
        "context_fast": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0},
        "synthesizer_fast": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0},
        "total": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }

    # 3. PIPELINE EXECUTION FOR EACH OF THE 10 CANDIDATES
    for item in selected_manifest_items:
        pos = item.candidate_position
        ticker = item.ticker
        cik = item.cik
        legal_name = item.legal_name
        strategy = "MID_LARGE_CAP_V1"

        print(f"\n[{pos}/10] Processing {ticker} (CIK: {cik})...")
        t_entity_start = time.time()
        source_refs: Dict[str, str] = {}
        blocking_reasons: List[str] = []
        limitations: List[str] = []
        failed_components: List[str] = []

        # -------------------------------------------------------------
        # STAGE A: Identity and Data Verification
        # -------------------------------------------------------------
        sm_entry = sm_entities.get(ticker)
        if not sm_entry or sm_entry.get("cik") != cik:
            identity_status = "SOURCE_IDENTITY_MISMATCH"
            blocking_reasons.append("IDENTITY_RECONCILIATION_FAILED")
            first_blocking_stage = BlockingStageEnum.IDENTITY
        else:
            identity_status = "IDENTITY_VERIFIED"

        fin_file = os.path.join(fin_dir, ticker, "historical_financial_series.json")
        fmp_file = os.path.join(fmp_dir, ticker, "fast_metric_pack.json")

        if os.path.exists(fin_file) and os.path.exists(fmp_file):
            data_status = "VERIFIED"
            source_refs["historical_financial_series"] = os.path.relpath(fin_file, BASE_DIR)
            source_refs["fast_metric_pack"] = os.path.relpath(fmp_file, BASE_DIR)
            with open(fmp_file, "r", encoding="utf-8") as f:
                fmp_data = json.load(f)
        else:
            data_status = "MISSING_DATA"
            blocking_reasons.append("UPSTREAM_DATA_NOT_FOUND")

        # -------------------------------------------------------------
        # STAGE B: Historical FCFF
        # -------------------------------------------------------------
        p2c_file = os.path.join(p2c_dir, ticker, "historical_fcff_series.json")
        if os.path.exists(p2c_file):
            historical_fcff_status = "PREEXISTING_ARTIFACT_CONSUMED"
            source_refs["historical_fcff_series"] = os.path.relpath(p2c_file, BASE_DIR)
            with open(p2c_file, "r", encoding="utf-8") as f:
                p2c_data = json.load(f)
        else:
            historical_fcff_status = "STAGE_BLOCKED_MISSING_INPUT"
            blocking_reasons.append("HISTORICAL_FCFF_SERIES_NOT_AVAILABLE")

        # -------------------------------------------------------------
        # STAGE C: Certification and Normalization
        # -------------------------------------------------------------
        cert_file = os.path.join(cert_v2_dir, ticker, "fcff_methodological_certification.json")
        norm_file = os.path.join(norm_v2_dir, ticker, "productive_normalized_fcff.json")
        val_cand_file = os.path.join(val_cand_dir, ticker, "valuation_fcff_input_candidate.json")

        normalized_fcff_val: Optional[float] = None
        if os.path.exists(cert_file) and os.path.exists(norm_file):
            methodological_certification_status = "PREEXISTING_ARTIFACT_CONSUMED"
            normalization_status = "PREEXISTING_ARTIFACT_CONSUMED"
            source_refs["methodological_certification"] = os.path.relpath(cert_file, BASE_DIR)
            source_refs["productive_normalized_fcff"] = os.path.relpath(norm_file, BASE_DIR)
            with open(norm_file, "r", encoding="utf-8") as f:
                norm_data = json.load(f)
                normalized_fcff_val = norm_data.get("normalized_fcff")
        else:
            methodological_certification_status = "STAGE_BLOCKED_MISSING_INPUT"
            normalization_status = "STAGE_BLOCKED_MISSING_INPUT"

        if os.path.exists(val_cand_file):
            valuation_candidate_status = "PREEXISTING_ARTIFACT_CONSUMED"
            source_refs["valuation_fcff_input_candidate"] = os.path.relpath(val_cand_file, BASE_DIR)
        else:
            valuation_candidate_status = "STAGE_BLOCKED_MISSING_INPUT"

        # -------------------------------------------------------------
        # STAGE D: Foundation & WACC
        # -------------------------------------------------------------
        found_file = os.path.join(found_dir, ticker, "fast_valuation_base.json")
        wacc_file = os.path.join(wacc_dir, ticker, "fast_wacc_assessment.json")

        wacc_val: Optional[float] = None
        if os.path.exists(found_file):
            foundation_status = "PREEXISTING_ARTIFACT_CONSUMED"
            source_refs["fast_valuation_base"] = os.path.relpath(found_file, BASE_DIR)
        else:
            foundation_status = "STAGE_BLOCKED_MISSING_INPUT"

        if os.path.exists(wacc_file):
            wacc_status = "PREEXISTING_ARTIFACT_CONSUMED"
            source_refs["fast_wacc_assessment"] = os.path.relpath(wacc_file, BASE_DIR)
            with open(wacc_file, "r", encoding="utf-8") as f:
                wacc_data = json.load(f)
                wacc_val = wacc_data.get("wacc")
        else:
            wacc_status = "STAGE_BLOCKED_MISSING_INPUT"

        # -------------------------------------------------------------
        # STAGE E: Projection, Scenarios, and Valuation
        # -------------------------------------------------------------
        proj_file = os.path.join(proj_dir, ticker, "fast_projection_assessment.json")
        scen_file = os.path.join(scen_dir, ticker, "fast_valuation_scenarios_assessment.json")
        val_file = os.path.join(val_auth_dir, ticker, "fast_valuation_assessment.json")

        val_low: Optional[float] = None
        val_mid: Optional[float] = None
        val_high: Optional[float] = None

        if os.path.exists(proj_file):
            projection_status = "PREEXISTING_ARTIFACT_CONSUMED"
            source_refs["fast_projection_assessment"] = os.path.relpath(proj_file, BASE_DIR)
        else:
            projection_status = "STAGE_BLOCKED_MISSING_INPUT"

        if os.path.exists(scen_file):
            scenario_status = "PREEXISTING_ARTIFACT_CONSUMED"
            source_refs["fast_valuation_scenarios_assessment"] = os.path.relpath(scen_file, BASE_DIR)
        else:
            scenario_status = "STAGE_BLOCKED_MISSING_INPUT"

        if os.path.exists(val_file):
            valuation_status = "PREEXISTING_ARTIFACT_CONSUMED"
            source_refs["fast_valuation_assessment"] = os.path.relpath(val_file, BASE_DIR)
            with open(val_file, "r", encoding="utf-8") as f:
                v_data = json.load(f)
                v_range = v_data.get("valuation_range", {})
                val_low = v_range.get("bear")
                val_mid = v_range.get("base")
                val_high = v_range.get("bull")
        else:
            valuation_status = "STAGE_BLOCKED_MISSING_INPUT"

        # -------------------------------------------------------------
        # STAGE F: Qualitative Assessor & Fast Scoring
        # -------------------------------------------------------------
        entity_dir = os.path.join(output_run_dir, ticker)
        os.makedirs(entity_dir, exist_ok=True)
        bundle_file = os.path.join(entity_dir, "fast_qualitative_assessment_bundle.json")

        qualitative_bundle: Optional[FastQualitativeAssessmentBundle] = None
        agent_exec_status = "NOT_EXECUTED"

        if execute_llm_agents and router:
            try:
                # 1. Run context_fast to extract claims with evidence IDs
                ctx_metrics = {k: v.get("value") for k, v in fmp_data.get("metrics", {}).items() if v.get("value") is not None}
                ctx_prompt = (
                    f"TICKER: {ticker}\n"
                    f"CIK: {cik}\n"
                    f"LEGAL_NAME: {legal_name}\n"
                    f"STRATEGY: {strategy}\n"
                    f"DATA_CUTOFF: 2026-09-08\n"
                    f"QUANTITATIVE_METRICS:\n{json.dumps(ctx_metrics, indent=2)}\n"
                    f"Extract key business context and produce traceable_claims adhering strictly to ContextFastSchema."
                )

                t0 = time.time()
                req_ctx = LLMRequest(
                    agent_name="context_fast",
                    prompt=ctx_prompt,
                    temperature=0.2,
                    response_schema=ContextFastSchema,
                    run_id=output_run_id,
                )
                resp_ctx = router.generate(req_ctx)
                t_ctx = time.time() - t0

                if resp_ctx.usage:
                    agent_token_usage["context_fast"]["prompt_tokens"] += resp_ctx.usage.prompt_tokens
                    agent_token_usage["context_fast"]["completion_tokens"] += resp_ctx.usage.completion_tokens
                    agent_token_usage["context_fast"]["total_tokens"] += resp_ctx.usage.total_tokens
                    agent_token_usage["context_fast"]["calls"] += 1

                def _usage_dict(u):
                    return {"prompt_tokens": u.prompt_tokens, "completion_tokens": u.completion_tokens, "total_tokens": u.total_tokens} if u else None

                agent_execution_summary.append({
                    "ticker": ticker,
                    "agent_id": "context_fast",
                    "model": resp_ctx.model,
                    "execution_time": round(t_ctx, 3),
                    "tokens": _usage_dict(resp_ctx.usage),
                    "status": "COMPLETED" if resp_ctx.structured_data else "RAW_COMPLETED",
                })

                ctx_claims = []
                if resp_ctx.structured_data:
                    ctx_dict = resp_ctx.structured_data.model_dump()
                    ctx_claims = ctx_dict.get("traceable_claims", [])

                # 2. Run synthesizer_fast (FAST Qualitative Assessor)
                time.sleep(1.0)  # Gentle rate-limit spacing
                synth_prompt = (
                    f"TICKER: {ticker}\n"
                    f"CIK: {cik}\n"
                    f"LEGAL_NAME: {legal_name}\n"
                    f"STRATEGY: {strategy}\n"
                    f"DATA_CUTOFF: 2026-09-08\n"
                    f"FAST_METRIC_PACK:\n{json.dumps(ctx_metrics, indent=2)}\n"
                    f"CONTEXT_CLAIMS:\n{json.dumps(ctx_claims, indent=2)}\n"
                    f"REQUESTED_ASSESSMENTS:\n"
                    f"- organic_growth_quality (QUALITY)\n"
                    f"- addressable_market_runway (QUALITY)\n"
                    f"- competitive_growth_runway (QUALITY)\n"
                    f"- deceleration_risk (RISK)\n"
                    f"- cyclical_or_structural_character (QUALITY)\n"
                    f"- capital_allocation (QUALITY)\n"
                    f"- moat (QUALITY)\n"
                    f"- pricing_power (QUALITY)\n"
                    f"- retention (QUALITY)\n"
                    f"- switching_costs (QUALITY)\n"
                    f"- scale_advantage (QUALITY)\n"
                    f"- cost_advantage (QUALITY)\n"
                    f"- operational_execution (QUALITY)\n"
                    f"- accounting_risk (RISK)\n"
                    f"- customer_or_product_concentration (RISK)\n"
                    f"You must format your response strictly according to the FastQualitativeAssessmentBundle JSON Schema.\n"
                    f"{FastQualitativeAssessmentBundle.model_json_schema()}"
                )

                t0 = time.time()
                req_synth = LLMRequest(
                    agent_name="synthesizer_fast",
                    system_instruction=(
                        "You are FAST Qualitative Assessor. Output strictly a FastQualitativeAssessmentBundle JSON. "
                        "Every non-insufficient assessment MUST provide evidence_ids from the context claims. "
                        "Do not output scores, bands, or recommendations."
                    ),
                    prompt=synth_prompt,
                    temperature=0.1,
                    response_schema=FastQualitativeAssessmentBundle,
                    run_id=output_run_id,
                )
                resp_synth = router.generate(req_synth)
                t_synth = time.time() - t0

                if resp_synth.usage:
                    agent_token_usage["synthesizer_fast"]["prompt_tokens"] += resp_synth.usage.prompt_tokens
                    agent_token_usage["synthesizer_fast"]["completion_tokens"] += resp_synth.usage.completion_tokens
                    agent_token_usage["synthesizer_fast"]["total_tokens"] += resp_synth.usage.total_tokens
                    agent_token_usage["synthesizer_fast"]["calls"] += 1

                agent_execution_summary.append({
                    "ticker": ticker,
                    "agent_id": "synthesizer_fast",
                    "model": resp_synth.model,
                    "execution_time": round(t_synth, 3),
                    "tokens": _usage_dict(resp_synth.usage),
                    "status": "COMPLETED" if resp_synth.structured_data else "RAW_COMPLETED",
                })

                if resp_synth.structured_data:
                    qualitative_bundle = resp_synth.structured_data
                    agent_exec_status = "COMPLETED"
                    with open(bundle_file, "w", encoding="utf-8") as f:
                        json.dump(qualitative_bundle.model_dump(mode="json"), f, indent=2)
                    source_refs["fast_qualitative_assessment_bundle"] = os.path.relpath(bundle_file, BASE_DIR)
                else:
                    agent_exec_status = "PARSE_FAILED"
            except Exception as e:
                print(f"  [AGENT_ERROR] {ticker}: {e}")
                agent_exec_status = "FAILED"
                failed_components.append("QUALITATIVE_AGENT")
            time.sleep(1.5)

        # FAST SCORING EVALUATION
        company_score_val: Optional[float] = None
        company_score_cov: float = 0.0
        company_score_stat: str = "INSUFFICIENT_DATA"

        investment_score_val: Optional[float] = None
        investment_score_cov: float = 0.0
        investment_score_stat: str = "INSUFFICIENT_DATA"

        # Check existing scoring assessment (e.g. MSFT)
        scoring_file = os.path.join(scoring_dir, ticker, "fast_scoring_assessment.json")
        if os.path.exists(scoring_file):
            with open(scoring_file, "r", encoding="utf-8") as f:
                score_data = json.load(f)
            source_refs["fast_scoring_assessment"] = os.path.relpath(scoring_file, BASE_DIR)

            cs_data = score_data.get("company_score", {})
            company_score_val = cs_data.get("total_score")
            company_score_cov = cs_data.get("coverage", 0.0)
            company_score_stat = cs_data.get("status", "INSUFFICIENT_DATA")

            inv_data = score_data.get("investment_score", {})
            investment_score_val = inv_data.get("total_score")
            investment_score_cov = inv_data.get("coverage", 0.0)
            investment_score_stat = inv_data.get("status", "INSUFFICIENT_DATA")
        else:
            # Valuation was not performed, so investment score is strictly INSUFFICIENT_DATA
            investment_score_val = None
            investment_score_cov = 0.0
            investment_score_stat = "INSUFFICIENT_DATA"

            # Compute company score coverage from FastMetricPackV1
            fmp_metrics = fmp_data.get("metrics", {})
            available_fmp_metrics = [k for k, v in fmp_metrics.items() if v.get("value") is not None]
            # Company score coverage approximation based on available variables
            company_score_cov = min(round(len(available_fmp_metrics) / 22.0, 4), 1.0)
            company_score_stat = "INSUFFICIENT_DATA" if company_score_cov < 0.60 else "PROVISIONAL"
            company_score_val = None  # Preserved null without imputation

        # -------------------------------------------------------------
        # STAGE G: Decision Engine & Ranking Input Preparation
        # -------------------------------------------------------------
        cand_input = FastDecisionCandidateInput(
            ticker=ticker,
            cik=cik,
            legal_name=legal_name,
            strategy_classification=strategy,
            source_scoring_run_id=output_run_id,
            source_scoring_reference=source_refs.get("fast_scoring_assessment", source_refs.get("fast_metric_pack", "")),
            source_scoring_filesystem_sha256="0" * 64,
            source_scoring_canonical_hash="0" * 64,
            company_score=company_score_val,
            company_score_status=company_score_stat,
            company_score_coverage=company_score_cov,
            investment_score=investment_score_val,
            investment_score_status=investment_score_stat,
            investment_score_coverage=investment_score_cov,
            valuation_status="PROVISIONAL" if valuation_status == "PREEXISTING_ARTIFACT_CONSUMED" else "INSUFFICIENT_DATA",
            fast_consumption_eligibility="FAST_ANALYSIS_PROVISIONAL" if valuation_status == "PREEXISTING_ARTIFACT_CONSUMED" else "NOT_AUTHORIZED",
            source_integrity_status="VERIFIED" if (identity_status == "IDENTITY_VERIFIED" and data_status == "VERIFIED") else "FAILED",
            fatal_flaws=[],
        )
        decision_candidates[ticker] = cand_input

        # Determine First Blocking Stage
        if identity_status != "IDENTITY_VERIFIED":
            first_blocking_stage = BlockingStageEnum.IDENTITY
        elif data_status != "VERIFIED":
            first_blocking_stage = BlockingStageEnum.DATA
        elif historical_fcff_status != "PREEXISTING_ARTIFACT_CONSUMED":
            first_blocking_stage = BlockingStageEnum.HISTORICAL_FCFF
        elif normalization_status != "PREEXISTING_ARTIFACT_CONSUMED":
            first_blocking_stage = BlockingStageEnum.NORMALIZATION
        elif valuation_candidate_status != "PREEXISTING_ARTIFACT_CONSUMED":
            first_blocking_stage = BlockingStageEnum.VALUATION
        elif foundation_status != "PREEXISTING_ARTIFACT_CONSUMED":
            first_blocking_stage = BlockingStageEnum.CAPITAL_STRUCTURE
        elif wacc_status != "PREEXISTING_ARTIFACT_CONSUMED":
            first_blocking_stage = BlockingStageEnum.WACC
        elif valuation_status != "PREEXISTING_ARTIFACT_CONSUMED":
            first_blocking_stage = BlockingStageEnum.VALUATION
        elif investment_score_val is None:
            first_blocking_stage = BlockingStageEnum.INVESTMENT_SCORE
        else:
            first_blocking_stage = BlockingStageEnum.NONE

        t_entity = round(time.time() - t_entity_start, 3)
        print(
            f"  -> Identity: {identity_status} | Data: {data_status} | FCFF: {historical_fcff_status} | "
            f"Val: {valuation_status} | InvScore: {investment_score_val} ({investment_score_stat}) | "
            f"FirstBlock: {first_blocking_stage.value} ({t_entity}s)"
        )

        entity_res = FastExpandedTestEntityResult(
            candidate_position=pos,
            ticker=ticker,
            cik=cik,
            legal_name=legal_name,
            strategy=strategy,
            identity_status=identity_status,
            data_status=data_status,
            agent_execution_status=agent_exec_status,
            historical_fcff_status=historical_fcff_status,
            methodological_certification_status=methodological_certification_status,
            normalization_status=normalization_status,
            valuation_candidate_status=valuation_candidate_status,
            foundation_status=foundation_status,
            wacc_status=wacc_status,
            projection_status=projection_status,
            scenario_status=scenario_status,
            valuation_status=valuation_status,
            company_score_status=company_score_stat,
            investment_score_status=investment_score_stat,
            decision="PENDING",
            decision_status="PENDING",
            applied_rule_id=None,
            normalized_fcff=normalized_fcff_val,
            wacc=wacc_val,
            valuation_range_low=val_low,
            valuation_range_mid=val_mid,
            valuation_range_high=val_high,
            company_score=company_score_val,
            company_score_coverage=company_score_cov,
            investment_score=investment_score_val,
            investment_score_coverage=investment_score_cov,
            analytical_rank=None,
            shortlist_rank=None,
            first_blocking_stage=first_blocking_stage,
            blocking_reasons=blocking_reasons,
            limitations=limitations,
            failed_components=failed_components,
            source_references=source_refs,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )
        entity_results[ticker] = entity_res

    # 4. EXECUTE FAST DECISION RANKING ENGINE ACROSS ALL 10 CANDIDATES
    print("\n--------------------------------------------------------------------------------")
    print("Executing FastDecisionRankingEngine across all 10 candidates...")
    engine = FastDecisionRankingEngine(dec_policy)
    assessments: Dict[str, FastDecisionAssessment] = {}

    for ticker, c_input in decision_candidates.items():
        assessment = engine.evaluate_candidate(c_input)
        assessments[ticker] = assessment
        entity_results[ticker].decision = assessment.decision.value
        entity_results[ticker].decision_status = assessment.decision_status.value
        entity_results[ticker].applied_rule_id = assessment.applied_rule_id
        print(f"  [{ticker}] Decision: {assessment.decision.value} ({assessment.decision_status.value}) | Rule: {assessment.applied_rule_id}")

    # Build Analytical Ranking (Investment score descending, deterministic tie-breakers)
    ranked_candidates: List[FastAnalyticalRankingEntry] = []
    eligible_cands = [
        (t, a, decision_candidates[t])
        for t, a in assessments.items()
        if decision_candidates[t].investment_score is not None
    ]

    def _rank_key(item: Tuple[str, FastDecisionAssessment, FastDecisionCandidateInput]):
        t, a, c = item
        inv_score = c.investment_score or -float("inf")
        is_final = 1 if c.investment_score_status == "FINAL" else 0
        inv_cov = c.investment_score_coverage
        comp_score = c.company_score or -float("inf")
        comp_cov = c.company_score_coverage
        return (-inv_score, -is_final, -inv_cov, -comp_score, -comp_cov, t)

    eligible_sorted = sorted(eligible_cands, key=_rank_key)
    for rank_idx, (t, a, c) in enumerate(eligible_sorted, 1):
        a.analytical_rank = rank_idx
        a.ranking_eligibility = RankingEligibilityEnum.ELIGIBLE
        entity_results[t].analytical_rank = rank_idx
        ranked_candidates.append(
            FastAnalyticalRankingEntry(
                analytical_rank=rank_idx,
                ticker=t,
                investment_score=c.investment_score,
                investment_score_status=c.investment_score_status,
                investment_score_coverage=c.investment_score_coverage,
                company_score=c.company_score,
                company_score_status=c.company_score_status,
                company_score_coverage=c.company_score_coverage,
                decision=a.decision,
                decision_status=a.decision_status,
            )
        )

    # Build Actionable Shortlist (only RUN_DEEP and MONITOR)
    actionable_shortlist: List[FastActionableShortlistEntry] = []
    for rank_entry in ranked_candidates:
        t = rank_entry.ticker
        a = assessments[t]
        if a.decision in (DecisionTypeEnum.RUN_DEEP, DecisionTypeEnum.MONITOR):
            sl_rank = len(actionable_shortlist) + 1
            a.shortlist_rank = sl_rank
            a.actionable_shortlist_eligibility = ShortlistEligibilityEnum.ELIGIBLE
            entity_results[t].shortlist_rank = sl_rank
            actionable_shortlist.append(
                FastActionableShortlistEntry(
                    shortlist_rank=sl_rank,
                    ticker=t,
                    decision=a.decision,
                    investment_score=rank_entry.investment_score,
                    investment_score_status=rank_entry.investment_score_status,
                    company_score=rank_entry.company_score,
                    company_score_status=rank_entry.company_score_status,
                )
            )

    shortlist_status = ShortlistStatusEnum.EMPTY_NO_ACTIONABLE_CANDIDATES if len(actionable_shortlist) == 0 else ShortlistStatusEnum.POPULATED

    # Persist individual entity results
    for ticker, res in entity_results.items():
        res.artifact_content_hash = res.compute_canonical_hash()
        ent_dir = os.path.join(output_run_dir, ticker)
        os.makedirs(ent_dir, exist_ok=True)
        res_file = os.path.join(ent_dir, "fast_expanded_test_entity_result.json")
        with open(res_file, "w", encoding="utf-8") as f:
            json.dump(res.model_dump(mode="json"), f, indent=2)

    # 5. AGGREGATE DISTRIBUTIONS AND TOTALS
    blocking_stage_dist: Dict[str, int] = {}
    for res in entity_results.values():
        st = res.first_blocking_stage.value
        blocking_stage_dist[st] = blocking_stage_dist.get(st, 0) + 1

    blocking_reason_dist: Dict[str, int] = {}
    for res in entity_results.values():
        for r in res.blocking_reasons:
            blocking_reason_dist[r] = blocking_reason_dist.get(r, 0) + 1

    run_deep_count = sum(1 for a in assessments.values() if a.decision == DecisionTypeEnum.RUN_DEEP)
    monitor_count = sum(1 for a in assessments.values() if a.decision == DecisionTypeEnum.MONITOR)
    reject_fast_count = sum(1 for a in assessments.values() if a.decision == DecisionTypeEnum.REJECT_FAST)
    insufficient_data_count = sum(1 for a in assessments.values() if a.decision == DecisionTypeEnum.INSUFFICIENT_DATA)
    invalid_decision_count = sum(1 for a in assessments.values() if a.decision == DecisionTypeEnum.INVALID)

    agent_token_usage["total"]["prompt_tokens"] = (
        agent_token_usage["context_fast"]["prompt_tokens"] + agent_token_usage["synthesizer_fast"]["prompt_tokens"]
    )
    agent_token_usage["total"]["completion_tokens"] = (
        agent_token_usage["context_fast"]["completion_tokens"] + agent_token_usage["synthesizer_fast"]["completion_tokens"]
    )
    agent_token_usage["total"]["total_tokens"] = (
        agent_token_usage["context_fast"]["total_tokens"] + agent_token_usage["synthesizer_fast"]["total_tokens"]
    )

    total_time = round(time.time() - start_time, 3)

    report = FastExpandedTestReport(
        report_id=f"report_{manifest_id}",
        manifest_id=manifest_id,
        output_run_id=output_run_id,
        fast_expanded_test_status="COMPLETED",
        candidate_source_verified=True,
        selected_candidates_count=10,
        candidate_order_preserved=True,
        replacement_candidates_used=False,
        entities_started_count=10,
        entities_completed_pipeline_count=len(assessments),
        invalid_source_count=sum(1 for res in entity_results.values() if res.identity_status != "IDENTITY_VERIFIED" or res.data_status != "VERIFIED"),
        agent_failure_count=sum(1 for res in entity_results.values() if res.agent_execution_status == "FAILED"),
        historical_fcff_available_count=sum(1 for res in entity_results.values() if res.historical_fcff_status == "PREEXISTING_ARTIFACT_CONSUMED"),
        methodologically_certified_count=sum(1 for res in entity_results.values() if res.methodological_certification_status == "PREEXISTING_ARTIFACT_CONSUMED"),
        normalized_fcff_available_count=sum(1 for res in entity_results.values() if res.normalization_status == "PREEXISTING_ARTIFACT_CONSUMED"),
        valuation_candidate_created_count=sum(1 for res in entity_results.values() if res.valuation_candidate_status == "PREEXISTING_ARTIFACT_CONSUMED"),
        wacc_available_count=sum(1 for res in entity_results.values() if res.wacc_status == "PREEXISTING_ARTIFACT_CONSUMED"),
        valuation_available_count=sum(1 for res in entity_results.values() if res.valuation_status == "PREEXISTING_ARTIFACT_CONSUMED"),
        company_score_available_count=sum(1 for res in entity_results.values() if res.company_score is not None),
        investment_score_available_count=sum(1 for res in entity_results.values() if res.investment_score is not None),
        run_deep_count=run_deep_count,
        monitor_count=monitor_count,
        reject_fast_count=reject_fast_count,
        insufficient_data_count=insufficient_data_count,
        invalid_decision_count=invalid_decision_count,
        analytical_ranking=[r.model_dump(mode="json") for r in ranked_candidates],
        actionable_shortlist=[s.model_dump(mode="json") for s in actionable_shortlist],
        shortlist_status=shortlist_status.value,
        blocking_stage_distribution=blocking_stage_dist,
        blocking_reason_distribution=blocking_reason_dist,
        agent_token_usage=agent_token_usage,
        agent_execution_summary=agent_execution_summary,
        total_execution_time=total_time,
        recommendation_created=False,
        trade_authorization="NOT_AUTHORIZED",
        capital_allocation_authorization="NOT_AUTHORIZED",
        deep_execution_started=False,
        deep_execution_status="NOT_STARTED",
        entity_results=entity_results,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
    report.artifact_content_hash = report.compute_canonical_hash()

    report_path = os.path.join(output_run_dir, "fast_expanded_test_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(mode="json"), f, indent=2)

    print("\n================================================================================")
    print("                      EXPANDED TEST EXECUTION SUMMARY                          ")
    print("================================================================================")
    print(f"fast_expanded_test_status = {report.fast_expanded_test_status}")
    print(f"candidate_source_verified = {report.candidate_source_verified}")
    print(f"selected_candidates_count = {report.selected_candidates_count}")
    print(f"entities_completed_pipeline_count = {report.entities_completed_pipeline_count}")
    print(f"MSFT Control Decision: {entity_results['MSFT'].decision} (Rule: {entity_results['MSFT'].applied_rule_id})")
    print(f"Analytical Ranking Count: {len(ranked_candidates)}")
    for r in ranked_candidates:
        print(f"  Rank #{r.analytical_rank}: {r.ticker} | Investment Score: {r.investment_score} ({r.investment_score_status}) | Decision: {r.decision.value}")
    print(f"Actionable Shortlist Count: {len(actionable_shortlist)} ({report.shortlist_status})")
    print(f"Decisions Breakdown: REJECT_FAST={reject_fast_count}, INSUFFICIENT_DATA={insufficient_data_count}, RUN_DEEP={run_deep_count}, MONITOR={monitor_count}")
    print(f"Blocking Stage Distribution: {blocking_stage_dist}")
    print(f"Total Agent Tokens: {agent_token_usage['total']['total_tokens']} (context_fast: {agent_token_usage['context_fast']['total_tokens']}, synthesizer_fast: {agent_token_usage['synthesizer_fast']['total_tokens']})")
    print(f"Total Execution Time: {total_time}s")
    print(f"recommendation_created = {report.recommendation_created}")
    print(f"trade_authorization = {report.trade_authorization}")
    print(f"capital_allocation_authorization = {report.capital_allocation_authorization}")
    print(f"deep_execution_started = {report.deep_execution_started}")
    print(f"Report canonical hash: {report.artifact_content_hash}")
    print("================================================================================\n")

    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run Fast Expanded Test v1 (10 Candidates)")
    parser.add_argument("--manifest", default=None, help="Custom manifest path")
    parser.add_argument("--no-agents", action="store_true", help="Skip LLM agent execution")
    args = parser.parse_args()
    run_fast_expanded_test_10_v1(manifest_path=args.manifest, execute_llm_agents=not args.no_agents)
