"""Deterministic market-climate engine and internal FAST/DEEP opportunity comparison.

All thresholds and base weights live in `config/macro.json`.
Output is a clean JSON-serializable snapshot consumed by:
  - the user (plain-Spanish Markdown report),
  - `src/technical/` (VIX / SPY / credit tactical contract),
  - `src/deep/` (2-line light context, never altering fundamental DCF numbers),
  - an optional future LLM commentary layer.
"""
from datetime import date, timedelta
import json
from pathlib import Path
import sqlite3
import statistics
from typing import Any, Dict, List, Optional, Tuple

from src.macro.config import load
from src.macro.fetch import SeriesPoints, fetch_finnhub_general, load_all_series
from src.screening.config.settings import settings


def _series_stats(pts: SeriesPoints, windows: Dict[str, int], history_years: int, cutoff: str) -> Dict[str, Any]:
    if not pts:
        return {"value": None, "as_of": None, "n": 0}
    last_dt, last_v = pts[-1]
    hist_start = (date.fromisoformat(cutoff) - timedelta(days=365 * history_years)).isoformat()
    hist_vals = [v for dt, v in pts if dt >= hist_start]
    pct = None
    if len(hist_vals) >= 20:
        lo = sum(1 for v in hist_vals if v < last_v)
        eq = sum(1 for v in hist_vals if v == last_v)
        pct = round((lo + 0.5 * eq) / len(hist_vals), 3)

    changes: Dict[str, Optional[float]] = {}
    for label, n_days in windows.items():
        if len(pts) > n_days:
            changes[f"change_{label}"] = round(last_v - pts[-1 - n_days][1], 4)
        else:
            changes[f"change_{label}"] = None

    return {
        "value": round(last_v, 4),
        "as_of": last_dt,
        "percentile_hist": pct,
        "hist_n": len(hist_vals),
        "hist_min": round(min(hist_vals), 4) if hist_vals else None,
        "hist_max": round(max(hist_vals), 4) if hist_vals else None,
        **changes,
    }


def _evaluate_rates(us10y: Dict[str, Any], real10y: Dict[str, Any], cfg: Dict[str, Any]) -> Dict[str, Any]:
    th = cfg["thresholds"]["rates"]
    hurdle = cfg["thresholds"]["equity_hurdle_rate_pct"]
    v_nom, v_real = us10y.get("value"), real10y.get("value")
    chg_3m = us10y.get("change_3m")

    if v_real is not None:
        level = "altos" if v_real >= th["real_high"] else ("bajos" if v_real <= th["real_low"] else "moderados")
    elif v_nom is not None:
        level = "altos" if v_nom >= th["nominal_high"] else ("bajos" if v_nom <= th["nominal_low"] else "moderados")
    else:
        level = "sin_dato"

    if chg_3m is None:
        trend = "sin_dato"
    elif chg_3m >= th["trend_3m_change_pts"]:
        trend = "subiendo"
    elif chg_3m <= -th["trend_3m_change_pts"]:
        trend = "bajando"
    else:
        trend = "estables"

    spread_vs_hurdle = round(hurdle - v_nom, 2) if v_nom is not None else None
    if level == "altos":
        implication = (
            "Los tipos reales altos exigen disciplina en valoración: castigan los flujos lejanos (growth caro) "
            "y compiten con dividendos bajos; favorecen negocios con caja presente y balance sin deuda (value)."
        )
    elif level == "bajos":
        implication = (
            "El dinero barato reduce el coste de financiación y favorece la valoración de crecimiento a largo plazo "
            "(compounders), aunque obliga a vigilar el riesgo de pagar múltiplos excesivos."
        )
    else:
        implication = (
            "Coste del dinero en zona intermedia: ni castiga de forma extrema al crecimiento ni regala liquidez; "
            "manda la selección empresa por empresa."
        )
    return {
        "level": level,
        "trend_3m": trend,
        "us10y": us10y,
        "us10y_real": real10y,
        "hurdle_rate_pct": hurdle,
        "spread_vs_hurdle_pts": spread_vs_hurdle,
        "implication": implication,
    }


