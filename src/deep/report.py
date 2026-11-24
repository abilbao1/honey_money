"""The DEEP report of one company, built only from what is stored in the database (so the format can
change, for example to HTML in Phase 3, without touching the analysis):

- data/deep/<FAST run>/<TICKER>.md: one page. The diagnosis of the slowdown and the value-trap risk, a
  summary, the text of each of the ten questions with its color, and the table of scenarios. The texts
  are written by the model with markers and filled here with Python's numbers (write.py).
- data/deep/<FAST run>/detalle/<TICKER>.md: the same ten questions, each one opening with its text and
  followed by all its evidence.
"""
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.deep import write as W
from src.deep.argue import fmt
from src.deep.config import load
from src.deep.signals import risk_level
from src.screening.config.settings import settings

LABELS = {
    "revenue_deceleration": "Frenazo de los ingresos",
    "forward_book_below_sales": "Cartera (RPO o ingresos diferidos) por debajo de las ventas",
    "gross_margin_falling": "Margen bruto cayendo",
    "growth_below_industry": "Crecimiento por debajo de su industria",
    "working_capital_bloat": "Cobros o inventario creciendo más que las ventas",
    "underinvestment": "Capex por debajo de la amortización o I+D en caída",
    "risk_text_changed": "Riesgos del 10-K (1A) muy reescritos frente al universo",
    "leadership_or_auditor_change": "Relevo de CEO/CFO o cambio de auditor",
    "guidance_missed": "No cumple su guía",
    "capital_misallocation": "Recompra caro o deteriora fondo de comercio",
}
ICON = {"red": "🔴", "amber": "🟠", "green": "🟢", None: "⚪"}
SCEN = {"price": "Lo que descuenta el precio", "bear": "Bajista", "base": "Normal", "bull": "Alcista"}
RESOLUTION = {"bajista": "al escenario bajista", "riesgo": "riesgo que vigilar", "respondida": "respondida"}
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
VAR = {"revenue_growth": "crecimiento años 1-5", "fcf_margin": "margen del año 5", "discount_rate": "tasa de descuento",
       "terminal_growth": "crecimiento terminal"}
DISCLAIMER = ("*No es asesoramiento financiero. La empresa cumple los criterios de la estrategia; los valores son rangos "
              "estimados y las rentabilidades, rentabilidades implícitas estimadas, con supuestos explícitos que pueden no cumplirse. "
              "Toda inversión conlleva riesgo.*")


def _ev(ev: List[str]) -> str:
    return f" `[{', '.join(map(str, ev))}]`" if ev else ""


def _month(d: Optional[str]) -> str:
    return f"{MONTHS[int(d[5:7]) - 1]}-{d[:4]}" if d else "?"


def _fields(x) -> str:
    """A read datum in words: its values, amounts in millions."""
    f = json.loads(x["fields"]) if isinstance(x["fields"], str) else x["fields"]
    out = []
    for k, v in f.items():
        if v in (None, "", False):
            continue
        out.append(f"{v / 1e6:,.0f} M$" if k == "amount_usd" and isinstance(v, (int, float)) else str(v))
    return " · ".join(out)


def _pct(v: Optional[float], sign: bool = False) -> str:
    return "sin dato" if v is None else (f"{v:+.1%}" if sign else f"{v:.1%}")


def _load(conn: sqlite3.Connection, aid: int) -> Dict[str, Any]:
    a = conn.execute("SELECT a.*, c.ticker, c.name, c.industry, c.sic FROM analysis a JOIN company c ON c.cik=a.cik WHERE a.id=?", (aid,)).fetchone()
    args = {r["kind"]: r for r in conn.execute("SELECT * FROM argument WHERE analysis_id=?", (aid,))}
    res = {r["name"]: json.loads(r["content"]) for r in conn.execute("SELECT * FROM result WHERE analysis_id=?", (aid,))}
    rules = conn.execute("SELECT r.*, (SELECT status FROM rule_check k WHERE k.rule_id=r.id ORDER BY checked_at DESC LIMIT 1) status "
                         "FROM rule r WHERE analysis_id=? ORDER BY id", (aid,)).fetchall()
    proj: Dict[str, List[sqlite3.Row]] = {}
    for r in conn.execute("SELECT * FROM projection WHERE analysis_id=? ORDER BY scenario, year", (aid,)):
        proj.setdefault(r["scenario"], []).append(r)
    d = {
        "a": a, "args": args, "res": res, "rules": rules, "proj": proj,
        "sel": conn.execute("SELECT * FROM deep_selection WHERE fast_run_id=? AND cik=?", (a["fast_run_id"], a["cik"])).fetchone(),
        "sig": {s["name"]: s for s in conn.execute("SELECT * FROM signal WHERE analysis_id=?", (aid,))},
        "the": json.loads(args["thesis"]["content"]) if "thesis" in args else {},
        "anti": json.loads(args["antithesis"]["content"]) if "antithesis" in args else {},
        "news": json.loads(args["news"]["content"]) if "news" in args else {},
        "scen": {s["name"]: s for s in conn.execute("SELECT * FROM scenario WHERE analysis_id=?", (aid,))},
        "assum": {(r["scenario"], r["variable"]): r for r in conn.execute("SELECT * FROM assumption WHERE analysis_id=?", (aid,))},
        "data": conn.execute("SELECT x.*, d.form, d.section, d.filed_at, d.url FROM datum x JOIN document d ON d.id=x.document_id "
                             "WHERE x.verified=1 AND x.questionnaire_version=? AND d.cik=? AND d.filed_at<=? ORDER BY x.kind, d.filed_at",
                             (load()["reading"]["questionnaire_version"], a["cik"], a["cutoff"])).fetchall(),
        "narrative": {r["part"]: r for r in conn.execute("SELECT * FROM narrative WHERE analysis_id=?", (aid,))},
        "rank": W.rank(conn, a),
    }
    d["reds"] = _reds(d)
    d["risk_level"] = risk_level(d["reds"])
    return d


