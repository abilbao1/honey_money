"""News headlines of the year before the cutoff (Finnhub, free plan, optional) and their tone.

Context only: the tone never enters a score, a signal or the thesis evidence. One LLM call per company
groups the headlines in themes with their tone; Python checks that every headline it cites exists.
Without FINNHUB_API_KEY in .env this step is skipped. Finnhub keeps about one year of news, so a cutoff
older than that gets fewer or no headlines.
"""
import json
import logging
import os
import sqlite3
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

import requests

from src.db import upsert
from src.deep import llm
from src.deep.collect import cache_dir
from src.deep.config import load, prompt

logger = logging.getLogger(__name__)
URL = "https://finnhub.io/api/v1/company-news"


def headlines(ticker: str, cutoff: str, online: bool) -> Optional[List[Dict[str, Any]]]:
    """[{id, date, source, headline, summary}] latest first; None without a key and without cache."""
    cfg = load()["news"]
    since = (date.fromisoformat(cutoff) - timedelta(days=cfg["lookback_days"])).isoformat()
    dest = cache_dir() / "news" / f"{ticker}_{since}_{cutoff}.json"
    if dest.is_file():
        rows = json.loads(dest.read_text(encoding="utf-8"))
    else:
        key = os.getenv(cfg["key_env"])
        if not key or not online:
            return None
        r = requests.get(URL, params={"symbol": ticker, "from": since, "to": cutoff, "token": key}, timeout=30)
        r.raise_for_status()
        rows = r.json()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    seen, out = set(), []
    for x in sorted(rows, key=lambda x: -x.get("datetime", 0)):
        d = date.fromtimestamp(x.get("datetime", 0)).isoformat()
        h = (x.get("headline") or "").strip()
        if d > cutoff or not h or h.lower() in seen:
            continue
        seen.add(h.lower())
        out.append({"id": f"N{len(out) + 1}", "date": d, "source": x.get("source", ""), "headline": h,
                    "summary": (x.get("summary") or "")[: cfg["summary_chars"]]})
    return out[: cfg["max_headlines"]]


def check(answer: Dict[str, Any], ids: set) -> List[str]:
    errors = []
    for i, t in enumerate(answer.get("themes") or []):
        if t.get("tone") not in ("positivo", "negativo", "neutro"):
            errors.append(f"themes[{i}]: tono no válido")
        bad = [h for h in t.get("headlines") or [] if h not in ids]
        if not t.get("headlines") or bad:
            errors.append(f"themes[{i}]: titulares inexistentes o vacíos {bad}")
    return errors


def tone(conn: sqlite3.Connection, aid: int, company: str, ticker: str, cutoff: str, online: bool) -> str:
    """'skipped' (no key or no news), 'waiting' (LLM) or 'done'; the result goes to the argument table."""
    rows = headlines(ticker, cutoff, online)
    if not rows:
        return "skipped"
    lines = "\n".join(f"{r['id']} [{r['date']} · {r['source']}] {r['headline']}" + (f" — {r['summary']}" if r["summary"] else "")
                      for r in rows)
    user = prompt("news.md").format(company=company, ticker=ticker, cutoff=cutoff, n=len(rows), headlines=lines)
    key, answer = llm.ask(conn, f"news:{aid}", prompt("news_system.md"), user)
    if answer is None:
        return "waiting"
    errors = check(answer, {r["id"] for r in rows})
    answer["headlines"] = {r["id"]: r for r in rows}
    upsert(conn, "argument", {"analysis_id": aid, "kind": "news", "llm_key": key, "content": answer,
                              "valid": int(not errors), "errors": errors}, ["analysis_id", "kind"])
    conn.commit()
    return "done"