def _evaluate_credit(hy: Dict[str, Any], bbb: Dict[str, Any], cfg: Dict[str, Any]) -> Dict[str, Any]:
    th = cfg["thresholds"]["credit"]
    v_hy, v_bbb = hy.get("value"), bbb.get("value")
    jump_1m = hy.get("change_1m")
    jump_3m = hy.get("change_3m")

    if v_hy is None:
        state = "sin_dato"
    elif v_hy >= th["hy_stress"]:
        state = "estres"
    elif v_hy >= th["hy_tense"] or (v_bbb is not None and v_bbb >= th["bbb_tense"]):
        state = "tenso"
    elif v_hy <= th["hy_relaxed"]:
        state = "relajado"
    else:
        state = "normal"

    sharp_1m = bool(jump_1m is not None and jump_1m >= th["hy_jump_1m_alert"])
    sharp_3m = bool(jump_3m is not None and jump_3m >= th["hy_jump_3m_alert"])
    sharp_any = sharp_1m or sharp_3m

    if state == "estres":
        implication = (
            "Estrés severo de crédito: la financiación se encarece fuerte. Máxima cautela en empresas endeudadas y small caps "
            "frágiles; históricamente abre ventanas muy atractivas en calidad con caja neta."
        )
    elif state == "tenso":
        implication = (
            "Crédito algo tenso: los bonistas piden más prima por prestar. Conviene primar balances sólidos "
            "y evitar compañías que dependan de refinanciarse pronto."
        )
    elif state == "relajado":
        implication = (
            "Crédito muy relajado (poca prima por riesgo): el mercado no descuenta impagos, lo que favorece a small caps "
            "pero invita a exigir margen de seguridad para no pagar euforia."
        )
    else:
        implication = "Crédito en zona normal en nivel absoluto: la financiación corporativa no está en estrés."

    if sharp_any and state in ("normal", "relajado"):
        horiz = "el último mes" if sharp_1m else "los últimos 3 meses"
        implication += (
            f" Ojo: el diferencial High Yield se ha ensanchado rápido en {horiz}, señal temprana de cautela "
            "para evitar empresas endeudadas y revisar la watchlist."
        )

    return {
        "state": state,
        "sharp_widening_1m": sharp_1m,
        "sharp_widening_3m": sharp_3m,
        "sharp_widening": sharp_any,
        "hy_oas": hy,
        "bbb_oas": bbb,
        "implication": implication,
    }


def _evaluate_curve(curve_pts: SeriesPoints, curve_stats: Dict[str, Any], cfg: Dict[str, Any]) -> Dict[str, Any]:
    th = cfg["thresholds"]["curve"]
    v = curve_stats.get("value")
    lookback = th["recent_inversion_lookback_days"]
    recent_vals = [val for _, val in curve_pts[-lookback:]] if curve_pts else []
    was_inverted = any(val < th["inverted_below"] for val in recent_vals[:-1]) if len(recent_vals) > 1 else False

    if v is None:
        state = "sin_dato"
        note = "Sin datos suficientes de la curva de tipos."
    elif v < th["inverted_below"]:
        state = "invertida"
        note = "Curva invertida (solo contexto: históricamente anticipa enfriamiento con 12–18 meses de antelación, nunca como señal inmediata)."
    elif was_inverted:
        state = "empinandose_tras_inversion"
        note = "Curva volviendo a terreno positivo tras haber estado invertida en el último año (contexto de fase avanzada de ciclo)."
    else:
        state = "normal"
        note = "Curva con pendiente positiva normal (solo contexto informativo)."

    return {"state": state, "was_inverted_last_12m": was_inverted, "curve_10y_2y": curve_stats, "note": note}


