"""Behavior tests for the local FastAPI + Tabler + HTMX web UI."""
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from src.screening.config.settings import settings
from src.ui.app import create_app
from src.ui.registry import BLOCK_ORDER, MODULES, get_module, nav_blocks


def _client() -> TestClient:
    return TestClient(create_app())


def test_registry_blocks_and_planned_modules():
    blocks = nav_blocks()
    assert [b["name"] for b in blocks] == list(BLOCK_ORDER)
    assert len(MODULES) == 10
    ready = [m for m in MODULES if m.status == "ready"]
    planned = [m for m in MODULES if m.status == "planned"]
    assert {m.slug for m in ready} == {"dashboard", "macro", "fast", "deep", "technical"}
    assert {m.slug for m in planned} == {"watchlist", "portfolio", "journal", "news", "track-record"}
    assert get_module("watchlist") is not None
    assert get_module("nonexistent") is None


def test_empty_data_dir_renders_all_pages_cleanly(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    client = _client()
    for url in (
        "/",
        "/macro",
        "/fast",
        "/deep",
        "/technical",
        "/jobs",
        "/jobs/panel",
        "/jobs/badge",
        "/upcoming/watchlist",
        "/upcoming/portfolio",
        "/upcoming/journal",
        "/upcoming/news",
        "/upcoming/track-record",
    ):
        resp = client.get(url)
        assert resp.status_code == 200, f"{url} failed with {resp.status_code}"

    # Verify non-advice disclaimer is always rendered on main pages
    home = client.get("/").text
    assert "No es asesoramiento financiero" in home
    assert "Watchlist" in home
    assert "Portfolio" in home


def test_static_vendor_assets_are_served_locally():
    client = _client()
    for asset in (
        "/static/app.css",
        "/static/vendor/tabler.min.css",
        "/static/vendor/tabler.min.js",
        "/static/vendor/htmx.min.js",
        "/static/vendor/echarts.min.js",
        "/static/vendor/tabulator.min.js",
        "/static/vendor/tabulator_bootstrap5.min.css",
        "/static/vendor/lightweight-charts.standalone.production.js",
    ):
        resp = client.get(asset)
        assert resp.status_code == 200, f"Missing static asset {asset}"
        assert len(resp.content) > 100


def test_fast_and_macro_render_synthetic_snapshots(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)

    # Synthetic FAST run
    run_dir = tmp_path / "runs" / "2026-11-22_value-investing"
    run_dir.mkdir(parents=True)
    (run_dir / "run.json").write_text(json.dumps({
        "strategy": "value-investing",
        "strategy_id": "VALUE_INVESTING",
        "strategy_version": "2.0.0",
        "data_cutoff": "2026-11-22",
        "code_commit": "abc12345",
    }), encoding="utf-8")
    (run_dir / "company_scores.csv").write_text(
        "rank,selected,ticker,name,quality,quality_before_penalties,penalty_factor,valuation,combined,"
        "pillar_profitability,pillar_resilience,pillar_shareholder,pillar_growth,pillar_reinvestment,"
        "penalties,industry,business_model,life_cycle_adjusted,ten_k_check,reason\n"
        "1,True,DECK,Deckers Outdoor,88.5,88.5,1.0,91.0,89.4,90,85,82,80,75,,Apparel,Brand,Mature,PASS,Selected\n",
        encoding="utf-8",
    )

    client = _client()
    resp = client.get("/fast")
    assert resp.status_code == 200
    assert "DECK" in resp.text
    assert "VALUE_INVESTING" in resp.text

    api_resp = client.get("/api/fast/2026-11-22_value-investing/companies")
    assert api_resp.status_code == 200
    payload = api_resp.json()
    assert len(payload["companies"]) == 1
    assert payload["companies"][0]["ticker"] == "DECK"
    assert payload["companies"][0]["selected"] is True


def test_jobs_validation_rejects_bad_inputs(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    client = _client()

    # Unknown action
    r1 = client.post("/jobs/run", data={"action": "rm_rf"})
    assert r1.status_code == 400

    # Invalid date
    r2 = client.post("/jobs/run", data={"action": "macro", "cutoff": "not-a-date"})
    assert r2.status_code == 400

    # Invalid ticker injection
    r3 = client.post("/jobs/run", data={"action": "technical", "ticker": "DECK;whoami"})
    assert r3.status_code == 400


def test_cli_ui_requires_both_ssl_args():
    from src.cli import main

    with pytest.raises(SystemExit) as exc:
        main(["ui", "--ssl-certfile", "cert.pem", "--no-open"])
    assert exc.value.code != 0


@pytest.mark.local_data
def test_real_local_data_screens_render_completely():
    if not (settings.DATA_DIR / "federales.db").is_file():
        pytest.skip("Local data/federales.db not present")

    client = _client()

    r_home = client.get("/")
    assert r_home.status_code == 200
    assert "DECK" in r_home.text

    r_macro = client.get("/macro")
    assert r_macro.status_code == 200
    assert "chart-rates" in r_macro.text

    r_fast = client.get("/fast")
    assert r_fast.status_code == 200
    assert "fast-table" in r_fast.text

    r_deep = client.get("/deep")
    assert r_deep.status_code == 200
    assert "deep-table" in r_deep.text

    # Open a real DEEP detail page (find first analysis_id from DB)
    from src.db import connect
    conn = connect()
    row = conn.execute("SELECT id, cik FROM analysis WHERE stage='done' ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    assert row is not None
    r_detail = client.get(f"/deep/{row['id']}")
    assert r_detail.status_code == 200
    assert "chart-deep-scenarios" in r_detail.text
    assert "No es asesoramiento financiero" in r_detail.text

    r_tech = client.get("/technical?ticker=DECK")
    assert r_tech.status_code == 200
    assert "tv-chart" in r_tech.text
    assert "Máx. aceptable DEEP" in r_tech.text

    # Verify non-empty chart series payloads directly through data loaders
    from src.ui import data as D
    macro_view = D.load_macro_view(years=3)
    assert macro_view["available"] is True
    assert len(macro_view["charts"]["rates"]["us10y"]) > 100
    assert len(macro_view["charts"]["spy"]["spy"]) > 100

    deep_detail = D.load_deep_company_view(row["id"])
    assert deep_detail is not None
    assert len(deep_detail["questions"]) == 10
    assert len(deep_detail["charts"]["scenarios"]["items"]) >= 3
    assert len(deep_detail["charts"]["projection"]["years"]) >= 5

    tech_view = D.load_technical_view("DECK")
    assert tech_view["available"] is True
    assert len(tech_view["chart"]["candles"]) > 200
    assert len(tech_view["chart"]["sma200"]) > 50
    assert any(pl["title"] == "Máx. aceptable DEEP" for pl in tech_view["chart"]["price_lines"])
