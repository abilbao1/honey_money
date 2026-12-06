"""Contract tests for SCHEMA_13 hard constraints, company_strategy_state and retention cleanup."""
import sqlite3

import pytest

from src.db import connect
from src import state


def _seed_fast_and_company(conn, cik="0000123456", ticker="ACME", strategy_id="VALUE_INVESTING",
                           cutoff="2026-12-01", strat_ver="2.2.0", gate="auto"):
    state.ensure_company(conn, cik, ticker, f"{ticker} Corp", "3571", "Software")
    cur = conn.execute(
        "INSERT INTO fast_run (run_dir, run_name, strategy_id, strategy_key, strategy_version, data_cutoff, is_latest, is_control) "
        "VALUES (?, ?, ?, 'value-investing', ?, ?, 1, 0)",
        (f"/tmp/{cutoff}_{strategy_id}_{cik}", f"{cutoff}_{strategy_id}", strategy_id, strat_ver, cutoff),
    )
    run_id = cur.lastrowid
    conn.execute(
        "INSERT INTO fast_company_result (fast_run_id, cik, ticker, name, rank, passed_filter, gate, selected, quality, valuation, vprof, combined) "
        "VALUES (?, ?, ?, ?, 1, 1, ?, ?, 85.0, 90.0, 88.0, 88.0)",
        (run_id, cik, ticker, f"{ticker} Corp", gate, 1 if gate == "auto" else 0),
    )
    conn.commit()
    return run_id


def test_foreign_keys_enabled_and_closed_check_constraints(tmp_path):
    conn = connect(tmp_path / "t.db")
    try:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1

        # Foreign key rejection: analysis with non-existent CIK
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, stage, mode) "
                "VALUES ('9999999999', 999, 'VALUE_INVESTING', '2026-12-01', 'done', 'llm')"
            )

        run_id = _seed_fast_and_company(conn)

        # Invalid stage rejected by CHECK
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, stage, mode) "
                "VALUES ('0000123456', ?, 'VALUE_INVESTING', '2026-12-01', 'invented_stage', 'llm')",
                (run_id,),
            )

        # Empty or EXTERNAL strategy_id rejected by CHECK on analysis
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, stage, mode) "
                "VALUES ('0000123456', ?, 'EXTERNAL', '2026-12-01', 'done', 'llm')",
                (run_id,),
            )

        # Invalid portfolio status rejected by CHECK
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO portfolio_position (cik, ticker, strategy_id, status, opened_at) "
                "VALUES ('0000123456', 'ACME', 'EXTERNAL', 'pending', '2026-12-01')"
            )
    finally:
        conn.close()


def test_one_open_portfolio_position_per_cik(tmp_path):
    conn = connect(tmp_path / "t.db")
    try:
        state.ensure_company(conn, "0000123456", "ACME", "ACME Corp", is_external=True)
        conn.execute(
            "INSERT INTO portfolio_position (cik, ticker, strategy_id, status, opened_at) "
            "VALUES ('0000123456', 'ACME', 'EXTERNAL', 'open', '2026-12-01')"
        )
        conn.commit()

        # Second open position for the same CIK must be rejected by SQLite
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO portfolio_position (cik, ticker, strategy_id, status, opened_at) "
                "VALUES ('0000123456', 'ACME', 'VALUE_INVESTING', 'open', '2026-12-02')"
            )

        # Closed positions can coexist with an open one
        conn.execute(
            "INSERT INTO portfolio_position (cik, ticker, strategy_id, status, opened_at, closed_at) "
            "VALUES ('0000123456', 'ACME', 'EXTERNAL', 'closed', '2025-01-01', '2025-06-01')"
        )
        conn.commit()
    finally:
        conn.close()


