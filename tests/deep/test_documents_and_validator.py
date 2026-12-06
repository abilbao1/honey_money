"""Text of filings, change measure, quote check, validator, invalidation rules and the LLM cache."""
import json

import pytest

from src.deep import documents as D
from src.deep import invalidation, validate

TENK = """Table of Contents
Item 1. Business 3
Item 1A. Risk Factors 10
Item 7. Management's Discussion 30
Item 1. Business
We sell subscriptions to creative professionals around the world through our websites.
Item 1A. Risk Factors
Competition from generative AI tools could reduce demand for our products and services.
Item 2. Properties
We lease offices.
Item 7. Management's Discussion and Analysis
Revenue grew 11% driven by subscription revenue from our creative cloud offering.
Item 8. Financial Statements
"""


def test_html_to_text_keeps_blocks_on_lines():
    t = D.html_to_text("<p>One&nbsp;two</p><div>Three<br>Four</div><script>x</script>")
    assert t.split("\n") == ["One two", "Three", "Four"]


def test_tenk_sections_skip_the_table_of_contents():
    s = D.tenk_sections(TENK)
    assert "creative professionals" in s["1"]
    assert "generative AI" in s["1A"] and "Properties" not in s["1A"]
    assert "grew 11%" in s["7"]


def test_change_measure_by_paragraph():
    old = "A" * 90 + " stays the same in 2024.\n" + "Competition is intense in all of our markets and segments today.\n"
    new = "A" * 90 + " stays the same in 2025.\n" + "Generative AI is a new threat that could make our products obsolete soon.\n"
    st = D.compare(new, old, 40, 0.9)
    assert [s for _, s in st] == ["same", "new"]
    assert 0 < D.changed_share(st) < 1


def test_quote_must_be_literal():
    text = "Revenue grew 11% driven by subscription revenue from our “Creative Cloud” offering."
    assert D.quote_in('subscription revenue from our "Creative Cloud" offering', text)
    assert D.quote_in("Revenue grew 11% ... Creative Cloud", text)
    assert not D.quote_in("Revenue grew 15% driven by subscription revenue", text)
    assert not D.quote_in("Revenue", text)          # too short to be a citation


def test_chunks_respect_size():
    parts = D.chunks(["a" * 40, "b" * 40, "c" * 40], 85)
    assert parts == ["a" * 40 + "\n" + "b" * 40, "c" * 40]


PACK = validate.Pack({"F1": ("Los ingresos crecieron un 11%", "Revenue grew 11%")},
                     {"S:revenue_yoy": 0.129, "S:forward_book_vs_revenue": -0.036}, news={"N1"})


def test_validator_rejects_unknown_evidence_and_unsupported_numbers():
    ok = {"summary": "Crece un 12.9% en el trimestre", "evidence": ["S:revenue_yoy"]}
    assert validate.check_claims(ok, PACK) == []
    assert validate.check_claims({"summary": "Crece un 11%", "evidence": ["F1"]}, PACK) == []
    bad_ref = {"summary": "x", "evidence": ["F99"]}
    assert "no existe" in validate.check_claims(bad_ref, PACK)[0]
    bad_num = {"summary": "Crece un 25%", "evidence": ["S:revenue_yoy"]}
    assert "no cuadra" in validate.check_claims(bad_num, PACK)[0]
    assert "sin evidencia" in validate.check_claims({"summary": "x", "evidence": []}, PACK)[0]


def _thesis(**over):
    t = {"summary": "s", "evidence": ["F1"],
         "signal_explanations": [{"signal": "forward_book_vs_revenue", "explanation": "e", "nature": "incierto",
                                  "evidence": ["S:forward_book_vs_revenue"]}],
         "scenarios": {k: {"revenue_growth": g, "fcf_margin": m, "narrative": "n", "evidence": ["F1"]}
                       for k, g, m in (("bear", -0.02, 0.25), ("base", 0.06, 0.32), ("bull", 0.1, 0.36))},
         "invalidation": [{"metric": "revenue_yoy", "operator": "<", "threshold": 0.03, "periods": 2, "description": "d"},
                          {"metric": "gross_margin", "operator": "<", "threshold": 0.85, "periods": 2, "description": "d"}],
         "moat": {"type": "costes de cambio", "strength": "media", "why": "w", "evidence": ["F1"]},
         "market_view": {"belief": "el mercado cree que caerá", "evidence": ["N1"]},
         "market_test": [{"claim": "c", "verdict": "contradice", "text": "t", "evidence": ["F1"]}],
         "disruption": [{"vector": "IA", "text": "t", "evidence": ["F1"]}],
         "verdict": {"answer": "temporal", "headline": "h", "why": "w", "evidence": ["F1"]},
         "signposts": {k: [{"metric": "revenue_yoy", "operator": op, "threshold": th, "periods": 2, "description": "d"},
                           {"metric": "gross_margin", "operator": op, "threshold": 0.8, "periods": 2, "description": "d"}]
                       for k, op, th in (("bear", "<", 0.0), ("base", ">=", 0.03), ("bull", ">=", 0.1))}}
    t.update(over)
    return t


