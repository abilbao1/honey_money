"""Deterministic known-case tests for `src/portfolio/` (zero network, zero repo writes)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.db import connect
from src.portfolio import market, metrics, store, update
from src.screening.config.settings import settings


def _seed_companies(conn):
    conn.execute("INSERT INTO company (cik, ticker, name, sic, industry) VALUES ('0000910521','DECK','Deckers Outdoor','3140','NoDur')")
    conn.execute("INSERT INTO company (cik, ticker, name, sic, industry) VALUES ('0001018840','ANF','Abercrombie & Fitch','5651','Shops')")
    conn.execute("INSERT INTO company (cik, ticker, name, sic, industry) VALUES ('0001056288','FHI','Federated Hermes','6282','Money')")
    conn.execute("INSERT INTO company (cik, ticker, name, sic, industry) VALUES ('0000789019','MSFT','Microsoft Corp','7372','BusEq')")
    conn.commit()


def _seed_deep(conn, cik="0000910521", ticker="DECK", strategy_id="VALUE_INVESTING", cutoff="2026-01-10", price=100.0):
    fr_id = conn.execute(
        "INSERT INTO fast_run (run_dir, strategy_id, strategy_version, data_cutoff) VALUES (?,?,?,?)",
        (f"r_{cik}_{strategy_id}", strategy_id, "2.2.0", cutoff),
    ).lastrowid
    aid = conn.execute(
        "INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, stage, deep_config_version, inputs_key, price) "
        "VALUES (?,?,?,?,'done','3.0.0',?,?)",
        (cik, fr_id, strategy_id, cutoff, f"k_{cik}_{strategy_id}", price),
    ).lastrowid
    conn.execute("INSERT INTO deep_selection VALUES (?,?,?,?,?,?,?)", (fr_id, cik, 1, 90.0, 88.0, 89.3, "auto"))
    conn.execute("INSERT INTO signal VALUES (?,?,?,?,?,?)", (aid, "net_debt", -100.0, cutoff, "net debt", None))
    conn.execute("INSERT INTO scenario VALUES (?,?,?,?,?,?,?,?)", (aid, "bear", 0.25, "fixed", 75.0, 80.0, 85.0, 0.08))
    conn.execute("INSERT INTO scenario VALUES (?,?,?,?,?,?,?,?)", (aid, "base", 0.50, "fixed", 110.0, 120.0, 130.0, 0.12))
    conn.execute("INSERT INTO scenario VALUES (?,?,?,?,?,?,?,?)", (aid, "bull", 0.25, "fixed", 140.0, 150.0, 160.0, 0.16))
    numbers = {
        "base": {"revenue": 1000.0, "margin": 0.15, "shares": 10.0, "as_of": "2025-12-31", "price": price},
        "policy": {"discount_rate": 0.09, "terminal_growth": 0.025},
        "scenarios": {
            "bear": {"revenue_growth": 0.02, "fcf_margin": 0.13},
            "base": {"revenue_growth": 0.08, "fcf_margin": 0.16},
            "bull": {"revenue_growth": 0.14, "fcf_margin": 0.19},
        },
        "comparison": {"weighted_value": 117.5},
        "weighted_return": 0.12,
    }
    conn.execute("INSERT INTO result VALUES (?,?,?)", (aid, "numbers", json.dumps(numbers)))
    conn.commit()
    return aid


def _mk_df(rows):
    return pd.DataFrame(rows, columns=["date", "close", "adj_close", "dividends", "splits"])


def _fx_df(rows):
    return pd.DataFrame(rows, columns=["date", "rate"])


def test_us_only_validation_and_watchlist_multistrategy_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    conn = connect(tmp_path / "t.db")
    _seed_companies(conn)

    with pytest.raises(ValueError, match="SEC EDGAR"):
        store.add_to_watchlist(conn, "ITX.MC", "VALUE_INVESTING")

    # Same company allowed in TWO strategies in Watchlist (each with its finished DEEP)
    _seed_deep(conn, cik="0000910521", ticker="DECK", strategy_id="VALUE_INVESTING", cutoff="2026-01-10", price=100.0)
    _seed_deep(conn, cik="0000910521", ticker="DECK", strategy_id="MID_LARGE_COMPOUNDER", cutoff="2026-01-10", price=100.0)
    w1 = store.add_to_watchlist(conn, "DECK", "VALUE_INVESTING", notes="Value thesis")
    w2 = store.add_to_watchlist(conn, "DECK", "MID_LARGE_COMPOUNDER", notes="Growth thesis")
    assert w1["id"] != w2["id"]
    assert len(store.list_watchlist(conn, "active")) == 2

    # Archive (never delete) and reactivate
    store.archive_watchlist_item(conn, w2["id"], reason="Fuera de precio")
    assert len(store.list_watchlist(conn, "active")) == 1
    arch = store.list_watchlist(conn, "archived")
    assert len(arch) == 1 and arch[0]["archive_reason"] == "Fuera de precio"

    store.reactivate_watchlist_item(conn, w2["id"])
    assert len(store.list_watchlist(conn, "active")) == 2


def test_eur_usd_decomposition_and_xirr_known_cases(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    conn = connect(tmp_path / "t.db")
    _seed_companies(conn)

    # Known analytical FX case:
    # Buy 10 shares at $100 ($1,000) when EUR/USD = 1.00 -> cost = 1,000 EUR.
    # 1 year later: stock rises +20% to $120 ($1,200), EUR/USD rises to 1.20 -> value = 1,000 EUR.
    # USD P&L = +$200 (+20%). EUR P&L = 0 EUR (0%): stock effect = +200/1.20 = +166.67 EUR, FX effect = -166.67 EUR.
    store.record_trade(conn, "DECK", "BUY", "2025-01-01", shares=10, price_usd=100.0, strategy_id="VALUE_INVESTING", fx_eurusd=1.00)
    mkt = {
        "DECK": _mk_df([("2025-01-01", 100.0, 100.0, 0.0, 0.0), ("2026-01-01", 120.0, 120.0, 0.0, 0.0)]),
        "SPY": _mk_df([("2025-01-01", 500.0, 500.0, 0.0, 0.0), ("2026-01-01", 550.0, 550.0, 0.0, 0.0)]),
    }
    fx = _fx_df([("2025-01-01", 1.00), ("2026-01-01", 1.20)])

    pf = metrics.evaluate_portfolio(conn, mkt, fx, mkt["SPY"], "2026-01-01")
    s = pf["summary"]
    assert s["total_value_usd"] == pytest.approx(1200.0, abs=0.01)
    assert s["total_value_eur"] == pytest.approx(1000.0, abs=0.01)
    assert s["total_pl_usd"] == pytest.approx(200.0, abs=0.01)
    assert s["total_pl_eur"] == pytest.approx(0.0, abs=0.01)
    assert s["stock_effect_eur"] == pytest.approx(166.67, abs=0.02)
    assert s["fx_effect_eur"] == pytest.approx(-166.67, abs=0.02)
    assert s["stock_effect_eur"] + s["dividends_net_eur"] + s["fx_effect_eur"] == pytest.approx(s["total_pl_eur"], abs=0.02)

    # Exact XIRR: $1,000 -> $1,200 in 1.00 year = +20.0% USD; EUR = 0.0%
    assert s["mwr_usd"] == pytest.approx(0.20, abs=0.002)
    assert s["mwr_eur"] == pytest.approx(0.00, abs=0.002)
    assert s["twr_usd"] == pytest.approx(0.20, abs=0.002)
    assert s["spy_twr_usd"] == pytest.approx(0.10, abs=0.002)
    assert s["excess_vs_spy_usd"] == pytest.approx(0.10, abs=0.002)


def test_twr_immune_to_external_deposit_and_counts_dividends(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    conn = connect(tmp_path / "t.db")
    _seed_companies(conn)

    # Day 1: buy 10 shares @ $100 ($1,000).
    # Day 2: price rises to $110 (+10%), user deposits another $1,100 (10 shares @ $110).
    # Day 3: price stays $110, receives $22 net dividend ($1.10/sh -> +1% on $2,200).
    # True TWR = (1.10) * (1.01) - 1 = +11.10% (completely unaffected by the $1,100 deposit size!).
    store.record_trade(conn, "ANF", "BUY", "2026-01-02", shares=10, price_usd=100.0, strategy_id="VALUE_INVESTING", fx_eurusd=1.0)
    store.record_trade(conn, "ANF", "BUY", "2026-01-05", shares=10, price_usd=110.0, strategy_id="VALUE_INVESTING", fx_eurusd=1.0)
    store.record_manual_dividend(conn, "ANF", ex_date="2026-01-06", amount_per_share_usd=1.10, shares_at_ex=20, withholding_rate=0.0, fx_eurusd=1.0)

    mkt = {
        "ANF": _mk_df([
            ("2026-01-02", 100.0, 100.0, 0.0, 0.0),
            ("2026-01-05", 110.0, 110.0, 0.0, 0.0),
            ("2026-01-06", 110.0, 110.0, 0.0, 0.0),
        ]),
        "SPY": _mk_df([
            ("2026-01-02", 500.0, 500.0, 0.0, 0.0),
            ("2026-01-05", 500.0, 500.0, 0.0, 0.0),
            ("2026-01-06", 500.0, 500.0, 0.0, 0.0),
        ]),
    }
    fx = _fx_df([("2026-01-02", 1.0), ("2026-01-06", 1.0)])
    pf = metrics.evaluate_portfolio(conn, mkt, fx, mkt["SPY"], "2026-01-06")
    assert pf["summary"]["twr_usd"] == pytest.approx(0.111, abs=0.001)
    assert pf["summary"]["dividends_net_usd"] == pytest.approx(22.0, abs=0.01)



def _days(rows):
    return {"SPY": _mk_df([(d, 500.0, 500.0, 0.0, 0.0) for d, _ in rows])}


def test_twr_same_day_round_trip_and_partial_sale(tmp_path, monkeypatch):
    """A buy and a sell on the same day measure the money really invested in between (it used to net the
    flows and turn a 250 $ loss on 2,000 $ into -42 %); a partial sale keeps the return of what stays."""
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    conn = connect(tmp_path / "t.db")
    _seed_companies(conn)
    conn.execute("INSERT INTO company (cik, ticker, name, sic, industry) VALUES ('0000320193','AAPL','Apple','3571','BusEq')")
    conn.commit()
    store.record_trade(conn, "DECK", "BUY", "2026-12-04", shares=5, price_usd=80.31, strategy_id="VALUE_INVESTING",
                       fx_eurusd=1.08, commission_usd=0.0)
    store.record_trade(conn, "AAPL", "BUY", "2026-12-07", shares=5, price_usd=400.0, strategy_id="EXTERNAL",
                       fx_eurusd=1.08, commission_usd=0.0)
    store.record_trade(conn, "AAPL", "SELL", "2026-12-07", shares=5, price_usd=350.0, strategy_id="EXTERNAL",
                       fx_eurusd=1.08, commission_usd=0.0, close_reason="error_analisis", exit_reason="error_analisis")
    days = [("2026-12-04", 0), ("2026-12-07", 0)]
    mkt = {**_days(days),
           "DECK": _mk_df([("2026-12-04", 80.31, 80.31, 0.0, 0.0), ("2026-12-07", 76.6, 76.6, 0.0, 0.0)]),
           "AAPL": _mk_df([("2026-12-04", 350.0, 350.0, 0.0, 0.0), ("2026-12-07", 347.93, 347.93, 0.0, 0.0)])}
    fx = _fx_df([("2026-12-04", 1.08), ("2026-12-07", 1.08)])
    s = metrics.evaluate_portfolio(conn, mkt, fx, mkt["SPY"], "2026-12-07")["summary"]
    deck = 383.0 / 401.55
    trip = (383.0 + 1750.0) / (383.0 + 2000.0)
    assert s["twr_usd"] == pytest.approx(deck * trip - 1.0, abs=1e-4)
    assert s["twr_eur"] == pytest.approx(deck * trip - 1.0, abs=1e-4)

    # Partial sale: 10 @ 100, +10 % and sell half at 110, +10 % more -> 21 %
    conn2 = connect(tmp_path / "t2.db")
    _seed_companies(conn2)
    store.record_trade(conn2, "ANF", "BUY", "2026-01-02", shares=10, price_usd=100.0, strategy_id="VALUE_INVESTING",
                       fx_eurusd=1.0, commission_usd=0.0)
    store.record_trade(conn2, "ANF", "SELL", "2026-01-05", shares=5, price_usd=110.0, strategy_id="VALUE_INVESTING",
                       fx_eurusd=1.0, commission_usd=0.0, exit_reason="rebalanceo")
    days = [("2026-01-02", 0), ("2026-01-05", 0), ("2026-01-06", 0)]
    mkt2 = {**_days(days), "ANF": _mk_df([("2026-01-02", 100.0, 100.0, 0.0, 0.0), ("2026-01-05", 110.0, 110.0, 0.0, 0.0),
                                          ("2026-01-06", 121.0, 121.0, 0.0, 0.0)])}
    s2 = metrics.evaluate_portfolio(conn2, mkt2, _fx_df([("2026-01-02", 1.0)]), mkt2["SPY"], "2026-01-06")["summary"]
    assert s2["twr_usd"] == pytest.approx(0.21, abs=1e-4)


def test_twr_eur_follows_the_exchange_rate_and_missing_series_never_means_parity(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    conn = connect(tmp_path / "t.db")
    _seed_companies(conn)
    store.record_trade(conn, "DECK", "BUY", "2026-01-02", shares=10, price_usd=100.0, strategy_id="VALUE_INVESTING",
                       fx_eurusd=1.0, commission_usd=0.0)
    days = [("2026-01-02", 0), ("2026-01-05", 0)]
    mkt = {**_days(days), "DECK": _mk_df([("2026-01-02", 100.0, 100.0, 0.0, 0.0), ("2026-01-05", 100.0, 100.0, 0.0, 0.0)])}
    s = metrics.evaluate_portfolio(conn, mkt, _fx_df([("2026-01-02", 1.0), ("2026-01-05", 1.25)]), mkt["SPY"], "2026-01-05")["summary"]
    assert s["twr_usd"] == pytest.approx(0.0, abs=1e-6)
    assert s["twr_eur"] == pytest.approx(1.0 / 1.25 - 1.0, abs=1e-6)       # the dollar fell 20 % against the euro

    # Without any EUR/USD series: the rate of the user's own trade, flagged; never 1:1
    conn.execute("UPDATE portfolio_trade SET fx_eurusd = 1.2")
    conn.commit()
    pf = metrics.evaluate_portfolio(conn, mkt, _fx_df([]), mkt["SPY"], "2026-01-05")
    assert pf["fx_eurusd"] == pytest.approx(1.2) and pf["fx_source"] == "last_trade"
    assert pf["summary"]["total_value_eur"] == pytest.approx(1000.0 / 1.2, abs=0.01)



def test_a_past_date_sees_the_portfolio_and_the_deep_as_they_were(tmp_path, monkeypatch):
    """Evaluating on a past date never uses a DEEP made later, and a position sold later was still open."""
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    conn = connect(tmp_path / "t.db")
    _seed_companies(conn)
    first = _seed_deep(conn, cutoff="2026-01-10", price=100.0)
    later = conn.execute(
        "INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, stage, deep_config_version, inputs_key, price) "
        "SELECT cik, fast_run_id, strategy_id, '2026-03-10', 'done', deep_config_version, 'k_later', price "
        "FROM analysis WHERE id = ?", (first,)).lastrowid
    for tbl in ("signal", "scenario", "result"):
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({tbl})") if r[1] != "analysis_id"]
        conn.execute(f"INSERT INTO {tbl} (analysis_id, {', '.join(cols)}) SELECT ?, {', '.join(cols)} FROM {tbl} "
                     "WHERE analysis_id = ?", (later, first))
    conn.commit()
    store.record_trade(conn, "DECK", "BUY", "2026-01-12", shares=10, price_usd=100.0, strategy_id="VALUE_INVESTING",
                       fx_eurusd=1.0, commission_usd=0.0)
    store.record_trade(conn, "DECK", "SELL", "2026-03-20", shares=10, price_usd=120.0, strategy_id="VALUE_INVESTING",
                       fx_eurusd=1.0, commission_usd=0.0, exit_reason="rebalanceo")
    days = ["2026-01-12", "2026-02-02", "2026-03-20"]
    mkt = {"DECK": _mk_df([(d, px, px, 0.0, 0.0) for d, px in zip(days, (100.0, 110.0, 120.0))]),
           "SPY": _mk_df([(d, 500.0, 500.0, 0.0, 0.0) for d in days])}
    pf = metrics.evaluate_portfolio(conn, mkt, _fx_df([("2026-01-12", 1.0)]), mkt["SPY"], "2026-02-02")
    assert [p["ticker"] for p in pf["open_positions"]] == ["DECK"]
    assert pf["summary"]["total_value_usd"] == pytest.approx(1100.0, abs=0.01)
    assert pf["open_positions"][0]["analysis_id"] == first


def test_split_adjustment_and_dividend_15pct_proposal_and_deep_recalc(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    conn = connect(tmp_path / "t.db")
    _seed_companies(conn)
    _seed_deep(conn, cik="0000910521", ticker="DECK", strategy_id="VALUE_INVESTING", cutoff="2026-01-10", price=100.0)

    # User buys 10 shares at $100 pre-split on 2026-01-15
    store.record_trade(conn, "DECK", "BUY", "2026-01-15", shares=10, price_usd=100.0, strategy_id="VALUE_INVESTING", fx_eurusd=1.10)

    # On 2026-02-01 there is a 4:1 split -> Yahoo Close is already split-adjusted ($25 on 2026-01-15, $30 on 2026-03-01)
    # On 2026-02-15 there is a $0.50/share post-split dividend ($20 gross on 40 shares -> $3 withholding @ 15% -> $17 net)
    mkt = {
        "DECK": _mk_df([
            ("2026-01-15", 25.0, 24.5, 0.0, 0.0),
            ("2026-02-01", 26.0, 25.5, 0.0, 4.0),
            ("2026-02-15", 28.0, 28.0, 0.50, 0.0),
            ("2026-03-01", 30.0, 30.0, 0.0, 0.0),
        ]),
        "SPY": _mk_df([("2026-01-15", 500.0, 500.0, 0.0, 0.0), ("2026-03-01", 510.0, 510.0, 0.0, 0.0)]),
    }
    fx = _fx_df([("2026-01-15", 1.10), ("2026-02-15", 1.10), ("2026-03-01", 1.10)])

    sync = store.sync_splits_and_propose_dividends(conn, mkt, fx, "2026-03-01")
    assert sync == {"splits_added": 1, "dividends_proposed": 1}

    # Verify 15% default withholding proposal
    prop = conn.execute("SELECT * FROM portfolio_dividend WHERE status='proposed'").fetchone()
    assert prop["shares_at_ex"] == pytest.approx(40.0)
    assert prop["gross_usd"] == pytest.approx(20.0)
    assert prop["withholding_rate"] == pytest.approx(0.15)
    assert prop["net_usd"] == pytest.approx(17.0)

    # Confirm in 1 click
    store.decide_dividend(conn, prop["id"], "confirm")
    # Re-syncing must NOT duplicate confirmed dividend
    sync2 = store.sync_splits_and_propose_dividends(conn, mkt, fx, "2026-03-01")
    assert sync2["dividends_proposed"] == 0

    pf = metrics.evaluate_portfolio(conn, mkt, fx, mkt["SPY"], "2026-03-01")
    pos = pf["open_positions"][0]
    # 10 pre-split shares -> 40 post-split shares @ $30 = $1,200 (vs $1,000 cost = +$200 unrealized + $17 net div)
    assert pos["shares"] == pytest.approx(40.0)
    assert pos["avg_cost_usd"] == pytest.approx(25.0)
    assert pos["market_value_usd"] == pytest.approx(1200.0)
    assert pos["dividends_net_usd"] == pytest.approx(17.0)
    # Post-DEEP split adjusted max price: $110 / 4 = $27.50 (so $30 is above ceiling!)
    assert pos["max_acceptable_price"] == pytest.approx(27.50)
    assert pos["expected_return"] is not None and 0.05 < pos["expected_return"] < 0.25


def test_legacy_unassigned_position_excluded_from_expected_return_and_risk_alerts(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    conn = connect(tmp_path / "t.db")
    _seed_companies(conn)
    _seed_deep(conn, cik="0000910521", ticker="DECK", strategy_id="VALUE_INVESTING", cutoff="2026-01-10", price=100.0)

    # DECK has DEEP (weight 50%), MSFT is legacy without DEEP (weight 50%)
    store.record_trade(conn, "DECK", "BUY", "2026-01-15", shares=10, price_usd=100.0, strategy_id="VALUE_INVESTING", fx_eurusd=1.0)
    store.record_trade(conn, "MSFT", "BUY", "2026-01-15", shares=10, price_usd=100.0, strategy_id="UNASSIGNED", fx_eurusd=1.0)

    # Synthetic 2-year correlated weekly series (corr > 0.90, beta ~ 1.3)
    rng = np.random.default_rng(7)
    dates = pd.bdate_range(end="2026-03-01", periods=550)
    spy_ret = 0.0003 + 0.01 * rng.standard_normal(len(dates))
    spy_px = 500.0 * np.exp(np.cumsum(spy_ret))
    common_shock = 0.012 * rng.standard_normal(len(dates))
    deck_px = 100.0 * np.exp(np.cumsum(1.3 * spy_ret + common_shock + 0.001 * rng.standard_normal(len(dates))))
    msft_px = 100.0 * np.exp(np.cumsum(1.3 * spy_ret + common_shock + 0.001 * rng.standard_normal(len(dates))))
    # Force exact final price = 100.0 for exact 50/50 weights
    deck_px = deck_px * (100.0 / deck_px[-1])
    msft_px = msft_px * (100.0 / msft_px[-1])

    def _df(px):
        return pd.DataFrame({"date": dates.strftime("%Y-%m-%d"), "close": px, "adj_close": px, "dividends": 0.0, "splits": 0.0})

    mkt = {"DECK": _df(deck_px), "MSFT": _df(msft_px), "SPY": _df(spy_px)}
    fx = _fx_df([("2024-01-01", 1.0), ("2026-03-01", 1.0)])

    pf = metrics.evaluate_portfolio(conn, mkt, fx, mkt["SPY"], "2026-03-01")
    s = pf["summary"]
    assert s["deep_coverage_weight"] == pytest.approx(0.50, abs=0.01)
    assert s["without_deep_weight"] == pytest.approx(0.50, abs=0.01)
    # Expected return must equal DECK's expected return ONLY (MSFT excluded!)
    deck_pos = next(p for p in pf["open_positions"] if p["ticker"] == "DECK")
    msft_pos = next(p for p in pf["open_positions"] if p["ticker"] == "MSFT")
    assert msft_pos["has_deep"] is False and msft_pos["strategy_label"] == "Externa (sin análisis)"
    assert s["weighted_expected_return"] == pytest.approx(deck_pos["expected_return"], abs=1e-5)

    # Weighted beta ~ 1.3 and correlation alert >= 0.85 triggered
    assert s["weighted_beta"] is not None and 1.0 < s["weighted_beta"] < 1.6
    assert len(pf["correlation"]["alerts"]) == 1
    assert pf["correlation"]["alerts"][0]["level"] == "red"
    # Single-name concentration red alert (50% >= 15%) and sector alert (50% >= 35%)
    alert_kinds = {a["kind"] for a in pf["alerts"]}
    assert {"concentration_position", "concentration_sector", "correlation"} <= alert_kinds

    # Weights are measured on the total capital: with as much cash as shares, each position weighs half,
    # while the expected return and the strategy mix still look at the shares only.
    shares_eur = s["total_value_eur"]
    pf_cash = metrics.evaluate_portfolio(conn, mkt, fx, mkt["SPY"], "2026-03-01", cash_eur=shares_eur)
    sc = pf_cash["summary"]
    assert sc["capital_eur"] == pytest.approx(2 * shares_eur, abs=0.01)
    assert sc["cash_weight"] == pytest.approx(0.50, abs=0.001)
    deck_cash = next(p for p in pf_cash["open_positions"] if p["ticker"] == "DECK")
    assert deck_cash["weight"] == pytest.approx(deck_pos["weight"] / 2, abs=0.001)
    assert deck_cash["weight_in_shares"] == pytest.approx(deck_pos["weight"], abs=0.001)
    assert sc["weighted_expected_return"] == pytest.approx(s["weighted_expected_return"], abs=1e-6)
    assert sum(r["weight"] for r in pf_cash["by_strategy"]) == pytest.approx(1.0, abs=0.001)

    # Opportunity cost separates DEEP points from excluded legacy items
    wl = metrics.evaluate_watchlist(conn, mkt, fx, "2026-03-01")
    opp = metrics.build_opportunity_cost_points(pf, wl)
    assert len(opp["points"]) == 1 and opp["points"][0]["ticker"] == "DECK"
    assert len(opp["excluded"]) == 1 and opp["excluded"][0]["ticker"] == "MSFT"


def test_fast_update_offline_persists_day1_snapshots(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path / "cache")
    conn = connect(tmp_path / "federales.db")
    _seed_companies(conn)
    _seed_deep(conn, cik="0000910521", ticker="DECK", strategy_id="VALUE_INVESTING", cutoff="2026-01-10", price=100.0)
    _seed_deep(conn, cik="0001018840", ticker="ANF", strategy_id="VALUE_INVESTING", cutoff="2026-01-10", price=130.0)
    store.add_to_watchlist(conn, "ANF", "VALUE_INVESTING")
    store.record_trade(conn, "DECK", "BUY", "2026-01-15", shares=5, price_usd=95.0, strategy_id="VALUE_INVESTING", fx_eurusd=1.08)

    # Seed local portfolio caches so offline update runs end-to-end with zero network
    cdir = tmp_path / "cache" / "portfolio"
    cdir.mkdir(parents=True)
    _mk_df([("2026-01-15", 95.0, 95.0, 0.0, 0.0), ("2026-02-01", 105.0, 105.0, 0.0, 0.0)]).to_csv(cdir / "DECK_market.csv", index=False)
    _mk_df([("2026-01-15", 130.0, 130.0, 0.0, 0.0), ("2026-02-01", 125.0, 125.0, 0.0, 0.0)]).to_csv(cdir / "ANF_market.csv", index=False)
    _mk_df([("2026-01-15", 500.0, 500.0, 0.0, 0.0), ("2026-02-01", 510.0, 510.0, 0.0, 0.0)]).to_csv(cdir / "SPY_market.csv", index=False)
    _fx_df([("2026-01-15", 1.08), ("2026-02-01", 1.10)]).to_csv(cdir / "fx_EURUSD.csv", index=False)

    res = update.run_fast_update(cutoff="2026-02-01", online=False, refresh_macro=False, conn=conn)
    assert res["portfolio_positions"] == 1
    assert res["watchlist_active"] == 1
    assert res["portfolio_value_usd"] == pytest.approx(525.0)
    assert conn.execute("SELECT COUNT(*) FROM portfolio_snapshot WHERE as_of='2026-02-01'").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM tracking_snapshot WHERE as_of='2026-02-01'").fetchone()[0] == 2