# ---------------------------------------------------------------------------
# Colors of the questions (rules in config/deep.json, question_colors and checklist)
# ---------------------------------------------------------------------------

def _checklist(d) -> List[tuple]:
    order = ["red", "amber", "green", None]
    tests = load()["checklist"]["tests"]
    rows = [(name, d["sig"].get(t["signal"])) for name, t in tests.items()]
    return sorted(rows, key=lambda r: order.index(r[1]["color"] if r[1] else None))


def _worst(colors: List[Optional[str]]) -> Optional[str]:
    for c in ("red", "amber", "green"):
        if c in colors:
            return c
    return None


def _tests_of(d, question: int) -> List[tuple]:
    var = load()["variables"]
    return [(n, s) for n, s in _checklist(d) if s and question in var.get(s["name"], {}).get("questions", [])]


def _return_color(r: Optional[float]) -> Optional[str]:
    if r is None:
        return None
    qc = load()["question_colors"]
    return ("green" if r > _rate() + qc["implied_return_green_above_rate_plus"]
            else "amber" if r > _rate() + qc["implied_return_amber_above_rate_plus"] else "red")


_RATE = {"v": 0.09}


def _rate() -> float:
    return _RATE["v"]


def _reds(d) -> int:
    return sum(1 for _, s in _checklist(d) if s and s["color"] == "red")


# ---------------------------------------------------------------------------
# The ten answers: (color, short answer for the page, detail lines)
# ---------------------------------------------------------------------------

def _segments(d) -> List[sqlite3.Row]:
    return sorted((s for n, s in d["sig"].items() if n.startswith("segment:")), key=lambda s: s["name"])


def q1(d):
    sig = d["sig"]
    segs = _segments(d)
    main = [s for s in segs if ":StatementBusinessSegments:" in s["name"] or ":ProductOrService:" in s["name"]][:3] or segs[:3]
    parts = [f"{W.readable(s['name'].split(':')[-1])} {fmt(s['name'], s['value'])}" for s in main]
    org = sig.get("organic_revenue_growth")
    short = (f"Ingresos de 12 meses {fmt('revenue_ttm', sig['revenue_ttm']['value']) if 'revenue_ttm' in sig else '?'}"
             + (f"; segmentos: {', '.join(parts)}" if parts else "")
             + (f"; crecimiento propio {fmt('x', org['value'])}" if org else "") + ".")
    lines = [f"- {s['name'].split(':', 1)[1]}: {fmt(s['name'], s['value'])} — {s['detail']}" for s in segs]
    for n in ("organic_revenue_growth", "acquisitions_to_fcf"):
        if n in sig:
            lines.append(f"- {n}: {fmt(n, sig[n]['value'])} — {sig[n]['detail']}")
    for kind, label in (("price_volume", "Precio y volumen"), ("supplier", "Proveedores"), ("acquired_revenue", "Aportación de las compradas")):
        for x in (x for x in d["data"] if x["kind"] == kind):
            lines.append(f"- {label} ([{x['form']} {x['filed_at']}]({x['url']})): {_fields(x)} — «{x['quote']}»")
    return None, short, lines


def q2(d, fast_rec):
    q = fast_rec.quality if fast_rec else d["sel"]["quality"]
    pillars = ", ".join(f"{k} {v:.0f}" for k, v in (fast_rec.pillars.items() if fast_rec else []) if v is not None)
    pen = [p.get("name") or p.get("id") for p in (fast_rec.penalties if fast_rec else [])]
    return ("amber" if pen else "green", f"Calidad FAST {q:.0f}" + (f" (pilares: {pillars})" if pillars else "")
            + (f"; penalizaciones: {', '.join(map(str, pen))}" if pen else "; sin penalizaciones") + ".", [])


def q3(d):
    sig, sel = d["sig"], d["sel"]
    ev, cap = sig.get("enterprise_value"), sig.get("market_cap")
    nb = d["res"].get("numbers", {}).get("base", {})
    y = nb.get("margin") * nb.get("revenue") / ev["value"] if ev and ev["value"] and nb.get("margin") is not None else None
    short = (f"Valoración FAST {sel['valuation']:.0f}; valor de empresa {fmt('enterprise_value', ev['value']) if ev else '?'} "
             f"(capitalización {fmt('market_cap', cap['value']) if cap else '?'} + deuda neta {fmt('net_debt', sig['net_debt']['value']) if 'net_debt' in sig else '?'})"
             + (f"; rentabilidad de caja (FCF − remuneración en acciones) / valor de empresa {y:.1%}" if y is not None else "") + ".")
    return "green", short, []


