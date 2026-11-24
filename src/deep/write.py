"""The text of the page: the model writes it, Python puts the numbers.

At the end of an analysis, one request per company gives the model, question by question, every datum
with its marker ({S:<signal>}, {R:<result>}, {D<n>.<field>}), its value already formatted in Spanish
by Python, its reference (industry median, its own history, percentile in the universe, the rule and
the color Python gave it) and the citations it may use ({F<n>}, {D<n>}). The model returns:
- `headline`: the thesis in one sentence (from question 4);
- `intro`: one opening paragraph joining question 1 (what the business is) and the summary;
- `questions` 2 to 10 (2-4 sentences each; question 5 includes the slowdown diagnosis only when the
  slowdown signal is amber or red).

Python then rejects (and asks again once):
- a marker that does not exist or a fact that is not in the evidence;
- any number written by hand outside a marker (years, dates and document names excepted);
- a tone that contradicts the color of the question (a red question cannot conclude that all is well);
- texts too short or too long, slowdown diagnosis in the header or when there is no slowdown, and
  the words the tool never uses («comprar», «vender»).

The text with markers and the filled text are stored in `narrative`, apart from the data.
"""
import json
import re
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

from src.db import upsert
from src.deep import base_rates as BR
from src.deep import fmt as F
from src.deep.argue import ask_valid
from src.deep.config import load, prompt, strategy_config

MARKER = re.compile(r"\{((?:S:|R:)[^{}]+|[FD]\d+(?:\.[a-z_]+)?)\}")
MONTHS_ES = "enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre"
ALLOWED = [
    r"\b(?:19|20)\d{2}-\d{2}-\d{2}\b",                                  # ISO dates
    rf"\b\d{{1,2}} de (?:{MONTHS_ES})(?: de (?:19|20)\d{{2}})?",           # 29 de enero (de 2027)
    r"\b(?:ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)-(?:19|20)\d{2}\b",
    r"\bFY ?(?:19|20)\d{2}\b", r"\b(?:19|20)\d{2}\b",                     # years
    r"\b(?:10-K|10-Q|8-K|13D|13G|1A|Form 4|S-1|20-F)\b",                  # documents
    r"\bT[1-4]\b", r"\bQ[1-4]\b",                                         # quarters
    r"\b[A-Z][A-Za-z]{0,3}\d{1,4}[A-Za-z]?\b",                            # product/model codes (H200, GB300, A100, RTX50)
]
DIGIT = re.compile(r"\d")
SENTENCE = re.compile(r"[.!?…](?=\s+[«\"(¿¡]?[A-ZÁÉÍÓÚÑ0-9{]|\s*$)")
SCEN = {"bear": "bajista", "base": "normal", "bull": "alcista"}


def slowdown_color(d: Dict[str, Any]) -> Optional[str]:
    sig_name = load()["checklist"]["tests"]["revenue_deceleration"]["signal"]
    s = (d.get("sig") or {}).get(sig_name)
    return s["color"] if s else None


def has_slowdown(d: Dict[str, Any]) -> bool:
    return slowdown_color(d) in ("red", "amber")


# ---------------------------------------------------------------------------
# Values behind the markers (all computed and formatted in Spanish by Python)
# ---------------------------------------------------------------------------

def rank(conn: sqlite3.Connection, a: sqlite3.Row) -> Tuple[Optional[int], int]:
    """Place of the company by weighted implied return among the current (latest finished) analyses of
    the same FAST run, this one included."""
    best: Dict[str, float] = {}
    rows = conn.execute("SELECT a.id, a.cik, r.content FROM analysis a JOIN result r ON r.analysis_id=a.id AND r.name='numbers' "
                        "WHERE a.fast_run_id=? AND (a.stage='done' OR a.id=?) ORDER BY a.id", (a["fast_run_id"], a["id"])).fetchall()
    for r in rows:
        w = json.loads(r["content"]).get("weighted_return")
        if w is not None and (r["cik"] != a["cik"] or r["id"] == a["id"]):
            best[r["cik"]] = w                                   # the latest analysis of each company wins
    own = best.get(a["cik"])
    if own is None:
        return None, len(best)
    return 1 + sum(v > own for v in best.values()), len(best)


