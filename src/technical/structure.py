"""No-lookahead pivot detection, ATR-based zone clustering, real interaction evaluation and confluences."""
from typing import Any, Dict, List

import numpy as np
import pandas as pd


def detect_pivots(df: pd.DataFrame, left_window: int = 3, right_window: int = 3,
                  atr_col: str = "atr14") -> List[Dict[str, Any]]:
    """Detects swing highs and lows without lookahead (`available_from = confirmation_date`)."""
    pivots: List[Dict[str, Any]] = []
    if df.empty or len(df) < left_window + right_window + 1:
        return pivots

    df_r = df.reset_index(drop=True)
    dates = pd.to_datetime(df_r["datetime"]).dt.strftime("%Y-%m-%d").values
    highs = df_r["high"].astype(float).values
    lows = df_r["low"].astype(float).values
    atrs = df_r[atr_col].astype(float).values if atr_col in df_r.columns else np.full(len(df_r), np.nan)
    n = len(df_r)

    for i in range(left_window, n - right_window):
        if np.isnan(atrs[i]) or atrs[i] <= 0:
            continue
        left_lows = lows[i - left_window:i]
        right_lows = lows[i + 1:i + 1 + right_window]
        left_highs = highs[i - left_window:i]
        right_highs = highs[i + 1:i + 1 + right_window]
        conf_idx = i + right_window

        if lows[i] < np.min(left_lows) and lows[i] <= np.min(right_lows):
            ref = min(float(np.max(left_highs)), float(np.max(right_highs)))
            prom_abs = max(0.0, ref - float(lows[i]))
            pivots.append({
                "pivot_date": str(dates[i]),
                "pivot_index": i,
                "confirmation_date": str(dates[conf_idx]),
                "available_from": str(dates[conf_idx]),
                "pivot_price": round(float(lows[i]), 4),
                "pivot_type": "LOW",
                "prominence_atr": round(prom_abs / float(atrs[i]), 3),
                "atr_at_pivot": float(atrs[i]),
            })
        if highs[i] > np.max(left_highs) and highs[i] >= np.max(right_highs):
            ref = max(float(np.min(left_lows)), float(np.min(right_lows)))
            prom_abs = max(0.0, float(highs[i]) - ref)
            pivots.append({
                "pivot_date": str(dates[i]),
                "pivot_index": i,
                "confirmation_date": str(dates[conf_idx]),
                "available_from": str(dates[conf_idx]),
                "pivot_price": round(float(highs[i]), 4),
                "pivot_type": "HIGH",
                "prominence_atr": round(prom_abs / float(atrs[i]), 3),
                "atr_at_pivot": float(atrs[i]),
            })
    pivots.sort(key=lambda x: x["pivot_index"])
    return pivots


