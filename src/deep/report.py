"""The DEEP report of one company, from what is stored in the database:

- data/deep/<FAST run>/<TICKER>.md: one page (signals, verdict, the four scenarios, invalidation);
- data/deep/<FAST run>/detalle/<TICKER>.md: every signal, the full thesis and antithesis and the cited
  evidence with links to the SEC.
"""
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
SCEN = {"price": "Lo que descuenta el precio", "bear": "Bajista", "base": "Normal", "bull": "Alcista"}
RESOLUTION = {"bajista": "al escenario bajista", "riesgo": "riesgo que vigilar", "respondida": "respondida"}
DISCLAIMER = ("*No es asesoramiento financiero. La empresa cumple los criterios de la estrategia; los valores son rangos "
              "estimados con supuestos explícitos y pueden no cumplirse. Toda inversión conlleva riesgo.*")


def _ev(ev: List[str]) -> str:
    return f" `[{', '.join(ev)}]`" if ev else ""


def _load(conn: sqlite3.Connection, aid: int) -> Dict[str, Any]:
    a = conn.execute("SELECT a.*, c.ticker, c.name, c.industry FROM analysis a JOIN company c ON c.cik=a.cik WHERE a.id=?", (aid,)).fetchone()
    args = {r["kind"]: r for r in conn.execute("SELECT * FROM argument WHERE analysis_id=?", (aid,))}
    return {
        "a": a,
        "sel": conn.execute("SELECT * FROM deep_selection WHERE fast_run_id=? AND cik=?", (a["fast_run_id"], a["cik"])).fetchone(),
        "sig": {s["name"]: s for s in conn.execute("SELECT * FROM signal WHERE analysis_id=?", (aid,))},
        "args": args,
        "the": json.loads(args["thesis"]["content"]) if "thesis" in args else {},
        "anti": json.loads(args["antithesis"]["content"]) if "antithesis" in args else {},
        "news": json.loads(args["news"]["content"]) if "news" in args else {},
        "scen": {s["name"]: s for s in conn.execute("SELECT * FROM scenario WHERE analysis_id=?", (aid,))},
        "assum": {(r["scenario"], r["variable"]): r for r in conn.execute("SELECT * FROM assumption WHERE analysis_id=?", (aid,))},
        "rules": conn.execute("SELECT * FROM invalidation WHERE analysis_id=?", (aid,)).fetchall(),
    }


def _checklist(d) -> List[tuple]:
    """[(test name, signal row or None)] with the reds first."""
    order = ["red", "amber", "green", None]
    tests = load()["checklist"]["tests"]
    rows = [(name, d["sig"].get(t["signal"])) for name, t in tests.items()]
    return sorted(rows, key=lambda r: order.index(r[1]["color"] if r[1] else None))


def _scenario_table(d) -> List[str]:
    scen, assum, price = d["scen"], d["assum"], d["a"]["price"]
    L = ["| Escenario | Prob. | Crecimiento años 1-5 | Margen FCF−SBC año 5 | Valor por acción (tasa ±1 punto) | Frente al precio |",
         "|---|---|---|---|---|---|"]
    for k in ("price", "bear", "base", "bull"):
        if k not in scen:
            continue
        s = scen[k]
        g, m = assum[(k, "revenue_growth")]["value"], assum[(k, "fcf_margin")]["value"]
        prob = f"{s['probability']:.0%}" if s["probability"] is not None else "—"
        name = f"*{SCEN[k]}*" if k == "price" else SCEN[k]
        L.append(f"| {name} | {prob} | {g:.1%} | {m:.1%} | {s['value_low']:.0f} – **{s['value_mid']:.0f}** – "
                 f"{s['value_high']:.0f} $ | {s['value_mid'] / price - 1:+.0%} |")
    return L


def _invalid(d) -> List[str]:
    out = []
    for k in ("thesis", "antithesis"):
        if k in d["args"] and not d["args"][k]["valid"]:
            label = "tesis" if k == "thesis" else "antítesis"
            out.append(f"> ⚠️ La {label} no pasó el validador: {'; '.join(json.loads(d['args'][k]['errors']))}")
    return out


