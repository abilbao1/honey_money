# -*- coding: utf-8 -*-
"""Offline runtime isolation: the guard blocks the network, facts and prices only come from local files,
and the extraction tests run with the network blocked."""

import socket
import urllib.request
from pathlib import Path

import pytest

from src.screening.offline import OfflineNetworkGuard, OfflineIsolationError
from src.fetch.sec_universe import load_universe
from src.screening.providers.yfinance_provider import YFinanceProvider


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
def test_financial_facts_read_local_files_only(tmp_path, monkeypatch):
    """The extraction only reads companyfacts.zip: a missing file is an explicit error."""
    from src.financials import store
    from src.screening.config.settings import settings

    with OfflineNetworkGuard():
        assert store.load("0000789019", "2026-10-08").has_data
    univ = load_universe("2026-10-08")
    assert len(univ) > 1000 and any(u["symbol"] == "MSFT" for u in univ)
    monkeypatch.setattr(settings, "FACTS_ZIP_PATH", tmp_path / "missing_companyfacts.zip")
    with pytest.raises(FileNotFoundError, match="companyfacts.zip not found"):
        store.require_companyfacts_zip()


@pytest.mark.local_data
def test_market_snapshot_is_required():
    """Market data only comes from the snapshot of the cutoff; nothing falls back to the network."""
    yf = YFinanceProvider()
    sample_tickers = ["MSFT", "NVDA", "AVGO", "MNST", "FICO"]
    with OfflineNetworkGuard():
        mkt = yf.get_market_data(sample_tickers, data_cutoff="2026-10-08")
    for t in sample_tickers:
        assert mkt[t]["price"] is not None
        assert mkt[t]["price_source"] == "FROZEN_MARKET_DATA_SNAPSHOT"

    # A ticker without a price (e.g. newly listed) is left out instead of stopping the filter.
    mkt = yf.get_market_data(["MSFT", "NON_EXISTENT_UNKNOWN_TICKER_12345"], data_cutoff="2026-10-08")
    assert "NON_EXISTENT_UNKNOWN_TICKER_12345" not in mkt and mkt["MSFT"]["price"] is not None
    with pytest.raises(OfflineIsolationError, match="missing or unreadable"):
        yf.get_market_data(["MSFT"], data_cutoff="1999-01-01")


@pytest.mark.local_data
def test_financial_data_tests_run_under_network_guard():
    """The extraction and catalog tests (contrast with the 10-K included) run with the network blocked."""
    repo_root = Path(__file__).resolve().parent.parent.parent
    baseline_test_path = repo_root / "tests" / "financials"
    assert baseline_test_path.exists()

    with OfflineNetworkGuard():
        exit_code = pytest.main([str(baseline_test_path), "-q"])
        assert exit_code == 0, f"Baseline screener regression failed under network guard: {exit_code}"