def test_thesis_checks():
    avail = {"revenue_yoy": 10, "gross_margin": 10}
    assert validate.check_thesis(_thesis(), PACK, ["forward_book_vs_revenue"], avail) == []
    errs = validate.check_thesis(_thesis(signal_explanations=[]), PACK, ["forward_book_vs_revenue"], avail)
    assert any("falta explicar" in e for e in errs)
    sc = _thesis()["scenarios"]
    sc["bear"]["revenue_growth"] = 0.2
    assert any("bajista < normal" in e for e in validate.check_thesis(_thesis(scenarios=sc), PACK, [], avail))
    rules = [{"metric": "eps", "operator": "<", "threshold": 1, "periods": 2}] * 2
    assert any("desconocida" in e for e in validate.check_thesis(_thesis(invalidation=rules), PACK, [], avail))
    assert any("moat.type" in e for e in validate.check_thesis(_thesis(moat={"type": "monopolio", "strength": "media"}), PACK, [], avail))
    assert any("signposts.bull" in e for e in validate.check_thesis(_thesis(signposts={"bear": [], "base": [], "bull": []}), PACK, [], avail))


def test_headlines_are_evidence_only_of_what_the_market_believes():
    assert validate.check_claims({"market_view": {"belief": "b", "evidence": ["N1"]}}, PACK) == []
    assert "no existe" in validate.check_claims({"summary": "s", "evidence": ["N1"]}, PACK)[0]


def test_assumptions_above_the_base_rates_need_a_justification_or_are_rejected():
    avail = {"revenue_yoy": 10, "gross_margin": 10}
    rates = lambda k, g, m: [("revenue_growth", 0.95, "justify")] if k == "bull" else []
    errs = validate.check_thesis(_thesis(), PACK, ["forward_book_vs_revenue"], avail, base_rates=rates)
    assert any("base_rate_justification.bull" in e for e in errs)
    ok = _thesis(base_rate_justification={"bull": {"text": "t", "evidence": ["F1"]}})
    assert validate.check_thesis(ok, PACK, ["forward_book_vs_revenue"], avail, base_rates=rates) == []
    reject = lambda k, g, m: [("revenue_growth", 0.99, "reject")] if k == "bull" else []
    assert any("máximo admitido" in e for e in validate.check_thesis(ok, PACK, ["forward_book_vs_revenue"], avail, base_rates=reject))


def test_antithesis_adjustment_cannot_be_more_optimistic():
    a = {"premortem": "p", "objections": [{"objection": "o", "material": True, "resolution": "bajista", "response": "r",
                                            "evidence": ["F1"]}],
         "bear_adjustment": {"revenue_growth": 0.01, "fcf_margin": None, "why": "w", "evidence": ["F1"]}}
    errs = validate.check_antithesis(a, _thesis(), PACK, {})
    assert any("más optimista" in e for e in errs)
    a["objections"][0]["resolution"] = "ignorada"
    assert any("sin resolución" in e for e in validate.check_antithesis(a, _thesis(), PACK, {}))


def test_invalidation_rule_needs_consecutive_periods():
    rule = {"metric": "revenue_yoy", "operator": "<", "threshold": 0.03, "periods": 2}
    assert invalidation.evaluate(rule, [("2026-06", 0.02), ("2026-03", 0.01), ("2025-12", 0.1)])[0] == "TRIGGERED"
    assert invalidation.evaluate(rule, [("2026-06", 0.02), ("2026-03", 0.05)])[0] == "OK"
    assert invalidation.evaluate(rule, [("2026-06", 0.02)])[0] == "NO_DATA"


def test_same_prompt_is_never_asked_twice(tmp_path, monkeypatch):
    from src import db
    from src.deep import llm

    monkeypatch.setenv("DEEP_LLM_BACKEND", "skill")
    monkeypatch.setattr(llm, "queue_dir", lambda: tmp_path / "queue")
    conn = db.connect(tmp_path / "t.db")
    key, answer = llm.ask(conn, "reading:x", "sys", "user")
    assert answer is None and (tmp_path / "queue" / f"{key}.request.json").is_file()
    (tmp_path / "queue" / f"{key}.response.json").write_text(json.dumps({"facts": []}), encoding="utf-8")
    assert llm.ask(conn, "reading:x", "sys", "user")[1] == {"facts": []}
    assert not list((tmp_path / "queue").glob("*.json"))      # answered and consumed
    # the second time it comes from the database: nothing is queued, no tokens are spent
    assert llm.ask(conn, "reading:x", "sys", "user")[1] == {"facts": []}
    assert not list((tmp_path / "queue").glob("*.json"))
    assert conn.execute("SELECT COUNT(*) FROM llm_call").fetchone()[0] == 1


def test_statement_numbers_count_only_if_the_document_has_them():
    facts = {"F1": ("El coste subió un 24% y el margen un 99%", "Cost of subscription revenue consists of hosting")}
    doc = "Subscription $ 633 $ 510 24 % $ 1,759"
    pack = validate.Pack(facts, {}, {"F1": doc})
    assert validate.check_claims({"summary": "subió un 24.0%", "evidence": ["F1"]}, pack) == []
    assert validate.check_claims({"summary": "subió un 99%", "evidence": ["F1"]}, pack)
    assert validate.check_claims({"summary": "subió un 24%", "evidence": ["F1"]}, validate.Pack(facts, {}))


def test_final_rule_set_is_capped_and_without_redundant_margins():
    r = lambda m: {"metric": m, "operator": "<", "threshold": 0.1, "periods": 2}
    assert validate.check_rule_set([r("revenue_yoy"), r("gross_margin")], "x") == []
    assert any("redundantes" in e for e in validate.check_rule_set([r("gross_margin"), r("operating_margin")], "x"))
    assert any("más de un criterio" in e for e in validate.check_rule_set([r("revenue_yoy")] * 2, "x"))
    six = [r(m) for m in ("revenue_yoy", "gross_profit_yoy", "gross_margin", "forward_book_yoy", "dso_days", "dio_days")]
    assert any("máximo es 5" in e for e in validate.check_rule_set(six, "x"))
    # the antithesis is checked on thesis + its extra rules
    a = {"premortem": "p", "objections": [{"objection": "o", "material": False, "resolution": "riesgo", "response": "r",
                                            "evidence": ["F1"]}], "extra_invalidation": [r("operating_margin")]}
    assert any("redundantes" in e for e in validate.check_antithesis(a, _thesis(), PACK, {"operating_margin": 10}))


def test_bear_above_the_price_must_be_explained():
    avail = {"revenue_yoy": 10, "gross_margin": 10}
    above = lambda g, m: g > -0.05          # the price discounts -5 % a year
    assert any("bear_vs_price" in e for e in validate.check_thesis(_thesis(), PACK, [], avail, above))
    ok = _thesis(bear_vs_price={"text": "la caja neta y la cartera sostienen el peor caso", "evidence": ["F1"]})
    assert validate.check_thesis(ok, PACK, [], avail, above) == []
    assert validate.check_thesis(_thesis(), PACK, [], avail, lambda g, m: False) == []


def test_numbers_of_a_signal_detail_count():
    pack = validate.Pack({}, {"S:revenue_growth_vs_industry": -0.045},
                         details={"S:revenue_growth_vs_industry": "frente a la mediana de BusEq (16.5%, 201 empresas)"})
    assert validate.check_claims({"summary": "la mediana crece un 16.5%", "evidence": ["S:revenue_growth_vs_industry"]}, pack) == []
    assert validate.check_claims({"summary": "la mediana crece un 20%", "evidence": ["S:revenue_growth_vs_industry"]}, pack)


def test_paragraphs_rejoin_printed_lines_and_page_breaks():
    text = ("Risks Related to Our Business\n"
            "Our competitors include both established global brands and newer market entrants, whose\n"
            "broader product assortments may be more important to certain customers.\n"
            "Table of Contents\n27\n"
            "We have experienced pricing and promotional pressure across our brands and channels during\n"
            "periods of elevated inventory.\n")
    assert D.paragraphs(text, 20) == [
        "Risks Related to Our Business",
        "Our competitors include both established global brands and newer market entrants, whose "
        "broader product assortments may be more important to certain customers.",
        "We have experienced pricing and promotional pressure across our brands and channels during "
        "periods of elevated inventory."]


def test_a_fall_written_in_words_matches_a_negative_signal():
    pack = validate.Pack({}, {"S:x": -0.543})
    assert validate.check_claims({"summary": "cae un 54.3%", "evidence": ["S:x"]}, pack) == []


def test_milestone_threshold_in_description_is_not_checked_as_historical_claim():
    pack = validate.Pack({"F1": ("Data Center creció 117%.", "Data Center grew 117%.")}, {})
    claims = {"milestones": [{
        "metric": "segment:ProductOrService:Data Center", "threshold": 0.15,
        "description": "Mantener crecimiento de Data Center >= 15 % durante dos trimestres",
        "connection": "Si cae por debajo del 15 % no se cumple el escenario normal.",
        "evidence": ["F1"],
    }]}
    assert validate.check_claims(claims, pack) == []


def test_tenk_sections_ignore_inline_cross_references():
    # USNA-style inline "Item 1, Business," inside Item 1A, and STRA-style "Item 10 below." inside Item 1
    doc = (
        "Item 1. Business\n"
        "We operate online degree programs regulated under Title IV.\n"
        "Item 10 below. Additional executive details follow in Part III.\n"
        "Over 80% of our tuition revenue depends on federal Title IV funding.\n"
        "Item 1A. Risk Factors\n"
        "See description in\n"
        'Item 1, "Business," for segment revenues.\n'
        "Our direct-selling network in China faces FCPA and regulatory scrutiny.\n"
        "Item 2. Properties\n"
        "We lease facilities.\n"
    )
    s = D.tenk_sections(doc, ("1", "1A"))
    assert "Title IV funding" in s["1"]
    assert "FCPA and regulatory scrutiny" in s["1A"]
    assert "We lease facilities" not in s["1A"]


def test_tenq_mdna_supports_part_i_prefix_and_ignores_part_ii_item_2():
    doc = (
        "Item 2. Management's Discussion and Analysis of Financial Condition\n"
        "Item 3. Controls\n"
        "Part I, Item 2. Management's Discussion and Analysis\n"
        "Revenue grew 14% year over year driven by money market asset inflows and lower fee waivers.\n"
        "Part I, Item 3. Quantitative and Qualitative Disclosures\n"
        "Part II, Item 2. Unregistered Sales of Equity Securities\n"
        + ("Share repurchase table row. " * 20)
    )
    mda = D.tenq_mdna(doc)
    assert "money market asset inflows" in mda
    assert "Unregistered Sales" not in mda


def test_integrated_report_title_fallback_extracts_body():
    risk_body = "Supply chain concentration and foundry execution risks are material. " * 25
    mda_body = "Revenue was $63 billion with gross margin compression from ramp costs. " * 25
    doc = (
        "Item 1A. Risk Factors Pages 37 - 51\n"
        "Item 7. Management's Discussion and Analysis Pages 20 - 36\n"
        "Management's Discussion and Analysis\n"
        + mda_body + "\n"
        "Quantitative and Qualitative Disclosures About Market Risk\n"
        "Short market risk block.\n"
        "Risk Factors\n"
        + risk_body + "\n"
        "Financial Statements and Supplemental Details\n"
    )
    s = D.tenk_sections(doc, ("1A", "7"))
    assert "foundry execution risks" in s["1A"]
    assert "gross margin compression" in s["7"]
    assert "gross margin compression" in D.tenq_mdna(doc)


def test_reading_cache_is_scoped_by_strategy_extra_questions(tmp_path, monkeypatch):
    from src import db
    from src.deep import config as DC, llm, read

    conn = db.connect(tmp_path / "r.db")
    tpath = tmp_path / "doc.txt"
    tpath.write_text("Patent expires in 2028 and price hikes lifted gross margin by 200 bps.", encoding="utf-8")
    conn.execute(
        "INSERT INTO document (id, cik, form, accession, section, items, filed_at, period_end, url, text_path, text_sha256, tokens) "
        "VALUES ('acc:1', '0001', '10-K', 'acc', '1', '', '2026-02-01', '2025-12-31', 'u', ?, 'sha', 100)",
        (str(tpath),),
    )
    conn.commit()
    val_p = DC.strategy_profile("VALUE_INVESTING")
    mid_p = DC.strategy_profile("MID_LARGE_COMPOUNDER")
    assert read.reading_version(val_p) != read.reading_version(mid_p)
    assert read.reading_version(None) == DC.load()["reading"]["questionnaire_version"]

    seen_systems = []
    def fake_ask(c, stage, system, user):
        seen_systems.append(system)
        return (f"k_{len(seen_systems)}", {"facts": [{"topic": "riesgo", "type": "hecho",
                "statement": f"hecho {len(seen_systems)}", "quote": "Patent expires in 2028"}], "data": []})

    monkeypatch.setattr(llm, "backend", lambda: "skill")
    monkeypatch.setattr(llm, "ask", fake_ask)
    assert read.read_document(conn, "acc:1", "ACME", profile=mid_p) == (1, 0)
    assert read.read_document(conn, "acc:1", "ACME", profile=val_p) == (1, 0)
    assert len(seen_systems) == 2
    assert "máximo 30 hechos" in seen_systems[0]
    assert conn.execute("SELECT COUNT(DISTINCT questionnaire_version) FROM fact WHERE document_id='acc:1'").fetchone()[0] == 2


