"""Daily OHLCV market-data fetcher with local CSV cache (Twelve Data primary + Yahoo Finance fallback).

Zero extra SDK dependencies (uses `requests` + `yfinance`, both already pinned in federales).
Never looks ahead of `cutoff`. In offline mode reads strictly from `data/cache/technical/`.
"""
from datetime import date, datetime, timedelta
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import requests

from src.screening.config.settings import settings
from src.technical.config import load

logger = logging.getLogger(__name__)


def cache_dir() -> Path:
    d = settings.CACHE_DIR / "technical"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _is_fresh(path: Path, max_age_hours: float) -> bool:
    if not path.is_file():
        return False
    age_sec = datetime.now().timestamp() - path.stat().st_mtime
    return age_sec < max_age_hours * 3600.0


def _safe_name(symbol: str) -> str:
    return symbol.replace("^", "").replace("/", "_").replace(".", "-").upper()


def validate_ohlcv(df: pd.DataFrame) -> Tuple[str, List[str], pd.DataFrame]:
    """Validates and normalizes daily OHLCV DataFrame (columns: datetime, open, high, low, close, volume)."""
    warnings: List[str] = []
    if df is None or df.empty:
        return "INVALID", ["Sin datos OHLCV disponibles"], pd.DataFrame()

    out = df.copy()
    if "datetime" not in out.columns:
        if isinstance(out.index, pd.DatetimeIndex) or out.index.name in ("datetime", "Date", "date"):
            out = out.reset_index()
            out = out.rename(columns={out.columns[0]: "datetime"})
        else:
            return "INVALID", ["Falta columna datetime"], pd.DataFrame()

    out["datetime"] = pd.to_datetime(out["datetime"], errors="coerce").dt.tz_localize(None).dt.normalize()
    out = out.dropna(subset=["datetime"]).sort_values("datetime")

    if out["datetime"].duplicated().any():
        dups = int(out["datetime"].duplicated().sum())
        warnings.append(f"Se eliminaron {dups} fechas duplicadas")
        out = out.drop_duplicates(subset=["datetime"], keep="last")

    required = ["open", "high", "low", "close", "volume"]
    for col in required:
        if col not in out.columns:
            return "INVALID", [f"Falta columna obligatoria {col}"], pd.DataFrame()
        out[col] = pd.to_numeric(out[col], errors="coerce")

    na_rows = out[["open", "high", "low", "close"]].isna().any(axis=1)
    if na_rows.any():
        warnings.append(f"Se descartaron {int(na_rows.sum())} sesiones con precios vacíos")
        out = out[~na_rows].copy()
    out["volume"] = out["volume"].fillna(0.0).clip(lower=0.0)

    if out.empty:
        return "INVALID", ["Todas las sesiones tenían precios vacíos"], pd.DataFrame()

    bad_prices = (out[["open", "high", "low", "close"]] <= 0).any(axis=1)
    if bad_prices.any():
        return "INVALID", ["Se detectaron precios <= 0"], pd.DataFrame()

    # Minor provider rounding quirks (e.g. high < max(open, close) by 1 cent) -> clamp & warn
    oc_max = out[["open", "close"]].max(axis=1)
    oc_min = out[["open", "close"]].min(axis=1)
    inconsistent = (out["high"] < oc_max) | (out["low"] > oc_min) | (out["high"] < out["low"])
    if inconsistent.any():
        warnings.append(f"Ajuste menor de coherencia OHLC en {int(inconsistent.sum())} sesiones")
        out["high"] = out[["high", "open", "close", "low"]].max(axis=1)
        out["low"] = out[["low", "open", "close", "high"]].min(axis=1)

    out = out[["datetime", "open", "high", "low", "close", "volume"]].reset_index(drop=True)
    status = "VALID_WITH_WARNINGS" if warnings else "VALID"
    return status, warnings, out


def _fetch_twelvedata(symbol: str, cfg: Dict[str, Any]) -> Optional[pd.DataFrame]:
    dcfg = cfg["data"]
    api_key = os.getenv(dcfg["twelvedata_key_env"], "").strip()
    if not api_key:
        return None
    try:
        r = requests.get(
            dcfg["twelvedata_url"],
            params={
                "symbol": symbol,
                "interval": "1day",
                "outputsize": int(dcfg["outputsize"]),
                "order": "asc",
            },
            headers={"Authorization": f"apikey {api_key}"},
            timeout=25,
        )
        r.raise_for_status()
        payload = r.json()
        if not isinstance(payload, dict) or payload.get("status") == "error" or not payload.get("values"):
            msg = payload.get("message") if isinstance(payload, dict) else "unexpected response"
            logger.warning("Twelve Data returned no bars for %s: %s", symbol, msg)
            return None
        df = pd.DataFrame(payload["values"])
        if "volume" not in df.columns:
            df["volume"] = 0.0
        return df[["datetime", "open", "high", "low", "close", "volume"]]
    except Exception as exc:
        logger.warning("Twelve Data fetch failed for %s (%s); will try fallback.", symbol, exc)
        return None


