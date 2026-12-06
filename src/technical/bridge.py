"""Bridges DEEP (`data/federales.db`) and `src/macro/` into the input contract for `src/technical/`.

Zero manual copy-paste: companies are resolved by CIK, scenarios and `deep check` reviews come
directly from SQLite, and market climate comes from `data/macro/<cutoff>.json` (or live/cached evaluation).
"""
from datetime import date, timedelta
import json
import sqlite3
from typing import Any, Dict, List, Optional

from src.macro import engine as macro_engine
from src.macro.fetch import load_all_series
from src.screening.config.settings import settings
from src.technical.config import load


def list_deep_targets(conn: sqlite3.Connection, cutoff: str,
                      only: Optional[List[str]] = None,
                      strategy: Optional[str] = None) -> List[Dict[str, Any]]:
    """Returns current finished DEEP analyses up to `cutoff` (one per `(cik, strategy_id)`),
    under the single prevalence rule, optionally filtered by ticker/CIK and/or strategy."""
    from src.deep.current import current_analyses
    return [dict(r) for r in current_analyses(conn, cutoff=cutoff, only=only, strategy=strategy)]


def load_deep_context(conn: sqlite3.Connection, analysis_id: int, cutoff: str,
                      cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Extracts valuation ranges, invalidation rules, upcoming dates and latest `deep check` review from SQLite."""
    c = cfg or load()
    vb = c["valuation_bridge"]

    a = conn.execute(
        "SELECT a.id, a.cik, c.ticker, c.name, a.cutoff, a.price, a.deep_config_version, "
        "a.mode, COALESCE(NULLIF(a.facts_as_of, ''), a.cutoff) AS facts_as_of, "
        "COALESCE(NULLIF(a.strategy_id, ''), f.strategy_id, '') AS strategy_id, f.strategy_version "
        "FROM analysis a "
        "JOIN company c ON c.cik = a.cik "
        "LEFT JOIN fast_run f ON f.id = a.fast_run_id "
        "WHERE a.id = ?",
        (analysis_id,),
    ).fetchone()
    if a is None:
        raise ValueError(f"Análisis DEEP {analysis_id} no encontrado")

    scens = {
        r["name"]: dict(r)
        for r in conn.execute("SELECT * FROM scenario WHERE analysis_id = ?", (analysis_id,)).fetchall()
    }
    res_row = conn.execute(
        "SELECT content FROM result WHERE analysis_id = ? AND name = 'numbers'",
        (analysis_id,),
    ).fetchone()
    numbers = json.loads(res_row["content"]) if res_row and res_row["content"] else {}
    comp = numbers.get("comparison") or {}
    weighted_val = comp.get("weighted_value")
    weighted_ret = numbers.get("weighted_return")

    bear = scens.get("bear") or {}
    base = scens.get("base") or {}
    bull = scens.get("bull") or {}

    base_low = base.get("value_low")
    base_mid = base.get("value_mid")
    base_high = base.get("value_high")
    bear_mid = bear.get("value_mid")

    # Option A (approved 2026-11-28):
    # maximum_acceptable_price = min(base.value_low, weighted_value)
    # attractive_price_range   = [bear.value_mid, min(max_price, weighted_value * 0.80)]
    candidates_max = [x for x in (base_low, weighted_val) if x is not None and x > 0]
    if not candidates_max:
        raise ValueError(f"El análisis DEEP de {a['ticker']} no tiene escenarios de valoración válidos")
    max_price = round(min(candidates_max), 2)

    mult = float(vb.get("attractive_high_weighted_multiplier", 0.80))
    att_hi_raw = (weighted_val * mult) if (weighted_val is not None and weighted_val > 0) else max_price
    att_hi = round(min(max_price, att_hi_raw), 2)
    att_lo = round(bear_mid, 2) if (bear_mid is not None and bear_mid > 0) else round(att_hi * 0.75, 2)
    if att_lo > att_hi:
        att_lo = att_hi

    fair_lo = round(base_low, 2) if base_low is not None else max_price
    fair_hi = round(base_high, 2) if base_high is not None else round(base_mid or max_price, 2)

    # Adjust DEEP per-share figures for any corporate splits occurring after DEEP cutoff
    from src.portfolio.market import split_factor_between
    from src.portfolio.store import splits_for_cik

    post_split = 1.0
    try:
        post_split = split_factor_between(splits_for_cik(conn, a["cik"]), str(a["cutoff"]), cutoff)
    except sqlite3.OperationalError:
        pass

    def _adj(v: Optional[float]) -> Optional[float]:
        return round(float(v) / post_split, 2) if v is not None else None

    if post_split != 1.0:
        bear_mid = _adj(bear_mid)
        base_low = _adj(base_low)
        base_mid = _adj(base_mid)
        base_high = _adj(base_high)
        weighted_val = _adj(weighted_val)
        max_price = _adj(max_price)
        att_lo = _adj(att_lo)
        att_hi = _adj(att_hi)
        fair_lo = _adj(fair_lo)
        fair_hi = _adj(fair_hi)

    # Latest `deep check` review up to cutoff
    rev_row = conn.execute(
        "SELECT * FROM review WHERE analysis_id = ? AND cutoff <= ? ORDER BY cutoff DESC, id DESC LIMIT 1",
        (analysis_id, cutoff),
    ).fetchone()

    # Active unresolved triggers recommending "Revisar DEEP" (Phase 4 monitoring_event)
    pending_triggers: List[str] = []
    try:
        tr_rows = conn.execute(
            "SELECT title FROM monitoring_event "
            "WHERE cik = ? AND (strategy_id = ? OR strategy_id = '') "
            "AND recommends_deep = 1 AND status IN ('unread', 'read') "
            "ORDER BY event_date DESC, id DESC",
            (a["cik"], a["strategy_id"] or ""),
        ).fetchall()
        pending_triggers = [str(r["title"]) for r in tr_rows if r["title"]]
    except sqlite3.OperationalError:
        pending_triggers = []

    # Invalidation rules and confirmation milestones + latest status
    rule_rows = conn.execute(
        "SELECT r.id, r.kind, r.metric, r.operator, r.threshold, r.description, r.deadline, "
        "(SELECT rc.status FROM rule_check rc WHERE rc.rule_id = r.id AND rc.cutoff <= ? "
        " ORDER BY rc.cutoff DESC, rc.checked_at DESC LIMIT 1) AS status "
        "FROM rule r WHERE r.analysis_id = ? ORDER BY r.kind, r.id",
        (cutoff, analysis_id),
    ).fetchall()
    invalidation_rules = [dict(r) for r in rule_rows if r["kind"] == "invalidation"]
    milestones = [dict(r) for r in rule_rows if r["kind"] == "confirm"]

    triggered_inv = sum(1 for r in invalidation_rules if r.get("status") == "TRIGGERED")
    met_milestones = sum(1 for r in milestones if r.get("status") in ("MET", "CONFIRMED", "OK"))

    if rev_row is not None:
        thesis_state = rev_row["thesis_state"] or "intacta"
        alert_level = int(rev_row["alert_level"] or 0)
        alert_label = rev_row["alert_label"] or "Tesis intacta"
        alert_cause = rev_row["alert_cause"] or ""
        review_cutoff = rev_row["cutoff"]
        path_closest = rev_row["path_closest"]
    else:
        thesis_state = "debilitada" if triggered_inv > 0 else "intacta"
        alert_level = 2 if triggered_inv > 0 else 0
        alert_label = "Regla de invalidación activada" if triggered_inv > 0 else "Tesis intacta (sin revisión posterior)"
        alert_cause = "invalidation_rule" if triggered_inv > 0 else "initial_deep"
        review_cutoff = a["cutoff"]
        path_closest = None

    # Upcoming dates extracted by DEEP from SEC filings (`datum` kind='date') + Phase 4 `calendar_event`
    upcoming_events: List[Dict[str, Any]] = []
    seen_ev_keys = set()
    cut_d = date.fromisoformat(cutoff)
    horizon_d = cut_d + timedelta(days=int(c["planning"]["event_pause_sessions"]) * 3 + 7)
    dat_rows = conn.execute(
        "SELECT x.fields, x.quote, d.form, d.filed_at FROM datum x JOIN document d ON d.id = x.document_id "
        "WHERE d.cik = ? AND x.kind = 'date' AND x.verified = 1 AND d.filed_at <= ?",
        (a["cik"], cutoff),
    ).fetchall()
    for dr in dat_rows:
        try:
            fields = json.loads(dr["fields"]) if isinstance(dr["fields"], str) else (dr["fields"] or {})
            ev_dt_s = str(fields.get("date") or "")[:10]
            if len(ev_dt_s) == 10:
                ev_d = date.fromisoformat(ev_dt_s)
                if cut_d <= ev_d <= horizon_d:
                    desc = str(fields.get("event") or fields.get("description") or dr["quote"][:120])
                    key = (ev_dt_s, desc[:40].lower())
                    if key not in seen_ev_keys:
                        seen_ev_keys.add(key)
                        upcoming_events.append({
                            "date": ev_dt_s,
                            "days_away": (ev_d - cut_d).days,
                            "description": desc,
                            "source": f"{dr['form']} {dr['filed_at']}",
                        })
        except Exception:
            continue
    try:
        cal_rows = conn.execute(
            "SELECT event_date, event_type, title, source FROM calendar_event "
            "WHERE cik = ? AND event_type = 'earnings' AND event_date >= ? AND event_date <= ? "
            "ORDER BY event_date ASC",
            (a["cik"], cutoff, horizon_d.isoformat()),
        ).fetchall()
        for cr in cal_rows:
            ev_dt_s = str(cr["event_date"])[:10]
            desc = str(cr["title"] or cr["event_type"])
            key = (ev_dt_s, desc[:40].lower())
            if key not in seen_ev_keys:
                seen_ev_keys.add(key)
                ev_d = date.fromisoformat(ev_dt_s)
                upcoming_events.append({
                    "date": ev_dt_s,
                    "days_away": (ev_d - cut_d).days,
                    "description": desc,
                    "source": f"calendario ({cr['source']})",
                })
    except sqlite3.OperationalError:
        pass
    upcoming_events.sort(key=lambda x: x["date"])

    from src.deep.current import pending_llm_triggers
    needs_llm_rev = bool(pending_llm_triggers(conn, a["cik"], a["strategy_id"] or ""))

    return {
        "analysis_id": int(a["id"]),
        "analysis_mode": a["mode"] or "llm",
        "facts_as_of": a["facts_as_of"],
        "cik": a["cik"],
        "ticker": a["ticker"],
        "company_name": a["name"],
        "strategy_id": a["strategy_id"],
        "strategy_version": a["strategy_version"],
        "deep_cutoff": a["cutoff"],
        "deep_price_at_analysis": _adj(a["price"]) if a["price"] is not None else None,
        "valuation": {
            "bear_mid": round(bear_mid, 2) if bear_mid is not None else None,
            "base_low": round(base_low, 2) if base_low is not None else None,
            "base_mid": round(base_mid, 2) if base_mid is not None else None,
            "base_high": round(base_high, 2) if base_high is not None else None,
            "bull_mid": _adj(bull["value_mid"]) if bull.get("value_mid") is not None else None,
            "weighted_value": round(weighted_val, 2) if weighted_val is not None else None,
            "weighted_return": round(weighted_ret, 4) if weighted_ret is not None else None,
            "current_fair_value_range": {"low": fair_lo, "high": fair_hi},
            "attractive_price_range": {"low": att_lo, "high": att_hi},
            "maximum_acceptable_price": max_price,
        },
        "review": {
            "thesis_state": thesis_state,
            "alert_level": alert_level,
            "alert_label": alert_label,
            "alert_cause": alert_cause,
            "review_cutoff": review_cutoff,
            "path_closest": path_closest,
            "triggered_invalidations": triggered_inv,
            "milestones_total": len(milestones),
            "milestones_met": met_milestones,
            "pending_deep_review": bool(pending_triggers),
            "pending_review_triggers": pending_triggers,
            "needs_llm_review": needs_llm_rev,
        },
        "invalidation_conditions": invalidation_rules,
        "upcoming_events": upcoming_events,
    }


def load_macro_contract(cutoff: str, online: bool = False, conn: Optional[sqlite3.Connection] = None) -> Dict[str, Any]:
    """Loads `technical_contract` from SQLite `macro_snapshot` (or evaluates from cached/online macro series)."""
    own_conn = False
    if conn is None:
        from src.db import connect, db_path
        if db_path().is_file():
            conn = connect()
            own_conn = True
    try:
        if conn is not None:
            row = conn.execute(
                "SELECT cutoff, payload_json, technical_contract_json FROM macro_snapshot "
                "WHERE cutoff <= ? ORDER BY cutoff DESC LIMIT 1",
                (cutoff,),
            ).fetchone()
            if row is not None:
                tc = json.loads(row["technical_contract_json"] or "{}")
                snap = json.loads(row["payload_json"] or "{}")
                if tc:
                    return {
                        **tc,
                        "source": f"sqlite:macro_snapshot:{row['cutoff']}",
                        "deep_context_line": snap.get("deep_context_line", ""),
                    }
    except Exception:
        pass
    finally:
        if own_conn and conn is not None:
            conn.close()

    # Fallback: evaluate deterministically from cached/online macro series
    series = load_all_series(cutoff, online=online)
    snap = macro_engine.evaluate(series, cutoff, internal={})
    return {
        **snap["technical_contract"],
        "source": "evaluated_on_the_fly",
        "deep_context_line": snap.get("deep_context_line", ""),
    }
