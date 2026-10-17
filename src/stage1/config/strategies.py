import typing
from enum import Enum
from dataclasses import dataclass, field
from typing import List, Dict, Any, Callable, Optional, Union
from src.stage1.config.settings import settings
from src.stage1.models import (
    GateStatus, GroupType, RuleOperator, AtomicRule, LogicalGroup,
    EvaluationStatus
)

class Operator(Enum):
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    EQ = "eq"
    NEQ = "neq"
    NOT_NONE = "not_none"
    CUSTOM = "custom"

@dataclass
class FilterRule:
    field: str
    operator: Operator
    value: Any = None
    failure_type: str = "ECONOMIC"
    failure_reason_template: str = "{field} failed"
    required_concepts: List[str] = field(default_factory=list)
    custom_eval: typing.Optional[Callable] = None

@dataclass
class StrategyConfig:
    name: str
    market_cap_rules: List[FilterRule] = field(default_factory=list)
    growth_rules: Dict[str, List[FilterRule]] = field(default_factory=dict)
    dilution_rules: Dict[str, List[FilterRule]] = field(default_factory=dict)
    solvency_rules: Dict[str, List[FilterRule]] = field(default_factory=dict)
    strategy_id: str = ""
    version: str = "1.0.0"
    root_group: Optional[LogicalGroup] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def get_required_concepts(self) -> List[str]:
        concepts = set()
        if self.root_group:
            def _collect(node):
                if isinstance(node, AtomicRule):
                    concepts.update(node.required_concepts)
                elif isinstance(node, LogicalGroup):
                    for child in node.rules:
                        _collect(child)
            _collect(self.root_group)
            
        for rules in self.market_cap_rules:
            concepts.update(rules.required_concepts)
            
        for rule_dict in [self.growth_rules, self.dilution_rules, self.solvency_rules]:
            for rules in rule_dict.values():
                for r in rules:
                    concepts.update(r.required_concepts)
        return sorted(list(concepts))

# --- Small Cap Legacy Handlers ---
def eval_revenue_gate(metrics) -> typing.Tuple[bool, str, str]:
    if metrics.revenue_gate_status != GateStatus.PASS:
        if metrics.revenue_gate_status == GateStatus.FAIL_VALUE:
            return False, "ECONOMIC", "Revenue Growth TTM YoY <= 15%"
        else:
            return False, "DATA_QUALITY", f"Revenue Gate: {metrics.revenue_gate_status.name}"
    return True, "", ""

def eval_dilution_gate(metrics) -> typing.Tuple[bool, str, str]:
    if metrics.dilution_gate_status != GateStatus.PASS:
        if metrics.dilution_gate_status == GateStatus.FAIL_VALUE:
            return False, "ECONOMIC", "Dilution TTM YoY > 6%"
        else:
            return False, "DATA_QUALITY", f"Dilution Gate: {metrics.dilution_gate_status.name}"
    return True, "", ""

def eval_solvency_gate(metrics) -> typing.Tuple[bool, str, str]:
    if metrics.solvency_gate_status != GateStatus.PASS:
        if metrics.solvency_gate_status == GateStatus.FAIL_VALUE:
            if getattr(metrics, 'solvency_branch', '') == "EBITDA_POSITIVE":
                return False, "ECONOMIC", "Net Debt / EBITDA >= 3.0x"
            elif getattr(metrics, 'solvency_branch', '') == "EBITDA_NEGATIVE_NON_BURNING":
                return False, "ECONOMIC", "Net Debt > 0 (EBITDA <= 0)"
            else:
                return False, "ECONOMIC", "Cash Runway < 18 months"
        else:
            return False, "DATA_QUALITY", f"Solvency Gate: {metrics.solvency_gate_status.name}"
    return True, "", ""

def eval_biotech_dilution(metrics) -> typing.Tuple[bool, str, str]:
    implied_price = metrics.market_cap / metrics.shares_outstanding_point_in_time if metrics.shares_outstanding_point_in_time else 0
    if metrics.financing_cash_per_new_share is None:
        return False, "DATA_QUALITY", "Financing cash / new shares missing (Biotech)"
    elif metrics.financing_cash_per_new_share < (implied_price * 0.25):
        return False, "ECONOMIC", "Highly destructive dilution (Biotech)"
    return True, "", ""

