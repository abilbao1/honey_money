"""Analyses in progress, for the «Continuar DEEP» button."""
from src import db
from src.deep.run import in_progress


def _run(conn, run_dir, sid):
    db.upsert(conn, "fast_run", {"run_dir": run_dir, "strategy_id": sid, "strategy_version": "1", "data_cutoff": "2026-11-22",
                                 "code_commit": "x", "companyfacts_modified": "", "imported_at": "n"}, ["run_dir"])
    return conn.execute("SELECT id FROM fast_run WHERE run_dir=?", (run_dir,)).fetchone()["id"]


def _analysis(conn, cik, rid, stage, key):
    conn.execute("INSERT OR IGNORE INTO company (cik, ticker, name) VALUES (?, ?, ?)", (cik, cik, cik))
    conn.execute("INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, stage, deep_config_version, inputs_key, code_commit, "
                 "created_at, updated_at) VALUES (?, ?, 'VALUE_INVESTING', '2026-11-22', ?, '3', ?, 'x', 'n', 'n')", (cik, rid, stage, key))


def test_in_progress_skips_obsolete_and_control_runs(tmp_path):
    conn = db.connect(tmp_path / "f.db")
    value = _run(conn, "runs/2026-11-22_value-investing", "VALUE_INVESTING")
    control = _run(conn, "runs/control_2022-11-30_mid-large", "MID_LARGE_COMPOUNDER")
    _analysis(conn, "A", value, "thesis", "k1")       # waiting for the LLM
    _analysis(conn, "B", value, "reading", "k2")      # obsolete: a later analysis of B finished
    _analysis(conn, "B", value, "done", "k3")
    _analysis(conn, "C", control, "collect", "k4")    # study control run
    assert [a["cik"] for a in in_progress(conn)] == ["A"]
    conn.close()


def test_relaunch_requests_a_fresh_answer_after_validation_fails(tmp_path, monkeypatch):
    from src.deep import argue, llm

    monkeypatch.setattr(llm, "queue_dir", lambda: tmp_path / "queue")
    stage = "antithesis:EXAMPLE"
    prompt = "Explica la antítesis."
    check = lambda answer: [] if answer.get("valid") else ["Falta la evidencia"]
    with db.connect(tmp_path / "f.db") as conn:
        for _ in range(2):
            key, answer, errors = argue.ask_valid(conn, stage, prompt, check)
            assert answer is None and not errors
            (llm.queue_dir() / f"{key}.response.json").write_text("{}", encoding="utf-8")
        retry_key, _, errors = argue.ask_valid(conn, stage, prompt, check)
        assert errors == ["Falta la evidencia"]

        key, answer, errors = argue.ask_valid(conn, stage, prompt, check)
        assert key == retry_key and answer is None and not errors
        assert (llm.queue_dir() / f"{key}.request.json").is_file()
        (llm.queue_dir() / f"{key}.response.json").write_text('{"valid": true}', encoding="utf-8")
        _, answer, errors = argue.ask_valid(conn, stage, prompt, check)
        assert answer == {"valid": True} and not errors
