import pytest
from src.screening.models import (
    MetricsTTM, Candidate, EvaluationStatus, GroupType, RuleOperator,
    AtomicRule, LogicalGroup
)
from src.screening.config.strategies import StrategyConfig
from src.screening.filter_engine import FilterEngine

def test_rule_scale_validation():
    # Percentage fields should reject values > 1.0 (e.g. 12 instead of 0.12)
    with pytest.raises(ValueError, match='Threshold must be in decimal form'):
        AtomicRule(rule_id='r1', field='fcf_margin', operator=RuleOperator.GTE, threshold=12.0)
        
    with pytest.raises(ValueError, match='Threshold must be in decimal form'):
        AtomicRule(rule_id='r2', field='revenue_growth_ttm_yoy', operator=RuleOperator.GTE, threshold=15.0)

    # Valid decimal thresholds must pass
    rule = AtomicRule(rule_id='r3', field='fcf_margin', operator=RuleOperator.GTE, threshold=0.12)
    assert rule.threshold == 0.12

def test_group_all_semantics():
    r1 = AtomicRule(rule_id='r1', field='revenue_growth_ttm_yoy', operator=RuleOperator.GTE, threshold=0.05)
    r2 = AtomicRule(rule_id='r2', field='fcf_margin', operator=RuleOperator.GTE, threshold=0.10)
    group = LogicalGroup(group_id='all_group', group_type=GroupType.ALL, rules=[r1, r2])
    strat = StrategyConfig(name='test_all', root_group=group)
    engine = FilterEngine(strat)

    cand = Candidate(ticker='TEST', company_name='Test')
    
    # 1. Both pass -> PASS
    m = MetricsTTM(ticker='TEST', revenue_growth_ttm_yoy=0.10, fcf_margin=0.15)
    res = engine.evaluate(cand, m)
    assert res.passed_fundamental_filter is True
    assert res.strategy_evaluation.overall_status == EvaluationStatus.PASS

    # 2. One fails -> FAIL
    m = MetricsTTM(ticker='TEST', revenue_growth_ttm_yoy=0.02, fcf_margin=0.15)
    res = engine.evaluate(cand, m)
    assert res.passed_fundamental_filter is False
    assert res.strategy_evaluation.overall_status == EvaluationStatus.FAIL

    # 3. One missing -> INSUFFICIENT_DATA
    m = MetricsTTM(ticker='TEST', revenue_growth_ttm_yoy=0.10, fcf_margin=None)
    res = engine.evaluate(cand, m)
    assert res.passed_fundamental_filter is False
    assert res.strategy_evaluation.overall_status == EvaluationStatus.INSUFFICIENT_DATA
    assert res.failure_type == 'DATA_QUALITY'

def test_group_any_semantics():
    r1 = AtomicRule(rule_id='path_a', field='revenue_growth_ttm_yoy', operator=RuleOperator.GTE, threshold=0.15)
    r2 = AtomicRule(rule_id='path_b', field='revenue_cagr_3y', operator=RuleOperator.GTE, threshold=0.10)
    group = LogicalGroup(group_id='any_group', group_type=GroupType.ANY, rules=[r1, r2])
    strat = StrategyConfig(name='test_any', root_group=group)
    engine = FilterEngine(strat)

    cand = Candidate(ticker='TEST', company_name='Test')

    # 1. First passes, second fails -> PASS and satisfied_branch is path_a
    m = MetricsTTM(ticker='TEST', revenue_growth_ttm_yoy=0.20, revenue_cagr_3y=0.02)
    res = engine.evaluate(cand, m)
    assert res.passed_fundamental_filter is True
    assert res.strategy_evaluation.overall_status == EvaluationStatus.PASS
    assert 'path_a' in res.strategy_evaluation.satisfied_branches

    # 2. Both fail -> FAIL
    m = MetricsTTM(ticker='TEST', revenue_growth_ttm_yoy=0.05, revenue_cagr_3y=0.02)
    res = engine.evaluate(cand, m)
    assert res.passed_fundamental_filter is False
    assert res.strategy_evaluation.overall_status == EvaluationStatus.FAIL

    # 3. One fails, other missing -> INSUFFICIENT_DATA (since missing could have passed)
    m = MetricsTTM(ticker='TEST', revenue_growth_ttm_yoy=0.05, revenue_cagr_3y=None)
    res = engine.evaluate(cand, m)
    assert res.passed_fundamental_filter is False
    assert res.strategy_evaluation.overall_status == EvaluationStatus.INSUFFICIENT_DATA

    # 4. One missing, but other passes -> PASS!
    m = MetricsTTM(ticker='TEST', revenue_growth_ttm_yoy=0.20, revenue_cagr_3y=None)
    res = engine.evaluate(cand, m)
    assert res.passed_fundamental_filter is True

def test_group_not_semantics():
    r1 = AtomicRule(rule_id='r1', field='revenue_growth_ttm_yoy', operator=RuleOperator.LT, threshold=0.0)
    not_group = LogicalGroup(group_id='not_neg', group_type=GroupType.NOT, rules=[r1])
    strat = StrategyConfig(name='test_not', root_group=not_group)
    engine = FilterEngine(strat)

    cand = Candidate(ticker='TEST', company_name='Test')

    # If growth is positive, r1 fails (< 0), so NOT(r1) passes
    m = MetricsTTM(ticker='TEST', revenue_growth_ttm_yoy=0.10)
    res = engine.evaluate(cand, m)
    assert res.passed_fundamental_filter is True

    # If growth is negative, r1 passes (< 0), so NOT(r1) fails
    m = MetricsTTM(ticker='TEST', revenue_growth_ttm_yoy=-0.05)
    res = engine.evaluate(cand, m)
    assert res.passed_fundamental_filter is False

def test_warning_only_rule():
    r1 = AtomicRule(rule_id='r_warn', field='gross_profit_cagr_3y', operator=RuleOperator.GT, threshold=0.0, warning_only=True)
    r2 = AtomicRule(rule_id='r_pass', field='revenue_growth_ttm_yoy', operator=RuleOperator.GTE, threshold=0.05)
    group = LogicalGroup(group_id='root', group_type=GroupType.ALL, rules=[r1, r2])
    strat = StrategyConfig(name='test_warn', root_group=group)
    engine = FilterEngine(strat)

    cand = Candidate(ticker='TEST', company_name='Test')

    # GP CAGR <= 0 fails r1, but warning_only means group still PASSES with warning
    m = MetricsTTM(ticker='TEST', gross_profit_cagr_3y=-0.02, revenue_growth_ttm_yoy=0.10)
    res = engine.evaluate(cand, m)
    assert res.passed_fundamental_filter is True
    assert res.strategy_evaluation.overall_status == EvaluationStatus.PASS
    assert len(res.borderline_flags) > 0