def values(conn: sqlite3.Connection, d: Dict[str, Any], fast_rec) -> Dict[str, str]:
    """{marker: formatted value in Spanish} of one analysis."""
    out: Dict[str, str] = {}

    def put(k: str, v: Optional[str]) -> None:
        if v is not None:
            out[k] = v

    for name, s in d["sig"].items():
        put(f"S:{name}", F.signal_value(name, s["value"]) if s["value"] is not None else None)
    num, a = d["res"].get("numbers") or {}, d["a"]
    price = a["price"]
    put("R:price", F.price(price))
    pol = num.get("policy") or {}
    put("R:discount_rate", F.pct(pol.get("discount_rate")))
    put("R:terminal_growth", F.pct(pol.get("terminal_growth")))
    nb = num.get("base") or {}
    put("R:start_margin", F.pct(nb.get("margin")))
    put("R:reported_margin", F.pct(nb.get("reported_margin")))
    put("R:net_margin_gap", F.pts(nb.get("net_margin_gap"), 1, True))
    put("R:share_change_used", F.pct(nb.get("share_change"), 1, True))
    put("R:run_rate_rev", F.usd(nb.get("run_rate_revenue")))
    if "revenue_run_rate_growth" in d["sig"] and d["sig"]["revenue_run_rate_growth"]["value"] is not None:
        put("R:run_rate_growth", F.pct(d["sig"]["revenue_run_rate_growth"]["value"], 1, True))
    if "maintenance_fcf_margin_ttm" in d["sig"] and d["sig"]["maintenance_fcf_margin_ttm"]["value"] is not None:
        put("R:maintenance_fcf_margin", F.pct(d["sig"]["maintenance_fcf_margin_ttm"]["value"]))
    if "no_growth_value_per_share" in d["sig"] and d["sig"]["no_growth_value_per_share"]["value"] is not None:
        put("R:no_growth_value", F.price(d["sig"]["no_growth_value_per_share"]["value"]))
    if "no_growth_value_to_price" in d["sig"] and d["sig"]["no_growth_value_to_price"]["value"] is not None:
        put("R:no_growth_to_price", F.num(d["sig"]["no_growth_value_to_price"]["value"], 2))
    rev_dcf = num.get("reverse_dcf") or {}
    at_pol = rev_dcf.get("at_policy") or {}
    if at_pol.get("half_life_years") is not None:
        put("R:reverse_half_life", f"{F.num(at_pol['half_life_years'], 1)} años")
    if at_pol.get("year1_growth") is not None:
        put("R:reverse_year1_growth", F.pct(at_pol["year1_growth"]))
    ev = d["sig"].get("enterprise_value")
    if ev and ev["value"] and nb.get("margin") is not None:
        put("R:cash_yield", F.pct(nb["margin"] * nb["revenue"] / ev["value"]))
    for r, g in (num.get("reverse_by_rate") or {}).items():
        put(f"R:reverse_at_{float(r) * 100:.0f}", F.pct(g))
    for k in ("bear", "base", "bull"):
        x, s, rows = (num.get("scenarios") or {}).get(k), d["scen"].get(k), d["proj"].get(k) or []
        if not (x and s):
            continue
        put(f"R:{k}.growth", F.pct(x["revenue_growth"]))
        if x.get("year1_growth") is not None:
            put(f"R:{k}.year1_growth", F.pct(x["year1_growth"]))
        if x.get("half_life_years") is not None:
            put(f"R:{k}.half_life", f"{F.num(x['half_life_years'], 1)} años")
        if x.get("year5_growth") is not None:
            put(f"R:{k}.year5_growth", F.pct(x["year5_growth"]))
        put(f"R:{k}.margin", F.pct(x["fcf_margin"]))
        put(f"R:{k}.value", F.price(s["value_mid"]))
        put(f"R:{k}.value_low", F.price(s["value_low"]))
        put(f"R:{k}.value_high", F.price(s["value_high"]))
        put(f"R:{k}.vs_price", F.pct(s["value_mid"] / price - 1, 0, True))
        put(f"R:{k}.implied_return", F.pct(x.get("implied_return")))
        put(f"R:{k}.probability", F.pct(x.get("probability"), 0))
        put(f"R:{k}.pe_today", F.num(x.get("pe_today"), 1) if x.get("pe_today") else None)
        put(f"R:{k}.pe_justified", F.num(x.get("pe_justified"), 1) if x.get("pe_justified") else None)
        if rows:
            put(f"R:{k}.eps1", F.price(rows[0]["eps"]))
            put(f"R:{k}.revenue1", F.usd(rows[0]["revenue"]))
        if len(rows) >= 5:
            put(f"R:{k}.revenue5", F.usd(rows[4]["revenue"]))
    put("R:weighted_return", F.pct(num.get("weighted_return")))
    comp = num.get("comparison") or {}
    put("R:weighted_value", F.price(comp.get("weighted_value")))
    put("R:weighted_vs_price", F.pct(comp.get("weighted_change"), 0, True) if "weighted_change" in comp else None)
    put("R:asymmetry", F.pct(comp.get("asymmetry"), 0, True) if "asymmetry" in comp else None)
    mos = num.get("margin_of_safety") or {}
    put("R:mos_no_growth", F.pct(mos.get("no_growth"), 0, True) if mos.get("no_growth") is not None else None)
    put("R:mos_bear", F.pct(mos.get("bear"), 0, True) if mos.get("bear") is not None else None)
    put("R:mos_base", F.pct(mos.get("base"), 0, True) if mos.get("base") is not None else None)
    put("R:mos_weighted", F.pct(mos.get("weighted"), 0, True) if mos.get("weighted") is not None else None)
    pos, n = rank(conn, a)
    if pos:
        put("R:rank", f"{pos}.º de {n}")
    for sv in num.get("sensitivity") or []:
        put(f"R:sens.{sv['variable']}", f"±{F.pct(sv['effect'], 0)}" if sv.get("effect") is not None else None)
        put(f"R:sens.{sv['variable']}.step", f"±{F.pts(sv['step'], 0)}")
    coh = num.get("coherence") or {}
    put("R:reinvestment_rate", F.pct(coh.get("reinvestment_rate")))
    put("R:min_reinvestment_rate", F.pct(coh.get("min_reinvestment_rate")))
    if coh.get("measurable"):
        put("R:sales_to_capital", F.price(coh["historical_sales_to_capital"], 2))
        for k in ("bear", "base", "bull"):
            v = ((num.get("scenarios") or {}).get(k) or {}).get("sales_to_capital")
            put(f"R:{k}.sales_to_capital", F.price(v, 2) if v is not None else None)
    gc = num.get("guidance_contrast")
    if gc:
        put("R:eps_guidance_low", F.price(gc["guidance"]["low"]))
        put("R:eps_guidance_high", F.price(gc["guidance"]["high"]))
    bb = num.get("bear_balance") or {}
    if bb:
        put("R:bear_start_cash", F.usd(bb.get("start_cash")))
        put("R:bear_debt_due", F.usd(bb.get("due_total")))
        if bb.get("after_year_five") is not None:
            put("R:bear_debt_after5", F.usd(bb.get("after_year_five")))
        put("R:bear_lowest_cash", F.usd((bb.get("lowest") or {}).get("cash")))
    gm = [g for g in d["res"].get("guidance") or [] if g.get("result")]
    if gm:
        put("R:guidance_misses", str(sum(g["result"] == "por debajo" for g in gm)))
        put("R:guidance_periods", str(len(gm)))
    offs = d["res"].get("one_offs") or {}
    if offs.get("items"):
        put("R:one_offs_after_tax", F.usd(offs["after_tax"]))
    br = d["res"].get("base_rates") or {}
    react = br.get("reacceleration") or {}
    put("R:reacceleration_share", F.pct(react.get("share_above_10pct"), 0))
    put("R:reacceleration_cases", str(react["n"]) if react.get("n") else None)
    lim = br.get("limits") or {}
    for var, lv in lim.items():
        if not lv:
            continue
        for p in ("p25", "p50", "p75", "p90", "p97"):
            put(f"R:base_rate.{var}.{p}", F.pts(lv[p], 1, True) if var == "margin" else F.pct(lv[p], 1))
        put(f"R:base_rate.{var}.stopped", F.pct(lv.get("stopped"), 0))
        for k in ("bear", "base", "bull"):
            x = (num.get("scenarios") or {}).get(k)
            if x and nb:
                v = x["revenue_growth"] if var == "growth" else x["fcf_margin"] - nb["margin"]
                put(f"R:{k}.{var}_percentile", f"percentil {F.num(BR.percentile(lv, v) * 100, 0)}")
    ind = d["res"].get("industry") or {}
    for k, v in ind.items():
        if isinstance(v, dict):
            put(f"R:industry.{k}.own", F.pct(v.get("own")))
            put(f"R:industry.{k}.median", F.pct(v.get("median")))
    put("R:industry.companies", str(ind["companies"]) if ind.get("companies") else None)
    reds = sum(1 for s in d["sig"].values() if s["color"] == "red")
    put("R:reds", str(reds))
    put("R:tests", str(len(load()["checklist"]["tests"])))
    inv = [r for r in d["rules"] if r["kind"] == "invalidation"]
    put("R:rules", str(len(inv)))
    put("R:rules_triggered", str(sum(r["status"] == "TRIGGERED" for r in inv)))
    ms = [r for r in d["rules"] if r["kind"] == "confirm"]
    if ms:
        put("R:milestones", str(len(ms)))
        put("R:milestones_auto", str(sum(r["source"] == "python" for r in ms)))
        put("R:milestones_thesis", str(sum(r["source"] != "python" for r in ms)))
    sel = d["sel"]
    put("R:fast_rank", str(sel["rank"]) if sel else None)
    put("R:fast_quality", F.num(fast_rec.quality if fast_rec else sel["quality"], 0) if (fast_rec or sel) else None)
    put("R:fast_valuation", F.num(sel["valuation"], 0) if sel else None)
    for k, v in (fast_rec.pillars.items() if fast_rec else []):
        put(f"R:pillar.{k}", F.num(v, 0) if v is not None else None)
    for i, s in enumerate(segments(d), start=1):
        put(f"R:seg{i}.share", F.pct(s["share"], 0))
        put(f"R:seg{i}.revenue", F.usd(s["revenue"]))
        put(f"R:seg{i}.growth", F.pct(s["growth"], 1, True))
    for x in d["data"]:
        f = json.loads(x["fields"]) if isinstance(x["fields"], str) else x["fields"]
        for k, v in f.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool) and k not in ("fiscal_year", "fiscal_quarter", "months"):
                put(f"D{x['id']}.{k}", datum_value(x["kind"], k, v))
    return out


