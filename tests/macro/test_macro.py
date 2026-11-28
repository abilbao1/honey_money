"""Behavioral unit tests for src/macro/ (100% deterministic, zero network)."""
from datetime import date, timedelta

from src.macro import config as macro_cfg, engine, explain, report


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


def test_credit_3m_jump_triggers_alert_and_watchlist_even_in_normal_level():
    cfg = macro_cfg.load()
    n = 260
    # HY OAS stays below hy_tense (4.75%) at 3.80%, flat over 1m, but jumped +1.15 pts over 3m (63 days)
    hy_vals = [2.65] * (n - 64) + [2.65 + 1.15 * min(1.0, i / 40.0) for i in range(64)]
    series = {
        "us10y": _make_series([4.0] * n),
        "us10y_real": _make_series([1.5] * n),
        "curve_10y_2y": _make_series([0.4] * n),
        "hy_oas": _make_series(hy_vals),
        "bbb_oas": _make_series([1.2] * n),
        "vix": _make_series([18.0] * n),
        "vix3m": _make_series([20.0] * n),
        "spy": _make_series([500.0] * n),
    }
    snap = engine.evaluate(series, "2026-11-27", internal={}, cfg=cfg)
    assert snap["credit"]["state"] == "normal"
    assert snap["credit"]["sharp_widening_1m"] is False
    assert snap["credit"]["sharp_widening_3m"] is True
    assert snap["credit"]["sharp_widening"] is True
    assert snap["tactical"]["review_watchlist"] is True
    assert snap["technical_contract"]["hy_sharp_widening_3m"] is True
    assert snap["technical_contract"]["review_watchlist"] is True
    md = report.render_markdown(snap)
    assert "salto rápido 3m" in md
    assert "AVISO TÁCTICO" in md


def test_explain_validator_and_filler_enforce_grounding_and_citations():
    cfg = macro_cfg.load()
    n = 260
    series = {
        "us10y": _make_series([4.85] * n),
        "us10y_real": _make_series([2.70] * n),
        "curve_10y_2y": _make_series([0.25] * n),
        "hy_oas": _make_series([2.65] * (n - 64) + [3.80] * 64),
        "bbb_oas": _make_series([1.25] * n),
        "vix": _make_series([23.8] * n),
        "vix3m": _make_series([23.8] * n),
        "spy": _make_series([730.0] * n),
    }
    snap = engine.evaluate(series, "2026-11-27", internal={}, cfg=cfg)
    vals = explain.markers(snap, cfg)
    headlines = [
        {"id": "N1", "date": "2026-11-27", "source": "Reuters", "headline": "Oil rises on geopolitical talks", "summary": "..."},
        {"id": "N2", "date": "2026-11-27", "source": "CNBC", "headline": "Treasury yields hold near highs", "summary": "..."},
    ]
    valid_ids = {"N1", "N2"}

    good = {
        "plain_reading": (
            "Los tipos reales siguen altos en {M:us10y_real} y el diferencial High Yield ha subido {M:hy_chg_3m} "
            "en 3 meses hasta {M:hy_oas}, con el VIX en {M:vix}. "
            "Para dinero nuevo, el reparto orientativo prioriza Value ({M:w_value}) sobre Growth ({M:w_growth}) y Small ({M:w_small})."
        ),
        "events_and_risks": [
            {
                "event": "Repunte energético por tensiones geopolíticas",
                "why_it_matters": "Un petróleo más caro puede mantener los tipos altos más tiempo; contexto informativo, no señal definitiva.",
                "evidence": ["N1", "N2"],
            }
        ],
        "scenario_triggers": [
            "Deterioro adicional si el High Yield supera {M:th_hy_tense} o el VIX alcanza {M:th_vix_panic}.",
            "Alivio si el tipo real a 10 años cae por debajo de {M:th_real_high} y el S&P 500 supera la media de 200 sesiones.",
        ],
    }
    assert explain.validate_explanation(good, vals, valid_ids, cfg) == []
    filled = explain.fill_explanation(good, vals, headlines)
    assert "{" not in filled["plain_reading"]
    assert "2,70 %" in filled["plain_reading"]
    assert "4,75 %" in filled["scenario_triggers"][0]
    assert len(filled["events_and_risks"][0]["sources"]) == 2

    snap["llm_commentary"] = filled
    snap["news_count"] = 2
    md = report.render_markdown(snap)
    assert "## 5. Lectura integrada y contexto de actualidad (LLM)" in md
    assert "Reuters" in md

    # Rejects stray numbers, bad marker, bad news ID, and forbidden advice words
    bad = {
        "plain_reading": "Los tipos están al 4,85 % y conviene comprar acciones baratas ({M:no_existe}).",
        "events_and_risks": [
            {"event": "Riesgo inventado", "why_it_matters": "Impacto fuerte.", "evidence": ["N99"]}
        ],
        "scenario_triggers": ["Solo uno"],
    }
    errs = explain.validate_explanation(bad, vals, valid_ids, cfg)
    joined = " | ".join(errs)
    assert "no existe" in joined
    assert "cifras escritas a mano" in joined
    assert "comprar" in joined
    assert "N99" in joined
    assert "entre 2 y 4" in joined