def _evaluate_tactical(vix_s: Dict[str, Any], vix3m_s: Dict[str, Any], spy_pts: SeriesPoints,
                       spy_s: Dict[str, Any], credit: Dict[str, Any], cfg: Dict[str, Any]) -> Dict[str, Any]:
    th_v = cfg["thresholds"]["vix"]
    th_s = cfg["thresholds"]["spy"]
    v_vix, v_vix3m = vix_s.get("value"), vix3m_s.get("value")

    if v_vix is None:
        vix_state = "sin_dato"
    elif v_vix >= th_v["panic_from"]:
        vix_state = "panico"
    elif v_vix >= th_v["caution_from"]:
        vix_state = "cautela"
    elif v_vix < th_v["complacency_below"]:
        vix_state = "complacencia"
    else:
        vix_state = "normal"

    vix_ratio = round(v_vix / v_vix3m, 3) if (v_vix is not None and v_vix3m and v_vix3m > 0) else None
    backwardation = bool(vix_ratio is not None and vix_ratio >= th_v["backwardation_ratio"])

    sma_w = th_s["sma_window"]
    spy_val = spy_s.get("value")
    sma200 = round(sum(v for _, v in spy_pts[-sma_w:]) / sma_w, 2) if len(spy_pts) >= sma_w else None
    above_sma200 = (spy_val >= sma200) if (spy_val is not None and sma200 is not None) else None
    high_52w = max((v for _, v in spy_pts[-252:]), default=None) if spy_pts else None
    spy_dd = round(spy_val / high_52w - 1.0, 4) if (spy_val is not None and high_52w and high_52w > 0) else None

    if spy_dd is not None and spy_dd <= th_s["bear_drawdown"]:
        spy_state = "mercado_bajista"
    elif spy_dd is not None and spy_dd <= th_s["pullback_drawdown"]:
        spy_state = "correccion"
    elif above_sma200 is False:
        spy_state = "bajo_media_200"
    elif above_sma200 is True:
        spy_state = "alcista"
    else:
        spy_state = "sin_dato"

    review_watchlist = bool(
        vix_state == "panico"
        or backwardation
        or credit.get("sharp_widening")
        or (spy_dd is not None and spy_dd <= th_s["pullback_drawdown"])
    )

    if review_watchlist:
        if vix_state == "panico" or backwardation:
            tactical_note = (
                "AVISO TÁCTICO: estrés elevado en mercado (VIX / estructura a corto plazo). Conviene revisar la watchlist "
                "de empresas con tesis intacta en DEEP que hayan caído a zonas de soporte o precio atractivo."
            )
        elif credit.get("sharp_widening"):
            tactical_note = (
                "AVISO TÁCTICO: el diferencial de crédito High Yield se ha ensanchado rápido (alerta mensual o trimestral). "
                "Conviene revisar la watchlist de empresas con balance sólido y tesis intacta en DEEP que puedan estar cayendo arrastradas."
            )
        else:
            tactical_note = (
                "AVISO TÁCTICO: corrección de mercado. Revisar si alguna empresa vigilada con tesis intacta "
                "está cayendo arrastrada por el índice."
            )
    elif vix_state == "complacencia":
        tactical_note = (
            "Complacencia (VIX bajo): evitar perseguir subidas y exigir el margen de seguridad completo antes de abrir tramos."
        )
    elif vix_state == "cautela":
        tactical_note = (
            "Volatilidad en zona de cautela: conviene escalonar entradas en soportes definidos por el módulo técnico y respetar los límites de DEEP."
        )
    else:
        tactical_note = "Volatilidad y tendencia del índice en zona normal: operar según el plan habitual de cada empresa."

    return {
        "vix_state": vix_state,
        "vix": vix_s,
        "vix3m": vix3m_s,
        "vix_to_vix3m": vix_ratio,
        "vix_backwardation": backwardation,
        "spy": spy_s,
        "spy_sma200": sma200,
        "spy_above_sma200": above_sma200,
        "spy_drawdown_52w": spy_dd,
        "spy_state": spy_state,
        "review_watchlist": review_watchlist,
        "note": tactical_note,
    }