def datum_value(kind: str, field: str, v: float) -> str:
    """A number read from a document, in its Spanish unit."""
    if kind == "price_volume":
        return F.pct(v, 1, True)
    if field == "margin_points":
        return F.pts(v, 1)
    if field == "shares":
        return f"{F.millions(v, 1)} de acciones"
    if field in ("amount_usd", "low", "high", "gaap", "adjusted", "price"):
        return F.usd(v) if abs(v) >= 1e5 else F.price(v, 2)
    return F.num(v, 2)


# ---------------------------------------------------------------------------
# Segments with readable names
# ---------------------------------------------------------------------------

_PREFIX = re.compile(r"^(Sales Channel|Product (?:And|and) Service|Segment)\s+", re.I)


def readable(label: str) -> str:
    """«UGGBrand Segment» → «UGG Brand»; «Sales Channel Directly To Consumer» → «Directly To Consumer»."""
    x = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", label)
    x = re.sub(r"\s+(Segment|Member|Reportable Segment)$", "", x).strip()
    return _PREFIX.sub("", x)


def segments(d) -> List[Dict[str, Any]]:
    """Segments, products, channels and regions of at least writing.min_segment_share of total revenue."""
    min_share = load()["writing"]["min_segment_share"]
    rx = re.compile(r"ingresos de \d+ meses ([\d.,]+) M\$ \((\d+)\s?% (?:de los ingresos totales|del total del eje)(?:, parte de ([^)]+))?\)")
    out = []
    for name, s in sorted(d["sig"].items()):
        if not name.startswith("segment:"):
            continue
        m = rx.search(s["detail"] or "")
        if not m or int(m.group(2)) / 100 < min_share:
            continue
        _, axis, label = name.split(":", 2)
        rev_m = float(re.sub(r"[.,]", "", m.group(1)))
        out.append({"axis": {"StatementBusinessSegments": "segmento", "ProductOrService": "producto",
                             "ContractWithCustomerSalesChannel": "canal", "StatementGeographical": "región"}.get(axis, axis),
                    "name": readable(label), "share": int(m.group(2)) / 100, "revenue": rev_m * 1e6,
                    "growth": s["value"], "as_of": s["as_of"], "parent": m.group(3)})
    return out


