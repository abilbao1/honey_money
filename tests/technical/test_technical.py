"""Deterministic behavioral unit tests for `src/technical/` (zero network, zero repo writes)."""
from datetime import date, timedelta
import json

import numpy as np
import pandas as pd

from src.db import connect
from src.technical import bridge, config as tech_cfg, explain, planner, profile as tech_profile, report


def _synth_ohlcv(n=650, start_price=100.0, drift=0.0004, seed=42, vol_scale=0.015, end_date="2026-11-27"):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(end=end_date, periods=n)
    rets = drift + vol_scale * rng.standard_normal(n)
    closes = start_price * np.exp(np.cumsum(rets))
    opens = closes * (1.0 + 0.002 * rng.standard_normal(n))
    highs = np.maximum(opens, closes) * (1.0 + np.abs(0.006 * rng.standard_normal(n)))
    lows = np.minimum(opens, closes) * (1.0 - np.abs(0.006 * rng.standard_normal(n)))
    vols = rng.integers(500_000, 2_500_000, size=n).astype(float)
    return pd.DataFrame({
        "datetime": dates,
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
        "volume": vols,
    })


def _deep_ctx(price=80.0, bear_mid=60.0, base_low=100.0, base_high=135.0, weighted=115.0,
              thesis_state="intacta", alert_level=0, alert_label="Tesis intacta", events=None):
    max_p = min(base_low, weighted)
    return {
        "analysis_id": 1,
        "cik": "0000910521",
        "ticker": "TEST",
        "company_name": "Test Corp",
        "strategy_id": "VALUE_INVESTING",
        "strategy_version": "2.0.0",
        "deep_cutoff": "2026-11-22",
        "deep_price_at_analysis": price,
        "valuation": {
            "bear_mid": bear_mid,
            "base_low": base_low,
            "base_mid": (base_low + base_high) / 2,
            "base_high": base_high,
            "bull_mid": base_high * 1.2,
            "weighted_value": weighted,
            "weighted_return": 0.125,
            "current_fair_value_range": {"low": base_low, "high": base_high},
            "attractive_price_range": {"low": bear_mid, "high": round(min(max_p, weighted * 0.80), 2)},
            "maximum_acceptable_price": max_p,
        },
        "review": {
            "thesis_state": thesis_state,
            "alert_level": alert_level,
            "alert_label": alert_label,
            "alert_cause": "",
            "review_cutoff": "2026-11-27",
            "path_closest": "base",
            "triggered_invalidations": 0,
            "milestones_total": 4,
            "milestones_met": 2 if thesis_state == "reforzada" else 0,
        },
        "invalidation_conditions": [{"description": "Margen bruto < 40 % durante 2 trimestres", "status": "OK"}],
        "upcoming_events": events or [],
    }


def _macro(vix=18.0, vix_state="normal", review_watchlist=False, hy_wide=False):
    return {
        "vix": vix,
        "vix_state": vix_state,
        "vix_backwardation": False,
        "spy_above_sma200": True,
        "spy_drawdown_52w": -0.02,
        "credit_state": "normal",
        "hy_sharp_widening": hy_wide,
        "review_watchlist": review_watchlist,
    }


def test_profile_populates_all_six_sections_and_real_spy_beta():
    cfg = tech_cfg.load()
    spy = _synth_ohlcv(n=650, start_price=450.0, drift=0.0003, seed=10, vol_scale=0.009)
    # Stock with true beta ~ 1.4 relative to SPY + idiosyncratic noise
    rng = np.random.default_rng(77)
    spy_ret = np.log(spy["close"] / spy["close"].shift(1)).fillna(0.0).values
    stock_ret = 0.0002 + 1.4 * spy_ret + 0.012 * rng.standard_normal(len(spy))
    closes = 100.0 * np.exp(np.cumsum(stock_ret))
    stock = pd.DataFrame({
        "datetime": spy["datetime"],
        "open": closes * 0.998,
        "high": closes * 1.01,
        "low": closes * 0.99,
        "close": closes,
        "volume": np.full(len(spy), 1_500_000.0),
    })

    prof = tech_profile.build_technical_profile(
        ticker="TEST",
        df_daily_raw=stock,
        spy_daily_raw=spy,
        analysis_date="2026-11-27",
        provider="TWELVE_DATA",
        spy_provider="TWELVE_DATA",
        cfg=cfg,
    )
    # All 6 previously-empty sections must be populated with real values
    assert prof["trend"]["sma200"] is not None
    assert prof["momentum"]["rsi14"] is not None
    assert prof["momentum"]["adx14"] is not None
    assert prof["volatility"]["atr14"] is not None
    assert prof["volatility"]["realized_volatility_20d"] is not None
    assert prof["volume"]["dollar_volume_median20"] is not None
    assert prof["gap_risk"]["gap_abs_p95_252d"] is not None
    assert prof["relative_strength"]["status"] == "VALID"
    assert prof["relative_strength"]["excess_return_63d"] is not None
    assert prof["latest_complete_week"] is not None

    # Real beta should be near 1.4 (strictly NOT 1.0!) and correlation < 0.99
    ms = prof["market_sensitivity"]
    assert ms["status"] == "VALID"
    assert 1.05 < ms["beta_2y_weekly"] < 1.85
    assert 0.30 < ms["market_correlation_2y"] < 0.95


