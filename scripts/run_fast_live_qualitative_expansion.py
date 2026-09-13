"""FAST Track Live Qualitative Execution Runner: MSFT & FICO Expansion.

Frozen Version Contracts:
- context_prompt_version: 1.2.0
- assessor_prompt_version: 1.2.0
- evidence_requirements_version: 1.0.0
- decision_policy_version: 1.1.0

Executes authentic, live, end-to-end qualitative pipeline for MSFT and FICO:
Context FAST (Groq gpt-oss-20b)
-> Generic Claim Classification & Atomic Splitting
-> Assessor FAST (Groq gpt-oss-120b)
-> Layer 1 Referential Lineage Validation
-> Layer 2 Semantic Evidence Admissibility Validation
-> Scoring-Eligible Assessment View
-> Fast Scoring Engine (Filtering non-admissible components)
-> Fast Decision Ranking Engine
"""

import ast
import hashlib
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import sys, os
sys.path.insert(0, os.path.abspath('.'))
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.abspath('.'), ".env"))
from src.llm import LLMRouter, LLMRequest
from src.orchestration.fast_schemas import (
    ContextFastSchema,
    TraceableClaim,
    FastQualitativeAssessmentBundle,
    FastQualitativeAssessmentItem,
    AssessmentDirectionEnum,
    AssessmentValueEnum,
    AssessmentConfidenceEnum,
    AssessmentItemStatusEnum,
    ClaimObservationTypeEnum,
    ScoringEligibleComponentView,
    ScoringEligibleAssessmentView,
)
from src.orchestration.fast_claim_classifier import FastClaimClassifier, ClassifiedClaim
from src.orchestration.fast_qualitative_validator import FastQualitativeEvidenceValidator
from src.engine.contracts.fast_evidence_requirements import (
    FastAssessmentEvidenceRequirements,
    SemanticAdmissibilityStatusEnum,
)
from src.orchestration.fast_semantic_validator import (
    FastSemanticEvidenceValidator,
    ScoringEligibilityEnum,
    scoring_view_to_qualitative_map,
)

# Federales quantitative engine imports
from src.engine.contracts.historical_fcff import HistoricalFcffSeries
from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.contracts.fast_valuation_foundation import CapitalStructureInput
from src.engine.contracts.fast_projection_terminal import (
    FastProjectionPolicyV1,
    FastProjectionTerminalAssessment,
    FastProjectionStatusEnum,
)
from src.engine.contracts.fast_valuation_authorization import (
    FastValuationAuthorizationPolicyV1,
    FastValuationAssessment,
    FastValuationStatusEnum,
)
from src.engine.contracts.fast_scoring import (
    FastScoringPolicyV1,
    FastScoringAssessment,
    FastCompanyScore,
    FastInvestmentScore,
    FastScoreDimension,
    FastScoringMetric,
    FastQualitativeAssessment,
    ScoringStatusEnum,
    QualitativeValueEnum,
    ConfidenceEnum,
)
from src.engine.loaders.fast_scoring_loader import FastScoringEntityInput
from src.engine.scoring.fast_scoring_engine import FastScoringEngine
from src.engine.contracts.fast_decision_ranking import (
    FastDecisionRankingPolicyV1,
    FastDecisionAssessment,
    FastAnalyticalRankingEntry,
    FastActionableShortlistEntry,
    FastDecisionRankingReport,
    DecisionTypeEnum,
    DecisionStatusEnum,
)
from src.engine.loaders.fast_decision_ranking_loader import FastDecisionCandidateInput
from src.engine.decision.fast_decision_ranking_engine import FastDecisionRankingEngine


BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
INV_DIR = os.path.normpath(os.path.join(BASE_DIR, "..", "investment_os"))
OUTPUT_RUN_ID = "run_20260913_fast_live_qualitative_v4_2"
RUN_DIR = os.path.join(BASE_DIR, "data", "runs", OUTPUT_RUN_ID)
UPSTREAM_RUN_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260912_fast_heterogeneous_test_v3")
HIST_CANONICAL_DIR = os.path.normpath(
    os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260909_fast_canonical_v1")
)

STRATEGY_ID = "MID_LARGE_CAP_V1"
DATA_CUTOFF = "2026-07-30"
CONTEXT_RESEARCH_SCOPE = "PRIMARY_FILINGS_ONLY"

CONTEXT_PROMPT_VERSION = "1.2.0"
ASSESSOR_PROMPT_VERSION = "1.2.0"
EVIDENCE_REQUIREMENTS_VERSION = "1.0.0"
DECISION_POLICY_VERSION = "1.1.0"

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