def internal_strategies(cutoff: str) -> Dict[str, Dict[str, Any]]:
    """Bottom-up thermometer from our own FAST runs (`data/runs/`) and DEEP analyses (`data/federales.db`)."""
    runs_dir = settings.DATA_DIR / "runs"
    by_strat: Dict[str, Tuple[str, Path, Dict[str, Any]]] = {}
    if runs_dir.is_dir():
        for rdir in sorted(runs_dir.iterdir()):
            rf, sf = rdir / "run.json", rdir / "company_scores.json"
            if not (rdir.is_dir() and rf.is_file() and sf.is_file()):
                continue
            try:
                rmeta = json.loads(rf.read_text(encoding="utf-8"))
                dc = str(rmeta.get("data_cutoff") or "")
                sid = str(rmeta.get("strategy_id") or "")
                if not sid or (dc and dc > cutoff):
                    continue
                prev = by_strat.get(sid)
                if prev is None or dc >= prev[0]:
                    by_strat[sid] = (dc, rdir, rmeta)
            except Exception:
                continue

    deep_by_strat: Dict[str, List[Dict[str, Any]]] = {}
    db_path = settings.DATA_DIR / "federales.db"
    if db_path.is_file():
        try:
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT a.id, c.ticker, a.cutoff, f.strategy_id, r.content "
                "FROM analysis a JOIN company c ON c.cik=a.cik JOIN fast_run f ON f.id=a.fast_run_id "
                "LEFT JOIN result r ON r.analysis_id=a.id AND r.name='numbers' "
                "WHERE a.stage='done' AND a.cutoff<=? "
                "AND a.id IN (SELECT MAX(id) FROM analysis WHERE stage='done' AND cutoff<=? GROUP BY cik, fast_run_id)",
                (cutoff, cutoff),
            ).fetchall()
            for r in rows:
                num = json.loads(r["content"]) if r["content"] else {}
                w_ret = num.get("weighted_return")
                mos = (num.get("margin_of_safety") or {}).get("weighted")
                deep_by_strat.setdefault(r["strategy_id"], []).append({
                    "ticker": r["ticker"],
                    "cutoff": r["cutoff"],
                    "weighted_return": w_ret,
                    "margin_of_safety": mos,
                })
            conn.close()
        except Exception:
            pass

    out: Dict[str, Dict[str, Any]] = {}
    for sid, (dc, rdir, rmeta) in sorted(by_strat.items()):
        sc = json.loads((rdir / "company_scores.json").read_text(encoding="utf-8"))
        br = (sc.get("bias_report") or {})
        sel_br = br.get("selected") or {}
        d_rows = deep_by_strat.get(sid) or []
        d_rets = [x["weighted_return"] for x in d_rows if x.get("weighted_return") is not None]
        out[sid] = {
            "strategy_version": rmeta.get("strategy_version"),
            "data_cutoff": dc,
            "universe_size": sc.get("universe_size"),
            "survivors": sc.get("survivors"),
            "selected_count": len(sc.get("selected") or []),
            "selected_quality_median": sel_br.get("quality_median"),
            "selected_valuation_median": sel_br.get("valuation_median"),
            "selected_yields_median": sel_br.get("yields_median") or {},
            "deep_analysed": len(d_rows),
            "deep_weighted_return_median": round(statistics.median(d_rets), 4) if d_rets else None,
            "deep_tickers": sorted(x["ticker"] for x in d_rows),
        }
    return out


