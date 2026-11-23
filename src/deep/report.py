"""The DEEP report of one company: a one-page summary (red signals first) followed by the full thesis
and antithesis. Written to data/deep/<FAST run>/<TICKER>.md from what is stored in the database."""
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List

from src.deep import valuation as V
from src.deep.argue import fmt
from src.deep.config import load
from src.screening.config.settings import settings

LABELS = {
    "revenue_deceleration": "Frenazo de los ingresos",
    "forward_book_below_sales": "Cartera (RPO o ingresos diferidos) por debajo de las ventas",
    "gross_margin_falling": "Margen bruto cayendo",
    "growth_below_industry": "Crecimiento por debajo de su industria",
    "working_capital_bloat": "Cobros o inventario creciendo más que las ventas",
    "underinvestment": "Capex por debajo de la amortización o I+D en caída",
    "risk_text_changed": "Riesgos del 10-K (1A) muy reescritos",
    "leadership_or_auditor_change": "Salida de CEO/CFO o cambio de auditor",
}
ICON = {"red": "🔴", "amber": "🟠", "green": "🟢", None: "⚪"}
SCEN = {"bear": "Bajista", "base": "Normal", "bull": "Alcista"}
DISCLAIMER = ("*No es asesoramiento financiero. La empresa cumple los criterios de la estrategia; los valores son rangos "
              "estimados con supuestos explícitos y pueden no cumplirse. Toda inversión conlleva riesgo.*")


def _ev(ev: List[str]) -> str:
    return f" `[{', '.join(ev)}]`" if ev else ""