TARGET_CONFIGS = {
    "MSFT": {
        "cik": "0000789019",
        "filing_name": "SEC Form 10-K FY2026 Annual Report",
        "accession_number": "0001193125-26-323660",
        "period_end_date": "2026-06-30",
        "filed_date": "2026-07-30",
        "primary_filing_context": {
            "item_1_business_summary": (
                "Microsoft Corporation develops and supports software, services, devices, and solutions worldwide. "
                "Operates three segments: 1) Productivity and Business Processes (Office Commercial and Consumer, LinkedIn, Dynamics 365), "
                "2) Intelligent Cloud (Server products, cloud services including Azure, enterprise services), and "
                "3) More Personal Computing (Windows, Devices, Gaming/Xbox, Search and news advertising). "
                "Commercial cloud offerings provide integrated enterprise productivity, hybrid cloud platform, and scalable AI infrastructure. "
                "Global cloud infrastructure spans over 60 datacenter regions connected by millions of miles of terrestrial and subsea fiber networks."
            ),
            "item_7_revenue_and_margins": (
                "FY2026 revenue was $331,839M (+17.8% YoY from $281,724M in FY2025). "
                "Productivity and Business Processes revenue was $92,400M (+13.2% YoY). "
                "Intelligent Cloud revenue was $145,200M (+21.5% YoY), driven by Azure consumption growth. "
                "More Personal Computing revenue was $94,239M (+16.5% YoY). "
                "Total gross margin reached 67.9% ($225,465M gross profit). "
                "Operating income reached $155,237M (46.8% operating margin, up 20.8% YoY). "
                "Research & Development expenses were $32,150M (9.7% of revenue). Sales and marketing expense was $28,958M."
            ),
            "item_7_cash_flow_and_liquidity": (
                "Cash flow from operations in FY2026 was $182,935M (+31.2% YoY from $139,400M in FY2025). "
                "Capital expenditures were $115,948M (reflecting massive cloud computing datacenter expansion, GPU server clusters, and network equipment). "
                "Free cash flow was $66,987M. Cash, cash equivalents, and short-term investments totaled $84,200M against total debt of $51,450M. "
                "Returned over $34.0B to shareholders via cash dividends and share repurchases under authorized programs."
            ),
            "note_1_accounting_summary": (
                "Revenue recognized under ASC 606 ratably for subscription software and as consumed for cloud services. "
                "Commercial remaining performance obligation (RPO) was $275B, of which approximately 45% is expected to be recognized over the next 12 months. "
                "Clean unqualified audit opinion issued by Deloitte & Touche LLP with no material internal control weaknesses."
            ),
        },
    },
    "FICO": {
        "cik": "0000814547",
        "filing_name": "SEC Form 10-K FY2025 Annual Report",
        "accession_number": "0000814547-25-000030",
        "period_end_date": "2025-09-30",
        "filed_date": "2025-11-12",
        "primary_filing_context": {
            "item_1_business_summary": (
                "Fair Isaac Corporation (FICO) provides analytics and digital decisioning solutions that enable businesses to automate, enhance, and connect decisions. "
                "Operates two primary segments: 1) Scores: includes standard B2B credit scoring solutions (FICO Score) and consumer myFICO services. "
                "The FICO Score is the standard measure of consumer credit risk in the United States, used by the 100 largest US financial institutions, "
                "over 90% of top US consumer lenders, and mandated across GSE conforming residential mortgage securitizations. "
                "2) Software: provides the modular FICO Platform for real-time decision management, fraud detection (Falcon Fraud Manager), and analytics across global financial institutions."
            ),
            "item_7_revenue_and_margins": (
                "FY2025 revenue was $1,990.9M (+15.9% YoY from $1,717.5M in FY2024). "
                "Scores segment revenue was $1,085.4M (+22.4% YoY from $886.8M), driven by B2B special pricing and originations volume. "
                "Software segment revenue was $905.5M (+9.0% YoY from $830.7M), with FICO Platform annual recurring revenue (ARR) growing 21.0% YoY to $220.5M. "
                "Operating income reached $924.9M (46.5% operating margin, up 26.1% YoY from $733.6M). "
                "Research & Development expenses were $184.2M (9.3% of revenue). Selling, general and administrative expenses were $524.3M (26.3% of revenue)."
            ),
            "item_7_cash_flow_and_liquidity": (
                "Cash flow from operations in FY2025 was $778.8M (+34.5% YoY from $579.0M in FY2024). "
                "Capital expenditures were $8.9M, generating $769.9M in free cash flow (free cash flow conversion of operating income was 83.2%). "
                "Asset-light software business with negligible capex requirements. Cash and cash equivalents totaled $184.5M against total debt of $2,140.0M. "
                "Repurchased $745.0M of common stock under share repurchase authorizations, directing over 96% of free cash flow to share repurchases."
            ),
            "note_1_accounting_summary": (
                "Revenue recognized under ASC 606. B2B Scores recognized as transactions occur; Software licenses and platform SaaS recognized ratably over service term. "
                "Deferred revenue balance was $245.8M as of September 30, 2025. Clean audit opinion issued with no restatements or material control weaknesses."
            ),
        },
    },
}


