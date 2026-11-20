from tests.conftest import METRIC_GATES
import pytest
import os
import pandas as pd
from src.fetch.sec_universe import load_universe
from src.screening.providers.edgar_provider import EdgarProvider
from src.screening.providers.yfinance_provider import YFinanceProvider
from src.screening.metrics import calculate_edgar_metrics
from src.screening.models import Candidate, StrategyType, MetricsTTM
from src.screening.filter_engine import FilterEngine
from src.screening.strategy_loader import get_strategy
from src.screening.config.settings import settings

@pytest.mark.local_data
def test_representative_baseline_companies_pass_with_market_data():
    sample_tickers = ['MSFT', 'NVDA', 'AVGO', 'MNST', 'FICO']
    strat = get_strategy('mid-large')
    engine = FilterEngine(strat)
    edgar = EdgarProvider()
    
    if not os.path.exists(settings.FACTS_ZIP_PATH) and not os.path.exists(settings.SEC_DIR):
        pytest.skip("SEC companyfacts cache not available in environment")
        
    universe = load_universe("2026-10-08")
    univ_map = {u['symbol']: u for u in universe}
    
    selected_univ = [univ_map[t] for t in sample_tickers if t in univ_map]
    sec_data = edgar.process_company_facts_bulk(selected_univ, concepts=strat.get_required_concepts())
    yf = YFinanceProvider()
    bulk_prices = yf.get_market_data(sample_tickers, data_cutoff="2026-10-08")
    
    for t in sample_tickers:
        u = univ_map[t]
        data = sec_data.get(t)
        assert data is not None, f"Company facts missing for {t}"
        md = bulk_prices.get(t, {})
        metrics = calculate_edgar_metrics(t, data, md, gates=METRIC_GATES)
        cand = Candidate(ticker=t, company_name=u['name'], market_cap=metrics.market_cap or 0.0, cik=str(u.get('cik', '')).zfill(10), sic_code=str(u.get('sic', '')), exchange=u.get('exchange', ''))
        res = engine.evaluate(cand, metrics)
        assert res.passed_fundamental_filter, f'{t} failed: {res.failure_reasons}'

def test_missing_cache_skips_without_false_pass():
    """Validates that empty metrics evaluation fails fundamental filter and produces explicit failure reasons, never a false pass."""
    strat = get_strategy('mid-large')
    engine = FilterEngine(strat)
    cand = Candidate(ticker='EMPTY', company_name='Empty Corp', market_cap=10000000000.0, cik='0000000000')
    empty_metrics = MetricsTTM(ticker='EMPTY')
    res = engine.evaluate(cand, empty_metrics)
    assert not res.passed_fundamental_filter, "Empty metrics must never pass fundamental filter"
    assert len(res.failure_reasons) > 0, "Missing metrics must produce explicit failure reasons"
