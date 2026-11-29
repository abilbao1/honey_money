"""Point-in-time market data snapshot (yfinance + SEC shares outstanding).

For every issuer of data/universe/universe_snapshot_<cutoff>.json: 3 years of daily
prices and corporate actions from yfinance (auto_adjust=False), post-cutoff splits
reversed, prices sliced at the cutoff, point-in-time shares outstanding from
companyfacts.zip. Writes data/market_data/preliminary_market_data_snapshot_<cutoff>.parquet.
Needs network access.
"""
from __future__ import annotations

import json
import logging
import math
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import yfinance as yf

from src.screening.config.settings import settings

logger = logging.getLogger(__name__)

# Set by run() for the requested cutoff.
DATA_CUTOFF = ""
POST_CUTOFF_START = ""
HISTORY_START = ""
BENCHMARK_SYMBOL = "SPY"

PARQUET_SCHEMA = pa.schema(
    [
        ("cik", pa.string()),
        ("canonical_ticker", pa.string()),
        ("data_cutoff", pa.string()),
        ("field_id", pa.string()),
        ("value", pa.float64()),
        ("status", pa.string()),
        ("terminal_market_status", pa.string()),
        ("currency", pa.string()),
        ("exchange", pa.string()),
        ("share_class", pa.string()),
        ("effective_at", pa.string()),
        ("retrieved_at", pa.string()),
        ("provider", pa.string()),
        ("source", pa.string()),
        ("source_identifier", pa.string()),
        ("point_in_time_verified", pa.bool_()),
    ]
)


def _derive_share_class(symbol: str) -> str:
    sym = (symbol or "").strip().upper()
    if "-" in sym:
        suffix = sym.split("-", 1)[1].strip()
        if suffix:
            return f"CLASS_{suffix}"
    return "COMMON"


def _extract_pit_shares_from_zip(
    zip_path: str,
    cik_norm: str,
    cutoff: str,
) -> Tuple[Optional[float], Optional[str]]:
    from src.screening.facts_cache import read_company_facts

    try:
        payload = read_company_facts(zip_path, cik_norm)
    except Exception:
        return None, None
    if payload is None:
        return None, None

    facts = payload.get("facts", {})
    candidates: List[Tuple[str, str, float]] = []

    for taxonomy, concept in (
        ("dei", "EntityCommonStockSharesOutstanding"),
        ("us-gaap", "CommonStockSharesOutstanding"),
    ):
        node = facts.get(taxonomy, {}).get(concept, {})
        units = node.get("units", {})
        for rec in units.get("shares", []):
            filed = str(rec.get("filed", "") or "")[:10]
            end = str(rec.get("end", "") or "")[:10]
            val = rec.get("val")
            if not filed or filed > cutoff:
                continue
            if end and end > cutoff:
                continue
            if val is None:
                continue
            try:
                fval = float(val)
            except (TypeError, ValueError):
                continue
            if math.isfinite(fval) and fval > 0:
                candidates.append((filed, end or filed, fval))

    if not candidates:
        return None, None
    candidates.sort(key=lambda x: (x[0], x[1]))
    best_filed, best_end, best_val = candidates[-1]
    return best_val, best_filed


def _shares_chunk(args) -> List[Tuple[Optional[float], Optional[str]]]:
    zip_path, ciks, cutoff = args
    return [_extract_pit_shares_from_zip(zip_path, c, cutoff) for c in ciks]


def _pit_shares(zip_path: str, ciks: List[str], cutoff: str) -> List[Tuple[Optional[float], Optional[str]]]:
    """Point-in-time shares outstanding per CIK, read from companyfacts.zip in parallel."""
    from src.screening.parallel import chunked, parallel_map

    out: List[Tuple[Optional[float], Optional[str]]] = []
    for res in parallel_map(_shares_chunk, [(zip_path, c, cutoff) for c in chunked(ciks)]):
        out.extend(res)
    return out


def _extract_ticker_frame(download_df: pd.DataFrame, symbol: str, chunk_len: int) -> Optional[pd.DataFrame]:
    if download_df is None or download_df.empty:
        return None
    if isinstance(download_df.columns, pd.MultiIndex):
        lvl0 = download_df.columns.get_level_values(0)
        if symbol in lvl0:
            sub = download_df[symbol]
            if isinstance(sub, pd.DataFrame) and not sub.empty:
                return sub
        return None
    if chunk_len == 1:
        return download_df
    return None


