"""Schema migrations: a new database and one created before migrations reach the same schema, and no
data is lost on the way."""
import sqlite3

from src import db


def _tables(conn):
    return {r[0]: r[1] for r in conn.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")}


def test_new_and_old_databases_reach_the_same_schema(tmp_path):
    new = db.connect(tmp_path / "new.db")
    assert new.execute("PRAGMA user_version").fetchone()[0] == len(db.MIGRATIONS)

    old = sqlite3.connect(tmp_path / "old.db")            # the schema of the first DEEP version, without a version
    old.executescript(db.SCHEMA)
    old.execute("INSERT INTO analysis (id, cik, fast_run_id, cutoff, stage) VALUES (1, '0000000001', 1, '2026-11-22', 'done')")
    old.execute("INSERT INTO invalidation (id, analysis_id, cik, metric, operator, threshold, periods, description, created_at, "
                "status, last_checked, last_values) VALUES (7, 1, '0000000001', 'revenue_yoy', '<', 0.03, 2, 'd', '2026-11-22', "
                "'OK', '2026-11-23T10:00:00', '[]')")
    old.execute("INSERT INTO llm_call (key, stage, response) VALUES ('k', 'reading:x', '{}')")
    old.commit()
    old.close()
    migrated = db.connect(tmp_path / "old.db")
    assert migrated.execute("PRAGMA user_version").fetchone()[0] == len(db.MIGRATIONS)
    assert set(_tables(migrated)) == set(_tables(new))
    rule = migrated.execute("SELECT * FROM rule").fetchone()
    assert (rule["id"], rule["kind"], rule["metric"]) == (7, "invalidation", "revenue_yoy")
    assert migrated.execute("SELECT status FROM rule_check WHERE rule_id=7").fetchone()[0] == "OK"
    assert migrated.execute("SELECT COUNT(*) FROM llm_call").fetchone()[0] == 1
    assert migrated.execute("SELECT stage FROM analysis WHERE id=1").fetchone()[0] == "done"
    db.connect(tmp_path / "old.db")                       # connecting again applies nothing
    assert migrated.execute("SELECT COUNT(*) FROM rule").fetchone()[0] == 1


def test_two_analyses_of_the_same_company_and_run_with_different_inputs(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    for key in ("aaa", "bbb"):
        conn.execute("INSERT INTO analysis (cik, fast_run_id, cutoff, stage, inputs_key) VALUES ('1', 1, '2026-11-22', 'done', ?)", (key,))
    assert conn.execute("SELECT COUNT(*) FROM analysis").fetchone()[0] == 2
