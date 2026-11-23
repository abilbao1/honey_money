"""Invalidation criteria: measurable rules that Python recomputes on new data.

A rule is «metric · operator · threshold · consecutive periods», for example
revenue_yoy < 0.03 for 2 quarters. The metric is one of the quarterly series of signals.series().
It is TRIGGERED when the last `periods` values all meet the condition.
"""
import json
import logging
import operator
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from src.deep import signals

logger = logging.getLogger(__name__)
OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}


def evaluate(rule: Dict[str, Any], points: List[Tuple[str, float]]) -> Tuple[str, List[Tuple[str, float]]]:
    last = points[: rule["periods"]]
    if len(last) < rule["periods"]:
        return "NO_DATA", last
    hit = all(OPS[rule["operator"]](v, rule["threshold"]) for _, v in last)
    return ("TRIGGERED" if hit else "OK"), last


def check(conn: sqlite3.Connection, cutoff: str) -> List[Dict[str, Any]]:
    """Recomputes every stored rule with the facts filed up to `cutoff`."""
    from src.financials import store

    out = []
    rules = conn.execute("SELECT i.*, c.ticker FROM invalidation i JOIN company c ON c.cik=i.cik ORDER BY c.ticker, i.id").fetchall()
    by_cik: Dict[str, Dict[str, list]] = {}
    for r in rules:
        if r["cik"] not in by_cik:
            cf = store.load(r["cik"], cutoff)
            by_cik[r["cik"]] = signals.series(cf) if cf else {}
        status, last = evaluate(dict(r), by_cik[r["cik"]].get(r["metric"], []))
        conn.execute("UPDATE invalidation SET status=?, last_checked=?, last_values=? WHERE id=?",
                     (status, datetime.now(timezone.utc).isoformat(timespec="seconds"), json.dumps(last), r["id"]))
        out.append({"ticker": r["ticker"], "rule": f"{r['metric']} {r['operator']} {r['threshold']} ({r['periods']} periodos)",
                    "status": status, "last": last, "description": r["description"]})
    conn.commit()
    return out
