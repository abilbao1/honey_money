"""Rounds 3 & 4: colors of the value-trap list, coherence of the DCF, buybacks against the value,
Spanish formatting, XBRL debt maturities, text of the page (headline, intro, slowdown only in Q5),
and self-contained HTML + SVG charts."""
import json
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

from src import db
from src.deep import capital, fmt as F, html_report, numbers as N, report as R, signals as S, validate, valuation as V, write as W
from src.deep.signals import Signal
from src.financials.facts import CompanyFacts, Fact


def _color(name, value, extra=()):
    sigs = [Signal(name, value, None, "")] + list(extra)
    S.checklist(sigs)
    return sigs[0].color


def test_guidance_counts_the_share_of_missed_periods_and_needs_four_periods_to_be_red():
    four = [Signal("guidance_checked", 4.0, None, "")]
    assert _color("guidance_miss_share", 1 / 15, [Signal("guidance_checked", 15.0, None, "")]) == "green"
    assert _color("guidance_miss_share", 0.25, four) == "amber"
    assert _color("guidance_miss_share", 0.5, four) == "red"
    assert _color("guidance_miss_share", 2 / 3, [Signal("guidance_checked", 3.0, None, "")]) == "amber"


def test_rewritten_risk_factors_are_at_most_amber():
    assert _color("risk_factors_change_percentile", 0.97) == "amber"
    assert _color("risk_factors_change_percentile", 0.5) == "green"


def test_value_trap_risk_levels():
    uniform = {
        "checklist": {
            "risk_levels": [
                {"label": "bajo", "max_reds": 1},
                {"label": "moderado", "max_reds": 3},
                {"label": "alto", "max_reds": None},
            ]
        }
    }
    assert [S.risk_level(n, uniform) for n in (0, 1, 2, 3, 4, 7)] == ["bajo", "bajo", "moderado", "moderado", "alto", "alto"]


def test_buyback_above_the_base_value_is_one_flag():
    sigs = [Signal("buyback_price_to_price", 1.74, "2026-11-22", ""), Signal("capital_allocation_flags", 0.0, None, "sin indicios")]
    capital.buyback_against_value(sigs, price=217.71, base_value=413.0)
    assert sigs[1].value == 0 and abs(sigs[-1].value - 1.74 * 217.71 / 413) < 1e-9
    sigs = [Signal("buyback_price_to_price", 2.0, None, ""), Signal("capital_allocation_flags", 1.0, None, "deteriora fondo de comercio")]
    capital.buyback_against_value(sigs, price=100.0, base_value=150.0)
    S.checklist(sigs)
    assert sigs[1].value == 2 and sigs[1].color == "red" and "recompra caro" in sigs[1].detail


def test_coherence_is_not_measurable_with_little_reinvestment():
    scen = lambda: {k: {"sales_to_capital": x} for k, x in (("bear", 1.0), ("base", 3.0), ("bull", 9.0))}
    low = V.Base(100, 0.1, 0, 1, 1, reinvestment_rate=0.006, sales_to_capital=17.7)
    sc = scen()
    out = N.coherence(low, sc)
    assert not out["measurable"] and out["warnings"] == [] and sc["bull"]["sales_to_capital"] is None
    ok = V.Base(100, 0.1, 0, 1, 1, reinvestment_rate=0.05, sales_to_capital=2.0)
    assert N.coherence(ok, scen())["warnings"] == ["bull"]


def test_spanish_formatting_and_percentage_points():
    assert F.usd(5_577_003_000) == "5.577 M$"
    assert F.pct(0.063) == "6,3 %"
    assert F.price(77.94) == "77,94 $"
    assert F.pts(0.033) == "3,3 puntos"
    assert F.pts(-0.061) == "-6,1 puntos"
    assert F.pts(0.01, 0) == "1 punto"
    assert F.pts(0.02, 0) == "2 puntos"
    assert F.signal_value("gross_margin_vs_3y", 0.033) == "3,3 puntos"
    assert F.signal_value("revenue_ttm", 5_577_003_000) == "5.577 M$"
    assert F.signal_value("revenue_ttm_yoy", 0.063) == "6,3 %"


VALS = {"S:revenue_ttm_yoy": "6,3 %", "R:base.implied_return": "14,6 %", "R:discount_rate": "9,0 %"}


def _answer(**over):
    q = {str(i): {"text": "La empresa crece {S:revenue_ttm_yoy} al año. Es un dato claro.", "tone": "mixto"} for i in range(2, 11)}
    a = {
        "headline": "El precio descuenta caídas que el negocio no muestra; hace falta sostener los márgenes {F1}.",
        "intro": "Vende calzado con marcas propias. Opera en tiendas y por internet. Cumple los criterios por calidad y precio. El riesgo principal es la competencia.",
        "questions": q,
    }
    a.update(over)
    return a