def q4(d):
    the, res = d["the"], d["res"].get("numbers", {})
    verdict = (the.get("verdict") or {}).get("answer")
    color = load()["thesis"]["verdicts"].get(verdict)
    rev = d["sig"].get("reverse_dcf_growth")
    mt = the.get("market_test") or []
    n_c, n_f = sum(m.get("verdict") == "contradice" for m in mt), sum(m.get("verdict") == "confirma" for m in mt)
    belief = (the.get("market_view") or {}).get("belief", "")
    short = (f"El precio descuenta un crecimiento de {fmt('reverse_dcf_growth', rev['value']) if rev else '?'} anual en 5 años. "
             f"{belief[:220]}{'…' if len(belief) > 220 else ''} Evidencia: {n_c} en contra y {n_f} a favor de lo que cree el mercado.")
    lines = [f"**Qué cree el mercado:** {belief}{_ev((the.get('market_view') or {}).get('evidence', []))}", ""]
    lines += [f"- **{m.get('verdict')}** — {m.get('claim')}: {m.get('text')}{_ev(m.get('evidence', []))}" for m in mt]
    by = res.get("reverse_by_rate") or {}
    if by:
        lines.append("\nCrecimiento que descuenta el precio según la tasa de descuento: "
                     + ", ".join(f"{float(r):.0%}: {_pct(g)}" for r, g in by.items()) + ".")
    r = the.get("reverse_dcf_reading") or {}
    if r:
        lines.append(f"\n{r.get('text', '')}{_ev(r.get('evidence', []))}")
    for n in ("risk_factors_change_percentile", "risk_factors_changed_share"):
        if n in d["sig"]:
            lines.append(f"- {n}: {fmt(n, d['sig'][n]['value'])} — {d['sig'][n]['detail']}")
    return color, short, lines


def q5(d):
    tests = [(n, s) for n, s in _checklist(d) if s]          # the whole value-trap list answers question 5
    reds = [LABELS[n] for n, s in tests if s["color"] == "red"]
    ambers = [LABELS[n] for n, s in tests if s["color"] == "amber"]
    color = {"alto": "red", "moderado": "amber"}.get(d["risk_level"], "amber" if reds or ambers else "green")
    moat = d["the"].get("moat") or {}
    br = d["res"].get("base_rates", {})
    react = br.get("reacceleration")
    short = (f"Riesgo de trampa {d['risk_level']}: {len(reds)} rojas de {len(load()['checklist']['tests'])}" + (f" ({', '.join(reds)})" if reds else "")
             + (f", ámbar: {', '.join(ambers)}" if ambers else "") + ". "
             + (f"Ventaja: {moat.get('type')} ({moat.get('strength')}). " if moat else "")
             + (f"De las empresas con su mismo frenazo ({react['bucket']}), el {react['share_above_10pct']:.0%} volvió a crecer más del 10 % anual en 3 años."
                if react and react.get("share_above_10pct") is not None else ""))
    lines = ["**Lista de comprobación de la trampa de valor**", ""]
    for name, s in _checklist(d):
        lines.append(f"- {ICON[s['color'] if s else None]} {LABELS[name]}: "
                     + (f"{fmt(s['name'], s['value'])} — {s['detail']}" + (f" (dato a {s['as_of']})" if s["as_of"] else "") if s else "sin dato")
                     + f" · regla: {W.rule_text(load()['checklist']['tests'][name])}")
    if moat:
        lines += ["", f"**Ventaja:** {moat.get('type')}, {moat.get('strength')}. {moat.get('why', '')}{_ev(moat.get('evidence', []))}"]
    for x in d["the"].get("disruption") or []:
        lines.append(f"- **Disrupción — {x.get('vector')}:** {x.get('text')}{_ev(x.get('evidence', []))}")
    lim = br.get("limits") or {}
    for k, label in (("growth", "crecimiento anual de 5 años"), ("margin", "cambio del margen en 5 años")):
        g = lim.get(k)
        if g:
            lines.append(f"- Tasa base de {label} (tramo {g['bucket']}, {g['n']} casos desde {load()['base_rates']['first_year']}): "
                         f"p25 {g['p25']:+.1%} · p50 {g['p50']:+.1%} · p75 {g['p75']:+.1%} · p90 {g['p90']:+.1%} · p97 {g['p97']:+.1%}. "
                         f"El {g['stopped']:.0%} de esos casos dejó de presentar informes antes de 5 años y no tiene resultado: "
                         f"la tasa base solo mira a las que sobrevivieron (sesgo de supervivencia).")
    for n in ("revenue_ttm_yoy", "revenue_yoy_acceleration", "gross_margin_vs_3y", "operating_margin_vs_3y", "gross_margin_vs_industry",
              "operating_margin_vs_industry", "fcf_margin_vs_industry", "forward_book_yoy",
              "forward_book_vs_revenue", "revenue_growth_vs_industry", "industry_book_to_revenue_change",
              "industry_inventory_to_revenue_change", "dso_days", "dio_days", "capex_to_da", "rnd_to_sales_change", "mdna_changed_share"):
        if n in d["sig"]:
            s = d["sig"][n]
            lines.append(f"- {n}: {fmt(n, s['value'])} — {s['detail']}")
    the = d["the"]
    if the.get("signal_explanations"):
        lines += ["", "**Por qué aparecen las señales (tesis)**"]
        lines += [f"- **{e.get('signal')}** ({e.get('nature')}): {e.get('explanation')}{_ev(e.get('evidence', []))}"
                  for e in the.get("signal_explanations", [])]
    if the.get("reversal_plans"):
        lines += ["", "**Planes de la empresa para revertirlo**"]
        lines += [f"- {p.get('plan')} — creíble: **{p.get('credible')}**. {p.get('why')}{_ev(p.get('evidence', []))}"
                  for p in the.get("reversal_plans", [])]
    return color, short, lines


