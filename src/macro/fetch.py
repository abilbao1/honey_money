"""Free daily market-climate data fetcher with local CSV cache (FRED + Yahoo Finance).

Never looks ahead of `cutoff`. In offline mode reads strictly from `data/cache/macro/`.
"""
from datetime import date, datetime, timedelta
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import httpx
import pandas as pd

from src.macro.config import load
from src.screening.config.settings import settings

logger = logging.getLogger(__name__)

SeriesPoints = List[Tuple[str, float]]  # ascending [(YYYY-MM-DD, value)]


def cache_dir() -> Path:
    d = settings.CACHE_DIR / "macro"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _is_fresh(path: Path, max_age_hours: float) -> bool:
    if not path.is_file():
        return False
    age_sec = datetime.now().timestamp() - path.stat().st_mtime
    return age_sec < max_age_hours * 3600.0


def _parse_csv(path: Path, cutoff: str) -> SeriesPoints:
    pts: SeriesPoints = []
    for line in path.read_text(encoding="utf-8").splitlines()[1:]:
        parts = line.split(",")
        if len(parts) < 2:
            continue
        dt, raw = parts[0].strip()[:10], parts[1].strip()
        if not dt or dt > cutoff or raw in ("", ".", "NaN", "nan", "None"):
            continue
        try:
            pts.append((dt, float(raw)))
        except ValueError:
            continue
    pts.sort(key=lambda x: x[0])
    return pts


def _write_csv(path: Path, pts: SeriesPoints) -> None:
    lines = ["date,value"] + [f"{dt},{val:.6f}" for dt, val in sorted(pts, key=lambda x: x[0])]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def fetch_fred(series_id: str, cutoff: str, online: bool = True) -> SeriesPoints:
    cfg = load()
    dest = cache_dir() / f"fred_{series_id}.csv"
    if online and not _is_fresh(dest, cfg["cache_max_age_hours"]):
        url = cfg["fred"]["base_url"].format(series_id=series_id)
        try:
            r = httpx.get(url, timeout=20.0, follow_redirects=True)
            r.raise_for_status()
            pts: SeriesPoints = []
            for line in r.text.splitlines()[1:]:
                parts = line.split(",")
                if len(parts) < 2 or parts[1].strip() in ("", "."):
                    continue
                try:
                    pts.append((parts[0].strip()[:10], float(parts[1].strip())))
                except ValueError:
                    continue
            if pts:
                _write_csv(dest, pts)
        except Exception as exc:
            logger.warning("FRED fetch failed for %s (%s); using cache if present.", series_id, exc)
    return _parse_csv(dest, cutoff) if dest.is_file() else []


def fetch_yahoo(symbol: str, cutoff: str, online: bool = True) -> SeriesPoints:
    cfg = load()
    safe = symbol.replace("^", "").replace("/", "_").upper()
    dest = cache_dir() / f"yahoo_{safe}.csv"
    if online and not _is_fresh(dest, cfg["cache_max_age_hours"]):
        try:
            import yfinance as yf

            start = (date.fromisoformat(cutoff) - timedelta(days=365 * (cfg["history_years"] + 1))).isoformat()
            end = (date.fromisoformat(cutoff) + timedelta(days=2)).isoformat()
            df = yf.download(symbol, start=start, end=end, progress=False, auto_adjust=False)
            if df is not None and not df.empty:
                close = df["Close"]
                if isinstance(close, pd.DataFrame):
                    close = close.iloc[:, 0]
                pts = [
                    (idx.strftime("%Y-%m-%d"), float(val))
                    for idx, val in close.items()
                    if pd.notna(val)
                ]
                if pts:
                    _write_csv(dest, pts)
        except Exception as exc:
            logger.warning("Yahoo fetch failed for %s (%s); using cache if present.", symbol, exc)
    return _parse_csv(dest, cutoff) if dest.is_file() else []


def load_all_series(cutoff: str, online: bool = True) -> Dict[str, SeriesPoints]:
    """Loads all configured FRED and Yahoo series up to `cutoff` (point-in-time)."""
    cfg = load()
    out: Dict[str, SeriesPoints] = {}
    for key, spec in cfg["fred"]["series"].items():
        out[key] = fetch_fred(spec["id"], cutoff, online=online)
    for key, spec in cfg["yahoo"]["series"].items():
        out[key] = fetch_yahoo(spec["symbol"], cutoff, online=online)
    return out
