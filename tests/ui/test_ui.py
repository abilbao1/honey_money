"""Behavior tests for the local FastAPI + Tabler + HTMX web UI (Phases 2 & 3)."""
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from src.db import connect
from src.screening.config.settings import settings
from src.ui.app import create_app
from src.ui.registry import BLOCK_ORDER, MODULES, get_module, nav_blocks


def _client() -> TestClient:
    return TestClient(create_app())


def test_registry_blocks_and_planned_modules():
    blocks = nav_blocks()
    assert [b["name"] for b in blocks] == list(BLOCK_ORDER)
    assert len(MODULES) == 12
    ready = [m for m in MODULES if m.status == "ready"]
    planned = [m for m in MODULES if m.status == "planned"]
    assert {m.slug for m in ready} == {
        "dashboard", "macro", "fast", "deep", "technical",
        "watchlist", "portfolio", "allocate", "journal", "news", "settings",
    }
    assert {m.slug for m in planned} == {"track-record"}
    assert get_module("watchlist") is not None
    assert get_module("allocate") is not None
    assert get_module("journal") is not None
    assert get_module("news") is not None
    assert get_module("settings") is not None
    assert get_module("nonexistent") is None


def test_empty_data_dir_renders_all_pages_cleanly(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path / "cache")
    client = _client()
    for url in (
        "/",
        "/macro",
        "/fast",
        "/deep",
        "/technical",
        "/watchlist",
        "/portfolio",
        "/allocate",
        "/journal",
        "/news",
        "/settings",
        "/jobs",
        "/jobs/panel",
        "/jobs/badge",
        "/upcoming/track-record",
    ):
        resp = client.get(url)
        assert resp.status_code == 200, f"{url} failed with {resp.status_code}"

    # Legacy /upcoming/news and /upcoming/journal redirect cleanly
    for old_u, new_u in (("/upcoming/news", "/news"), ("/upcoming/journal", "/journal")):
        redir = client.get(old_u, follow_redirects=False)
        assert redir.status_code == 303
        assert redir.headers["location"] == new_u

    # FullCalendar API returns JSON list cleanly in empty DB
    cal_api = client.get("/api/calendar/events")
    assert cal_api.status_code == 200
    assert cal_api.json() == []

    # Verify minimalist 4-block homepage & non-advice disclaimer
    home = client.get("/").text
    assert "No es asesoramiento financiero" in home
    assert "Requiere tu atención" in home
    assert "Pulso del Portfolio" in home
    assert "Próximos 15 días" in home
    assert "Actualizar" in home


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


