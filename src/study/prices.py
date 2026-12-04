"""Daily price history for the historical studies (yfinance), cached in data/cache/study/prices_<id>.parquet.

Per ticker: Close (split-adjusted, no dividends), Adj Close (total return: splits and dividends) and Stock
Splits. The price a company traded at on a past date (what its share count of that date multiplies) is the
split-adjusted close × the splits that happened later, as in src/fetch/market_data.py.

Only companies that still trade have a Yahoo history: the price tests carry the survivorship bias that the
fundamental panel does not (the report says how many observations have no price).
"""
import logging
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.screening.config.settings import settings

logger = logging.getLogger(__name__)

BENCHMARK = "SPY"


def _cache(name: str) -> Path:
    p = settings.CACHE_DIR / "study" / f"prices_{name}.parquet"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _frame(df: pd.DataFrame, sym: str, n: int) -> Optional[pd.DataFrame]:
    if df is None or df.empty:
        return None
    if isinstance(df.columns, pd.MultiIndex):
        if sym not in df.columns.get_level_values(0):
            return None
        sub = df[sym]
    else:
        sub = df if n == 1 else None
    if sub is None or "Close" not in sub or sub["Close"].dropna().empty:
        return None
    return sub


def _download(symbols: List[str], start: str, chunk: int) -> Dict[str, pd.DataFrame]:
    import yfinance as yf

    out: Dict[str, pd.DataFrame] = {}
    for i in range(0, len(symbols), chunk):
        part = symbols[i:i + chunk]
        try:
            df = yf.download(part if len(part) > 1 else part[0], start=start, interval="1d", auto_adjust=False,
                             actions=True, group_by="ticker", progress=False, threads=True)
        except Exception as e:  # Yahoo drops batches now and then; the missing ones are retried
            logger.warning(f"price batch {i // chunk + 1}: {e}")
            continue
        for s in part:
            sub = _frame(df, s, len(part))
            if sub is not None:
                out[s] = sub
        if (i // chunk + 1) % 5 == 0:
            logger.info(f"  prices: {min(i + chunk, len(symbols))}/{len(symbols)} symbols asked, {len(out)} with history")
        time.sleep(0.3)
    return out


def load(name: str, symbols: Iterable[str], start: str = "2010-01-01", until: str = "",
         extra_benchmarks: Iterable[str] = ()) -> "Prices":
    """The price series of the symbols (SPY and any extra benchmarks always included). Downloads only the
    symbols not in the cache (or all of them when the cache ends before `until`)."""
    want = sorted({s for s in symbols if s and not any(ch.isspace() for ch in s)} | {BENCHMARK} | set(extra_benchmarks))
    path = _cache(name)
    have = pd.read_parquet(path) if path.is_file() else pd.DataFrame(columns=["date", "ticker", "close", "adj", "split"])
    if not have.empty and until and str(pd.to_datetime(have["date"]).max().date()) < until:
        have = have.iloc[0:0]
    cached = set(have["ticker"])
    missing = [s for s in want if s not in cached]
    if missing:
        logger.info(f"Downloading daily prices since {start} for {len(missing)} symbols (yfinance)...")
        frames = _download(missing, start, 100)
        retry = [s for s in missing if s not in frames]
        if retry:
            logger.info(f"  retrying {len(retry)} symbols in small batches...")
            frames.update(_download(retry, start, 10))
        rows = []
        for s, f in frames.items():
            f = f.copy()
            f.index = pd.to_datetime(f.index).tz_localize(None)
            rows.append(pd.DataFrame({"date": f.index, "ticker": s, "close": f["Close"].values,
                                      "adj": f["Adj Close"].values if "Adj Close" in f else f["Close"].values,
                                      "split": f["Stock Splits"].values if "Stock Splits" in f else 0.0}))
        # A symbol without history is kept as one empty row so it is not asked again.
        rows.append(pd.DataFrame({"date": pd.NaT, "ticker": [s for s in missing if s not in frames],
                                  "close": float("nan"), "adj": float("nan"), "split": 0.0}))
        have = pd.concat([have] + rows, ignore_index=True)
        have.to_parquet(path, index=False)
    have = have.dropna(subset=["date"])
    return Prices(have[have["ticker"].isin(want)])


class Series:
    """One ticker: sorted dates and, per date, the split-adjusted close, the total-return close and the product
    of the splits after that date."""

    def __init__(self, g: pd.DataFrame):
        g = g.sort_values("date")
        self.dates = g["date"].values.astype("datetime64[D]")
        self.close = g["close"].values.astype(float)
        self.adj = g["adj"].values.astype(float)
        sp = g["split"].fillna(0.0).values.astype(float)
        sp = np.where(sp > 0, sp, 1.0)
        after = np.cumprod(sp[::-1])[::-1]          # product of the splits from each date on
        self.splits_after = np.append(after[1:], 1.0)

    def index_at(self, d: str, max_gap_days: int = 7) -> Optional[int]:
        t = np.datetime64(d[:10], "D")
        i = int(np.searchsorted(self.dates, t, side="right")) - 1
        if i < 0 or (t - self.dates[i]).astype(int) > max_gap_days:
            return None
        return i


class Prices:
    def __init__(self, long: pd.DataFrame):
        self.series = {t: Series(g) for t, g in long.groupby("ticker")}
        self.last = max((s.dates[-1] for s in self.series.values()), default=None)

    def last_date(self) -> str:
        return str(self.last)


def traded_price(px: Prices, ticker: str, d: str) -> Optional[Tuple[str, float]]:
    """(date, price as traded that day): split-adjusted close × the splits after that day."""
    s = px.series.get(ticker)
    i = s.index_at(d) if s is not None else None
    if i is None or not np.isfinite(s.close[i]):
        return None
    return str(s.dates[i]), float(s.close[i] * s.splits_after[i])


def total_return(px: Prices, ticker: str, d0: str, d1: str) -> Optional[float]:
    """Total return (dividends reinvested) between the closes on or before d0 and d1."""
    s = px.series.get(ticker)
    if s is None:
        return None
    a, b = s.index_at(d0), s.index_at(d1)
    if a is None or b is None or not s.adj[a] > 0 or not np.isfinite(s.adj[b]):
        return None
    return float(s.adj[b] / s.adj[a] - 1.0)
