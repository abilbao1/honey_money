"""The DEEP reader returns FAST results exactly as FAST wrote them; a strategy defined only by a file in a
temporary folder runs end to end without touching the code."""
import copy
import json

import pytest

from src import pipeline
from src.deep.fast_reader import read_fast_run
from src.scoring.inputs import compute_all, specs
from src.strategy import load
from tests.scoring.test_engine import Stub, universe_of


def _third_strategy(tmp_path):
    s = copy.deepcopy(load("mid-large"))
    s["strategy_id"], s["strategy_version"] = "TEST_THIRD", "0.1.0"
    s["selection"]["max_auto_companies"], s["selection"]["min_quality"] = 5, 40
    s["selection"]["auto_threshold"], s["selection"]["manual_threshold"] = 50, 40
    s["quality"]["pillars"].pop(list(s["quality"]["pillars"])[-1])   # any pillar: a variant defined only by its file
    path = tmp_path / "third.json"
    path.write_text(json.dumps(s), encoding="utf-8")
    return path, s


@pytest.fixture()
def run_dir(tmp_path, monkeypatch):
    from src import db
    monkeypatch.setattr(db, "db_path", lambda: tmp_path / "federales.db")   # scoring saves the cut: never in data/
    path, strat = _third_strategy(tmp_path)
    rows = universe_of(strat, n=120)
    sp, rec = specs(strat), strat["quality"]["recency"]
    uni = [{"ticker": r["ticker"], "cik": r["cik"], "name": r["name"], "sic": r["sic"], "passed": i % 3 == 0,
            "classification": {"industry": r["industry"], "profile": "DEFAULT", "business_model": "ASSET_LIGHT"},
            "inputs": compute_all(Stub(r["vals"]), sp, rec)} for i, r in enumerate(rows)]
    d = tmp_path / "2026-10-08_third"
    d.mkdir()
    (d / "run.json").write_text(json.dumps({"strategy": str(path), "data_cutoff": "2026-10-08"}), encoding="utf-8")
    (d / "universe.json").write_text(json.dumps({"companies": uni}), encoding="utf-8")
    (d / "distress.json").write_text(json.dumps({"companies": [
        {"ticker": "T003", "cik": rows[3]["cik"], "status": "BLOCKED"}]}), encoding="utf-8")
    pipeline.score(str(d))
    return d


def strat_pillars(run_dir):
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    return json.loads(open(meta["strategy"], encoding="utf-8").read())["quality"]["pillars"]


def test_reads_every_company_unchanged(run_dir):
    run = read_fast_run(str(run_dir))
    payload = json.loads((run_dir / "company_scores.json").read_text(encoding="utf-8"))
    assert run.strategy_id == "TEST_THIRD" and run.data_cutoff == "2026-10-08"
    assert len(run.companies) == len(payload["companies"]) == 39       # 40 survivors, one blocked by distress
    assert "T003" not in {c.ticker for c in run.companies.values()}
    for rec in payload["companies"]:
        res = run.get(rec["cik"])
        assert res.quality == rec["quality"]["score"] and res.valuation == rec["valuation"]["score"]
        assert set(res.pillars) == set(rec["quality"]["pillars"]) == set(strat_pillars(run_dir))
    sel = run.deep_selected()
    assert len(sel) == 5 and [r.rank for r in sel] == sorted(r.rank for r in sel)
    assert run.get(sel[0].ticker.lower()) is sel[0]
    with pytest.raises(KeyError):
        run.get("ZZZZ")