def q6(d):
    sig = d["sig"]
    tests = _tests_of(d, 6)
    color = _worst([s["color"] for _, s in tests])
    lead, ins, gm, gc = (sig.get(n) for n in ("leadership_auditor_events", "insider_net_open_market", "guidance_miss_share", "guidance_checked"))
    bv = sig.get("buyback_price_to_value")
    short = "; ".join(x for x in [
        f"relevos: {lead['detail']}" if lead else None,
        f"directivos en mercado abierto {fmt('insider_net_open_market', ins['value'])}" if ins else None,
        f"recompra a {bv['value']:.2f} veces el valor del escenario normal" if bv else None,
        f"guía: {gm['detail'].split(':')[0]}" if gm else ("guía: " + gc["detail"] if gc else None),
    ] if x) + "."
    lines = [f"- {n}: {fmt(n, sig[n]['value'])} — {sig[n]['detail']}" for n in
             ("leadership_auditor_events", "insider_net_open_market", "activist_13d", "goodwill_impairment_share", "acquisitions_to_fcf",
              "share_count_change", "buyback_net_reduction", "buyback_price_to_price", "buyback_price_to_value", "capital_allocation_flags")
             if n in sig]
    checks = d["res"].get("guidance") or []
    if checks:
        lines += ["", "| Periodo | Métrica | Guía (última antes del cierre) | Real | Resultado |", "|---|---|---|---|---|"]
        for g in checks:
            unit = (lambda v: f"{v:.2f} $") if g["metric"] == "eps_gaap" else (lambda v: f"{v / 1e6:,.0f} M$")
            per = f"FY{g['fiscal_year']}" + ("" if g["fiscal_quarter"] == 0 else f" T{g['fiscal_quarter']}")
            lines.append(f"| {per} (cierra {g['end']}) | {'BPA GAAP' if g['metric'] == 'eps_gaap' else 'ingresos'} | "
                         f"{unit(g['low'])} – {unit(g['high'])} ([{g['issued']}]({g['url']})) | "
                         f"{unit(g['actual']) if g['actual'] is not None else 'aún sin dato'} | {g['result'] or '—'} |")
    return color, short, lines


def q7(d):
    sig, num = d["sig"], d["res"].get("numbers") or {}
    bb = num.get("bear_balance") or {}
    bear = d["scen"].get("bear")
    price = d["a"]["price"]
    adj = sig.get("adjusted_to_gaap_eps")
    cust = [c for c in (sig.get("customer_max_revenue_share"), sig.get("customer_max_receivables_share"))
            if c and c["value"] is not None and c["value"] >= 0.10]
    lits = [x for x in d["data"] if x["kind"] == "litigation"]
    fall = bear["value_mid"] / price - 1 if bear and price else None
    color = ("red" if bb and not bb.get("holds") else "amber" if (fall is not None and fall < 0) or cust else "green")
    hold = ("aguanta sin pedir prestado ni ampliar capital" if bb.get("holds") else
            f"le faltaría caja en {_month((bb.get('lowest') or {}).get('period_end'))}") if bb else "sin dato de balance"
    short = (f"Bajista {fall:+.0%} frente al precio; balance en el bajista: {hold}" if fall is not None else hold)
    short += (f"; {len(lits)} litigio(s) o contingencia(s) material(es)" if lits else "; sin litigios materiales en lo leído")
    short += (f"; BPA ajustado {adj['value']:.2f} veces el oficial" if adj else "")
    short += "".join(f"; {c['detail'].replace('One Customer', 'un cliente')}" for c in cust) + "."
    lines = []
    if bb:
        lines += [f"Caja inicial {bb['start_cash'] / 1e6:,.0f} M$; vencimientos de 5 años {bb['due_total'] / 1e6:,.0f} M$ ({bb['source']}).", "",
                  "| Año | Vence | Flujo del bajista (FCF − SBC) | Caja al final |", "|---|---|---|---|"]
        lines += [f"| {_month(r['period_end'])} | {r['due'] / 1e6:,.0f} M$ | {r['cash_flow'] / 1e6:,.0f} M$ | {r['cash'] / 1e6:,.0f} M$ |"
                  for r in bb["path"]]
    for x in lits:
        lines.append(f"- **Litigio o contingencia** ([{x['form']} {x['section']} {x['filed_at']}]({x['url']})): {_fields(x)} — «{x['quote']}»")
    for n in ("adjusted_to_gaap_eps", "customer_max_revenue_share", "customer_max_receivables_share", "working_capital_vs_sales", "dso_days", "dio_days"):
        if n in sig:
            lines.append(f"- {n}: {fmt(n, sig[n]['value'])} — {sig[n]['detail']}")
    return color, short, lines