# ---------------------------------------------------------------------------
# The package for the model
# ---------------------------------------------------------------------------

ICON = {"red": "ROJO", "amber": "ÁMBAR", "green": "VERDE", None: "sin color"}


def rule_text(test: Dict[str, Any]) -> str:
    if "red_below" in test:
        t = f"rojo si < {F.pts(test['red_below'], 1, True)}, ámbar si < {F.pts(test['amber_below'], 1, True)}"
    elif "red_from" in test:
        t = f"rojo desde {F.pct(test['red_from'], 0)}, ámbar desde {F.pct(test['amber_from'], 0)}"
    else:
        t = f"rojo si > {F.num(test['red_above'], 2)}, ámbar si > {F.num(test['amber_above'], 2)}"
    if test.get("max_color") == "amber":
        t += "; como mucho ámbar (aviso, no evidencia)"
    if "amber_only_below_periods" in test:
        t += f"; con menos de {test['amber_only_below_periods']} periodos, como mucho ámbar"
    return t


def _signal_lines(d, q: int, vals: Dict[str, str]) -> List[str]:
    cat, tests = load()["variables"], load()["checklist"]["tests"]
    rule = {t["signal"]: rule_text(t) for t in tests.values()}
    out = []
    for name, s in sorted(d["sig"].items()):
        entry = cat.get(name) or cat.get(name.split(":")[0] + ":*") or {}
        if q not in entry.get("questions", []) or name.startswith("segment:") or f"S:{name}" not in vals:
            continue
        line = f"- {{S:{name}}} = {vals[f'S:{name}']} [{ICON[s['color']]}] — {s['detail']}"
        if name in rule:
            line += f". Regla de la lista de la trampa: {rule[name]}"
        out.append(line)
    return out