def test_fundamental_alert_blocks_entry_and_prohibits_averaging_down():
    cfg = tech_cfg.load()
    spy = _synth_ohlcv(n=300, seed=1)
    stock = _synth_ohlcv(n=300, start_price=75.0, drift=-0.0001, seed=2)
    prof = tech_profile.build_technical_profile("TEST", stock, spy, "2026-11-27", cfg=cfg)
    price = prof["current_price"]["close"]

    # Alert level 2 (debilitada) -> hard block even though price << max_acceptable_price
    ctx = _deep_ctx(price=price, base_low=price * 1.4, weighted=price * 1.5,
                    thesis_state="debilitada", alert_level=2, alert_label="Salida posible")
    plan = planner.build_position_plan(ctx, prof, _macro(), current_position_pct=0.4, cfg=cfg)
    assert plan["plan_status"] == "REQUIRE_FUNDAMENTAL_REVIEW"
    assert plan["allow_average_down"] is False
    assert plan["allow_pyramiding"] is False
    assert all(t["status"] == "BLOCKED" for t in plan["tranches"])

    md = report.render_markdown(prof, plan)
    assert "REVISIÓN OBLIGATORIA" in md
    assert "comprar" not in md.lower() and "vender" not in md.lower()


def test_valuation_ceiling_and_stressed_macro_25pct_tranche_and_pyramiding_gates():
    cfg = tech_cfg.load()
    spy = _synth_ohlcv(n=350, seed=3)
    stock = _synth_ohlcv(n=350, start_price=80.0, drift=0.0005, seed=4, vol_scale=0.01)
    prof = tech_profile.build_technical_profile("TEST", stock, spy, "2026-11-27", cfg=cfg)
    price = prof["current_price"]["close"]
    # Ensure normal extension for clean testing
    prof["extension"]["extension_status"] = "NORMAL"
    prof["regime"]["value"] = "UPTREND"
    prof["nearest_support_zones"] = [
        {"lower_bound": round(price * 0.90, 2), "upper_bound": round(price * 0.93, 2), "strength": "STRONG", "pivot_count": 3, "confirmed_reactions": 2},
        {"lower_bound": round(price * 0.80, 2), "upper_bound": round(price * 0.84, 2), "strength": "MEDIUM", "pivot_count": 2, "confirmed_reactions": 1},
    ]
    prof["nearest_resistance_zones"] = [
        {"lower_bound": round(price * 1.05, 2), "upper_bound": round(price * 1.08, 2), "strength": "MEDIUM", "pivot_count": 2, "confirmed_reactions": 1},
    ]

    # Case 1: Price ABOVE maximum_acceptable_price -> NEVER opens initial tranche
    ctx_expensive = _deep_ctx(price=price, bear_mid=price * 0.6, base_low=price * 0.94, weighted=price * 0.96)
    plan_exp = planner.build_position_plan(ctx_expensive, prof, _macro(), cfg=cfg)
    assert plan_exp["plan_status"] == "WAIT_FOR_PULLBACK"
    assert not any(t["type"] == "INITIAL" for t in plan_exp["tranches"])
    for t in plan_exp["tranches"]:
        if t.get("zone"):
            assert t["zone"]["upper_bound"] <= ctx_expensive["valuation"]["maximum_acceptable_price"]

    # Case 2: Stressed macro (`review_watchlist=True`) + intact thesis -> initial tranche drops to 25 %
    ctx_cheap = _deep_ctx(price=price, bear_mid=price * 0.75, base_low=price * 1.30, weighted=price * 1.40,
                          thesis_state="intacta", alert_level=0)
    plan_stress = planner.build_position_plan(ctx_cheap, prof, _macro(vix=31.0, vix_state="panico", review_watchlist=True), cfg=cfg)
    assert plan_stress["plan_status"] == "ENTER_INITIAL"
    assert plan_stress["stressed_regime"] is True
    assert plan_stress["tranches"][0]["allocation_pct_of_target"] == 0.25
    assert plan_stress["allow_average_down"] is True
    # Pyramiding MUST still be blocked because thesis is only 'intacta', not 'reforzada'
    assert plan_stress["allow_pyramiding"] is False
    assert plan_stress["pyramiding_plan"]["gates"]["fundamental_confirmed"] is False

    # Case 3: Reinforced thesis + uptrend + resistance below max_price -> pyramiding UNLOCKED!
    ctx_reinf = _deep_ctx(price=price, bear_mid=price * 0.75, base_low=price * 1.30, weighted=price * 1.40,
                          thesis_state="reforzada", alert_level=0)
    plan_calm = planner.build_position_plan(ctx_reinf, prof, _macro(vix=17.0, vix_state="normal", review_watchlist=False), cfg=cfg)
    assert plan_calm["stressed_regime"] is False
    assert plan_calm["tranches"][0]["allocation_pct_of_target"] == 0.40
    assert plan_calm["allow_pyramiding"] is True
    assert plan_calm["pyramiding_plan"]["status"] == "PENDING"
    assert plan_calm["pyramiding_plan"]["level"] <= ctx_reinf["valuation"]["maximum_acceptable_price"]


