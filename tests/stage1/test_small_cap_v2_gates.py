import pytest
from src.stage1.models import MetricsTTM, Candidate, EvaluationStatus
from src.stage1.config.strategies import get_strategy
from src.stage1.filter_engine import FilterEngine

@pytest.fixture
def engine():
    strat = get_strategy('small-cap-v2')
    return FilterEngine(strat)

@pytest.fixture
def passing_metrics():
    return MetricsTTM(
        ticker='SCPASS',
        market_cap=1_500_000_000,
        revenue_growth_ttm_yoy=0.18,
        revenue_growth_ttm_yoy_previous_quarter_window=0.12,
        revenue_cagr_3y=0.15,
        gross_profit_cagr_3y=0.10,
        dilution_ttm_yoy=0.04,
        ebitda_ttm=50_000_000,
        net_debt=50_000_000,
        net_debt_to_ebitda=1.0,
        adv_20d=5_000_000
    )

def test_market_cap_boundaries_inclusive(engine, passing_metrics):
    cand = Candidate(ticker='SC', company_name='Small Corp')

    # Lower bound: exactly 300M passes
    passing_metrics.market_cap = 300_000_000
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True

    # 299.999M fails
    passing_metrics.market_cap = 299_999_999
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False
    assert any('Market Cap < $300M' in r for r in res.failure_reasons)

    # Upper bound: exactly 4.4B passes
    passing_metrics.market_cap = 4_400_000_000
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True

    # 4.400001B fails
    passing_metrics.market_cap = 4_400_000_001
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False
    assert any('Market Cap > $4.4B' in r for r in res.failure_reasons)

def test_growth_and_gross_profit_warning(engine, passing_metrics):
    cand = Candidate(ticker='SC', company_name='Small Corp')

    # Camino A passes (TTM 18%, PrevQ 12%)
    passing_metrics.revenue_growth_ttm_yoy = 0.18
    passing_metrics.revenue_growth_ttm_yoy_previous_quarter_window = 0.12
    passing_metrics.revenue_cagr_3y = 0.05
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True

    # Negative gross profit CAGR should generate WARNING, but NOT FAIL the candidate
    passing_metrics.gross_profit_cagr_3y = -0.05
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True
    assert any('Gross Profit CAGR 3Y <= 0%' in w for w in res.borderline_flags)

def test_dilution_exact_six_percent_passes(engine, passing_metrics):
    cand = Candidate(ticker='SC', company_name='Small Corp')

    # Exactly 6.0% (0.06) MUST PASS (fixing historical < 0.06 bug)
    passing_metrics.dilution_ttm_yoy = 0.06
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True

    # 6.001% fails
    passing_metrics.dilution_ttm_yoy = 0.0601
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False
    assert any('Dilution TTM YoY > 6%' in r for r in res.failure_reasons)

def test_solvency_rama_a_ebitda_positive(engine, passing_metrics):
    cand = Candidate(ticker='SC', company_name='Small Corp')

    passing_metrics.ebitda_ttm = 10_000_000
    passing_metrics.net_debt_to_ebitda = 3.0 # exactly 3.0x passes
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True

    passing_metrics.net_debt_to_ebitda = 3.01 # > 3.0x fails
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False

def test_solvency_rama_b_burning_with_runway(engine, passing_metrics):
    cand = Candidate(ticker='SC', company_name='Small Corp')

    # EBITDA <= 0, Cash Burning == True, Runway >= 18 months -> PASS
    passing_metrics.ebitda_ttm = -5_000_000
    passing_metrics.cash_burning = True
    passing_metrics.cash_runway_months = 18.0 # exactly 18m passes
    passing_metrics.net_debt_to_ebitda = 99.0 # irrelevant in Rama B
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True

    # Runway 17.9 months -> FAIL
    passing_metrics.cash_runway_months = 17.9
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False

def test_solvency_rama_c_non_burning_requires_net_debt_lte_zero(engine, passing_metrics):
    cand = Candidate(ticker='SC', company_name='Small Corp')

    # EBITDA <= 0, Cash Burning == False, Net Debt <= 0 -> PASS
    passing_metrics.ebitda_ttm = -5_000_000
    passing_metrics.cash_burning = False
    passing_metrics.net_debt = 0.0 # Zero net debt passes
    passing_metrics.cash_runway_months = None # NOT_APPLICABLE
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True

    # Net Debt > 0 (even ) MUST FAIL (no automatic pass!)
    passing_metrics.net_debt = 1.0
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is False

def test_liquidity_low_adv_warning_only(engine, passing_metrics):
    cand = Candidate(ticker='SC', company_name='Small Corp')

    # ADV <  gives WARNING, does NOT fail fundamental filter
    passing_metrics.adv_20d = 800_000
    res = engine.evaluate(cand, passing_metrics)
    assert res.passed_fundamental_filter is True
    assert any('ADV 20D < $2M' in w for w in res.borderline_flags)

def test_universe_overlap_dual_evaluation():
    cand = Candidate(ticker='OVERLAP', company_name='Overlap Inc', market_cap=4_000_000_000)
    m = MetricsTTM(
        ticker='OVERLAP',
        market_cap=4_000_000_000,
        revenue_cagr_3y=0.15,
        revenue_growth_ttm_yoy=0.16,
        revenue_growth_ttm_yoy_previous_quarter_window=0.12,
        revenue_per_share_cagr_3y=0.10,
        gross_profit_cagr_3y=0.10,
        diluted_shares_growth_yoy=0.01,
        dilution_ttm_yoy=0.01,
        fcf_margin=0.15,
        ebitda_ttm=200_000_000,
        net_debt=100_000_000,
        net_debt_to_ebitda=0.5,
        adv_20d=10_000_000
    )

    ml_engine = FilterEngine(get_strategy('mid-large-v2'))
    sc_engine = FilterEngine(get_strategy('small-cap-v2'))

    res_ml = ml_engine.evaluate(cand, m, run_id='run_2026_09_04')
    res_sc = sc_engine.evaluate(cand, m, run_id='run_2026_09_04')

    # Both must pass fundamental filter in the overlap band
    assert res_ml.passed_fundamental_filter is True
    assert res_sc.passed_fundamental_filter is True

    # Candidate has dual zone eligibility marked
    assert cand.dual_zone_eligible is True

    # Logical identities are distinct
    key_ml = (res_ml.candidate.ticker, res_ml.strategy_id, res_ml.strategy_version, res_ml.run_id)
    key_sc = (res_sc.candidate.ticker, res_sc.strategy_id, res_sc.strategy_version, res_sc.run_id)

    assert key_ml == ('OVERLAP', 'MID_LARGE_COMPOUNDER', '2.0.0', 'run_2026_09_04')
    assert key_sc == ('OVERLAP', 'SMALL_CAP_ASYMMETRY', '2.0.0', 'run_2026_09_04')
    assert key_ml != key_sc