def test_stage_order_enforced_by_database(tmp_path):
    conn = connect(tmp_path / "t.db")
    try:
        # 1. Blocked in FAST -> cannot insert DEEP analysis
        blocked_run = _seed_fast_and_company(conn, cik="0000111111", ticker="BLK", gate="blocked")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, stage, mode, inputs_key) "
                "VALUES ('0000111111', ?, 'VALUE_INVESTING', '2026-12-01', 'collect', 'llm', 'k1')",
                (blocked_run,),
            )

        # 2. Eligible in FAST -> can start DEEP, but while unfinished cannot create Technical or active Watchlist
        ok_run = _seed_fast_and_company(conn, cik="0000222222", ticker="GOOD", gate="auto")
        cur = conn.execute(
            "INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, facts_as_of, stage, mode, inputs_key) "
            "VALUES ('0000222222', ?, 'VALUE_INVESTING', '2026-12-01', '2026-09-30', 'reading', 'llm', 'k1')",
            (ok_run,),
        )
        aid = cur.lastrowid
        conn.commit()

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO technical_plan (cik, strategy_id, ticker, analysis_id, cutoff, plan_status) "
                "VALUES ('0000222222', 'VALUE_INVESTING', 'GOOD', ?, '2026-12-01', 'ENTER_INITIAL')",
                (aid,),
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO watchlist_item (cik, ticker, strategy_id, status, added_at) "
                "VALUES ('0000222222', 'GOOD', 'VALUE_INVESTING', 'active', '2026-12-01')"
            )

        # 3. Once DEEP finishes, both Watchlist and Technical are allowed for that exact (cik, strategy_id)
        conn.execute("UPDATE analysis SET stage = 'done' WHERE id = ?", (aid,))
        conn.commit()

        # Wrong strategy still rejected
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO watchlist_item (cik, ticker, strategy_id, status, added_at) "
                "VALUES ('0000222222', 'GOOD', 'MID_LARGE_COMPOUNDER', 'active', '2026-12-01')"
            )

        conn.execute(
            "INSERT INTO watchlist_item (cik, ticker, strategy_id, status, added_at) "
            "VALUES ('0000222222', 'GOOD', 'VALUE_INVESTING', 'active', '2026-12-01')"
        )
        conn.execute(
            "INSERT INTO technical_plan (cik, strategy_id, ticker, analysis_id, cutoff, plan_status) "
            "VALUES ('0000222222', 'VALUE_INVESTING', 'GOOD', ?, '2026-12-01', 'ENTER_INITIAL')",
            (aid,),
        )
        conn.commit()
    finally:
        conn.close()


def test_background_task_lock_prevents_concurrent_same_pair(tmp_path):
    conn = connect(tmp_path / "t.db")
    try:
        state.ensure_company(conn, "0000123456", "ACME", "ACME Corp")
        conn.execute(
            "INSERT INTO background_task (id, action, scope_key, cik, strategy_id, ticker, label, status, started_at) "
            "VALUES ('t1', 'deep_single', 'pair:0000123456:VALUE_INVESTING', '0000123456', 'VALUE_INVESTING', 'ACME', 'DEEP ACME', 'running', '2026-12-06T10:00:00')"
        )
        conn.commit()

        # Second running task on the exact same scope_key is rejected by SQLite
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO background_task (id, action, scope_key, cik, strategy_id, ticker, label, status, started_at) "
                "VALUES ('t2', 'technical', 'pair:0000123456:VALUE_INVESTING', '0000123456', 'VALUE_INVESTING', 'ACME', 'Tech ACME', 'running', '2026-12-06T10:01:00')"
            )

        # Once finished, a new task on the same scope_key is accepted
        conn.execute("UPDATE background_task SET status = 'done', finished_at = '2026-12-06T10:05:00' WHERE id = 't1'")
        conn.execute(
            "INSERT INTO background_task (id, action, scope_key, cik, strategy_id, ticker, label, status, started_at) "
            "VALUES ('t2', 'technical', 'pair:0000123456:VALUE_INVESTING', '0000123456', 'VALUE_INVESTING', 'ACME', 'Tech ACME', 'running', '2026-12-06T10:06:00')"
        )
        conn.commit()
    finally:
        conn.close()