R_BY_QUESTION = {
    1: ["R:seg"],
    2: ["R:fast_quality", "R:pillar.", "R:industry."],
    3: ["R:fast_valuation", "R:cash_yield", "R:price", "R:no_growth_", "R:mos_no_growth"],
    4: ["R:reverse_at_", "R:reverse_half_life", "R:reverse_year1_growth", "R:start_margin", "R:price", "R:run_rate_"],
    5: ["R:reds", "R:tests", "R:reacceleration", "R:base_rate.", "R:industry."],
    6: ["R:guidance_", "R:bear.value", "R:base.value", "R:no_growth_value", "R:price"],
    7: ["R:bear.", "R:bear_", "R:price", "R:no_growth_value", "R:mos_no_growth", "R:mos_bear"],
    8: ["R:bear.", "R:base.", "R:bull.", "R:sens.", "R:sales_to_capital", "R:reinvestment_rate", "R:min_reinvestment_rate",
        "R:eps_guidance", "R:discount_rate", "R:start_margin", "R:reported_margin", "R:one_offs", "R:net_margin_gap",
        "R:share_change_used", "R:run_rate_", "R:maintenance_fcf_margin"],
    9: ["R:rules", "R:milestones"],
    10: ["R:weighted_", "R:asymmetry", "R:rank", "R:discount_rate", "R:mos_weighted", "R:mos_base", "R:mos_no_growth"],
}