def test_a_text_with_markers_only_passes():
    colors = {i: "amber" for i in range(1, 11)}
    assert W.check(_answer(), VALS, {"F1"}, colors, slowdown=False) == []


def test_slowdown_diagnosis_rules_in_header_and_q5():
    from src.deep.config import strategy_profile

    val = strategy_profile("VALUE_INVESTING")                   # its slowdown question is the 5th
    colors = {i: "amber" for i in range(1, 11)}
    bad_head = _answer(headline="Diagnóstico del frenazo: incierto por logística {F1}.")
    assert any("headline:" in e for e in W.check(bad_head, VALS, {"F1"}, colors, slowdown=True, verdict="incierto", profile=val))
    # With slowdown=True, q5 must include the verdict
    errs = W.check(_answer(), VALS, {"F1"}, colors, slowdown=True, verdict="incierto", profile=val)
    assert any("q5:" in e and "incierto" in e for e in errs)
    ok_slow = _answer()
    ok_slow["questions"]["5"] = {"text": "Diagnóstico del frenazo: incierto por la logística {F1}. Los márgenes aguantan.", "tone": "mixto"}
    assert W.check(ok_slow, VALS, {"F1"}, colors, slowdown=True, verdict="incierto", profile=val) == []
    # Without slowdown, q5 must NOT mention «diagnóstico del frenazo»
    assert any("q5:" in e for e in W.check(ok_slow, VALS, {"F1"}, colors, slowdown=False, profile=val))


def test_numbers_written_by_hand_and_unknown_markers_are_rejected():
    colors = {i: "amber" for i in range(1, 11)}
    a = _answer(intro="Crece un 6,3 % en 2026. Rinde {R:base.implied_return}. Cita {F9} y {R:nada}. Cuarta frase.")
    errs = W.check(a, VALS, {"F1"}, colors)
    assert any("6,3" in e for e in errs)
    assert any("{F9}" in e for e in errs) and any("{R:nada}" in e for e in errs)
    assert not any("2026" in e for e in errs)


def test_years_dates_and_documents_are_not_numbers_by_hand():
    assert W.stray_numbers("El 10-K de 2026, el 29 de enero de 2027, el 2026-10-29, el apartado 1A y el FY2027 T3") == []
    assert W.stray_numbers("El cargo puntual en H200 y la transición de GB300 a Rubin en 2026") == []
    assert W.stray_numbers("unos 88 millones") == ["88"]


def test_tone_must_agree_with_the_color_of_python():
    colors = {i: "red" for i in range(1, 11)}
    a = _answer()
    a["questions"]["5"] = {"text": "Todo está bien. No hay motivo de preocupación.", "tone": "positivo"}
    errs = W.check(a, VALS, {"F1"}, colors)
    assert any(e.startswith("q5.tone") for e in errs) and any("todo está bien" in e for e in errs)


def test_sentence_counts_and_forbidden_words():
    colors = {i: "amber" for i in range(1, 11)}
    errs = W.check(_answer(intro="Una sola frase sin más.", headline="Conviene comprar. Ya."), VALS, {"F1"}, colors)
    assert any(e.startswith("intro: tiene 1 frases") for e in errs)
    assert any("comprar" in e for e in errs) and any(e.startswith("headline: tiene 2") for e in errs)


def test_fill_puts_python_values_and_links():
    out = W.fill("Crece {S:revenue_ttm_yoy} {F1}.", VALS, lambda k: f"([10-Q]({k}))")
    assert out == "Crece 6,3 % ([10-Q](F1))."


def test_readable_segment_names():
    assert W.readable("UGGBrand Segment") == "UGG Brand"
    assert W.readable("Sales Channel Directly To Consumer") == "Directly To Consumer"
    assert W.readable("Hoka Brand Segment") == "Hoka Brand"