def calculate_zones(pivots: List[Dict[str, Any]], current_atr: float,
                    rules: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Groups pivots into price zones via deterministic 1D ATR-distance clustering."""
    if not pivots or current_atr <= 0:
        return []
    max_dist = float(rules["max_atr_distance"])
    min_prom = float(rules["minimum_prominence_atr"])
    buf_atr = float(rules["zone_buffer_atr"])
    max_w_atr = float(rules["max_zone_width_atr"])

    sorted_p = sorted(pivots, key=lambda x: x["pivot_price"])
    clusters: List[List[Dict[str, Any]]] = []
    cur: List[Dict[str, Any]] = []
    for p in sorted_p:
        if not cur:
            cur = [p]
            continue
        center = float(np.median([x["pivot_price"] for x in cur]))
        med_atr = float(np.median([x["atr_at_pivot"] for x in cur] + [p["atr_at_pivot"]]))
        if med_atr > 0 and abs(p["pivot_price"] - center) / med_atr <= max_dist:
            cur.append(p)
        else:
            clusters.append(cur)
            cur = [p]
    if cur:
        clusters.append(cur)

    zones: List[Dict[str, Any]] = []
    for cl in clusters:
        if not any(p["prominence_atr"] >= min_prom for p in cl):
            continue
        prices = [p["pivot_price"] for p in cl]
        lo = round(min(prices) - buf_atr * current_atr, 2)
        hi = round(max(prices) + buf_atr * current_atr, 2)
        width_atr = round((hi - lo) / current_atr, 2)
        low_c = sum(1 for p in cl if p["pivot_type"] == "LOW")
        high_c = sum(1 for p in cl if p["pivot_type"] == "HIGH")
        if low_c > 0 and high_c == 0:
            origin = "PIVOT_LOW_CLUSTER"
        elif high_c > 0 and low_c == 0:
            origin = "PIVOT_HIGH_CLUSTER"
        else:
            origin = "MIXED_CLUSTER"

        zones.append({
            "lower_bound": lo,
            "upper_bound": hi,
            "center": round(float(np.median(prices)), 2),
            "origin_type": origin,
            "status": "TOO_WIDE" if width_atr > max_w_atr else "VALID",
            "pivot_count": len(cl),
            "average_prominence_atr": round(float(np.mean([p["prominence_atr"] for p in cl])), 2),
            "zone_width_atr": width_atr,
            "available_from": max(p["available_from"] for p in cl),
            "last_pivot_date": max(p["pivot_date"] for p in cl),
            "interactions": [],
        })
    return zones


def evaluate_zone_interactions(zones: List[Dict[str, Any]], df_daily: pd.DataFrame,
                               rules: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Real deterministic interaction evaluator (replaces the mocked stub in old `tecnica`).

    After a zone's `available_from`, records touches into `[lower_bound, upper_bound]` (or wick
    tests) and evaluates after `reaction_horizon_days` whether price reacted favorably (>= 1 ATR)
    or broke cleanly through on close (>= `break_confirm_atr` * ATR past the far edge).
    """
    if df_daily.empty or not zones:
        return zones

    horizon = int(rules["reaction_horizon_days"])
    confirm_atr = float(rules["reaction_confirm_atr"])
    break_atr = float(rules["break_confirm_atr"])
    reset_atr = float(rules["interaction_reset_atr"])
    broken_lookback = int(rules["broken_lookback_days"])

    df_r = df_daily.reset_index(drop=True)
    dates = pd.to_datetime(df_r["datetime"]).dt.strftime("%Y-%m-%d").values
    closes = df_r["close"].astype(float).values
    highs = df_r["high"].astype(float).values
    lows = df_r["low"].astype(float).values
    atrs = df_r["atr14"].astype(float).values
    n = len(df_r)
    current_atr = float(atrs[-1]) if not np.isnan(atrs[-1]) and atrs[-1] > 0 else 1.0

    for z in zones:
        lo, hi = float(z["lower_bound"]), float(z["upper_bound"])
        avail = z["available_from"]
        interactions: List[Dict[str, Any]] = []
        last_touch_idx = -999
        broken_date = None
        broken_direction = None

        for i in range(n):
            if str(dates[i]) <= avail or np.isnan(atrs[i]) or atrs[i] <= 0:
                continue
            bar_atr = float(atrs[i])
            c, h, l = float(closes[i]), float(highs[i]), float(lows[i])
            prev_c = float(closes[i - 1]) if i > 0 else c

            # Detect clean breakout/breakdown through the zone
            if prev_c >= lo and c < lo - break_atr * bar_atr:
                broken_date = str(dates[i])
                broken_direction = "BROKEN_SUPPORT"
            elif prev_c <= hi and c > hi + break_atr * bar_atr:
                broken_date = str(dates[i])
                broken_direction = "BROKEN_RESISTANCE"

            # Touch / test of zone
            touched = (l <= hi) and (h >= lo)
            if not touched:
                continue
            if i - last_touch_idx < 3:
                continue
            if last_touch_idx >= 0:
                # Require price to have moved at least reset_atr away since previous touch
                mid_closes = closes[last_touch_idx + 1:i]
                if len(mid_closes) > 0:
                    max_sep = max(
                        float(np.max(mid_closes) - hi),
                        float(lo - np.min(mid_closes)),
                        0.0,
                    )
                    if max_sep < reset_atr * bar_atr:
                        continue

            last_touch_idx = i
            approached_from_above = prev_c >= z["center"]
            end_idx = min(n - 1, i + horizon)
            fut_c = closes[i + 1:end_idx + 1]
            fut_h = highs[i + 1:end_idx + 1]
            fut_l = lows[i + 1:end_idx + 1]

            if len(fut_c) < 2:
                status = "PENDING"
            elif approached_from_above:
                broke = bool(np.any(fut_c < lo - break_atr * bar_atr))
                bounced = bool(np.max(fut_h) >= hi + confirm_atr * bar_atr)
                status = "FAILED" if broke else ("CONFIRMED" if bounced else "NEUTRAL")
            else:
                broke = bool(np.any(fut_c > hi + break_atr * bar_atr))
                rejected = bool(np.min(fut_l) <= lo - confirm_atr * bar_atr)
                status = "FAILED" if broke else ("CONFIRMED" if rejected else "NEUTRAL")

            interactions.append({
                "date": str(dates[i]),
                "side": "SUPPORT_TEST" if approached_from_above else "RESISTANCE_TEST",
                "reaction_status": status,
            })

        confirmed = sum(1 for x in interactions if x["reaction_status"] == "CONFIRMED")
        failed = sum(1 for x in interactions if x["reaction_status"] == "FAILED")
        score_n = z["pivot_count"] + len(interactions)
        if score_n >= 3 and z["average_prominence_atr"] >= 1.0 and confirmed >= 2 and z["zone_width_atr"] <= float(rules["max_zone_width_atr"]):
            strength = "STRONG"
        elif score_n >= 2 and z["average_prominence_atr"] >= float(rules["minimum_prominence_atr"]):
            strength = "MEDIUM"
        else:
            strength = "WEAK"

        z["interactions"] = interactions[-6:]
        z["interaction_count"] = len(interactions)
        z["confirmed_reactions"] = confirmed
        z["failed_reactions"] = failed
        z["strength"] = strength
        z["recently_broken"] = None
        if broken_date is not None:
            # Check if broken within the last `broken_lookback` trading days
            cutoff_broken = str(dates[max(0, n - broken_lookback)])
            if broken_date >= cutoff_broken:
                z["recently_broken"] = {"date": broken_date, "role": broken_direction}

        # Clean ATR distance to current close for reporting
        last_close = float(closes[-1])
        if last_close > hi:
            z["distance_pct"] = round((hi / last_close - 1.0), 4)
            z["distance_atr"] = round((last_close - hi) / current_atr, 2)
        elif last_close < lo:
            z["distance_pct"] = round((lo / last_close - 1.0), 4)
            z["distance_atr"] = round((lo - last_close) / current_atr, 2)
        else:
            z["distance_pct"] = 0.0
            z["distance_atr"] = 0.0
    return zones


def find_confluences(zones: List[Dict[str, Any]], last_bar: pd.Series,
                     drawdowns: Dict[str, Any], current_atr: float,
                     rules: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Finds zones that align closely with SMA50, SMA200, or 52-week high/low."""
    if not zones or current_atr <= 0:
        return []
    tol = float(rules["confluence_atr_tolerance"]) * current_atr
    refs = []
    for key, label in (("sma50", "SMA50"), ("sma200", "SMA200")):
        val = last_bar.get(key)
        if pd.notna(val):
            refs.append((label, float(val)))
    for key, label in (("high_52w", "Máximo 52s"), ("low_52w", "Mínimo 52s")):
        val = drawdowns.get(key)
        if val is not None:
            refs.append((label, float(val)))

    out: List[Dict[str, Any]] = []
    for z in zones:
        hits = [
            {"reference": lbl, "level": round(rv, 2)}
            for lbl, rv in refs
            if (z["lower_bound"] - tol) <= rv <= (z["upper_bound"] + tol)
        ]
        if hits:
            out.append({
                "lower_bound": z["lower_bound"],
                "upper_bound": z["upper_bound"],
                "center": z["center"],
                "strength": z.get("strength"),
                "references": hits,
            })
    out.sort(key=lambda x: (-len(x["references"]), abs(x["center"] - float(last_bar["close"]))))
    return out[:int(rules["max_confluence"])]
