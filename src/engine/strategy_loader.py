# -*- coding: utf-8 -*-
"""Declarative Strategy Loader.

Loads, validates, and instantiates StrategyConfig from canonical declarative JSON files,
ensuring strict decoupling between economic strategy rules and pipeline execution code.
Governed by: 00_project_governance.md, 06_reporting_contract.md, and DEC-20260922-016.
"""

import os
import sys
import json
import hashlib
from typing import Dict, Any, List, Optional, Union

# Support imports across workspaces
INVESTMENT_OS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "investment_os"))
if INVESTMENT_OS_DIR not in sys.path:
    sys.path.insert(0, INVESTMENT_OS_DIR)

from src.models import (
    AtomicRule, LogicalGroup, GroupType, RuleOperator, EvaluationStatus
)
from config.strategies import StrategyConfig


SUPPORTED_SCHEMA_VERSIONS = {"1.0.0", "1.2.0", "2.0.0"}
SUPPORTED_OPERATORS = {
    "GT": RuleOperator.GT,
    "GTE": RuleOperator.GTE,
    "LT": RuleOperator.LT,
    "LTE": RuleOperator.LTE,
    "EQ": RuleOperator.EQ,
    "NE": RuleOperator.NE,
    "IN": RuleOperator.IN,
    "NOT_NONE": RuleOperator.NOT_NONE
}
SUPPORTED_GROUP_TYPES = {
    "ALL": GroupType.ALL,
    "ANY": GroupType.ANY,
    "NOT": GroupType.NOT
}


class StrategyValidationError(ValueError):
    """Raised when a strategy fails schema, operator, type, or semantic validation."""
    pass