def test_thesis_without_slowdown_allows_null_verdict_answer():
    pack = validate.Pack({"F1": ("Crecimiento del 10%", "Growth of 10%")}, {"S:revenue_yoy": 0.10}, news={"N1"})
    t = {
        "summary": "s", "evidence": ["F1"], "signal_explanations": [],
        "scenarios": {k: {"revenue_growth": g, "fcf_margin": m, "narrative": "n", "evidence": ["F1"]}
                      for k, g, m in (("bear", 0.02, 0.2), ("base", 0.06, 0.25), ("bull", 0.10, 0.3))},
        "invalidation": [{"metric": "revenue_yoy", "operator": "<", "threshold": 0.0, "periods": 2, "description": "d"},
                         {"metric": "gross_margin", "operator": "<", "threshold": 0.5, "periods": 2, "description": "d"}],
        "moat": {"type": "costes de cambio", "strength": "fuerte", "why": "w", "evidence": ["F1"]},
        "market_view": {"belief": "b", "evidence": ["N1"]},
        "market_test": [{"claim": "c", "verdict": "contradice", "text": "t", "evidence": ["F1"]}],
        "disruption": [{"vector": "v", "text": "t", "evidence": ["F1"]}],
        "verdict": {"answer": None, "headline": "El precio subestima el crecimiento sostenible.", "why": "w", "evidence": ["F1"]},
        "signposts": {k: [{"metric": "revenue_yoy", "operator": ">=", "threshold": 0.0, "periods": 2, "description": "d"},
                          {"metric": "gross_margin", "operator": ">=", "threshold": 0.5, "periods": 2, "description": "d"}]
                      for k in ("bear", "base", "bull")},
    }
    assert validate.check_thesis(t, pack, [], {"revenue_yoy": 10, "gross_margin": 10}, has_slowdown=False) == []
    assert any("verdict.answer" in e for e in validate.check_thesis(t, pack, [], {"revenue_yoy": 10, "gross_margin": 10}, has_slowdown=True))


def test_xbrl_maturities_parses_all_six_tags_and_ignores_stale_debt(monkeypatch):
    xml = b"""<xbrl xmlns="http://www.xbrl.org/2003/instance" xmlns:us-gaap="http://fasb.org/us-gaap/2025">
      <context id="c1"><period><instant>2026-03-31</instant></period></context>
      <us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths contextRef="c1">10000000</us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths>
      <us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo contextRef="c1">20000000</us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo>
      <us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFive contextRef="c1">50000000</us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFive>
      <us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive contextRef="c1">200000000</us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive>
    </xbrl>"""
    parsed = capital.xbrl_maturities(xml)
    assert parsed == {"years": [10e6, 20e6, 0.0, 0.0, 50e6], "after_year_five": 200e6, "as_of": "2026-03-31"}

    # Company with zero current debt (only obsolete 2014 debt) must report 0 debt, not 2014 debt
    cf_zero = CompanyFacts(
        cik="910521", standard="us-gaap", currency="USD", filer_category="DOMESTIC_SEC_FILER",
        latest_period_end="2026-09-30", fiscal_years=[], quarters={},
        instants={
            "total_assets": {"2026-09-30": Fact(4e9, "2026-09-30")},
            "cash_and_equivalents": {"2026-09-30": Fact(1.2e9, "2026-09-30")},
            "long_term_debt_noncurrent": {"2014-09-30": Fact(51.5e6, "2014-09-30")},
        },
    )
    monkeypatch.setattr(capital, "raw_facts", lambda cik: {})
    monkeypatch.setattr(capital, "_last_instance", lambda cik, form, cutoff, online: None)
    m = capital.maturities("0000910521", cf_zero, "2026-11-22", online=False)
    assert m["years"] == [0.0] * 5 and m["after_year_five"] == 0.0 and "sin deuda" in m["source"]

    # When latest 10-Q has no maturity schedule, maturities() must fall back to the latest 10-K XBRL
    cf_debt = CompanyFacts(
        cik="910521", standard="us-gaap", currency="USD", filer_category="DOMESTIC_SEC_FILER",
        latest_period_end="2026-09-30", fiscal_years=[], quarters={},
        instants={
            "total_assets": {"2026-09-30": Fact(4e9, "2026-09-30")},
            "cash_and_equivalents": {"2026-09-30": Fact(1.2e9, "2026-09-30")},
            "long_term_debt_noncurrent": {"2026-09-30": Fact(280e6, "2026-09-30")},
        },
    )
    empty_q = b'<xbrl xmlns="http://www.xbrl.org/2003/instance"></xbrl>'
    monkeypatch.setattr(capital, "_last_instance", lambda cik, form, cutoff, online: (empty_q, "2026-10-29") if form == "10-Q" else (xml, "2026-05-22"))
    m2 = capital.maturities("0000910521", cf_debt, "2026-11-22", online=False)
    assert m2["years"] == [10e6, 20e6, 0.0, 0.0, 50e6] and m2["after_year_five"] == 200e6 and "10-K" in m2["source"]