def eval_cyclical_margins(metrics) -> typing.Tuple[bool, str, str]:
    if metrics.normalized_revenue is None or metrics.normalized_ebitda is None or metrics.normalized_fcf is None:
        return False, "DATA_QUALITY", "Normalized metrics missing for cyclical"
    
    norm_rev = metrics.normalized_revenue
    if norm_rev <= 0:
        return False, "ECONOMIC", "Normalized Revenue <= 0"
    ebitda_margin = metrics.normalized_ebitda / norm_rev
    fcf_margin = metrics.normalized_fcf / norm_rev
    if ebitda_margin < 0.20 or fcf_margin < 0.05:
        return False, "ECONOMIC", f"Normalized margins too low: EBITDA {ebitda_margin:.1%}, FCF {fcf_margin:.1%}"
    return True, "", ""

# --- Shared Sector Rules ---
FINANCIAL_GROWTH_RULES = [
    FilterRule("tbv_per_share_growth_yoy", Operator.NOT_NONE, failure_type="DATA_QUALITY", failure_reason_template="TBV Growth missing", required_concepts=["stockholders_equity", "goodwill", "intangible_assets", "shares_diluted_weighted_avg", "shares_basic_weighted_avg"]),
    FilterRule("tbv_per_share_growth_yoy", Operator.GT, 0.15, failure_type="ECONOMIC", failure_reason_template="TBV Growth <= 15% ({value:.2%})"),
]

BIOTECH_GROWTH_RULES = [
    FilterRule("rnd_growth_ttm_yoy", Operator.NOT_NONE, failure_type="DATA_QUALITY", failure_reason_template="R&D Growth missing (Biotech)", required_concepts=["research_and_development"]),
    FilterRule("rnd_growth_ttm_yoy", Operator.GT, 0.0, failure_type="ECONOMIC", failure_reason_template="R&D Spend decreasing (Biotech)"),
]

CYCLICAL_GROWTH_RULES = [
    FilterRule("normalized_ebitda", Operator.NOT_NONE, failure_type="DATA_QUALITY", failure_reason_template="Missing normalized multi-year metrics (Cyclical)", required_concepts=["operating_income", "depreciation_and_amortization"]),
    FilterRule("normalized_revenue", Operator.NOT_NONE, failure_type="DATA_QUALITY", failure_reason_template="Missing normalized multi-year metrics (Cyclical)", required_concepts=["revenues"]),
    FilterRule("normalized_fcf", Operator.NOT_NONE, failure_type="DATA_QUALITY", failure_reason_template="Missing normalized multi-year metrics (Cyclical)", required_concepts=["operating_cash_flow", "capex"]),
    FilterRule("normalized_revenue", Operator.GT, 0, failure_type="ECONOMIC", failure_reason_template="Normalized Revenue <= 0"),
    FilterRule("cyclical_margins_check", Operator.CUSTOM, custom_eval=eval_cyclical_margins)
]

BIOTECH_DILUTION_RULES = [
    FilterRule("financing_cash_per_new_share", Operator.CUSTOM, custom_eval=eval_biotech_dilution, required_concepts=["cash_from_financing", "shares_outstanding_point_in_time", "shares_diluted_weighted_avg", "shares_basic_weighted_avg"])
]

BANK_SOLVENCY_RULES = [
    FilterRule("efficiency_ratio_ttm", Operator.NOT_NONE, failure_type="DATA_QUALITY", failure_reason_template="Efficiency Ratio missing (Bank)", required_concepts=["noninterest_expense", "noninterest_income", "interest_and_dividend_income"]),
    FilterRule("efficiency_ratio_ttm", Operator.LTE, 0.65, failure_type="ECONOMIC", failure_reason_template="Efficiency Ratio > 65% ({value:.2%})"),
    FilterRule("provision_to_loans", Operator.NOT_NONE, failure_type="DATA_QUALITY", failure_reason_template="Provision/Loans missing (Bank)", required_concepts=["provision_for_credit_losses", "loans_and_leases"]),
    FilterRule("provision_to_loans", Operator.LTE, 0.03, failure_type="ECONOMIC", failure_reason_template="Provision / Loans > 3%")
]

INSURANCE_SOLVENCY_RULES = [
    FilterRule("combined_ratio_ttm", Operator.NOT_NONE, failure_type="DATA_QUALITY", failure_reason_template="Combined Ratio missing (Insurance)", required_concepts=["incurred_claims", "noninterest_expense", "premiums_earned"]),
    FilterRule("combined_ratio_ttm", Operator.LT, 1.0, failure_type="ECONOMIC", failure_reason_template="Combined Ratio >= 100% ({value:.2%})")
]


# --- Configurations ---
mid_large_cap = StrategyConfig(
    name="mid-large",
    market_cap_rules=[
        FilterRule("market_cap", Operator.NOT_NONE, failure_type="DATA_QUALITY", failure_reason_template="Market Cap missing", required_concepts=["shares_outstanding_point_in_time"]),
        FilterRule("market_cap", Operator.NEQ, 0.0, failure_type="DATA_QUALITY", failure_reason_template="Market Cap missing"),
        FilterRule("market_cap", Operator.GTE, settings.CAP_MID_LARGE_THRESHOLD, failure_type="ECONOMIC", failure_reason_template=f"Market Cap < ${settings.CAP_MID_LARGE_THRESHOLD/1e9:.1f}B")
    ],
    growth_rules={
        "BANK": FINANCIAL_GROWTH_RULES,
        "INSURANCE": FINANCIAL_GROWTH_RULES,
        "BIOTECH": BIOTECH_GROWTH_RULES,
        "CYCLICAL": CYCLICAL_GROWTH_RULES,
        "DEFAULT": [
            FilterRule("revenue_growth_yoy", Operator.GTE, settings.MID_LARGE_MIN_REV_GROWTH, failure_type="ECONOMIC", failure_reason_template=f"Rev Growth < {settings.MID_LARGE_MIN_REV_GROWTH*100}%", required_concepts=["revenue"]),
            FilterRule("revenue_cagr_3y", Operator.GTE, settings.MID_LARGE_MIN_REV_CAGR_3Y, failure_type="ECONOMIC", failure_reason_template=f"Rev CAGR 3y < {settings.MID_LARGE_MIN_REV_CAGR_3Y*100}%", required_concepts=["revenue"])
        ]
    },
    dilution_rules={
        "BIOTECH": BIOTECH_DILUTION_RULES,
        "CYCLICAL": [],
        "DEFAULT": [
            FilterRule("diluted_shares_growth_yoy", Operator.LTE, settings.MID_LARGE_MAX_DILUTION, failure_type="ECONOMIC", failure_reason_template=f"Dilution > {settings.MID_LARGE_MAX_DILUTION*100}%", required_concepts=["shares_diluted_weighted_avg", "shares_basic_weighted_avg"]),
        ]
    },
    solvency_rules={
        "BANK": BANK_SOLVENCY_RULES,
        "INSURANCE": INSURANCE_SOLVENCY_RULES,
        "CYCLICAL": [],
        "DEFAULT": [
            FilterRule("fcf_margin", Operator.GTE, settings.MID_LARGE_MIN_FCF_MARGIN, failure_type="ECONOMIC", failure_reason_template=f"FCF Margin < {settings.MID_LARGE_MIN_FCF_MARGIN*100}%", required_concepts=["operating_cash_flow", "capex", "revenue"]),
            FilterRule("roic_wacc_spread", Operator.GTE, settings.MID_LARGE_MIN_ROIC_WACC_SPREAD, failure_type="ECONOMIC", failure_reason_template=f"ROIC-WACC Spread < {settings.MID_LARGE_MIN_ROIC_WACC_SPREAD*100}%", required_concepts=[
                "operating_income", "income_tax_expense", "income_before_tax",
                "total_assets", "cash_and_equivalents", "short_term_investments",
                "total_current_liabilities", "short_term_debt", "long_term_debt",
                "finance_lease_liability", "interest_expense"
            ])
        ]
    }
)

DIVIDEND_STRATEGY = StrategyConfig(
    name="dividend-kings",
    market_cap_rules=[
        FilterRule("market_cap", Operator.GTE, 10_000_000_000, failure_type="ECONOMIC", failure_reason_template="Market Cap < $10B", required_concepts=["shares_outstanding_point_in_time"])
    ],
    growth_rules={
        "DEFAULT": [
            FilterRule("revenue_growth_yoy", Operator.GTE, 0.05, failure_type="ECONOMIC", failure_reason_template="Rev Growth < 5.0%", required_concepts=["revenue"])
        ]
    },
    dilution_rules={
        "DEFAULT": [
            FilterRule("diluted_shares_growth_yoy", Operator.LTE, 0.01, failure_type="ECONOMIC", failure_reason_template="Dilution > 1.0%", required_concepts=["shares_diluted_weighted_avg", "shares_basic_weighted_avg"])
        ]
    },
    solvency_rules={
        "DEFAULT": [
            FilterRule("fcf_margin", Operator.GTE, 0.10, failure_type="ECONOMIC", failure_reason_template="FCF Margin < 10.0%", required_concepts=["operating_cash_flow", "capex", "revenue"])
        ]
    }
)

small_cap = StrategyConfig(
    name="small-cap",
    market_cap_rules=[
        FilterRule("market_cap", Operator.NOT_NONE, failure_type="DATA_QUALITY", failure_reason_template="Market Cap missing", required_concepts=["shares_outstanding_point_in_time"]),
        FilterRule("market_cap", Operator.NEQ, 0.0, failure_type="DATA_QUALITY", failure_reason_template="Market Cap missing"),
        FilterRule("market_cap", Operator.GTE, 300_000_000, failure_type="ECONOMIC", failure_reason_template="Market Cap < $300M"),
        FilterRule("market_cap", Operator.LTE, 4_400_000_000, failure_type="ECONOMIC", failure_reason_template="Market Cap > $4.4B")
    ],
    growth_rules={
        "BANK": FINANCIAL_GROWTH_RULES,
        "INSURANCE": FINANCIAL_GROWTH_RULES,
        "BIOTECH": BIOTECH_GROWTH_RULES,
        "CYCLICAL": CYCLICAL_GROWTH_RULES,
        "DEFAULT": [
            FilterRule("revenue_gate_status", Operator.CUSTOM, custom_eval=eval_revenue_gate, required_concepts=["revenue"]),
        ]
    },
    dilution_rules={
        "BIOTECH": BIOTECH_DILUTION_RULES,
        "CYCLICAL": [],
        "DEFAULT": [
            FilterRule("dilution_gate_status", Operator.CUSTOM, custom_eval=eval_dilution_gate, required_concepts=["shares_diluted_weighted_avg", "shares_basic_weighted_avg"]),
        ]
    },
    solvency_rules={
        "BANK": BANK_SOLVENCY_RULES,
        "INSURANCE": INSURANCE_SOLVENCY_RULES,
        "CYCLICAL": [],
        "DEFAULT": [
            FilterRule("solvency_gate_status", Operator.CUSTOM, custom_eval=eval_solvency_gate, required_concepts=[
                "operating_income", "depreciation_and_amortization",
                "cash_and_equivalents", "short_term_investments",
                "short_term_debt", "long_term_debt", "finance_lease_liability",
                "operating_cash_flow", "capex"
            ])
        ]
    }
)

