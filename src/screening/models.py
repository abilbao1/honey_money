from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from enum import Enum

class StrategyType(Enum):
    MID_LARGE_CAP = "mid_large"
    SMALL_CAP = "small"

class DataState(Enum):
    VALID = "VALID"
    MISSING = "MISSING"
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"
    INCONSISTENT = "INCONSISTENT"
    NOT_APPLICABLE = "NOT_APPLICABLE"

class GateStatus(Enum):
    PASS = "PASS"
    FAIL_VALUE = "FAIL_VALUE"
    FAIL_MISSING_DATA = "FAIL_MISSING_DATA"
    FAIL_INSUFFICIENT_HISTORY = "FAIL_INSUFFICIENT_HISTORY"
    FAIL_INCONSISTENT_DATA = "FAIL_INCONSISTENT_DATA"
    NOT_APPLICABLE = "NOT_APPLICABLE"

class ConfidenceLevel(Enum):
    HIGH = "Alta"
    MEDIUM = "Media"
    LOW = "Baja"
    UNKNOWN = "Desconocida"

class EvaluationStatus(Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    WARNING = "WARNING"

class GroupType(Enum):
    ALL = "ALL"
    ANY = "ANY"
    NOT = "NOT"

class RuleOperator(Enum):
    GT = "GT"
    GTE = "GTE"
    LT = "LT"
    LTE = "LTE"
    EQ = "EQ"
    NE = "NE"
    IN = "IN"
    NOT_NONE = "NOT_NONE"

PERCENTAGE_FIELDS = {
    "roic_wacc_spread", "fcf_margin", "revenue_growth_yoy", "revenue_growth_ttm_yoy",
    "diluted_shares_growth_yoy", "dilution_ttm_yoy", "revenue_cagr_3y",
    "gross_profit_cagr_3y", "revenue_per_share_cagr_3y", "revenue_growth_ttm_yoy_previous_quarter_window"
}

STAGE1_FLOW_METRIC_STATUSES = (
    "VALID_REPORTED",
    "VALID_DERIVED",
    "ANNUAL_FALLBACK_AVAILABLE",
    "INSUFFICIENT_DATA",
    "INSUFFICIENT_HISTORY",
    "PERIOD_AMBIGUOUS",
    "UNIT_CONFLICT",
)

@dataclass
class AtomicRule:
    rule_id: str
    field: str
    operator: RuleOperator
    threshold: Any = None
    period: str = "TTM"
    failure_type: str = "ECONOMIC"
    failure_reason_template: str = "{field} failed"
    required_concepts: List[str] = field(default_factory=list)
    warning_only: bool = False

    def __post_init__(self):
        if self.field in PERCENTAGE_FIELDS and isinstance(self.threshold, (int, float)):
            if self.threshold > 1.0:
                raise ValueError(
                    f"Rule '{self.rule_id}' has threshold {self.threshold} for rate field '{self.field}'. "
                    f"Threshold must be in decimal form <= 1.0 (e.g. 0.12 for 12%)."
                )

@dataclass
class LogicalGroup:
    group_id: str
    group_type: GroupType
    rules: List[Any] = field(default_factory=list)
    description: str = ""

@dataclass
class RuleEvaluationResult:
    rule_id: str
    metric: str
    observed_value: Any
    threshold: Any
    period: str
    status: EvaluationStatus
    failure_reason: Optional[str] = None
    missing_data: bool = False

@dataclass
class GateEvaluationResult:
    gate_id: str
    group_type: GroupType
    status: EvaluationStatus
    satisfied_branch: Optional[str] = None
    children_results: List[Any] = field(default_factory=list)
    failure_reasons: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    insufficient_data: List[str] = field(default_factory=list)

@dataclass
class StrategyEvaluationResult:
    ticker: str
    strategy_id: str
    strategy_version: str
    strategy_config_hash: str
    filter_engine_version: str
    run_id: str
    evaluated_at: str
    overall_status: EvaluationStatus
    gate_results: Dict[str, GateEvaluationResult] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    insufficient_data: List[str] = field(default_factory=list)
    satisfied_branches: List[str] = field(default_factory=list)
    failure_reasons: List[str] = field(default_factory=list)
    metrics_used: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Candidate:
    ticker: str
    company_name: str
    market_cap: Optional[float] = 0.0 # Legacy compat
    cik: str = ""
    sic_code: str = ""
    sic_description: str = ""
    sector: str = ""
    industry: str = ""
    country: str = "USA"
    exchange: str = ""
    dual_zone_eligible: bool = False
    is_cyclical: bool = False
    strategy_id: str = ""
    strategy_version: str = ""
    run_id: str = ""
    price_effective_at: str = ""
    market_cap_effective_at: str = ""

@dataclass
class MetricsTTM:
    ticker: str
    
    # Capitalization
    price: float = 0.0
    price_effective_at: str = ""
    price_source: str = ""
    shares_outstanding_point_in_time: float = 0.0
    shares_outstanding_source_tag: str = ""
    shares_outstanding_date: str = ""
    market_cap: float = 0.0
    market_cap_effective_at: str = ""
    market_cap_source: str = ""
    market_cap_status: str = ""
    canonical_issuer_key: str = ""
    canonical_security_key: str = ""
    classes_included: List[str] = field(default_factory=list)
    class_shares: Dict[str, Optional[float]] = field(default_factory=dict)
    class_prices: Dict[str, Optional[float]] = field(default_factory=dict)
    issuer_total_shares: Optional[float] = None
    issuer_market_cap: Optional[float] = None
    market_cap_reconciliation_status: str = "NOT_POINT_IN_TIME_VERIFIED"
    shares_scope_classification: str = "MISSING_POINT_IN_TIME_SHARES"
    
    # Growth
    revenue_ttm: Optional[float] = None
    revenue_ttm_status: str = "INSUFFICIENT_DATA"
    revenue_latest_annual: Optional[float] = None
    revenue_latest_annual_status: str = "INSUFFICIENT_DATA"
    revenue_ttm_prior: Optional[float] = None
    revenue_growth_ttm_yoy: Optional[float] = None
    revenue_quarters_current_count: int = 0
    revenue_quarters_prior_count: int = 0
    revenue_gate_status: GateStatus = GateStatus.NOT_APPLICABLE
    revenue_data_confidence: ConfidenceLevel = ConfidenceLevel.UNKNOWN
    
    # Dilution
    diluted_shares_ttm: Optional[float] = None
    diluted_shares_ttm_prior: Optional[float] = None
    dilution_ttm_yoy: Optional[float] = None
    dilution_quarters_current_count: int = 0
    dilution_quarters_prior_count: int = 0
    dilution_gate_status: GateStatus = GateStatus.NOT_APPLICABLE
    dilution_data_confidence: ConfidenceLevel = ConfidenceLevel.UNKNOWN
    
    # Solvency
    ebitda_ttm: Optional[float] = None
    total_financial_debt: Optional[float] = None
    debt_assumed_zero: bool = False
    debt_assumption_reason: str = ""
    cash_and_equivalents: Optional[float] = None
    short_term_investments: Optional[float] = None
    net_debt: Optional[float] = None
    net_debt_to_ebitda: Optional[float] = None
    
    average_quarterly_burn: Optional[float] = None
    valid_burn_quarters: int = 0
    cash_runway_months: Optional[float] = None
    
    solvency_branch: str = ""
    solvency_gate_status: GateStatus = GateStatus.NOT_APPLICABLE
    debt_data_confidence: ConfidenceLevel = ConfidenceLevel.UNKNOWN
    runway_data_confidence: ConfidenceLevel = ConfidenceLevel.UNKNOWN
    
    # Liquidity
    adv_20d: Optional[float] = None
    liquidity_alert: str = "Unknown"
    
    # Data Quality Overall
    data_confidence: ConfidenceLevel = ConfidenceLevel.UNKNOWN
    
    # Sector Specific
    provision_for_credit_losses_ttm: Optional[float] = None
    loans_and_leases: Optional[float] = None
    noninterest_expense_ttm: Optional[float] = None
    noninterest_income_ttm: Optional[float] = None
    interest_income_ttm: Optional[float] = None
    tbv_per_share_growth_yoy: Optional[float] = None
    efficiency_ratio_ttm: Optional[float] = None
    provision_to_loans: Optional[float] = None
    
    incurred_claims_ttm: Optional[float] = None
    premiums_earned_ttm: Optional[float] = None
    combined_ratio_ttm: Optional[float] = None
    
    rnd_ttm: Optional[float] = None
    rnd_ttm_prior: Optional[float] = None
    rnd_growth_ttm_yoy: Optional[float] = None
    cash_from_financing_ttm: Optional[float] = None
    financing_cash_per_new_share: Optional[float] = None

    
    # Cyclical Normalization (Mining/Energy/Utilities)
    normalized_ebitda: Optional[float] = None
    normalized_fcf: Optional[float] = None
    normalized_revenue: Optional[float] = None

    missing_fields: List[str] = field(default_factory=list)
    insufficient_history_fields: List[str] = field(default_factory=list)
    inconsistent_fields: List[str] = field(default_factory=list)
    calculation_warnings: List[str] = field(default_factory=list)
    source_tags: List[str] = field(default_factory=list)

    # --- Base components for validation ---
    nopat: Optional[float] = None
    invested_capital: Optional[float] = None
    gross_profit_ttm: Optional[float] = None
    operating_income_ttm: Optional[float] = None
    operating_income_ttm_status: str = "INSUFFICIENT_DATA"
    operating_income_latest_annual: Optional[float] = None
    operating_income_latest_annual_status: str = "INSUFFICIENT_DATA"
    stock_based_compensation_ttm: Optional[float] = None
    ttm_net_income: Optional[float] = None
    
    # --- Legacy fields for Mid/Large Cap ---
    revenue_growth_yoy: Optional[float] = None
    revenue_cagr_3y: Optional[float] = None
    roic: Optional[float] = None
    wacc: Optional[float] = None
    roic_wacc_spread: Optional[float] = None
    fcf_margin: Optional[float] = None
    fcf_share_cagr_3y: Optional[float] = None
    is_turnaround: bool = False
    diluted_shares_growth_yoy: Optional[float] = None
    ttm_fcf: Optional[float] = None
    ttm_net_income: Optional[float] = None
    gross_profit_ttm: Optional[float] = None

    # --- New Metrics for Layer 1 Gates v2 ---
    revenue_growth_ttm_yoy_previous_quarter_window: Optional[float] = None
    revenue_per_share_cagr_3y: Optional[float] = None
    gross_profit_cagr_3y: Optional[float] = None
    roic_historical_observations: List[Any] = field(default_factory=list)
    roic_historical_stability: Optional[bool] = None
    cash_burning: Optional[bool] = None
    recent_negative_fcf_quarters: int = 0
    negative_fcf_quarters: int = 0
    cash_runway_status: EvaluationStatus = EvaluationStatus.NOT_APPLICABLE
    cyclical_normalization_required: bool = False

@dataclass
class ScreeningResult:
    candidate: Candidate
    metrics: MetricsTTM
    
    # Result
    passed_fundamental_filter: bool = False
    failure_type: str = "" # ECONOMIC or DATA_QUALITY
    failure_reasons: List[str] = field(default_factory=list)
    borderline_flags: List[str] = field(default_factory=list)
    selected_top_50: bool = False
    candidate_selection_status: str = ""
    
    # Valuation
    enterprise_value: Optional[float] = None
    ev_sales: Optional[float] = None
    ev_ebitda: Optional[float] = None
    ev_fcf: Optional[float] = None
    ev_gross_profit: Optional[float] = None
    forward_pe: Optional[float] = None
    peg_ratio: Optional[float] = None
    p_fcf: Optional[float] = None
    p_s: Optional[float] = None
    trailing_pe: Optional[float] = None
    
    primary_valuation_metric: str = ""
    primary_valuation_value: Optional[float] = None
    valuation_metrics_available: List[str] = field(default_factory=list)
    valuation_score: float = 0.0
    valuation_confidence: ConfidenceLevel = ConfidenceLevel.UNKNOWN
    valuation_rank: int = 0
    
    # HVS (Small Cap)
    cohort: str = ""
    cohort_borderline: bool = False
    ev_clamped: bool = False
    hvs_score: float = 0.0
    fcf_yield: Optional[float] = None
    ebitda_yield: Optional[float] = None
    gp_yield: Optional[float] = None
    growth_adj_sales_yield: Optional[float] = None
    forward_yield: Optional[float] = None
    
    # Legacy
    passed_quality: bool = False
    passed_valuation: bool = False
    quality_score: float = 0.0
    reasons_failed: List[str] = field(default_factory=list)
    data_warnings: List[str] = field(default_factory=list)
    
    # Strategy Tracking
    strategy_id: str = ""
    strategy_version: str = ""
    run_id: str = ""
    strategy_evaluation: Optional[StrategyEvaluationResult] = None

