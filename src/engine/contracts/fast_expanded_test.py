"""Contracts for Fast Expanded Test v1 (10 Candidates).

Defines typed Pydantic models for:
- FastExpandedTestManifest
- FastExpandedTestEntityResult
- FastExpandedTestReport
"""

import json
import hashlib
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class BlockingStageEnum(str, Enum):
    IDENTITY = "IDENTITY"
    DATA = "DATA"
    HISTORICAL_FCFF = "HISTORICAL_FCFF"
    CERTIFICATION = "CERTIFICATION"
    NORMALIZATION = "NORMALIZATION"
    CAPITAL_STRUCTURE = "CAPITAL_STRUCTURE"
    WACC = "WACC"
    VALUATION = "VALUATION"
    COMPANY_SCORE = "COMPANY_SCORE"
    INVESTMENT_SCORE = "INVESTMENT_SCORE"
    DECISION = "DECISION"
    NONE = "NONE"


class SelectedCandidateManifestItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_position: int
    ticker: str
    cik: str
    legal_name: str
    candidate_status: str
    source_reference: str


class FastExpandedTestManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_id: str
    version: str = "1.0.0"
    source_candidate_run_id: str
    source_candidate_reference: str
    source_candidate_filesystem_sha256: str
    source_candidate_canonical_hash: str
    selection_method: str = "FIRST_10_IN_CANONICAL_CANDIDATE_ORDER"
    selected_candidates: List[SelectedCandidateManifestItem]
    pipeline_baseline_commit: str
    pipeline_baseline_tag: str
    strategy: str = "MID_LARGE_CAP_V1"
    agents_enabled: List[str] = Field(default_factory=lambda: ["context_fast", "synthesizer_fast"])
    output_run_id: str = "run_20260908_fast_expanded_test_10_candidates_v1"
    data_cutoff: str = "2026-09-08"
    started_at: str
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastExpandedTestEntityResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_position: int
    ticker: str
    cik: str
    legal_name: str
    strategy: str

    identity_status: str
    data_status: str
    agent_execution_status: str
    historical_fcff_status: str
    methodological_certification_status: str
    normalization_status: str
    valuation_candidate_status: str
    foundation_status: str
    wacc_status: str
    projection_status: str
    scenario_status: str
    valuation_status: str
    company_score_status: str
    investment_score_status: str
    decision: str
    decision_status: str
    applied_rule_id: Optional[str] = None

    normalized_fcff: Optional[float] = None
    wacc: Optional[float] = None
    valuation_range_low: Optional[float] = None
    valuation_range_mid: Optional[float] = None
    valuation_range_high: Optional[float] = None
    company_score: Optional[float] = None
    company_score_coverage: float = 0.0
    investment_score: Optional[float] = None
    investment_score_coverage: float = 0.0
    analytical_rank: Optional[int] = None
    shortlist_rank: Optional[int] = None

    first_blocking_stage: BlockingStageEnum
    blocking_reasons: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    failed_components: List[str] = Field(default_factory=list)
    source_references: Dict[str, str] = Field(default_factory=dict)
    artifact_content_hash: Optional[str] = None
    generated_at: str

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastExpandedTestReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_id: str
    manifest_id: str
    output_run_id: str
    fast_expanded_test_status: str = "COMPLETED"
    candidate_source_verified: bool = True
    selected_candidates_count: int = 10
    candidate_order_preserved: bool = True
    replacement_candidates_used: bool = False

    entities_started_count: int = 10
    entities_completed_pipeline_count: int = 0
    invalid_source_count: int = 0
    agent_failure_count: int = 0

    historical_fcff_available_count: int = 0
    methodologically_certified_count: int = 0
    normalized_fcff_available_count: int = 0
    valuation_candidate_created_count: int = 0
    wacc_available_count: int = 0
    valuation_available_count: int = 0
    company_score_available_count: int = 0
    investment_score_available_count: int = 0

    run_deep_count: int = 0
    monitor_count: int = 0
    reject_fast_count: int = 0
    insufficient_data_count: int = 0
    invalid_decision_count: int = 0

    analytical_ranking: List[Dict[str, Any]] = Field(default_factory=list)
    actionable_shortlist: List[Dict[str, Any]] = Field(default_factory=list)
    shortlist_status: str = "EMPTY_NO_ACTIONABLE_CANDIDATES"

    blocking_stage_distribution: Dict[str, int] = Field(default_factory=dict)
    blocking_reason_distribution: Dict[str, int] = Field(default_factory=dict)
    agent_token_usage: Dict[str, Any] = Field(default_factory=dict)
    agent_execution_summary: List[Dict[str, Any]] = Field(default_factory=list)
    total_execution_time: float = 0.0

    recommendation_created: bool = False
    trade_authorization: str = "NOT_AUTHORIZED"
    capital_allocation_authorization: str = "NOT_AUTHORIZED"
    deep_execution_started: bool = False
    deep_execution_status: str = "NOT_STARTED"

    entity_results: Dict[str, FastExpandedTestEntityResult] = Field(default_factory=dict)
    artifact_content_hash: Optional[str] = None
    generated_at: str

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash
