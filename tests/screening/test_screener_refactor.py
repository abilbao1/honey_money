import pytest
from src.screening.filter_engine import FilterEngine
from src.screening.strategy_loader import get_strategy
from src.screening.config.strategies import StrategyConfig, FilterRule, Operator
from src.screening.models import Candidate, MetricsTTM, GateStatus

def test_invalid_strategy():
    with pytest.raises(ValueError):
        get_strategy("invalid_strat")



def test_small_cap_strategy():
    strat = get_strategy("small")
    engine = FilterEngine(strat)
    
    cand = Candidate(ticker="SML", company_name="Small", market_cap=500_000_000, cik="123")
    m = MetricsTTM(ticker="SML", market_cap=500_000_000)
    
    # Needs gate statuses to pass
    m.revenue_gate_status = GateStatus.PASS
    m.dilution_gate_status = GateStatus.PASS
    m.solvency_gate_status = GateStatus.PASS
    
    res = engine.evaluate(cand, m)
    assert res.passed_fundamental_filter