MID_LARGE_V2 = StrategyConfig(
    name="mid-large-v2",
    strategy_id="MID_LARGE_COMPOUNDER",
    version="2.0.0",
    root_group=LogicalGroup(
        group_id="mid_large_v2_root",
        group_type=GroupType.ALL,
        description="Mid/Large Cap Compounder v2.0.0 Root Gate",
        rules=[
            # 1. Market Cap Gate (>= $3.6B)
            AtomicRule(
                rule_id="ml_market_cap_gte",
                field="market_cap",
                operator=RuleOperator.GTE,
                threshold=3_600_000_000,
                failure_reason_template="Market Cap < $3.6B",
                required_concepts=["shares_outstanding_point_in_time"]
            ),
            # 2. Growth Gate (Camino A or Camino B)
            LogicalGroup(
                group_id="ml_growth_gate",
                group_type=GroupType.ANY,
                description="Growth Gate: Camino A (Compounder) or Camino B (High Growth)",
                rules=[
                    # Camino A: CAGR 3y >= 10%, TTM >= 5%, Rev/Share CAGR > 0%, GP CAGR > 0%
                    LogicalGroup(
                        group_id="ml_growth_path_a",
                        group_type=GroupType.ALL,
                        description="Camino A: CAGR 3y >= 10%, TTM >= 5%, Rev/Share CAGR > 0%, GP CAGR > 0%",
                        rules=[
                            AtomicRule(
                                rule_id="ml_rev_cagr_3y",
                                field="revenue_cagr_3y",
                                operator=RuleOperator.GTE,
                                threshold=0.10,
                                failure_reason_template="Rev CAGR 3Y < 10%",
                                required_concepts=["revenue"]
                            ),
                            AtomicRule(
                                rule_id="ml_rev_growth_ttm_yoy",
                                field="revenue_growth_ttm_yoy",
                                operator=RuleOperator.GTE,
                                threshold=0.05,
                                failure_reason_template="Rev Growth TTM YoY < 5%",
                                required_concepts=["revenue"]
                            ),
                            AtomicRule(
                                rule_id="ml_rev_per_share_cagr_3y",
                                field="revenue_per_share_cagr_3y",
                                operator=RuleOperator.GT,
                                threshold=0.0,
                                failure_reason_template="Rev/Share CAGR 3Y <= 0%",
                                required_concepts=["revenue", "shares_diluted_weighted_avg", "shares_basic_weighted_avg"]
                            ),
                            AtomicRule(
                                rule_id="ml_gp_cagr_3y",
                                field="gross_profit_cagr_3y",
                                operator=RuleOperator.GT,
                                threshold=0.0,
                                failure_reason_template="Gross Profit CAGR 3Y <= 0%",
                                required_concepts=["gross_profit"]
                            )
                        ]
                    ),
                    # Camino B: TTM >= 15%, Previous Quarter Window >= 10%, Rev/Share CAGR > 0%, GP CAGR > 0%
                    LogicalGroup(
                        group_id="ml_growth_path_b",
                        group_type=GroupType.ALL,
                        description="Camino B: TTM >= 15%, PrevQ Window >= 10%, Rev/Share CAGR > 0%, GP CAGR > 0%",
                        rules=[
                            AtomicRule(
                                rule_id="ml_rev_growth_ttm_b",
                                field="revenue_growth_ttm_yoy",
                                operator=RuleOperator.GTE,
                                threshold=0.15,
                                failure_reason_template="Rev Growth TTM YoY < 15%",
                                required_concepts=["revenue"]
                            ),
                            AtomicRule(
                                rule_id="ml_rev_growth_prev_q_b",
                                field="revenue_growth_ttm_yoy_previous_quarter_window",
                                operator=RuleOperator.GTE,
                                threshold=0.10,
                                failure_reason_template="Rev Growth Previous Quarter Window < 10%",
                                required_concepts=["revenue"]
                            ),
                            AtomicRule(
                                rule_id="ml_rev_per_share_cagr_3y_b",
                                field="revenue_per_share_cagr_3y",
                                operator=RuleOperator.GT,
                                threshold=0.0,
                                failure_reason_template="Rev/Share CAGR 3Y <= 0%",
                                required_concepts=["revenue", "shares_diluted_weighted_avg", "shares_basic_weighted_avg"]
                            ),
                            AtomicRule(
                                rule_id="ml_gp_cagr_3y_b",
                                field="gross_profit_cagr_3y",
                                operator=RuleOperator.GT,
                                threshold=0.0,
                                failure_reason_template="Gross Profit CAGR 3Y <= 0%",
                                required_concepts=["gross_profit"]
                            )
                        ]
                    )
                ]
            ),
            # 3. Dilution Gate (<= 2%)
            AtomicRule(
                rule_id="ml_dilution_lte_2",
                field="diluted_shares_growth_yoy",
                operator=RuleOperator.LTE,
                threshold=0.02,
                failure_reason_template="Dilution > 2%",
                required_concepts=["shares_diluted_weighted_avg", "shares_basic_weighted_avg"]
            ),
            # 4. Solvency / FCF & ROIC Combined Gate (Rama A or Rama B)
            LogicalGroup(
                group_id="ml_fcf_roic_gate",
                group_type=GroupType.ANY,
                description="FCF & ROIC Gate: Rama A (High FCF) or Rama B (Mid FCF + High Quality Spread & ROIC Stability)",
                rules=[
                    # Rama A: FCF Margin >= 12%
                    LogicalGroup(
                        group_id="ml_fcf_branch_a",
                        group_type=GroupType.ALL,
                        description="Rama A: FCF Margin >= 12%",
                        rules=[
                            AtomicRule(
                                rule_id="ml_fcf_margin_gte_12",
                                field="fcf_margin",
                                operator=RuleOperator.GTE,
                                threshold=0.12,
                                failure_reason_template="FCF Margin < 12%",
                                required_concepts=["operating_cash_flow", "capex", "revenue"]
                            )
                        ]
                    ),
                    # Rama B: FCF Margin 8-12%, ROIC-WACC Spread >= 3pp, Historical ROIC stability == True
                    LogicalGroup(
                        group_id="ml_fcf_branch_b",
                        group_type=GroupType.ALL,
                        description="Rama B: FCF Margin >= 8% and < 12%, ROIC-WACC Spread >= 3pp, Historical ROIC stability == True",
                        rules=[
                            AtomicRule(
                                rule_id="ml_fcf_margin_gte_8",
                                field="fcf_margin",
                                operator=RuleOperator.GTE,
                                threshold=0.08,
                                failure_reason_template="FCF Margin < 8%",
                                required_concepts=["operating_cash_flow", "capex", "revenue"]
                            ),
                            AtomicRule(
                                rule_id="ml_fcf_margin_lt_12",
                                field="fcf_margin",
                                operator=RuleOperator.LT,
                                threshold=0.12,
                                failure_reason_template="FCF Margin >= 12%",
                                required_concepts=["operating_cash_flow", "capex", "revenue"]
                            ),
                            AtomicRule(
                                rule_id="ml_roic_wacc_spread_gte_3",
                                field="roic_wacc_spread",
                                operator=RuleOperator.GTE,
                                threshold=0.03,
                                failure_reason_template="ROIC-WACC Spread < 3pp",
                                required_concepts=[
                                    "operating_income", "income_tax_expense", "income_before_tax",
                                    "total_assets", "cash_and_equivalents", "short_term_investments",
                                    "total_current_liabilities", "short_term_debt", "long_term_debt",
                                    "finance_lease_liability", "interest_expense"
                                ]
                            ),
                            AtomicRule(
                                rule_id="ml_roic_historical_stability",
                                field="roic_historical_stability",
                                operator=RuleOperator.EQ,
                                threshold=True,
                                failure_reason_template="Historical ROIC stability not met (requires >= 10% in last 3 FY)",
                                required_concepts=[
                                    "operating_income", "income_tax_expense", "income_before_tax",
                                    "total_assets", "cash_and_equivalents", "total_current_liabilities",
                                    "short_term_debt"
                                ]
                            )
                        ]
                    )
                ]
            )
        ]
    )
)

