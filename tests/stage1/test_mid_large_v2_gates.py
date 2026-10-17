import pytest
from src.stage1.models import MetricsTTM, Candidate, EvaluationStatus
from src.stage1.config.strategies import get_strategy
from src.stage1.filter_engine import FilterEngine

@pytest.fixture
def engine():
    strat = get_strategy('mid-large-v2')
    return FilterEngine(strat)

@pytest.fixture
def passing_metrics():
    return MetricsTTM(
        ticker='PASS',
        market_cap=5_000_000_000,
        revenue_cagr_3y=0.12,
        revenue_growth_ttm_yoy=0.08,
        revenue_per_share_cagr_3y=0.10,
        gross_profit_cagr_3y=0.09,
        diluted_shares_growth_yoy=0.01,
        fcf_margin=0.15,
        roic_wacc_spread=0.05,
        roic_historical_stability=True
    )

def test_market_cap_boundary(engine, passing_metrics):
    cand = Candidate(ticker='PASS', company_name='Pass Corp')

    # Exactly 3.6B -> PASS
    passing_metrics.market_cap = 3_600_000_000
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True

    # 3.599B -> FAIL
    passing_metrics.market_cap = 3_599_999_999
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False
    assert any('Market Cap < $3.6B' in r for r in res.failure_reasons)

def test_growth_camino_a_and_b(engine, passing_metrics):
    cand = Candidate(ticker='PASS', company_name='Pass Corp')

    # Camino A active (CAGR 12%, TTM 8%, Rev/Share > 0, GP > 0)
    passing_metrics.revenue_cagr_3y = 0.12
    passing_metrics.revenue_growth_ttm_yoy = 0.08
    passing_metrics.revenue_growth_ttm_yoy_previous_quarter_window = 0.02 # below 10%, but Camino A passes
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True

    # Camino B active (CAGR 5% < 10%, but TTM 16% >= 15% and PrevQ 12% >= 10%)
    passing_metrics.revenue_cagr_3y = 0.05
    passing_metrics.revenue_growth_ttm_yoy = 0.16
    passing_metrics.revenue_growth_ttm_yoy_previous_quarter_window = 0.12
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True

    # Both fail growth
    passing_metrics.revenue_cagr_3y = 0.05
    passing_metrics.revenue_growth_ttm_yoy = 0.04
    passing_metrics.revenue_growth_ttm_yoy_previous_quarter_window = 0.05
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False

def test_growth_quality_guards_rev_per_share_and_gp(engine, passing_metrics):
    cand = Candidate(ticker='PASS', company_name='Pass Corp')

    # Rev/share CAGR <= 0 fails both paths
    passing_metrics.revenue_cagr_3y = 0.20
    passing_metrics.revenue_growth_ttm_yoy = 0.20
    passing_metrics.revenue_growth_ttm_yoy_previous_quarter_window = 0.20
    passing_metrics.revenue_per_share_cagr_3y = -0.01 # Share dilution eroded per-share growth!
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False

    # GP CAGR <= 0 fails both paths
    passing_metrics.revenue_per_share_cagr_3y = 0.05
    passing_metrics.gross_profit_cagr_3y = 0.0 # Zero gross profit growth
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False

def test_missing_growth_data_not_collapsed_to_zero(engine, passing_metrics):
    cand = Candidate(ticker='PASS', company_name='Pass Corp')

    # Missing gross_profit_cagr_3y should yield INSUFFICIENT_DATA, not silent zero
    passing_metrics.gross_profit_cagr_3y = None
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False
    assert res.failure_type == 'DATA_QUALITY'
    assert res.strategy_evaluation.overall_status == EvaluationStatus.INSUFFICIENT_DATA

def test_dilution_gate(engine, passing_metrics):
    cand = Candidate(ticker='PASS', company_name='Pass Corp')

    # Exactly 2% passes (<= 0.02)
    passing_metrics.diluted_shares_growth_yoy = 0.02
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True

    # 2.01% fails
    passing_metrics.diluted_shares_growth_yoy = 0.0201
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False
    assert any('Dilution > 2%' in r for r in res.failure_reasons)

def test_fcf_branch_a(engine, passing_metrics):
    cand = Candidate(ticker='PASS', company_name='Pass Corp')

    # FCF Margin >= 12% passes directly without needing Rama B checks
    passing_metrics.fcf_margin = 0.12
    passing_metrics.roic_wacc_spread = -0.05 # Even if spread is negative
    passing_metrics.roic_historical_stability = False # Even if stability is False
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True

def test_fcf_branch_b_unlocked(engine, passing_metrics):
    cand = Candidate(ticker='PASS', company_name='Pass Corp')

    # FCF Margin = 10% (between 8% and 12%)
    passing_metrics.fcf_margin = 0.10
    passing_metrics.roic_wacc_spread = 0.035 # >= 3pp
    passing_metrics.roic_historical_stability = True # >= 10% in last 3 FY
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True

    # Rama B fails if stability is False
    passing_metrics.roic_historical_stability = False
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False

    # Rama B fails if spread < 3pp
    passing_metrics.roic_historical_stability = True
    passing_metrics.roic_wacc_spread = 0.025
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False

    # Rama B yields INSUFFICIENT_DATA if historical stability is None
    passing_metrics.roic_historical_stability = None
    passing_metrics.roic_wacc_spread = 0.04
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False
    assert res.failure_type == 'DATA_QUALITY'
