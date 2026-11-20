# -*- coding: utf-8 -*-
"""Strategy loader.

Builds the StrategyConfig the Stage 1 filter applies from config/strategies/<name>.json.
Two rule formats are supported:
- declarative_root_group: a tree of ALL/ANY/NOT groups and atomic rules (mid-large);
- rules_v1: market-cap rules plus growth / dilution / solvency rules per sector (small).
"""

import os
import json
from functools import lru_cache
from pathlib import Path
from typing import Dict, Any, Union

from src.screening.models import (
    AtomicRule, LogicalGroup, GroupType, RuleOperator
)
from src.screening.config.strategies import CUSTOM_EVALUATORS, FilterRule, Operator, StrategyConfig

STRATEGIES_DIR = Path(__file__).resolve().parents[2] / "config" / "strategies"
STRATEGY_FILES = {"mid-large": "mid_large.json", "small": "small_cap.json"}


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


def _parse_rule_v1(d: Dict[str, Any], params: Dict[str, Any]) -> FilterRule:
    custom = d.get("custom_eval")
    if custom is not None and custom not in CUSTOM_EVALUATORS:
        raise StrategyValidationError(f"Unknown custom_eval {custom!r}")
    evaluator = None
    if custom:
        fn = CUSTOM_EVALUATORS[custom]
        evaluator = lambda metrics, fn=fn: fn(metrics, params)
    return FilterRule(
        field=d["field"],
        operator=Operator[d["operator"]],
        value=d.get("value"),
        failure_type=d.get("failure_type", "ECONOMIC"),
        failure_reason_template=d.get("failure_reason_template", "{field} failed"),
        required_concepts=list(d.get("required_concepts", [])),
        custom_eval=evaluator,
    )


@lru_cache(maxsize=1)
def sector_profiles() -> Dict[str, Any]:
    """Sector profiles by SIC code (config/sectors.json)."""
    path = STRATEGIES_DIR.parent / "sectors.json"
    return json.loads(path.read_text(encoding="utf-8"))["profiles"]


def _strategy_parameters(data: Dict[str, Any]) -> Dict[str, Any]:
    """The parameters both rule engines read from the strategy file."""
    return {
        "excluded_sic_codes": list(data["excluded_sic_codes"]),
        "sector_profiles": sector_profiles(),
        "metric_gates": data["metric_gates"],
        "valuation_ranking": data.get("valuation_ranking", {}),
    }


def load_rules_v1_strategy(data: Dict[str, Any]) -> StrategyConfig:
    rules = data["rules_v1"]
    params = {**data["metric_gates"], **data.get("evaluator_params", {})}
    by_sector = lambda key: {sector: [_parse_rule_v1(r, params) for r in lst] for sector, lst in rules.get(key, {}).items()}
    return StrategyConfig(
        name=data["strategy_id"],
        strategy_id=data["strategy_id"],
        version=data["strategy_version"],
        market_cap_rules=[_parse_rule_v1(r, params) for r in rules.get("market_cap_rules", [])],
        growth_rules=by_sector("growth_rules"),
        dilution_rules=by_sector("dilution_rules"),
        solvency_rules=by_sector("solvency_rules"),
        metadata={"dual_zone_market_cap_usd": data.get("dual_zone_market_cap_usd")},
        **_strategy_parameters(data),
    )


def get_strategy(name: str) -> StrategyConfig:
    """Load a product strategy by CLI name ("mid-large" or "small")."""
    if name not in STRATEGY_FILES:
        raise ValueError(f"Unknown strategy {name!r}; use one of {sorted(STRATEGY_FILES)}")
    return load_strategy(str(STRATEGIES_DIR / STRATEGY_FILES[name]))


def load_strategy(json_path: str) -> StrategyConfig:
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if data.get("filter_engine") == "rules_v1":
        return load_rules_v1_strategy(data)
    return load_declarative_strategy(json_path)


def load_declarative_strategy(json_path: str) -> StrategyConfig:
    """Loads and validates a strategy JSON with a declarative rule tree."""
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

    max_candidates = data.get("maximum_candidates", None)
    if max_candidates is not None and (isinstance(max_candidates, bool) or not isinstance(max_candidates, int) or max_candidates <= 0):
        raise StrategyValidationError(f"maximum_candidates must be null or a positive integer, got {max_candidates}")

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

    # 4. Rule tree
    if not isinstance(data.get("declarative_root_group"), dict):
        raise StrategyValidationError("Missing mandatory 'declarative_root_group'")
    root_group = _parse_node(data["declarative_root_group"], "declarative_root_group")

    metadata = {
        "strategy_id": strategy_id,
        "strategy_version": strategy_version,
        "schema_version": schema_version,
        "maximum_candidates": max_candidates,
        "sorting_rules": sorting_rules,
        "missing_data_policy": missing_policy,
        "dual_zone_market_cap_usd": data["dual_zone_market_cap_usd"],
    }

    config = StrategyConfig(
        name=strategy_id,
        strategy_id=strategy_id,
        version=strategy_version,
        root_group=root_group,
        metadata=metadata,
        **_strategy_parameters(data),
    )

    return config