def suggest_allocation(rates: Dict[str, Any], credit: Dict[str, Any], tactical: Dict[str, Any],
                       internal: Dict[str, Dict[str, Any]], cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Computes soft, bounded new-money orientation across strategies with explicit plain-Spanish reasons."""
    acfg = cfg["allocation"]
    weights = dict(acfg["base_weights"])
    tilts = acfg["tilts"]
    reasons: List[str] = []

    def _apply(tilt_key: str, why: str) -> None:
        for sid, delta in (tilts.get(tilt_key) or {}).items():
            if sid in weights:
                weights[sid] += delta
        reasons.append(why)

    if rates["level"] == "altos":
        _apply("high_real_rates", "Tipos reales altos → +sesgo a Value (caja presente y balance sólido) frente a Growth/Small.")
    elif rates["level"] == "bajos":
        _apply("low_real_rates", "Tipos reales bajos → +sesgo a Growth/Compounders.")
    if rates["trend_3m"] == "bajando":
        _apply("rates_falling_fast", "Tipos cayendo en los últimos 3 meses → viento a favor para duración larga (Growth).")

    if credit["state"] == "estres":
        _apply("credit_stress", "Estrés de crédito High Yield → reducir exposición nueva a Small Caps y primar balances sólidos.")
    elif credit["state"] == "tenso":
        _apply("credit_tense", "Crédito tenso → moderar Small Caps y reforzar calidad/Value con poca deuda.")
    elif credit["state"] == "relajado" and rates["level"] != "altos":
        _apply("credit_relaxed_and_normal_rates", "Crédito relajado sin tipos altos → entorno favorable para añadir Small Caps.")

    if tactical["vix_state"] == "panico":
        _apply("vix_panic", "VIX en pánico → priorizar calidad castigada (Value / Compounders grandes) sobre Small Caps ilíquidas.")

    lo, hi = acfg["min_weight"], acfg["max_weight"]
    # Project weights onto the bounded simplex [lo, hi] summing strictly to 1.0
    w = {k: max(lo, min(hi, v)) for k, v in weights.items()}
    for _ in range(10):
        rem = 1.0 - sum(w.values())
        if abs(rem) < 1e-9:
            break
        free = [k for k, v in w.items() if (rem > 0 and v < hi - 1e-9) or (rem < 0 and v > lo + 1e-9)]
        if not free:
            break
        step = rem / len(free)
        for k in free:
            w[k] = max(lo, min(hi, w[k] + step))
    final_w = {k: round(v, 3) for k, v in w.items()}
    diff = round(1.0 - sum(final_w.values()), 3)
    if diff != 0:
        adj_k = max(final_w, key=lambda k: final_w[k] if diff < 0 else (hi - final_w[k]))
        final_w[adj_k] = round(final_w[adj_k] + diff, 3)

    if not reasons:
        reasons.append("Clima equilibrado sin extremos claros: se mantiene el reparto base.")

    active_ids = [sid for sid in final_w if sid in internal]
    internal_note = (
        f"Estrategias con datos propios cargados: {', '.join(active_ids)}."
        + (" Cuando se cierren Growth y Small (Fase 4), esta orientación se contrastará con la rentabilidad implícita de las tres estrategias."
           if len(active_ids) < 2 else "")
    )

    return {
        "base_weights": acfg["base_weights"],
        "suggested_weights": final_w,
        "labels": acfg["strategy_labels"],
        "reasons": reasons,
        "internal_note": internal_note,
    }


def deep_context_line(snap: Dict[str, Any]) -> str:
    """Compact 1–2 line market-climate note safe to show as light context in DEEP (never alters DCF)."""
    r = snap["rates"]
    c = snap["credit"]
    t = snap["tactical"]
    nom = r["us10y"]["value"]
    real = r["us10y_real"]["value"]
    hy = c["hy_oas"]["value"]
    vix = t["vix"]["value"]
    bits = []
    if nom is not None:
        r_s = f" (real {real:.2f} %)" if real is not None else ""
        bits.append(f"bono EE. UU. 10A al {nom:.2f} %{r_s} frente a tasa exigida {r['hurdle_rate_pct']:.0f} %")
    if hy is not None:
        bits.append(f"crédito High Yield en {hy:.2f} % ({c['state']})")
    if vix is not None:
        bits.append(f"VIX en {vix:.1f} ({t['vix_state']})")
    return f"Contexto de mercado a {snap['cutoff']}: " + "; ".join(bits) + "." if bits else ""


def evaluate(series: Dict[str, SeriesPoints], cutoff: str,
             internal: Optional[Dict[str, Dict[str, Any]]] = None,
             cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Pure deterministic evaluation from pre-loaded series (easy to unit-test without network)."""
    c = cfg or load()
    win = c["windows_trading_days"]
    hyrs = c["history_years"]

    stats = {k: _series_stats(series.get(k) or [], win, hyrs, cutoff) for k in (
        "us10y", "us10y_real", "curve_10y_2y", "hy_oas", "bbb_oas", "vix", "vix3m", "spy"
    )}
    rates = _evaluate_rates(stats["us10y"], stats["us10y_real"], c)
    credit = _evaluate_credit(stats["hy_oas"], stats["bbb_oas"], c)
    curve = _evaluate_curve(series.get("curve_10y_2y") or [], stats["curve_10y_2y"], c)
    tactical = _evaluate_tactical(stats["vix"], stats["vix3m"], series.get("spy") or [], stats["spy"], credit, c)
    int_data = internal if internal is not None else internal_strategies(cutoff)
    alloc = suggest_allocation(rates, credit, tactical, int_data, c)

    snap = {
        "macro_config_version": c["version"],
        "cutoff": cutoff,
        "rates": rates,
        "credit": credit,
        "curve": curve,
        "tactical": tactical,
        "internal_strategies": int_data,
        "allocation": alloc,
        "technical_contract": {
            "vix": tactical["vix"]["value"],
            "vix_state": tactical["vix_state"],
            "vix_backwardation": tactical["vix_backwardation"],
            "spy_above_sma200": tactical["spy_above_sma200"],
            "spy_drawdown_52w": tactical["spy_drawdown_52w"],
            "credit_state": credit["state"],
            "hy_sharp_widening_1m": credit["sharp_widening_1m"],
            "hy_sharp_widening_3m": credit["sharp_widening_3m"],
            "hy_sharp_widening": credit["sharp_widening"],
            "review_watchlist": tactical["review_watchlist"],
        },
    }
    snap["deep_context_line"] = deep_context_line(snap)
    return snap


def run(cutoff: Optional[str] = None, online: bool = True,
        explain: bool = False) -> Tuple[Dict[str, Any], Path, Path]:
    """Fetches/reads series up to `cutoff`, evaluates market climate and writes JSON + Markdown to `data/macro/`.

    When `explain=True`, also fetches Finnhub general market headlines (1 request, cached) and requests
    the grounded LLM commentary via the `deep-llm` skill queue (or configured API).
    """
    from src.macro.report import render_markdown

    cut = cutoff or date.today().isoformat()
    series = load_all_series(cut, online=online)
    snap = evaluate(series, cut)

    if explain:
        from src.db import connect
        from src.macro.explain import run_explain

        headlines = fetch_finnhub_general(cut, online=online)
        snap["news_count"] = len(headlines)
        key, commentary, errors = run_explain(connect(), snap, headlines)
        if commentary is not None:
            snap["explain_status"] = "done"
            snap["explain_llm_key"] = key
            snap["llm_commentary"] = commentary
        elif errors:
            snap["explain_status"] = "invalid"
            snap["explain_llm_key"] = key
            snap["explain_errors"] = errors
        else:
            snap["explain_status"] = "waiting"
            snap["explain_queue_key"] = key
    else:
        snap["explain_status"] = "off"

    out_dir = settings.DATA_DIR / "macro"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{cut}.json"
    md_path = out_dir / f"{cut}.md"
    json_path.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(snap), encoding="utf-8")
    return snap, json_path, md_path
