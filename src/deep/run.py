"""DEEP for the companies a FAST run selects: collect → signals → reading → thesis → antithesis →
numbers → invalidation → report. Resumable: every step stores its result and a new run only does
what is missing (an answer still waiting for the LLM leaves the company at that stage).
"""
import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.db import connect, upsert
from src.deep import argue, insiders, llm, news, read, report, segments, signals as S, valuation as V
from src.deep.collect import collect, text_of
from src.deep.config import load
from src.deep.fast_reader import FastCompanyResult, FastRun, read_fast_run
from src.deep.invalidation import evaluate
from src.screening.config.settings import settings

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _register(conn: sqlite3.Connection, fast: FastRun, companies: List[FastCompanyResult]) -> int:
    meta = json.loads((fast.run_dir / "run.json").read_text(encoding="utf-8"))
    upsert(conn, "fast_run", {"run_dir": str(fast.run_dir.resolve()), "strategy_id": fast.strategy_id,
                              "strategy_version": fast.strategy_version, "data_cutoff": fast.data_cutoff,
                              "code_commit": meta.get("code_commit"),
                              "companyfacts_modified": (meta.get("companyfacts_zip") or {}).get("sec_last_modified"),
                              "imported_at": _now()}, ["run_dir"])
    run_id = conn.execute("SELECT id FROM fast_run WHERE run_dir=?", (str(fast.run_dir.resolve()),)).fetchone()["id"]
    for c in companies:
        upsert(conn, "company", {"cik": c.cik, "ticker": c.ticker, "name": c.name, "sic": c.record.get("sic"),
                                 "industry": c.classification.get("industry")}, ["cik"])
        upsert(conn, "deep_selection", {"fast_run_id": run_id, "cik": c.cik, "rank": c.rank, "quality": c.quality,
                                        "valuation": c.valuation, "combined": c.combined, "reason": c.selection_reason},
               ["fast_run_id", "cik"])
    conn.commit()
    return run_id


def _industry_rows(run_dir: Path, cutoff: str) -> Dict[str, Dict[str, Any]]:
    """{cik: industry_row with its FF12 industry} for the universe of the strategy of the run."""
    from src.financials import store

    uni = json.loads((run_dir / "universe.json").read_text(encoding="utf-8"))["companies"]
    entries = [{"cik": u["cik"], "symbol": u["ticker"], "industry": (u.get("classification") or {}).get("industry")} for u in uni]
    industry = {e["cik"]: e["industry"] for e in entries}
    out = {}
    for t, row in store.map_companies(S.industry_row, entries, cutoff):
        out[t["cik"]] = dict(row, industry=industry.get(t["cik"]))
    return out


def _market_base(cik: str, ticker: str, cutoff: str, cf) -> Optional[V.Base]:
    """Starting point of the valuation, with FAST's market data and catalog (same price, shares and debt)."""
    from src.fetch.sec_universe import load_universe
    from src.financials import store
    from src.financials.catalog import Company
    from src.screening.providers.yfinance_provider import YFinanceProvider

    entries = [u for u in load_universe(cutoff) if u["cik"] == cik]
    classes = store.targets(entries)[0]["classes_included"] if entries else [ticker]
    market = YFinanceProvider().get_market_data([ticker], data_cutoff=cutoff).get(ticker, {})
    c = Company(cf, dict(market, classes_included=classes), ticker, cutoff)
    price, cap, nd = c.value("price"), c.value("market_cap"), c.value("net_debt")
    rev, fcf = c.value("revenue_ttm"), c.value("fcf_after_sbc_ttm")
    if not (price and cap and rev and fcf is not None and nd is not None):
        return None
    return V.Base(revenue=rev, margin=fcf / rev, net_debt=nd, shares=cap / price, price=price)


def policy(strategy_id: str) -> V.Policy:
    v = load()["valuation"]
    return V.Policy(v["discount_rate"][strategy_id], v["terminal_growth"], v["explicit_years"], v["fade_years"])


