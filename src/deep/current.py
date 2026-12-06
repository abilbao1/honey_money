"""Single source of truth for resolving the current DEEP analysis per (CIK, strategy).

Prevalence rule (approved in Block D):
1. Newer financial results (`facts_as_of`, fallback `cutoff`) always win — a mechanical analysis
   run after new SEC/XBRL results supersedes an older LLM analysis so stale theses do not linger.
2. On the same financial results (`facts_as_of`), an LLM analysis always wins over a mechanical one.
3. Ties break by `cutoff` DESC, then `id` DESC.

Every consumer (DEEP tracking, invalidation, reconcile, Technical, Macro, Monitoring, Portfolio,
Watchlist, Allocator, Journal, Track Record and UI) queries this module instead of writing ad-hoc SQL.
"""
from __future__ import annotations

import sqlite3
from typing import Any, Dict, List, Optional, Sequence

from src.deep import llm


_STRAT_EXPR = "COALESCE(NULLIF(a.strategy_id, ''), f.strategy_id, '')"
_FACTS_EXPR = "COALESCE(NULLIF(a.facts_as_of, ''), a.cutoff)"
_PREVALENCE_ORDER = (
    f"{_FACTS_EXPR} DESC, "
    "CASE WHEN a.mode = 'llm' THEN 1 ELSE 0 END DESC, "
    "a.cutoff DESC, "
    "a.id DESC"
)

_SELECT_COLS = (
    "a.id, a.cik, a.fast_run_id, a.cutoff, a.stage, a.mode, "
    f"{_STRAT_EXPR} AS strategy_id, "
    f"{_FACTS_EXPR} AS facts_as_of, "
    "a.deep_config_version, a.inputs_key, a.code_commit, a.price, a.created_at, a.updated_at, "
    "c.ticker, c.name, c.industry, c.sic, f.run_dir, f.data_cutoff, f.strategy_version"
)


def _norm_strategy(strategy_id: Optional[str]) -> str:
    return (strategy_id or "").strip().upper().replace("-", "_")


def current_analysis(
    conn: sqlite3.Connection,
    cik: str,
    strategy_id: Optional[str] = None,
    cutoff: Optional[str] = None,
    mode: Optional[str] = None,
) -> Optional[sqlite3.Row]:
    """Returns the current finished analysis for `(cik, strategy_id)` under the prevalence rule."""
    where = ["a.cik = ?", "a.stage = 'done'"]
    params: List[Any] = [cik]
    sid = _norm_strategy(strategy_id)
    if sid and sid != "UNASSIGNED":
        where.append(f"UPPER({_STRAT_EXPR}) = ?")
        params.append(sid)
    if cutoff:
        where.append("a.cutoff <= ?")
        params.append(cutoff)
    if mode:
        where.append("a.mode = ?")
        params.append(mode)
    sql = (
        f"SELECT {_SELECT_COLS} "
        "FROM analysis a "
        "LEFT JOIN company c ON c.cik = a.cik "
        "LEFT JOIN fast_run f ON f.id = a.fast_run_id "
        f"WHERE {' AND '.join(where)} "
        f"ORDER BY {_PREVALENCE_ORDER} LIMIT 1"
    )
    return conn.execute(sql, tuple(params)).fetchone()


def current_analyses(
    conn: sqlite3.Connection,
    cutoff: Optional[str] = None,
    strategy: Optional[str] = None,
    only: Optional[Sequence[str]] = None,
    mode: Optional[str] = None,
    exclude_controls: bool = False,
) -> List[sqlite3.Row]:
    """Returns one current finished analysis per `(cik, strategy_id)` under the prevalence rule."""
    where = ["a.stage = 'done'"]
    params: List[Any] = []
    if cutoff:
        where.append("a.cutoff <= ?")
        params.append(cutoff)
    if mode:
        where.append("a.mode = ?")
        params.append(mode)
    if exclude_controls:
        where.append("instr(COALESCE(f.run_dir, ''), 'control_') = 0")
    sid = _norm_strategy(strategy)
    if sid:
        where.append(f"UPPER({_STRAT_EXPR}) = ?")
        params.append(sid)

    sql = (
        "WITH ranked AS ("
        f"  SELECT {_SELECT_COLS}, "
        f"         ROW_NUMBER() OVER (PARTITION BY a.cik, UPPER({_STRAT_EXPR}) ORDER BY {_PREVALENCE_ORDER}) AS rn "
        "  FROM analysis a "
        "  LEFT JOIN company c ON c.cik = a.cik "
        "  LEFT JOIN fast_run f ON f.id = a.fast_run_id "
        f"  WHERE {' AND '.join(where)}"
        ") "
        "SELECT * FROM ranked WHERE rn = 1 ORDER BY ticker, strategy_id"
    )
    rows = conn.execute(sql, tuple(params)).fetchall()
    if only:
        wanted = {x.strip().upper() for x in only if x and x.strip()}
        wanted_ciks = {x.strip().zfill(10) for x in only if x and x.strip().isdigit()}
        rows = [
            r for r in rows
            if (r["ticker"] or "").upper() in wanted or r["cik"] in wanted_ciks
        ]
    return rows


