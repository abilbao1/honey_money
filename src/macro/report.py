"""Plain-Spanish Markdown report for the deterministic market-climate snapshot (src/macro/)."""
from typing import Any, Dict, List, Optional


def _fmt_pct(v: Optional[float], dec: int = 2, signed: bool = False) -> str:
    if v is None:
        return "sin dato"
    fmt = f"{v:+.{dec}f}" if signed else f"{v:.{dec}f}"
    return fmt.replace(".", ",") + " %"


def _fmt_num(v: Optional[float], dec: int = 2, signed: bool = False) -> str:
    if v is None:
        return "sin dato"
    fmt = f"{v:+.{dec}f}" if signed else f"{v:.{dec}f}"
    return fmt.replace(".", ",")


def _fmt_pctl(v: Optional[float]) -> str:
    return f"p{int(round(v * 100))}" if v is not None else "—"


def render_markdown(snap: Dict[str, Any]) -> str:
    r, c, cv, t = snap["rates"], snap["credit"], snap["curve"], snap["tactical"]
    alloc = snap["allocation"]
    internal = snap.get("internal_strategies") or {}

    L: List[str] = [
        f"# Contexto de mercado y estrategias — {snap['cutoff']}",
        f"Configuración macro `{snap['macro_config_version']}` · cálculo determinista en Python (sin indicadores macro retardados).",
        "",
    ]

    if t["review_watchlist"]:
        note_clean = t["note"].removeprefix("AVISO TÁCTICO: ")
        L += [
            "> **AVISO TÁCTICO — Revisar watchlist:** " + note_clean,
            "",
        ]

    credit_badges: List[str] = []
    if c.get("sharp_widening_1m"):
        credit_badges.append("salto rápido 1m")
    if c.get("sharp_widening_3m"):
        credit_badges.append("salto rápido 3m")
    credit_badge_txt = (" · " + " · ".join(credit_badges)) if credit_badges else ""

    L += [
        "## 1. Semáforo de clima actual",
        "",
        "| Bloque | Indicador | Nivel actual | Fecha | Cambio 3m | Percentil hist. | Lectura |",
        "|---|---|---:|---|---:|---:|---|",
        f"| Coste del dinero | Bono EE. UU. 10 años | {_fmt_pct(r['us10y']['value'])} | {r['us10y']['as_of'] or '—'} | "
        f"{_fmt_pct(r['us10y'].get('change_3m'), 2, True)} | {_fmt_pctl(r['us10y'].get('percentile_hist'))} | tipos **{r['level']}** ({r['trend_3m']}) |",
        f"| Coste del dinero | Tipo real 10 años (TIPS) | {_fmt_pct(r['us10y_real']['value'])} | {r['us10y_real']['as_of'] or '—'} | "
        f"{_fmt_pct(r['us10y_real'].get('change_3m'), 2, True)} | {_fmt_pctl(r['us10y_real'].get('percentile_hist'))} | prima sobre tasa exigida ({r['hurdle_rate_pct']:.0f} %): {_fmt_num(r['spread_vs_hurdle_pts'], 2)} pts |",
        f"| Crédito | High Yield OAS | {_fmt_pct(c['hy_oas']['value'])} | {c['hy_oas']['as_of'] or '—'} | "
        f"{_fmt_pct(c['hy_oas'].get('change_3m'), 2, True)} | {_fmt_pctl(c['hy_oas'].get('percentile_hist'))} | **{c['state']}**{credit_badge_txt} |",
        f"| Crédito | Grado de inversión BBB OAS | {_fmt_pct(c['bbb_oas']['value'])} | {c['bbb_oas']['as_of'] or '—'} | "
        f"{_fmt_pct(c['bbb_oas'].get('change_3m'), 2, True)} | {_fmt_pctl(c['bbb_oas'].get('percentile_hist'))} | referencia corporativa sólida |",
        f"| Ciclo (contexto) | Curva 10A − 2A | {_fmt_pct(cv['curve_10y_2y']['value'], 2, True)} | {cv['curve_10y_2y']['as_of'] or '—'} | "
        f"{_fmt_pct(cv['curve_10y_2y'].get('change_3m'), 2, True)} | {_fmt_pctl(cv['curve_10y_2y'].get('percentile_hist'))} | {cv['state'].replace('_', ' ')} |",
        f"| Estrés táctico | VIX (y ratio VIX/VIX3M) | {_fmt_num(t['vix']['value'], 2)} ({_fmt_num(t['vix_to_vix3m'], 2)}×) | {t['vix']['as_of'] or '—'} | "
        f"{_fmt_num(t['vix'].get('change_3m'), 2, True)} | {_fmt_pctl(t['vix'].get('percentile_hist'))} | **{t['vix_state']}**"
        + (" · estrés inmediato" if t["vix_backwardation"] else "") + " |",
        f"| Mercado | S&P 500 (SPY vs SMA200) | {_fmt_num(t['spy']['value'], 2)} $ (SMA200: {_fmt_num(t['spy_sma200'], 2)} $) | {t['spy']['as_of'] or '—'} | "
        f"{_fmt_num(t['spy'].get('change_3m'), 2, True)} $ | caída 52s: {_fmt_pct((t['spy_drawdown_52w'] or 0) * 100, 1, True) if t['spy_drawdown_52w'] is not None else '—'} | {t['spy_state'].replace('_', ' ')} |",
        "",
        "### Qué significa cada bloque hoy",
        "",
        f"- **Tipos de interés:** {r['implication']}",
        f"- **Crédito:** {c['implication']}",
        f"- **Curva de tipos:** {cv['note']}",
        f"- **Estrés y entrada táctica (`tecnica`):** {t['note']}",
        "",
        "## 2. Termómetro interno de oportunidades (`federales`)",
        "",
    ]

    if internal:
        L += [
            "| Estrategia | Último corte | Supervivientes | Valoración med. Top-15 | Analizadas DEEP | Rent. implícita med. DEEP |",
            "|---|---|---:|---:|---:|---:|",
        ]
        for sid, info in internal.items():
            dret = _fmt_pct(info["deep_weighted_return_median"] * 100, 1) if info.get("deep_weighted_return_median") is not None else "—"
            val_m = _fmt_num(info.get("selected_valuation_median"), 1) if info.get("selected_valuation_median") is not None else "—"
            L.append(
                f"| `{sid}` ({info.get('strategy_version') or '?'}) | {info.get('data_cutoff') or '—'} | "
                f"{info.get('survivors') if info.get('survivors') is not None else '—'} | {val_m} | "
                f"{info.get('deep_analysed', 0)} | {dret} |"
            )
        L.append("")
    else:
        L += ["Sin ejecuciones FAST/DEEP locales encontradas hasta la fecha de corte.", ""]

    L += [
        "## 3. Orientación suave para dinero nuevo (el usuario decide siempre)",
        "",
        "| Estrategia | Reparto base | Orientación actual | Cambio |",
        "|---|---:|---:|---:|",
    ]
    for sid, base_w in alloc["base_weights"].items():
        cur_w = alloc["suggested_weights"].get(sid, base_w)
        lbl = alloc["labels"].get(sid, sid)
        L.append(
            f"| {lbl} | {_fmt_pct(base_w * 100, 0)} | **{_fmt_pct(cur_w * 100, 0)}** | {_fmt_pct((cur_w - base_w) * 100, 0, True)} |"
        )
    L += ["", "**Motivos del ajuste:**", ""]
    for reason in alloc["reasons"]:
        L.append(f"- {reason}")
    L += [
        "",
        f"*{alloc['internal_note']}*",
        "",
        "## 4. Contexto ligero para DEEP y contrato para `tecnica`",
        "",
        f"- **Línea DEEP:** {snap['deep_context_line']}",
        f"- **Bandera `review_watchlist`:** `{'sí' if t['review_watchlist'] else 'no'}`",
        "",
    ]

    comm = snap.get("llm_commentary")
    if comm:
        L += [
            "## 5. Lectura integrada y contexto de actualidad (LLM)",
            "",
            "### Lectura en español llano",
            "",
            comm["plain_reading"],
            "",
            "### Eventos y riesgos en titulares recientes (contexto informativo, no señal definitiva)",
            "",
        ]
        events = comm.get("events_and_risks") or []
        if events:
            for item in events:
                cites = "; ".join(
                    f"{s['id']} ({s['date']} · {s['source']}: «{s['headline']}»)"
                    for s in (item.get("sources") or [])
                )
                cite_suffix = f" — *Fuentes: {cites}*" if cites else ""
                L.append(f"- **{item['event']}:** {item['why_it_matters']}{cite_suffix}")
        else:
            L.append("- Sin titulares macro o de mercado destacados en el corte actual.")
        L += [
            "",
            "### Qué vigilar para un cambio de escenario",
            "",
        ]
        for tr in comm.get("scenario_triggers") or []:
            L.append(f"- {tr}")
        L += [
            "",
            f"*Capa opcional de interpretación sobre cifras de Python y {snap.get('news_count', 0)} titulares de Finnhub; no modifica pesos ni alertas.*",
            "",
        ]

    L += [
        "*No es asesoramiento financiero. Esta orientación aplica únicamente a decisiones de asignación de nuevo capital y nunca sustituye a las reglas de tesis de cada empresa en DEEP ni implica deshacer posiciones existentes.*",
        "",
    ]
    return "\n".join(L)
