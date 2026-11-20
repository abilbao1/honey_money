# -*- coding: utf-8 -*-
"""Unit tests for Offline Analytical Runtime Isolation (Fail-Closed)

and Preservation of candidates_stage1.parquet.

Verifies:
1. OfflineNetworkGuard context manager strictly intercepts:
   - socket.socket.connect
   - socket.create_connection
   - urllib.request.urlopen
   - requests.get / requests.sessions.Session.request
   raising OfflineIsolationError.
2. EdgarProvider(offline_mode=True) never makes live network calls:
   - download_companyfacts_zip() succeeds on valid local archive and raises OfflineIsolationError if missing.
   - get_us_universe() loads from frozen local snapshot.
   - get_submission_details(strict_online_required=True) raises OfflineIsolationError.
3. YFinanceProvider(offline_mode=True) never silently falls back to live network:
   - get_market_data() returns frozen snapshot prices for known tickers.
   - get_market_data() raises OfflineIsolationError when a ticker is absent from the snapshot.
   - get_valuation_metrics() and enrich_market_data() raise OfflineIsolationError in offline mode.
4. macro_provider functions execute 100% offline with zero network calls.
5. CandidateLoader.save_stage1_candidates writes candidates_stage1.parquet using STAGE1_CANDIDATES_SCHEMA (0 pa.null() columns).
6. test_screener_regression_baseline passes 100% offline under OfflineNetworkGuard.
"""

import os
import json
import socket
import urllib.request
from pathlib import Path
import pytest
import pyarrow as pa
import pyarrow.parquet as pq

from src.screening.offline import OfflineNetworkGuard, OfflineIsolationError
from src.screening.providers.edgar_provider import EdgarProvider
from src.screening.providers.yfinance_provider import YFinanceProvider
from src.screening.providers.macro_provider import get_macro_data, get_risk_free_rate
from src.screening.candidate_loader import (
    CandidateLoader,
    STAGE1_CANDIDATES_SCHEMA,
    STAGE1_CANDIDATE_SCHEMA,
)
from src.screening.models import (
    Candidate,
    ScreeningResult,
    MetricsTTM,
    StrategyType,
)


def test_offline_network_guard_blocks_network_calls():
    """Gate 1: Verifies OfflineNetworkGuard blocks socket, urllib, and requests."""
    # 1. Inside guard: all live network access raises OfflineIsolationError
    with OfflineNetworkGuard():
        with pytest.raises(OfflineIsolationError, match="NETWORK_ANALYTICAL_RUNTIME_PROHIBITED"):
            s = socket.socket()
            s.connect(("8.8.8.8", 53))

        if hasattr(socket, "create_connection"):
            with pytest.raises(OfflineIsolationError, match="NETWORK_ANALYTICAL_RUNTIME_PROHIBITED"):
                socket.create_connection(("8.8.8.8", 53), timeout=1)

        with pytest.raises(OfflineIsolationError, match="NETWORK_ANALYTICAL_RUNTIME_PROHIBITED"):
            urllib.request.urlopen("https://example.com", timeout=1)

        try:
            import requests
            with pytest.raises(OfflineIsolationError, match="NETWORK_ANALYTICAL_RUNTIME_PROHIBITED"):
                requests.get("https://example.com", timeout=1)
        except ImportError:
            pass

    # 2. Outside guard: methods are restored


@pytest.mark.local_data
def test_edgar_provider_offline_isolation(tmp_path):
    """Gate 2: Verifies EdgarProvider enforces strict offline operation."""
    # Instantiation defaults to offline_mode=True
    ep = EdgarProvider()
    assert ep.offline_mode is True

    # 1. Existing local companyfacts.zip verified without network access
    ep.download_companyfacts_zip()

    # 2. Missing companyfacts.zip raises OfflineIsolationError
    ep.facts_zip_path = tmp_path / "missing_companyfacts.zip"
    with pytest.raises(OfflineIsolationError, match="Local companyfacts.zip snapshot missing"):
        ep.download_companyfacts_zip()

    # 3. get_us_universe loads from local frozen snapshot
    real_ep = EdgarProvider(offline_mode=True)
    univ = real_ep.get_us_universe()
    assert len(univ) > 1000
    assert any(u["symbol"] == "MSFT" for u in univ)

    # 4. get_submission_details in offline mode
    # Strict online raises
    with pytest.raises(OfflineIsolationError, match="Live submission details request prohibited"):
        real_ep.get_submission_details("0000789019", strict_online_required=True)

    # Permissive offline returns local cache or empty dict without network
    details = real_ep.get_submission_details("0000789019", strict_online_required=False)
    assert isinstance(details, dict)


@pytest.mark.local_data
def test_yfinance_provider_offline_isolation():
    """Gate 3: Verifies YFinanceProvider enforces fail-closed offline semantics."""
    yf = YFinanceProvider()
    assert yf.offline_mode is True

    # 1. Known tickers load from frozen market data snapshot
    sample_tickers = ["MSFT", "NVDA", "AVGO", "MNST", "FICO"]
    mkt = yf.get_market_data(sample_tickers)
    for t in sample_tickers:
        assert t in mkt
        assert mkt[t]["price"] is not None
        assert mkt[t]["price_source"] == "FROZEN_MARKET_DATA_SNAPSHOT"

    # 2. Missing ticker raises OfflineIsolationError (zero silent network fallback)
    with pytest.raises(OfflineIsolationError, match="Market data snapshot missing or incomplete"):
        yf.get_market_data(["NON_EXISTENT_UNKNOWN_TICKER_12345"])

    # 3. get_valuation_metrics and enrich_market_data raise OfflineIsolationError in offline mode
    with pytest.raises(OfflineIsolationError, match="valuation/enrichment calls are prohibited in offline mode"):
        yf.get_valuation_metrics(["MSFT"])

    with pytest.raises(OfflineIsolationError, match="valuation/enrichment calls are prohibited in offline mode"):
        yf.enrich_market_data(["MSFT"])


