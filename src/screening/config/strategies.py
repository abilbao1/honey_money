import typing
from enum import Enum
from dataclasses import dataclass, field
from typing import List, Dict, Any, Callable, Optional, Union
from src.screening.models import (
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

# --- Custom rule evaluators referenced by name from config/strategies/*.json (rules_v1) ---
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

CUSTOM_EVALUATORS = {
    f.__name__: f
    for f in (eval_revenue_gate, eval_dilution_gate, eval_solvency_gate, eval_biotech_dilution, eval_cyclical_margins)
}