def package(d, vals: Dict[str, str], answers: List[Tuple[Optional[str], str, List[str]]]) -> str:
    """The data of each question with its markers, values, references and colors."""
    qs = load()["questions"]
    L = []
    for i in range(1, 11):
        color = answers[i - 1][0]
        if i == 1:
            L.append(f"\n### Pregunta 1. {qs['1']} (va en «intro» — sin color)")
        else:
            L.append(f"\n### Pregunta {i}. {qs[str(i)]} — color de Python: {ICON[color]}")
        L += _signal_lines(d, i, vals)
        drivers = load()["valuation"]["sensitivity_drivers"]
        rs = [k for k in vals if any(k.startswith(p) for p in R_BY_QUESTION.get(i, []))
              and not (k.startswith("R:sens.") and k.split(".")[1] not in drivers)]
        if i == 1:
            for j, s in enumerate(segments(d), start=1):
                sub = f" (parte de {s['parent']})" if s.get("parent") else ""
                L.append(f"- {s['axis']} «{s['name']}»{sub}: peso {{R:seg{j}.share}} = {vals[f'R:seg{j}.share']}, ingresos del último "
                         f"periodo {{R:seg{j}.revenue}} = {vals[f'R:seg{j}.revenue']}, crecimiento {{R:seg{j}.growth}} = {vals[f'R:seg{j}.growth']}")
            rs = []
        L += [f"- {{{k}}} = {vals[k]}" for k in rs]
        if i == 7:
            bb = (d["res"].get("numbers") or {}).get("bear_balance") or {}
            if bb.get("source"):
                L.append(f"- fuente de vencimientos de deuda en el bajista: {bb['source']}")
        if i == 9:
            for r in d["rules"]:
                if r["kind"] == "confirm":
                    who = "escenario normal (Python)" if r["source"] == "python" else "motor de la tesis"
                    dl = f", límite {r['deadline']}" if r["deadline"] else ""
                    L.append(f"- hito de confirmación ({who}{dl}): {r['description']} — hoy: {r['status'] or 'sin comprobar'}")
                else:
                    L.append(f"- criterio ({'invalidación' if r['kind'] == 'invalidation' else 'señal del escenario ' + SCEN[r['kind']]}): "
                             f"{r['description']} — hoy: {r['status'] or 'sin comprobar'}")
        kinds = {1: ("price_volume", "supplier", "acquired_revenue"), 2: ("price_volume",), 6: ("buyback",),
                 7: ("litigation", "adjusted_eps"), 8: ("date", "one_off")}.get(i, ())
        for x in (x for x in d["data"] if x["kind"] in kinds):
            marks = ", ".join(f"{{{k}}} = {v}" for k, v in vals.items() if k.startswith(f"D{x['id']}."))
            L.append(f"- dato leído {{D{x['id']}}} ({x['kind']}, {x['form']} {x['filed_at']}): «{x['quote']}»" + (f" → {marks}" if marks else ""))
    return "\n".join(L)


def _strategy_notes(strategy_id: Optional[str]) -> str:
    scfg = strategy_config(strategy_id or "")
    lines = []
    if scfg.get("show_pricing_power"):
        lines.append("- Pregunta 2 (value investing): responde explícitamente al poder de fijación de precios (nivel y estabilidad del margen bruto, precio frente a volumen y lo que dicen los documentos sobre subidas de precio o descuentos).")
    if scfg.get("show_no_growth_value"):
        lines.append("- Pregunta 3 (value investing): incluye el valor sin crecimiento frente al precio («al precio de hoy de {R:price} pagas por un negocio que, sin crecer, vale {R:no_growth_value}»).")
    if scfg.get("show_dividends") or scfg.get("show_insider_ownership"):
        lines.append("- Pregunta 6 (value investing): incluye dividendos (rentabilidad, cobertura por caja e historial de recortes o indicar que no paga), rentabilidad total para el accionista, recompras frente al valor prudente (valor sin crecimiento o bajista, no el normal) y participación declarada de los directivos.")
    if scfg.get("show_no_growth_value"):
        lines.append("- Pregunta 7 (value investing): incluye el margen de seguridad frente al valor sin crecimiento ({R:mos_no_growth}) y frente al escenario bajista ({R:mos_bear}).")
    if "margin_of_safety" in (scfg.get("primary_metrics") or []):
        lines.append("- Pregunta 10 (value investing): muestra las dos métricas candidatas a principal — el margen de seguridad ({R:mos_weighted} frente al valor ponderado y {R:mos_no_growth} frente al valor sin crecimiento) y la rentabilidad anual implícita ponderada ({R:weighted_return}) — junto al puesto entre las analizadas.")
    return ("\nRequisitos propios de la estrategia:\n" + "\n".join(lines)) if lines else ""


