"""Thesis and antithesis (two separate LLM passes), each checked by the validator.

Both receive the same evidence: the numbers Python computed (starting point, reverse DCF and signals)
and the verified facts read from documents filed on or before the cutoff. When an answer fails the
validator, it is asked again with the list of errors (llm.max_validation_retries times); if it still
fails it is stored as invalid and the analysis stops there (run.py), so nothing invalid is published.
"""
import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.db import upsert
from src.deep import fmt as F, llm, validate
from src.deep.config import load, prompt
from src.deep.fmt import signal_value as fmt, unit


def evidence(conn: sqlite3.Connection, analysis_id: int, cik: str, cutoff: str, doc_ids: List[str],
             headlines: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """{facts, data, signals, news: texts for the prompt; pack: what the validator accepts} of one analysis."""
    version = load()["reading"]["questionnaire_version"]
    marks = ",".join("?" * len(doc_ids)) or "''"
    rows = conn.execute(
        f"SELECT f.id, f.topic, f.type, f.statement, f.quote, d.form, d.section, d.filed_at, d.text_path FROM fact f "
        f"JOIN document d ON d.id=f.document_id WHERE f.verified=1 AND f.questionnaire_version=? "
        f"AND d.filed_at<=? AND d.id IN ({marks}) ORDER BY d.filed_at DESC, f.id",
        (version, cutoff, *doc_ids)).fetchall()
    data = conn.execute(
        f"SELECT x.id, x.kind, x.fields, x.quote, d.form, d.section, d.filed_at, d.text_path FROM datum x "
        f"JOIN document d ON d.id=x.document_id WHERE x.verified=1 AND x.questionnaire_version=? "
        f"AND d.filed_at<=? AND d.id IN ({marks}) ORDER BY x.kind, d.filed_at DESC, x.id",
        (version, cutoff, *doc_ids)).fetchall()
    facts = {f"F{r['id']}": (r["statement"], r["quote"]) for r in rows}
    facts.update({f"D{r['id']}": (r["fields"], r["quote"]) for r in data})
    texts: Dict[str, str] = {}
    sources = {k: texts.setdefault(r["text_path"], Path(r["text_path"]).read_text(encoding="utf-8"))
               for k, r in [(f"F{r['id']}", r) for r in rows] + [(f"D{r['id']}", r) for r in data]}
    lines = [f"F{r['id']} [{r['form']} {r['section']} {r['filed_at']} · {r['topic']} · {r['type']}] "
             f"{r['statement']} | «{r['quote']}»" for r in rows]
    dlines = [f"D{r['id']} [{r['form']} {r['section']} {r['filed_at']} · {r['kind']}] {r['fields']} | «{r['quote']}»" for r in data]
    sig_rows = conn.execute("SELECT * FROM signal WHERE analysis_id=? ORDER BY name", (analysis_id,)).fetchall()
    signals = {f"S:{s['name']}": s["value"] for s in sig_rows}
    slines = [f"S:{s['name']} = {fmt(s['name'], s['value'])}" + (f" [{s['color'].upper()}]" if s["color"] else "")
              + f" — {s['detail']}" + (f" (dato a {s['as_of']})" if s["as_of"] else "") for s in sig_rows]
    details = {f"S:{s['name']}": s["detail"] or "" for s in sig_rows}
    news = headlines or []
    nlines = [f"{h['id']} [{h['date']} · {h['source']}] {h['headline']}" for h in news]
    return {"facts": "\n".join(lines), "data": "\n".join(dlines) or "(ninguno)", "signals": "\n".join(slines),
            "news": "\n".join(nlines) or "(sin titulares)",
            "pack": validate.Pack(facts, signals, sources, details, {h["id"] for h in news})}


def ask_valid(conn, stage: str, user: str, check, system_prompt: str = "argue_system.md") -> Tuple[Optional[str], Optional[Dict[str, Any]], List[str]]:
    system = prompt(system_prompt)
    key, answer = llm.ask(conn, stage, system, user)
    if answer is None:
        return key, None, []
    errors = check(answer)
    for attempt in range(load()["llm"]["max_validation_retries"]):
        if not errors:
            break
        retry = (user + "\n\nTu respuesta anterior no pasó la validación. Corrige estos errores y responde de nuevo "
                 "con el JSON completo:\n- " + "\n- ".join(errors) + "\n\nRESPUESTA ANTERIOR:\n" + json.dumps(answer, ensure_ascii=False))
        key, again = llm.ask(conn, f"{stage}:retry{attempt + 1}", system, retry)
        if again is None:
            return key, None, []
        answer, errors = again, check(again)
    return key, answer, errors


def _store(conn, analysis_id, kind, key, content, errors) -> None:
    upsert(conn, "argument", {"analysis_id": analysis_id, "kind": kind, "llm_key": key, "content": content,
                              "valid": int(not errors), "errors": errors}, ["analysis_id", "kind"])
    conn.commit()


def _groups() -> str:
    return "; ".join(f"como mucho {g['max']} de {name} ({', '.join(g['metrics'])})"
                     for name, g in load()["invalidation"]["groups"].items())


def thesis(conn, ctx: Dict[str, Any], flagged: List[str], available: Dict[str, int]) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """Asked through the LLM cache: an unchanged prompt is answered from the database (0 tokens) and
    checked again with today's validator."""
    cfg = load()
    inv, th, br, ms, coh = cfg["invalidation"], cfg["thesis"], cfg["base_rates"], cfg["milestones"], cfg["coherence"]
    ev = ctx["evidence"]
    has_slowdown = ctx.get("has_slowdown", True)
    verdicts_str = "|".join(th["verdicts"])
    if has_slowdown:
        sc = {"red": "rojo", "amber": "ámbar"}.get(ctx.get("slowdown_color"), "ámbar/rojo")
        slowdown_note = f"Señal de frenazo en {sc}: en verdict.answer indica el diagnóstico del frenazo ({verdicts_str})."
    else:
        slowdown_note = ("No hay señal de frenazo (está en verde o sin dato): no presupongas un frenazo; "
                         "deja verdict.answer en null y escribe en verdict.headline la tesis en una frase.")
    max_dl = (date.fromisoformat(ctx["cutoff"][:10]) + timedelta(days=int(ms["max_horizon_months"] * 30.5))).isoformat()
    seg_ms = sorted(ctx.get("segment_metrics") or ())
    m_metrics = list(inv["metrics"]) + ["revenue_ttm_yoy"] + seg_ms
    user = prompt("thesis.md").format(
        company=ctx["name"], ticker=ctx["ticker"], cutoff=ctx["cutoff"], slowdown_note=slowdown_note,
        base=ctx["base_text"], reverse=ctx["reverse_text"],
        coherence_context=ctx.get("coherence_context") or "(sin datos adicionales)",
        signals=ev["signals"], facts=ev["facts"], data=ev["data"], news=ev["news"], base_rates=ctx["base_rates_text"],
        first_year=br["first_year"], justify_pct=f"{br['justify_percentile']:.0%}", reject_pct=f"{br['reject_percentile']:.0%}",
        guidance_dev_pct=F.pct(coh["guidance_max_deviation"], 0),
        moat_types=" | ".join(th["moat_types"]), moat_strengths="|".join(th["moat_strengths"]),
        verdicts=verdicts_str,
        milestones_min=ms["thesis_count"][0], milestones_max=ms["thesis_count"][1],
        milestones_max_months=ms["max_horizon_months"], max_deadline=max_dl,
        milestone_metrics=", ".join(m_metrics), scenario_metrics=", ".join(ms["scenario_metrics"]),
        signposts_min=th["signposts_per_scenario"][0], signposts_max=th["signposts_per_scenario"][1],
        metrics=", ".join(inv["metrics"]), min_rules=inv["min_rules"], max_rules=inv["thesis_max_rules"], groups=_groups())
    key, answer, errors = ask_valid(
        conn, f"thesis:{ctx['ticker']}", user,
        lambda a: validate.check_thesis(
            a, ev["pack"], flagged, available, ctx["above_price"], ctx["base_rate_check"],
            has_slowdown=has_slowdown, cutoff=ctx["cutoff"], segment_metrics=set(seg_ms),
            start_margin=ctx.get("start_margin"), margins_now=ctx.get("margins_now"),
            coherence_checks=ctx.get("coherence_checks"),
        ),
    )
    if answer is None:
        return None, []
    _store(conn, ctx["analysis_id"], "thesis", key, answer, errors)
    return answer, errors


def antithesis(conn, ctx: Dict[str, Any], the: Dict[str, Any], available: Dict[str, int]) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    inv = load()["invalidation"]
    user = prompt("antithesis.md").format(
        company=ctx["name"], ticker=ctx["ticker"], cutoff=ctx["cutoff"], premortem_year=date.fromisoformat(ctx["cutoff"]).year + 3,
        base=ctx["base_text"], reverse=ctx["reverse_text"], signals=ctx["evidence"]["signals"],
        facts=ctx["evidence"]["facts"] + "\n" + ctx["evidence"]["data"],
        thesis=json.dumps(the, ensure_ascii=False, indent=1), metrics=", ".join(inv["metrics"]),
        room=inv["max_rules"] - len(the.get("invalidation") or []), groups=_groups())
    key, answer, errors = ask_valid(conn, f"antithesis:{ctx['ticker']}", user,
                                    lambda a: validate.check_antithesis(a, the, ctx["evidence"]["pack"], available))
    if answer is None:
        return None, []
    _store(conn, ctx["analysis_id"], "antithesis", key, answer, errors)
    return answer, errors