def _signals(conn, analysis_id: int, cik: str, cf, doc_ids: List[str], industry_rows, base: Optional[V.Base],
             pol: V.Policy, business_model: Optional[str], cutoff: str, online: bool) -> List[S.Signal]:
    sigs = S.company_signals(cf, business_model)
    own = industry_rows.get(cik) or S.industry_row({}, cf)
    ind = own.get("industry") or "?"
    peers = [r for k, r in industry_rows.items() if r.get("industry") == ind and k != cik]
    sigs += S.industry_signals(own, peers, ind)
    docs = [conn.execute("SELECT * FROM document WHERE id=?", (d,)).fetchone() for d in doc_ids]
    events = [{"items": d["items"].split(","), "filed_at": d["filed_at"], "text": text_of(conn, d["id"])}
              for d in docs if d["form"] == "8-K" and d["section"] == "BODY"]
    sigs.append(S.leadership_auditor(events))
    sigs += insiders.signals(cik, cutoff, online) + segments.signals(cik, cutoff, online)
    for d in docs:
        if d["form"] == "10-K" and d["section"] in load()["signals"]["text_sections"]:
            name = "risk_factors_changed_share" if d["section"] == "1A" else "mdna_changed_share"
            s = S.text_change(d["changed_share"], name, d["filed_at"])
            if s:
                sigs.append(s)
    if base:
        sigs += [S.Signal("price", base.price, None, "precio en la fecha de corte (instantánea de mercado de FAST)"),
                 S.Signal("market_cap", base.market_cap, None, "capitalización"),
                 S.Signal("net_debt", base.net_debt, None, "deuda neta (con arrendamientos financieros)"),
                 S.Signal("enterprise_value", base.enterprise_value, None, "capitalización + deuda neta"),
                 S.Signal("revenue_ttm", base.revenue, None, "ingresos de 12 meses")]
        g = V.reverse_dcf(base, pol, *load()["valuation"]["reverse_dcf_growth_bounds"])
        sigs.append(S.Signal("reverse_dcf_growth", g, None,
                             f"crecimiento anual de los ingresos (años 1-5, margen actual {base.margin:.1%}) que descuenta el precio; "
                             f"tasa {pol.discount_rate:.0%}, terminal {pol.terminal_growth:.1%}"))
    S.checklist(sigs)
    conn.execute("DELETE FROM signal WHERE analysis_id=?", (analysis_id,))
    for s in sigs:
        conn.execute("INSERT INTO signal VALUES (?,?,?,?,?,?)", (analysis_id, s.name, s.value, s.as_of, s.detail, s.color))
    conn.commit()
    return sigs


def _base_text(base: Optional[V.Base], pol: V.Policy) -> str:
    if not base:
        return "Sin datos de mercado o de flujo de caja suficientes."
    return (f"Ingresos 12 meses {base.revenue / 1e6:,.0f} M$; margen (FCF − remuneración en acciones) {base.margin:.1%}; "
            f"precio {base.price:.2f} $; capitalización {base.market_cap / 1e6:,.0f} M$; deuda neta {base.net_debt / 1e6:,.0f} M$. "
            f"Política de valoración: tasa de descuento {pol.discount_rate:.0%}, crecimiento terminal {pol.terminal_growth:.1%}, "
            f"{pol.explicit_years} años explícitos y {pol.fade_years} de convergencia.")