def _download_chunks(symbols: List[str], chunk_size: int = 120, pause_s: float = 0.25) -> Dict[str, pd.DataFrame]:
    frames: Dict[str, pd.DataFrame] = {}
    total_chunks = (len(symbols) + chunk_size - 1) // chunk_size
    for idx in range(0, len(symbols), chunk_size):
        chunk = symbols[idx : idx + chunk_size]
        chunk_num = idx // chunk_size + 1
        try:
            df = yf.download(
                chunk if len(chunk) > 1 else chunk[0],
                start=HISTORY_START,
                interval="1d",
                auto_adjust=False,
                actions=True,
                group_by="ticker",
                progress=False,
                threads=True,
            )
            for sym in chunk:
                sub = _extract_ticker_frame(df, sym, len(chunk))
                if sub is not None and "Close" in sub and not sub["Close"].dropna().empty:
                    frames[sym] = sub
        except Exception as exc:
            logger.warning(f"Chunk {chunk_num}/{total_chunks} download warning: {exc}")
        if chunk_num % 10 == 0 or chunk_num == total_chunks:
            logger.info(
                f"Chunk {chunk_num}/{total_chunks} complete (acquired non-empty frames: {len(frames)}/{min(idx + len(chunk), len(symbols))})"
            )
        if pause_s > 0:
            time.sleep(pause_s)
    return frames


def _compute_spy_benchmark(spy_df: pd.DataFrame) -> Tuple[Optional[pd.Series], Optional[float]]:
    if spy_df is None or spy_df.empty:
        return None, None
    work_df = spy_df.copy()
    if isinstance(work_df.columns, pd.MultiIndex):
        lvl0 = work_df.columns.get_level_values(0)
        lvl1 = work_df.columns.get_level_values(1)
        if BENCHMARK_SYMBOL in lvl0:
            work_df = work_df[BENCHMARK_SYMBOL]
        elif BENCHMARK_SYMBOL in lvl1:
            work_df = work_df.xs(BENCHMARK_SYMBOL, axis=1, level=1)
    if "Close" not in work_df:
        return None, None
    spy_close = work_df["Close"].dropna()
    if isinstance(spy_close, pd.DataFrame):
        spy_close = spy_close.iloc[:, 0]
    spy_close.index = pd.to_datetime(spy_close.index).tz_localize(None)
    spy_close = spy_close.loc[:DATA_CUTOFF]
    if "Stock Splits" in work_df:
        splits_col = work_df["Stock Splits"]
        if isinstance(splits_col, pd.DataFrame):
            splits_col = splits_col.iloc[:, 0]
        splits_col.index = pd.to_datetime(splits_col.index).tz_localize(None)
        post = splits_col.loc[POST_CUTOFF_START:].dropna()
        post = post[post != 0]
        if not post.empty:
            spy_close = spy_close * float(post.prod())
    spy_weekly = spy_close.resample("W").last()
    spy_ret = spy_weekly.pct_change().dropna()
    if isinstance(spy_ret, pd.DataFrame):
        spy_ret = spy_ret.iloc[:, 0]
    try:
        spy_var = float(spy_ret.var())
        if not math.isfinite(spy_var) or spy_var <= 0:
            return None, None
        return spy_ret, spy_var
    except Exception:
        return None, None


