import pytest
import ast
import os
from datetime import datetime, timedelta
from typing import get_type_hints

from src.stage1.filter_engine import FilterEngine
from src.stage1.config.strategies import get_strategy
from src.stage1.models import Candidate, MetricsTTM, StrategyType, GateStatus
from src.stage1.config.settings import settings
from src.stage1.metrics import calculate_edgar_metrics, calculate_strict_ttm, build_discrete_quarters


def test_mid_large_rejects_low_roic_wacc_spread():
    screener = FilterEngine(get_strategy('mid-large'))
    cand = Candidate(ticker="TEST", company_name="Test", market_cap=5_000_000_000, cik="123", sic_code="7370", exchange="NASDAQ")
    m = MetricsTTM(ticker="TEST", market_cap=5_000_000_000)
    
    # Set all other metrics to pass
    m.revenue_growth_yoy = settings.MID_LARGE_MIN_REV_GROWTH + 0.1
    m.revenue_cagr_3y = settings.MID_LARGE_MIN_REV_CAGR_3Y + 0.1
    m.fcf_margin = settings.MID_LARGE_MIN_FCF_MARGIN + 0.1
    m.diluted_shares_growth_yoy = settings.MID_LARGE_MAX_DILUTION - 0.01
    m.revenue_gate_status = GateStatus.PASS
    m.dilution_gate_status = GateStatus.PASS
    m.solvency_gate_status = GateStatus.PASS
    
    # Fail ROIC-WACC spread
    m.roic_wacc_spread = settings.MID_LARGE_MIN_ROIC_WACC_SPREAD - 0.01
    
    res = screener.evaluate(cand, m)
    assert res.passed_fundamental_filter is False
    assert any("ROIC-WACC Spread" in r for r in res.failure_reasons)
    
    # Pass ROIC-WACC spread
    m.roic_wacc_spread = settings.MID_LARGE_MIN_ROIC_WACC_SPREAD + 0.01
    res = screener.evaluate(cand, m)
    assert res.passed_fundamental_filter is True

def test_sector_edge_cases():
    screener = FilterEngine(get_strategy('mid-large'))
    
    # 1. Banks/Insurance SIC Bounds
    cand = Candidate(ticker="BANK", company_name="Bank", market_cap=4_000_000_000, cik="123", sic_code="6099", exchange="NASDAQ")
    m = MetricsTTM(ticker="BANK", market_cap=4_000_000_000)
    m.tbv_per_share_growth_yoy = 0.16
    m.efficiency_ratio_ttm = 0.60
    m.provision_to_loans = 0.02
    m.revenue_gate_status = GateStatus.PASS
    m.dilution_gate_status = GateStatus.PASS
    m.solvency_gate_status = GateStatus.PASS
    m.diluted_shares_growth_yoy = 0.01
    res = screener.evaluate(cand, m)
    assert res.passed_fundamental_filter is True
    
    # 2. TBV growth exactly 15% (<= fails)
    m.tbv_per_share_growth_yoy = 0.15
    res = screener.evaluate(cand, m)
    assert res.passed_fundamental_filter is False
    assert any("TBV Growth <= 15%" in r for r in res.failure_reasons)
    
    # 3. Biotech R&D growth exactly 0% (fails)
    cand_bio = Candidate(ticker="BIO", company_name="Bio", market_cap=4_000_000_000, cik="123", sic_code="2834", exchange="NASDAQ")
    m_bio = MetricsTTM(ticker="BIO", market_cap=4_000_000_000, revenue_ttm=5_000_000)
    m_bio.rnd_growth_ttm_yoy = 0.0
    m_bio.revenue_gate_status = GateStatus.PASS
    m_bio.dilution_gate_status = GateStatus.PASS
    m_bio.solvency_gate_status = GateStatus.PASS
    res_bio = screener.evaluate(cand_bio, m_bio)
    assert res_bio.passed_fundamental_filter is False
    assert any("R&D Spend decreasing" in r for r in res_bio.failure_reasons)
    
    # Biotech zero implied price (shares = 0) -> shouldn't crash
    m_bio.rnd_growth_ttm_yoy = 0.10
    m_bio.shares_outstanding_point_in_time = 0
    m_bio.financing_cash_per_new_share = 1.0 # arbitrary
    m_bio.fcf_margin = 0.15
    m_bio.roic_wacc_spread = 0.05
    res_bio2 = screener.evaluate(cand_bio, m_bio)
    assert res_bio2.passed_fundamental_filter is True
    
    # 4. Cyclical Normalized EBITDA exact 20%
    cand_cyc = Candidate(ticker="CYC", company_name="Cyc", market_cap=4_000_000_000, cik="123", sic_code="1040", exchange="NASDAQ")
    m_cyc = MetricsTTM(ticker="CYC", market_cap=4_000_000_000)
    m_cyc.normalized_revenue = 100
    m_cyc.normalized_ebitda = 20 # exactly 20%
    m_cyc.normalized_fcf = 10 # exactly 10% (>5%)
    m_cyc.revenue_gate_status = GateStatus.PASS
    m_cyc.dilution_gate_status = GateStatus.PASS
    m_cyc.solvency_gate_status = GateStatus.PASS
    res_cyc = screener.evaluate(cand_cyc, m_cyc)
    assert res_cyc.passed_fundamental_filter is True
    
    m_cyc.normalized_ebitda = 19.9 # < 20%
    res_cyc = screener.evaluate(cand_cyc, m_cyc)
    assert res_cyc.passed_fundamental_filter is False

def test_attribute_audit():
    metrics_attrs = set(get_type_hints(MetricsTTM).keys())
    candidate_attrs = set(get_type_hints(Candidate).keys())
    
    candidate_attrs.add("is_cyclical")
    candidate_attrs.add("dual_zone_eligible")
    
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    files_to_check = ['src/stage1/screener.py', 'src/stage1/main.py', 'src/stage1/candidate_loader.py']
    
    for filepath in files_to_check:
        full_path = os.path.join(project_root, filepath)
        with open(full_path, 'r', encoding='utf-8') as f:
            tree = ast.parse(f.read())
            
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                if isinstance(node.value, ast.Name):
                    if node.value.id in ['metrics', 'm']:
                        if node.attr not in metrics_attrs and not node.attr.startswith('_'):
                            pytest.fail(f"Attribute '{node.attr}' used on MetricsTTM in {filepath} but does not exist!")
                    elif node.value.id in ['candidate', 'cand']:
                        if node.attr not in candidate_attrs and not node.attr.startswith('_'):
                            pytest.fail(f"Attribute '{node.attr}' used on Candidate in {filepath} but does not exist!")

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
    
    metrics = calculate_edgar_metrics("SMOKE", sec_data, market_data)
    screener = FilterEngine(get_strategy('mid-large'))
    cand = Candidate(ticker="SMOKE", company_name="Smoke", market_cap=metrics.market_cap or 1_000_000_000, cik="123")
    
    res_ml = screener.evaluate(cand, metrics)
    res_sm = screener.evaluate(cand, metrics)
    
    assert res_ml is not None
    assert res_sm is not None