def _numbers(conn, analysis_id: int, the: Dict[str, Any], anti: Optional[Dict[str, Any]], base: V.Base, pol: V.Policy) -> None:
    v = load()["valuation"]
    sc = {k: dict(the["scenarios"][k]) for k in ("bear", "base", "bull")}
    adj = (anti or {}).get("bear_adjustment") or {}
    for k in ("revenue_growth", "fcf_margin"):
        if adj.get(k) is not None:
            sc["bear"][k] = min(float(adj[k]), float(sc["bear"][k]))
            sc["bear"]["adjusted_by_antithesis"] = True
    conn.execute("DELETE FROM scenario WHERE analysis_id=?", (analysis_id,))
    conn.execute("DELETE FROM assumption WHERE analysis_id=?", (analysis_id,))
    probs = v["scenario_probabilities"]
    implied = V.reverse_dcf(base, pol, *v["reverse_dcf_growth_bounds"])
    if implied is not None:      # «what the price discounts»: worth the price by construction, no probability
        sc = {"price": {"revenue_growth": implied, "fcf_margin": base.margin, "narrative": "DCF inverso con el margen actual",
                        "evidence": ["S:reverse_dcf_growth"]}, **sc}
    for name, s in sc.items():
        rng = V.scenario_range(base, float(s["revenue_growth"]), float(s["fcf_margin"]), pol, v["range_discount_rate_step"])
        upsert(conn, "scenario", {"analysis_id": analysis_id, "name": name, "probability": probs.get(name),
                                  "probability_basis": "fija por política (config/deep.json)" if name in probs else "DCF inverso",
                                  "value_low": rng["low"], "value_mid": rng["mid"], "value_high": rng["high"]},
               ["analysis_id", "name"])
        for var, years in (("revenue_growth", (1, pol.explicit_years)), ("fcf_margin", (pol.explicit_years, pol.explicit_years))):
            ev = (adj.get("evidence") if s.get("adjusted_by_antithesis") else None) or s.get("evidence", [])
            why = (adj.get("why") if s.get("adjusted_by_antithesis") else None) or s.get("narrative", "")
            upsert(conn, "assumption", {"analysis_id": analysis_id, "scenario": name, "variable": var, "year_from": years[0],
                                        "year_to": years[1], "value": float(s[var]), "rationale": why, "evidence": ev},
                   ["analysis_id", "scenario", "variable"])
    conn.commit()


def _invalidation(conn, analysis_id: int, cik: str, the, anti, cf, cutoff: str) -> None:
    from src.deep.validate import check_rules

    ser = S.series(cf)
    available = {k: len(v) for k, v in ser.items()}
    rules = list(the.get("invalidation") or []) + list((anti or {}).get("extra_invalidation") or [])
    conn.execute("DELETE FROM invalidation WHERE analysis_id=?", (analysis_id,))
    for r in rules:
        if check_rules([r], available, "rule"):
            continue
        status, last = evaluate(r, ser[r["metric"]])
        conn.execute("INSERT INTO invalidation (analysis_id, cik, metric, operator, threshold, periods, description, "
                     "created_at, status, last_checked, last_values) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (analysis_id, cik, r["metric"], r["operator"], float(r["threshold"]), int(r["periods"]),
                      r.get("description", ""), cutoff, status, cutoff, json.dumps(last)))
    conn.commit()


