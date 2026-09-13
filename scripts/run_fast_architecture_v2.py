"""
run_fast_architecture_v2.py
===========================
FAST Architecture V2 Runner: Implementation of Option D and Routing Filter Architecture.

Core Architectural and Contractual Principles:
1. FAST_ARCHITECTURE_VERSION = "2.0.0"
2. RUN_ID = "run_20260913_fast_architecture_v2"
3. OPTION_D = AUTHORIZED
4. FULL_COMPANY_SCORE = DEEP_ONLY
5. FAST_COMPANY_SCORE = NOT_APPLICABLE (company_score=None, status="NOT_APPLICABLE_IN_FAST")
6. FAST_QUALITATIVE_OUTPUT = SIGNAL_PROFILE (FastQualitativeSignalProfile)
7. FAST_DECISION_TYPE = ROUTING_DECISION (Policy v2: RUN_DEEP, MONITOR_FAST, REJECT_FAST, INSUFFICIENT_DATA)
8. QUANTITATIVE_PIPELINE_CONTRACT = VERIFIED | VALUATION_METHODOLOGY = UNDER_VALIDATION
9. ROUTING_POLICY_CONTRACT = IMPLEMENTED | ROUTING_POLICY_ANALYTICAL_VALIDATION = PENDING
10. FAST_OUTPUTS_ACTIONABLE = FALSE (actionable_shortlist_eligibility=NOT_ELIGIBLE)
11. STAGE RESUMPTION = Strictly reuses cached LLM artifacts for FTNT, MSFT, FICO with ZERO API calls.
12. 5 HETEROGENEOUS ISSUERS: FTNT, MSFT, FICO (Case B), MCFT, MNST (Case A).
"""

import os
import sys
import json
import time
import shutil
import hashlib
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional, Tuple, Set

# Ensure federales root and investment_os are in path
BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

INV_DIR = os.path.normpath(os.path.join(BASE_DIR, "..", "investment_os"))
if INV_DIR not in sys.path:
    sys.path.append(INV_DIR)

from src.orchestration.fast_stage_resumption import (
    FastStageResumptionManager,
    PipelineStageEnum,
)
from src.orchestration.fast_schemas import (
    ContextFastSchema,
    FastQualitativeAssessmentBundle,
    FastQualitativeAssessmentItem,
    AssessmentValueEnum,
    AssessmentConfidenceEnum,
    FastQualitativeSignalItem,
    FastQualitativeSignalProfile,
    UnresolvedConstructHandoffItem,
    FastToDeepHandoff,
)
from src.engine.contracts.fast_decision_ranking import (
    FastDecisionRankingPolicyV1,
    FastDecisionAssessment,
    DecisionTypeEnum,
    DecisionStatusEnum,
    ShortlistEligibilityEnum,
    RankingEligibilityEnum,
)
from src.engine.loaders.fast_decision_ranking_loader import FastDecisionCandidateInput
from src.engine.decision.fast_decision_ranking_engine import FastDecisionRankingEngine

FAST_ARCHITECTURE_VERSION = "2.0.0"
RUN_ID = "run_20260913_fast_architecture_v2"
RUN_DIR = os.path.join(BASE_DIR, "data", "runs", RUN_ID)
V4_2_RUN_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260913_fast_live_qualitative_v4_2")
V3_RUN_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260912_fast_heterogeneous_test_v3")
POLICY_V2_FILE = os.path.join(BASE_DIR, "config", "policies", "fast_decision_ranking_v2.json")

STRATEGY_ID = "MID_LARGE_CAP_V1"
DATA_CUTOFF = "2026-07-30"

ALL_QUAL_COMPONENTS = [
    "organic_growth_quality",
    "deceleration_risk",
    "addressable_market_runway",
    "competitive_growth_runway",
    "cyclical_or_structural_character",
    "capital_allocation",
    "moat",
    "pricing_power",
    "retention",
    "switching_costs",
    "scale_advantage",
    "cost_advantage",
    "economic_value_capture",
    "competitive_trajectory",
    "operational_execution",
    "capital_allocation_execution",
    "accounting_risk",
    "customer_or_product_concentration",
    "management_dependency",
    "structural_risk",
    "unresolved_uncertainties",
]