def _scenario_table(d) -> List[str]:
    num = d["res"].get("numbers") or {}
    sc, proj, price = num.get("scenarios") or {}, d["proj"], d["a"]["price"]
    rows0 = proj.get("base") or []
    span = f"{_month(rows0[0]['period_end'])} a {_month(rows0[4]['period_end'])}" if len(rows0) >= 5 else "años 1-5"
    L = [f"| Escenario | Prob. | Crecimiento anual compuesto ({span}) | Ingresos del año 5 | Margen FCF−SBC año 5 | "
         f"Valor por acción (tasa ±1) | Frente al precio | BPA año 1 | PER hoy / que justifica el valor | Rentabilidad anual implícita |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    by = num.get("reverse_by_rate") or {}
    if "price" in sc:
        gs = " / ".join(_pct(g) for g in by.values())
        rates = "/".join(f"{float(r) * 100:.0f}" for r in by)
        L.append(f"| *{SCEN['price']}* | — | {gs} (tasa {rates} %) | — | {sc['price']['fcf_margin']:.1%} | **{price:.0f} $** (el precio) | — | — | — | "
                 f"{_pct(num['policy']['discount_rate'])} |")
    for k in ("bear", "base", "bull"):
        if k not in sc:
            continue
        x, s = sc[k], d["scen"][k]
        r = proj.get(k) or []
        rev5 = f"{r[4]['revenue'] / 1e6:,.0f} M$" if len(r) >= 5 else "?"
        eps1 = f"{r[0]['eps']:.2f} $" if r and r[0]["eps"] is not None else "sin dato"
        pe = (f"{x['pe_today']:.1f} / {x['pe_justified']:.1f}" if x.get("pe_today") else "—")
        L.append(f"| {SCEN[k]} | {x['probability']:.0%} | {x['revenue_growth']:.1%} | {rev5} | {x['fcf_margin']:.1%} | "
                 f"{s['value_low']:.0f} – **{s['value_mid']:.0f}** – {s['value_high']:.0f} $ | {s['value_mid'] / price - 1:+.0%} | {eps1} | {pe} | "
                 f"{_pct(x.get('implied_return'))} |")
    return L


def q8(d):
    num = d["res"].get("numbers") or {}
    sc = num.get("scenarios") or {}
    base_r = (sc.get("base") or {}).get("implied_return")
    color = _return_color(base_r)
    sens = num.get("sensitivity") or []
    drivers = load()["valuation"]["sensitivity_drivers"]
    top = next((s for s in sens if s["variable"] in drivers), None)
    coh = num.get("coherence") or {}
    dates = d["res"].get("dates") or []
    short = (f"Rentabilidad anual implícita: bajista {_pct((sc.get('bear') or {}).get('implied_return'))}, normal {_pct(base_r)}, "
             f"alcista {_pct((sc.get('bull') or {}).get('implied_return'))}"
             + (f"; lo que más mueve el valor: {VAR[top['variable']]} (±{top['step'] * 100:.0f} puntos → ±{top['effect']:.0%})" if top else "")
             + (f"; aviso de coherencia en: {', '.join(SCEN[k] for k in coh['warnings'])}" if coh.get("warnings") else "")
             + (f"; próxima fecha: {dates[0]['date']} {dates[0]['event']}" if dates else "") + ".")
    lines = []
    if sens:
        lines += ["**Sensibilidad del escenario normal** (cada supuesto por separado; «de qué depende» compara solo crecimiento y margen, "
                  "porque las dos tasas son iguales para todas las empresas)", "",
                  "| Supuesto | Paso | Valor si baja | Valor si sube | Efecto máximo |", "|---|---|---|---|---|"]
        lines += [f"| {VAR[s['variable']]} | ±{s['step'] * 100:.0f} puntos | {s['down']:.0f} $ | {s['up']:.0f} $ | ±{s['effect']:.0%} |" for s in sens]
    if coh:
        h = coh.get("historical_sales_to_capital")
        lines += ["", "**Coherencia del DCF** (ingresos ganados por cada dólar reinvertido)", ""]
        if not coh.get("measurable"):
            lines.append(f"- No medible: la empresa reinvierte en neto el {_pct(coh.get('reinvestment_rate'))} de sus ingresos (media de 3 años), "
                         f"por debajo del {_pct(coh.get('min_reinvestment_rate'))} que hace falta para que la cifra signifique algo. "
                         "No se puede comprobar si el crecimiento de los escenarios exige más inversión.")
        else:
            lines.append(f"- Histórico de 3 años: {h:.2f} $ de ingresos por dólar reinvertido (reinversión {_pct(coh.get('reinvestment_rate'))} de los ingresos).")
            lines += [f"- {SCEN[k]}: {sc[k]['sales_to_capital']:.2f} $ por dólar"
                      + (" ⚠️ crece casi «gratis»: más del " + f"{coh['limit_ratio']:.0f}" + " × lo histórico" if k in coh.get("warnings", []) else "")
                      for k in ("bear", "base", "bull") if sc.get(k, {}).get("sales_to_capital") is not None]
    gc = num.get("guidance_contrast")
    if gc:
        g = gc["guidance"]
        lines += ["", f"**BPA del primer año frente a la guía:** guía de BPA GAAP de FY{g['fiscal_year']} (cierra {g['end']}): "
                  f"{g['low']:.2f} – {g['high']:.2f} $; BPA del año 1 de la proyección (cierra {gc['year1_end']}): "
                  + ", ".join(f"{SCEN[k]} {v:.2f} $" for k, v in gc["eps"].items() if v is not None) + "."]
    for k in ("bear", "base", "bull"):
        r = d["proj"].get(k) or []
        if r:
            lines += ["", f"**Proyección año a año — {SCEN[k]}**", "",
                      "| Año (cierre) | Crecimiento | Ingresos | Margen FCF−SBC | Flujo | Margen neto | Acciones | BPA |", "|---|---|---|---|---|---|---|---|"]
            lines += [f"| {_month(x['period_end'])} | {x['growth']:.1%} | {x['revenue'] / 1e6:,.0f} M$ | {x['fcf_margin']:.1%} | {x['cash_flow'] / 1e6:,.0f} M$ | "
                      f"{_pct(x['net_margin'])} | {x['shares'] / 1e6:,.1f} M | {x['eps']:.2f} $ |" if x["eps"] is not None else
                      f"| {_month(x['period_end'])} | {x['growth']:.1%} | {x['revenue'] / 1e6:,.0f} M$ | {x['fcf_margin']:.1%} | {x['cash_flow'] / 1e6:,.0f} M$ | — | — | — |"
                      for x in r]
    nb = num.get("base") or {}
    if nb:
        lines.append(f"\nBPA: margen neto = margen de caja del escenario {nb['net_margin_gap']:+.1%} (mediana de 3 años de la diferencia); "
                     f"acciones {nb['share_change']:+.1%} al año (ritmo de 3 años con tope {load()['valuation']['share_change_bounds']})."
                     if nb.get("net_margin_gap") is not None else "\nBPA: sin la diferencia histórica entre margen neto y de caja.")
    if dates:
        lines += ["", "**Fechas que pueden mover el precio** (de lo leído)", ""]
        lines += [f"- {x['date']}: {x['event']} — «{x['quote']}»" for x in dates]
    pct = num.get("base_rate_percentiles") or {}
    flagged = [(k, v) for k, vs in pct.items() for v in vs]
    if flagged:
        lines += ["", "**Supuestos por encima de las tasas base**"]
        for k, (var, p, level) in flagged:
            j = ((d["the"].get("base_rate_justification") or {}).get(k) or {})
            lines.append(f"- {SCEN[k]}, {VAR.get(var, var)}: percentil {p:.0%} ({'rechazado' if level == 'reject' else 'justificado'}). "
                         f"{j.get('text', '')}{_ev(j.get('evidence', []))}")
    return color, short, lines


def q9(d):
    inv = [r for r in d["rules"] if r["kind"] == "invalidation"]
    sp = {k: [r for r in d["rules"] if r["kind"] == k] for k in ("bear", "base", "bull")}
    trig = [r for r in inv if r["status"] == "TRIGGERED"]
    share = {k: sum(r["status"] == "TRIGGERED" for r in v) / len(v) for k, v in sp.items() if v}
    best = max(share.values(), default=0)
    top = [k for k, v in share.items() if v == best]
    heading = top[0] if best > 0 and len(top) == 1 else None
    color = "red" if trig else "amber" if heading == "bear" else "green"
    short = (f"{len(inv)} criterios de invalidación ({len(trig)} activados); señales por escenario: "
             + ", ".join(f"{SCEN[k].lower()} {sum(r['status'] == 'TRIGGERED' for r in v)}/{len(v)}" for k, v in sp.items() if v)
             + (f" → va hacia el {SCEN[heading].lower()}" if heading else " → sin dirección clara") + ". `federales deep check` lo recalcula.")
    lines = []
    for title, rs in [("Criterios de invalidación", inv)] + [(f"Señales del escenario {SCEN[k].lower()}", v) for k, v in sp.items()]:
        if rs:
            lines += ["", f"**{title}**"]
            lines += [f"- `{r['metric']} {r['operator']} {r['threshold']:g}` durante {r['periods']} trimestres — {r['description']} "
                      f"(hoy: {r['status'] or 'sin comprobar'})" for r in rs]
    return color, short, lines


def q10(d):
    num = d["res"].get("numbers") or {}
    w = num.get("weighted_return")
    comp = num.get("comparison") or {}
    color = _return_color(w)
    pos, n = d["rank"]
    short = (f"Rentabilidad anual implícita ponderada {_pct(w)} frente a una tasa exigida del {_pct((num.get('policy') or {}).get('discount_rate'))}"
             + (f"; puesto {pos} de {n} entre las analizadas en el mismo corte" if pos else "")
             + f"; asimetría {comp.get('asymmetry', 0):+.0%}; valor ponderado {comp.get('weighted_value', 0):.0f} $ "
             f"({comp.get('weighted_change', 0):+.0%}).") if num else "Sin escenarios."
    return color, short, []


def fast_record(d, fast):
    try:
        return fast.get(d["a"]["cik"])
    except KeyError:
        return None


def answers(d, fast):
    """[(color, Python's one-line data, evidence lines)] of the ten questions."""
    pol = (d["res"].get("numbers") or {}).get("policy") or {}
    _RATE["v"] = pol.get("discount_rate", 0.09)
    return [q1(d), q2(d, fast_record(d, fast)), q3(d), q4(d), q5(d), q6(d), q7(d), q8(d), q9(d), q10(d)]


def _invalid(d) -> List[str]:
    out = []
    for k, label in (("thesis", "tesis"), ("antithesis", "antítesis")):
        if k in d["args"] and not d["args"][k]["valid"]:
            out.append(f"> ⚠️ La {label} no pasó el validador: {'; '.join(json.loads(d['args'][k]['errors']))}")
    if d["narrative"] and not all(r["valid"] for r in d["narrative"].values()):
        out.append("> ⚠️ El texto redactado no pasó el validador.")
    return out


def _cite(conn: sqlite3.Connection):
    """{F<n>} or {D<n>} → a link to its document."""
    def one(k: str) -> str:
        table = "fact" if k[0] == "F" else "datum"
        r = conn.execute(f"SELECT d.form, d.filed_at, d.url FROM {table} x JOIN document d ON d.id=x.document_id WHERE x.id=?",
                         (int(k[1:]),)).fetchone()
        return f"([{r['form']}, {_month(r['filed_at'])}]({r['url']}))" if r else f"[{k}?]"
    return one


def texts(conn: sqlite3.Connection, d, fast) -> Dict[str, str]:
    """The narrative of the analysis filled with today's values (the rank among the analysed companies
    can change); the filled text is stored next to its template."""
    if not d["narrative"]:
        return {}
    vals = W.values(conn, d, fast_record(d, fast))
    cite = _cite(conn)
    out = {part: W.fill(r["template"], vals, cite) for part, r in d["narrative"].items()}
    for part, text in out.items():
        conn.execute("UPDATE narrative SET text=? WHERE analysis_id=? AND part=?", (text, d["a"]["id"], part))
    conn.commit()
    return out


def _icon(i: int, color: Optional[str]) -> str:
    return "" if i in load()["question_colors"]["uncolored"] else ICON[color] + " "


def summary(d, fast, detail_link: str, text: Dict[str, str]) -> str:
    a, sel, the = d["a"], d["sel"], d["the"]
    qs = load()["questions"]
    v = the.get("verdict", {})
    n = len(load()["checklist"]["tests"])
    L = [f"# {a['ticker']} — {a['name']}",
         f"Corte {a['cutoff']} · {fast.strategy_id} {fast.strategy_version} · puesto {sel['rank']} en FAST · precio {a['price']:.2f} $\n",
         f"**Diagnóstico del frenazo: {v.get('answer', '?')}.** {text.get('diagnosis', '*(texto pendiente)*')}  ",
         f"**Riesgo de trampa de valor: {d['risk_level']}** ({d['reds']} señales rojas de {n}).\n"]
    if text.get("summary"):
        L += [text["summary"], ""]
    for i, (color, short, _) in enumerate(answers(d, fast), start=1):
        L.append(f"{i}. {_icon(i, color)}**{qs[str(i)]}** {text.get(f'q{i}', short)}")
    L += ["", "## Escenarios", ""] + _scenario_table(d)
    L += [""] + _invalid(d)
    L.append(f"\nDetalle por pregunta, con toda la evidencia: [{detail_link}]({detail_link})\n\n{DISCLAIMER}")
    return "\n".join(L) + "\n"


def detail(conn, d, fast, text: Dict[str, str]) -> str:
    a, the, anti = d["a"], d["the"], d["anti"]
    qs = load()["questions"]
    L = [f"# {a['ticker']} — detalle del análisis (corte {a['cutoff']})\n",
         f"Análisis {a['id']} · configuración {a['deep_config_version']} · código {str(a['code_commit'])[:8]} · huella de entradas {a['inputs_key']}\n"]
    L += _invalid(d)
    v = the.get("verdict", {})
    L += [f"**Diagnóstico del frenazo: {v.get('answer', '?')}.** {text.get('diagnosis', '')}  ",
          f"**Riesgo de trampa de valor: {d['risk_level']}** ({d['reds']} señales rojas de {len(load()['checklist']['tests'])}).\n"]
    if text.get("summary"):
        L.append(text["summary"])
    price = a["price"]
    for i, (color, short, lines) in enumerate(answers(d, fast), start=1):
        L += [f"\n## {i}. {_icon(i, color)}{qs[str(i)]}\n"]
        if text.get(f"q{i}"):
            L += [text[f"q{i}"], ""]
        L += [f"**Datos (Python):** {short}", ""] + lines
        if i == 4 and the:
            L += ["", "**Tesis del analista**", "", the.get("summary", ""),
                  f"\n**Diagnóstico: {v.get('answer', '?')}.** {v.get('why', '')}{_ev(v.get('evidence', []))}"]
        if i == 8:
            L += ["", "**Escenarios**", ""] + _scenario_table(d)
            for k in ("bear", "base", "bull"):
                s = (the.get("scenarios") or {}).get(k, {})
                L.append(f"- **{SCEN[k]}:** {s.get('narrative', '')}{_ev(s.get('evidence', []))}")
            b, bear = the.get("bear_vs_price") or {}, ((d["res"].get("numbers") or {}).get("scenarios") or {}).get("bear") or {}
            own = (the.get("scenarios") or {}).get("bear") or {}
            same = bear and all(abs(float(own.get(k, 1e9)) - bear[k]) < 1e-9 for k in ("revenue_growth", "fcf_margin"))
            if b.get("text") and same and d["scen"]["bear"]["value_mid"] > price:      # the thesis's text is about its own bear
                L.append(f"\n**Por qué el bajista vale más que el precio:** {b['text']}{_ev(b.get('evidence', []))}")
            pp = the.get("probabilities_proposed") or {}
            if pp:
                L.append(f"\nProbabilidades que propone el LLM (solo informativas; se usan las fijas): bajista {pp.get('bear')}, "
                         f"normal {pp.get('base')}, alcista {pp.get('bull')}. {pp.get('basis', '')}")
        if i == 7 and anti:
            vt = anti.get("value_trap_case") or {}
            L += ["", "**Antítesis (pre-mortem)**", "", anti.get("premortem", ""),
                  f"\n**El caso de la trampa de valor:** {vt.get('argument', '')}{_ev(vt.get('evidence', []))}\n"]
            for o in anti.get("objections", []):
                L.append(f"- {'**[material]** ' if o.get('material') else ''}{o.get('objection')} → **{o.get('resolution')}**: "
                         f"{o.get('response')}{_ev(o.get('evidence', []))}")
            adj = anti.get("bear_adjustment") or {}
            if adj.get("revenue_growth") is not None or adj.get("fcf_margin") is not None:
                L.append(f"\n**Ajuste del escenario bajista:** crecimiento {adj.get('revenue_growth')}, margen {adj.get('fcf_margin')}. "
                         f"{adj.get('why', '')}{_ev(adj.get('evidence', []))}")
        if i == 4 and d["news"]:
            n = d["news"]
            L += ["", f"**Prensa del último año** (contexto; tono {n.get('overall', '?')} en {len(n.get('headlines', {}))} titulares)", "",
                  n.get("summary", "")]
            for t in n.get("themes", []):
                heads = "; ".join(f"{h['date']} {h['headline']}" for h in (n["headlines"].get(x) for x in t.get("headlines", [])) if h)
                L.append(f"- **{t.get('theme')}** ({t.get('tone')}): {t.get('text', '')} — {heads}")
    offs = d["res"].get("one_offs") or {}
    if offs.get("items"):
        L += ["", "## Extraordinarios quitados del margen de partida", ""]
        L += [f"- {i['concept']}: {'+' if i['amount'] > 0 else '−'}{abs(i['amount']) / 1e6:,.0f} M$ al margen ({i['months']} meses a {i['end']}, "
              f"[{i['form']}]({i['url']})) — «{i['quote']}»"
              for i in offs["items"]]
    L.append("\n## Evidencia citada\n")
    narr = " ".join(r["template"] or "" for r in d["narrative"].values())
    cited = {e for blob in (the, anti) for e in _all_ev(blob)} | {m.group(1) for m in W.MARKER.finditer(narr) if m.group(1)[0] in "FD" and "." not in m.group(1)}
    for e in sorted(cited, key=lambda x: (x[0], int(x[1:]) if x[1:].isdigit() else 0)):
        if e[0] in "FD" and e[1:].isdigit():
            table = "fact" if e[0] == "F" else "datum"
            f = conn.execute(f"SELECT f.*, d.form, d.section, d.filed_at, d.url FROM {table} f JOIN document d ON d.id=f.document_id "
                             "WHERE f.id=?", (int(e[1:]),)).fetchone()
            if f:
                what = f["statement"] if e[0] == "F" else f"{f['kind']}: {_fields(f)}"
                L.append(f"- **{e}** [{f['form']} {f['section']}, {f['filed_at']}]({f['url']}): {what} — «{f['quote']}»")
        elif e.startswith("S:") and e[2:] in d["sig"]:
            s = d["sig"][e[2:]]
            L.append(f"- **{e}** = {fmt(s['name'], s['value'])} — {s['detail']}")
    L.append("\n" + DISCLAIMER)
    return "\n".join(L) + "\n"


def write(conn: sqlite3.Connection, aid: int, fast) -> Path:
    d = _load(conn, aid)
    text = texts(conn, d, fast)
    folder = settings.DATA_DIR / "deep" / fast.run_dir.name
    ticker = d["a"]["ticker"]
    (folder / "detalle").mkdir(parents=True, exist_ok=True)
    (folder / "detalle" / f"{ticker}.md").write_text(detail(conn, d, fast, text), encoding="utf-8")
    out = folder / f"{ticker}.md"
    out.write_text(summary(d, fast, f"detalle/{ticker}.md", text), encoding="utf-8")
    return out


def _all_ev(node: Any):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "evidence" and isinstance(v, list):
                yield from (str(x) for x in v)
            else:
                yield from _all_ev(v)
    elif isinstance(node, list):
        for v in node:
            yield from _all_ev(v)