def request(d, vals: Dict[str, str], answers, the: Dict[str, Any], anti: Dict[str, Any], facts: str) -> str:
    cfg = load()["writing"]
    v = the.get("verdict") or {}
    slow = has_slowdown(d)
    if slow and v.get("answer"):
        sc = {"red": "rojo", "amber": "ámbar"}[slowdown_color(d)]
        slowdown_status = (f"hay señal de frenazo (en {sc}); diagnóstico del frenazo según la tesis: **{v['answer']}** "
                           "(se menciona dentro de la pregunta 5, nunca en la cabecera);")
        q5_rule = (f"como la señal de frenazo está en {sc}, incluye explícitamente «Diagnóstico del frenazo: {v['answer']}» "
                   "y explica brevemente por qué, junto con los márgenes, la industria, la ventaja y las tasas base.")
    else:
        slowdown_status = "no hay señal de frenazo (está en verde o sin dato): no menciones ningún diagnóstico del frenazo;"
        q5_rule = ("no hay frenazo: NO menciones «diagnóstico del frenazo»; céntrate en si el negocio seguirá siendo bueno "
                   "(márgenes, industria, ventaja competitiva, disrupción, tasas base y lista de la trampa).")
    strategy_id = d["a"]["strategy_id"] if "strategy_id" in d["a"].keys() else None
    return prompt("write.md").format(
        company=d["a"]["name"], ticker=d["a"]["ticker"], cutoff=d["a"]["cutoff"],
        slowdown_status=slowdown_status, q5_slowdown_rule=q5_rule,
        strategy_notes=_strategy_notes(strategy_id),
        risk=d["risk_level"], reds=d["reds"], package=package(d, vals, answers), facts=facts,
        thesis=json.dumps(the, ensure_ascii=False, indent=1), antithesis=json.dumps(anti, ensure_ascii=False, indent=1),
        intro_sentences="–".join(map(str, cfg["sentences"]["intro"])),
        q_sentences="–".join(map(str, cfg["sentences"]["question"])),
        tones=json.dumps(cfg["tones"], ensure_ascii=False))


# ---------------------------------------------------------------------------
# Validation and filling
# ---------------------------------------------------------------------------

def sentences(text: str) -> int:
    t = MARKER.sub("X", text)
    t = re.sub(r"\d+[.,]\d+", "0", t)
    return len([s for s in SENTENCE.split(t.strip()) if s.strip()])


def stray_numbers(text: str) -> List[str]:
    """Numbers written outside a marker (years, dates, quarters and document names excepted)."""
    t = MARKER.sub(" ", text)
    for rx in ALLOWED:
        t = re.sub(rx, " ", t)
    return [m.group(0) for m in re.finditer(r"[^\s]*\d[^\s]*", t)]