def _compute_ticker_market_metrics(
    sub: Optional[pd.DataFrame],
    spy_ret: Optional[pd.Series],
    spy_var: Optional[float],
) -> Dict[str, Any]:
    if sub is None or sub.empty or "Close" not in sub:
        return {"terminal_market_status": "DELISTED_OR_NO_YFINANCE_HISTORY"}

    close_all = sub["Close"].dropna()
    if isinstance(close_all, pd.DataFrame):
        close_all = close_all.iloc[:, 0]
    if close_all.empty:
        return {"terminal_market_status": "DELISTED_OR_NO_YFINANCE_HISTORY"}

    df_norm = sub.copy()
    df_norm.index = pd.to_datetime(df_norm.index).tz_localize(None)

    close_pre = df_norm.loc[:DATA_CUTOFF, "Close"].dropna()
    if isinstance(close_pre, pd.DataFrame):
        close_pre = close_pre.iloc[:, 0]
    if close_pre.empty:
        return {"terminal_market_status": f"NO_PRE_CUTOFF_BARS_BEFORE_{DATA_CUTOFF.replace('-', '_')}"}

    post_split_factor = 1.0
    post_split_events: List[Dict[str, Any]] = []
    if "Stock Splits" in df_norm:
        post_splits = df_norm.loc[POST_CUTOFF_START:, "Stock Splits"].dropna()
        post_splits = post_splits[post_splits != 0]
        if not post_splits.empty:
            for dt, ratio in post_splits.items():
                fratio = float(ratio)
                if math.isfinite(fratio) and fratio > 0:
                    post_split_factor *= fratio
                    post_split_events.append({"date": dt.strftime("%Y-%m-%d"), "ratio": fratio})

    raw_close = float(close_pre.iloc[-1])
    current_price = raw_close * post_split_factor
    if not math.isfinite(current_price) or current_price <= 0:
        return {"terminal_market_status": "DELISTED_OR_NO_YFINANCE_HISTORY"}

    effective_at = close_pre.index[-1].strftime("%Y-%m-%d")

    adv_20d: Optional[float] = None
    if "Volume" in df_norm:
        vol_pre = df_norm.loc[:DATA_CUTOFF, "Volume"].dropna()
        if isinstance(vol_pre, pd.DataFrame):
            vol_pre = vol_pre.iloc[:, 0]
        dollar_vol = (close_pre * vol_pre).dropna()
        if not dollar_vol.empty:
            window = dollar_vol.tail(20) if len(dollar_vol) >= 20 else dollar_vol
            adv_val = float(window.mean())
            if math.isfinite(adv_val) and adv_val >= 0:
                adv_20d = adv_val

    beta: Optional[float] = None
    if spy_ret is not None and spy_var is not None and spy_var > 0:
        try:
            weekly = close_pre.resample("W").last()
            ret = weekly.pct_change().dropna()
            if isinstance(ret, pd.DataFrame):
                ret = ret.iloc[:, 0]
            aligned = pd.concat([ret, spy_ret], axis=1).dropna()
            if not aligned.empty and len(aligned) > 50:
                cov = float(aligned.iloc[:, 0].cov(aligned.iloc[:, 1]))
                bval = float(cov / spy_var)
                if math.isfinite(bval):
                    beta = bval
        except Exception:
            beta = None

    return {
        "terminal_market_status": "AVAILABLE",
        "current_price": current_price,
        "adv_20d": adv_20d,
        "beta": beta,
        "effective_at": effective_at,
        "post_split_factor": post_split_factor,
        "post_split_events": post_split_events,
    }


