"""DEEP without an LLM: the basic sheet computed in Python and how screens read it."""
import json

import pytest

from src import db, user_settings
from src.deep import llm, run as deep_run, valuation as V
from src.deep.signals import Signal
from src.portfolio import metrics

PROFILE = {
    "checklist": {
        "tests": {
            "slowing": {"signal": "revenue_yoy_acceleration", "label": "Las ventas se frenan", "severity": "critical",
                        "red_below": -0.05, "amber_below": -0.02},
            "dilution": {"signal": "share_count_change", "label": "Dilución", "severity": "warning",
                         "red_above": 0.05, "amber_above": 0.02},
            "debt": {"signal": "net_debt_to_ebitda", "label": "Deuda alta", "red_above": 4.0, "amber_above": 3.0},
        },
        "risk_levels": [{"label": "bajo", "max_reds": 0}, {"label": "medio", "max_reds": 1}, {"label": "alto", "max_reds": None}],
    },
    "strengths": [
        {"id": "cash", "label": "Caja neta", "conditions": [{"signal": "net_debt_to_ebitda", "max": 0.0}]},
        {"id": "growth", "label": "Crece", "conditions": [{"signal": "revenue_ttm_yoy", "min": 0.05}]},
    ],
}


def test_basic_sheet_has_dangers_strengths_value_and_reverse_dcf():
    sigs = [
        Signal("revenue_yoy_acceleration", -0.08, "2026-09-30", "freno"),
        Signal("share_count_change", 0.03, "2026-09-30", "más acciones"),
        Signal("no_growth_value_per_share", 120.0, "2026-09-30", ""),
        Signal("reverse_dcf_growth", 0.04, "2026-11-22", "crecimiento que descuenta el precio"),
        Signal("revenue_ttm_yoy", 0.06, "2026-09-30", ""),
    ]
    b = V.Base(revenue=1e9, margin=0.2, net_debt=0.0, shares=1e7, price=100.0, as_of="2026-09-30")
    sheet = deep_run.basic_sheet(sigs, PROFILE, b)
    assert sheet["reds"] == 1 and sheet["risk_level"] == "medio"
    assert [d["label"] for d in sheet["dangers"]] == ["Las ventas se frenan", "Dilución"]   # red first
    assert sheet["tests_missing"] == 1                                                    # no debt figure
    assert sheet["strengths_met"] == 1 and sheet["strengths"][1]["met"] is True
    assert sheet["no_growth_margin_of_safety"] == pytest.approx(0.20)
    assert sheet["reverse_dcf_growth"] == 0.04
    json.dumps(sheet)                                                                     # stored as JSON


def test_llm_is_never_asked_in_no_llm_mode(tmp_path, monkeypatch):
    path = tmp_path / "federales.db"
    monkeypatch.setattr(user_settings, "db_path", lambda: path)
    conn = db.connect(path)
    user_settings.save(conn, {"deep_llm_mode": "none"})
    assert llm.backend() == "none"
    with pytest.raises(llm.Unavailable):
        llm.ask(conn, "thesis", "system", "user")
    conn.close()