SMALL_CAP_V2 = StrategyConfig(
    name="small-cap-v2",
    strategy_id="SMALL_CAP_ASYMMETRY",
    version="2.0.0",
    root_group=LogicalGroup(
        group_id="small_cap_v2_root",
        group_type=GroupType.ALL,
        description="Small Cap Asymmetry v2.0.0 Root Gate",
        rules=[
            # 1. Market Cap Gate ($300M <= Market Cap <= $4.4B)
            AtomicRule(
                rule_id="sc_market_cap_gte_300m",
                field="market_cap",
                operator=RuleOperator.GTE,
                threshold=300_000_000,
                failure_reason_template="Market Cap < $300M",
                required_concepts=["shares_outstanding_point_in_time"]
            ),
            AtomicRule(
                rule_id="sc_market_cap_lte_4400m",
                field="market_cap",
                operator=RuleOperator.LTE,
                threshold=4_400_000_000,
                failure_reason_template="Market Cap > $4.4B",
                required_concepts=["shares_outstanding_point_in_time"]
            ),
            # 2. Growth Gate (Camino A or Camino B) + GP CAGR Warning
            LogicalGroup(
                group_id="sc_growth_gate",
                group_type=GroupType.ALL,
                rules=[
                    LogicalGroup(
                        group_id="sc_growth_branches",
                        group_type=GroupType.ANY,
                        description="Camino A: TTM >= 15%, PrevQ Window >= 10% OR Camino B: CAGR 3y >= 12%, TTM >= 8%",
                        rules=[
                            LogicalGroup(
                                group_id="sc_growth_path_a",
                                group_type=GroupType.ALL,
                                description="Camino A: TTM >= 15%, PrevQ Window >= 10%",
                                rules=[
                                    AtomicRule(
                                        rule_id="sc_rev_growth_ttm_a",
                                        field="revenue_growth_ttm_yoy",
                                        operator=RuleOperator.GTE,
                                        threshold=0.15,
                                        failure_reason_template="Rev Growth TTM YoY < 15%",
                                        required_concepts=["revenue"]
                                    ),
                                    AtomicRule(
                                        rule_id="sc_rev_growth_prev_q_a",
                                        field="revenue_growth_ttm_yoy_previous_quarter_window",
                                        operator=RuleOperator.GTE,
                                        threshold=0.10,
                                        failure_reason_template="Rev Growth Previous Quarter Window < 10%",
                                        required_concepts=["revenue"]
                                    )
                                ]
                            ),
                            LogicalGroup(
                                group_id="sc_growth_path_b",
                                group_type=GroupType.ALL,
                                description="Camino B: CAGR 3y >= 12%, TTM >= 8%",
                                rules=[
                                    AtomicRule(
                                        rule_id="sc_rev_cagr_3y_b",
                                        field="revenue_cagr_3y",
                                        operator=RuleOperator.GTE,
                                        threshold=0.12,
                                        failure_reason_template="Rev CAGR 3Y < 12%",
                                        required_concepts=["revenue"]
                                    ),
                                    AtomicRule(
                                        rule_id="sc_rev_growth_ttm_b",
                                        field="revenue_growth_ttm_yoy",
                                        operator=RuleOperator.GTE,
                                        threshold=0.08,
                                        failure_reason_template="Rev Growth TTM YoY < 8%",
                                        required_concepts=["revenue"]
                                    )
                                ]
                            )
                        ]
                    ),
                    # GP CAGR <= 0 generates WARNING, non-blocking
                    AtomicRule(
                        rule_id="sc_gp_cagr_warn",
                        field="gross_profit_cagr_3y",
                        operator=RuleOperator.GT,
                        threshold=0.0,
                        failure_reason_template="Gross Profit CAGR 3Y <= 0%",
                        warning_only=True,
                        required_concepts=["gross_profit"]
                    )
                ]
            ),
            # 3. Dilution Gate (<= 6% YoY)
            AtomicRule(
                rule_id="sc_dilution_lte_6",
                field="dilution_ttm_yoy",
                operator=RuleOperator.LTE,
                threshold=0.06,
                failure_reason_template="Dilution TTM YoY > 6%",
                required_concepts=["shares_diluted_weighted_avg", "shares_basic_weighted_avg"]
            ),
            # 4. Solvency Gate (Rama A, Rama B, Rama C)
            LogicalGroup(
                group_id="sc_solvency_gate",
                group_type=GroupType.ANY,
                description="Solvency Gate: Rama A (EBITDA > 0), Rama B (EBITDA <= 0, Burning, Runway >= 18m), Rama C (EBITDA <= 0, Non-burning, Net Debt <= 0)",
                rules=[
                    # Rama A
                    LogicalGroup(
                        group_id="sc_solvency_branch_a",
                        group_type=GroupType.ALL,
                        description="Rama A: EBITDA > 0, Net Debt / EBITDA <= 3.0x",
                        rules=[
                            AtomicRule(
                                rule_id="sc_ebitda_gt_0",
                                field="ebitda_ttm",
                                operator=RuleOperator.GT,
                                threshold=0.0,
                                failure_reason_template="EBITDA <= 0",
                                required_concepts=["operating_income", "depreciation_and_amortization"]
                            ),
                            AtomicRule(
                                rule_id="sc_net_debt_ebitda_lte_3",
                                field="net_debt_to_ebitda",
                                operator=RuleOperator.LTE,
                                threshold=3.0,
                                failure_reason_template="Net Debt / EBITDA > 3.0x",
                                required_concepts=["operating_income", "depreciation_and_amortization", "short_term_debt", "long_term_debt", "cash_and_equivalents"]
                            )
                        ]
                    ),
                    # Rama B
                    LogicalGroup(
                        group_id="sc_solvency_branch_b",
                        group_type=GroupType.ALL,
                        description="Rama B: EBITDA <= 0, Cash Burning, Runway >= 18m",
                        rules=[
                            AtomicRule(
                                rule_id="sc_ebitda_lte_0_b",
                                field="ebitda_ttm",
                                operator=RuleOperator.LTE,
                                threshold=0.0,
                                failure_reason_template="EBITDA > 0",
                                required_concepts=["operating_income", "depreciation_and_amortization"]
                            ),
                            AtomicRule(
                                rule_id="sc_cash_burning_true",
                                field="cash_burning",
                                operator=RuleOperator.EQ,
                                threshold=True,
                                failure_reason_template="Not cash burning",
                                required_concepts=["operating_cash_flow", "capex"]
                            ),
                            AtomicRule(
                                rule_id="sc_runway_gte_18",
                                field="cash_runway_months",
                                operator=RuleOperator.GTE,
                                threshold=18.0,
                                failure_reason_template="Cash Runway < 18 months",
                                required_concepts=["operating_cash_flow", "capex", "cash_and_equivalents", "short_term_investments"]
                            )
                        ]
                    ),
                    # Rama C
                    LogicalGroup(
                        group_id="sc_solvency_branch_c",
                        group_type=GroupType.ALL,
                        description="Rama C: EBITDA <= 0, Non Cash Burning, Net Debt <= 0",
                        rules=[
                            AtomicRule(
                                rule_id="sc_ebitda_lte_0_c",
                                field="ebitda_ttm",
                                operator=RuleOperator.LTE,
                                threshold=0.0,
                                failure_reason_template="EBITDA > 0",
                                required_concepts=["operating_income", "depreciation_and_amortization"]
                            ),
                            AtomicRule(
                                rule_id="sc_cash_burning_false",
                                field="cash_burning",
                                operator=RuleOperator.EQ,
                                threshold=False,
                                failure_reason_template="Cash burning",
                                required_concepts=["operating_cash_flow", "capex"]
                            ),
                            AtomicRule(
                                rule_id="sc_net_debt_lte_0",
                                field="net_debt",
                                operator=RuleOperator.LTE,
                                threshold=0.0,
                                failure_reason_template="Net Debt > 0 (EBITDA <= 0 and FCF >= 0)",
                                required_concepts=["short_term_debt", "long_term_debt", "cash_and_equivalents", "short_term_investments"]
                            )
                        ]
                    )
                ]
            ),
            # 5. Liquidity Warning (adv_20d >= $2M, warning only)
            AtomicRule(
                rule_id="sc_adv_20d_warn",
                field="adv_20d",
                operator=RuleOperator.GTE,
                threshold=2_000_000,
                failure_reason_template="ADV 20D < $2M",
                warning_only=True
            )
        ]
    )
)

STRATEGIES = {
    "mid-large": mid_large_cap,
    "small": small_cap,
    "small-cap": small_cap,
    "dividend-kings": DIVIDEND_STRATEGY,
    "mid-large-v2": MID_LARGE_V2,
    "MID_LARGE_COMPOUNDER": MID_LARGE_V2,
    "small-v2": SMALL_CAP_V2,
    "small-cap-v2": SMALL_CAP_V2,
    "SMALL_CAP_ASYMMETRY": SMALL_CAP_V2,
}

def get_strategy(name: str) -> StrategyConfig:
    if name not in STRATEGIES:
        raise ValueError(f"Strategy {name} not found.")
    return STRATEGIES[name]