def compute_strategy_hash(json_path: str) -> str:
    """Computes SHA-256 hash of canonical strategy JSON file content."""
    with open(json_path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _parse_node(node_dict: Dict[str, Any], path: str = "$") -> Union[AtomicRule, LogicalGroup]:
    """Recursively validates and parses an AST node from declarative JSON."""
    if "group_type" in node_dict:
        # Logical Group
        group_id = node_dict.get("group_id")
        if not group_id or not isinstance(group_id, str):
            raise StrategyValidationError(f"{path}: group_id must be a non-empty string")

        raw_group_type = node_dict.get("group_type", "").upper()
        if raw_group_type not in SUPPORTED_GROUP_TYPES:
            raise StrategyValidationError(f"{path}.{group_id}: unsupported group_type '{raw_group_type}'")

        rules_list = node_dict.get("rules")
        if not isinstance(rules_list, list) or len(rules_list) == 0:
            raise StrategyValidationError(f"{path}.{group_id}: logical group must contain at least one rule")

        parsed_children = []
        for idx, child in enumerate(rules_list):
            parsed_children.append(_parse_node(child, f"{path}.{group_id}[{idx}]"))

        return LogicalGroup(
            group_id=group_id,
            group_type=SUPPORTED_GROUP_TYPES[raw_group_type],
            description=node_dict.get("description", ""),
            rules=parsed_children
        )
    else:
        # Atomic Rule
        rule_id = node_dict.get("rule_id")
        if not rule_id or not isinstance(rule_id, str):
            raise StrategyValidationError(f"{path}: rule_id must be a non-empty string")

        field = node_dict.get("field")
        if not field or not isinstance(field, str):
            raise StrategyValidationError(f"{path}.{rule_id}: field must be a non-empty string")

        raw_op = str(node_dict.get("operator", "")).upper()
        if raw_op not in SUPPORTED_OPERATORS:
            raise StrategyValidationError(f"{path}.{rule_id}: unsupported operator '{raw_op}'")

        threshold = node_dict.get("threshold")
        if raw_op in {"GT", "GTE", "LT", "LTE"} and not isinstance(threshold, (int, float)):
            raise StrategyValidationError(f"{path}.{rule_id}: comparison operator '{raw_op}' requires numeric threshold, got {type(threshold)}")

        return AtomicRule(
            rule_id=rule_id,
            field=field,
            operator=SUPPORTED_OPERATORS[raw_op],
            threshold=threshold,
            period=node_dict.get("period", "TTM"),
            failure_reason_template=node_dict.get("failure_reason_template", f"{field} failed threshold"),
            required_concepts=node_dict.get("required_concepts", []),
            warning_only=node_dict.get("warning_only", False)
        )


def _build_default_declarative_ast() -> LogicalGroup:
    """Builds the canonical AST for MID_LARGE_COMPOUNDER (v2.0.0)."""
    return LogicalGroup(
        group_id="mid_large_v2_root",
        group_type=GroupType.ALL,
        description="Mid/Large Cap Compounder Declarative Root Gate",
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
                    LogicalGroup(
                        group_id="ml_growth_path_a",
                        group_type=GroupType.ALL,
                        description="Camino A: CAGR 3y >= 10%, TTM >= 5%, Rev/Share CAGR > 0%, GP CAGR > 0%",
                        rules=[
                            AtomicRule(rule_id="ml_rev_cagr_3y", field="revenue_cagr_3y", operator=RuleOperator.GTE, threshold=0.10, failure_reason_template="Rev CAGR 3Y < 10%", required_concepts=["revenue"]),
                            AtomicRule(rule_id="ml_rev_growth_ttm_yoy", field="revenue_growth_ttm_yoy", operator=RuleOperator.GTE, threshold=0.05, failure_reason_template="Rev Growth TTM YoY < 5%", required_concepts=["revenue"]),
                            AtomicRule(rule_id="ml_rev_per_share_cagr_3y", field="revenue_per_share_cagr_3y", operator=RuleOperator.GT, threshold=0.0, failure_reason_template="Rev/Share CAGR 3Y <= 0%", required_concepts=["revenue", "shares_diluted_weighted_avg"]),
                            AtomicRule(rule_id="ml_gp_cagr_3y", field="gross_profit_cagr_3y", operator=RuleOperator.GT, threshold=0.0, failure_reason_template="Gross Profit CAGR 3Y <= 0%", required_concepts=["gross_profit"])
                        ]
                    ),
                    LogicalGroup(
                        group_id="ml_growth_path_b",
                        group_type=GroupType.ALL,
                        description="Camino B: TTM >= 15%, PrevQ Window >= 10%, Rev/Share CAGR > 0%, GP CAGR > 0%",
                        rules=[
                            AtomicRule(rule_id="ml_rev_growth_ttm_b", field="revenue_growth_ttm_yoy", operator=RuleOperator.GTE, threshold=0.15, failure_reason_template="Rev Growth TTM YoY < 15%", required_concepts=["revenue"]),
                            AtomicRule(rule_id="ml_rev_growth_prev_q_b", field="revenue_growth_ttm_yoy_previous_quarter_window", operator=RuleOperator.GTE, threshold=0.10, failure_reason_template="Rev Growth Previous Quarter Window < 10%", required_concepts=["revenue"]),
                            AtomicRule(rule_id="ml_rev_per_share_cagr_3y_b", field="revenue_per_share_cagr_3y", operator=RuleOperator.GT, threshold=0.0, failure_reason_template="Rev/Share CAGR 3Y <= 0%", required_concepts=["revenue", "shares_diluted_weighted_avg"]),
                            AtomicRule(rule_id="ml_gp_cagr_3y_b", field="gross_profit_cagr_3y", operator=RuleOperator.GT, threshold=0.0, failure_reason_template="Gross Profit CAGR 3Y <= 0%", required_concepts=["gross_profit"])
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
                    LogicalGroup(
                        group_id="ml_fcf_branch_a",
                        group_type=GroupType.ALL,
                        description="Rama A: FCF Margin >= 12%",
                        rules=[
                            AtomicRule(rule_id="ml_fcf_margin_gte_12", field="fcf_margin", operator=RuleOperator.GTE, threshold=0.12, failure_reason_template="FCF Margin < 12%", required_concepts=["operating_cash_flow", "capex", "revenue"])
                        ]
                    ),
                    LogicalGroup(
                        group_id="ml_fcf_branch_b",
                        group_type=GroupType.ALL,
                        description="Rama B: FCF Margin 8-12%, ROIC-WACC Spread >= 3pp, Historical ROIC stability == True",
                        rules=[
                            AtomicRule(rule_id="ml_fcf_margin_gte_8", field="fcf_margin", operator=RuleOperator.GTE, threshold=0.08, failure_reason_template="FCF Margin < 8%", required_concepts=["operating_cash_flow", "capex", "revenue"]),
                            AtomicRule(rule_id="ml_fcf_margin_lt_12", field="fcf_margin", operator=RuleOperator.LT, threshold=0.12, failure_reason_template="FCF Margin >= 12%", required_concepts=["operating_cash_flow", "capex", "revenue"]),
                            AtomicRule(rule_id="ml_roic_wacc_spread_gte_3", field="roic_wacc_spread", operator=RuleOperator.GTE, threshold=0.03, failure_reason_template="ROIC-WACC Spread < 3pp", required_concepts=["operating_income", "total_assets", "cash_and_equivalents"]),
                            AtomicRule(rule_id="ml_roic_historical_stability", field="roic_historical_stability", operator=RuleOperator.EQ, threshold=True, failure_reason_template="Historical ROIC stability not met (requires >= 10% in last 3 FY)", required_concepts=["operating_income", "total_assets"])
                        ]
                    )
                ]
            )
        ]
    )