def latest_for_mode(
    conn: sqlite3.Connection,
    cik: str,
    strategy_id: str,
    mode: str,
    cutoff: Optional[str] = None,
) -> Optional[sqlite3.Row]:
    """Most recent finished analysis for `(cik, strategy_id)` restricted to `mode` ('llm' | 'mechanical')."""
    return current_analysis(conn, cik, strategy_id, cutoff=cutoff, mode=mode)


def previous_analysis_id(
    conn: sqlite3.Connection,
    cik: str,
    strategy_id: str,
    before_id: int,
    mode: Optional[str] = None,
) -> Optional[int]:
    """Most recent finished analysis with `id < before_id` for `(cik, strategy_id)` (optionally same mode)."""
    where = ["a.cik = ?", "a.stage = 'done'", "a.id < ?"]
    params: List[Any] = [cik, before_id]
    sid = _norm_strategy(strategy_id)
    if sid:
        where.append(f"UPPER({_STRAT_EXPR}) = ?")
        params.append(sid)
    if mode:
        where.append("a.mode = ?")
        params.append(mode)
    row = conn.execute(
        "SELECT a.id FROM analysis a LEFT JOIN fast_run f ON f.id = a.fast_run_id "
        f"WHERE {' AND '.join(where)} ORDER BY a.id DESC LIMIT 1",
        tuple(params),
    ).fetchone()
    return int(row["id"]) if row else None


def superseded_llm_analysis(
    conn: sqlite3.Connection,
    analysis_row: Any,
) -> Optional[sqlite3.Row]:
    """When `analysis_row` is mechanical, returns the older LLM analysis it superseded (if any)."""
    if not analysis_row or analysis_row["mode"] != "mechanical":
        return None
    prev_llm = latest_for_mode(conn, analysis_row["cik"], analysis_row["strategy_id"], "llm")
    if prev_llm is None:
        return None
    cur_facts = analysis_row["facts_as_of"] or analysis_row["cutoff"] or ""
    llm_facts = prev_llm["facts_as_of"] or prev_llm["cutoff"] or ""
    if cur_facts > llm_facts:
        return prev_llm
    return None


def in_progress_analyses(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Unfinished analyses (`stage != 'done'`), newest per `(cik, strategy_id)`, excluding control runs
    and any unfinished row superseded by a newer finished analysis of the same mode (or same/newer
    results)."""
    rows = conn.execute(
        f"SELECT {_SELECT_COLS} "
        "FROM analysis a "
        "LEFT JOIN company c ON c.cik = a.cik "
        "LEFT JOIN fast_run f ON f.id = a.fast_run_id "
        "WHERE a.stage != 'done' "
        "AND instr(COALESCE(f.run_dir, ''), 'control_') = 0 "
        "AND NOT EXISTS ("
        "  SELECT 1 FROM analysis b LEFT JOIN fast_run fb ON fb.id = b.fast_run_id "
        "  WHERE b.cik = a.cik "
        "    AND UPPER(COALESCE(NULLIF(b.strategy_id, ''), fb.strategy_id, '')) = UPPER(COALESCE(NULLIF(a.strategy_id, ''), f.strategy_id, '')) "
        "    AND b.stage = 'done' "
        "    AND b.id > a.id "
        "    AND (b.mode = a.mode OR COALESCE(NULLIF(b.facts_as_of, ''), b.cutoff) > COALESCE(NULLIF(a.facts_as_of, ''), a.cutoff))"
        ") "
        "ORDER BY a.id DESC"
    ).fetchall()
    llm_on = llm.is_llm_enabled(conn)
    seen = set()
    out: List[Dict[str, Any]] = []
    for r in rows:
        key = (r["cik"], _norm_strategy(r["strategy_id"]))
        if key in seen:
            continue
        seen.add(key)
        d = dict(r)
        d["paused_needs_llm"] = bool(d["mode"] == "llm" and not llm_on)
        out.append(d)
    return out


def resolvable_without_llm_types() -> List[str]:
    from src.monitoring.config import load as monitoring_cfg
    return list(monitoring_cfg()["triggers"]["resolvable_without_llm"])


def pending_llm_triggers(
    conn: sqlite3.Connection,
    cik: str,
    strategy_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Open DEEP-review triggers for `(cik, strategy_id)` that require reading documents with an LLM
    (i.e. event types NOT in `triggers.resolvable_without_llm`)."""
    numeric = set(resolvable_without_llm_types())
    sid = _norm_strategy(strategy_id)
    try:
        if sid and sid != "UNASSIGNED":
            rows = conn.execute(
                "SELECT id, event_type, event_date, title, detail, url "
                "FROM monitoring_event "
                "WHERE cik = ? AND (UPPER(strategy_id) = ? OR strategy_id = '') "
                "AND recommends_deep = 1 AND status IN ('unread', 'read') "
                "ORDER BY event_date DESC, id DESC",
                (cik, sid),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, event_type, event_date, title, detail, url "
                "FROM monitoring_event "
                "WHERE cik = ? AND recommends_deep = 1 AND status IN ('unread', 'read') "
                "ORDER BY event_date DESC, id DESC",
                (cik,),
            ).fetchall()
    except sqlite3.OperationalError:
        return []
    return [dict(r) for r in rows if r["event_type"] not in numeric]