def run(cutoff: str) -> Path:
    """Build the market data snapshot for `cutoff` (YYYY-MM-DD); returns the parquet path."""
    global DATA_CUTOFF, POST_CUTOFF_START, HISTORY_START
    from datetime import date, timedelta

    cut = date.fromisoformat(cutoff)
    DATA_CUTOFF = cut.isoformat()
    POST_CUTOFF_START = (cut + timedelta(days=1)).isoformat()
    HISTORY_START = date(cut.year - 3, cut.month, 1).isoformat()  # first day of the month, 3 years back

    universe_path = settings.DATA_DIR / "universe" / f"universe_snapshot_{DATA_CUTOFF}.json"
    zip_path = settings.FACTS_ZIP_PATH
    out_dir = settings.DATA_DIR / "market_data"
    out_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = out_dir / f"preliminary_market_data_snapshot_{DATA_CUTOFF}.parquet"

    with open(universe_path, "r", encoding="utf-8") as f:
        universe_payload = json.load(f)
    issuers = universe_payload["canonical_issuers"]
    logger.info(f"Loaded {len(issuers)} canonical issuers from {universe_path.name}")

    retrieved_at = datetime.now(timezone.utc).isoformat()

    logger.info(f"Downloading SPY benchmark OHLCV from {HISTORY_START}...")
    spy_raw = yf.download(
        BENCHMARK_SYMBOL,
        start=HISTORY_START,
        interval="1d",
        auto_adjust=False,
        actions=True,
        progress=False,
    )
    spy_ret, spy_var = _compute_spy_benchmark(spy_raw)
    if spy_ret is None:
        raise RuntimeError(f"Failed to compute SPY benchmark weekly returns prior to {DATA_CUTOFF}")

    valid_symbols: List[str] = []
    invalid_ciks = set()
    for iss in issuers:
        cik_norm = str(iss.get("cik", "")).strip().zfill(10)
        sym = str(iss.get("symbol") or "").strip()
        if not sym or any(ch.isspace() for ch in sym):
            invalid_ciks.add(cik_norm)
        else:
            valid_symbols.append(sym)

    # the other listed classes of each issuer (LEN-B, FWONK, GOOG): their price values their shares
    other_classes = {str(iss.get("cik", "")).strip().zfill(10): [s for s in (iss.get("classes_included") or [])
                                                                  if s and s != iss.get("symbol") and not any(ch.isspace() for ch in s)]
                     for iss in issuers}
    unique_symbols = list(dict.fromkeys(valid_symbols + [s for v in other_classes.values() for s in v]))
    logger.info(f"Pass 1 yfinance download for {len(unique_symbols)} unique symbols...")
    market_frames = _download_chunks(unique_symbols, chunk_size=120, pause_s=0.2)

    missing_after_p1 = [s for s in unique_symbols if s not in market_frames]
    if missing_after_p1:
        logger.info(f"Pass 2 smaller-batch retry for {len(missing_after_p1)} symbols without Pass 1 frames...")
        retry_frames = _download_chunks(missing_after_p1, chunk_size=30, pause_s=0.4)
        market_frames.update(retry_frames)

    # Yahoo sometimes drops whole batches; a symbol still missing is asked for on its own, twice.
    for attempt in (1, 2):
        still_missing = [s for s in unique_symbols if s not in market_frames]
        if not still_missing:
            break
        logger.info(f"Pass {2 + attempt} one-by-one retry for {len(still_missing)} symbols...")
        market_frames.update(_download_chunks(still_missing, chunk_size=1, pause_s=0.5))

    rows: List[Dict[str, Any]] = []
    status_counter: Counter = Counter()
    post_cutoff_splits_reversed: List[Dict[str, Any]] = []
    shares_available_count = 0
    market_cap_available_count = 0

    all_ciks = [str(iss.get("cik", "")).strip().zfill(10) for iss in issuers]
    pit_shares = dict(zip(all_ciks, _pit_shares(str(zip_path), all_ciks, DATA_CUTOFF)))
    for idx, iss in enumerate(issuers, 1):
        cik_norm = str(iss.get("cik", "")).strip().zfill(10)
        sym = str(iss.get("symbol") or "").strip()
        exchange = str(iss.get("exchange") or "")
        share_class = _derive_share_class(sym)

        if cik_norm in invalid_ciks:
            mres = {"terminal_market_status": "INVALID_OR_UNMAPPED_SYMBOL"}
        else:
            mres = _compute_ticker_market_metrics(market_frames.get(sym), spy_ret, spy_var)

        term_status = mres["terminal_market_status"]
        status_counter[term_status] += 1

        if mres.get("post_split_events"):
            post_cutoff_splits_reversed.append(
                {
                    "cik": cik_norm,
                    "symbol": sym,
                    "post_split_factor": mres["post_split_factor"],
                    "events": mres["post_split_events"],
                }
            )

        price_val = mres.get("current_price")
        adv_val = mres.get("adv_20d")
        beta_val = mres.get("beta")
        price_eff = mres.get("effective_at") or ""

        shares_val, shares_eff = pit_shares[cik_norm]
        if shares_val is not None:
            shares_available_count += 1

        mcap_val: Optional[float] = None
        mcap_eff = ""
        if price_val is not None and shares_val is not None:
            cand_mcap = float(price_val) * float(shares_val)
            if math.isfinite(cand_mcap) and cand_mcap > 0:
                mcap_val = cand_mcap
                mcap_eff = price_eff
                market_cap_available_count += 1

        field_specs = [
            (
                "current_price",
                price_val,
                "POINT_IN_TIME_VERIFIED" if price_val is not None else term_status,
                "USD",
                price_eff,
                "YFINANCE",
                "YFINANCE_HISTORICAL_DAILY_CLOSE_AUTO_ADJUST_FALSE",
                price_val is not None,
            ),
            (
                "adv_20d",
                adv_val,
                "POINT_IN_TIME_VERIFIED" if adv_val is not None else ("MISSING" if term_status == "AVAILABLE" else term_status),
                "USD",
                price_eff if adv_val is not None else "",
                "YFINANCE",
                "YFINANCE_HISTORICAL_DAILY_CLOSE_AUTO_ADJUST_FALSE",
                adv_val is not None,
            ),
            (
                "beta",
                beta_val,
                "POINT_IN_TIME_VERIFIED" if beta_val is not None else ("MISSING" if term_status == "AVAILABLE" else term_status),
                "RATIO",
                price_eff if beta_val is not None else "",
                "YFINANCE",
                f"YFINANCE_WEEKLY_RETURNS_VS_SPY_CUTOFF_{DATA_CUTOFF.replace('-', '_')}",
                beta_val is not None,
            ),
            (
                "shares_outstanding",
                shares_val,
                "POINT_IN_TIME_VERIFIED" if shares_val is not None else "MISSING",
                "SHARES",
                shares_eff or "",
                "SEC_EDGAR",
                f"SEC_COMPANYFACTS_ZIP_FILED_LE_{DATA_CUTOFF.replace('-', '_')}",
                shares_val is not None,
            ),
            (
                "market_cap",
                mcap_val,
                "POINT_IN_TIME_VERIFIED" if mcap_val is not None else "NOT_POINT_IN_TIME_VERIFIED",
                "USD",
                mcap_eff,
                "DERIVED_FROM_POINT_IN_TIME_INPUTS",
                "PRICE_X_POINT_IN_TIME_SHARES",
                mcap_val is not None,
            ),
        ]

        for cls in other_classes.get(cik_norm, []):
            cres = _compute_ticker_market_metrics(market_frames.get(cls), spy_ret, spy_var)
            cp = cres.get("current_price")
            field_specs.append(("class_price", cp, "POINT_IN_TIME_VERIFIED" if cp is not None else cres["terminal_market_status"],
                                "USD", cres.get("effective_at") or "", "YFINANCE",
                                f"YFINANCE_HISTORICAL_DAILY_CLOSE_AUTO_ADJUST_FALSE|{cls}", cp is not None))
        for field_id, val, fstatus, curr, eff_at, prov, src, pit_ok in field_specs:
            rows.append(
                {
                    "cik": cik_norm,
                    "canonical_ticker": sym,
                    "data_cutoff": DATA_CUTOFF,
                    "field_id": field_id,
                    "value": float(val) if val is not None else None,
                    "status": fstatus,
                    "terminal_market_status": term_status,
                    "currency": curr,
                    "exchange": exchange,
                    "share_class": src.split("|", 1)[1] if field_id == "class_price" else share_class,
                    "effective_at": eff_at,
                    "retrieved_at": retrieved_at,
                    "provider": prov,
                    "source": src,
                    "source_identifier": f"{sym}|{cik_norm}",
                    "point_in_time_verified": bool(pit_ok),
                }
            )

        if idx % 1000 == 0 or idx == len(issuers):
            logger.info(f"Processed SEC shares + market assembly: {idx}/{len(issuers)}")

    df_out = pd.DataFrame(rows)
    table = pa.Table.from_pandas(df_out, schema=PARQUET_SCHEMA, preserve_index=False)
    pq.write_table(table, parquet_path, compression="snappy")

    max_eff = str(df_out.loc[df_out["effective_at"] != "", "effective_at"].max() or "")
    total_reconciled = sum(status_counter.values())
    if total_reconciled != len(issuers):
        raise RuntimeError(f"Terminal market status reconciliation failed: {total_reconciled} != {len(issuers)}")
    if max_eff > DATA_CUTOFF:
        raise RuntimeError(f"Point-in-time violation: max effective_at {max_eff} > {DATA_CUTOFF}")
    logger.info(
        f"Market data snapshot written: {parquet_path} (rows={len(df_out)}, "
        f"status_counts={dict(status_counter)}, post-cutoff splits reversed={len(post_cutoff_splits_reversed)})"
    )
    return parquet_path