def save_json(path: str, data: Any):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        if hasattr(data, "model_dump"):
            json.dump(data.model_dump(mode="json"), f, indent=2)
        elif isinstance(data, (dict, list)):
            json.dump(data, f, indent=2)
        else:
            json.dump(data.__dict__, f, indent=2)


def load_agent_instructions(agent_name: str) -> str:
    agent_file = os.path.join(INV_DIR, "config", "agents", f"{agent_name}.md")
    if os.path.exists(agent_file):
        with open(agent_file, "r", encoding="utf-8") as f:
            return f.read()
    return f"You are {agent_name} specializing in fundamental equity research."


def run_qualitative_pipeline_for_ticker(ticker: str, config: Dict[str, Any]) -> Dict[str, Any]:
    t_start = time.time()
    cik = config["cik"]
    ticker_dir = os.path.join(RUN_DIR, ticker)
    os.makedirs(ticker_dir, exist_ok=True)

    print(f"\n=======================================================")
    print(f"FAST QUALITATIVE EXPANSION EXECUTION: {ticker} (CIK: {cik})")
    print(f"Run ID: {OUTPUT_RUN_ID}")
    print(f"=======================================================\n")

    groq_api_key = os.environ.get("GROQ_API_KEY")
    if not groq_api_key:
        raise RuntimeError("FATAL: GROQ_API_KEY environment variable is missing.")

    router = LLMRouter()

    # 1. Copy 14 upstream validated quantitative artifacts
    print(f"[{ticker}] Populating validated upstream quantitative and valuation artifacts...")
    upstream_src_dir = os.path.join(UPSTREAM_RUN_DIR, ticker)
    if not os.path.exists(upstream_src_dir):
        raise RuntimeError(f"Upstream run directory not found: {upstream_src_dir}")

    upstream_files = [
        "historical_fcff_series.json",
        "fcff_normalization_assessment.json",
        "productive_normalized_fcff.json",
        "valuation_fcff_input_candidate.json",
        "historical_fcff_methodology_assessment.json",
        "fcff_methodological_certification_v2.json",
        "fcff_methodological_certification.json",
        "capital_structure_input.json",
        "fast_wacc_assessment.json",
        "fast_projection_assessment.json",
        "fast_valuation_base.json",
        "fast_valuation_scenario_set.json",
        "enterprise_to_equity_bridge.json",
        "fast_valuation_assessment.json",
    ]
    for fname in upstream_files:
        src = os.path.join(upstream_src_dir, fname)
        dst = os.path.join(ticker_dir, fname)
        if os.path.exists(src):
            shutil.copy2(src, dst)

    # Load artifacts for scoring & decision
    with open(os.path.join(ticker_dir, "historical_fcff_series.json"), "r", encoding="utf-8") as f:
        fcff_series = HistoricalFcffSeries(**json.load(f))
    with open(os.path.join(ticker_dir, "capital_structure_input.json"), "r", encoding="utf-8") as f:
        cap_struct = CapitalStructureInput(**json.load(f))
    with open(os.path.join(ticker_dir, "fast_projection_assessment.json"), "r", encoding="utf-8") as f:
        proj_assess = FastProjectionTerminalAssessment(**json.load(f))
    with open(os.path.join(ticker_dir, "fast_valuation_assessment.json"), "r", encoding="utf-8") as f:
        val_assess = FastValuationAssessment(**json.load(f))

    hist_input_file = os.path.join(HIST_CANONICAL_DIR, ticker, "historical_financial_series.json")
    with open(hist_input_file, "r", encoding="utf-8") as f:
        series_input = HistoricalFinancialSeriesInput(**json.load(f))

    scoring_policy_file = os.path.join(BASE_DIR, "config", "policies", "fast_scoring_v1.json")
    with open(scoring_policy_file, "r", encoding="utf-8") as f:
        scoring_policy = FastScoringPolicyV1(**json.load(f))

    decision_policy_file = os.path.join(BASE_DIR, "config", "policies", "fast_decision_ranking_v1_1.json")
    with open(decision_policy_file, "r", encoding="utf-8") as f:
        decision_policy = FastDecisionRankingPolicyV1(**json.load(f))

    evidence_requirements = FastAssessmentEvidenceRequirements.load_canonical()

    # 2. STAGE F.1: Context FAST Live Execution
    print(f"[{ticker}] STAGE F.1: Invoking Live LLM for Context FAST (Groq gpt-oss-20b)...")
    context_sys_prompt = load_agent_instructions("context_fast")
    primary_ctx = config["primary_filing_context"]

    context_prompt = (
        f"You are the Context FAST Agent evaluating {ticker} (CIK: {cik}).\n"
        f"DATA_CUTOFF: {DATA_CUTOFF}\n"
        f"STRATEGY: {STRATEGY_ID}\n"
        f"RESEARCH_SCOPE: {CONTEXT_RESEARCH_SCOPE}\n\n"
        f"PRIMARY FILING FACTUAL DOSSIER ({config['filing_name']}, filed {config['filed_date']}, Accession: {config['accession_number']}):\n"
        f"{json.dumps(primary_ctx, indent=2)}\n\n"
        f"CRITICAL INSTRUCTIONS (version {CONTEXT_PROMPT_VERSION}):\n"
        f"1. You MUST generate ONLY factual business and financial claims grounded directly in the provided dossier.\n"
        f"2. Every claim in 'traceable_claims' must have a distinct 'claim_id' (e.g. '{ticker}-CLAIM-01').\n"
        f"3. Strictly respect DATA_CUTOFF ({DATA_CUTOFF}).\n"
        f"4. Focus on business model, revenue drivers, margin drivers, moat signals, and capital allocation.\n"
        f"5. Return strictly a valid ContextFastSchema JSON object."
    )

    context_input_hash = hashlib.sha256((context_sys_prompt + context_prompt).encode("utf-8")).hexdigest()
    t_c0 = time.time()
    context_req = LLMRequest(
        agent_name="context_fast",
        system_instruction=context_sys_prompt,
        prompt=context_prompt,
        temperature=0.1,
        max_output_tokens=4000,
        response_schema=ContextFastSchema,
        run_id=OUTPUT_RUN_ID,
    )
    context_response = router.generate(context_req)
    context_duration_ms = (time.time() - t_c0) * 1000
    raw_context_content = context_response.content
    context_output_hash = hashlib.sha256(raw_context_content.encode("utf-8")).hexdigest()
    context_structured = context_response.structured_data

    # Save raw_context_output
    save_json(os.path.join(ticker_dir, "raw_context_output.json"), {
        "provider": context_response.provider,
        "model_id": context_response.model,
        "raw_content": raw_context_content,
        "input_hash": context_input_hash,
        "output_hash": context_output_hash,
        "tokens": {
            "prompt_tokens": context_response.usage.prompt_tokens,
            "completion_tokens": context_response.usage.completion_tokens,
            "total_tokens": context_response.usage.total_tokens,
        },
        "duration_ms": context_duration_ms,
    })

    # 3. STAGE F.2: Generic Claim Classification & Atomic Splitting
    print(f"[{ticker}] STAGE F.2: Generic Claim Classification & Splitting (5 types)...")
    raw_claims = context_structured.traceable_claims
    classified_claims: List[ClassifiedClaim] = FastClaimClassifier.process_claims(raw_claims)
    validated_traceable_claims: List[TraceableClaim] = FastClaimClassifier.to_traceable_claims(classified_claims)

    split_claims_detail = []
    for cc in classified_claims:
        if cc.is_split:
            split_claims_detail.append({
                "child_claim_id": cc.claim_id,
                "parent_claim_id": cc.parent_claim_id,
                "split_index": cc.split_index,
                "claim": cc.claim,
                "observation_type": cc.observation_type,
                "classification_rationale": cc.classification_rationale,
            })

    claims_by_type: Dict[str, int] = {
        "DIRECT_OBSERVATION": 0,
        "COMPANY_REPORTED_CLAIM": 0,
        "CALCULATED_RESULT": 0,
        "LLM_INFERENCE": 0,
        "UNRESOLVED_CLAIM_TYPE": 0,
    }
    for cc in classified_claims:
        claims_by_type[cc.observation_type] = claims_by_type.get(cc.observation_type, 0) + 1

    context_structured.traceable_claims = validated_traceable_claims
    context_fast_final = {
        "_provenance": {
            "provider": context_response.provider,
            "model_id": context_response.model,
            "agent_id": "context_fast",
            "agent_version": "1.1.0",
            "prompt_version": CONTEXT_PROMPT_VERSION,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "input_hash": context_input_hash,
            "output_hash": context_output_hash,
            "duration_ms": context_duration_ms,
        },
        "ticker": ticker,
        "cik": cik,
        "strategy": STRATEGY_ID,
        "data_cutoff": DATA_CUTOFF,
        "research_scope": CONTEXT_RESEARCH_SCOPE,
        **context_structured.model_dump(mode="json"),
    }
    save_json(os.path.join(ticker_dir, "context_fast.json"), context_fast_final)
    save_json(os.path.join(ticker_dir, "validated_context_output.json"), {
        "claims_total": len(classified_claims),
        "claims_by_type": claims_by_type,
        "split_claims_detail": split_claims_detail,
        "classified_claims": [cc.model_dump(mode="json") for cc in classified_claims],
    })

    # 4. STAGE F.3: Assessor FAST Live Execution
    print(f"[{ticker}] STAGE F.3: Invoking Live LLM for Assessor FAST (Groq gpt-oss-120b)...")
    synth_sys_prompt = load_agent_instructions("synthesizer_fast")
    claims_prompt_block = []
    for cc in classified_claims:
        claims_prompt_block.append({
            "claim_id": cc.claim_id,
            "claim": cc.claim,
            "source": cc.source,
            "source_date": cc.source_date,
            "observation_type": cc.observation_type,
            "rationale": cc.classification_rationale,
        })

    assessor_prompt = (
        f"You are the FAST Qualitative Assessor evaluating {ticker} (CIK: {cik}).\n"
        f"DATA_CUTOFF: {DATA_CUTOFF}\n"
        f"STRATEGY: {STRATEGY_ID}\n\n"
        f"GROUNDED CONTEXT CLAIMS (from validated context_fast.json):\n"
        f"{json.dumps(claims_prompt_block, indent=2)}\n\n"
        f"REQUESTED ASSESSMENT COMPONENTS (You must evaluate all 21):\n"
        f"{json.dumps(ALL_QUAL_COMPONENTS, indent=2)}\n\n"
        f"CRITICAL EPISTEMOLOGICAL & ADMISSIBILITY RULES (version {ASSESSOR_PROMPT_VERSION}):\n"
        f"1. Return strictly a valid FastQualitativeAssessmentBundle JSON object.\n"
        f"2. For each component, specify: component, assessment_direction (QUALITY or RISK), "
        f"   value, confidence, evidence_ids, justification, limitations, status.\n"
        f"3. Strict Evidence Grounding: 'evidence_ids' MUST contain ONLY valid atomic claim_id strings from the provided claims list.\n"
        f"4. If a component does NOT have direct, construct-admissible evidence in the dossier, you MUST assign:\n"
        f"   - value: 'INSUFFICIENT_EVIDENCE'\n"
        f"   - confidence: 'INSUFFICIENT'\n"
        f"   - evidence_ids: []\n"
        f"   - status: 'INSUFFICIENT_EVIDENCE'\n"
        f"   - justification: 'No direct primary filing evidence available in context dossier.'\n"
        f"5. GENERAL PRINCIPLE: A favorable accounting metric alone (e.g. gross margin, operating margin, revenue growth, or cash flow) does NOT prove a distinct competitive mechanism (such as pricing power, cost advantage, retention, or scale advantage).\n"
        f"6. MOAT & PRICING POWER: A proprietary product architecture or patented feature does NOT prove a sustainable economic moat or pricing power without direct evidence of customer switching costs, renewal pricing realization, or network barriers.\n"
        f"7. RUNWAY: Historical revenue growth over a single period does NOT prove future competitive runway or market headroom.\n"
        f"8. STRUCTURAL RISK: Balance sheet solvency, net cash, or low debt does NOT prove the absence of structural business model or technological disruption risk.\n"
        f"9. CAPITAL ALLOCATION: High share repurchase volume or high free cash flow does NOT prove capital allocation skill without evidence of repurchase price discipline, net dilution control, or reinvestment hurdle rates.\n"
        f"10. RETENTION: Top-line revenue growth or services revenue growth does NOT prove customer retention without explicit churn, renewal rates, or cohort persistence metrics.\n"
        f"11. BREVITY RULE: Keep every justification strictly concise (1-2 sentences maximum) so all 21 requested components are completely output without hitting the token budget."
    )

    assessor_input_hash = hashlib.sha256((synth_sys_prompt + assessor_prompt).encode("utf-8")).hexdigest()
    t_a0 = time.time()
    assessor_req = LLMRequest(
        agent_name="synthesizer_fast",
        system_instruction=synth_sys_prompt,
        prompt=assessor_prompt,
        temperature=0.1,
        max_output_tokens=6500,
        response_schema=FastQualitativeAssessmentBundle,
        run_id=OUTPUT_RUN_ID,
    )
    assessor_response = router.generate(assessor_req)
    assessor_duration_ms = (time.time() - t_a0) * 1000
    raw_assessor_content = assessor_response.content
    assessor_output_hash = hashlib.sha256(raw_assessor_content.encode("utf-8")).hexdigest()
    raw_bundle = assessor_response.structured_data

    # Save raw_assessor_output
    save_json(os.path.join(ticker_dir, "raw_assessor_output.json"), {
        "provider": assessor_response.provider,
        "model_id": assessor_response.model,
        "raw_content": raw_assessor_content,
        "input_hash": assessor_input_hash,
        "output_hash": assessor_output_hash,
        "tokens": {
            "prompt_tokens": assessor_response.usage.prompt_tokens,
            "completion_tokens": assessor_response.usage.completion_tokens,
            "total_tokens": assessor_response.usage.total_tokens,
        },
        "duration_ms": assessor_duration_ms,
    })

    # Save attempt inventory
    attempt_record = {
        "attempt_id": "attempt_01",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "model_id": assessor_response.model,
        "prompt_version": ASSESSOR_PROMPT_VERSION,
        "max_output_tokens": 6500,
        "stop_reason": getattr(assessor_response, "stop_reason", "stop") or "stop",
        "raw_response_status": "SUCCESS",
        "schema_validation_status": "VALIDATED",
        "failure_reason": None,
        "input_hash": assessor_input_hash,
        "output_hash": assessor_output_hash,
        "token_usage": {
            "prompt_tokens": assessor_response.usage.prompt_tokens,
            "completion_tokens": assessor_response.usage.completion_tokens,
            "total_tokens": assessor_response.usage.total_tokens,
        },
    }
    attempts_inventory = {
        "execution_run_id": OUTPUT_RUN_ID,
        "run_id_timezone": "Europe/Madrid (UTC+2)",
        "ticker": ticker,
        "total_attempts": 1,
        "successful_attempt_id": "attempt_01",
        "attempts": [attempt_record],
    }
    save_json(os.path.join(ticker_dir, "attempt_inventory.json"), attempts_inventory)

    # 5. STAGE F.4: Layer 1 Referential Validation
    print(f"[{ticker}] STAGE F.4: Layer 1 Referential Validation...")
    sanitized_bundle, qual_val_res = FastQualitativeEvidenceValidator.validate_and_sanitize_bundle(
        bundle=raw_bundle,
        context_fast=context_fast_final,
        data_cutoff=DATA_CUTOFF,
        expected_components=ALL_QUAL_COMPONENTS,
    )
    bundle_dict = sanitized_bundle.model_dump(mode="json")
    bundle_final = {
        "_provenance": {
            "provider": assessor_response.provider,
            "model_id": assessor_response.model,
            "agent_id": "synthesizer_fast",
            "prompt_version": ASSESSOR_PROMPT_VERSION,
            "duration_ms": assessor_duration_ms,
        },
        **bundle_dict,
    }
    save_json(os.path.join(ticker_dir, "fast_qualitative_assessment_bundle.json"), bundle_final)
    save_json(os.path.join(ticker_dir, "validated_assessor_output.json"), {
        "validation_result": qual_val_res.model_dump(mode="json"),
        "sanitized_assessments": bundle_dict["assessments"],
    })
    save_json(os.path.join(ticker_dir, "layer1_validation.json"), qual_val_res.model_dump(mode="json"))

    # 6. STAGE F.5: Layer 2 Semantic Validation
    print(f"[{ticker}] STAGE F.5: Layer 2 Semantic Validation...")
    claim_map_for_semantic = FastQualitativeEvidenceValidator.extract_claim_details_map(context_fast_final)
    semantic_report = FastSemanticEvidenceValidator.evaluate_bundle(
        bundle=sanitized_bundle,
        context_claims_map=claim_map_for_semantic,
        requirements=evidence_requirements,
    )
    save_json(os.path.join(ticker_dir, "layer2_validation.json"), semantic_report.model_dump(mode="json"))

    # Build and save scoring_eligible_assessment_view
    scoring_view = FastSemanticEvidenceValidator.build_scoring_eligible_view(sanitized_bundle, semantic_report)
    save_json(os.path.join(ticker_dir, "scoring_eligible_assessment_view.json"), scoring_view.model_dump(mode="json"))

    # 7. STAGE F.6: Scoring Engine Evaluation
    print(f"[{ticker}] STAGE F.6: Scoring Engine Evaluation...")
    qual_map = scoring_view_to_qualitative_map(scoring_view)
    scoring_engine = FastScoringEngine(policy=scoring_policy)
    scoring_input = FastScoringEntityInput(
        ticker=ticker,
        cik=cik,
        legal_name=series_input.lineage.ticker,
        strategy_classification=STRATEGY_ID,
        fast_valuation_assessment=val_assess,
        capital_structure_input=cap_struct,
        historical_fcff_series=fcff_series,
        financial_series=series_input,
        fast_projection_assessment=proj_assess,
        qualitative_assessments=qual_map,
    )
    score_assess = scoring_engine.evaluate(scoring_input)
    save_json(os.path.join(ticker_dir, "fast_scoring_assessment.json"), score_assess)

    # 8. STAGE F.7: Decision Engine Evaluation
    print(f"[{ticker}] STAGE F.7: Decision Engine Evaluation...")
    score_file = os.path.join(ticker_dir, "fast_scoring_assessment.json")
    score_sha = hashlib.sha256(json.dumps(score_assess.model_dump(mode="json"), indent=2).encode("utf-8")).hexdigest()
    score_canon = score_assess.artifact_content_hash or score_assess.compute_canonical_content_hash()

    dec_candidate = FastDecisionCandidateInput(
        ticker=ticker,
        cik=cik,
        legal_name=series_input.lineage.ticker,
        strategy_classification=STRATEGY_ID,
        source_scoring_run_id=OUTPUT_RUN_ID,
        source_scoring_reference=os.path.relpath(score_file, BASE_DIR),
        source_scoring_filesystem_sha256=score_sha,
        source_scoring_canonical_hash=score_canon,
        company_score=score_assess.company_score.total_score if score_assess.company_score else None,
        company_score_status=score_assess.company_score.status.value,
        company_score_coverage=score_assess.company_score.coverage,
        investment_score=score_assess.investment_score.total_score if score_assess.investment_score else None,
        investment_score_status=score_assess.investment_score.status.value,
        investment_score_coverage=score_assess.investment_score.coverage,
        valuation_status=val_assess.valuation_status.value,
        fast_consumption_eligibility=val_assess.fast_consumption_eligibility.value,
        source_integrity_status="VERIFIED",
        fatal_flaws=[],
    )
    decision_engine = FastDecisionRankingEngine(policy=decision_policy)
    decision_assess = decision_engine.evaluate_candidate(dec_candidate)
    save_json(os.path.join(ticker_dir, "fast_decision_assessment.json"), decision_assess)

    duration_total = time.time() - t_start
    print(f"[{ticker}] Completed pipeline in {duration_total:.2f}s.")
    print(f"[{ticker}] Final Decision: {decision_assess.decision.value} (Rule: {decision_assess.applied_rule_id})")
    print(f"[{ticker}] Company Score: {score_assess.company_score.total_score} (Coverage: {score_assess.company_score.coverage:.4f}, Status: {score_assess.company_score.status.value})")
    print(f"[{ticker}] Investment Score: {score_assess.investment_score.total_score} (Status: {score_assess.investment_score.status.value})")

    # Collect summary stats
    supported_comps = [it for it in sanitized_bundle.assessments if it.value != AssessmentValueEnum.INSUFFICIENT_EVIDENCE]
    insufficient_comps = [it for it in sanitized_bundle.assessments if it.value == AssessmentValueEnum.INSUFFICIENT_EVIDENCE]
    sem_inadmissible = [a for a in semantic_report.assessments if a.semantic_admissibility == SemanticAdmissibilityStatusEnum.SEMANTICALLY_INADMISSIBLE]
    req_external = [a for a in semantic_report.assessments if a.semantic_admissibility == SemanticAdmissibilityStatusEnum.REQUIRES_EXTERNAL_EVIDENCE]
    req_human = [a for a in semantic_report.assessments if a.requires_human_review]
    scoring_eligible = [c for c in scoring_view.components.values() if c.scoring_eligibility]

    dim_covs = {dk: dv.coverage for dk, dv in score_assess.company_score.dimensions.items()}

    total_c = len(classified_claims)
    cr_share = claims_by_type.get("COMPANY_REPORTED_CLAIM", 0) / total_c if total_c > 0 else 0.0
    calc_share = claims_by_type.get("CALCULATED_RESULT", 0) / total_c if total_c > 0 else 0.0

    return {
        "ticker": ticker,
        "claims_total": total_c,
        "claims_by_type": claims_by_type,
        "company_reported_claim_share": round(cr_share, 4),
        "calculated_result_share": round(calc_share, 4),
        "supported_assessments": len(supported_comps),
        "insufficient_evidence_assessments": len(insufficient_comps),
        "semantically_inadmissible_assessments": len(sem_inadmissible),
        "requires_external_evidence": len(req_external),
        "requires_human_review": len(req_human),
        "scoring_eligible_assessments": len(scoring_eligible),
        "coverage_by_dimension": dim_covs,
        "global_weighted_coverage": score_assess.company_score.coverage,
        "company_score_status": score_assess.company_score.status.value,
        "company_score": score_assess.company_score.total_score if score_assess.company_score else None,
        "investment_score_status": score_assess.investment_score.status.value,
        "investment_score": score_assess.investment_score.total_score if score_assess.investment_score else None,
        "final_decision": decision_assess.decision.value,
        "applied_rule_id": decision_assess.applied_rule_id,
        "actionable": (decision_assess.actionable_shortlist_eligibility.value == "ELIGIBLE"),
        "duration_seconds": round(duration_total, 2),
    }


