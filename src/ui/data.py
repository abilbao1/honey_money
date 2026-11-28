"""Thin read-only data loaders for the federales web UI.

Reads directly from existing artifacts (`data/federales.db`, `data/runs/`, `data/macro/`,
`data/technical/`, `data/cache/`) and reuses existing engine helpers without duplicating
any financial or strategy calculation.
"""
import csv
from datetime import date, timedelta
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple

from src.db import connect
from src.deep import fmt as F
from src.deep import html_report as HR
from src.deep import llm as deep_llm
from src.deep import report as R
from src.deep.config import default_profile, load as load_deep_cfg, strategy_profile
from src.deep.fast_reader import read_fast_run
from src.screening.config.settings import settings
from src.technical import report as TR


REPO_ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _db_path() -> Path:
    return settings.DATA_DIR / "federales.db"


def _connect_if_exists() -> Optional[sqlite3.Connection]:
    p = _db_path()
    if not p.is_file():
        return None
    return connect(p)


def _safe_float(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        f = float(v)
        return None if f != f else f
    except (TypeError, ValueError):
        return None


def _read_series_csv(path: Path, cutoff: Optional[str], years: int = 3) -> List[Tuple[str, float]]:
    if not path.is_file():
        return []
    start_iso = ""
    if cutoff and years > 0:
        try:
            start_iso = (date.fromisoformat(cutoff) - timedelta(days=365 * years)).isoformat()
        except ValueError:
            start_iso = ""
    pts: List[Tuple[str, float]] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            dt = (row.get("date") or row.get("datetime") or "").strip()[:10]
            if not dt:
                continue
            if start_iso and dt < start_iso:
                continue
            if cutoff and dt > cutoff:
                continue
            val = _safe_float(row.get("value") if "value" in row else row.get("close"))
            if val is not None:
                pts.append((dt, round(val, 4)))
    return pts


def list_strategies() -> List[Dict[str, str]]:
    cfg_dir = REPO_ROOT / "config" / "strategies"
    out: List[Dict[str, str]] = []
    if not cfg_dir.is_dir():
        return out
    for p in sorted(cfg_dir.glob("*.json")):
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            key = p.stem.replace("_", "-")
            out.append({
                "key": key,
                "strategy_id": raw.get("strategy_id", key.upper()),
                "version": raw.get("strategy_version", ""),
                "file": p.name,
            })
        except Exception:
            continue
    return out


def pending_llm_queue() -> List[Dict[str, Any]]:
    qdir = deep_llm.queue_dir()
    if not qdir.is_dir():
        return []
    items = []
    for p in sorted(qdir.glob("*.request.json")):
        if (qdir / p.name.replace(".request.json", ".response.json")).is_file():
            continue
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            items.append({
                "key": p.name.replace(".request.json", ""),
                "stage": raw.get("stage", ""),
                "ticker": raw.get("ticker", ""),
                "file": p.name,
            })
        except Exception:
            items.append({"key": p.stem, "stage": "", "ticker": "", "file": p.name})
    return items


# ---------------------------------------------------------------------------
# Macro
# ---------------------------------------------------------------------------

def list_macro_cutoffs() -> List[str]:
    mdir = settings.DATA_DIR / "macro"
    if not mdir.is_dir():
        return []
    cutoffs = []
    for p in mdir.glob("*.json"):
        cutoffs.append(p.stem)
    return sorted(cutoffs, reverse=True)


def load_macro_view(cutoff: Optional[str] = None, years: int = 3) -> Dict[str, Any]:
    cutoffs = list_macro_cutoffs()
    selected = cutoff if (cutoff and cutoff in cutoffs) else (cutoffs[0] if cutoffs else None)
    if not selected:
        return {"available": False, "cutoffs": [], "selected": None, "snap": None, "charts": {}}

    path = settings.DATA_DIR / "macro" / f"{selected}.json"
    snap = json.loads(path.read_text(encoding="utf-8"))

    cache_dir = settings.DATA_DIR / "cache" / "macro"
    us10y = _read_series_csv(cache_dir / "fred_DGS10.csv", selected, years=years)
    real10y = _read_series_csv(cache_dir / "fred_DFII10.csv", selected, years=years)
    hy = _read_series_csv(cache_dir / "fred_BAMLH0A0HYM2.csv", selected, years=years)
    bbb = _read_series_csv(cache_dir / "fred_BAMLC0A4CBBB.csv", selected, years=years)
    curve = _read_series_csv(cache_dir / "fred_T10Y2Y.csv", selected, years=years)
    vix = _read_series_csv(cache_dir / "yahoo_VIX.csv", selected, years=years)
    vix3m = _read_series_csv(cache_dir / "yahoo_VIX3M.csv", selected, years=years)

    # SPY with SMA200 computed over full history then sliced to display window
    spy_all = _read_series_csv(cache_dir / "yahoo_SPY.csv", selected, years=max(years + 2, 5))
    spy_start = (date.fromisoformat(selected) - timedelta(days=365 * years)).isoformat() if years > 0 else ""
    spy_pts: List[Tuple[str, float]] = []
    spy_sma200: List[Tuple[str, Optional[float]]] = []
    closes: List[float] = []
    for dt, val in spy_all:
        closes.append(val)
        sma = round(sum(closes[-200:]) / 200.0, 2) if len(closes) >= 200 else None
        if not spy_start or dt >= spy_start:
            spy_pts.append((dt, val))
            spy_sma200.append((dt, sma))

    charts = {
        "rates": {"us10y": us10y, "real10y": real10y},
        "credit": {"hy": hy, "bbb": bbb},
        "curve": {"curve": curve},
        "vix": {"vix": vix, "vix3m": vix3m},
        "spy": {"spy": spy_pts, "sma200": spy_sma200},
    }

    return {
        "available": True,
        "cutoffs": cutoffs,
        "selected": selected,
        "years": years,
        "snap": snap,
        "charts": charts,
    }


# ---------------------------------------------------------------------------
# FAST
# ---------------------------------------------------------------------------

def list_fast_runs() -> List[Dict[str, Any]]:
    rdir = settings.DATA_DIR / "runs"
    if not rdir.is_dir():
        return []
    runs = []
    for p in rdir.iterdir():
        if not p.is_dir():
            continue
        csv_path = p / "company_scores.csv"
        if not csv_path.is_file():
            continue
        meta: Dict[str, Any] = {}
        run_json = p / "run.json"
        if run_json.is_file():
            try:
                meta = json.loads(run_json.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        runs.append({
            "name": p.name,
            "path": str(p),
            "strategy": meta.get("strategy", p.name),
            "strategy_id": meta.get("strategy_id", p.name),
            "strategy_version": meta.get("strategy_version", ""),
            "data_cutoff": meta.get("data_cutoff", p.name[:10]),
            "code_commit": (meta.get("code_commit") or "")[:8],
        })
    # Sort newest cutoff first, preferring value-investing
    runs.sort(key=lambda r: (r["data_cutoff"], r["strategy_id"] == "VALUE_INVESTING", r["name"]), reverse=True)
    return runs


def load_fast_run_view(run_name: Optional[str] = None) -> Dict[str, Any]:
    runs = list_fast_runs()
    selected_meta = next((r for r in runs if r["name"] == run_name), runs[0] if runs else None)
    if not selected_meta:
        return {
            "available": False,
            "runs": [],
            "selected": None,
            "summary": {},
            "companies": [],
            "bias_report": "",
            "strategies": list_strategies(),
        }

    rpath = Path(selected_meta["path"])
    csv_path = rpath / "company_scores.csv"
    companies: List[Dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            selected_flag = str(row.get("selected", "")).strip().lower() in ("true", "1", "yes", "si", "sí")
            companies.append({
                "rank": int(float(row["rank"])) if row.get("rank") else None,
                "selected": selected_flag,
                "ticker": row.get("ticker", ""),
                "name": row.get("name", ""),
                "quality": _safe_float(row.get("quality")),
                "quality_before_penalties": _safe_float(row.get("quality_before_penalties")),
                "penalty_factor": _safe_float(row.get("penalty_factor")),
                "valuation": _safe_float(row.get("valuation")),
                "combined": _safe_float(row.get("combined")),
                "pillar_profitability": _safe_float(row.get("pillar_profitability")),
                "pillar_resilience": _safe_float(row.get("pillar_resilience")),
                "pillar_shareholder": _safe_float(row.get("pillar_shareholder")),
                "pillar_growth": _safe_float(row.get("pillar_growth")),
                "pillar_reinvestment": _safe_float(row.get("pillar_reinvestment")),
                "penalties": row.get("penalties", ""),
                "industry": row.get("industry", ""),
                "business_model": row.get("business_model", ""),
                "life_cycle": row.get("life_cycle_adjusted", ""),
                "ten_k_check": row.get("ten_k_check", ""),
                "reason": row.get("reason", ""),
            })

    # Optional funnel summary from filter.json
    funnel: Dict[str, Any] = {"scored": len(companies), "selected": sum(1 for c in companies if c["selected"])}
    filter_path = rpath / "filter.json"
    if filter_path.is_file():
        try:
            fdata = json.loads(filter_path.read_text(encoding="utf-8"))
            if isinstance(fdata, dict):
                records = fdata.get("companies") or fdata.get("results") or []
                if isinstance(records, list) and records:
                    funnel["universe"] = len(records)
                    funnel["passed_filter"] = sum(
                        1 for rec in records if rec.get("passed") or rec.get("status") == "PASS"
                    )
            elif isinstance(fdata, list):
                funnel["universe"] = len(fdata)
                funnel["passed_filter"] = sum(
                    1 for rec in fdata if rec.get("passed") or rec.get("status") == "PASS"
                )
        except Exception:
            pass

    # Link tickers that already have a finished DEEP analysis
    deep_by_ticker = _latest_deep_id_by_ticker()
    for c in companies:
        c["deep_id"] = deep_by_ticker.get(c["ticker"])

    bias_md = ""
    bias_path = rpath / "bias_report.md"
    if bias_path.is_file():
        bias_md = bias_path.read_text(encoding="utf-8")

    # Industries list for filter dropdown
    industries = sorted({c["industry"] for c in companies if c["industry"]})

    return {
        "available": True,
        "runs": runs,
        "selected": selected_meta,
        "summary": funnel,
        "companies": companies,
        "industries": industries,
        "bias_report": bias_md,
        "strategies": list_strategies(),
    }


# ---------------------------------------------------------------------------
# DEEP
# ---------------------------------------------------------------------------

def _stub_fast_run(run_dir: str, strategy_id: str, strategy_version: str, cutoff: str) -> Any:
    """Fallback when the original FAST run directory is no longer on disk (e.g. archived/control)."""
    return SimpleNamespace(
        run_dir=Path(run_dir),
        strategy_id=strategy_id or "VALUE_INVESTING",
        strategy_version=strategy_version or "",
        data_cutoff=cutoff or "",
        get=lambda _key: SimpleNamespace(
            quality=None, quality_before_penalties=None, pillars={}, penalties=(),
            valuation=None, combined=None, rank=None, deep_selected=True,
            selection_reason="", classification={}, record={},
        ),
    )


def _fast_for_analysis(conn: sqlite3.Connection, fast_run_id: Optional[int], fallback_cutoff: str) -> Any:
    if fast_run_id is None:
        return _stub_fast_run("unknown", "VALUE_INVESTING", "", fallback_cutoff)
    row = conn.execute("SELECT * FROM fast_run WHERE id=?", (fast_run_id,)).fetchone()
    if not row:
        return _stub_fast_run("unknown", "VALUE_INVESTING", "", fallback_cutoff)
    rdir = Path(row["run_dir"])
    if (rdir / "company_scores.json").is_file():
        try:
            return read_fast_run(str(rdir))
        except Exception:
            pass
    # Also try relative to current settings.DATA_DIR/runs/<name>
    alt = settings.DATA_DIR / "runs" / rdir.name
    if (alt / "company_scores.json").is_file():
        try:
            return read_fast_run(str(alt))
        except Exception:
            pass
    return _stub_fast_run(str(rdir), row["strategy_id"], row["strategy_version"], row["data_cutoff"])


def _latest_deep_id_by_ticker() -> Dict[str, int]:
    conn = _connect_if_exists()
    if not conn:
        return {}
    try:
        rows = conn.execute(
            "SELECT a.id, c.ticker FROM analysis a JOIN company c ON c.cik=a.cik "
            "WHERE a.stage='done' ORDER BY a.id ASC"
        ).fetchall()
        return {r["ticker"]: r["id"] for r in rows}
    finally:
        conn.close()


def _latest_tech_tickers() -> Dict[str, Dict[str, Any]]:
    conn = _connect_if_exists()
    if not conn:
        return {}
    try:
        rows = conn.execute(
            "SELECT * FROM technical_plan ORDER BY cutoff ASC, id ASC"
        ).fetchall()
        return {r["ticker"]: dict(r) for r in rows}
    except sqlite3.OperationalError:
        return {}
    finally:
        conn.close()


def list_deep_analyses(strategy_filter: Optional[str] = None, latest_only: bool = True) -> Dict[str, Any]:
    conn = _connect_if_exists()
    if not conn:
        return {"available": False, "rows": [], "strategies": [], "in_progress": [], "queue": pending_llm_queue()}
    try:
        all_done = conn.execute(
            "SELECT a.id, a.cik, a.fast_run_id, a.cutoff, a.price, a.deep_config_version, "
            "c.ticker, c.name, c.industry, f.strategy_id, f.strategy_version, f.run_dir "
            "FROM analysis a "
            "JOIN company c ON c.cik=a.cik "
            "LEFT JOIN fast_run f ON f.id=a.fast_run_id "
            "WHERE a.stage='done' ORDER BY a.id ASC"
        ).fetchall()

        in_prog = conn.execute(
            "SELECT a.id, c.ticker, c.name, a.cutoff, a.stage, f.strategy_id "
            "FROM analysis a JOIN company c ON c.cik=a.cik "
            "LEFT JOIN fast_run f ON f.id=a.fast_run_id "
            "WHERE a.stage!='done' ORDER BY a.id DESC"
        ).fetchall()

        strategies = sorted({r["strategy_id"] for r in all_done if r["strategy_id"]})

        # Keep latest per (cik, strategy_id) when latest_only=True
        picked: Dict[Tuple[str, str], sqlite3.Row] = {}
        ordered_rows: List[sqlite3.Row] = []
        for r in all_done:
            if strategy_filter and r["strategy_id"] != strategy_filter:
                continue
            if latest_only:
                picked[(r["cik"], r["strategy_id"] or "")] = r
            else:
                ordered_rows.append(r)
        selected_rows = list(picked.values()) if latest_only else ordered_rows

        tech_map = _latest_tech_tickers()
        fast_cache: Dict[int, Any] = {}
        entries: List[Dict[str, Any]] = []

        for r in selected_rows:
            frid = r["fast_run_id"]
            if frid not in fast_cache:
                fast_cache[frid] = _fast_for_analysis(conn, frid, r["cutoff"])
            fast = fast_cache[frid]
            prof = strategy_profile(r["strategy_id"]) if r["strategy_id"] else default_profile()
            d = R._load(conn, r["id"], profile=prof)
            ans = R.answers(d, fast, prof)
            text = {k: (nr["text"] or "") for k, nr in d["narrative"].items()}
            num = d["res"].get("numbers") or {}
            comp = num.get("comparison") or {}
            mos = num.get("margin_of_safety") or {}
            w_ret = num.get("weighted_return")
            pol = num.get("policy") or {}
            rate = float(pol.get("discount_rate", (prof.get("scenarios") or {}).get("discount_rate", 0.09)))
            w_col = R._return_color(w_ret, rate)
            rev = d.get("review")
            strengths = d.get("strengths") or []
            s_met = sum(1 for x in strengths if x["met"])

            q_colors = [
                (col if q.get("colored", True) else None)
                for q, (col, _, _) in zip(prof["questions"], ans)
            ]

            tech = tech_map.get(r["ticker"])
            entries.append({
                "id": r["id"],
                "cik": r["cik"],
                "ticker": r["ticker"],
                "name": r["name"],
                "industry": r["industry"] or "",
                "strategy_id": r["strategy_id"] or "",
                "strategy_version": r["strategy_version"] or "",
                "cutoff": r["cutoff"],
                "price": r["price"],
                "weighted_return": w_ret,
                "weighted_return_color": w_col,
                "weighted_value": comp.get("weighted_value"),
                "weighted_change": comp.get("weighted_change"),
                "mos_weighted": mos.get("weighted"),
                "mos_no_growth": mos.get("no_growth"),
                "risk_level": d["risk_level"],
                "risk_color": HR._risk_color(d["risk_level"]),
                "risk_detail": R._risk_detail(d, prof),
                "critical_reds": d.get("critical_reds", 0),
                "strengths_met": s_met,
                "strengths_total": len(strengths),
                "headline": R._headline_of(d, text),
                "q_colors": q_colors,
                "review_state": rev["thesis_state"] if rev else None,
                "review_state_color": HR._state_color(rev["thesis_state"]) if rev else "none",
                "alert_level": rev["alert_level"] if rev else None,
                "alert_label": rev["alert_label"] if rev else None,
                "alert_color": HR._alert_color(rev["alert_level"]) if rev else "none",
                "review_price": rev["price"] if rev else None,
                "review_return": rev["implied_return"] if rev else None,
                "review_cutoff": rev["cutoff"] if rev else None,
                "has_technical": bool(tech),
                "tech_status": tech["plan_status"] if tech else None,
                "tech_status_es": TR.STATUS_ES.get(tech["plan_status"], tech["plan_status"]) if tech else None,
            })

        entries.sort(key=lambda e: -(e["weighted_return"] if e["weighted_return"] is not None else -999.0))
        for idx, e in enumerate(entries, start=1):
            e["display_rank"] = idx

        return {
            "available": True,
            "rows": entries,
            "strategies": strategies,
            "strategy_filter": strategy_filter or "",
            "in_progress": [dict(x) for x in in_prog],
            "queue": pending_llm_queue(),
        }
    finally:
        conn.close()


def load_deep_company_view(analysis_id: int) -> Optional[Dict[str, Any]]:
    conn = _connect_if_exists()
    if not conn:
        return None
    try:
        row = conn.execute(
            "SELECT a.id, a.fast_run_id, a.cutoff, f.strategy_id "
            "FROM analysis a LEFT JOIN fast_run f ON f.id=a.fast_run_id WHERE a.id=?",
            (analysis_id,),
        ).fetchone()
        if not row:
            return None

        fast = _fast_for_analysis(conn, row["fast_run_id"], row["cutoff"])
        prof = strategy_profile(row["strategy_id"]) if row["strategy_id"] else default_profile()
        d = R._load(conn, analysis_id, profile=prof)
        ans = R.answers(d, fast, prof)
        text = {k: (nr["text"] or "") for k, nr in d["narrative"].items()}

        a = d["a"]
        num = d["res"].get("numbers") or {}
        comp = num.get("comparison") or {}
        mos = num.get("margin_of_safety") or {}
        w_ret = num.get("weighted_return")
        pol = num.get("policy") or {}
        rate = float(pol.get("discount_rate", (prof.get("scenarios") or {}).get("discount_rate", 0.09)))
        w_col = R._return_color(w_ret, rate)

        # 10 questions (summary cards + full detail HTML reusing html_report formatters)
        intro_txt = R._intro_of(d, text) or (ans[0][1] if ans else "")
        questions_view = []
        for i, (q, (color, short, lines)) in enumerate(zip(prof["questions"], ans), start=1):
            colored = q.get("colored", True)
            q_body = intro_txt if i == 1 else text.get(f"q{i}", short)
            full_lines = list(lines) + R.extra_detail_lines(q, d, include_scenario_table=False)
            questions_view.append({
                "num": i,
                "title": q["title"],
                "color": color if colored else None,
                "body_html": HR._inline(q_body),
                "short_html": HR._inline(short),
                "detail_html": HR._lines_to_html(full_lines),
            })

        # Structured chart payloads for Apache ECharts
        scenarios_chart = _build_deep_scenarios_chart(d)
        sensitivity_chart = _build_deep_sensitivity_chart(d)
        projection_chart = _build_deep_projection_chart(d)

        # Extra details: one-offs & evidence
        offs = d["res"].get("one_offs") or {}
        one_offs_html = ""
        if offs.get("items"):
            off_lines = [
                f"- {it['concept']}: {F.usd(it['amount'], 0, True)} al margen ({it['months']} meses a {it['end']}, "
                f"[{it['form']}]({it['url']})) — «{it['quote']}»"
                for it in offs["items"]
            ]
            one_offs_html = HR._lines_to_html(off_lines)
        evidence_html = HR._evidence_items_html(conn, d)
        scenario_table_html = HR._scenario_table_html(d)

        # Reviews history
        reviews = []
        for rv in conn.execute("SELECT * FROM review WHERE analysis_id=? ORDER BY id DESC", (analysis_id,)).fetchall():
            pd = json.loads(rv["path_detail"]) if rv["path_detail"] else {}
            reviews.append({
                "id": rv["id"],
                "cutoff": rv["cutoff"],
                "reviewed_at": rv["reviewed_at"],
                "reason": rv["reason"],
                "thesis_state": rv["thesis_state"],
                "state_color": HR._state_color(rv["thesis_state"]),
                "alert_level": rv["alert_level"],
                "alert_label": rv["alert_label"],
                "alert_cause": rv["alert_cause"],
                "alert_color": HR._alert_color(rv["alert_level"]),
                "price": rv["price"],
                "price_as_of": rv["price_as_of"] or rv["cutoff"],
                "implied_return": rv["implied_return"],
                "path_note": pd.get("note", "sin dato"),
                "text_html": HR._inline(rv["text"]) if rv["text"] else "",
            })

        # Check matching technical plan
        tech_map = _latest_tech_tickers()
        tech = tech_map.get(a["ticker"])

        # Other analyses for the same ticker (history selector)
        siblings = conn.execute(
            "SELECT a.id, a.cutoff, f.strategy_id FROM analysis a "
            "LEFT JOIN fast_run f ON f.id=a.fast_run_id "
            "WHERE a.cik=? AND a.stage='done' ORDER BY a.id DESC",
            (a["cik"],),
        ).fetchall()

        st = d.get("strengths") or []
        s_met = sum(1 for x in st if x["met"])

        return {
            "id": analysis_id,
            "ticker": a["ticker"],
            "name": a["name"],
            "cik": a["cik"],
            "industry": a["industry"] or "",
            "cutoff": a["cutoff"],
            "price": a["price"],
            "config_version": a["deep_config_version"],
            "strategy_id": fast.strategy_id,
            "strategy_version": fast.strategy_version,
            "fast_rank": d["sel"]["rank"] if d["sel"] else None,
            "rank": d["rank"],
            "warnings": [w.lstrip("> ") for w in R._invalid(d)],
            "headline_html": HR._inline(R._headline_of(d, text)),
            "weighted_return": w_ret,
            "weighted_return_color": w_col,
            "weighted_value": comp.get("weighted_value"),
            "weighted_change": comp.get("weighted_change"),
            "mos": mos,
            "show_mos": "margin_of_safety" in (prof.get("primary_metrics") or []),
            "risk_label": (prof.get("framing") or {}).get("danger_short_label", "Riesgo principal"),
            "risk_level": d["risk_level"],
            "risk_color": HR._risk_color(d["risk_level"]),
            "risk_detail": R._risk_detail(d, prof),
            "strengths": st,
            "strengths_met": s_met,
            "strengths_color": "green" if s_met >= 3 else "amber" if s_met >= 2 else "red",
            "questions": questions_view,
            "scenario_table_html": scenario_table_html,
            "one_offs_html": one_offs_html,
            "evidence_html": evidence_html,
            "reviews": reviews,
            "latest_review": reviews[0] if reviews else None,
            "charts": {
                "scenarios": scenarios_chart,
                "sensitivity": sensitivity_chart,
                "projection": projection_chart,
            },
            "tech": tech,
            "tech_status_es": TR.STATUS_ES.get(tech["plan_status"], tech["plan_status"]) if tech else None,
            "siblings": [dict(s) for s in siblings],
        }
    finally:
        conn.close()


def _build_deep_scenarios_chart(d: Dict[str, Any]) -> Dict[str, Any]:
    price = d["a"]["price"]
    num = d["res"].get("numbers") or {}
    prof = d.get("profile") or {}
    items = []
    for k, color in (("bear", "#dc2626"), ("base", "#2563eb"), ("bull", "#16a34a")):
        s = d["scen"].get(k)
        if s:
            items.append({
                "label": R.SCEN[k],
                "low": round(s["value_low"], 2),
                "mid": round(s["value_mid"], 2),
                "high": round(s["value_high"], 2),
                "color": color,
            })
    comp = num.get("comparison") or {}
    if comp.get("weighted_value"):
        w = round(comp["weighted_value"], 2)
        items.append({"label": "Ponderado", "low": w, "mid": w, "high": w, "color": "#0ea5e9"})
    if (prof.get("scenarios") or {}).get("show_no_growth_bar", True):
        ngv = d["sig"].get("no_growth_value_per_share")
        if ngv and ngv["value"] is not None:
            v = round(ngv["value"], 2)
            items.append({"label": "Sin crec.", "low": v, "mid": v, "high": v, "color": "#d97706"})
    return {"price": round(price, 2) if price else None, "items": items}


def _build_deep_sensitivity_chart(d: Dict[str, Any]) -> Dict[str, Any]:
    sens = (d["res"].get("numbers") or {}).get("sensitivity") or []
    if not sens:
        return {"mid": None, "items": []}
    drivers = set(load_deep_cfg()["valuation"]["sensitivity_drivers"])
    mid = round(sens[0]["mid"], 2)
    items = []
    for s in sens:
        items.append({
            "label": R.VAR.get(s["variable"], s["variable"]),
            "down": round(s["down"], 2),
            "up": round(s["up"], 2),
            "effect_pct": round(s["effect"] * 100, 1),
            "is_driver": s["variable"] in drivers,
        })
    return {"mid": mid, "items": items}


def _build_deep_projection_chart(d: Dict[str, Any]) -> Dict[str, Any]:
    years: List[str] = []
    series: Dict[str, List[Optional[float]]] = {}
    fcf_series: Dict[str, List[Optional[float]]] = {}
    for k in ("bear", "base", "bull"):
        rows = d["proj"].get(k) or []
        if rows and not years:
            years = [f"Año {r['year']}" for r in rows]
        if rows:
            series[k] = [round(r["revenue"] / 1e6, 1) if r["revenue"] is not None else None for r in rows]
            fcf_series[k] = [round(r["cash_flow"] / 1e6, 1) if r["cash_flow"] is not None else None for r in rows]
    return {"years": years, "revenue_m": series, "fcf_m": fcf_series}


# ---------------------------------------------------------------------------
# Technical
# ---------------------------------------------------------------------------

def list_technical_plans() -> List[Dict[str, Any]]:
    tdir = settings.DATA_DIR / "technical"
    latest_by_ticker: Dict[str, Dict[str, Any]] = {}

    if tdir.is_dir():
        for p in sorted(tdir.glob("*.json")):
            stem = p.stem
            if "_" not in stem:
                continue
            cutoff, ticker = stem.split("_", 1)
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                plan = raw.get("plan") or {}
                prof = raw.get("profile") or {}
                align = plan.get("price_valuation_alignment") or {}
                fc = plan.get("fundamental_context") or {}
                entry = {
                    "ticker": ticker,
                    "company_name": plan.get("company_name", ticker),
                    "cutoff": cutoff,
                    "analysis_id": plan.get("deep_analysis_id"),
                    "price": align.get("current_price"),
                    "max_price": align.get("maximum_acceptable_price"),
                    "distance_to_max_pct": align.get("distance_to_max_pct"),
                    "align_status": align.get("status"),
                    "align_es": TR.ALIGN_ES.get(align.get("status", ""), align.get("status", "")),
                    "plan_status": plan.get("plan_status"),
                    "plan_status_es": TR.STATUS_ES.get(plan.get("plan_status", ""), plan.get("plan_status", "")),
                    "regime": (prof.get("regime") or {}).get("value"),
                    "regime_es": TR.REGIME_ES.get((prof.get("regime") or {}).get("value", ""), ""),
                    "reliability": plan.get("technical_reliability"),
                    "thesis_state": fc.get("thesis_state"),
                    "alert_level": fc.get("alert_level"),
                    "beta": (prof.get("market_sensitivity") or {}).get("beta_2y_weekly"),
                    "allow_average_down": plan.get("allow_average_down"),
                    "allow_pyramiding": plan.get("allow_pyramiding"),
                    "json_path": str(p),
                }
                prev = latest_by_ticker.get(ticker)
                if not prev or cutoff >= prev["cutoff"]:
                    latest_by_ticker[ticker] = entry
            except Exception:
                continue

    order_priority = {
        "ENTER_INITIAL": 1,
        "ENTER_PARTIAL": 2,
        "WAIT_FOR_PULLBACK": 3,
        "WAIT_FOR_BREAKOUT": 4,
        "MONITOR_ONLY": 5,
        "PAUSE_FOR_EVENT": 6,
        "NO_VALID_ENTRY": 7,
        "REQUIRE_FUNDAMENTAL_REVIEW": 8,
    }
    rows = list(latest_by_ticker.values())
    rows.sort(key=lambda r: (order_priority.get(r["plan_status"], 99), r["ticker"]))
    return rows


def _status_badge_color(plan_status: Optional[str]) -> str:
    if plan_status in ("ENTER_INITIAL", "ENTER_PARTIAL"):
        return "green"
    if plan_status in ("WAIT_FOR_PULLBACK", "WAIT_FOR_BREAKOUT", "MONITOR_ONLY", "PAUSE_FOR_EVENT"):
        return "amber"
    if plan_status in ("REQUIRE_FUNDAMENTAL_REVIEW", "NO_VALID_ENTRY"):
        return "red"
    return "none"


def load_technical_chart_data(ticker: str, cutoff: Optional[str] = None, bars: int = 380) -> Dict[str, Any]:
    csv_path = settings.DATA_DIR / "cache" / "technical" / f"{ticker.upper()}_daily.csv"
    if not csv_path.is_file():
        return {"candles": [], "volume": [], "sma20": [], "sma50": [], "sma200": []}

    raw_rows: List[Dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            dt = (row.get("datetime") or row.get("date") or "").strip()[:10]
            if not dt or (cutoff and dt > cutoff):
                continue
            o, h, l, c = (
                _safe_float(row.get("open")),
                _safe_float(row.get("high")),
                _safe_float(row.get("low")),
                _safe_float(row.get("close")),
            )
            v = _safe_float(row.get("volume")) or 0.0
            if None in (o, h, l, c):
                continue
            raw_rows.append({"time": dt, "open": round(o, 2), "high": round(h, 2), "low": round(l, 2), "close": round(c, 2), "volume": v})

    raw_rows.sort(key=lambda r: r["time"])
    closes: List[float] = []
    sma20_all: List[Optional[float]] = []
    sma50_all: List[Optional[float]] = []
    sma200_all: List[Optional[float]] = []
    for r in raw_rows:
        closes.append(r["close"])
        n = len(closes)
        sma20_all.append(round(sum(closes[-20:]) / 20, 2) if n >= 20 else None)
        sma50_all.append(round(sum(closes[-50:]) / 50, 2) if n >= 50 else None)
        sma200_all.append(round(sum(closes[-200:]) / 200, 2) if n >= 200 else None)

    start_idx = max(0, len(raw_rows) - bars) if bars > 0 else 0
    candles, volume, sma20, sma50, sma200 = [], [], [], [], []
    for i in range(start_idx, len(raw_rows)):
        r = raw_rows[i]
        candles.append({"time": r["time"], "open": r["open"], "high": r["high"], "low": r["low"], "close": r["close"]})
        up = r["close"] >= r["open"]
        volume.append({"time": r["time"], "value": r["volume"], "color": "rgba(22,163,74,0.35)" if up else "rgba(220,38,38,0.35)"})
        if sma20_all[i] is not None:
            sma20.append({"time": r["time"], "value": sma20_all[i]})
        if sma50_all[i] is not None:
            sma50.append({"time": r["time"], "value": sma50_all[i]})
        if sma200_all[i] is not None:
            sma200.append({"time": r["time"], "value": sma200_all[i]})

    return {"candles": candles, "volume": volume, "sma20": sma20, "sma50": sma50, "sma200": sma200}


def load_technical_view(ticker: Optional[str] = None) -> Dict[str, Any]:
    plans = list_technical_plans()
    for p in plans:
        p["status_color"] = _status_badge_color(p["plan_status"])

    selected = next((p for p in plans if ticker and p["ticker"].upper() == ticker.upper()), plans[0] if plans else None)
    if not selected:
        return {"available": False, "plans": [], "selected": None, "bundle": None, "chart": {}, "labels": {}}

    bundle = json.loads(Path(selected["json_path"]).read_text(encoding="utf-8"))
    plan = bundle["plan"]
    profile = bundle["profile"]
    chart = load_technical_chart_data(selected["ticker"], cutoff=selected["cutoff"])

    # Price lines for TradingView Lightweight Charts
    align = plan["price_valuation_alignment"]
    inv = plan.get("technical_invalidation") or {}
    price_lines: List[Dict[str, Any]] = []
    if align.get("maximum_acceptable_price") is not None:
        price_lines.append({
            "price": align["maximum_acceptable_price"],
            "title": "Máx. aceptable DEEP",
            "color": "#dc2626",
            "style": "dashed",
            "width": 2,
        })
    att = align.get("attractive_range") or {}
    if att.get("high") is not None:
        price_lines.append({
            "price": att["high"],
            "title": "Rango atractivo (techo)",
            "color": "#16a34a",
            "style": "dotted",
            "width": 2,
        })
    if att.get("low") is not None:
        price_lines.append({
            "price": att["low"],
            "title": "Rango atractivo (suelo)",
            "color": "#15803d",
            "style": "dotted",
            "width": 1,
        })
    if inv.get("level") is not None:
        price_lines.append({
            "price": inv["level"],
            "title": "Invalidación técnica",
            "color": "#ea580c",
            "style": "dashed",
            "width": 1,
        })
    for idx, z in enumerate((profile.get("nearest_support_zones") or [])[:2], start=1):
        if z.get("center") is not None:
            price_lines.append({
                "price": z["center"],
                "title": f"Soporte {idx}",
                "color": "#0284c7",
                "style": "sparse",
                "width": 1,
            })
    chart["price_lines"] = price_lines

    labels = {
        "plan_status": TR.STATUS_ES.get(plan["plan_status"], plan["plan_status"]),
        "plan_color": _status_badge_color(plan["plan_status"]),
        "align": TR.ALIGN_ES.get(align["status"], align["status"]),
        "regime": TR.REGIME_ES.get(profile["regime"]["value"], profile["regime"]["value"]),
        "extension": TR.EXT_ES.get(profile["extension"]["extension_status"], profile["extension"]["extension_status"]),
    }

    return {
        "available": True,
        "plans": plans,
        "selected": selected,
        "bundle": bundle,
        "profile": profile,
        "plan": plan,
        "chart": chart,
        "labels": labels,
    }


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

def load_dashboard_summary() -> Dict[str, Any]:
    macro = load_macro_view(years=1)
    fast_runs = list_fast_runs()
    deep = list_deep_analyses(latest_only=True)
    tech_plans = list_technical_plans()
    for tp in tech_plans:
        tp["status_color"] = _status_badge_color(tp["plan_status"])

    deep_rows = deep.get("rows") or []
    alerts = [r for r in deep_rows if r.get("alert_level") is not None and r["alert_level"] >= 1]
    ready_to_enter = [t for t in tech_plans if t["plan_status"] in ("ENTER_INITIAL", "ENTER_PARTIAL")]
    blocked_tech = [t for t in tech_plans if t["plan_status"] == "REQUIRE_FUNDAMENTAL_REVIEW"]

    return {
        "macro": macro,
        "fast_runs": fast_runs[:5],
        "deep_rows": deep_rows,
        "deep_count": len(deep_rows),
        "deep_alerts": alerts,
        "tech_plans": tech_plans,
        "ready_to_enter": ready_to_enter,
        "blocked_tech": blocked_tech,
        "queue": pending_llm_queue(),
    }
