"""
Deterministic Point-in-Time Market Data Snapshot Builder for 2026-10-08 (WP-H8A2 / H8A2-AC2).

Acquires 3-year daily OHLCV + corporate actions via yfinance (auto_adjust=False, actions=True)
for 100% of the 5,890 canonical issuers in data/universe/universe_snapshot_2026-10-08.json,
reverses any post-2026-10-08 stock splits, slices strictly <= 2026-10-08, extracts point-in-time
SEC shares outstanding (filed <= 2026-10-08) from companyfacts.zip, reconciles 100% of the
5,890 universe into explicit terminal_market_status buckets, verifies 67/67 price parity against
outputs/candidates_mid-large.parquet, and seals:
  - data/market_data/preliminary_market_data_snapshot_2026-10-08.parquet
  - data/market_data/market_data_snapshot_2026-10-08_manifest.json
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import sys
import time
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import yfinance as yf

FEDERALES_DIR = Path(__file__).resolve().parents[1]
if str(FEDERALES_DIR) not in sys.path:
    sys.path.insert(0, str(FEDERALES_DIR))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("acquire_market_data_snapshot_20261008")

DATA_CUTOFF = "2026-10-08"
POST_CUTOFF_START = "2026-10-09"
HISTORY_START = "2023-10-01"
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
        ("source_hash", pa.string()),
        ("point_in_time_verified", pa.bool_()),
    ]
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _derive_share_class(symbol: str) -> str:
    sym = (symbol or "").strip().upper()
    if "-" in sym:
        suffix = sym.split("-", 1)[1].strip()
        if suffix:
            return f"CLASS_{suffix}"
    return "COMMON"


def _extract_pit_shares_from_zip(
    zf: zipfile.ZipFile,
    zip_names: set,
    cik_norm: str,
    cutoff: str,
) -> Tuple[Optional[float], Optional[str]]:
    entry_name = f"CIK{cik_norm}.json"
    if entry_name not in zip_names:
        return None, None
    try:
        with zf.open(entry_name) as fp:
            payload = json.load(fp)
    except Exception:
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
        return {"terminal_market_status": "NO_PRE_CUTOFF_BARS_BEFORE_2026_10_08"}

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


def _verify_reference_price_parity(parquet_path: Path) -> Dict[str, Any]:
    ref_path = FEDERALES_DIR / "outputs" / "candidates_mid-large.parquet"
    ref_df = pq.read_table(ref_path).to_pandas()
    snap_df = pq.read_table(parquet_path).to_pandas()
    price_rows = snap_df[snap_df["field_id"] == "current_price"].set_index("canonical_ticker")

    mismatches: List[Dict[str, Any]] = []
    max_abs_diff = 0.0
    matched_count = 0

    for _, row in ref_df.iterrows():
        ticker = str(row["ticker"])
        ref_price = float(row["price"])
        if ticker not in price_rows.index:
            mismatches.append({"ticker": ticker, "reason": "MISSING_IN_SNAPSHOT", "ref_price": ref_price})
            continue
        snap_val = price_rows.loc[ticker, "value"]
        if pd.isna(snap_val):
            mismatches.append({"ticker": ticker, "reason": "NAN_PRICE_IN_SNAPSHOT", "ref_price": ref_price})
            continue
        diff = abs(float(snap_val) - ref_price)
        if diff > max_abs_diff:
            max_abs_diff = diff
        if diff <= 1e-4:
            matched_count += 1
        else:
            mismatches.append(
                {
                    "ticker": ticker,
                    "ref_price": ref_price,
                    "snapshot_price": float(snap_val),
                    "abs_diff": diff,
                }
            )

    return {
        "reference_parquet": "outputs/candidates_mid-large.parquet",
        "reference_count": int(len(ref_df)),
        "matched_within_1e_4": matched_count,
        "differences_over_1e_4": len(mismatches),
        "max_abs_diff": max_abs_diff,
        "mismatches": mismatches,
        "parity_passed": len(mismatches) == 0 and matched_count == len(ref_df),
    }


def main() -> int:
    universe_path = FEDERALES_DIR / "data" / "universe" / "universe_snapshot_2026-10-08.json"
    zip_path = FEDERALES_DIR / "data" / "sec_edgar" / "companyfacts.zip"
    out_dir = FEDERALES_DIR / "data" / "market_data"
    out_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = out_dir / "preliminary_market_data_snapshot_2026-10-08.parquet"
    manifest_path = out_dir / "market_data_snapshot_2026-10-08_manifest.json"

    with open(universe_path, "r", encoding="utf-8") as f:
        universe_payload = json.load(f)
    issuers = universe_payload["canonical_issuers"]
    universe_sha256 = _sha256_file(universe_path)
    logger.info(f"Loaded {len(issuers)} canonical issuers from {universe_path.name} (sha256={universe_sha256})")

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
        raise RuntimeError("Failed to compute SPY benchmark weekly returns prior to 2026-10-08")

    valid_symbols: List[str] = []
    invalid_ciks = set()
    for iss in issuers:
        cik_norm = str(iss.get("cik", "")).strip().zfill(10)
        sym = str(iss.get("symbol") or "").strip()
        if not sym or any(ch.isspace() for ch in sym):
            invalid_ciks.add(cik_norm)
        else:
            valid_symbols.append(sym)

    unique_symbols = list(dict.fromkeys(valid_symbols))
    logger.info(f"Pass 1 yfinance download for {len(unique_symbols)} unique symbols...")
    market_frames = _download_chunks(unique_symbols, chunk_size=120, pause_s=0.2)

    missing_after_p1 = [s for s in unique_symbols if s not in market_frames]
    if missing_after_p1:
        logger.info(f"Pass 2 smaller-batch retry for {len(missing_after_p1)} symbols without Pass 1 frames...")
        retry_frames = _download_chunks(missing_after_p1, chunk_size=30, pause_s=0.4)
        market_frames.update(retry_frames)

    rows: List[Dict[str, Any]] = []
    status_counter: Counter = Counter()
    post_cutoff_splits_reversed: List[Dict[str, Any]] = []
    shares_available_count = 0
    market_cap_available_count = 0

    with zipfile.ZipFile(zip_path, "r") as zf:
        zip_names = set(zf.namelist())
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

            shares_val, shares_eff = _extract_pit_shares_from_zip(zf, zip_names, cik_norm, DATA_CUTOFF)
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
                    "YFINANCE_WEEKLY_RETURNS_VS_SPY_CUTOFF_2026_10_08",
                    beta_val is not None,
                ),
                (
                    "shares_outstanding",
                    shares_val,
                    "POINT_IN_TIME_VERIFIED" if shares_val is not None else "MISSING",
                    "SHARES",
                    shares_eff or "",
                    "SEC_EDGAR",
                    "SEC_COMPANYFACTS_ZIP_FILED_LE_2026_10_08",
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

            for field_id, val, fstatus, curr, eff_at, prov, src, pit_ok in field_specs:
                src_hash = _sha256_text(f"{cik_norm}|{sym}|{DATA_CUTOFF}|{field_id}|{val}|{eff_at}|{term_status}")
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
                        "share_class": share_class,
                        "effective_at": eff_at,
                        "retrieved_at": retrieved_at,
                        "provider": prov,
                        "source": src,
                        "source_identifier": f"{sym}|{cik_norm}",
                        "source_hash": src_hash,
                        "point_in_time_verified": bool(pit_ok),
                    }
                )

            if idx % 1000 == 0 or idx == len(issuers):
                logger.info(f"Processed SEC shares + market assembly: {idx}/{len(issuers)}")

    df_out = pd.DataFrame(rows)
    table = pa.Table.from_pandas(df_out, schema=PARQUET_SCHEMA, preserve_index=False)
    pq.write_table(table, parquet_path, compression="snappy")

    parquet_sha256 = _sha256_file(parquet_path)
    parity = _verify_reference_price_parity(parquet_path)

    max_eff = str(df_out.loc[df_out["effective_at"] != "", "effective_at"].max() or "")
    total_reconciled = sum(status_counter.values())
    if total_reconciled != len(issuers):
        raise RuntimeError(f"Terminal market status reconciliation failed: {total_reconciled} != {len(issuers)}")
    if max_eff > DATA_CUTOFF:
        raise RuntimeError(f"Point-in-time violation: max effective_at {max_eff} > {DATA_CUTOFF}")

    manifest = {
        "snapshot_id": "preliminary_market_data_snapshot_2026-10-08",
        "work_package_id": "WP-H8A2",
        "data_cutoff": DATA_CUTOFF,
        "generated_at_utc": retrieved_at,
        "source_universe_path": "data/universe/universe_snapshot_2026-10-08.json",
        "source_universe_sha256": universe_sha256,
        "parquet_path": "data/market_data/preliminary_market_data_snapshot_2026-10-08.parquet",
        "parquet_sha256": parquet_sha256,
        "total_canonical_issuers": len(issuers),
        "total_rows": int(len(df_out)),
        "fields_per_issuer": ["current_price", "adv_20d", "beta", "shares_outstanding", "market_cap"],
        "terminal_market_status_counts": dict(sorted(status_counter.items())),
        "terminal_market_status_reconciled_total": total_reconciled,
        "shares_outstanding_available_count": shares_available_count,
        "market_cap_available_count": market_cap_available_count,
        "max_effective_at_observed": max_eff,
        "point_in_time_effective_at_le_cutoff": max_eff <= DATA_CUTOFF,
        "yfinance_download_config": {
            "start": HISTORY_START,
            "interval": "1d",
            "auto_adjust": False,
            "actions": True,
            "post_cutoff_split_detection_start": POST_CUTOFF_START,
            "benchmark": BENCHMARK_SYMBOL,
        },
        "post_cutoff_splits_reversed_count": len(post_cutoff_splits_reversed),
        "post_cutoff_splits_reversed": post_cutoff_splits_reversed,
        "reference_price_parity": parity,
    }

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
        f.write("\n")

    logger.info(
        f"Snapshot sealed: {parquet_path} (rows={len(df_out)}, status_counts={dict(status_counter)}, parity={parity['parity_passed']}, max_diff={parity['max_abs_diff']})"
    )
    return 0 if parity["parity_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