def test_unfinished_deep_never_advances_stage_and_version_bump_rule(tmp_path):
    conn = connect(tmp_path / "t.db")
    try:
        assert state.version_outdated("4.2.0", "4.2.1") is False  # patch does not expire
        assert state.version_outdated("4.2.0", "4.3.0") is True   # minor expires
        assert state.version_outdated("3.9.9", "4.0.0") is True   # major expires

        run_id = _seed_fast_and_company(conn, cik="0000333333", ticker="STEP", cutoff="2026-12-01")
        st0 = state.sync_pair_state(conn, "0000333333", "VALUE_INVESTING", as_of="2026-12-06", commit=True)
        assert st0["stage"] == "fast_candidate"
        assert st0["is_investable"] == 0
        assert st0["needs_deep_review"] == 0

        # Start DEEP -> stage becomes deep_in_progress, NOT deep_done
        cur = conn.execute(
            "INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, facts_as_of, stage, mode, deep_config_version, inputs_key) "
            "VALUES ('0000333333', ?, 'VALUE_INVESTING', '2026-12-01', '2026-09-30', 'reading', 'llm', '3.6.0', 'k1')",
            (run_id,),
        )
        aid = cur.lastrowid
        st1 = state.sync_pair_state(conn, "0000333333", "VALUE_INVESTING", as_of="2026-12-06", commit=True)
        assert st1["stage"] == "deep_in_progress"
        assert st1["current_analysis_id"] is None
        assert st1["in_progress_analysis_id"] == aid

        # Finish DEEP -> deep_done, can add to Watchlist or run Technical, NOT investable yet
        conn.execute("UPDATE analysis SET stage = 'done' WHERE id = ?", (aid,))
        st2 = state.sync_pair_state(conn, "0000333333", "VALUE_INVESTING", as_of="2026-12-06", commit=True)
        assert st2["stage"] == "deep_done"
        assert st2["is_investable"] == 0
        assert st2["can_rerun_deep"] == 0  # cannot rerun freely!
        enriched2 = state.get_pair_state(conn, "0000333333", "VALUE_INVESTING", as_of="2026-12-06")
        assert enriched2["allowed_action"] == "run_technical"
        assert enriched2["can_add_watchlist"] is True

        # Add Technical -> technical_done & is_investable = 1
        conn.execute(
            "INSERT INTO technical_plan (cik, strategy_id, ticker, analysis_id, cutoff, config_version, plan_status) "
            "VALUES ('0000333333', 'VALUE_INVESTING', 'STEP', ?, '2026-12-05', '1.0.0', 'ENTER_INITIAL')",
            (aid,),
        )
        st3 = state.sync_pair_state(conn, "0000333333", "VALUE_INVESTING", as_of="2026-12-06", commit=True)
        assert st3["stage"] == "technical_done"
        assert st3["is_investable"] == 1
        enriched3 = state.get_pair_state(conn, "0000333333", "VALUE_INVESTING", as_of="2026-12-06")
        assert enriched3["allowed_action"] == "investable"

        # Starting a new unfinished DEEP does NOT downgrade technical_done
        conn.execute(
            "INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, facts_as_of, stage, mode, deep_config_version, inputs_key) "
            "VALUES ('0000333333', ?, 'VALUE_INVESTING', '2026-12-06', '2026-09-30', 'collect', 'llm', '3.6.0', 'k2')",
            (run_id,),
        )
        st4 = state.sync_pair_state(conn, "0000333333", "VALUE_INVESTING", as_of="2026-12-06", commit=True)
        assert st4["stage"] == "technical_done"
        assert st4["current_analysis_id"] == aid
        assert st4["in_progress_analysis_id"] is not None
    finally:
        conn.close()


def test_retention_cleanup_preserves_tracked_and_llm_cache(tmp_path):
    conn = connect(tmp_path / "t.db")
    try:
        # Tracked company (Watchlist) + untracked old candidate (> 14d)
        r_keep = _seed_fast_and_company(conn, cik="0000444444", ticker="KEEP", cutoff="2026-10-01")
        r_drop = _seed_fast_and_company(conn, cik="0000555555", ticker="DROP", cutoff="2026-10-01")
        a_keep = conn.execute(
            "INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, facts_as_of, stage, mode, inputs_key) "
            "VALUES ('0000444444', ?, 'VALUE_INVESTING', '2026-10-01', '2026-09-30', 'done', 'llm', 'k1')",
            (r_keep,),
        ).lastrowid
        a_drop = conn.execute(
            "INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, facts_as_of, stage, mode, inputs_key) "
            "VALUES ('0000555555', ?, 'VALUE_INVESTING', '2026-10-01', '2026-09-30', 'done', 'llm', 'k2')",
            (r_drop,),
        ).lastrowid
        conn.execute(
            "INSERT INTO watchlist_item (cik, ticker, strategy_id, status, added_at) "
            "VALUES ('0000444444', 'KEEP', 'VALUE_INVESTING', 'active', '2026-10-02')"
        )
        conn.execute(
            "INSERT INTO llm_call (key, stage, backend, model, response) VALUES ('cache1', 'thesis', 'skill', 'm', '{}')"
        )
        conn.commit()

        res = state.cleanup_retention(conn, as_of="2026-12-06")
        assert a_drop in res["pruned_analyses"]
        assert a_keep not in res["pruned_analyses"]
        assert conn.execute("SELECT 1 FROM analysis WHERE id = ?", (a_keep,)).fetchone() is not None
        assert conn.execute("SELECT 1 FROM analysis WHERE id = ?", (a_drop,)).fetchone() is None
        assert conn.execute("SELECT 1 FROM llm_call WHERE key = 'cache1'").fetchone() is not None
    finally:
        conn.close()