def test_macro_provider_offline_deterministic():
    """Gate 4: Verifies macro_provider executes 100% offline with deterministic outputs."""
    with OfflineNetworkGuard():
        rf = get_risk_free_rate(offline_mode=True, data_cutoff="2026-09-26")
        assert rf["risk_free_rate"] > 0
        assert rf["risk_free_rate_source"] == "FROZEN_MACRO_POLICY_SNAPSHOT"
        assert rf["risk_free_rate_date"] == "2026-09-26"

        macro = get_macro_data(offline_mode=True, data_cutoff="2026-09-26")
        assert macro["risk_free_rate"] > 0
        assert "equity_risk_premium" in macro
        assert "country_risk_premium" in macro


def test_candidate_loader_preserves_stage1_candidates(tmp_path):
    """Gate 5: Verifies CandidateLoader.save_stage1_candidates writes candidates_stage1.parquet

    using explicit STAGE1_CANDIDATES_SCHEMA with zero null types.
    """
    # 1. Verify schema definition
    assert STAGE1_CANDIDATE_SCHEMA == STAGE1_CANDIDATES_SCHEMA
    assert len(STAGE1_CANDIDATES_SCHEMA) == 39
    for field in STAGE1_CANDIDATES_SCHEMA:
        assert not pa.types.is_null(field.type), f"Field {field.name} has forbidden null type"

    # 2. Build synthetic screening results
    c1 = Candidate(
        ticker="TEST1",
        company_name="Test Company One",
        cik="0001234567",
        market_cap=5000000000.0,
        sector="Technology",
        industry="Software",
        exchange="NASDAQ",
        sic_code="7372",
        sic_description="Prepackaged Software",
    )
    m1 = MetricsTTM(
        ticker="TEST1",
        price=150.0,
        market_cap=5000000000.0,
        revenue_ttm=1000000000.0,
        revenue_growth_yoy=0.25,
        revenue_cagr_3y=0.20,
        roic=0.18,
        wacc=0.08,
        roic_wacc_spread=0.10,
        fcf_margin=0.22,
        fcf_share_cagr_3y=0.15,
        diluted_shares_growth_yoy=0.01,
        cash_runway_months=36.0,
        adv_20d=25000000.0,
    )
    r1 = ScreeningResult(
        candidate=c1,
        metrics=m1,
        passed_fundamental_filter=True,
        quality_score=85.0,
        valuation_score=75.0,
        reasons_failed=[],
        data_warnings=[],
        selected_top_50=True,
        strategy_id="MID_LARGE_COMPOUNDER",
        strategy_version="1.0.0",
        run_id="run_h3b_test_001",
    )

    c2 = Candidate(
        ticker="TEST2",
        company_name="Test Company Two",
        cik="0007654321",
        market_cap=1200000000.0,
    )
    m2 = MetricsTTM(ticker="TEST2", price=30.0, market_cap=1200000000.0)
    r2 = ScreeningResult(
        candidate=c2,
        metrics=m2,
        passed_fundamental_filter=False,
        failure_type="ECONOMIC",
        failure_reasons=["ROIC below threshold"],
        quality_score=40.0,
        valuation_score=30.0,
        reasons_failed=["ROIC below threshold"],
        data_warnings=["High dilution"],
        selected_top_50=False,
        strategy_id="MID_LARGE_COMPOUNDER",
        strategy_version="1.0.0",
        run_id="run_h3b_test_001",
    )

    loader = CandidateLoader(output_dir=str(tmp_path))
    out_file = loader.save_stage1_candidates(
        [r1, r2],
        strategy="mid-large",
        data_cutoff="2026-09-26",
        output_dir=str(tmp_path),
    )

    assert os.path.exists(out_file)
    assert os.path.basename(out_file) == "candidates_stage1.parquet"

    strategy_file = tmp_path / "candidates_stage1_mid-large.parquet"
    assert strategy_file.exists()

    # Read back and verify schema compliance and row contents
    table = pq.read_table(out_file)
    assert table.schema.equals(STAGE1_CANDIDATES_SCHEMA)
    assert table.num_rows == 2

    df = table.to_pandas()
    assert list(df["ticker"]) == ["TEST1", "TEST2"]
    assert list(df["passed_fundamental_filter"]) == [True, False]
    assert list(df["selected_top_50"]) == [True, False]
    assert list(df["data_cutoff"]) == ["2026-09-26", "2026-09-26"]


@pytest.mark.local_data
def test_screener_regression_baseline_runs_under_network_guard():
    """Gate 6: Confirms the official screener regression baseline executes 100% offline under OfflineNetworkGuard."""
    repo_root = Path(__file__).resolve().parent.parent.parent
    baseline_test_path = repo_root / "tests" / "screening" / "test_screener_regression_baseline.py"
    assert baseline_test_path.exists()

    with OfflineNetworkGuard():
        exit_code = pytest.main([str(baseline_test_path), "-q"])
        assert exit_code == 0, f"Baseline screener regression failed under network guard: {exit_code}"
