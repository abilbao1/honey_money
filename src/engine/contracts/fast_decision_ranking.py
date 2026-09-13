"""Fast Decision Engine and Ranking Contracts v1 (Mid/Large Cap).

Defines typed models, enums, policies, manifests, and validation containers for:
- Fast Decision Engine under MID_LARGE_CAP_V1 strategy.
- Analytical dispositions: RUN_DEEP, MONITOR, REJECT_FAST, INSUFFICIENT_DATA, INVALID.
- Dual output: analytical_ranking and actionable_shortlist.
- Precedence rule groups: SOURCE_INTEGRITY, FATAL_FLAW, SCORE_AVAILABILITY, SCORE_SHORT_CIRCUIT, SCORE_MATRIX.
- Strict non-authorization of trading and capital allocation.
- Invariants: exactly one terminal rule matched in terminal group, zero ticker economic logic.
"""

import hashlib
import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class DecisionTypeEnum(str, Enum):
    RUN_DEEP = "RUN_DEEP"
    MONITOR = "MONITOR"
    MONITOR_FAST = "MONITOR_FAST"
    REJECT_FAST = "REJECT_FAST"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"


class DecisionStatusEnum(str, Enum):
    FINAL = "FINAL"
    PROVISIONAL = "PROVISIONAL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"


class RankingEligibilityEnum(str, Enum):
    ELIGIBLE = "ELIGIBLE"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"


class ShortlistEligibilityEnum(str, Enum):
    ELIGIBLE = "ELIGIBLE"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"


class ShortlistStatusEnum(str, Enum):
    EMPTY_NO_ACTIONABLE_CANDIDATES = "EMPTY_NO_ACTIONABLE_CANDIDATES"
    CANDIDATES_AVAILABLE = "CANDIDATES_AVAILABLE"


class DecisionAuthorizationEnum(str, Enum):
    NOT_AUTHORIZED = "NOT_AUTHORIZED"


class RuleGroupEnum(str, Enum):
    SOURCE_INTEGRITY = "SOURCE_INTEGRITY"
    FATAL_FLAW = "FATAL_FLAW"
    SCORE_AVAILABILITY = "SCORE_AVAILABILITY"
    SCORE_SHORT_CIRCUIT = "SCORE_SHORT_CIRCUIT"
    SCORE_MATRIX = "SCORE_MATRIX"


class ReviewFlagEnum(str, Enum):
    NONE = "NONE"
    REQUIRED = "REQUIRED"


class DecisionRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_id: str
    rule_group: RuleGroupEnum
    priority: int
    terminal_rule: bool = True
    description: str
    decision_type: DecisionTypeEnum
    decision_basis: str
    min_investment_score: Optional[float] = None
    max_investment_score: Optional[float] = None
    min_company_score: Optional[float] = None
    max_company_score: Optional[float] = None
    requires_company_score_missing: bool = False
    requires_fatal_flaw_consequence: Optional[str] = None


class FastAnalyticalRankingEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    analytical_rank: int
    ticker: str
    investment_score: float
    investment_score_status: str
    investment_score_coverage: float
    company_score: Optional[float] = None
    company_score_status: str
    company_score_coverage: float
    decision: DecisionTypeEnum
    decision_status: DecisionStatusEnum
    ranking_limitations: List[str] = Field(default_factory=list)


class FastActionableShortlistEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    shortlist_rank: int
    ticker: str
    decision: DecisionTypeEnum
    investment_score: float
    investment_score_status: str
    company_score: Optional[float] = None
    company_score_status: str


class FastDecisionAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    strategy: str = "MID_LARGE_CAP_V1"

    source_scoring_run_id: str
    source_scoring_reference: str
    source_scoring_filesystem_sha256: str
    source_scoring_canonical_hash: str

    company_score: Optional[float] = None
    company_score_status: str
    company_score_coverage: float

    investment_score: Optional[float] = None
    investment_score_status: str
    investment_score_coverage: float

    valuation_status: str
    fast_consumption_eligibility: str
    source_integrity_status: str

    fatal_flaws_summary: List[Dict[str, Any]] = Field(default_factory=list)
    decision: DecisionTypeEnum
    decision_status: DecisionStatusEnum

    evaluated_rule_ids: List[str] = Field(default_factory=list)
    matched_rule_ids_in_terminal_group: List[str] = Field(default_factory=list)
    applied_rule_id: str
    applied_rule_priority: int
    decision_basis: str

    ranking_eligibility: RankingEligibilityEnum
    analytical_rank: Optional[int] = None
    ranking_limitations: List[str] = Field(default_factory=list)

    actionable_shortlist_eligibility: ShortlistEligibilityEnum
    actionable_shortlist_rank: Optional[int] = None

    review_flag: ReviewFlagEnum = ReviewFlagEnum.NONE
    trade_authorization: DecisionAuthorizationEnum = DecisionAuthorizationEnum.NOT_AUTHORIZED
    capital_allocation_authorization: DecisionAuthorizationEnum = (
        DecisionAuthorizationEnum.NOT_AUTHORIZED
    )
    recommendation_created: bool = False

    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)
    evidence_references: List[str] = Field(default_factory=list)
    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def compute_canonical_content_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_content_hash() == self.artifact_content_hash


class FastDecisionRankingReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    fast_decision_ranking_status: str = "COMPLETED"
    strategy: str = "MID_LARGE_CAP_V1"
    policy_id: str
    policy_version: str
    policy_hash: str
    manifest_reference: str
    manifest_hash: str
    entities_evaluated_count: int

    analytical_ranking: List[FastAnalyticalRankingEntry] = Field(default_factory=list)
    actionable_shortlist: List[FastActionableShortlistEntry] = Field(default_factory=list)
    shortlist_status: ShortlistStatusEnum

    assessments: Dict[str, FastDecisionAssessment] = Field(default_factory=dict)

    trade_authorization: str = "NOT_AUTHORIZED"
    capital_allocation_authorization: str = "NOT_AUTHORIZED"
    recommendation_created: bool = False

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastDecisionRankingPolicyV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str = "fast_decision_ranking_v1"
    version: str = "1.0.0"
    strategy: str = "MID_LARGE_CAP_V1"

    decision_types: List[str]
    decision_statuses: List[str]
    rule_groups_precedence: List[RuleGroupEnum]

    minimum_investment_score_coverage: float = 0.80
    investment_score_reject_threshold: float = 20.0
    investment_score_monitor_threshold: float = 40.0
    investment_score_deep_threshold: float = 70.0

    company_score_quality_thresholds: Dict[str, float]
    rules: List[DecisionRule]

    allow_ticker_economic_logic: bool = False
    allow_manual_override: bool = False
    allow_recommendation_generation: bool = False
    allow_trade_authorization: bool = False
    allow_capital_allocation_authorization: bool = False

    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastDecisionRankingEntityManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    strategy_classification: str
    scoring_assessment_reference: str
    scoring_assessment_filesystem_sha256: str
    scoring_assessment_canonical_hash: str


class FastDecisionRankingManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_id: str
    version: str = "1.0.0"
    strategy: str = "MID_LARGE_CAP_V1"
    output_run_id: str = "run_20260908_fast_decision_ranking_v1"
    source_scoring_run_id: str = "run_20260908_fast_scoring_v1_corrected"
    source_scoring_report_reference: str
    source_scoring_report_filesystem_sha256: str
    source_scoring_report_canonical_hash: str
    policy_reference: str
    policy_filesystem_sha256: str
    policy_canonical_hash: str
    entities: List[FastDecisionRankingEntityManifest]
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash
