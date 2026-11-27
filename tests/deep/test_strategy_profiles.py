"""Task 2.0 tests: DEEP is 100% decoupled from strategy names and driven by config/deep_strategies/."""
import json
from pathlib import Path
from types import SimpleNamespace

from src import db
from src.deep import config as C, html_report, numbers as N, read, report as R, signals as S, validate, valuation as V, write as W
from src.deep.signals import Signal


def test_src_deep_has_no_hardcoded_strategy_names_or_show_switches():
    forbidden = (
        "MID_LARGE_COMPOUNDER",
        "VALUE_INVESTING",
        "SMALL_CAP_ASYMMETRY",
        "show_pricing_power",
        "show_no_growth_value",
        "show_dividends",
        "show_insider_ownership",
        "strategy_config",
    )
    for py in sorted(Path("src/deep").glob("*.py")):
        src = py.read_text(encoding="utf-8")
        for tok in forbidden:
            assert tok not in src, f"{py.name} still references hardcoded token {tok!r}"


def test_profiles_load_and_prompt_overrides_resolve():
    profs = C.all_profiles()
    assert {"VALUE_INVESTING", "MID_LARGE_COMPOUNDER", "SMALL_CAP_ASYMMETRY"} <= set(profs)

    val_p = C.strategy_profile("VALUE_INVESTING")
    mid_p = C.strategy_profile("MID_LARGE_COMPOUNDER")
    assert "value investing" in C.prompt("thesis.md", val_p).lower()
    assert "value investing" not in C.prompt("thesis.md", mid_p).lower()
    # Both fall back cleanly to common prompts when no strategy override exists
    assert "antítesis" in C.prompt("antithesis.md", val_p).lower()
    assert "antítesis" in C.prompt("antithesis.md", mid_p).lower()


def test_extra_reading_questions_injected_only_when_configured():
    base = "Cuestionario:\n1. Negocio.\n\nFRAGMENTO:\n<<<\n{text}\n>>>"
    assert read._inject_extra_questions(base, []) == base
    injected = read._inject_extra_questions(base, ["Subidas de precio recientes."])
    assert "Preguntas adicionales de la estrategia" in injected
    assert "- Subidas de precio recientes." in injected
    assert injected.index("Subidas de precio") < injected.index("FRAGMENTO:")


def _synthetic_growth_profile():
    """A 4-question synthetic growth strategy with its own danger, framing, extra thesis field and constant mode."""
    return {
        "strategy_id": "SYNTHETIC_GROWTH",
        "version": "1.0.0",
        "prompts_dir": "synthetic_growth",
        "framing": {
            "intro": "Estrategia sintética de crecimiento.",
            "danger_name": "agotamiento del crecimiento",
            "danger_title": "Riesgo de crecimiento agotado",
            "danger_short_label": "Riesgo crecimiento",
            "danger_hypothesis": "crece gastando cada vez más sin retorno sobre la inversión",
            "antithesis_role": "defendiendo que el crecimiento se agota y la reinversión no rinde",
            "danger_case_key": "growth_exhaustion_case",
            "danger_case_label": "El caso del agotamiento del crecimiento",
            "slowdown_test": None,
            "required_thesis_fields": [
                {
                    "key": "reinvestment_runway",
                    "label": "pista de reinversión",
                    "enum_field": "length",
                    "enum_values": ["larga", "media", "corta"],
                    "text_field": "tam_evidence",
                    "require_evidence": True,
                    "prompt_schema": '"reinvestment_runway": {"length": "larga|media|corta", "tam_evidence": "...", "evidence": ["F..."]}',
                    "prompt_rule": '"reinvestment_runway": evalúa la pista de reinversión.',
                }
            ],
        },
        "checklist": {
            "tests": {
                "growth_stall": {
                    "signal": "revenue_yoy_acceleration",
                    "label": "Pérdida de tracción en ventas",
                    "red_below": -0.05,
                    "amber_below": -0.01,
                },
                "underinvestment": {
                    "signal": "underinvestment_count",
                    "label": "Recorte de inversión",
                    "red_above": 1.5,
                    "amber_above": 0.5,
                },
            },
            "risk_levels": [
                {"label": "bajo", "max_reds": 0},
                {"label": "alto", "max_reds": None},
            ],
        },
        "reading": {"extra_questions": {"10-K": ["Retorno sobre la nueva inversión."]}},
        "scenarios": {
            "discount_rate": 0.10,
            "mode": "constant",
            "buyback_benchmark": "base",
            "smell_test": False,
            "show_no_growth_bar": False,
        },
        "primary_metrics": ["weighted_return"],
        "rank_by": "weighted_return",
        "questions": [
            {
                "id": "engine",
                "title": "¿Cuál es el motor de crecimiento?",
                "is_intro": True,
                "colored": False,
                "color_rule": "none",
                "signals": ["revenue_ttm", "segment:*"],
                "results": ["R:seg"],
                "data_kinds": [],
                "blocks": ["business_overview", "signals"],
                "write_hint": "Describe el motor de crecimiento.",
            },
            {
                "id": "runway",
                "title": "¿Se agota el crecimiento?",
                "colored": True,
                "color_rule": "risk_level",
                "signals": ["revenue_yoy_acceleration", "underinvestment_count"],
                "results": ["R:reds", "R:tests"],
                "data_kinds": [],
                "blocks": ["checklist", "moat_disruption", "signals"],
                "write_hint": "Evalúa si la pista de crecimiento sigue viva.",
            },
            {
                "id": "downside",
                "title": "¿Qué pasa si la inversión no rinde?",
                "colored": True,
                "color_rule": "bear_balance",
                "signals": ["net_debt"],
                "results": ["R:bear.", "R:price"],
                "data_kinds": ["litigation"],
                "blocks": ["downside_summary", "antithesis"],
                "write_hint": "Caída en el bajista y antítesis del agotamiento.",
            },
            {
                "id": "return",
                "title": "¿Compensa la rentabilidad frente a la tasa exigida?",
                "colored": True,
                "color_rule": "return_weighted",
                "signals": [],
                "results": ["R:weighted_", "R:discount_rate", "R:rank"],
                "data_kinds": [],
                "blocks": ["alternatives"],
                "write_hint": "Rentabilidad ponderada frente a la tasa exigida.",
            },
        ],
        "control_cases": [],
    }