def test_explain_validator_and_sqlite_bridge(tmp_path):
    cfg = tech_cfg.load()
    db_file = tmp_path / "test_federales.db"
    conn = connect(db_file)
    # Verify SCHEMA_6 created technical_plan table
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "technical_plan" in tables

    # Seed minimal DEEP analysis and verify Option A valuation bridge
    conn.execute("INSERT INTO company VALUES ('0000910521','DECK','Deckers','3140','Apparel')")
    conn.execute("INSERT INTO fast_run (id, run_dir, strategy_id, strategy_version, data_cutoff) VALUES (1,'r','VALUE_INVESTING','2.0.0','2026-11-22')")
    conn.execute("INSERT INTO analysis (id, cik, fast_run_id, cutoff, stage, price) VALUES (1,'0000910521',1,'2026-11-22','done',77.94)")
    conn.execute("INSERT INTO scenario (analysis_id, name, probability, value_low, value_mid, value_high) VALUES (1,'bear',0.25,57.36,62.78,69.72)")
    conn.execute("INSERT INTO scenario (analysis_id, name, probability, value_low, value_mid, value_high) VALUES (1,'base',0.50,106.84,121.68,141.82)")
    conn.execute("INSERT INTO scenario (analysis_id, name, probability, value_low, value_mid, value_high) VALUES (1,'bull',0.25,140.34,162.86,194.44)")
    conn.execute("INSERT INTO result VALUES (1,'numbers',?)", (json.dumps({"weighted_return": 0.127, "comparison": {"weighted_value": 117.25}}),))
    conn.commit()

    ctx = bridge.load_deep_context(conn, 1, "2026-11-28", cfg=cfg)
    assert ctx["valuation"]["maximum_acceptable_price"] == 106.84
    assert ctx["valuation"]["attractive_price_range"] == {"low": 62.78, "high": 93.8}

    spy = _synth_ohlcv(n=500, seed=9)
    stock = _synth_ohlcv(n=500, start_price=78.0, drift=0.0, seed=11)
    prof = tech_profile.build_technical_profile("DECK", stock, spy, "2026-11-28", cfg=cfg)
    prof["current_price"]["close"] = 78.0
    prof["extension"]["extension_status"] = "NORMAL"
    plan = planner.build_position_plan(ctx, prof, _macro(), cfg=cfg)
    vals = explain.markers(prof, plan)

    good = {
        "executive_summary": (
            "DECK cotiza en {T:price}, por debajo de su precio máximo aceptable ({T:max_price}) y con tesis intacta. "
            "La volatilidad diaria (ATR-14 en {T:atr14_pct}) y el VIX ({T:vix}) permiten planificar una entrada escalonada."
        ),
        "execution_guidance": [
            "Abrir el tramo 1 ({T:tranche1_pct}) respetando siempre el techo de {T:max_price}.",
            "Vigilar la invalidación técnica en {T:tech_inv} sin confundirla con una ruptura fundamental.",
        ],
        "main_risk_to_watch": "Vigilar la evolución de la beta ({T:beta}) y las alertas de resultados en DEEP.",
    }
    assert explain.validate_explanation(good, vals, cfg) == []
    filled = explain.fill_explanation(good, vals)
    assert "106,84 $" in filled["executive_summary"]
    assert "{" not in filled["executive_summary"]

    bad = {
        "executive_summary": "Conviene comprar hoy a 77,94 $ ({T:no_existe}).",
        "execution_guidance": ["Solo uno"],
        "main_risk_to_watch": "Nada.",
    }
    errs = " | ".join(explain.validate_explanation(bad, vals, cfg))
    assert "comprar" in errs
    assert "cifras escritas a mano" in errs
    assert "no existe" in errs
    assert "2 a 4 pasos" in errs