def test_screens_read_the_basic_sheet_until_a_full_analysis_exists(tmp_path):
    conn = db.connect(tmp_path / "f.db")
    conn.execute("INSERT INTO company (cik, ticker, name) VALUES ('0000000001', 'T1', 'Test 1')")
    db.upsert(conn, "fast_run", {"run_dir": str(tmp_path), "strategy_id": "VALUE_INVESTING", "strategy_version": "1",
                                 "data_cutoff": "2026-11-22", "code_commit": "x", "companyfacts_modified": "",
                                 "imported_at": "2026-11-27"}, ["run_dir"])
    rid = conn.execute("SELECT id FROM fast_run").fetchone()["id"]
    conn.execute("INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, facts_as_of, stage, mode, deep_config_version, "
                 "inputs_key, code_commit, created_at, updated_at) VALUES ('0000000001', ?, 'VALUE_INVESTING', '2026-11-22', "
                 "'2026-09-30', 'done', 'mechanical', '3', 'k1', 'x', 'n', 'n')", (rid,))
    aid = conn.execute("SELECT id FROM analysis").fetchone()["id"]
    db.upsert(conn, "result", {"analysis_id": aid, "name": "basic", "content": json.dumps({"risk_level": "bajo", "reds": 0})},
              ["analysis_id", "name"])
    conn.commit()
    snap = metrics.deep_snapshot_for_pair(conn, "0000000001", "VALUE_INVESTING", 50.0, "2026-12-01")
    assert snap["has_deep"] is False and snap["max_acceptable_price"] is None
    assert snap["analysis_mode"] == "mechanical" and snap["low_reliability"] is True
    assert snap["basic"]["risk_level"] == "bajo" and snap["basic"]["analysis_id"] == aid
    # An LLM analysis on the same financial results replaces the mechanical sheet as current
    conn.execute("INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, facts_as_of, stage, mode, deep_config_version, "
                 "inputs_key, code_commit, created_at, updated_at) VALUES ('0000000001', ?, 'VALUE_INVESTING', '2026-11-22', "
                 "'2026-09-30', 'done', 'llm', '3', 'k2', 'x', 'n', 'n')", (rid,))
    assert metrics.latest_basic_sheet(conn, "0000000001", "VALUE_INVESTING") is None
    conn.close()


def test_mechanical_differences_between_two_basic_sheets():
    prev = {"risk_level": "bajo", "dangers": [{"test": "a", "label": "Deuda alta", "color": "amber"}],
            "strengths": [{"id": "cash", "label": "Caja neta", "met": True}],
            "no_growth_value_per_share": 100.0, "reverse_dcf_growth": 0.05}
    new = {"risk_level": "medio", "dangers": [{"test": "b", "label": "Dilución", "color": "red"}],
           "strengths": [{"id": "cash", "label": "Caja neta", "met": False}],
           "no_growth_value_per_share": 90.0, "reverse_dcf_growth": 0.05}
    ch = deep_run.basic_changes(prev, new, "2026-08-01")
    assert ch["since"] == "2026-08-01"
    text = " ".join(ch["lines"])
    assert "bajo → medio" in text and "Nuevo peligro (rojo): Dilución" in text
    assert "Desaparece el peligro: Deuda alta" in text and "Pierde la fortaleza: Caja neta" in text
    assert "Valor sin crecimiento" in text and "descuenta" not in text      # unchanged reverse DCF not listed


def test_review_without_llm_closes_only_numeric_alerts(tmp_path):
    from src.monitoring.triggers import record_event, resolve_triggers_for_analysis
    conn = db.connect(tmp_path / "t.db")
    for key, etype in (("k1", "new_10k"), ("k2", "sec_8k_critical")):
        record_event(conn, {"cik": "1", "ticker": "X", "event_type": etype, "severity": "trigger", "source": "sec",
                            "event_date": "2026-11-01", "dedup_key": key, "title": "t", "recommends_deep": True})
    db.upsert(conn, "fast_run", {"run_dir": "r", "strategy_id": "VALUE_INVESTING", "strategy_version": "1",
                                 "data_cutoff": "2026-11-22", "code_commit": "x", "companyfacts_modified": "",
                                 "imported_at": "n"}, ["run_dir"])
    conn.execute("INSERT INTO analysis (cik, fast_run_id, strategy_id, cutoff, stage, mode, deep_config_version, inputs_key, code_commit, "
                 "created_at, updated_at) VALUES ('1', 1, 'VALUE_INVESTING', '2026-12-01', 'done', 'mechanical', '3', 'k', 'x', 'n', 'n')")
    aid = conn.execute("SELECT id FROM analysis").fetchone()["id"]
    n = resolve_triggers_for_analysis(conn, "1", "VALUE_INVESTING", aid, "2026-12-01", deep_run._numeric_triggers())
    assert n == 1
    left = [r["event_type"] for r in conn.execute("SELECT event_type FROM monitoring_event WHERE status='unread'")]
    assert left == ["sec_8k_critical"]
    conn.close()