def summary(d, fast, detail_link: str) -> str:
    a, sel, sig, the, anti, scen = d["a"], d["sel"], d["sig"], d["the"], d["anti"], d["scen"]
    price = a["price"]
    rows = _checklist(d)
    reds = sum(1 for _, s in rows if s and s["color"] == "red")
    high = reds >= load()["checklist"]["high_risk_reds"]
    L = [f"# {a['ticker']} — {a['name']}",
         f"Corte {a['cutoff']} · {fast.strategy_id} {fast.strategy_version} · puesto {sel['rank']} en FAST "
         f"(calidad {sel['quality']:.0f}, valoración {sel['valuation']:.0f}) · industria {a['industry']} · precio {price:.2f} $\n",
         f"## Trampa de valor: {'**riesgo alto**' if high else 'riesgo no elevado'} ({reds} señales rojas de {len(rows)})\n"]
    for name, s in rows:
        if s and s["color"] in ("red", "amber"):
            L.append(f"- {ICON[s['color']]} **{LABELS[name]}**: {fmt(s['name'], s['value'])} — {s['detail']}")
    calm = [LABELS[n] for n, s in rows if not s or s["color"] not in ("red", "amber")]
    if calm:
        L.append(f"- 🟢 Sin alerta: {', '.join(c[0].lower() + c[1:] for c in calm)}.")
    if the:
        v = the.get("verdict", {})
        L.append(f"\n**Veredicto de la tesis: {v.get('answer', '?')}.** {v.get('headline') or ''}")
    if scen:
        L.append("\n## Escenarios\n")
        L += _scenario_table(d)
        comp = V.comparison({k: scen[k]["value_mid"] for k in ("bear", "base", "bull")}, price,
                            load()["valuation"]["scenario_probabilities"])
        L.append(f"\nAsimetría {comp['asymmetry']:+.0%} (media de normal y alcista menos la caída del bajista) · "
                 f"valor ponderado {comp['weighted_value']:.0f} $ ({comp['weighted_change']:+.0%}).")
        if (the.get("bear_vs_price") or {}).get("text"):
            L.append("El bajista vale más que el precio; la tesis explica por qué en el detalle.")
    if anti:
        objs = anti.get("objections", [])
        count = {r: sum(1 for o in objs if o.get("resolution") == r) for r in RESOLUTION}
        adj = anti.get("bear_adjustment") or {}
        moved = ("; el bajista baja a " + " y ".join(f"{lbl} {adj[k]:.1%}" for k, lbl in
                                                    (("revenue_growth", "crecimiento"), ("fcf_margin", "margen"))
                                                    if isinstance(adj.get(k), (int, float)))
                 if any(isinstance(adj.get(k), (int, float)) for k in ("revenue_growth", "fcf_margin")) else "")
        L.append(f"\n**Antítesis (pre-mortem):** {len(objs)} objeciones — "
                 + ", ".join(f"{n} {RESOLUTION[r]}" for r, n in count.items() if n) + moved + ".")
    if d["news"]:
        n = d["news"]
        L.append(f"\n**Prensa (contexto, no puntúa):** tono {n.get('overall', '?')} en {len(n.get('headlines', {}))} titulares. "
                 f"{n.get('summary', '')}")
    if d["rules"]:
        L.append("\n**Invalidación** (`federales deep check`): " + " · ".join(
            f"`{r['metric']} {r['operator']} {r['threshold']:g}` ×{r['periods']} ({r['status']})" for r in d["rules"]))
    L += [""] + _invalid(d)
    L.append(f"\nDetalle, tesis completa y evidencia: [{detail_link}]({detail_link})\n\n{DISCLAIMER}")
    return "\n".join(L) + "\n"