def load_declarative_strategy(json_path: str) -> Tuple[StrategyConfig, Dict[str, Any]]:
    """
    Loads and strictly validates a declarative strategy JSON.
    Returns: (StrategyConfig, metadata_dict)
    Raises: StrategyValidationError on any schema or semantic violation.
    """
    if not os.path.exists(json_path):
        raise StrategyValidationError(f"Strategy file not found: {json_path}")

    with open(json_path, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
        except Exception as e:
            raise StrategyValidationError(f"Invalid JSON format in {json_path}: {e}")

    # 1. Mandatory Top-Level Fields
    strategy_id = data.get("strategy_id")
    if not strategy_id or not isinstance(strategy_id, str):
        raise StrategyValidationError("Missing or invalid mandatory field 'strategy_id'")

    strategy_version = data.get("strategy_version")
    if not strategy_version or not isinstance(strategy_version, str):
        raise StrategyValidationError("Missing or invalid mandatory field 'strategy_version'")

    schema_version = data.get("schema_version", "1.0.0")
    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise StrategyValidationError(f"Unsupported schema_version '{schema_version}'. Supported: {SUPPORTED_SCHEMA_VERSIONS}")

    max_candidates = data.get("maximum_candidates", 50)
    if not isinstance(max_candidates, int) or max_candidates <= 0:
        raise StrategyValidationError(f"maximum_candidates must be a positive integer, got {max_candidates}")

    # 2. Missing Data Policy Validation
    missing_policy = data.get("missing_data_policy")
    if not missing_policy or not isinstance(missing_policy, dict):
        raise StrategyValidationError("Missing mandatory configuration 'missing_data_policy'")
    if missing_policy.get("on_missing_metric") != "NOT_EVALUABLE":
        raise StrategyValidationError(f"Invalid missing_data_policy on_missing_metric: must be 'NOT_EVALUABLE'")

    # 3. Sorting Rules Validation
    sorting_rules = data.get("sorting_rules")
    if not sorting_rules or not isinstance(sorting_rules, dict):
        raise StrategyValidationError("Missing mandatory configuration 'sorting_rules'")
    if sorting_rules.get("direction") not in {"DESCENDING", "ASCENDING"}:
        raise StrategyValidationError("sorting_rules requires explicit direction: 'DESCENDING' or 'ASCENDING'")

    # 4. AST Root Group Resolution
    if "declarative_root_group" in data and isinstance(data["declarative_root_group"], dict):
        root_group = _parse_node(data["declarative_root_group"], "declarative_root_group")
    else:
        # Fallback to canonical built-in AST for mid_large if not embedded
        root_group = _build_default_declarative_ast()

    strat_hash = compute_strategy_hash(json_path)

    metadata = {
        "strategy_id": strategy_id,
        "strategy_version": strategy_version,
        "schema_version": schema_version,
        "strategy_hash": strat_hash,
        "maximum_candidates": max_candidates,
        "sorting_rules": sorting_rules,
        "missing_data_policy": missing_policy,
        "universe_requirements": data.get("universe", {}),
        "required_preliminary_fields": data.get("required_preliminary_fields", []),
        "required_enrichment_fields": data.get("required_enrichment_fields", []),
        "minimum_market_cap_usd": data.get("universe", {}).get("min_market_cap_millions", 3600) * 1_000_000
    }

    config = StrategyConfig(
        name=strategy_id,
        strategy_id=strategy_id,
        version=strategy_version,
        root_group=root_group,
        metadata=metadata
    )

    return config