def test_fast_gate_and_watchlist_portfolio_settings_end_to_end(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path / "cache")

    # Seed DB with US companies, DEEP analysis and a pending health proposal
    conn = connect(tmp_path / "federales.db")
    conn.execute("INSERT INTO company VALUES ('0000910521','DECK','Deckers Outdoor','3140','NoDur')")
    conn.execute("INSERT INTO company VALUES ('0001018840','ANF','Abercrombie & Fitch','5651','Shops')")
    conn.execute("INSERT INTO fast_run (id, run_dir, strategy_id, strategy_version, data_cutoff) VALUES (1,'r','VALUE_INVESTING','2.2.0','2026-11-22')")
    conn.execute("INSERT INTO analysis (id, cik, fast_run_id, cutoff, stage, deep_config_version, inputs_key, price) VALUES (1,'0000910521',1,'2026-11-22','done','3.0.0','k1',100.0)")
    conn.execute("INSERT INTO deep_selection VALUES (1,'0000910521',1,92.0,95.0,93.0,'auto')")
    conn.execute("INSERT INTO signal VALUES (1,'net_debt',-100.0,'2026-11-22','nd',NULL)")
    conn.execute("INSERT INTO scenario VALUES (1,'bear',0.25,'fixed',80.0,85.0,90.0,0.08)")
    conn.execute("INSERT INTO scenario VALUES (1,'base',0.50,'fixed',115.0,125.0,135.0,0.12)")
    conn.execute("INSERT INTO scenario VALUES (1,'bull',0.25,'fixed',145.0,155.0,165.0,0.16)")
    conn.execute("INSERT INTO result VALUES (1,'numbers',?)", (json.dumps({
        "base": {"revenue": 1000.0, "margin": 0.15, "shares": 10.0, "as_of": "2025-12-31", "price": 100.0},
        "policy": {"discount_rate": 0.09, "terminal_growth": 0.025},
        "scenarios": {
            "bear": {"revenue_growth": 0.02, "fcf_margin": 0.13},
            "base": {"revenue_growth": 0.08, "fcf_margin": 0.16},
            "bull": {"revenue_growth": 0.14, "fcf_margin": 0.19},
        },
        "comparison": {"weighted_value": 122.5},
        "weighted_return": 0.125,
    }),))
    conn.execute(
        "INSERT INTO data_quality_proposal (run_dir, strategy_id, cutoff, ticker, cik, category, cause, type, concept, tag, how, status, created_at) "
        "VALUES ('r','VALUE_INVESTING','2026-11-22','ANF','0001018840','missing_capex','Uses own tag','leave_out','capex','','Review only','pending','2026-11-22T10:00:00')"
    )
    conn.commit()
    conn.close()

    # Seed portfolio caches
    cdir = tmp_path / "cache" / "portfolio"
    cdir.mkdir(parents=True)
    pd.DataFrame([("2026-11-20", 98.0, 98.0, 0.0, 0.0), ("2026-11-22", 102.0, 102.0, 0.0, 0.0)],
                 columns=["date", "close", "adj_close", "dividends", "splits"]).to_csv(cdir / "DECK_market.csv", index=False)
    pd.DataFrame([("2026-11-20", 500.0, 500.0, 0.0, 0.0), ("2026-11-22", 505.0, 505.0, 0.0, 0.0)],
                 columns=["date", "close", "adj_close", "dividends", "splits"]).to_csv(cdir / "SPY_market.csv", index=False)
    pd.DataFrame([("2026-11-20", 1.08), ("2026-11-22", 1.10)], columns=["date", "rate"]).to_csv(cdir / "fx_EURUSD.csv", index=False)

    # Synthetic FAST run with Auto (>=90), Manual (80-90) and Blocked (<80)
    run_dir = tmp_path / "runs" / "2026-11-22_value-investing"
    run_dir.mkdir(parents=True)
    (run_dir / "run.json").write_text(json.dumps({
        "strategy": "value-investing", "strategy_id": "VALUE_INVESTING", "strategy_version": "2.2.0",
        "data_cutoff": "2026-11-22", "code_commit": "abc12345",
    }), encoding="utf-8")
    (run_dir / "company_scores.csv").write_text(
        "rank,selected,gate,ticker,name,quality,quality_before_penalties,penalty_factor,valuation,combined,"
        "pillar_profitability,pillar_resilience,pillar_shareholder,pillar_growth,pillar_reinvestment,"
        "penalties,industry,business_model,life_cycle_adjusted,ten_k_check,reason\n"
        "1,True,auto,DECK,Deckers Outdoor,92.0,92.0,1.0,95.0,93.0,90,85,82,80,75,,NoDur,Brand,Mature,MATCH,auto\n"
        "2,False,manual,ANF,Abercrombie & Fitch,87.0,87.0,1.0,90.0,88.0,85,80,80,75,70,,Shops,Retail,Mature,,manual\n",
        encoding="utf-8",
    )

    client = _client()
    # 1. FAST gate API
    api_resp = client.get("/api/fast/2026-11-22_value-investing/companies")
    assert api_resp.status_code == 200
    comps = {c["ticker"]: c for c in api_resp.json()["companies"]}
    assert comps["DECK"]["gate"] == "auto" and comps["DECK"]["deep_id"] == 1
    assert comps["ANF"]["gate"] == "manual" and comps["ANF"]["can_send_deep"] is True

    # 2. Watchlist add -> visible -> archive -> archived section
    r_add = client.post("/watchlist/add", data={"ticker": "DECK", "strategy_id": "VALUE_INVESTING"}, follow_redirects=False)
    assert r_add.status_code == 303
    wl_html = client.get("/watchlist").text
    assert "DECK" in wl_html and "En rango atractivo" in wl_html or "Bajo precio máximo" in wl_html

    # 3. Portfolio autofill API & minimal trade entry
    af = client.get("/api/portfolio/autofill?ticker=DECK&trade_date=2026-11-22")
    assert af.status_code == 200
    af_json = af.json()
    assert af_json["strategy_id"] == "VALUE_INVESTING" and af_json["fx_eurusd"] == pytest.approx(1.10)

    r_buy = client.post("/portfolio/trade", data={
        "ticker": "DECK", "trade_type": "BUY", "trade_date": "2026-11-20",
        "shares": "10", "price_usd": "98.0", "strategy_id": "VALUE_INVESTING", "fx_eurusd": "1.08",
    }, follow_redirects=False)
    assert r_buy.status_code == 303
    pf_html = client.get("/portfolio").text
    assert "DECK" in pf_html and "chart-opportunity" in pf_html and "Efecto empresa" in pf_html

    # 4. Settings Data Quality shows pending proposal & accepts leave_out cleanly
    st_html = client.get("/settings").text
    assert "ANF" in st_html and "Uses own tag" in st_html
    r_dec = client.post("/settings/health/proposal/1/decide", data={"action": "accept", "prop_type": "leave_out"}, follow_redirects=False)
    assert r_dec.status_code == 303
    conn2 = connect(tmp_path / "federales.db")
    assert conn2.execute("SELECT status FROM data_quality_proposal WHERE id=1").fetchone()[0] == "accepted"
    conn2.close()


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

    for url, expected in (
        ("/", "Requiere tu atención"),
        ("/macro", "chart-rates"),
        ("/fast", "fast-table"),
        ("/deep", "deep-table"),
        ("/watchlist", "Watchlist"),
        ("/portfolio", "Registrar operación"),
        ("/settings", "config/financial_data.json"),
    ):
        resp = client.get(url)
        assert resp.status_code == 200, f"{url} returned {resp.status_code}"
        assert expected in resp.text

    # Open a real DEEP detail page (find first analysis_id from DB)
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

    # Phase 4 routes on real DB
    r_news = client.get("/news")
    assert r_news.status_code == 200
    assert "federales-calendar" in r_news.text
    assert "fullcalendar.min.js" in r_news.text

    r_diff = client.get(f"/deep/{row['id']}/diff")
    assert r_diff.status_code == 200

    # Phase 5 routes on real DB
    for u5, tok5 in (
        ("/journal", "Diario de inversión"),
        ("/allocate?amount=2500&currency=EUR", "porcentaje óptimo de liquidez"),
        ("/company/DECK", "Vista 360°"),
        ("/company/DECK?tab=deep", "chart-deep-scenarios"),
        ("/company/DECK?tab=tecnico", "tv-chart"),
        ("/company/DECK?tab=novedades", "Noticias de contexto"),
        ("/company/DECK?tab=diario", "Semáforo de hitos"),
    ):
        r5 = client.get(u5)
        assert r5.status_code == 200, f"{u5} failed with {r5.status_code}"
        assert tok5 in r5.text
        assert "No es asesoramiento financiero" in r5.text