def detail(conn, d) -> str:
    a, sig, the, anti = d["a"], d["sig"], d["the"], d["anti"]
    L = [f"# {a['ticker']} — detalle del análisis (corte {a['cutoff']})\n", "## Lista de comprobación de la trampa de valor\n"]
    for name, s in _checklist(d):
        L.append(f"- {ICON[s['color'] if s else None]} {LABELS[name]}: "
                 + (f"{fmt(s['name'], s['value'])} — {s['detail']}" + (f" (dato a {s['as_of']})" if s["as_of"] else "") if s else "sin dato"))
    L.append("\n## Todas las señales\n\n| Señal | Valor | Fecha | Detalle |\n|---|---|---|---|")
    for s in sorted(sig.values(), key=lambda s: s["name"]):
        L.append(f"| {s['name']} | {fmt(s['name'], s['value'])} | {s['as_of'] or ''} | {s['detail']} |")
    if d["scen"]:
        L.append("\n## Escenarios\n")
        L += _scenario_table(d)
    if d["rules"]:
        L.append("\n## Criterios de invalidación\n")
        for r in d["rules"]:
            L.append(f"- `{r['metric']} {r['operator']} {r['threshold']:g}` durante {r['periods']} trimestres seguidos — "
                     f"{r['description']} (hoy: {r['status']})")
    L += [""] + _invalid(d)
    if the:
        v = the.get("verdict", {})
        L += ["\n# Tesis\n", the.get("summary", ""),
              f"\n**Veredicto: {v.get('answer', '?')}.** {v.get('why', '')}{_ev(v.get('evidence', []))}",
              "\n### Por qué aparecen las señales\n"]
        for e in the.get("signal_explanations", []):
            L.append(f"- **{e.get('signal')}** ({e.get('nature')}): {e.get('explanation')}{_ev(e.get('evidence', []))}")
        L.append("\n### Planes de la empresa para revertirlo\n")
        for p in the.get("reversal_plans", []):
            L.append(f"- {p.get('plan')} — creíble: **{p.get('credible')}**. {p.get('why')}{_ev(p.get('evidence', []))}")
        r = the.get("reverse_dcf_reading") or {}
        L.append(f"\n### Lo que descuenta el precio\n{r.get('text', '')}{_ev(r.get('evidence', []))}")
        b = the.get("bear_vs_price") or {}
        if b.get("text"):
            L.append(f"\n**Por qué el bajista vale más que el precio:** {b['text']}{_ev(b.get('evidence', []))}")
        L.append("\n### Escenarios\n")
        for k in ("bear", "base", "bull"):
            s = (the.get("scenarios") or {}).get(k, {})
            L.append(f"- **{SCEN[k]}:** {s.get('narrative', '')}{_ev(s.get('evidence', []))}")
        pp = the.get("probabilities_proposed") or {}
        if pp:
            L.append(f"\nProbabilidades que propone el LLM (solo informativas; se usan las fijas): bajista {pp.get('bear')}, "
                     f"normal {pp.get('base')}, alcista {pp.get('bull')}. {pp.get('basis', '')}")
    if anti:
        vt = anti.get("value_trap_case") or {}
        L += ["\n# Antítesis (pre-mortem)\n", anti.get("premortem", ""),
              f"\n**El caso de la trampa de valor:** {vt.get('argument', '')}{_ev(vt.get('evidence', []))}\n"]
        for o in anti.get("objections", []):
            L.append(f"- {'**[material]** ' if o.get('material') else ''}{o.get('objection')} → **{o.get('resolution')}**: "
                     f"{o.get('response')}{_ev(o.get('evidence', []))}")
        adj = anti.get("bear_adjustment") or {}
        if adj.get("revenue_growth") is not None or adj.get("fcf_margin") is not None:
            L.append(f"\n**Ajuste del escenario bajista:** crecimiento {adj.get('revenue_growth')}, margen {adj.get('fcf_margin')}. "
                     f"{adj.get('why', '')}{_ev(adj.get('evidence', []))}")
    if d["news"]:
        n = d["news"]
        L += ["\n# Prensa del último año (contexto; no entra en la tesis ni en los números)\n", n.get("summary", "")]
        for t in n.get("themes", []):
            heads = "; ".join(f"{h['date']} {h['headline']}" for h in (n["headlines"].get(i) for i in t.get("headlines", [])) if h)
            L.append(f"- **{t.get('theme')}** ({t.get('tone')}): {t.get('text', '')} — {heads}")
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
    L.append("\n" + DISCLAIMER)
    return "\n".join(L) + "\n"


def write(conn: sqlite3.Connection, aid: int, fast) -> Path:
    d = _load(conn, aid)
    folder = settings.DATA_DIR / "deep" / fast.run_dir.name
    ticker = d["a"]["ticker"]
    (folder / "detalle").mkdir(parents=True, exist_ok=True)
    (folder / "detalle" / f"{ticker}.md").write_text(detail(conn, d), encoding="utf-8")
    out = folder / f"{ticker}.md"
    out.write_text(summary(d, fast, f"detalle/{ticker}.md"), encoding="utf-8")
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
