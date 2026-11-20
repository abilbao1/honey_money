from tests.conftest import METRIC_GATES
import pytest
import ast
import os
from datetime import datetime, timedelta
from typing import get_type_hints

from src.screening.filter_engine import FilterEngine
from src.screening.strategy_loader import get_strategy
from src.screening.models import Candidate, MetricsTTM, StrategyType, GateStatus
from src.screening.config.settings import settings
from src.screening.metrics import calculate_edgar_metrics, calculate_strict_ttm, build_discrete_quarters





def test_dilution_ttm_weighted():
    facts = [
        {'start': '2023-04-01', 'end': '2023-06-30', 'val': 200, 'frame': 'CY2023Q2'},
        {'start': '2023-01-01', 'end': '2023-03-31', 'val': 100, 'frame': 'CY2023Q1'},
        {'start': '2022-10-01', 'end': '2022-12-31', 'val': 50,  'frame': 'CY2022Q4'},
        {'start': '2022-07-01', 'end': '2022-09-30', 'val': 50,  'frame': 'CY2022Q3'}
    ]
    
    val, cnt, conf = calculate_strict_ttm(facts, is_average=True)
    assert val is not None
    assert cnt == 4



def test_smoke_end_to_end():
    sec_data = {
        'quarterly': {
            'revenue': [
                {'end': '2023-12-31', 'val': 1000, 'frame': 'CY2023Q4'},
                {'end': '2023-09-30', 'val': 1000, 'frame': 'CY2023Q3'},
                {'end': '2023-06-30', 'val': 1000, 'frame': 'CY2023Q2'},
                {'end': '2023-03-31', 'val': 1000, 'frame': 'CY2023Q1'},
                {'end': '2022-12-31', 'val': 800, 'frame': 'CY2022Q4'},
                {'end': '2022-09-30', 'val': 800, 'frame': 'CY2022Q3'},
                {'end': '2022-06-30', 'val': 800, 'frame': 'CY2022Q2'},
                {'end': '2022-03-31', 'val': 800, 'frame': 'CY2022Q1'}
            ],
            'net_income': [
                {'end': '2023-12-31', 'val': 200, 'frame': 'CY2023Q4'}
            ],
            'shares_outstanding': [
                {'end': '2023-12-31', 'val': 10_000_000, 'frame': 'CY2023Q4'}
            ]
        },
        'annual': {}
    }
    market_data = {'price': 100.0, 'beta': 1.1}
    
    metrics = calculate_edgar_metrics("SMOKE", sec_data, market_data, gates=METRIC_GATES)
    screener = FilterEngine(get_strategy('mid-large'))
    cand = Candidate(ticker="SMOKE", company_name="Smoke", market_cap=metrics.market_cap or 1_000_000_000, cik="123")
    
    res_ml = screener.evaluate(cand, metrics)
    res_sm = screener.evaluate(cand, metrics)
    
    assert res_ml is not None
    assert res_sm is not None