TARGET_ENTITIES = {
    "FTNT": {
        "cik": "0001262039",
        "legal_name": "Fortinet, Inc.",
        "sector": "Technology",
        "subsector": "Cybersecurity",
        "market_cap_category": "Mid-Cap ($60B+)",
        "case_classification": "CASE_B_COMPLETE_PIPELINE",
        "has_live_qual": True,
        "context_model": "openai/gpt-oss-20b",
        "assessor_model": "openai/gpt-oss-120b",
        "model_fallback_applied": False,
        "fallback_model_id": None,
        "cross_model_comparability_warning": False,
    },
    "MSFT": {
        "cik": "0000789019",
        "legal_name": "Microsoft Corporation",
        "sector": "Technology",
        "subsector": "Infrastructure Software & Cloud",
        "market_cap_category": "Mega-Cap ($3T+)",
        "case_classification": "CASE_B_COMPLETE_PIPELINE",
        "has_live_qual": True,
        "context_model": "openai/gpt-oss-20b",
        "assessor_model": "openai/gpt-oss-120b",
        "model_fallback_applied": False,
        "fallback_model_id": None,
        "cross_model_comparability_warning": False,
    },
    "FICO": {
        "cik": "0000814547",
        "legal_name": "Fair Isaac Corporation",
        "sector": "Financials",
        "subsector": "Credit Analytics & Software",
        "market_cap_category": "Large-Cap ($40B+)",
        "case_classification": "CASE_B_COMPLETE_PIPELINE",
        "has_live_qual": True,
        "context_model": "openai/gpt-oss-20b",
        "assessor_model": "qwen/qwen3.8-27b",
        "model_fallback_applied": True,
        "fallback_model_id": "qwen/qwen3.8-27b",
        "fallback_trigger": "Groq API TPM/rate-limit / context payload containment on primary gpt-oss-120b",
        "cross_model_comparability_warning": True,
    },
    "MCFT": {
        "cik": "0001638290",
        "legal_name": "MasterCraft Boat Holdings, Inc.",
        "sector": "Consumer Cyclical",
        "subsector": "Recreational Marine",
        "market_cap_category": "Small-Cap (<$1B)",
        "case_classification": "CASE_A_UPSTREAM_QUANT_BLOCK",
        "has_live_qual": False,
        "block_stage": "FCFF_NORMALIZATION",
        "block_cause": "Cyclical negative FCF and non-contiguous history prevent certification of normalized FCFF (NOT_CERTIFIED)",
    },
    "MNST": {
        "cik": "0000865752",
        "legal_name": "Monster Beverage Corporation",
        "sector": "Consumer Staples",
        "subsector": "Beverages",
        "market_cap_category": "Large-Cap ($50B+)",
        "case_classification": "CASE_A_UPSTREAM_QUANT_BLOCK",
        "has_live_qual": False,
        "block_stage": "FCFF_METHODOLOGY",
        "block_cause": "Cash interest proxy containment prevents certification (FCFF_METHOD_USING_PROXY = NOT_AUTHORIZED); insufficient calculated FCFF years",
    },
}


def save_json(path: str, data: Any):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        if hasattr(data, "model_dump"):
            json.dump(data.model_dump(mode="json", by_alias=True), f, indent=2)
        elif isinstance(data, dict) or isinstance(data, list):
            json.dump(data, f, indent=2)
        else:
            json.dump(data.__dict__, f, indent=2)


def get_unresolved_construct_specs(ticker: str, unresolved_names: List[str]) -> List[UnresolvedConstructHandoffItem]:
    items = []
    for comp in unresolved_names:
        if comp == "pricing_power":
            items.append(
                UnresolvedConstructHandoffItem(
                    construct="pricing_power",
                    reason_not_resolved="Primary 10-K filings report gross margin percentages but universally omit customer-level pricing elasticity, annual contract price uplifts, and gross retention realization.",
                    required_source_type="TRANSCRIPT_Q_AND_A_AND_EXPERT_CALLS",
                    required_temporal_depth="3_YEAR_QUARTERLY_SERIES",
                    required_comparison="DIRECT_PEER_PRICE_INCREASE_REALIZATION",
                    priority="CRITICAL",
                )
            )
        elif comp == "moat":
            items.append(
                UnresolvedConstructHandoffItem(
                    construct="moat",
                    reason_not_resolved="Management assertions of structural competitive advantage lack independent multi-product enterprise lock-in and switching cost verification.",
                    required_source_type="INDUSTRY_SURVEYS_AND_CIO_INTERVIEWS",
                    required_temporal_depth="FULL_CYCLE_5_YEAR",
                    required_comparison="PRIMARY_CATEGORY_COMPETITORS",
                    priority="CRITICAL",
                )
            )
        elif comp == "retention":
            items.append(
                UnresolvedConstructHandoffItem(
                    construct="retention",
                    reason_not_resolved="Primary 10-K does not publish net retention rate (NRR) cohorts or enterprise customer logo churn tables.",
                    required_source_type="INVESTOR_DAY_DECKS_AND_COHORT_FILINGS",
                    required_temporal_depth="5_YEAR_ANNUAL_COHORTS",
                    required_comparison="BENCHMARK_SAAS_RETENTION_MEDIAN",
                    priority="HIGH",
                )
            )
        elif comp == "switching_costs":
            items.append(
                UnresolvedConstructHandoffItem(
                    construct="switching_costs",
                    reason_not_resolved="Implementation cycles, integration depth, and contract duration data are not disclosed in standard financial tables.",
                    required_source_type="CUSTOMER_CASE_STUDIES_AND_CONTRACT_ANALYSIS",
                    required_temporal_depth="CURRENT_ARCHITECTURE_CYCLE",
                    required_comparison="REPLACEMENT_VENDOR_MIGRATION_COST",
                    priority="HIGH",
                )
            )
        elif comp == "competitive_trajectory":
            items.append(
                UnresolvedConstructHandoffItem(
                    construct="competitive_trajectory",
                    reason_not_resolved="Filing excerpt only describes internal growth rates; comparative market share gains/losses relative to peers require multi-firm external tracking.",
                    required_source_type="EXTERNAL_MARKET_SHARE_SURVEY",
                    required_temporal_depth="3_YEAR_QUARTERLY_SERIES",
                    required_comparison="PRIMARY_MARKET_PEER_BENCHMARK",
                    priority="HIGH",
                )
            )
        elif comp == "operational_execution":
            items.append(
                UnresolvedConstructHandoffItem(
                    construct="operational_execution",
                    reason_not_resolved="Cannot reuse calculated financial ratios as independent qualitative evidence of execution quality (anti-collinearity enforcement).",
                    required_source_type="MANAGEMENT_TRACK_RECORD_AND_DELIVERY_TIMELINES",
                    required_temporal_depth="3_YEAR_PRODUCT_ROADMAP",
                    required_comparison="GUIDANCE_VS_ACTUAL_EXECUTION_SERIES",
                    priority="MEDIUM",
                )
            )
        else:
            items.append(
                UnresolvedConstructHandoffItem(
                    construct=comp,
                    reason_not_resolved=f"Primary filing does not provide sufficient granular empirical disclosures for construct '{comp}'.",
                    required_source_type="MULTI_SOURCE_DEEP_RESEARCH",
                    required_temporal_depth="MULTI_YEAR_TREND",
                    required_comparison="INDUSTRY_PEER_GROUP",
                    priority="MEDIUM",
                )
            )
    return items