def write(conn: sqlite3.Connection, aid: int, fast) -> Path:
    a = conn.execute("SELECT a.*, c.ticker, c.name, c.industry FROM analysis a JOIN company c ON c.cik=a.cik WHERE a.id=?", (aid,)).fetchone()
    sel = conn.execute("SELECT * FROM deep_selection WHERE fast_run_id=? AND cik=?", (a["fast_run_id"], a["cik"])).fetchone()
    sig = {s["name"]: s for s in conn.execute("SELECT * FROM signal WHERE analysis_id=?", (aid,))}
    args = {r["kind"]: r for r in conn.execute("SELECT * FROM argument WHERE analysis_id=?", (aid,))}
    the = json.loads(args["thesis"]["content"]) if "thesis" in args else {}
    anti = json.loads(args["antithesis"]["content"]) if "antithesis" in args else {}
    scen = {s["name"]: s for s in conn.execute("SELECT * FROM scenario WHERE analysis_id=?", (aid,))}
    assum = {(r["scenario"], r["variable"]): r for r in conn.execute("SELECT * FROM assumption WHERE analysis_id=?", (aid,))}
    rules = conn.execute("SELECT * FROM invalidation WHERE analysis_id=?", (aid,)).fetchall()
    tests = load()["checklist"]["tests"]
    price = a["price"]
    L: List[str] = []
    L.append(f"# {a['ticker']} — {a['name']}")
    L.append(f"Corte {a['cutoff']} · estrategia {fast.strategy_id} {fast.strategy_version} · puesto {sel['rank']} en FAST "
             f"(calidad {sel['quality']:.0f}, valoración {sel['valuation']:.0f}) · industria {a['industry']} · precio {price:.2f} $\n")

    reds = sum(1 for t in tests.values() if sig.get(t["signal"]) and sig[t["signal"]]["color"] == "red")
    risk = "**riesgo alto de trampa de valor**" if reds >= load()["checklist"]["high_risk_reds"] else "riesgo de trampa no elevado según las señales"
    L.append(f"## Señales de pérdida de fuerza: {reds} rojas de {len(tests)} → {risk}\n")
    order = sorted(tests.items(), key=lambda kv: ["red", "amber", "green", None].index(sig[kv[1]["signal"]]["color"] if kv[1]["signal"] in sig else None))
    for name, t in order:
        s = sig.get(t["signal"])
        if s is None:
            L.append(f"- {ICON[None]} {LABELS[name]}: sin dato")
        else:
            L.append(f"- {ICON[s['color']]} {LABELS[name]}: {fmt(s['name'], s['value'])} — {s['detail']}")
    rd = sig.get("reverse_dcf_growth")
    if rd:
        L.append(f"\n**DCF inverso:** el precio descuenta un crecimiento anual de los ingresos del "
                 f"**{fmt('x', rd['value'])}** en los años 1-5 con el margen actual. "
                 f"Crecimiento de los últimos 12 meses: {fmt('x', sig['revenue_ttm_yoy']['value']) if 'revenue_ttm_yoy' in sig else 'sin dato'}.")

    if the:
        v = the.get("verdict", {})
        L.append(f"\n## Veredicto de la tesis: **{v.get('answer', '?')}**\n{v.get('why', '')}{_ev(v.get('evidence', []))}")
    if scen:
        L.append("\n## Escenarios (valor por acción; rango con tasa ±1 punto)\n")
        L.append("| Escenario | Prob. | Crecimiento años 1-5 | Margen FCF−SBC año 5 | Valor (bajo – medio – alto) | Frente al precio |")
        L.append("|---|---|---|---|---|---|")
        for k in ("bear", "base", "bull"):
            s = scen[k]
            g, m = assum[(k, "revenue_growth")]["value"], assum[(k, "fcf_margin")]["value"]
            L.append(f"| {SCEN[k]} | {s['probability']:.0%} | {g:.1%} | {m:.1%} | {s['value_low']:.0f} – {s['value_mid']:.0f} – "
                     f"{s['value_high']:.0f} $ | {s['value_mid'] / price - 1:+.0%} |")
        comp = V.comparison({k: scen[k]["value_mid"] for k in scen}, price, load()["valuation"]["scenario_probabilities"])
        L.append(f"\nAsimetría (media normal y alcista menos la caída bajista): **{comp['asymmetry']:+.0%}** · "
                 f"valor ponderado {comp['weighted_value']:.0f} $ ({comp['weighted_change']:+.0%}).")
    if rules:
        L.append("\n## Criterios de invalidación (los vigila `federales deep check`)\n")
        for r in rules:
            L.append(f"- `{r['metric']} {r['operator']} {r['threshold']:g}` durante {r['periods']} trimestres seguidos — "
                     f"{r['description']} (hoy: {r['status']})")
    for kind, label in (("thesis", "tesis"), ("antithesis", "antítesis")):
        if kind in args and not args[kind]["valid"]:
            L.append(f"\n> ⚠️ La {label} no pasó el validador: {'; '.join(json.loads(args[kind]['errors']))}")
    L.append("\n" + DISCLAIMER)

    L.append("\n---\n\n# Tesis completa\n")
    if the:
        L.append(the.get("summary", ""))
        L.append("\n### Por qué aparecen las señales\n")
        for e in the.get("signal_explanations", []):
            L.append(f"- **{e.get('signal')}** ({e.get('nature')}): {e.get('explanation')}{_ev(e.get('evidence', []))}")
        L.append("\n### Planes de la empresa para revertirlo\n")
        for p in the.get("reversal_plans", []):
            L.append(f"- {p.get('plan')} — creíble: **{p.get('credible')}**. {p.get('why')}{_ev(p.get('evidence', []))}")
        r = the.get("reverse_dcf_reading") or {}
        L.append(f"\n### Lo que descuenta el precio\n{r.get('text', '')}{_ev(r.get('evidence', []))}")
        L.append("\n### Escenarios\n")
        for k in ("bear", "base", "bull"):
            s = (the.get("scenarios") or {}).get(k, {})
            L.append(f"- **{SCEN[k]}:** {s.get('narrative', '')}{_ev(s.get('evidence', []))}")
        pp = the.get("probabilities_proposed") or {}
        if pp:
            L.append(f"\nProbabilidades que propone el LLM (solo informativas; se usan las fijas): bajista {pp.get('bear')}, "
                     f"normal {pp.get('base')}, alcista {pp.get('bull')}. {pp.get('basis', '')}")
    if anti:
        L.append("\n# Antítesis (pre-mortem)\n")
        L.append(anti.get("premortem", ""))
        vt = anti.get("value_trap_case") or {}
        L.append(f"\n**El caso de la trampa de valor:** {vt.get('argument', '')}{_ev(vt.get('evidence', []))}\n")
        for o in anti.get("objections", []):
            L.append(f"- {'**[material]** ' if o.get('material') else ''}{o.get('objection')} → **{o.get('resolution')}**: "
                     f"{o.get('response')}{_ev(o.get('evidence', []))}")
        adj = anti.get("bear_adjustment") or {}
        if adj.get("revenue_growth") is not None or adj.get("fcf_margin") is not None:
            L.append(f"\n**Ajuste del escenario bajista:** crecimiento {adj.get('revenue_growth')}, margen {adj.get('fcf_margin')}. "
                     f"{adj.get('why', '')}{_ev(adj.get('evidence', []))}")
    L.append("\n# Evidencia citada\n")
    cited = sorted({e for blob in (the, anti) for e in _all_ev(blob)}, key=lambda x: (x[0], int(x[1:]) if x[1:].isdigit() else 0))
    for e in cited:
        if e.startswith("F") and e[1:].isdigit():
            f = conn.execute("SELECT f.*, d.form, d.section, d.filed_at, d.url FROM fact f JOIN document d ON d.id=f.document_id "
                             "WHERE f.id=?", (int(e[1:]),)).fetchone()
            if f:
                L.append(f"- **{e}** [{f['form']} {f['section']}, {f['filed_at']}]({f['url']}) · {f['type']}: {f['statement']} — «{f['quote']}»")
        elif e.startswith("S:") and e[2:] in sig:
            s = sig[e[2:]]
            L.append(f"- **{e}** = {fmt(s['name'], s['value'])} — {s['detail']}")
    out = settings.DATA_DIR / "deep" / fast.run_dir.name / f"{a['ticker']}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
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
