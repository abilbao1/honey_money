"""Behavioral unit tests for src/macro/ (100% deterministic, zero network)."""
from datetime import date, timedelta

from src.macro import config as macro_cfg, engine, report


def _make_series(values, end_date="2026-11-27"):
    d0 = date.fromisoformat(end_date)
    n = len(values)
    return [((d0 - timedelta(days=n - 1 - i)).isoformat(), float(v)) for i, v in enumerate(values)]


def test_panic_and_credit_stress_triggers_watchlist_and_reduces_small_caps():
    cfg = macro_cfg.load()
    n = 260
    # High real rates (2.5%), credit stress (HY 6.5% jumping +1.5 pts in 1m), VIX 34 in backwardation, SPY -14% drawdown
    hy_vals = [4.5] * (n - 25) + [5.0 + 1.5 * i / 24 for i in range(25)]
    spy_vals = [500.0] * (n - 30) + [500.0 - 70.0 * i / 29 for i in range(30)]
    series = {
        "us10y": _make_series([4.7] * n),
        "us10y_real": _make_series([2.5] * n),
        "curve_10y_2y": _make_series([-0.3] * 200 + [0.2] * 60),
        "hy_oas": _make_series(hy_vals),
        "bbb_oas": _make_series([2.4] * n),
        "vix": _make_series([18.0] * (n - 5) + [34.0] * 5),
        "vix3m": _make_series([20.0] * (n - 5) + [30.0] * 5),
        "spy": _make_series(spy_vals),
    }
    snap = engine.evaluate(series, "2026-11-27", internal={}, cfg=cfg)
    assert snap["rates"]["level"] == "altos"
    assert snap["credit"]["state"] == "estres"
    assert snap["credit"]["sharp_widening_1m"] is True
    assert snap["curve"]["state"] == "empinandose_tras_inversion"
    assert snap["tactical"]["vix_state"] == "panico"
    assert snap["tactical"]["vix_backwardation"] is True
    assert snap["tactical"]["spy_state"] == "correccion"
    assert snap["tactical"]["review_watchlist"] is True

    # Soft allocation shifts toward Value and away from Small Caps, always bounded and summing to 1.0
    w = snap["allocation"]["suggested_weights"]
    assert abs(sum(w.values()) - 1.0) < 1e-6
    assert w["VALUE_INVESTING"] > cfg["allocation"]["base_weights"]["VALUE_INVESTING"]
    assert w["SMALL_CAP_ASYMMETRY"] < cfg["allocation"]["base_weights"]["SMALL_CAP_ASYMMETRY"]
    assert w["SMALL_CAP_ASYMMETRY"] >= cfg["allocation"]["min_weight"]

    md = report.render_markdown(snap)
    assert "AVISO TÁCTICO" in md
    assert "No es asesoramiento financiero" in md
    assert "comprar" not in md.lower() and "vender" not in md.lower()


def test_complacency_low_rates_relaxed_credit_tilts_toward_growth_and_small():
    cfg = macro_cfg.load()
    n = 260
    series = {
        "us10y": _make_series([3.0] * (n - 70) + [3.0 - 0.6 * i / 69 for i in range(70)]),
        "us10y_real": _make_series([0.3] * n),
        "curve_10y_2y": _make_series([0.8] * n),
        "hy_oas": _make_series([3.0] * n),
        "bbb_oas": _make_series([1.1] * n),
        "vix": _make_series([12.5] * n),
        "vix3m": _make_series([15.5] * n),
        "spy": _make_series([400.0 + i * 0.5 for i in range(n)]),
    }
    internal = {
        "VALUE_INVESTING": {"strategy_version": "2.0.0", "data_cutoff": "2026-11-22", "survivors": 546,
                            "selected_valuation_median": 95.4, "deep_analysed": 3, "deep_weighted_return_median": 0.127},
    }
    snap = engine.evaluate(series, "2026-11-27", internal=internal, cfg=cfg)
    assert snap["rates"]["level"] == "bajos"
    assert snap["rates"]["trend_3m"] == "bajando"
    assert snap["credit"]["state"] == "relajado"
    assert snap["curve"]["state"] == "normal"
    assert snap["tactical"]["vix_state"] == "complacencia"
    assert snap["tactical"]["spy_state"] == "alcista"
    assert snap["tactical"]["review_watchlist"] is False

    w = snap["allocation"]["suggested_weights"]
    assert abs(sum(w.values()) - 1.0) < 1e-6
    assert w["MID_LARGE_COMPOUNDER"] > cfg["allocation"]["base_weights"]["MID_LARGE_COMPOUNDER"]
    assert w["SMALL_CAP_ASYMMETRY"] > cfg["allocation"]["base_weights"]["SMALL_CAP_ASYMMETRY"]
    assert snap["technical_contract"]["review_watchlist"] is False
    assert "VALUE_INVESTING" in report.render_markdown(snap)


def test_empty_series_does_not_crash():
    snap = engine.evaluate({}, "2026-11-27", internal={})
    assert snap["rates"]["level"] == "sin_dato"
    assert snap["credit"]["state"] == "sin_dato"
    assert snap["tactical"]["review_watchlist"] is False
    assert abs(sum(snap["allocation"]["suggested_weights"].values()) - 1.0) < 1e-6
    assert "Contexto de mercado" in report.render_markdown(snap)