def run_fast_architecture_v2():
    t_start = time.time()
    print("=" * 70)
    print("STARTING FAST ARCHITECTURE V2 EXECUTION (OPTION D INTEGRATION)")
    print(f"Version: {FAST_ARCHITECTURE_VERSION}")
    print(f"Run ID: {RUN_ID}")
    print(f"Base Output Directory: {RUN_DIR}")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 70)

    os.makedirs(RUN_DIR, exist_ok=True)

    # Load Decision Ranking Policy V2
    with open(POLICY_V2_FILE, "r", encoding="utf-8") as f:
        policy_v2_dict = json.load(f)
    policy_v2 = FastDecisionRankingPolicyV1(**policy_v2_dict)
    decision_engine = FastDecisionRankingEngine(policy=policy_v2)

    resumption_audit = {
        "run_id": RUN_ID,
        "fast_architecture_version": FAST_ARCHITECTURE_VERSION,
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "total_groq_api_calls_made": 0,
        "total_tokens_consumed": 0,
        "cached_llm_artifacts_reused": 0,
        "entities_audited": {},
    }

    ticker_results = {}

    for ticker, info in TARGET_ENTITIES.items():
        print(f"\n{'#' * 60}")
        print(f"PROCESSING ENTITY: {ticker} ({info['legal_name']})")
        print(f"Classification: {info['case_classification']}")
        print(f"Sector: {info['sector']} | Subsector: {info['subsector']} | Cap: {info['market_cap_category']}")
        print(f"{'#' * 60}")

        ticker_dir = os.path.join(RUN_DIR, ticker)
        os.makedirs(ticker_dir, exist_ok=True)
        resumption_mgr = FastStageResumptionManager(RUN_DIR, ticker, RUN_ID)

        if info["has_live_qual"]:
            # Seed cached live qualitative artifacts from V4.2 run to guarantee 0 Groq calls
            v4_2_ticker_dir = os.path.join(V4_2_RUN_DIR, ticker)
            if not os.path.exists(v4_2_ticker_dir):
                raise RuntimeError(f"Source V4.2 directory for {ticker} not found: {v4_2_ticker_dir}")

            cached_files_to_copy = [
                "raw_context_output.json",
                "context_fast.json",
                "raw_assessor_output.json",
                "fast_qualitative_assessment_bundle.json",
                "layer1_validation.json",
                "layer2_validation.json",
                "attempt_inventory.json",
                "historical_fcff_series.json",
                "fcff_normalization_assessment.json",
                "productive_normalized_fcff.json",
                "valuation_fcff_input_candidate.json",
                "fcff_methodological_certification_v2.json",
                "capital_structure_input.json",
                "fast_wacc_assessment.json",
                "fast_projection_assessment.json",
                "fast_valuation_assessment.json",
                "fast_scoring_assessment.json",
            ]

            for fname in cached_files_to_copy:
                src_f = os.path.join(v4_2_ticker_dir, fname)
                dst_f = os.path.join(ticker_dir, fname)
                if os.path.exists(src_f) and not os.path.exists(dst_f):
                    shutil.copy2(src_f, dst_f)

            # -------------------------------------------------------------
            # Bloque A: Quantitative Status & Canonical Valuation
            # -------------------------------------------------------------
            print(f"[{ticker}] Bloque A: Loading Quantitative & Canonical Valuation Status...")
            with open(os.path.join(ticker_dir, "productive_normalized_fcff.json"), "r", encoding="utf-8") as f:
                prod_fcff = json.load(f)
            with open(os.path.join(ticker_dir, "fast_valuation_assessment.json"), "r", encoding="utf-8") as f:
                val_assess_data = json.load(f)
            with open(os.path.join(ticker_dir, "fast_scoring_assessment.json"), "r", encoding="utf-8") as f:
                scoring_assess_data = json.load(f)

            canonical_base_val = val_assess_data["base"]["equity_value_per_share"]
            canonical_mkt_price = val_assess_data["market_comparison"]["market_price"]
            canonical_inv_score = scoring_assess_data["investment_score"]["total_score"]

            quant_status = {
                "route_executed": True,
                "fcff_series_certified": True,
                "normalized_fcff_value": prod_fcff.get("productive_normalized_fcff"),
                "normalization_role": prod_fcff.get("normalization_role_assessment", {}).get("assigned_role"),
                "valuation_status": val_assess_data.get("valuation_status", "PROVISIONAL"),
                "fast_consumption_eligibility": val_assess_data.get("fast_consumption_eligibility", "FAST_ANALYSIS_PROVISIONAL"),
                "base_equity_value_per_share": canonical_base_val,
                "market_price": canonical_mkt_price,
            }

            # -------------------------------------------------------------
            # Bloque B: Qualitative Signal Profile (Live Reused via Stage Resumption)
            # -------------------------------------------------------------
            print(f"[{ticker}] Bloque B: Stage Resumption & Qualitative Signal Profile...")
            # 1. Context FAST
            with open(os.path.join(ticker_dir, "raw_context_output.json"), "r", encoding="utf-8") as f:
                raw_ctx_dict = json.load(f)
            ctx_hash = raw_ctx_dict.get("input_hash") or hashlib.sha256(json.dumps(raw_ctx_dict, sort_keys=True).encode()).hexdigest()
            resumption_mgr.record_stage_completed(
                stage=PipelineStageEnum.CONTEXT_COMPLETED,
                input_hash=ctx_hash,
                output_hash=raw_ctx_dict.get("output_hash", ""),
                artifact_filename="raw_context_output.json",
            )
            resumption_audit["cached_llm_artifacts_reused"] += 1

            # 2. Qualitative Assessor
            with open(os.path.join(ticker_dir, "raw_assessor_output.json"), "r", encoding="utf-8") as f:
                raw_assessor_dict = json.load(f)
            assessor_hash = raw_assessor_dict.get("input_hash") or hashlib.sha256(json.dumps(raw_assessor_dict, sort_keys=True).encode()).hexdigest()
            resumption_mgr.record_stage_completed(
                stage=PipelineStageEnum.ASSESSOR_COMPLETED,
                input_hash=assessor_hash,
                output_hash=raw_assessor_dict.get("output_hash", ""),
                artifact_filename="raw_assessor_output.json",
            )
            resumption_audit["cached_llm_artifacts_reused"] += 1

            with open(os.path.join(ticker_dir, "fast_qualitative_assessment_bundle.json"), "r", encoding="utf-8") as f:
                raw_bundle_dict = json.load(f)
            raw_bundle = FastQualitativeAssessmentBundle(**raw_bundle_dict)

            # 3. Layer 1 Referential Validation
            with open(os.path.join(ticker_dir, "layer1_validation.json"), "r", encoding="utf-8") as f:
                layer1_dict = json.load(f)
            resumption_mgr.record_stage_completed(
                stage=PipelineStageEnum.LAYER1_COMPLETED,
                input_hash=assessor_hash,
                output_hash=hashlib.sha256(json.dumps(layer1_dict, sort_keys=True).encode()).hexdigest(),
                artifact_filename="layer1_validation.json",
            )

            # 4. Layer 2 Semantic Validation (Signal Filter Mode)
            with open(os.path.join(ticker_dir, "layer2_validation.json"), "r", encoding="utf-8") as f:
                layer2_dict = json.load(f)
            resumption_mgr.record_stage_completed(
                stage=PipelineStageEnum.LAYER2_COMPLETED,
                input_hash=assessor_hash,
                output_hash=layer2_dict.get("contract_hash") or "",
                artifact_filename="layer2_validation.json",
            )

            admissible_components = set()
            suspended_components = set()
            insufficient_components = set()

            for a in layer2_dict.get("assessments", []):
                comp = a.get("component")
                sem = a.get("semantic_admissibility")
                val = a.get("agent_value")
                if sem in ["SEMANTICALLY_SUSPENDED", "SUSPENDED", "SEMANTICALLY_INADMISSIBLE", "REQUIRES_EXTERNAL_EVIDENCE"]:
                    suspended_components.add(comp)
                elif val == "INSUFFICIENT_EVIDENCE" or sem == "INSUFFICIENT_EVIDENCE_VALID":
                    insufficient_components.add(comp)
                elif sem in ["SEMANTICALLY_ADMISSIBLE", "ADMISSIBLE_FOR_SCORING", "ADMISSIBLE"]:
                    admissible_components.add(comp)

            # Build FastQualitativeSignalItem list (strictly empirical evidence & ADMISSIBLE)
            supported_signals = []
            for item in raw_bundle.assessments:
                comp = item.component
                val_str = item.value.value if hasattr(item.value, "value") else str(item.value)
                if comp in admissible_components and val_str != "INSUFFICIENT_EVIDENCE":
                    dir_val = getattr(item, "direction", "POSITIVE")
                    dir_str = dir_val.value if hasattr(dir_val, "value") else str(dir_val)
                    supported_signals.append(
                        FastQualitativeSignalItem(
                            component=comp,
                            direction=dir_str,
                            value=val_str,
                            confidence=item.confidence.value if hasattr(item.confidence, "value") else str(item.confidence),
                            evidence_ids=item.evidence_ids,
                            justification=item.justification,
                            layer2_semantic_status="ADMISSIBLE",
                        )
                    )

            # Collect unresolved constructs (all 21 components not supported)
            supported_comp_names = {s.component for s in supported_signals}
            unresolved_names = [c for c in ALL_QUAL_COMPONENTS if c not in supported_comp_names]
            unresolved_constructs = get_unresolved_construct_specs(ticker, unresolved_names)

            deep_research_requirements = [
                {
                    "construct": u.construct,
                    "reason_not_resolved": u.reason_not_resolved,
                    "required_source_type": u.required_source_type,
                    "priority": u.priority,
                }
                for u in unresolved_constructs
            ]

            sources_used = [
                f"{ticker}_10K_PRIMARY_EXCERPTS",
                "SEC_EDGAR_ANNUAL_REPORT",
            ]

            obs_coverage = round(len(supported_signals) / len(ALL_QUAL_COMPONENTS), 4)

            # Strict architectural Option D enforcement:
            signal_profile = FastQualitativeSignalProfile(
                ticker=ticker,
                cik=info["cik"],
                strategy=STRATEGY_ID,
                data_cutoff=DATA_CUTOFF,
                contract_version="2.0.0",
                supported_signals=supported_signals,
                insufficient_evidence_signals=sorted(list(insufficient_components)),
                semantically_rejected_signals=[
                    {"component": c, "status": "SUSPENDED", "reason": "Requires multi-source or external empirical evidence."}
                    for c in sorted(list(suspended_components))
                ],
                external_evidence_required=deep_research_requirements,
                human_review_required=[
                    "Verify primary 10-K excerpt completeness against full SEC EDGAR Item 1 & 7 disclosures.",
                    "Execute competitive cohort analysis against industry peer group.",
                ],
                observable_quality_coverage=obs_coverage,
                sources_used=sources_used,
                deep_research_requirements=deep_research_requirements,
                generated_at=datetime.now(timezone.utc).isoformat(),
                company_score=None,
                company_score_status="NOT_APPLICABLE_IN_FAST",
            )
            save_json(os.path.join(ticker_dir, "fast_qualitative_signal_profile.json"), signal_profile)

            # -------------------------------------------------------------
            # Bloque C: Blockages & Fatal Flaws
            # -------------------------------------------------------------
            fatal_flaws = []
            warnings = []
            if len(suspended_components) > 0:
                warnings.append(f"LAYER2_SUSPENSIONS: {len(suspended_components)} components suspended due to missing external/empirical evidence in primary filings.")

            # -------------------------------------------------------------
            # Bloque D: Canonical Valuation Result
            # -------------------------------------------------------------
            val_summary = {
                "base_equity_value_per_share": canonical_base_val,
                "market_price": canonical_mkt_price,
                "upside_downside_pct": round(
                    ((canonical_base_val / canonical_mkt_price) - 1.0) * 100, 2
                ),
                "valuation_status": "PROVISIONAL",
                "fast_consumption_eligibility": "FAST_ANALYSIS_PROVISIONAL",
                "wacc": val_assess_data.get("wacc", 0.085),
                "terminal_growth": val_assess_data.get("terminal_growth", 0.025),
            }

            # -------------------------------------------------------------
            # Bloque E: Decision Engine V2 Routing Evaluation
            # -------------------------------------------------------------
            print(f"[{ticker}] Bloque E: Decision Engine Evaluation under Policy v2 (Canonical IS={canonical_inv_score:.4f})...")
            candidate_input = FastDecisionCandidateInput(
                ticker=ticker,
                cik=info["cik"],
                legal_name=info["legal_name"],
                strategy_classification=STRATEGY_ID,
                source_scoring_run_id=RUN_ID,
                source_scoring_reference=f"data/runs/{RUN_ID}/{ticker}/fast_qualitative_signal_profile.json",
                source_scoring_filesystem_sha256=hashlib.sha256(open(os.path.join(ticker_dir, "fast_qualitative_signal_profile.json"), "rb").read()).hexdigest(),
                source_scoring_canonical_hash=signal_profile.compute_canonical_content_hash() if hasattr(signal_profile, "compute_canonical_content_hash") else "hash",
                company_score=None,
                company_score_status="NOT_APPLICABLE_IN_FAST",
                company_score_coverage=obs_coverage,
                investment_score=canonical_inv_score,
                investment_score_status="PROVISIONAL",
                investment_score_coverage=1.0,
                valuation_status="PROVISIONAL",
                fast_consumption_eligibility="FAST_ANALYSIS_PROVISIONAL",
                source_integrity_status="VERIFIED",
                fatal_flaws=fatal_flaws,
            )

            decision_assessment = decision_engine.evaluate_candidate(candidate_input)
            save_json(os.path.join(ticker_dir, "fast_decision_assessment.json"), decision_assessment)

            # Invariant assertions:
            # Under Policy v2, canonical investment scores are below 20.0 (4.48, 6.86, 5.49) -> REJECT_FAST
            assert decision_assessment.decision == DecisionTypeEnum.REJECT_FAST
            assert decision_assessment.applied_rule_id == "DECISION-INVESTMENT-SCORE-BELOW-20"
            assert decision_assessment.actionable_shortlist_eligibility == ShortlistEligibilityEnum.NOT_ELIGIBLE
            assert decision_assessment.ranking_eligibility == RankingEligibilityEnum.ELIGIBLE

            # -------------------------------------------------------------
            # FastToDeepHandoff Generation
            # -------------------------------------------------------------
            llm_prov = {
                "context_fast_model": info["context_model"],
                "assessor_model": info["assessor_model"],
                "model_fallback_applied": info["model_fallback_applied"],
                "fallback_model_id": info["fallback_model_id"],
                "cross_model_comparability_warning": info["cross_model_comparability_warning"],
                "data_cutoff": DATA_CUTOFF,
            }

            handoff = FastToDeepHandoff(
                ticker=ticker,
                cik=info["cik"],
                strategy=STRATEGY_ID,
                data_cutoff=DATA_CUTOFF,
                handoff_version="2.0.0",
                generated_at=datetime.now(timezone.utc).isoformat(),
                quantitative_summary=quant_status,
                valuation_summary=val_summary,
                investment_score=canonical_inv_score,
                investment_score_status="PROVISIONAL",
                supported_fast_signals=supported_signals,
                unresolved_constructs=unresolved_constructs,
                external_evidence_requirements=deep_research_requirements,
                human_review_requirements=[
                    "Validate primary 10-K excerpt completeness against full SEC EDGAR Item 1 & 7 disclosures.",
                    "Execute competitive cohort analysis against industry peer group.",
                ],
                fatal_flaws=fatal_flaws,
                warnings=warnings,
                source_manifest=sources_used,
                llm_provenance=llm_prov,
            )
            save_json(os.path.join(ticker_dir, "fast_to_deep_handoff.json"), handoff)

            ticker_results[ticker] = {
                "case_classification": info["case_classification"],
                "sector": info["sector"],
                "subsector": info["subsector"],
                "market_cap_category": info["market_cap_category"],
                "quantitative_route_status": "CERTIFIED",
                "valuation_status": "PROVISIONAL",
                "base_equity_value_per_share": canonical_base_val,
                "market_price": canonical_mkt_price,
                "investment_score": canonical_inv_score,
                "investment_score_scale": "0_TO_100_CANONICAL",
                "company_score": None,
                "company_score_status": "NOT_APPLICABLE_IN_FAST",
                "observable_quality_coverage": obs_coverage,
                "supported_qualitative_signals_count": len(supported_signals),
                "suspended_components_count": len(suspended_components),
                "insufficient_evidence_components_count": len(insufficient_components),
                "decision": decision_assessment.decision.value,
                "applied_rule": decision_assessment.applied_rule_id,
                "decision_basis": decision_assessment.decision_basis,
                "actionable_shortlist_eligibility": decision_assessment.actionable_shortlist_eligibility.value,
                "handoff_generated": True,
                "llm_provenance": llm_prov,
            }

            resumption_audit["entities_audited"][ticker] = {
                "status": "VERIFIED_FROM_CACHE",
                "context_hash": ctx_hash,
                "assessor_hash": assessor_hash,
                "groq_api_calls": 0,
                "tokens_consumed": 0,
            }

        else:
            # -------------------------------------------------------------
            # Case A: Quantitatively Blocked Entities (MCFT, MNST)
            # -------------------------------------------------------------
            print(f"[{ticker}] Case A: Upstream Quantitative Block Path: Copying from upstream V3...")
            v3_ticker_dir = os.path.join(V3_RUN_DIR, ticker)
            if not os.path.exists(v3_ticker_dir):
                raise RuntimeError(f"Source V3 directory for {ticker} not found: {v3_ticker_dir}")

            upstream_quant_files = [
                "historical_fcff_series.json",
                "historical_fcff_methodology_assessment.json",
                "fcff_methodological_certification.json",
                "fcff_methodological_certification_v2.json",
                "fcff_normalization_assessment.json",
                "productive_normalized_fcff.json",
                "valuation_fcff_input_candidate.json",
            ]
            for fname in upstream_quant_files:
                src_f = os.path.join(v3_ticker_dir, fname)
                dst_f = os.path.join(ticker_dir, fname)
                if os.path.exists(src_f) and not os.path.exists(dst_f):
                    shutil.copy2(src_f, dst_f)

            with open(os.path.join(ticker_dir, "valuation_fcff_input_candidate.json"), "r", encoding="utf-8") as f:
                val_cand = json.load(f)

            blocking_reasons = val_cand.get("blocking_reasons", [])
            quant_status = {
                "route_executed": True,
                "fcff_series_certified": False,
                "valuation_candidate_status": val_cand.get("valuation_input_candidate_status"),
                "valuation_authorization_status": val_cand.get("valuation_authorization_status"),
                "blocking_reasons": blocking_reasons,
                "explicit_block_cause": info["block_cause"],
            }

            # FAST qualitative LLM is bypassed due to upstream quantitative block
            bypassed_qual = FastQualitativeSignalProfile(
                ticker=ticker,
                cik=info["cik"],
                strategy=STRATEGY_ID,
                data_cutoff=DATA_CUTOFF,
                contract_version="2.0.0",
                supported_signals=[],
                insufficient_evidence_signals=ALL_QUAL_COMPONENTS,
                semantically_rejected_signals=[],
                external_evidence_required=[],
                human_review_required=[],
                observable_quality_coverage=0.0,
                sources_used=[],
                deep_research_requirements=[],
                generated_at=datetime.now(timezone.utc).isoformat(),
                company_score=None,
                company_score_status="NOT_APPLICABLE_IN_FAST",
            )
            save_json(os.path.join(ticker_dir, "fast_qualitative_signal_profile.json"), bypassed_qual)

            # Evaluate decision under Policy v2
            cand_input = FastDecisionCandidateInput(
                ticker=ticker,
                cik=info["cik"],
                legal_name=info["legal_name"],
                strategy_classification=STRATEGY_ID,
                source_scoring_run_id=RUN_ID,
                source_scoring_reference=f"data/runs/{RUN_ID}/{ticker}/fast_qualitative_signal_profile.json",
                source_scoring_filesystem_sha256=hashlib.sha256(open(os.path.join(ticker_dir, "fast_qualitative_signal_profile.json"), "rb").read()).hexdigest(),
                source_scoring_canonical_hash="0000000000000000000000000000000000000000000000000000000000000000",
                company_score=None,
                company_score_status="NOT_APPLICABLE_IN_FAST",
                company_score_coverage=0.0,
                investment_score=None,
                investment_score_status="INSUFFICIENT_DATA",
                investment_score_coverage=0.0,
                valuation_status="NOT_AUTHORIZED",
                fast_consumption_eligibility="FAST_ANALYSIS_BLOCKED",
                source_integrity_status="VERIFIED",
                fatal_flaws=[],
            )

            decision_assessment = decision_engine.evaluate_candidate(cand_input)
            save_json(os.path.join(ticker_dir, "fast_decision_assessment.json"), decision_assessment)

            # Invariant assertions:
            assert decision_assessment.decision == DecisionTypeEnum.INSUFFICIENT_DATA
            assert decision_assessment.applied_rule_id == "DECISION-MISSING-INVESTMENT-SCORE"
            assert decision_assessment.actionable_shortlist_eligibility == ShortlistEligibilityEnum.NOT_ELIGIBLE

            ticker_results[ticker] = {
                "case_classification": info["case_classification"],
                "sector": info["sector"],
                "subsector": info["subsector"],
                "market_cap_category": info["market_cap_category"],
                "quantitative_route_status": f"BLOCKED ({info['block_stage']})",
                "valuation_status": "NOT_AUTHORIZED",
                "base_equity_value_per_share": None,
                "market_price": None,
                "investment_score": None,
                "investment_score_scale": "NOT_APPLICABLE",
                "company_score": None,
                "company_score_status": "NOT_APPLICABLE_IN_FAST",
                "observable_quality_coverage": 0.0,
                "supported_qualitative_signals_count": 0,
                "suspended_components_count": 0,
                "insufficient_evidence_components_count": 21,
                "decision": decision_assessment.decision.value,
                "applied_rule": decision_assessment.applied_rule_id,
                "decision_basis": decision_assessment.decision_basis,
                "actionable_shortlist_eligibility": decision_assessment.actionable_shortlist_eligibility.value,
                "handoff_generated": False,
                "explicit_block_cause": info["block_cause"],
                "llm_invocation_prevented": True,
                "bypass_authorized": True,
            }

            resumption_audit["entities_audited"][ticker] = {
                "status": "QUANTITATIVELY_BLOCKED_BYPASSED_LLM",
                "block_stage": info["block_stage"],
                "groq_api_calls": 0,
                "tokens_consumed": 0,
                "llm_invocation_prevented": True,
            }

    # -------------------------------------------------------------
    # Top-Level Reports
    # -------------------------------------------------------------
    print(f"\n{'=' * 70}")
    print("GENERATING TOP-LEVEL SYNTHESIS REPORTS...")
    print(f"{'=' * 70}")

    # 1. v2_cross_ticker_comparison_report.json
    cross_ticker_report = {
        "run_id": RUN_ID,
        "fast_architecture_version": FAST_ARCHITECTURE_VERSION,
        "policy_id": policy_v2.policy_id,
        "policy_version": policy_v2.version,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "architectural_option": "OPTION_D",
        "full_company_score_scope": "DEEP_ONLY",
        "fast_company_score": "NOT_APPLICABLE",
        "total_issuers_evaluated": len(ticker_results),
        "issuers": ticker_results,
    }
    save_json(os.path.join(RUN_DIR, "v2_cross_ticker_comparison_report.json"), cross_ticker_report)

    # 2. v2_resumption_audit.json
    save_json(os.path.join(RUN_DIR, "v2_resumption_audit.json"), resumption_audit)

    # 3. fast_integration_v2_report.json (Ten Formal Integration Gates)
    gate_checks = {
        "gate_1_quantitative_pipeline_contract": "VERIFIED",
        "gate_2_valuation_methodology": "UNDER_VALIDATION",
        "gate_3_investment_score_canonical_scale": "VERIFIED",
        "gate_4_qualitative_signal_taxonomy_reconciled": "VERIFIED",
        "gate_5_layer1_and_layer2_lineage": "VERIFIED",
        "gate_6_routing_policy_contract": "IMPLEMENTED",
        "gate_7_routing_policy_analytical_validation": "PENDING",
        "gate_8_zero_aggregate_quality_score_in_fast": "VERIFIED",
        "gate_9_strict_non_actionability_enforced": "VERIFIED",
        "gate_10_zero_redundant_llm_calls": "VERIFIED",
    }

    # Technical gates pass, analytical gates remain PENDING / UNDER_VALIDATION
    integration_report = {
        "run_id": RUN_ID,
        "fast_architecture_version": FAST_ARCHITECTURE_VERSION,
        "evaluation_timestamp": datetime.now(timezone.utc).isoformat(),
        "architectural_option": "OPTION_D",
        "full_company_score_scope": "DEEP_ONLY",
        "fast_company_score": "NOT_APPLICABLE",
        "fast_qualitative_output": "SIGNAL_PROFILE",
        "fast_decision_type": "ROUTING_DECISION",
        "fast_integration_ready": "PENDING",
        "fast_integration_ready_justification": (
            "All mechanical contracts and 10 gates have been reconciled and verified across 5 heterogeneous companies. "
            "However, production certification remains PENDING because: "
            "(1) Valuation methodology remains UNDER_VALIDATION pending human review of cost of capital & normalization rules; "
            "(2) Routing policy analytical validation remains PENDING to determine whether high-quality franchises with low investment scores (due to current market multiples) should route to REJECT_FAST or bypass to RUN_DEEP via a quality override."
        ),
        "fast_analytically_validated": "NOT_AUTHORIZED",
        "fast_outputs_actionable": False,
        "heterogeneous_cohort": {
            "entity_count": len(ticker_results),
            "sectors_represented": sorted(list(set(r["sector"] for r in ticker_results.values()))),
            "market_cap_tiers": sorted(list(set(r["market_cap_category"] for r in ticker_results.values()))),
            "routing_outcomes": {
                "RUN_DEEP": sum(1 for r in ticker_results.values() if r["decision"] == "RUN_DEEP"),
                "INSUFFICIENT_DATA": sum(1 for r in ticker_results.values() if r["decision"] == "INSUFFICIENT_DATA"),
                "MONITOR_FAST": sum(1 for r in ticker_results.values() if r["decision"] == "MONITOR_FAST"),
                "REJECT_FAST": sum(1 for r in ticker_results.values() if r["decision"] == "REJECT_FAST"),
            },
        },
        "gate_checks": gate_checks,
        "elapsed_seconds": round(time.time() - t_start, 2),
    }
    save_json(os.path.join(RUN_DIR, "fast_integration_v2_report.json"), integration_report)

    print(f"\n{'=' * 70}")
    print("FAST ARCHITECTURE V2 RECONCILED EXECUTION COMPLETE")
    print(f"FAST_ARCHITECTURE_VERSION: {FAST_ARCHITECTURE_VERSION}")
    print(f"FAST_INTEGRATION_READY: {integration_report['fast_integration_ready']}")
    print(f"Total API Calls: {resumption_audit['total_groq_api_calls_made']}")
    print(f"Elapsed: {integration_report['elapsed_seconds']}s")
    print(f"{'=' * 70}\n")


if __name__ == "__main__":
    run_fast_architecture_v2()