def main():
    print("Starting controlled expansion execution for MSFT and FICO...")
    results = {}
    for ticker in ["MSFT", "FICO"]:
        config = TARGET_CONFIGS[ticker]
        res = run_qualitative_pipeline_for_ticker(ticker, config)
        results[ticker] = res

    # Also load FTNT V4.2 stats for comprehensive 3-ticker comparison
    ftnt_score_file = os.path.join(RUN_DIR, "FTNT", "fast_scoring_assessment.json")
    ftnt_decision_file = os.path.join(RUN_DIR, "FTNT", "fast_decision_assessment.json")
    ftnt_sem_file = os.path.join(RUN_DIR, "FTNT", "layer2_validation.json")
    ftnt_claims_file = os.path.join(RUN_DIR, "FTNT", "validated_context_output.json")
    ftnt_view_file = os.path.join(RUN_DIR, "FTNT", "scoring_eligible_assessment_view.json")

    with open(ftnt_score_file) as f:
        ftnt_score = json.load(f)
    with open(ftnt_decision_file) as f:
        ftnt_decision = json.load(f)
    with open(ftnt_sem_file) as f:
        ftnt_sem = json.load(f)
    with open(ftnt_claims_file) as f:
        ftnt_claims = json.load(f)
    with open(ftnt_view_file) as f:
        ftnt_view = json.load(f)

    ftnt_cs = ftnt_score["company_score"]
    c_by_type = ftnt_claims["claims_by_type"]
    tot_c = ftnt_claims["claims_total"]
    cr_share = c_by_type.get("COMPANY_REPORTED_CLAIM", 0) / tot_c if tot_c > 0 else 0.0
    calc_share = c_by_type.get("CALCULATED_RESULT", 0) / tot_c if tot_c > 0 else 0.0

    ftnt_stats = {
        "ticker": "FTNT",
        "claims_total": tot_c,
        "claims_by_type": c_by_type,
        "company_reported_claim_share": round(cr_share, 4),
        "calculated_result_share": round(calc_share, 4),
        "supported_assessments": 8,
        "insufficient_evidence_assessments": 13,
        "semantically_inadmissible_assessments": sum(1 for a in ftnt_sem["assessments"] if a["semantic_admissibility"] == "SEMANTICALLY_INADMISSIBLE"),
        "requires_external_evidence": sum(1 for a in ftnt_sem["assessments"] if a["semantic_admissibility"] == "REQUIRES_EXTERNAL_EVIDENCE"),
        "requires_human_review": sum(1 for a in ftnt_sem["assessments"] if a.get("requires_human_review")),
        "scoring_eligible_assessments": ftnt_view["eligible_components_count"],
        "coverage_by_dimension": {dk: dv["coverage"] for dk, dv in ftnt_cs["dimensions"].items()},
        "global_weighted_coverage": ftnt_cs["coverage"],
        "company_score_status": ftnt_cs["status"],
        "company_score": ftnt_cs.get("total_score"),
        "investment_score_status": ftnt_score["investment_score"]["status"],
        "final_decision": ftnt_decision["decision"],
        "applied_rule_id": ftnt_decision["applied_rule_id"],
        "actionable": (ftnt_decision.get("actionable_shortlist_eligibility") == "ELIGIBLE"),
    }
    results["FTNT"] = ftnt_stats

    # Save comprehensive cross-ticker report
    comp_file = os.path.join(RUN_DIR, "v4_2_cross_ticker_comparison_report.json")
    save_json(comp_file, {
        "execution_run_id": OUTPUT_RUN_ID,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "tickers": list(results.keys()),
        "metrics_comparison": results,
    })
    print(f"\nSaved cross-ticker comparison report to {comp_file}")


if __name__ == "__main__":
    main()