def test_argue_evidence_deduplicates_cross_doc_facts_and_compacts_quotes(tmp_path):
    from src import db
    from src.deep import argue, read

    conn = db.connect(tmp_path / "e.db")
    p1 = tmp_path / "tenk.txt"
    p2 = tmp_path / "tenq.txt"
    p3 = tmp_path / "guide_old.txt"
    p1.write_text("Assets in public markets may generally be redeemed on any business day. Revenue was $902.6M.", encoding="utf-8")
    p2.write_text("Assets in public markets may generally be redeemed on any business day. Q3 EPS was $1.50 vs $1.34.", encoding="utf-8")
    p3.write_text("Old Q1 press release prose repeated from 2025.", encoding="utf-8")
    conn.executemany(
        "INSERT INTO document (id, cik, form, accession, section, items, filed_at, period_end, url, text_path, text_sha256, tokens) "
        "VALUES (?, '0001', ?, ?, ?, '', ?, ?, 'u', ?, 'sha', 100)",
        [
            ("d10k", "10-K", "a1", "7", "2026-02-27", "2025-12-31", str(p1)),
            ("d10q", "10-Q", "a2", "MDA", "2026-10-30", "2026-09-30", str(p2)),
            ("dguide", "8-K", "a3", "GUIDE", "2025-07-31", "2025-06-30", str(p3)),
        ],
    )
    ver = read.reading_version(None)
    conn.execute("INSERT OR IGNORE INTO company (cik, ticker, name) VALUES ('0001', 'T1', 'Test 1')")
    conn.execute("INSERT OR IGNORE INTO fast_run (id, run_dir, strategy_id, data_cutoff) VALUES (1, 'r1', 'VALUE_INVESTING', '2026-11-22')")
    conn.execute("INSERT INTO analysis (id, cik, fast_run_id, strategy_id, cutoff, stage, deep_config_version, inputs_key, code_commit, price) VALUES (1, '0001', 1, 'VALUE_INVESTING', '2026-11-22', 'reading', '3.3.0', 'k', 'c', 50.0)")
    conn.executemany(
        "INSERT INTO fact (id, document_id, questionnaire_version, topic, type, statement, quote, verified) VALUES (?, ?, ?, ?, 'hecho', ?, ?, 1)",
        [
            (1, "d10k", ver, "riesgo", "Los activos en mercados públicos pueden reembolsarse cualquier día hábil.", "Assets in public markets may generally be redeemed on any business day."),
            (2, "d10q", ver, "riesgo", "Los activos gestionados en mercados públicos pueden ser reembolsados cualquier día hábil.", "Assets in public markets may generally be redeemed on any business day."),
            (3, "d10q", ver, "ingresos", "En 3T 2026 el BPA diluido subió a 1,50 dólares.", "Q3 EPS was $1.50 vs $1.34."),
            (4, "dguide", ver, "ingresos", "Prosa vieja de nota de prensa ya recogida en el 10-K.", "Old Q1 press release prose repeated from 2025."),
        ],
    )
    conn.commit()
    ev = argue.evidence(conn, 1, "0001", "2026-11-22", ["d10k", "d10q", "dguide"])
    # Duplicate F1 (10-K) collapsed in favor of newer F2 (10-Q); superseded 8-K GUIDE prose F4 dropped
    assert "F2 " in ev["facts"] and "F1 " not in ev["facts"] and "F4 " not in ev["facts"]
    # F2 has no numbers missing from statement -> verbatim English quote omitted from prompt
    assert "Assets in public markets" not in ev["facts"]
    # F3 has extra number ($1.34) in quote -> quote preserved in prompt
    assert "F3 " in ev["facts"] and "$1.34" in ev["facts"]
    # Validator pack still retains all verified facts
    assert {"F1", "F2", "F3", "F4"} <= set(ev["pack"].facts.keys())