def check(answer: Dict[str, Any], vals: Dict[str, str], cites: set, colors: Dict[int, Optional[str]],
          slowdown: bool = False, verdict: Optional[str] = None) -> List[str]:
    cfg = load()["writing"]
    errors: List[str] = []
    parts = {"headline": answer.get("headline"), "intro": answer.get("intro")}
    qs = answer.get("questions") or {}
    for i in range(2, 11):
        parts[f"q{i}"] = (qs.get(str(i)) or {}).get("text")
    for part, text in parts.items():
        if not isinstance(text, str) or not text.strip():
            errors.append(f"{part}: falta el texto")
            continue
        for m in MARKER.finditer(text):
            k = m.group(1)
            if k[0] in "FD" and "." not in k:
                if k not in cites:
                    errors.append(f"{part}: cita {{{k}}}, que no está en la evidencia")
            elif k not in vals:
                errors.append(f"{part}: el marcador {{{k}}} no existe")
        bad = [x for x in re.findall(r"\{[^{}]*\}", text) if not MARKER.fullmatch(x)]
        if bad:
            errors.append(f"{part}: marcadores mal escritos: {', '.join(bad[:5])}")
        stray = stray_numbers(text)
        if stray:
            errors.append(f"{part}: cifras escritas a mano fuera de un marcador: {', '.join(stray[:6])}")
        low = text.lower()
        for w in cfg["forbidden_words"]:
            if re.search(rf"\b{re.escape(w)}\b", low):
                errors.append(f"{part}: no se usa la palabra «{w}»")
        kind = part if part in ("headline", "intro") else "question"
        lo, hi = cfg["sentences"][kind]
        n = sentences(text)
        if not lo <= n <= hi:
            errors.append(f"{part}: tiene {n} frases; deben ser de {lo} a {hi}")
    head = str(answer.get("headline") or "").lower()
    if "diagnóstico del frenazo" in head:
        errors.append("headline: la cabecera es la tesis en una frase, no el diagnóstico del frenazo")
    q5_text = str((qs.get("5") or {}).get("text") or "").lower()
    if slowdown and verdict:
        if verdict.lower() not in q5_text:
            errors.append(f"q5: hay señal de frenazo; incluye el diagnóstico ({verdict}) en la pregunta 5")
    elif not slowdown and "diagnóstico del frenazo" in q5_text:
        errors.append("q5: no hay señal de frenazo; no menciones «diagnóstico del frenazo»")
    for i in range(2, 11):
        q = qs.get(str(i)) or {}
        color = None if i in load()["question_colors"]["uncolored"] else colors.get(i)
        key = color if color in ("red", "amber", "green") else "none"
        if q.get("tone") not in cfg["tones"][key]:
            errors.append(f"q{i}.tone: con el color {ICON[color]} de Python el tono debe ser uno de {cfg['tones'][key]}")
        if color == "red":
            low = str(q.get("text", "")).lower()
            for ph in cfg["reassuring_phrases"]:
                if ph in low:
                    errors.append(f"q{i}: la pregunta está en rojo y el texto dice «{ph}»")
    return errors


def fill(text: str, vals: Dict[str, str], cite) -> str:
    """Markers → values; {F<n>} and {D<n>} → a link to the document."""
    def one(m):
        k = m.group(1)
        if k[0] in "FD" and "." not in k:
            return cite(k)
        return vals.get(k, f"[{k}?]")
    out = MARKER.sub(one, text)
    link_re = r"\(\[[^\]]+\]\([^)]+\)\)"
    def _dedup_cluster(m: re.Match) -> str:
        seen: list[str] = []
        for link in re.findall(link_re, m.group(0)):
            if link not in seen:
                seen.append(link)
        return " ".join(seen)
    out = re.sub(rf"{link_re}(?:\s*{link_re})+", _dedup_cluster, out)       # duplicate links in same citation cluster
    return out.replace(")))([", "))) ([").replace("))([", ")) ([")


def store(conn: sqlite3.Connection, aid: int, answer: Dict[str, Any], key: str, valid: bool) -> None:
    qs = answer.get("questions") or {}
    parts = [("headline", answer.get("headline"), None), ("intro", answer.get("intro"), None)]
    parts += [(f"q{i}", (qs.get(str(i)) or {}).get("text"), (qs.get(str(i)) or {}).get("tone")) for i in range(2, 11)]
    conn.execute("DELETE FROM narrative WHERE analysis_id=?", (aid,))
    for part, text, tone in parts:
        upsert(conn, "narrative", {"analysis_id": aid, "part": part, "template": text or "", "text": None, "tone": tone,
                                   "llm_key": key, "valid": int(valid)}, ["analysis_id", "part"])
    conn.commit()


def write(conn: sqlite3.Connection, aid: int, d, vals: Dict[str, str], answers, the, anti, facts: str,
          cites: set) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """(answer, errors); answer None while the model has not answered."""
    colors = {i: answers[i - 1][0] for i in range(1, 11)}
    slow = has_slowdown(d)
    verdict = (the.get("verdict") or {}).get("answer")
    user = request(d, vals, answers, the, anti, facts)
    key, answer, errors = ask_valid(conn, f"write:{d['a']['ticker']}", user,
                                    lambda a: check(a, vals, cites, colors, slowdown=slow, verdict=verdict), "write_system.md")
    if answer is not None:
        store(conn, aid, answer, key, not errors)
    return answer, errors