def _fetch_yfinance(symbol: str, cutoff: str, cfg: Dict[str, Any]) -> Optional[pd.DataFrame]:
    dcfg = cfg["data"]
    try:
        import yfinance as yf

        start = (date.fromisoformat(cutoff) - timedelta(days=365 * (int(dcfg["history_years"]) + 1))).isoformat()
        end = (date.fromisoformat(cutoff) + timedelta(days=2)).isoformat()
        raw = yf.download(symbol, start=start, end=end, progress=False, auto_adjust=True)
        if raw is None or raw.empty:
            return None
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = raw.columns.get_level_values(0)
        df = raw.reset_index()
        df.columns = [str(c).lower() for c in df.columns]
        if "date" in df.columns and "datetime" not in df.columns:
            df = df.rename(columns={"date": "datetime"})
        if "volume" not in df.columns:
            df["volume"] = 0.0
        return df[["datetime", "open", "high", "low", "close", "volume"]]
    except Exception as exc:
        logger.warning("Yahoo Finance fetch failed for %s (%s).", symbol, exc)
        return None


def fetch_daily_ohlcv(symbol: str, cutoff: str, online: bool = True,
                      cfg: Optional[Dict[str, Any]] = None) -> Tuple[pd.DataFrame, str, str, List[str]]:
    """Loads daily OHLCV for `symbol` strictly up to `cutoff`.

    Returns `(df_daily, provider_name, quality_status, quality_warnings)`.
    """
    c = cfg or load()
    safe = _safe_name(symbol)
    csv_path = cache_dir() / f"{safe}_daily.csv"
    meta_path = cache_dir() / f"{safe}_meta.json"
    provider = "CACHE"

    need_refresh = online and not _is_fresh(csv_path, float(c["data"]["cache_max_age_hours"]))
    if not need_refresh and csv_path.is_file():
        # If cache doesn't reach near cutoff and we are online, refresh once
        try:
            cached = pd.read_csv(csv_path, parse_dates=["datetime"])
            if online and not cached.empty:
                last_dt = cached["datetime"].max().date()
                if (date.fromisoformat(cutoff) - last_dt).days > 4:
                    need_refresh = True
        except Exception:
            need_refresh = online

    if need_refresh:
        df_new: Optional[pd.DataFrame] = None
        used_provider: Optional[str] = None
        for prov in c["data"]["provider_priority"]:
            if prov == "TWELVE_DATA":
                df_new = _fetch_twelvedata(symbol, c)
            elif prov == "YFINANCE":
                df_new = _fetch_yfinance(symbol, cutoff, c)
            if df_new is not None and not df_new.empty:
                status, _, cleaned = validate_ohlcv(df_new)
                if status != "INVALID" and not cleaned.empty:
                    used_provider = prov
                    cleaned.to_csv(csv_path, index=False)
                    meta_path.write_text(
                        json.dumps({
                            "symbol": symbol,
                            "provider": prov,
                            "fetched_at": datetime.now().isoformat(timespec="seconds"),
                            "rows": len(cleaned),
                        }, indent=2),
                        encoding="utf-8",
                    )
                    break

    if not csv_path.is_file():
        return pd.DataFrame(), "NONE", "INVALID", [f"Sin datos locales ni descarga disponible para {symbol}"]

    if meta_path.is_file():
        try:
            provider = json.loads(meta_path.read_text(encoding="utf-8")).get("provider", "CACHE")
        except Exception:
            provider = "CACHE"

    df = pd.read_csv(csv_path, parse_dates=["datetime"])
    status, warnings, cleaned = validate_ohlcv(df)
    if status == "INVALID":
        return pd.DataFrame(), provider, status, warnings

    dt_cut = pd.Timestamp(cutoff)
    cleaned = cleaned[cleaned["datetime"] <= dt_cut].reset_index(drop=True)
    if cleaned.empty:
        return pd.DataFrame(), provider, "INVALID", [f"Sin barras para {symbol} hasta {cutoff}"]
    return cleaned, provider, status, warnings