def test_phase5_journal_allocate_and_company_360_ui_flows(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path / "cache")

    conn = connect(tmp_path / "federales.db")
    conn.execute("INSERT INTO company VALUES ('0000910521','DECK','Deckers Outdoor','3140','NoDur')")
    conn.execute("INSERT INTO fast_run (id, run_dir, strategy_id, strategy_version, data_cutoff) VALUES (1,'r1','VALUE_INVESTING','2.2.0','2026-01-10')")
    conn.execute("INSERT INTO fast_run (id, run_dir, strategy_id, strategy_version, data_cutoff) VALUES (2,'r2','MID_LARGE_COMPOUNDER','3.2.0','2026-01-10')")
    for aid, frid, wval in ((1, 1, 125.0), (2, 2, 132.0)):
        conn.execute(
            "INSERT INTO analysis (id, cik, fast_run_id, cutoff, stage, deep_config_version, inputs_key, price) "
            "VALUES (?,'0000910521',?,'2026-01-10','done','3.0.0',?,95.0)",
            (aid, frid, f"k{aid}"),
        )
        conn.execute("INSERT INTO signal VALUES (?,'net_debt',-100.0,'2026-01-10','nd',NULL)", (aid,))
        conn.execute("INSERT INTO scenario VALUES (?,'bear',0.25,'fixed',78.0,84.0,90.0,0.08)", (aid,))
        conn.execute("INSERT INTO scenario VALUES (?,'base',0.50,'fixed',118.0,128.0,138.0,0.14)", (aid,))
        conn.execute("INSERT INTO scenario VALUES (?,'bull',0.25,'fixed',150.0,160.0,170.0,0.18)", (aid,))
        conn.execute("INSERT INTO narrative VALUES (?,'headline','Tesis DECK congelada','Tesis DECK congelada','positivo','k',1)", (aid,))
        conn.execute(
            "INSERT INTO rule (analysis_id, cik, kind, metric, operator, threshold, periods, description, created_at, deadline, source) "
            "VALUES (?,'0000910521','confirm','revenue_ttm','>=',5e9,1,'Hito ventas DECK','2026-01-10','2027-06-30','python')",
            (aid,),
        )
        conn.execute("INSERT INTO result VALUES (?,'numbers',?)", (aid, json.dumps({
            "base": {"revenue": 1000.0, "margin": 0.15, "shares": 10.0, "as_of": "2025-12-31", "price": 95.0},
            "policy": {"discount_rate": 0.09, "terminal_growth": 0.025},
            "scenarios": {
                "bear": {"probability": 0.25, "revenue_growth": 0.02, "fcf_margin": 0.13},
                "base": {"probability": 0.50, "revenue_growth": 0.08, "fcf_margin": 0.16},
                "bull": {"probability": 0.25, "revenue_growth": 0.14, "fcf_margin": 0.19},
            },
            "comparison": {"weighted_value": wval},
            "weighted_return": 0.14,
        })))
    conn.commit()
    conn.close()

    cdir = tmp_path / "cache" / "portfolio"
    cdir.mkdir(parents=True)
    pd.DataFrame([
        ("2026-01-10", 95.0, 95.0, 0.0, 0.0),
        ("2026-02-01", 102.0, 102.0, 0.0, 0.0),
        ("2026-11-30", 98.0, 98.0, 0.0, 0.0),
    ], columns=["date", "close", "adj_close", "dividends", "splits"]).to_csv(cdir / "DECK_market.csv", index=False)
    pd.DataFrame([
        ("2026-01-10", 500.0, 500.0, 0.0, 0.0),
        ("2026-02-01", 510.0, 510.0, 0.0, 0.0),
        ("2026-11-30", 540.0, 540.0, 0.0, 0.0),
    ], columns=["date", "close", "adj_close", "dividends", "splits"]).to_csv(cdir / "SPY_market.csv", index=False)
    pd.DataFrame([("2026-01-10", 1.08), ("2026-11-30", 1.10)], columns=["date", "rate"]).to_csv(cdir / "fx_EURUSD.csv", index=False)

    client = _client()
    # 1. Watchlist + Allocate evaluates DECK in BOTH strategies before opening
    client.post("/watchlist/add", data={"ticker": "DECK", "strategy_id": "VALUE_INVESTING"})
    client.post("/watchlist/add", data={"ticker": "DECK", "strategy_id": "MID_LARGE_COMPOUNDER"})
    alloc_html = client.get("/allocate?amount=3000&currency=EUR").text
    assert "DECK" in alloc_html
    assert "porcentaje óptimo de liquidez" in alloc_html

    # 2. Buy DECK -> freezes snapshot & opens position
    r_buy = client.post("/portfolio/trade", data={
        "ticker": "DECK", "trade_type": "BUY", "trade_date": "2026-01-15",
        "shares": "10", "price_usd": "95.0", "strategy_id": "VALUE_INVESTING",
        "fx_eurusd": "1.08", "target_weight_pct": "18",
        "return_to": "/company/DECK?tab=diario",
    }, follow_redirects=False)
    assert r_buy.status_code == 303
    assert "Foto%20de%20tesis%20congelada" in r_buy.headers["location"]

    # 3. 360° view shows strategy selector (2 strategies, VALUE marked as Tu posición), frozen snapshot & custom target weight
    c360 = client.get("/company/DECK?tab=resumen").text.replace("\u00a0", " ")
    assert "Tu posición" in c360
    assert "18,0 %" in c360
    c360_j = client.get("/company/DECK?tab=diario").text
    assert "Tesis DECK congelada" in c360_j
    assert "Hito ventas DECK" in c360_j

    # 4. Update target weight & add dated personal note
    r_tw = client.post("/company/DECK/target-weight", data={"target_weight_pct": "20", "strategy_id": "VALUE_INVESTING"}, follow_redirects=False)
    assert r_tw.status_code == 303
    r_note = client.post("/journal/note", data={"ticker": "DECK", "note_date": "2026-01-20", "tag": "tesis", "content": "Seguimiento inicial limpio."}, follow_redirects=False)
    assert r_note.status_code == 303

    # 5. SELL without exit_reason rejected with error redirect; with exit_reason succeeds and appears in /journal
    r_bad_sell = client.post("/portfolio/trade", data={
        "ticker": "DECK", "trade_type": "SELL", "trade_date": "2026-02-01",
        "shares": "10", "price_usd": "102.0", "fx_eurusd": "1.08", "exit_reason": "",
    }, follow_redirects=False)
    assert r_bad_sell.status_code == 303
    assert "err=" in r_bad_sell.headers["location"]

    r_sell = client.post("/portfolio/trade", data={
        "ticker": "DECK", "trade_type": "SELL", "trade_date": "2026-02-01",
        "shares": "10", "price_usd": "102.0", "fx_eurusd": "1.08", "exit_reason": "precio_sobre_valor",
    }, follow_redirects=False)
    assert r_sell.status_code == 303
    assert "msg=" in r_sell.headers["location"]

    j_html = client.get("/journal").text
    assert "Precio por encima de valor" in j_html
    assert "Seguimiento inicial limpio." in j_html
    assert "Tesis DECK congelada" in j_html