def test_custom_4_question_strategy_runs_end_to_end_without_python_changes(tmp_path):
    prof = _synthetic_growth_profile()

    # 1. Checklist & risk levels use the custom profile (not the value-trap checklist)
    sigs = [
        Signal("revenue_yoy_acceleration", -0.06, "2026-09-30", "freno"),
        Signal("underinvestment_count", 0.0, "2026-09-30", "sin recorte"),
    ]
    rows, reds = S.checklist(sigs, prof)
    assert len(rows) == 2 and reds == 1
    assert S.risk_level(reds, prof) == "alto"

    # 2. Generic required_thesis_fields validator works for custom fields without hardcoding
    pack = validate.Pack({"F1": ("Crecimiento del 20%", "Growth of 20%")}, {"S:revenue_yoy": 0.20}, news={"N1"})
    base_thesis = {
        "summary": "s", "evidence": ["F1"], "signal_explanations": [],
        "scenarios": {k: {"revenue_growth": g, "fcf_margin": m, "narrative": "n", "evidence": ["F1"]}
                      for k, g, m in (("bear", 0.05, 0.15), ("base", 0.12, 0.20), ("bull", 0.18, 0.24))},
        "invalidation": [{"metric": "revenue_yoy", "operator": "<", "threshold": 0.02, "periods": 2, "description": "d"},
                         {"metric": "gross_margin", "operator": "<", "threshold": 0.5, "periods": 2, "description": "d"}],
        "moat": {"type": "costes de cambio", "strength": "fuerte", "why": "w", "evidence": ["F1"]},
        "market_view": {"belief": "b", "evidence": ["N1"]},
        "market_test": [{"claim": "c", "verdict": "contradice", "text": "t", "evidence": ["F1"]}],
        "disruption": [{"vector": "v", "text": "t", "evidence": ["F1"]}],
        "verdict": {"answer": None, "headline": "La pista de reinversión sigue abierta.", "why": "w", "evidence": ["F1"]},
        "signposts": {k: [{"metric": "revenue_yoy", "operator": ">=", "threshold": 0.05, "periods": 2, "description": "d"},
                          {"metric": "gross_margin", "operator": ">=", "threshold": 0.5, "periods": 2, "description": "d"}]
                      for k in ("bear", "base", "bull")},
    }
    req = prof["framing"]["required_thesis_fields"]
    errs_missing = validate.check_thesis(base_thesis, pack, [], {"revenue_yoy": 10, "gross_margin": 10},
                                         has_slowdown=False, required_fields=req)
    assert any("reinvestment_runway" in e for e in errs_missing)
    base_thesis["reinvestment_runway"] = {"length": "larga", "tam_evidence": "Mercado en expansión.", "evidence": ["F1"]}
    assert validate.check_thesis(base_thesis, pack, [], {"revenue_yoy": 10, "gross_margin": 10},
                                 has_slowdown=False, required_fields=req) == []

    # 3. Write validator checks only questions 2..4 for this 4-question strategy
    vals = {"S:revenue_yoy_acceleration": "-6,0 puntos", "R:weighted_return": "14,0 %", "R:discount_rate": "10,0 %"}
    colors = {1: None, 2: "red", 3: "amber", 4: "green"}
    ans4 = {
        "headline": "La pista sigue abierta si mantiene la tracción {F1}.",
        "intro": "Vende software en la nube. Opera por suscripción. Escala con clientes globales.",
        "questions": {
            "2": {"text": "Las ventas se desaceleran {S:revenue_yoy_acceleration} {F1}. Conviene vigilar la tracción.", "tone": "negativo"},
            "3": {"text": "El balance aguanta un bache {F1}. La antítesis vigila el retorno.", "tone": "mixto"},
            "4": {"text": "La rentabilidad ponderada es {R:weighted_return} frente a {R:discount_rate}. Supera el listón.", "tone": "positivo"},
        },
    }
    assert W.check(ans4, vals, {"F1"}, colors, profile=prof) == []

    # 4. Reports (MD summary, MD detail, HTML page, HTML index) adapt to 4 questions and custom danger framing
    conn = db.connect(tmp_path / "g.db")
    run_dir = tmp_path / "2026-11-22_synthetic-growth"
    run_dir.mkdir()
    db.upsert(conn, "company", {"cik": "0009999999", "ticker": "GRWT", "name": "GROWTH CO", "sic": "7372", "industry": "BusEq"}, ["cik"])
    db.upsert(conn, "fast_run", {"run_dir": str(run_dir.resolve()), "strategy_id": "SYNTHETIC_GROWTH", "strategy_version": "1.0.0",
                                 "data_cutoff": "2026-11-22", "code_commit": "abc12345", "companyfacts_modified": "", "imported_at": "2026-11-27"}, ["run_dir"])
    rid = conn.execute("SELECT id FROM fast_run").fetchone()["id"]
    db.upsert(conn, "deep_selection", {"fast_run_id": rid, "cik": "0009999999", "rank": 1, "quality": 90.0, "valuation": 80.0, "combined": 85.0, "reason": "ok"}, ["fast_run_id", "cik"])
    conn.execute("INSERT INTO analysis (cik, fast_run_id, cutoff, stage, deep_config_version, inputs_key, code_commit, price, created_at, updated_at) "
                 "VALUES ('0009999999', ?, '2026-11-22', 'done', '3.0.0', 'kg', 'abc12345', 100.0, '2026-11-27', '2026-11-27')", (rid,))
    aid = conn.execute("SELECT id FROM analysis").fetchone()["id"]
    pol = V.Policy(0.10, 0.025, 5, 5)
    b = V.Base(revenue=1e9, margin=0.20, net_debt=-100e6, shares=10e6, price=100.0, as_of="2026-09-30")
    sc = {"bear": {"revenue_growth": 0.05, "fcf_margin": 0.15}, "base": {"revenue_growth": 0.12, "fcf_margin": 0.20},
          "bull": {"revenue_growth": 0.18, "fcf_margin": 0.24}}
    res = N.compute(sc, b, pol)
    N.store(conn, aid, sc, res, pol)
    res["base"] = {"revenue": b.revenue, "margin": b.margin, "reported_margin": 0.20, "as_of": b.as_of,
                   "net_margin_gap": 0.0, "share_change": 0.0, "shares": b.shares, "price": b.price}
    for k in ("bear", "base", "bull"):
        res["scenarios"][k].pop("rows", None)
    db.upsert(conn, "result", {"analysis_id": aid, "name": "numbers", "content": json.dumps(res)}, ["analysis_id", "name"])
    conn.execute("INSERT INTO signal VALUES (?,?,?,?,?,?)", (aid, "revenue_yoy_acceleration", -0.06, "2026-09-30", "freno", "red"))
    anti = {
        "premortem": "El crecimiento se frenó por saturación.",
        "growth_exhaustion_case": {"argument": "El gasto comercial subió más que las ventas.", "evidence": []},
        "objections": [],
    }
    db.upsert(conn, "argument", {"analysis_id": aid, "kind": "thesis", "llm_key": "k1", "content": base_thesis, "valid": 1, "errors": []}, ["analysis_id", "kind"])
    db.upsert(conn, "argument", {"analysis_id": aid, "kind": "antithesis", "llm_key": "k2", "content": anti, "valid": 1, "errors": []}, ["analysis_id", "kind"])
    conn.commit()

    fast = SimpleNamespace(run_dir=run_dir, strategy_id="SYNTHETIC_GROWTH", strategy_version="1.0.0", data_cutoff="2026-11-22",
                           get=lambda cik: (_ for _ in ()).throw(KeyError(cik)))
    d = R._load(conn, aid, profile=prof)
    txt = {"headline": "La pista sigue abierta.", "intro": "Motor cloud.", "q2": "Tracción vigilada.", "q3": "Balance sólido.", "q4": "Supera tasa."}

    md_sum = R.summary(d, fast, "detalle/GRWT.md", txt)
    assert "Riesgo de crecimiento agotado: alto" in md_sum
    assert "1 señales rojas de 2" in md_sum
    assert "4. " in md_sum and "5. " not in md_sum
    assert "trampa de valor" not in md_sum.lower()

    md_det = R.detail(conn, d, fast, txt)
    assert "El caso del agotamiento del crecimiento:" in md_det
    assert "Pérdida de tracción en ventas" in md_det
    assert "trampa de valor" not in md_det.lower()

    page = html_report.company_html(conn, d, fast, txt)
    assert "Riesgo crecimiento: alto (1 rojas de 2)" in page
    assert "¿Cuál es el motor de crecimiento?" in page
    assert "trampa de valor" not in page.lower()

    idx = html_report.index_html(conn, fast, profile=prof)
    assert "Preguntas 1–4" in idx
    assert "Riesgo crecimiento" in idx
    assert "trampa de valor" not in idx.lower()
