"""Round 3: colors of the value-trap list, coherence of the DCF, buybacks against the value, and the
text of the page (markers, stray numbers, tone against the color)."""
from src.deep import capital, numbers as N, signals as S, valuation as V, write as W
from src.deep.signals import Signal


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
    assert [S.risk_level(n) for n in (0, 1, 2, 3, 4, 7)] == ["bajo", "bajo", "moderado", "moderado", "alto", "alto"]


def test_buyback_above_the_base_value_is_one_flag():
    sigs = [Signal("buyback_price_to_price", 1.74, "2026-11-22", ""), Signal("capital_allocation_flags", 0.0, None, "sin indicios")]
    capital.buyback_against_value(sigs, price=217.71, base_value=413.0)      # paid 378.8 $ < 413 $: no flag
    assert sigs[1].value == 0 and abs(sigs[-1].value - 1.74 * 217.71 / 413) < 1e-9
    sigs = [Signal("buyback_price_to_price", 2.0, None, ""), Signal("capital_allocation_flags", 1.0, None, "deteriora fondo de comercio")]
    capital.buyback_against_value(sigs, price=100.0, base_value=150.0)       # paid 200 $ > 150 $
    S.checklist(sigs)
    assert sigs[1].value == 2 and sigs[1].color == "red" and "recompra caro" in sigs[1].detail


def test_coherence_is_not_measurable_with_little_reinvestment():
    pol = V.Policy(0.09, 0.025, 5, 5)
    scen = lambda: {k: {"sales_to_capital": x} for k, x in (("bear", 1.0), ("base", 3.0), ("bull", 9.0))}
    low = V.Base(100, 0.1, 0, 1, 1, reinvestment_rate=0.006, sales_to_capital=17.7)
    sc = scen()
    out = N.coherence(low, sc)
    assert not out["measurable"] and out["warnings"] == [] and sc["bull"]["sales_to_capital"] is None
    ok = V.Base(100, 0.1, 0, 1, 1, reinvestment_rate=0.05, sales_to_capital=2.0)
    assert N.coherence(ok, scen())["warnings"] == ["bull"]                   # 9 > 2 × 2


VALS = {"S:revenue_ttm_yoy": "6.3%", "R:base.implied_return": "14.6%", "R:discount_rate": "9.0%"}


def _answer(**over):
    q = {str(i): {"text": "La empresa crece {S:revenue_ttm_yoy} al año. Es un dato claro.", "tone": "mixto"} for i in range(1, 11)}
    q["1"] = {"text": "Vende calzado. Lo vende en tiendas. Lo vende en internet.", "tone": "neutro"}
    a = {"summary": "Uno. Dos. Tres.", "diagnosis": "El frenazo es temporal por la logística {F1}.", "questions": q}
    a.update(over)
    return a


def test_a_text_with_markers_only_passes():
    colors = {i: "amber" for i in range(1, 11)}
    assert W.check(_answer(), VALS, {"F1"}, colors) == []


def test_numbers_written_by_hand_and_unknown_markers_are_rejected():
    colors = {i: "amber" for i in range(1, 11)}
    a = _answer(summary="Crece un 6,3 % en 2026. Rinde {R:base.implied_return}. Cita {F9} y {R:nada}.")
    errs = W.check(a, VALS, {"F1"}, colors)
    assert any("6,3" in e for e in errs)
    assert any("{F9}" in e for e in errs) and any("{R:nada}" in e for e in errs)
    assert not any("2026" in e for e in errs)


def test_years_dates_and_documents_are_not_numbers_by_hand():
    assert W.stray_numbers("El 10-K de 2026, el 29 de enero de 2027, el 2026-10-29, el apartado 1A y el FY2027 T3") == []
    assert W.stray_numbers("unos 88 millones") == ["88"]


def test_tone_must_agree_with_the_color_of_python():
    colors = {i: "red" for i in range(1, 11)}
    a = _answer()
    a["questions"]["5"] = {"text": "Todo está bien. No hay motivo de preocupación.", "tone": "positivo"}
    errs = W.check(a, VALS, {"F1"}, colors)
    assert any(e.startswith("q5.tone") for e in errs) and any("todo está bien" in e for e in errs)


def test_sentence_counts_and_forbidden_words():
    colors = {i: "amber" for i in range(1, 11)}
    errs = W.check(_answer(summary="Una sola frase sin más.", diagnosis="Conviene comprar. Ya."), VALS, {"F1"}, colors)
    assert any(e.startswith("summary: tiene 1 frases") for e in errs)
    assert any("comprar" in e for e in errs) and any(e.startswith("diagnosis: tiene 2") for e in errs)


def test_fill_puts_python_values_and_links():
    out = W.fill("Crece {S:revenue_ttm_yoy} {F1}.", VALS, lambda k: f"([10-Q]({k}))")
    assert out == "Crece 6.3% ([10-Q](F1))."


def test_readable_segment_names():
    assert W.readable("UGGBrand Segment") == "UGG Brand"
    assert W.readable("Sales Channel Directly To Consumer") == "Directly To Consumer"
    assert W.readable("Hoka Brand Segment") == "Hoka Brand"