def analyse(conn, fast: FastRun, run_id: int, comp: FastCompanyResult, online: bool, industry_rows) -> str:
    from src.financials import store

    cutoff = fast.data_cutoff
    upsert(conn, "analysis", {"cik": comp.cik, "fast_run_id": run_id, "cutoff": cutoff, "stage": "collect",
                              "deep_config_version": load()["version"], "code_commit": _commit(),
                              "created_at": _now(), "updated_at": _now()}, ["cik", "fast_run_id"])
    aid = conn.execute("SELECT id FROM analysis WHERE cik=? AND fast_run_id=?", (comp.cik, run_id)).fetchone()["id"]

    def stage(name: str) -> str:
        conn.execute("UPDATE analysis SET stage=?, updated_at=? WHERE id=?", (name, _now(), aid))
        conn.commit()
        return name

    doc_ids = collect(conn, comp.cik, cutoff, online)
    cf = store.load(comp.cik, cutoff)
    pol = policy(fast.strategy_id)
    base = _market_base(comp.cik, comp.ticker, cutoff, cf)
    if base:
        conn.execute("UPDATE analysis SET price=? WHERE id=?", (base.price, aid))
    sigs = _signals(conn, aid, comp.cik, cf, doc_ids, industry_rows, base, pol,
                    comp.classification.get("business_model"), cutoff, online)
    stage("reading")
    waiting = 0
    for d in doc_ids:
        waiting += read.read_document(conn, d, comp.name)[1]
    if waiting:
        logger.info(f"  {comp.ticker}: {waiting} fragmentos esperan al LLM")
        return "reading"

    facts_text, signals_text, pack = argue.evidence(conn, aid, comp.cik, cutoff, doc_ids)
    reverse = next((s for s in sigs if s.name == "reverse_dcf_growth"), None)
    ctx = {"analysis_id": aid, "name": comp.name, "ticker": comp.ticker, "cutoff": cutoff, "base_text": _base_text(base, pol),
           "reverse_text": (f"el precio descuenta un crecimiento anual de los ingresos del {reverse.value:.1%} en los años 1-5 "
                            f"con el margen actual del {base.margin:.1%} (S:reverse_dcf_growth). Es el escenario «lo que descuenta "
                            f"el precio»: vale exactamente el precio" if reverse and reverse.value is not None else "no calculable"),
           "signals_text": signals_text, "facts_text": facts_text, "pack": pack,
           "above_price": (lambda g, m: V.value_per_share(base, g, m, pol) > base.price) if base else None}
    available = {k: len(v) for k, v in S.series(cf).items()}
    flagged = [s.name for s in sigs if s.color in ("red", "amber")]
    the = argue.thesis(conn, ctx, flagged, available)
    if the is None:
        return stage("thesis")
    anti = argue.antithesis(conn, ctx, the, available)
    if anti is None:
        return stage("antithesis")
    if news.tone(conn, aid, comp.name, comp.ticker, cutoff, online) == "waiting":
        return stage("news")
    if base and the.get("scenarios"):
        _numbers(conn, aid, the, anti, base, pol)
    _invalidation(conn, aid, comp.cik, the, anti, cf, cutoff)
    report.write(conn, aid, fast)
    return stage("done")


def _commit() -> Optional[str]:
    import subprocess
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                              cwd=Path(__file__).resolve().parents[2]).stdout.strip() or None
    except OSError:
        return None


def run(run_dir: str, only: Optional[List[str]] = None, online: bool = True) -> Dict[str, str]:
    fast = read_fast_run(run_dir)
    companies = list(fast.deep_selected())
    if only:
        wanted = {o.upper() for o in only}
        companies = [c for c in companies if c.ticker.upper() in wanted or c.cik in wanted]
        if not companies:
            raise SystemExit(f"{', '.join(only)} no está en la selección para DEEP de {fast.run_dir.name}")
    conn = connect()
    run_id = _register(conn, fast, companies)
    logger.info(f"DEEP: {len(companies)} empresas de {fast.run_dir.name} (corte {fast.data_cutoff}, LLM: {llm.backend()})")
    industry_rows = _industry_rows(fast.run_dir, fast.data_cutoff)
    out = {}
    for comp in companies:
        logger.info(f"{comp.ticker} ({comp.name})")
        try:
            out[comp.ticker] = analyse(conn, fast, run_id, comp, online, industry_rows)
        except llm.QuotaExhausted as e:
            logger.warning(f"Cupo diario del LLM agotado ({e}). Vuelve a lanzar mañana: DEEP sigue donde lo dejó.")
            out[comp.ticker] = "quota"
            break
        except llm.Unavailable as e:
            logger.warning(f"  {comp.ticker}: ningún proveedor del LLM responde ahora ({str(e)[:200]}). Sigue con la siguiente.")
            out[comp.ticker] = "llm-unavailable"
    n = llm.pending()
    if n:
        logger.info(f"{n} peticiones esperan respuesta en {llm.queue_dir()} (skill deep-llm); después, vuelve a lanzar.")
    return out