def test_html_report_and_index_are_self_contained_with_svgs(tmp_path, monkeypatch):
    conn = db.connect(tmp_path / "t.db")
    run_dir = tmp_path / "2026-11-22_mid-large"
    run_dir.mkdir()
    db.upsert(conn, "company", {"cik": "0000910521", "ticker": "DECK", "name": "DECKERS OUTDOOR CORP", "sic": "3021", "industry": "NoDur"}, ["cik"])
    db.upsert(conn, "fast_run", {"run_dir": str(run_dir.resolve()), "strategy_id": "MID_LARGE_COMPOUNDER", "strategy_version": "3.1.0",
                                 "data_cutoff": "2026-11-22", "code_commit": "abc12345", "companyfacts_modified": "", "imported_at": "2026-11-24"}, ["run_dir"])
    rid = conn.execute("SELECT id FROM fast_run").fetchone()["id"]
    db.upsert(conn, "deep_selection", {"fast_run_id": rid, "cik": "0000910521", "rank": 1, "quality": 92.0, "valuation": 96.0, "combined": 94.0, "reason": "ok"}, ["fast_run_id", "cik"])
    conn.execute("INSERT INTO analysis (cik, fast_run_id, cutoff, stage, deep_config_version, inputs_key, code_commit, price, created_at, updated_at) "
                 "VALUES ('0000910521', ?, '2026-11-22', 'done', '2.2.0', 'k1', 'abc12345', 77.94, '2026-11-24', '2026-11-24')", (rid,))
    aid = conn.execute("SELECT id FROM analysis").fetchone()["id"]
    b = V.Base(revenue=5.5e9, margin=0.174, net_debt=-1.2e9, shares=133e6, price=77.94, as_of="2026-09-30", net_margin_gap=0.01, share_change=-0.02)
    pol = V.Policy(0.09, 0.025, 5, 5)
    sc = {"bear": {"revenue_growth": -0.02, "fcf_margin": 0.13}, "base": {"revenue_growth": 0.045, "fcf_margin": 0.165},
          "bull": {"revenue_growth": 0.075, "fcf_margin": 0.18}}
    res = N.compute(sc, b, pol)
    N.store(conn, aid, sc, res, pol)
    res["base"] = {"revenue": b.revenue, "margin": b.margin, "reported_margin": 0.18, "as_of": b.as_of,
                   "net_margin_gap": b.net_margin_gap, "share_change": b.share_change, "shares": b.shares, "price": b.price}
    for k in ("bear", "base", "bull"):
        res["scenarios"][k].pop("rows", None)
    db.upsert(conn, "result", {"analysis_id": aid, "name": "numbers", "content": json.dumps(res)}, ["analysis_id", "name"])
    db.upsert(conn, "narrative", {"analysis_id": aid, "part": "headline", "template": "Tesis breve.", "text": "Tesis breve.", "tone": None, "llm_key": "k", "valid": 1}, ["analysis_id", "part"])
    db.upsert(conn, "narrative", {"analysis_id": aid, "part": "intro", "template": "Párrafo único.", "text": "Párrafo único.", "tone": None, "llm_key": "k", "valid": 1}, ["analysis_id", "part"])
    conn.commit()

    fast = SimpleNamespace(run_dir=run_dir, strategy_id="MID_LARGE_COMPOUNDER", strategy_version="3.1.0", data_cutoff="2026-11-22",
                           get=lambda cik: (_ for _ in ()).throw(KeyError(cik)))
    d = R._load(conn, aid)
    page = html_report.company_html(conn, d, fast, {"headline": "Tesis breve.", "intro": "Párrafo único."})
    assert "DECK — DECKERS OUTDOOR CORP" in page
    assert "<svg class=\"chart\"" in page and page.count("<svg class=\"chart\"") == 3
    assert "prefers-color-scheme: dark" in page
    assert "No es asesoramiento financiero" in page
    assert "http://" not in page.split("<body>")[0] and "https://" not in page.split("<body>")[0]  # no external CSS/JS
    idx = html_report.index_html(conn, fast)
    assert "DECK.html" in idx and "1.º" in idx and "Tesis breve." in idx

    # A tracked company can be reviewed after it drops out of FAST.
    monkeypatch.setattr(R.settings, "DATA_DIR", tmp_path)
    conn.execute("UPDATE fast_run SET run_dir=? WHERE id=?", (db.stored_path(run_dir), rid))
    conn.execute("DELETE FROM deep_selection WHERE fast_run_id=? AND cik=?", (rid, "0000910521"))
    conn.commit()
    summary = R.write(conn, aid, fast)
    caption = "Fuera de la selección de FAST (en seguimiento)"
    assert caption in summary.read_text(encoding="utf-8")
    assert caption in summary.with_suffix(".html").read_text(encoding="utf-8")
    assert "DECK.html" in (summary.parent / "index.html").read_text(encoding="utf-8")


def test_clean_text_drops_internal_citations_and_writes_spanish_decimals():
    from src.deep import fmt as F

    assert F.clean_text("Una caída de ventas del 12.0% o más. [S:revenue_yoy, S:revenue_ttm_yoy]") == "Una caída de ventas del 12,0 % o más."
    assert F.clean_text("reforzarían el riesgo de liquidaciones. (S:dio_days, F1922, F1992)") == "reforzarían el riesgo de liquidaciones."
    assert F.clean_text("ventas de 1.234 M$ (ver nota)") == "ventas de 1.234 M$ (ver nota)"
