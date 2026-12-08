"""Incremental Finnhub company news fetcher and clean grouping for Portfolio & Watchlist.

Strict methodological guarantee:
- News headlines are stored ONLY as recent context (never trigger «Revisar DEEP», never modify a thesis).
- Respects Finnhub's free-tier rate limit (60 req/min) via local caching and gentle request spacing.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
import html
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import time
from typing import Any, Dict, List, Optional, Set

import requests

from src.db import upsert
from src.monitoring.config import load as load_cfg
from src.monitoring.triggers import tracked_targets
from src.screening.config.settings import settings

logger = logging.getLogger(__name__)
FINNHUB_NEWS_URL = "https://finnhub.io/api/v1/company-news"

# Common corporate suffixes & generic words excluded when extracting distinctive company name tokens
_CORP_STOPWORDS: Set[str] = {
    "inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "plc",
    "llc", "lp", "nv", "sa", "ag", "se", "holdings", "holding", "group", "international",
    "enterprises", "enterprise", "industries", "industry", "technologies", "technology",
    "solutions", "services", "service", "systems", "system", "partners", "partner",
    "financial", "capital", "global", "american", "america", "usa", "us", "class", "common",
    "stock", "shares", "platforms", "platform", "biosciences", "pharmaceuticals",
    "pharmaceutical", "therapeutics", "outdoor", "brands", "brand", "stores", "store",
    "communications", "networks", "network", "labs", "laboratory", "laboratories",
    "energy", "resources", "properties", "trust", "reit", "bank", "bancorp", "insurance",
    "healthcare", "health", "medical", "media", "entertainment", "products", "foods",
    "food", "retail", "holdings", "the", "of", "and", "for", "new", "world", "first",
    "national", "united", "general", "standard", "pacific", "atlantic", "northern",
    "southern", "eastern", "western", "central", "digital", "advanced", "integrated",
}

# Short/common English words that coincide with tickers: require market syntax ($TICKER / NASDAQ: TICKER)
_AMBIGUOUS_TICKERS: Set[str] = {
    "A", "AI", "ALL", "AN", "APP", "ARE", "AT", "BE", "BIG", "BOX", "BUY", "BY", "CAN",
    "CAR", "CASH", "COST", "DO", "FAST", "FOR", "FUN", "GAS", "GO", "GOOD", "HAS", "HE",
    "HIGH", "HOME", "HOPE", "IN", "IS", "IT", "LIFE", "LOVE", "LOW", "MAN", "ME", "MY",
    "NET", "NEW", "NO", "NOW", "OF", "ON", "ONE", "OR", "OUT", "PAY", "PLAY", "REAL",
    "RUN", "SAFE", "SEE", "SO", "TECH", "TO", "TOP", "TRUE", "TWO", "UP", "US", "WAY",
    "WE", "WELL", "WORK", "AIR", "BEST", "CORE", "DATA", "GOLD", "GROW", "HOLD", "NEXT",
    "OPEN", "PEAK", "PLUS", "POST", "PRO", "PURE", "SAVE", "TEAM", "TIME", "TURN", "VAST",
}

# Well-known consumer brands owned by parent companies whose headlines often cite the brand
_KNOWN_BRAND_ALIASES: Dict[str, List[str]] = {
    "AAPL": ["apple", "iphone", "ipad", "macbook", "airpods", "tim cook"],
    "META": ["meta", "facebook", "instagram", "whatsapp", "zuckerberg"],
    "GOOGL": ["alphabet", "google", "youtube", "waymo", "deepmind"],
    "GOOG": ["alphabet", "google", "youtube", "waymo", "deepmind"],
    "AMZN": ["amazon", "aws", "prime video"],
    "MSFT": ["microsoft", "azure", "xbox", "copilot"],
    "DECK": ["deckers", "hoka", "ugg", "teva"],
    "BKNG": ["booking holdings", "booking.com", "priceline", "kayak", "opentable"],
    "FHI": ["federated hermes"],
}


def _name_match_terms(ticker: str, company_name: Optional[str]) -> List[str]:
    """Derives distinctive lowercase brand/name phrases from a ticker and SEC company name."""
    tk = str(ticker or "").strip().upper()
    terms: List[str] = []
    for alias in _KNOWN_BRAND_ALIASES.get(tk, []):
        if alias not in terms:
            terms.append(alias)

    raw = re.sub(r"[^A-Za-z0-9&\-\s'.]", " ", str(company_name or "")).strip()
    if raw:
        # Remove trailing punctuation / legal suffixes cleanly
        words = [w.strip(".'-").lower() for w in raw.split() if w.strip(".'-")]
        cleaned = [w for w in words if w not in _CORP_STOPWORDS and len(w) >= 2]
        if len(cleaned) >= 2:
            phrase = " ".join(cleaned[:2])
            if len(phrase) >= 5 and phrase not in terms:
                terms.append(phrase)
        if cleaned:
            lead = cleaned[0]
            # Primary single-word name stem (e.g. "apple", "incyte", "deckers", "rambus", "acadia")
            if len(lead) >= 4 and lead not in terms:
                terms.append(lead)
        elif words:
            # Fallback if all words were in stopwords (rare, e.g. "General Electric")
            phrase = " ".join(words[:2])
            if len(phrase) >= 5 and phrase not in terms:
                terms.append(phrase)
    return terms


def is_relevant_company_news(
    headline: str,
    summary: str,
    ticker: str,
    company_name: Optional[str] = None,
) -> bool:
    """Deterministic relevance filter rejecting generic market/macro/ETF syndication noise.

    A Finnhub/Yahoo article is kept only if the headline explicitly references the company's
    ticker (with market framing for short/common words) or a distinctive company/brand name.
    """
    hl = str(headline or "").strip()
    if not hl:
        return False
    tk = str(ticker or "").strip().upper()
    if tk:
        # Explicit market-qualified ticker always counts: $AAPL, (AAPL), NASDAQ: AAPL, NYSE: AAPL
        if re.search(rf"(?:\$|[\(\[:\s](?:NASDAQ|NYSE|AMEX)\s*:\s*|\(){re.escape(tk)}(?:[\)\],\s:]|$)", hl, flags=re.IGNORECASE):
            return True
        # Standalone uppercase ticker for unambiguous 3+ char symbols
        if len(tk) >= 3 and tk not in _AMBIGUOUS_TICKERS:
            if re.search(rf"(?<![A-Za-z0-9]){re.escape(tk)}(?![A-Za-z0-9])", hl):
                return True

    hl_low = hl.lower()
    for term in _name_match_terms(tk, company_name):
        if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", hl_low):
            return True
    return False


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _news_cache_dir() -> Path:
    d = settings.CACHE_DIR / "monitoring" / "news"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _is_fresh(path: Path, max_age_hours: float) -> bool:
    if not path.is_file():
        return False
    return (datetime.now().timestamp() - path.stat().st_mtime) < max_age_hours * 3600.0


def _fetch_finnhub_news(
    ticker: str,
    start_iso: str,
    end_iso: str,
    api_key: Optional[str],
    online: bool,
    max_age_hours: float,
) -> Optional[List[Dict[str, Any]]]:
    dest = _news_cache_dir() / f"{ticker.upper()}_{start_iso}_{end_iso}.json"
    if _is_fresh(dest, max_age_hours):
        try:
            return json.loads(dest.read_text(encoding="utf-8"))
        except Exception:
            pass
    if not online or not api_key:
        if dest.is_file():
            try:
                return json.loads(dest.read_text(encoding="utf-8"))
            except Exception:
                return None
        return None

    for attempt in range(4):
        try:
            r = requests.get(
                FINNHUB_NEWS_URL,
                params={"symbol": ticker.upper(), "from": start_iso, "to": end_iso, "token": api_key},
                timeout=20,
            )
            if r.status_code == 429 and attempt < 3:
                time.sleep(2.5 * (attempt + 1))
                continue
            r.raise_for_status()
            rows = r.json()
            if not isinstance(rows, list):
                rows = []
            dest.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
            return rows
        except Exception as exc:
            if attempt < 3:
                time.sleep(1.5 * (attempt + 1))
                continue
            logger.warning("Finnhub news fetch failed for %s: %s", ticker, exc)
            if dest.is_file():
                try:
                    return json.loads(dest.read_text(encoding="utf-8"))
                except Exception:
                    pass
            return None
    return None


def sync_company_news(
    conn: sqlite3.Connection,
    cutoff: str,
    online: bool = True,
    cfg: Optional[Dict[str, Any]] = None,
    news_fetcher=None,
) -> Dict[str, Any]:
    """Incrementally fetches and stores recent Finnhub headlines ONLY for active Portfolio & Watchlist."""
    c = cfg or load_cfg()
    ncfg = c["news"]
    api_key = os.getenv(ncfg["key_env"])
    targets = tracked_targets(conn)
    by_cik: Dict[str, Dict[str, Any]] = {}
    for t in targets:
        by_cik.setdefault(t["cik"], t)

    if not by_cik:
        return {"companies": 0, "articles_added": 0, "skipped_no_key": False}

    if online and not api_key and news_fetcher is None:
        logger.info("FINNHUB_API_KEY no configurada: se omite la descarga de noticias de contexto.")
        return {"companies": len(by_cik), "articles_added": 0, "skipped_no_key": True}

    default_start = (date.fromisoformat(cutoff) - timedelta(days=int(ncfg["default_lookback_days"]))).isoformat()
    max_age = float(ncfg["cache_max_age_hours"])
    max_per = int(ncfg["max_articles_per_company"])
    sum_chars = int(ncfg["summary_chars"])
    min_gap = float(ncfg["min_request_interval_seconds"])

    added = 0
    last_call = 0.0
    now_ts = _now()

    for cik, info in by_cik.items():
        ticker = info["ticker"]
        sync_row = conn.execute("SELECT last_news_date FROM company_sync_state WHERE cik=?", (cik,)).fetchone()
        last_dt = sync_row["last_news_date"] if sync_row and sync_row["last_news_date"] else None
        if last_dt and last_dt >= default_start and last_dt <= cutoff:
            # 1-day overlap to avoid timezone misses; dedup_key avoids duplicates
            start_iso = max(default_start, (date.fromisoformat(last_dt) - timedelta(days=1)).isoformat())
        else:
            start_iso = default_start

        if news_fetcher is not None:
            rows = news_fetcher(ticker, start_iso, cutoff, online)
        else:
            dest = _news_cache_dir() / f"{ticker.upper()}_{start_iso}_{cutoff}.json"
            if online and api_key and not _is_fresh(dest, max_age) and last_call > 0:
                elapsed = time.monotonic() - last_call
                if elapsed < min_gap:
                    time.sleep(min_gap - elapsed)
            rows = _fetch_finnhub_news(ticker, start_iso, cutoff, api_key, online, max_age)
            last_call = time.monotonic()

        if not rows:
            continue

        # Sort newest first, deduplicate by normalized headline, cap per company so mega-caps don't flood DB
        seen_norm = set()
        kept = 0
        latest_pub = last_dt
        for item in sorted(rows, key=lambda x: -int(x.get("datetime") or 0)):
            headline = str(item.get("headline") or "").strip()
            if not headline:
                continue
            raw_summary = " ".join(str(item.get("summary") or "").split())[:sum_chars]
            if not is_relevant_company_news(headline, raw_summary, ticker, info.get("name")):
                continue
            ts = item.get("datetime")
            try:
                pub_dt = datetime.fromtimestamp(int(ts), tz=timezone.utc).date().isoformat() if ts else cutoff
            except (ValueError, TypeError, OSError):
                pub_dt = cutoff
            if pub_dt > cutoff or pub_dt < default_start:
                continue
            norm = " ".join(headline.lower().split())
            if norm in seen_norm:
                continue
            seen_norm.add(norm)
            dkey = f"{cik}:{hashlib.sha256(norm.encode('utf-8')).hexdigest()[:20]}"
            summary = raw_summary
            cur = conn.execute(
                "INSERT OR IGNORE INTO company_news "
                "(cik, ticker, published_at, source, headline, summary, url, category, dedup_key, fetched_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    cik, ticker, pub_dt, str(item.get("source") or "").strip(),
                    headline, summary, str(item.get("url") or "").strip(),
                    str(item.get("category") or "").strip(), dkey, now_ts,
                ),
            )
            added += cur.rowcount
            if latest_pub is None or pub_dt > latest_pub:
                latest_pub = pub_dt
            kept += 1
            if kept >= max_per:
                break

        if latest_pub:
            upsert(
                conn,
                "company_sync_state",
                {
                    "cik": cik,
                    "ticker": ticker,
                    "last_news_date": latest_pub,
                    "last_updated_at": now_ts,
                },
                ["cik"],
            )

    conn.commit()
    return {"companies": len(by_cik), "articles_added": added, "skipped_no_key": False}


def grouped_recent_news(
    conn: sqlite3.Connection,
    as_of: Optional[str] = None,
    days: Optional[int] = None,
    max_per_company: int = 5,
    only_tracked: bool = True,
) -> List[Dict[str, Any]]:
    """Returns recent news cleanly grouped by company (context only, never a raw endless feed)."""
    cfg = load_cfg()["news"]
    cut = (as_of or date.today().isoformat())[:10]
    win = int(days if days is not None else cfg["display_days"])
    since = (date.fromisoformat(cut) - timedelta(days=win)).isoformat()

    tracked = tracked_targets(conn)
    meta_by_cik: Dict[str, Dict[str, Any]] = {}
    for t in tracked:
        cur = meta_by_cik.setdefault(t["cik"], {
            "cik": t["cik"], "ticker": t["ticker"], "name": t["name"],
            "in_portfolio": False, "in_watchlist": False,
        })
        cur["in_portfolio"] = cur["in_portfolio"] or t["in_portfolio"]
        cur["in_watchlist"] = cur["in_watchlist"] or t["in_watchlist"]

    rows = conn.execute(
        "SELECT * FROM company_news WHERE published_at >= ? AND published_at <= ? "
        "ORDER BY published_at DESC, id DESC",
        (since, cut),
    ).fetchall()

    # Check if each company currently has an active trigger so UI can note "acompaña a un disparador"
    trigger_ciks = {
        r["cik"]
        for r in conn.execute(
            "SELECT DISTINCT cik FROM monitoring_event WHERE recommends_deep=1 AND status IN ('unread', 'read')"
        ).fetchall()
    }

    groups: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        cik = r["cik"]
        if only_tracked and meta_by_cik and cik not in meta_by_cik:
            continue
        meta = meta_by_cik.get(cik) or {
            "cik": cik, "ticker": r["ticker"], "name": r["ticker"],
            "in_portfolio": False, "in_watchlist": False,
        }
        if not is_relevant_company_news(r["headline"], r["summary"], meta["ticker"], meta.get("name")):
            continue
        g = groups.setdefault(cik, {
            **meta,
            "has_active_trigger": cik in trigger_ciks,
            "total_count": 0,
            "latest_date": r["published_at"],
            "articles": [],
        })
        g["total_count"] += 1
        if len(g["articles"]) < max_per_company:
            g["articles"].append({
                "id": r["id"],
                "published_at": r["published_at"],
                "source": r["source"],
                "headline": html.unescape(str(r["headline"] or "")),
                "summary": html.unescape(str(r["summary"] or "")),
                "url": r["url"],
            })

    out = list(groups.values())
    out.sort(key=lambda x: (not x["has_active_trigger"], not x["in_portfolio"], x["latest_date"]), reverse=False)
    # Put triggered & portfolio companies first, then newest date
    out.sort(key=lambda x: (0 if x["has_active_trigger"] else 1, 0 if x["in_portfolio"] else 1, x["ticker"]))
    return out