def test_phase4_monitoring_calendar_and_diff_ui_flows(tmp_path: Path, monkeypatch):
    from datetime import date, timedelta

    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path / "cache")

    conn = connect(tmp_path / "federales.db")
    today = date.today().isoformat()
    in_5d = (date.today() + timedelta(days=5)).isoformat()
    conn.execute("INSERT INTO company (cik, ticker, name, sic, industry) VALUES ('0000910521', 'DECK', 'Deckers Outdoor', '3140', 'NoDur')")
    conn.execute("INSERT INTO company (cik, ticker, name, sic, industry) VALUES ('0001056288', 'FHI', 'Federated Hermes', '6282', 'Money')")
    conn.execute("INSERT INTO fast_run (id, run_dir, strategy_id, strategy_version, data_cutoff) VALUES (1, 'r1', 'VALUE_INVESTING', '2.2.0', '2026-01-15')")
    conn.execute("INSERT INTO portfolio_position (cik, ticker, name, strategy_id, status, opened_at) VALUES ('0000910521', 'DECK', 'Deckers Outdoor', 'VALUE_INVESTING', 'open', '2026-01-15')")
    conn.execute("INSERT INTO watchlist_item (cik, ticker, name, strategy_id, status, added_at) VALUES ('0001056288', 'FHI', 'Federated Hermes', 'VALUE_INVESTING', 'active', '2026-01-15')")

    # Insert one trigger event, one positive insider buy context, one news item and one upcoming calendar event
    conn.execute(
        "INSERT INTO monitoring_event (cik, strategy_id, ticker, event_type, severity, source, event_date, detected_at, dedup_key, title, detail, recommends_deep, status) "
        "VALUES ('0000910521', 'VALUE_INVESTING', 'DECK', 'new_10k', 'trigger', 'sec', ?, ?, 'k1', 'DECK: nuevo 10-K', 'Detalle 10-K', 1, 'unread')",
        (today, today),
    )
    ev_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.execute(
        "INSERT INTO monitoring_event (cik, strategy_id, ticker, event_type, severity, source, event_date, detected_at, dedup_key, title, detail, recommends_deep, status) "
        "VALUES ('0000910521', '', 'DECK', 'insider_buy', 'positive', 'insiders', ?, ?, 'k2', 'DECK: compra insider', 'Detalle compra', 0, 'unread')",
        (today, today),
    )
    conn.execute(
        "INSERT INTO company_news (cik, ticker, published_at, source, headline, summary, url, dedup_key, fetched_at) "
        "VALUES ('0000910521', 'DECK', ?, 'Reuters', 'Deckers launches new Hoka line', 'Resumen', 'https://ex.com', 'nk1', ?)",
        (today, today),
    )
    conn.execute(
        "INSERT INTO calendar_event (cik, ticker, strategy_id, event_type, event_date, time_hint, status, source, title, detail, dedup_key, updated_at) "
        "VALUES ('0000910521', 'DECK', '', 'earnings', ?, 'amc', 'confirmed', 'finnhub', 'DECK: resultados T3', 'Confirmada', 'ck1', ?)",
        (in_5d, today),
    )
    conn.commit()
    conn.close()

    client = _client()
    home = client.get("/").text
    assert "DECK: nuevo 10-K" in home
    assert "Revisar DEEP" in home
    assert "DECK: compra insider" in home
    assert "Sin novedades" in home  # FHI has no events
    assert "DECK: resultados T3" in home

    news = client.get("/news").text
    assert "DECK: nuevo 10-K" in news
    assert "Deckers launches new Hoka line" in news
    assert "nunca disparan" in news

    cal_json = client.get("/api/calendar/events").json()
    assert len(cal_json) == 1
    assert cal_json[0]["extendedProps"]["status_es"] == "Confirmada"

    # Dismiss trigger event + mark weekly reviewed
    r_dis = client.post(f"/monitoring/events/{ev_id}/status", data={"status": "dismissed", "return_to": "/"}, follow_redirects=False)
    assert r_dis.status_code == 303
    r_wk = client.post("/monitoring/weekly-reviewed", data={"return_to": "/news"}, follow_redirects=False)
    assert r_wk.status_code == 303

    home2 = client.get("/").text
    assert "DECK: nuevo 10-K" not in home2

