"""Complete deterministic technical profile builder (fixes all 6 empty sections and bugs from old `tecnica`)."""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from src.technical.config import load
from src.technical.indicators import (
    add_all_indicators,
    calculate_drawdowns,
    calculate_market_sensitivity,
    calculate_relative_strength,
    calculate_returns,
    resample_weekly,
)
from src.technical.structure import (
    calculate_zones,
    detect_pivots,
    evaluate_zone_interactions,
    find_confluences,
)


def _num(v: Any, dec: int = 4) -> Optional[float]:
    if v is None or (isinstance(v, float) and np.isnan(v)) or pd.isna(v):
        return None
    return round(float(v), dec)


def calculate_regime(df: pd.DataFrame, rules: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic trend regime with fixed rolling `crosses_window` and explicit supporting/contradictory reasons."""
    if df.empty or len(df) < 200 or "sma200" not in df.columns or pd.isna(df["sma200"].iloc[-1]):
        return {
            "value": "INSUFFICIENT_DATA",
            "reliability": "LOW",
            "supporting_conditions": [],
            "contradictory_conditions": ["Menos de 200 sesiones disponibles"],
        }

    last = df.iloc[-1]
    c = float(last["close"])
    s20 = float(last["sma20"]) if pd.notna(last.get("sma20")) else c
    s50 = float(last["sma50"]) if pd.notna(last.get("sma50")) else c
    s200 = float(last["sma200"])
    atr = float(last["atr14"]) if pd.notna(last.get("atr14")) else 0.0
    atr_pct = float(last["atr14_pct"]) if pd.notna(last.get("atr14_pct")) else 0.0

    eps = float(rules["slope_epsilon"])
    s50_slope = float(last["sma50_slope_20d_ann"]) if pd.notna(last.get("sma50_slope_20d_ann")) else 0.0
    s200_slope = float(last["sma200_slope_63d_ann"]) if pd.notna(last.get("sma200_slope_63d_ann")) else 0.0
    s50_rising, s50_falling = s50_slope > eps, s50_slope < -eps
    s200_rising, s200_falling = s200_slope > eps, s200_slope < -eps
    s200_flat = not s200_rising and not s200_falling

    adx = float(last["adx14"]) if pd.notna(last.get("adx14")) else 0.0
    pdi = float(last["adx14_plus_di"]) if pd.notna(last.get("adx14_plus_di")) else 0.0
    mdi = float(last["adx14_minus_di"]) if pd.notna(last.get("adx14_minus_di")) else 0.0

    # FIXED BUG from old tecnica: count crosses strictly inside the trailing `crosses_window`!
    cw = int(rules["crosses_window"])
    tail = df.tail(cw)
    crosses20, crosses50 = 0, 0
    if len(tail) >= 3:
        s20_signs = np.sign((tail["close"] - tail["sma20"]).dropna())
        s20_signs = s20_signs[s20_signs != 0]
        if len(s20_signs) > 1:
            crosses20 = int((s20_signs.diff().dropna() != 0).sum())
        s50_signs = np.sign((tail["close"] - tail["sma50"]).dropna())
        s50_signs = s50_signs[s50_signs != 0]
        if len(s50_signs) > 1:
            crosses50 = int((s50_signs.diff().dropna() != 0).sum())

    is_strong_up = (c > s20 > s50 > s200) and s50_rising and s200_rising and adx >= 20 and pdi > mdi
    is_up = (c > s50 > s200) and not s200_falling and not is_strong_up
    is_up_pullback = (s50 > s200) and (s200_rising or s200_flat) and (c < s20) and (c >= s50 - 0.5 * atr)
    is_strong_dn = (c < s20 < s50 < s200) and s50_falling and s200_falling and adx >= 20 and mdi > pdi
    is_dn = (c < s50 < s200) and not s200_rising and not is_strong_dn
    is_dn_rally = (s50 < s200) and (s200_falling or s200_flat) and (c > s20) and (c <= s200) and not is_up

    regime = "RANGE"
    if is_strong_up:
        regime = "STRONG_UPTREND"
    elif is_strong_dn:
        regime = "STRONG_DOWNTREND"
    elif is_up:
        regime = "UPTREND"
    elif is_dn:
        regime = "DOWNTREND"
    elif is_up_pullback:
        regime = "UPTREND_PULLBACK"
    elif is_dn_rally:
        regime = "DOWNTREND_RALLY"

    if atr_pct > float(rules["high_vol_atr_pct"]) and adx < float(rules["high_vol_adx_below"]):
        regime = "HIGH_VOLATILITY_UNCLEAR"

    supporting: List[str] = []
    contradictory: List[str] = []
    if c > s200:
        supporting.append("Precio por encima de la SMA200")
    else:
        (supporting if "DOWN" in regime else contradictory).append("Precio por debajo de la SMA200")
    if s50 > s200:
        (supporting if "UP" in regime else contradictory).append("SMA50 por encima de SMA200")
    else:
        (supporting if "DOWN" in regime else contradictory).append("SMA50 por debajo de SMA200")
    if adx >= 20:
        supporting.append(f"ADX en {adx:.1f} confirma fuerza direccional")
    else:
        contradictory.append(f"ADX bajo ({adx:.1f}) indica poca fuerza direccional")
    if crosses50 >= int(rules["frequent_crossing_threshold"]):
        contradictory.append(f"Cruces frecuentes sobre SMA50 ({crosses50} en {cw} sesiones)")

    rel = "MEDIUM"
    if ("STRONG" in regime) or (s50_rising and s200_rising and c > s200) or (s50_falling and s200_falling and c < s200):
        rel = "HIGH"
    if crosses50 >= int(rules["frequent_crossing_threshold"]) or regime == "HIGH_VOLATILITY_UNCLEAR":
        rel = "LOW"

    return {
        "value": regime,
        "reliability": rel,
        "crosses_sma20_20d": crosses20,
        "crosses_sma50_20d": crosses50,
        "supporting_conditions": supporting,
        "contradictory_conditions": contradictory,
    }


def calculate_extension(df: pd.DataFrame, rules: Dict[str, Any]) -> Dict[str, Any]:
    if df.empty or pd.isna(df["atr14"].iloc[-1]) or float(df["atr14"].iloc[-1]) <= 0:
        return {"extension_status": "INSUFFICIENT_DATA"}
    last = df.iloc[-1]
    c = float(last["close"])
    atr = float(last["atr14"])
    rsi = float(last["rsi14"]) if pd.notna(last.get("rsi14")) else 50.0
    s20 = float(last["sma20"]) if pd.notna(last.get("sma20")) else c
    s50 = float(last["sma50"]) if pd.notna(last.get("sma50")) else c
    d20 = (c - s20) / atr
    d50 = (c - s50) / atr

    hi_ext = int(d20 >= rules["highly_extended_sma20_atr"]) + int(d50 >= rules["highly_extended_sma50_atr"]) + int(rsi >= rules["highly_extended_rsi"])
    ext = int(d20 >= rules["extended_sma20_atr"]) + int(d50 >= rules["extended_sma50_atr"]) + int(rsi >= rules["extended_rsi"])
    deep_os = int(d20 <= rules["deeply_oversold_sma20_atr"]) + int(d50 <= rules["deeply_oversold_sma50_atr"]) + int(rsi <= rules["deeply_oversold_rsi"])

    if hi_ext >= 3:
        status = "HIGHLY_EXTENDED"
    elif ext >= 2:
        status = "EXTENDED"
    elif deep_os >= 2:
        status = "DEEPLY_OVERSOLD"
    elif rsi <= rules["oversold_rsi"]:
        status = "OVERSOLD"
    else:
        status = "NORMAL"

    return {
        "extension_status": status,
        "distance_sma20_atr": round(d20, 2),
        "distance_sma50_atr": round(d50, 2),
        "rsi14": round(rsi, 1),
    }


def calculate_compression_and_expansion(df: pd.DataFrame, comp_rules: Dict[str, Any],
                                        exp_rules: Dict[str, Any]) -> tuple:
    """Real volatility compression AND volatility expansion (replaces the old `NONE` stub)."""
    if len(df) < 60 or "atr14_pct" not in df.columns or pd.isna(df["atr14_pct"].iloc[-1]):
        return (
            {"compression_status": "INSUFFICIENT_DATA"},
            {"expansion_status": "INSUFFICIENT_DATA"},
        )
    atr_pct = df["atr14_pct"]
    m20 = float(atr_pct.rolling(20).mean().iloc[-1])
    m60 = float(atr_pct.rolling(60).mean().iloc[-1])
    atr_ratio = m20 / m60 if m60 > 0 else 1.0

    rv20 = float(df["realized_volatility_20d"].iloc[-1]) if pd.notna(df["realized_volatility_20d"].iloc[-1]) else np.nan
    rv60_m = float(df["realized_volatility_20d"].rolling(60).mean().iloc[-1]) if pd.notna(df["realized_volatility_20d"].rolling(60).mean().iloc[-1]) else np.nan
    rv_ratio = (rv20 / rv60_m) if (not np.isnan(rv20) and not np.isnan(rv60_m) and rv60_m > 0) else 1.0

    if atr_ratio <= comp_rules["atr_compression_ratio"] and rv_ratio <= comp_rules["volatility_compression_threshold"]:
        c_status = "VOLATILITY_COMPRESSION"
    elif atr_ratio <= comp_rules["atr_moderate_ratio"]:
        c_status = "MODERATE"
    else:
        c_status = "NONE"

    if atr_ratio >= exp_rules["strong_expansion_ratio"] or rv_ratio >= exp_rules["strong_expansion_ratio"]:
        e_status = "STRONG_EXPANSION"
    elif atr_ratio >= exp_rules["moderate_expansion_ratio"] or rv_ratio >= exp_rules["moderate_expansion_ratio"]:
        e_status = "MODERATE_EXPANSION"
    else:
        e_status = "NONE"

    return (
        {
            "compression_status": c_status,
            "atr_20_to_60_ratio": round(atr_ratio, 3),
            "rv_20_to_60_ratio": round(rv_ratio, 3),
        },
        {
            "expansion_status": e_status,
            "atr_20_to_60_ratio": round(atr_ratio, 3),
            "rv_20_to_60_ratio": round(rv_ratio, 3),
        },
    )


def build_technical_profile(
    ticker: str,
    df_daily_raw: pd.DataFrame,
    spy_daily_raw: pd.DataFrame,
    analysis_date: str,
    provider: str = "CACHE",
    spy_provider: str = "CACHE",
    quality_status: str = "VALID",
    quality_warnings: Optional[List[str]] = None,
    cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Builds the complete deterministic technical profile up to `analysis_date` (zero lookahead)."""
    c = cfg or load()
    rules = c["rules"]
    dt = pd.Timestamp(analysis_date)

    df_d = df_daily_raw[pd.to_datetime(df_daily_raw["datetime"]) <= dt].copy().reset_index(drop=True)
    if df_d.empty:
        raise ValueError(f"Sin datos diarios para {ticker} hasta {analysis_date}")
    spy_d = spy_daily_raw[pd.to_datetime(spy_daily_raw["datetime"]) <= dt].copy().reset_index(drop=True) if not spy_daily_raw.empty else pd.DataFrame()

    df_feat = add_all_indicators(df_d, c)
    last = df_feat.iloc[-1]
    close_v = float(last["close"])
    last_dt = pd.Timestamp(last["datetime"]).strftime("%Y-%m-%d")

    df_weekly = resample_weekly(df_d, cutoff=analysis_date)
    spy_weekly = resample_weekly(spy_d, cutoff=analysis_date) if not spy_d.empty else pd.DataFrame()
    last_week = pd.Timestamp(df_weekly["datetime"].iloc[-1]).strftime("%Y-%m-%d") if not df_weekly.empty else None

    # Core blocks
    regime = calculate_regime(df_feat, rules["trend"])
    ext = calculate_extension(df_feat, rules["extension"])
    comp, exp = calculate_compression_and_expansion(df_feat, rules["compression"], rules["expansion"])
    ret_info = calculate_returns(df_feat, rules["returns"])
    dd_info = calculate_drawdowns(df_feat, rules["drawdowns"])
    rs_info = calculate_relative_strength(df_d, spy_d, c["indicators"]["relative_strength_windows"])
    ms_info = calculate_market_sensitivity(df_weekly, spy_weekly, rules["market_sensitivity"])

    # Pivots, zones, real interactions, broken zones, confluences
    s_rules = rules["structure"]
    cur_atr = float(last["atr14"]) if pd.notna(last.get("atr14")) and float(last["atr14"]) > 0 else max(close_v * 0.02, 0.01)
    pivots = detect_pivots(df_feat, int(s_rules["pivot_left_window"]), int(s_rules["pivot_right_window"]))
    zones = calculate_zones(pivots, cur_atr, s_rules)
    zones = evaluate_zone_interactions(zones, df_feat, s_rules)

    valid_zones = [z for z in zones if z["available_from"] <= analysis_date]
    close_r = round(close_v, 2)
    supports = sorted(
        [z for z in valid_zones if close_r > z["upper_bound"]],
        key=lambda z: close_r - z["upper_bound"],
    )[:int(s_rules["max_supports"])]
    resistances = sorted(
        [z for z in valid_zones if close_r < z["lower_bound"]],
        key=lambda z: z["lower_bound"] - close_r,
    )[:int(s_rules["max_resistances"])]
    inside = [z for z in valid_zones if z["lower_bound"] <= close_r <= z["upper_bound"]]
    broken = sorted(
        [z for z in valid_zones if z.get("recently_broken")],
        key=lambda z: z["recently_broken"]["date"],
        reverse=True,
    )[:int(s_rules["max_broken"])]
    confluences = find_confluences(valid_zones, last, dd_info, cur_atr, s_rules)

    # All 6 previously-empty sections now populated cleanly!
    trend_block = {
        "sma20": _num(last.get("sma20"), 2),
        "sma50": _num(last.get("sma50"), 2),
        "sma200": _num(last.get("sma200"), 2),
        "ema20": _num(last.get("ema20"), 2),
        "close_vs_sma20": _num(last.get("close_vs_sma20"), 4),
        "close_vs_sma50": _num(last.get("close_vs_sma50"), 4),
        "close_vs_sma200": _num(last.get("close_vs_sma200"), 4),
        "close_above_sma50": bool(last.get("close_above_sma50")) if pd.notna(last.get("sma50")) else None,
        "close_above_sma200": bool(last.get("close_above_sma200")) if pd.notna(last.get("sma200")) else None,
        "sma50_above_sma200": bool(last.get("sma50_above_sma200")) if (pd.notna(last.get("sma50")) and pd.notna(last.get("sma200"))) else None,
        "sma50_slope_20d_ann": _num(last.get("sma50_slope_20d_ann"), 4),
        "sma50_slope_20d_r2": _num(last.get("sma50_slope_20d_r2"), 3),
        "sma200_slope_63d_ann": _num(last.get("sma200_slope_63d_ann"), 4),
        "sma200_slope_63d_r2": _num(last.get("sma200_slope_63d_r2"), 3),
    }
    momentum_block = {
        "rsi14": _num(last.get("rsi14"), 1),
        "roc20": _num(last.get("roc20"), 4),
        "roc60": _num(last.get("roc60"), 4),
        "adx14": _num(last.get("adx14"), 1),
        "adx14_plus_di": _num(last.get("adx14_plus_di"), 1),
        "adx14_minus_di": _num(last.get("adx14_minus_di"), 1),
    }
    volatility_block = {
        "atr14": _num(last.get("atr14"), 2),
        "atr14_pct": _num(last.get("atr14_pct"), 4),
        "realized_volatility_20d": _num(last.get("realized_volatility_20d"), 4),
        "realized_volatility_60d": _num(last.get("realized_volatility_60d"), 4),
        "realized_volatility_252d": _num(last.get("realized_volatility_252d"), 4),
        "volatility_20d_to_252d": _num(last.get("volatility_20d_to_252d"), 3),
    }
    volume_block = {
        "volume": int(last["volume"]),
        "adv20": _num(last.get("adv20"), 0),
        "relative_volume": _num(last.get("relative_volume"), 2),
        "volume_sma60": _num(last.get("volume_sma60"), 0),
        "dollar_volume_median20": _num(last.get("dollar_volume_median20"), 0),
        "up_down_volume_ratio_20d": _num(last.get("up_down_volume_ratio_20d"), 2),
    }
    gap_risk_block = {
        "gap_daily": _num(last.get("gap_daily"), 4),
        "gap_abs_mean_252d": _num(last.get("gap_abs_mean_252d"), 4),
        "gap_abs_p95_252d": _num(last.get("gap_abs_p95_252d"), 4),
        "gap_worst_neg_252d": _num(last.get("gap_worst_neg_252d"), 4),
    }

    # Contradictions & technical reliability
    contradictions: List[str] = []
    if "UPTREND" in regime["value"] and rs_info.get("summary") == "UNDERPERFORMING":
        contradictions.append("Tendencia alcista en precio pero fuerza relativa débil frente al S&P 500")
    if "DOWNTREND" in regime["value"] and ext.get("extension_status") in ("OVERSOLD", "DEEPLY_OVERSOLD"):
        contradictions.append("Tendencia bajista activa aunque con sobreventa a corto plazo")
    if exp.get("expansion_status") == "STRONG_EXPANSION" and regime["reliability"] == "LOW":
        contradictions.append("Expansión fuerte de volatilidad con estructura poco clara")
    if broken:
        contradictions.append(f"Zona técnica rota recientemente ({broken[0]['recently_broken']['role']} el {broken[0]['recently_broken']['date']})")

    if quality_status == "INVALID" or len(df_feat) < 200 or regime["reliability"] == "LOW":
        reliability = "LOW"
    elif len(contradictions) >= 2 or quality_status == "VALID_WITH_WARNINGS" or ms_info.get("status") != "VALID":
        reliability = "MEDIUM"
    else:
        reliability = "HIGH"

    return {
        "ticker": ticker,
        "analysis_date": analysis_date,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "market_data_as_of": last_dt,
        "latest_complete_session": last_dt,
        "latest_complete_week": last_week,
        "sessions_loaded": int(len(df_feat)),
        "data_sources": {"ohlcv": provider, "benchmark_spy": spy_provider},
        "config_version": c["version"],
        "data_quality": {
            "status": quality_status,
            "warnings": list(quality_warnings or []),
        },
        "current_price": {
            "open": round(float(last["open"]), 2),
            "high": round(float(last["high"]), 2),
            "low": round(float(last["low"]), 2),
            "close": round(close_v, 2),
            "as_of": last_dt,
        },
        "trend": trend_block,
        "momentum": momentum_block,
        "regime": regime,
        "extension": ext,
        "volatility": volatility_block,
        "compression": comp,
        "volatility_expansion": exp,
        "volume": volume_block,
        "gap_risk": gap_risk_block,
        "relative_strength": rs_info,
        "returns": ret_info,
        "drawdowns": dd_info,
        "market_sensitivity": ms_info,
        "nearest_support_zones": supports,
        "nearest_resistance_zones": resistances,
        "zones_containing_price": inside,
        "recently_broken_zones": broken,
        "confluence_zones": confluences,
        "contradictions": contradictions,
        "technical_reliability": reliability,
    }
