"""Measurable rules that Python recomputes on new data: invalidation criteria and scenario signposts.

A rule is «metric · operator · threshold · consecutive periods», for example revenue_yoy < 0.03 for
2 quarters. The metric is one of the quarterly series of signals.series(). It is TRIGGERED when the
last `periods` values all meet the condition. An invalidation rule that triggers says the thesis may
be wrong; a signpost of the bear, base or bull scenario that triggers says the company is moving
towards that scenario. Every check is stored (`rule_check`), so the history is never lost.
"""
import json
import operator
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from src.deep import signals

OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
SCENARIOS = ("bear", "base", "bull")


def evaluate(rule: Dict[str, Any], points: List[Tuple[str, float]]) -> Tuple[str, List[Tuple[str, float]]]:
    last = points[: rule["periods"]]
    if len(last) < rule["periods"]:
        return "NO_DATA", last
    hit = all(OPS[rule["operator"]](v, rule["threshold"]) for _, v in last)
    return ("TRIGGERED" if hit else "OK"), last


def record(conn: sqlite3.Connection, rule_id: int, cutoff: str, status: str, last) -> None:
    conn.execute("INSERT OR REPLACE INTO rule_check (rule_id, checked_at, cutoff, status, last_values) VALUES (?,?,?,?,?)",
                 (rule_id, datetime.now(timezone.utc).isoformat(timespec="microseconds"), cutoff, status, json.dumps(last)))


def heading(statuses: Dict[str, List[str]]) -> Optional[str]:
    """{scenario: [status of each signpost]} → the scenario with the largest share of triggered
    signposts; None if no signpost triggers or two scenarios tie."""
    share = {k: sum(s == "TRIGGERED" for s in v) / len(v) for k, v in statuses.items() if v}
    best = max(share.values(), default=0)
    top = [k for k, v in share.items() if v == best]
    return top[0] if best > 0 and len(top) == 1 else None


def current_analyses(conn: sqlite3.Connection) -> List[sqlite3.Row]:
    """The current analysis of each (company, strategy): its latest finished one."""
    return conn.execute(
        "SELECT a.*, c.ticker, f.strategy_id FROM analysis a "
        "JOIN company c ON c.cik=a.cik LEFT JOIN fast_run f ON f.id=a.fast_run_id "
        "WHERE a.id IN ("
        "  SELECT MAX(a2.id) FROM analysis a2 LEFT JOIN fast_run f2 ON f2.id=a2.fast_run_id "
        "  WHERE a2.stage='done' GROUP BY a2.cik, COALESCE(f2.strategy_id, '')"
        ") ORDER BY c.ticker, f.strategy_id"
    ).fetchall()


def check(conn: sqlite3.Connection, cutoff: str) -> List[Dict[str, Any]]:
    """Recomputes the rules of every current analysis with the facts filed up to `cutoff`."""
    from src.financials import store

    out = []
    for a in current_analyses(conn):
        cf = store.load(a["cik"], cutoff)
        ser = signals.series(cf) if cf else {}
        rows, by_scenario = [], {k: [] for k in SCENARIOS}
        for r in conn.execute("SELECT * FROM rule WHERE analysis_id=? ORDER BY id", (a["id"],)):
            status, last = evaluate(dict(r), ser.get(r["metric"], []))
            record(conn, r["id"], cutoff, status, last)
            if r["kind"] in by_scenario:
                by_scenario[r["kind"]].append(status)
            rows.append({"kind": r["kind"], "rule": f"{r['metric']} {r['operator']} {r['threshold']:g} ({r['periods']} periodos)",
                         "status": status, "last": last, "description": r["description"]})
        out.append({"ticker": a["ticker"], "analysis_id": a["id"], "rules": rows, "heading": heading(by_scenario),
                    "signposts": {k: f"{sum(s == 'TRIGGERED' for s in v)}/{len(v)}" for k, v in by_scenario.items() if v}})
    conn.commit()
    return out
