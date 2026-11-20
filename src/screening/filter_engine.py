import hashlib
import logging
from datetime import datetime, timezone
from typing import List, Tuple, Dict, Any, Optional, Union
from src.screening.models import (
    MetricsTTM, ScreeningResult, Candidate, StrategyType,
    EvaluationStatus, GroupType, RuleOperator,
    RuleEvaluationResult, GateEvaluationResult, StrategyEvaluationResult,
    AtomicRule, LogicalGroup
)
from src.screening.config.strategies import StrategyConfig, FilterRule, Operator

logger = logging.getLogger(__name__)

class FilterEngine:
    VERSION = "2.0.0"

    def __init__(self, config: StrategyConfig):
        self.config = config

    def evaluate(self, candidate: Candidate, metrics: MetricsTTM, run_id: str = "") -> ScreeningResult:
        if self.config.root_group is not None:
            return self._evaluate_v2(candidate, metrics, run_id)
        else:
            return self._evaluate_v1(candidate, metrics)

    def _evaluate_v2(self, candidate: Candidate, metrics: MetricsTTM, run_id: str = "") -> ScreeningResult:
        sic = candidate.sic_code if candidate.sic_code else ""
        is_cyclical = sic.startswith(('10', '12', '13', '14', '29', '49'))
        if is_cyclical:
            candidate.is_cyclical = True
            metrics.cyclical_normalization_required = True

        if getattr(metrics, "market_cap_reconciliation_status", "") == "INSUFFICIENT_MULTI_CLASS_DATA":
            classes_lbl = ", ".join(getattr(metrics, "classes_included", None) or []) or candidate.ticker
            mc_reason = (
                f"INSUFFICIENT_MULTI_CLASS_DATA: Multi-class issuer [{classes_lbl}] lacks complete "
                "per-class share or price data to reconcile issuer market capitalization."
            )
            strategy_id = self.config.strategy_id or self.config.name
            strategy_version = self.config.version
            metrics_used = self._collect_metrics_used(metrics)
            if "market_cap" in metrics_used:
                metrics_used["market_cap"] = None
            mc_gate = GateEvaluationResult(
                gate_id=self.config.root_group.group_id,
                group_type=self.config.root_group.group_type,
                status=EvaluationStatus.INSUFFICIENT_DATA,
                satisfied_branch=None,
                children_results=[],
                failure_reasons=[mc_reason],
                warnings=[],
                insufficient_data=[mc_reason],
            )
            strat_eval = StrategyEvaluationResult(
                ticker=candidate.ticker,
                strategy_id=strategy_id,
                strategy_version=strategy_version,
                strategy_config_hash=self._compute_config_hash(),
                filter_engine_version=self.VERSION,
                run_id=run_id,
                evaluated_at=datetime.now(timezone.utc).isoformat(),
                overall_status=EvaluationStatus.INSUFFICIENT_DATA,
                gate_results={mc_gate.gate_id: mc_gate},
                warnings=[],
                insufficient_data=[mc_reason],
                satisfied_branches=[],
                failure_reasons=[mc_reason],
                metrics_used=metrics_used,
            )
            return ScreeningResult(
                candidate=candidate,
                metrics=metrics,
                passed_fundamental_filter=False,
                passed_quality=False,
                passed_valuation=False,
                failure_type="DATA_QUALITY",
                candidate_selection_status="EXCLUDED_INSUFFICIENT_MULTI_CLASS_DATA",
                failure_reasons=[mc_reason],
                borderline_flags=[],
                reasons_failed=[mc_reason],
                data_warnings=[],
                strategy_id=strategy_id,
                strategy_version=strategy_version,
                run_id=run_id,
                strategy_evaluation=strat_eval,
            )

        if metrics.market_cap and 3_600_000_000 <= metrics.market_cap <= 4_400_000_000:
            candidate.dual_zone_eligible = True

        gate_res = self._eval_group(self.config.root_group, metrics)
        passed = (gate_res.status == EvaluationStatus.PASS)

        failure_type = ""
        candidate_selection_status = ""
        if not passed:
            if gate_res.status == EvaluationStatus.INSUFFICIENT_DATA:
                failure_type = "DATA_QUALITY"
                candidate_selection_status = "EXCLUDED_INSUFFICIENT_DATA"
            else:
                failure_type = "ECONOMIC"
                candidate_selection_status = "EXCLUDED_ECONOMIC"
        else:
            candidate_selection_status = "PASSED_FILTER"

        strategy_id = self.config.strategy_id or self.config.name
        strategy_version = self.config.version

        strat_eval = StrategyEvaluationResult(
            ticker=candidate.ticker,
            strategy_id=strategy_id,
            strategy_version=strategy_version,
            strategy_config_hash=self._compute_config_hash(),
            filter_engine_version=self.VERSION,
            run_id=run_id,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
            overall_status=gate_res.status,
            gate_results={gate_res.gate_id: gate_res},
            warnings=list(dict.fromkeys(gate_res.warnings)),
            insufficient_data=list(dict.fromkeys(gate_res.insufficient_data)),
            satisfied_branches=[gate_res.satisfied_branch] if gate_res.satisfied_branch else [],
            failure_reasons=gate_res.failure_reasons,
            metrics_used=self._collect_metrics_used(metrics)
        )

        res = ScreeningResult(
            candidate=candidate,
            metrics=metrics,
            passed_fundamental_filter=passed,
            passed_quality=passed,
            passed_valuation=False,
            failure_type=failure_type,
            candidate_selection_status=candidate_selection_status,
            failure_reasons=gate_res.failure_reasons,
            borderline_flags=strat_eval.warnings,
            reasons_failed=gate_res.failure_reasons,
            data_warnings=strat_eval.warnings,
            strategy_id=strategy_id,
            strategy_version=strategy_version,
            run_id=run_id,
            strategy_evaluation=strat_eval
        )
        return res

    def _eval_node(self, node: Union[AtomicRule, LogicalGroup], metrics: MetricsTTM) -> Union[RuleEvaluationResult, GateEvaluationResult]:
        if isinstance(node, AtomicRule):
            return self._eval_atomic_rule(node, metrics)
        elif isinstance(node, LogicalGroup):
            return self._eval_group(node, metrics)
        else:
            raise TypeError(f"Unknown node type in strategy AST: {type(node)}")

    def _eval_atomic_rule(self, rule: AtomicRule, metrics: MetricsTTM) -> RuleEvaluationResult:
        val = getattr(metrics, rule.field, None)
        if rule.field == "market_cap" and getattr(metrics, "market_cap_reconciliation_status", "") == "INSUFFICIENT_MULTI_CLASS_DATA":
            val = None

        if val is None:
            if rule.operator == RuleOperator.NOT_NONE:
                status = EvaluationStatus.FAIL
                reason = rule.failure_reason_template.replace("{field}", rule.field)
                return RuleEvaluationResult(
                    rule_id=rule.rule_id,
                    metric=rule.field,
                    observed_value=None,
                    threshold=rule.threshold,
                    period=rule.period,
                    status=status,
                    failure_reason=reason,
                    missing_data=True
                )
            else:
                if rule.warning_only:
                    return RuleEvaluationResult(
                        rule_id=rule.rule_id,
                        metric=rule.field,
                        observed_value=None,
                        threshold=rule.threshold,
                        period=rule.period,
                        status=EvaluationStatus.WARNING,
                        failure_reason=f"{rule.field} is missing",
                        missing_data=True
                    )
                else:
                    return RuleEvaluationResult(
                        rule_id=rule.rule_id,
                        metric=rule.field,
                        observed_value=None,
                        threshold=rule.threshold,
                        period=rule.period,
                        status=EvaluationStatus.INSUFFICIENT_DATA,
                        failure_reason=f"{rule.field} is missing / insufficient data",
                        missing_data=True
                    )

        passed = False
        if rule.operator == RuleOperator.GT:
            passed = val > rule.threshold
        elif rule.operator == RuleOperator.GTE:
            passed = val >= rule.threshold
        elif rule.operator == RuleOperator.LT:
            passed = val < rule.threshold
        elif rule.operator == RuleOperator.LTE:
            passed = val <= rule.threshold
        elif rule.operator == RuleOperator.EQ:
            passed = val == rule.threshold
        elif rule.operator == RuleOperator.NE:
            passed = val != rule.threshold
        elif rule.operator == RuleOperator.IN:
            passed = val in rule.threshold
        elif rule.operator == RuleOperator.NOT_NONE:
            passed = True
        else:
            raise ValueError(f"Unsupported operator: {rule.operator}")

        if passed:
            status = EvaluationStatus.PASS
            reason = None
        else:
            if rule.warning_only:
                status = EvaluationStatus.WARNING
            else:
                status = EvaluationStatus.FAIL

            try:
                reason = rule.failure_reason_template.format(value=val, field=rule.field, threshold=rule.threshold)
            except Exception:
                reason = rule.failure_reason_template.replace("{field}", rule.field)

        return RuleEvaluationResult(
            rule_id=rule.rule_id,
            metric=rule.field,
            observed_value=val,
            threshold=rule.threshold,
            period=rule.period,
            status=status,
            failure_reason=reason,
            missing_data=False
        )

    def _eval_group(self, group: LogicalGroup, metrics: MetricsTTM) -> GateEvaluationResult:
        children_results = []
        failure_reasons = []
        warnings = []
        insufficient_data = []
        satisfied_branch = None

        if group.group_type == GroupType.NOT:
            if not group.rules:
                return GateEvaluationResult(
                    gate_id=group.group_id,
                    group_type=group.group_type,
                    status=EvaluationStatus.PASS
                )
            child_res = self._eval_node(group.rules[0], metrics)
            children_results.append(child_res)

            if child_res.status == EvaluationStatus.PASS:
                status = EvaluationStatus.FAIL
                failure_reasons.append(f"NOT condition failed on {getattr(child_res, 'rule_id', getattr(child_res, 'gate_id', ''))}")
            elif child_res.status == EvaluationStatus.FAIL:
                status = EvaluationStatus.PASS
            elif child_res.status == EvaluationStatus.INSUFFICIENT_DATA:
                status = EvaluationStatus.INSUFFICIENT_DATA
                insufficient_data.append(f"NOT condition insufficient data on {getattr(child_res, 'rule_id', getattr(child_res, 'gate_id', ''))}")
            else:
                status = child_res.status

            return GateEvaluationResult(
                gate_id=group.group_id,
                group_type=group.group_type,
                status=status,
                children_results=children_results,
                failure_reasons=failure_reasons,
                warnings=warnings,
                insufficient_data=insufficient_data
            )

        for child in group.rules:
            c_res = self._eval_node(child, metrics)
            children_results.append(c_res)

        for c in children_results:
            if isinstance(c, RuleEvaluationResult):
                if c.status == EvaluationStatus.WARNING and c.failure_reason:
                    warnings.append(c.failure_reason)
            elif isinstance(c, GateEvaluationResult):
                warnings.extend(c.warnings)

        if group.group_type == GroupType.ALL:
            has_fail = False
            has_insufficient = False
            all_not_applicable = True

            for c in children_results:
                if c.status != EvaluationStatus.NOT_APPLICABLE:
                    all_not_applicable = False

                if c.status == EvaluationStatus.FAIL:
                    has_fail = True
                    if isinstance(c, RuleEvaluationResult) and c.failure_reason:
                        failure_reasons.append(c.failure_reason)
                    elif isinstance(c, GateEvaluationResult):
                        failure_reasons.extend(c.failure_reasons)
                elif c.status == EvaluationStatus.INSUFFICIENT_DATA:
                    has_insufficient = True
                    if isinstance(c, RuleEvaluationResult) and c.failure_reason:
                        insufficient_data.append(c.failure_reason)
                    elif isinstance(c, GateEvaluationResult):
                        insufficient_data.extend(c.insufficient_data)

            if has_fail:
                status = EvaluationStatus.FAIL
            elif has_insufficient:
                status = EvaluationStatus.INSUFFICIENT_DATA
            elif all_not_applicable and children_results:
                status = EvaluationStatus.NOT_APPLICABLE
            else:
                status = EvaluationStatus.PASS

        elif group.group_type == GroupType.ANY:
            any_pass = False
            has_insufficient = False
            all_not_applicable = True

            for c in children_results:
                if c.status != EvaluationStatus.NOT_APPLICABLE:
                    all_not_applicable = False

                if c.status == EvaluationStatus.PASS:
                    any_pass = True
                    if satisfied_branch is None:
                        satisfied_branch = getattr(c, 'rule_id', getattr(c, 'gate_id', ''))
                elif c.status == EvaluationStatus.INSUFFICIENT_DATA:
                    has_insufficient = True

            if any_pass:
                status = EvaluationStatus.PASS
            elif has_insufficient:
                status = EvaluationStatus.INSUFFICIENT_DATA
                for c in children_results:
                    if isinstance(c, RuleEvaluationResult) and c.status == EvaluationStatus.INSUFFICIENT_DATA:
                        insufficient_data.append(c.failure_reason)
                    elif isinstance(c, GateEvaluationResult):
                        insufficient_data.extend(c.insufficient_data)
            elif all_not_applicable and children_results:
                status = EvaluationStatus.NOT_APPLICABLE
            else:
                status = EvaluationStatus.FAIL
                for c in children_results:
                    if isinstance(c, RuleEvaluationResult) and c.failure_reason:
                        failure_reasons.append(c.failure_reason)
                    elif isinstance(c, GateEvaluationResult):
                        failure_reasons.extend(c.failure_reasons)

        return GateEvaluationResult(
            gate_id=group.group_id,
            group_type=group.group_type,
            status=status,
            satisfied_branch=satisfied_branch,
            children_results=children_results,
            failure_reasons=failure_reasons,
            warnings=warnings,
            insufficient_data=insufficient_data
        )

    def _compute_config_hash(self) -> str:
        s = repr(self.config.root_group)
        return hashlib.sha256(s.encode('utf-8')).hexdigest()[:16]

    def _collect_metrics_used(self, metrics: MetricsTTM) -> Dict[str, Any]:
        used = {}
        if self.config.root_group:
            def _scan(node):
                if isinstance(node, AtomicRule):
                    used[node.field] = getattr(metrics, node.field, None)
                elif isinstance(node, LogicalGroup):
                    for r in node.rules:
                        _scan(r)
            _scan(self.config.root_group)
        return used

    def _evaluate_v1(self, candidate: Candidate, metrics: MetricsTTM) -> ScreeningResult:
        res = ScreeningResult(
            candidate=candidate,
            metrics=metrics,
            passed_quality=True,
            passed_valuation=False
        )

        sic = candidate.sic_code if candidate.sic_code else ""
        is_bank = sic.startswith('60') or sic.startswith('61')
        is_insurance = sic.startswith('63') or sic.startswith('64')
        is_biotech = sic in ['2834', '2835', '2836'] and (metrics.revenue_ttm is None or metrics.revenue_ttm < 10_000_000)
        is_cyclical = sic.startswith('10') or sic.startswith('12') or sic.startswith('13') or sic.startswith('14') or sic.startswith('29') or sic.startswith('49')
        if is_cyclical:
            candidate.is_cyclical = True
            
        res.passed_fundamental_filter = True
        
        # 1. Market Cap Gate
        self._evaluate_rules(res, metrics, self.config.market_cap_rules)
            
        # Dual zone logic for Small Cap legacy compatibility
        dual_zone = (self.config.metadata or {}).get("dual_zone_market_cap_usd")
        if dual_zone and metrics.market_cap and dual_zone[0] <= metrics.market_cap <= dual_zone[1]:
            candidate.dual_zone_eligible = True
            
        # 2. Growth Gate
        growth_rules = self.config.growth_rules.get("DEFAULT", [])
        if is_bank: growth_rules = self.config.growth_rules.get("BANK", [])
        elif is_insurance: growth_rules = self.config.growth_rules.get("INSURANCE", [])
        elif is_biotech: growth_rules = self.config.growth_rules.get("BIOTECH", [])
        elif is_cyclical: growth_rules = self.config.growth_rules.get("CYCLICAL", [])
        self._evaluate_rules(res, metrics, growth_rules)
        
        # 3. Dilution Gate
        dilution_rules = self.config.dilution_rules.get("DEFAULT", [])
        if is_bank: dilution_rules = self.config.dilution_rules.get("BANK", self.config.dilution_rules.get("DEFAULT", []))
        elif is_insurance: dilution_rules = self.config.dilution_rules.get("INSURANCE", self.config.dilution_rules.get("DEFAULT", []))
        elif is_biotech: dilution_rules = self.config.dilution_rules.get("BIOTECH", [])
        elif is_cyclical: dilution_rules = self.config.dilution_rules.get("CYCLICAL", [])
        self._evaluate_rules(res, metrics, dilution_rules)
        
        # 4. Solvency Gate
        solvency_rules = self.config.solvency_rules.get("DEFAULT", [])
        if is_bank: solvency_rules = self.config.solvency_rules.get("BANK", [])
        elif is_insurance: solvency_rules = self.config.solvency_rules.get("INSURANCE", [])
        elif is_biotech: solvency_rules = self.config.solvency_rules.get("BIOTECH", self.config.solvency_rules.get("DEFAULT", []))
        elif is_cyclical: solvency_rules = self.config.solvency_rules.get("CYCLICAL", [])
        self._evaluate_rules(res, metrics, solvency_rules)

        res.passed_quality = res.passed_fundamental_filter
        return res
        
    def _evaluate_rules(self, res: ScreeningResult, metrics: MetricsTTM, rules: List[FilterRule]) -> bool:
        failed = False
        for rule in rules:
            if rule.operator == Operator.CUSTOM and rule.custom_eval:
                passed, failure_type, failure_reason = rule.custom_eval(metrics)
                if not passed:
                    res.passed_fundamental_filter = False
                    res.failure_type = failure_type
                    res.failure_reasons.append(failure_reason)
                    failed = True
                continue
                
            val = getattr(metrics, rule.field, None)
            passed = True
            
            if rule.operator == Operator.NOT_NONE:
                passed = val is not None
            elif rule.operator == Operator.EQ:
                passed = val == rule.value
            elif rule.operator == Operator.NEQ:
                passed = val != rule.value
            else:
                if val is None:
                    passed = False
                elif rule.operator == Operator.GT:
                    passed = val > rule.value
                elif rule.operator == Operator.GTE:
                    passed = val >= rule.value
                elif rule.operator == Operator.LT:
                    passed = val < rule.value
                elif rule.operator == Operator.LTE:
                    passed = val <= rule.value
                    
            if not passed:
                res.passed_fundamental_filter = False
                res.failure_type = rule.failure_type
                # format reason template safely
                reason = rule.failure_reason_template
                if "{value" in reason and val is not None:
                    # simplistic format replacement for {value:.2%}
                    try:
                        reason = reason.format(value=val, field=rule.field)
                    except:
                        reason = rule.failure_reason_template.replace("{field}", rule.field)
                else:
                    reason = reason.replace("{field}", rule.field)
                res.failure_reasons.append(reason)
                failed = True
                
        return not failed
