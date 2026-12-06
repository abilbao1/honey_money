"""Thin read-only data loaders for the federales web UI.

Reads directly from existing artifacts (`data/federales.db`, `data/runs/`, `data/macro/`,
`data/technical/`, `data/cache/`) and reuses existing engine helpers without duplicating
any financial or strategy calculation.
"""
import csv
from datetime import date, timedelta
import json
import os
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
from src.portfolio.market import sector_label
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


def strategy_label(strategy_id: Optional[str]) -> str:
    """The one display name of a strategy (config/portfolio.json `strategies`)."""
    from src.portfolio.config import load as load_pf_cfg

    return load_pf_cfg()["strategies"].get(str(strategy_id or "UNASSIGNED"), str(strategy_id or ""))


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


def llm_queue_state(running: bool) -> Dict[str, Any]:
    """What the assistant still has to answer, the answers no run has picked up yet, whether a task
    is running, and whether the LLM mode is active in Ajustes."""
    from src.deep import agent

    llm_on = deep_llm.is_llm_enabled()
    return {
        "queue": pending_llm_queue(),
        "answered": deep_llm.answered(),
        "running": running,
        "llm_enabled": llm_on,
        "mode": deep_llm.mode(),
        "mode_label": deep_llm.mode_label(deep_llm.mode()),
        "agent_label": agent.choices().get(agent.chosen(), ""),
    }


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

_FAST_REASONS_ES = [
    (r"rank (\d+): auto DEEP \(combined ([\d.]+) >= ([\d.]+)\)", r"Puesto \1: DEEP automático (puntuación \2 ≥ \3)"),
    (r"rank (\d+): combined ([\d.]+) >= ([\d.]+), capped at top (\d+) auto \(eligible manually\)",
     r"Puesto \1: puntuación \2 ≥ \3, pero fuera de las \4 automáticas (elegible a mano)"),
    (r"rank (\d+): eligible manually \(([\d.]+) <= ([\d.]+) < ([\d.]+)\)", r"Puesto \1: elegible a mano (puntuación \3, entre \2 y \4)"),
    (r"rank (\d+): combined ([\d.]+) < ([\d.]+) \(blocked for new DEEP\)", r"Puesto \1: puntuación \2 < \3 (sin DEEP nuevo)"),
    (r"rank (\d+): outside the (\d+) selected", r"Puesto \1: fuera de las \2 seleccionadas"),
    (r"rank (\d+) of (\d+) eligible", r"Puesto \1 de \2 elegibles"),
    (r"quality coverage incomplete \(a pillar without enough data\)", "calidad incompleta (un pilar sin datos suficientes)"),
    (r"quality ([\d.]+|None) < ([\d.]+)", r"calidad \1 < \2"),
    (r"no valuation score", "sin puntuación de valoración"),
]


_FAST_PENALTIES_ES = {
    "restatement": "reexpresión contable", "material_weakness": "debilidad material de control",
    "adverse_icfr": "opinión adversa sobre control interno", "late_filing": "presentación tardía",
    "extreme_leverage": "deuda extrema", "extreme_dilution": "dilución extrema", "serial_dilution": "dilución repetida",
    "chronic_underinvestment": "inversión insuficiente crónica", "debt_funded_payout": "reparto pagado con deuda",
    "low_f_score": "F-score bajo", "operating_loss": "pérdidas operativas", "short_runway": "poca caja para aguantar",
}
_FAST_TERMS_ES = {
    "ASSET_LIGHT": "poco capital", "HIGH_TURNOVER": "alta rotación", "CAPITAL_INTENSIVE": "intensivo en capital",
    "UNKNOWN": "sin clasificar", "MATURE": "madura", "GROWTH": "crecimiento", "MATCH": "coincide",
    "BLOCKED": "bloqueada", "MISMATCH": "no coincide",
}


def fast_penalties_es(text: str) -> str:
    """FAST penalties («extreme_leverage -16.91; …») in Spanish, for display."""
    import re

    def one(part: str) -> str:
        name, _, rest = part.strip().partition(" ")
        label = _FAST_PENALTIES_ES.get(name, name.replace("_", " "))
        return f"{label} {re.sub(r'(\d)\.(\d)', r'\1,\2', rest)}".strip()

    return "; ".join(one(p) for p in (text or "").split(";") if p.strip())


def fast_reason_es(reason: str) -> str:
    """The FAST selection reason (written in English in the run files) in Spanish, for display."""
    import re

    out = reason or ""
    for pat, repl in _FAST_REASONS_ES:
        out = re.sub(pat, repl, out)
    out = re.sub(r"(\d)\.(\d)", r"\1,\2", out)
    return out[:1].upper() + out[1:]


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


def _strategy_selection_cfg(strategy_id: str) -> Dict[str, Any]:
    """The FAST selection gate of a strategy (config/strategies/<id>.json `selection`)."""
    for p in (REPO_ROOT / "config" / "strategies").glob("*.json"):
        raw = json.loads(p.read_text(encoding="utf-8"))
        if raw.get("strategy_id") == strategy_id:
            return raw["selection"]
    raise KeyError(f"No hay configuración de FAST para la estrategia {strategy_id} en config/strategies/")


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
    sel_cfg = _strategy_selection_cfg(selected_meta["strategy_id"])
    qmin = float(sel_cfg["min_quality"])
    auto_t = float(sel_cfg["auto_threshold"])
    manual_t = float(sel_cfg["manual_threshold"])
    max_auto = int(sel_cfg["max_auto_companies"])

    # Optional coverage & CIK map from company_scores.json
    extra_by_ticker: Dict[str, Dict[str, Any]] = {}
    json_path = rpath / "company_scores.json"
    if json_path.is_file():
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            for rec in payload.get("companies") or []:
                extra_by_ticker[rec["ticker"]] = {
                    "cik": str(rec.get("cik") or "").zfill(10),
                    "covered": bool((rec.get("quality") or {}).get("covered", True)),
                    "gate": (rec.get("selection") or {}).get("gate"),
                }
        except Exception:
            pass

    companies: List[Dict[str, Any]] = []
    auto_used = 0
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            selected_flag = str(row.get("selected", "")).strip().lower() in ("true", "1", "yes", "si", "sí")
            tk = row.get("ticker", "")
            ex = extra_by_ticker.get(tk) or {}
            qual = _safe_float(row.get("quality"))
            comb = _safe_float(row.get("combined"))
            ten_k = (row.get("ten_k_check") or "").strip()
            covered = ex.get("covered", True)
            raw_gate = (row.get("gate") or ex.get("gate") or "").strip().lower()
            if not covered or qual is None or qual < qmin or comb is None or ten_k == "BLOCKED":
                gate = "blocked"
            elif comb >= auto_t:
                if auto_used < max_auto:
                    auto_used += 1
                    gate = "auto"
                else:
                    gate = "manual"
            elif comb >= manual_t:
                gate = "manual"
            elif raw_gate == "blocked":
                gate = "blocked"
            else:
                gate = "blocked"

            companies.append({
                "rank": int(float(row["rank"])) if row.get("rank") else None,
                "selected": selected_flag or gate == "auto",
                "gate": gate,
                "cik": ex.get("cik", ""),
                "covered": covered,
                "ticker": tk,
                "name": row.get("name", ""),
                "quality": qual,
                "quality_before_penalties": _safe_float(row.get("quality_before_penalties")),
                "penalty_factor": _safe_float(row.get("penalty_factor")),
                "valuation": _safe_float(row.get("valuation")),
                "combined": comb,
                "pillar_profitability": _safe_float(row.get("pillar_profitability")),
                "pillar_resilience": _safe_float(row.get("pillar_resilience")),
                "pillar_shareholder": _safe_float(row.get("pillar_shareholder")),
                "pillar_growth": _safe_float(row.get("pillar_growth")),
                "pillar_reinvestment": _safe_float(row.get("pillar_reinvestment")),
                "penalties": fast_penalties_es(row.get("penalties", "")),
                "industry": sector_label(row.get("industry", "")) if row.get("industry") else "",
                "business_model": _FAST_TERMS_ES.get(row.get("business_model", ""), row.get("business_model", "")),
                "life_cycle": _FAST_TERMS_ES.get(row.get("life_cycle_adjusted", ""), row.get("life_cycle_adjusted", "")),
                "ten_k_check": _FAST_TERMS_ES.get(ten_k, ten_k),
                "reason": fast_reason_es(row.get("reason", "")),
            })

    # Optional funnel summary from filter.json
    funnel: Dict[str, Any] = {
        "scored": len(companies),
        "selected": sum(1 for c in companies if c["gate"] == "auto"),
        "manual_eligible": sum(1 for c in companies if c["gate"] == "manual"),
        "blocked": sum(1 for c in companies if c["gate"] == "blocked"),
        "auto_threshold": auto_t,
        "manual_threshold": manual_t,
        "max_auto_companies": max_auto,
    }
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

    # Link tickers with matching (ticker, strategy_id) DEEP analysis, Watchlist and Portfolio status
    strat_id = selected_meta["strategy_id"]
    deep_by_pair = _latest_deep_id_by_pair()
    tracked_wl, tracked_pf = _tracked_sets(strat_id)
    for c in companies:
        tk_u = c["ticker"].upper()
        c["deep_id"] = deep_by_pair.get((tk_u, strat_id))
        c["in_watchlist"] = tk_u in tracked_wl
        c["in_portfolio"] = tk_u in tracked_pf
        c["can_send_deep"] = (c["gate"] in ("auto", "manual")) or c["in_watchlist"] or c["in_portfolio"]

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


def _latest_deep_id_by_pair() -> Dict[Tuple[str, str], int]:
    from src.deep.current import current_analyses

    conn = _connect_if_exists()
    if not conn:
        return {}
    try:
        rows = current_analyses(conn)
        return {(str(r["ticker"] or "").upper(), r["strategy_id"] or ""): int(r["id"]) for r in rows}
    finally:
        conn.close()


def _tracked_sets(strategy_id: str) -> Tuple[set, set]:
    conn = _connect_if_exists()
    if not conn:
        return set(), set()
    try:
        wl = {
            str(r["ticker"]).upper()
            for r in conn.execute(
                "SELECT ticker FROM watchlist_item WHERE strategy_id=? AND status='active'",
                (strategy_id,),
            ).fetchall()
        }
        pf = {
            str(r["ticker"]).upper()
            for r in conn.execute(
                "SELECT ticker FROM portfolio_position WHERE status='open'"
            ).fetchall()
        }
        return wl, pf
    except sqlite3.OperationalError:
        return set(), set()
    finally:
        conn.close()


def _latest_tech_by_pair() -> Dict[Tuple[str, str], Dict[str, Any]]:
    conn = _connect_if_exists()
    if not conn:
        return {}
    try:
        rows = conn.execute(
            "SELECT * FROM technical_plan ORDER BY cutoff ASC, id ASC"
        ).fetchall()
        out: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for r in rows:
            d = dict(r)
            out[(str(d["ticker"]).upper(), str(d.get("strategy_id") or ""))] = d
        return out
    except sqlite3.OperationalError:
        return {}
    finally:
        conn.close()


def list_deep_analyses(strategy_filter: Optional[str] = None, latest_only: bool = True) -> Dict[str, Any]:
    from src.deep.current import current_analyses, in_progress_analyses

    conn = _connect_if_exists()
    if not conn:
        return {"available": False, "rows": [], "strategies": [], "in_progress": [], "queue": pending_llm_queue()}
    try:
        if latest_only:
            selected_rows = current_analyses(conn, strategy=strategy_filter or None)
            strategies = sorted({r["strategy_id"] for r in current_analyses(conn) if r["strategy_id"]})
        else:
            all_done = conn.execute(
                "SELECT a.id, a.cik, a.fast_run_id, a.cutoff, a.mode, "
                "COALESCE(NULLIF(a.facts_as_of, ''), a.cutoff) AS facts_as_of, a.price, a.deep_config_version, "
                "c.ticker, c.name, c.industry, "
                "COALESCE(NULLIF(a.strategy_id, ''), f.strategy_id, '') AS strategy_id, "
                "f.strategy_version, f.run_dir "
                "FROM analysis a "
                "JOIN company c ON c.cik=a.cik "
                "LEFT JOIN fast_run f ON f.id=a.fast_run_id "
                "WHERE a.stage='done' ORDER BY a.id DESC"
            ).fetchall()
            strategies = sorted({r["strategy_id"] for r in all_done if r["strategy_id"]})
            selected_rows = [r for r in all_done if not strategy_filter or r["strategy_id"] == strategy_filter]

        in_prog = in_progress_analyses(conn)

        tech_map = _latest_tech_by_pair()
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
            rate = float(pol.get("discount_rate") or prof["scenarios"]["discount_rate"])
            w_col = R.return_color(w_ret, rate)
            rev = d.get("review")
            strengths = d.get("strengths") or []
            s_met = sum(1 for x in strengths if x["met"])

            q_colors = [
                (col if q.get("colored", True) else None)
                for q, (col, _, _) in zip(prof["questions"], ans)
            ]

            tk_u = str(r["ticker"]).upper()
            tech = tech_map.get((tk_u, r["strategy_id"] or "")) or tech_map.get((tk_u, ""))
            entries.append({
                "id": r["id"],
                "cik": r["cik"],
                "ticker": r["ticker"],
                "name": r["name"],
                "industry": r["industry"] or "",
                "strategy_id": r["strategy_id"] or "",
                "strategy_version": r["strategy_version"] or "",
                "cutoff": r["cutoff"],
                "facts_as_of": r["facts_as_of"],
                "mode": r["mode"] or "llm",
                "mode_label": deep_llm.mode_label(r["mode"]),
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
            "SELECT a.id, a.cik, a.fast_run_id, a.cutoff, a.mode, "
            "COALESCE(NULLIF(a.facts_as_of, ''), a.cutoff) AS facts_as_of, "
            "COALESCE(NULLIF(a.strategy_id, ''), f.strategy_id, '') AS strategy_id "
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
        rate = float(pol.get("discount_rate") or prof["scenarios"]["discount_rate"])
        w_col = R.return_color(w_ret, rate)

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
                "mode": rv["mode"] if "mode" in rv.keys() else ("llm" if rv["llm_key"] else "mechanical"),
                "mode_label": deep_llm.mode_label(rv["mode"] if "mode" in rv.keys() else ("llm" if rv["llm_key"] else "mechanical")),
                "needs_llm_review": bool(rv["needs_llm_review"]) if "needs_llm_review" in rv.keys() else False,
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

        # Check matching technical plan for (ticker, strategy_id)
        tech_map = _latest_tech_by_pair()
        tech = tech_map.get((str(a["ticker"]).upper(), fast.strategy_id or "")) or tech_map.get((str(a["ticker"]).upper(), ""))

        # Other analyses for the same ticker (history selector)
        siblings = conn.execute(
            "SELECT a.id, a.cutoff, a.mode, COALESCE(NULLIF(a.strategy_id, ''), f.strategy_id, '') AS strategy_id "
            "FROM analysis a LEFT JOIN fast_run f ON f.id=a.fast_run_id "
            "WHERE a.cik=? AND a.stage='done' ORDER BY a.id DESC",
            (a["cik"],),
        ).fetchall()

        st = d.get("strengths") or []
        s_met = sum(1 for x in st if x["met"])
        amode = row["mode"] or "llm"
        is_mech = amode == "mechanical"
        basic_data = d["res"].get("basic") if is_mech else None
        if basic_data is not None:
            basic_data = {**basic_data, "analysis_id": analysis_id, "cutoff": a["cutoff"], "facts_as_of": row["facts_as_of"]}

        from src.deep.current import pending_llm_triggers, superseded_llm_analysis
        superseded_llm = superseded_llm_analysis(conn, row)
        pending_llm = pending_llm_triggers(conn, a["cik"], fast.strategy_id)

        # Differential reconciliation against previous DEEP of same (cik, strategy_id) (LLM only)
        reconciliation = None
        if not is_mech:
            try:
                from src.deep import reconcile as REC

                reconciliation = REC.load_reconciliation(conn, analysis_id)
            except Exception:
                reconciliation = None

        return {
            "id": analysis_id,
            "mode": amode,
            "mode_label": deep_llm.mode_label(amode),
            "is_mechanical": is_mech,
            "facts_as_of": row["facts_as_of"],
            "basic": basic_data,
            "superseded_llm": dict(superseded_llm) if superseded_llm else None,
            "pending_llm_triggers": pending_llm,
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
            "reconciliation": reconciliation,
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
    latest_by_pair: Dict[Tuple[str, str], Dict[str, Any]] = {}

    if tdir.is_dir():
        for p in sorted(tdir.glob("*.json")):
            stem = p.stem
            if "_" not in stem:
                continue
            cutoff, rest = stem.split("_", 1)
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                plan = raw.get("plan") or {}
                prof = raw.get("profile") or {}
                align = plan.get("price_valuation_alignment") or {}
                fc = plan.get("fundamental_context") or {}
                ticker = str(plan.get("ticker") or rest.split("_", 1)[0]).upper()
                strat_id = str(fc.get("strategy_id") or plan.get("strategy_id") or "")
                entry = {
                    "ticker": ticker,
                    "strategy_id": strat_id,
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
                pair = (ticker, strat_id)
                prev = latest_by_pair.get(pair)
                if not prev or cutoff >= prev["cutoff"]:
                    latest_by_pair[pair] = entry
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
    rows = list(latest_by_pair.values())
    rows.sort(key=lambda r: (order_priority.get(r["plan_status"], 99), r["ticker"], r.get("strategy_id", "")))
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


def _build_technical_panel_payload(
    ticker: str,
    cutoff: Optional[str],
    profile: Dict[str, Any],
    plan: Dict[str, Any],
    explain: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Shared payload builder for `partials/technical_panel.html` (used by `/technical` and `/company/{ticker}`)."""
    chart = load_technical_chart_data(ticker, cutoff=cutoff)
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
        "profile": profile,
        "plan": plan,
        "explain": explain,
        "chart": chart,
        "labels": labels,
    }


def load_technical_view(ticker: Optional[str] = None, strategy_id: Optional[str] = None) -> Dict[str, Any]:
    plans = list_technical_plans()
    for p in plans:
        p["status_color"] = _status_badge_color(p["plan_status"])

    selected = None
    if ticker and strategy_id:
        selected = next(
            (p for p in plans if p["ticker"].upper() == ticker.upper() and (p.get("strategy_id") or "") == strategy_id),
            None,
        )
    if selected is None and ticker:
        selected = next((p for p in plans if p["ticker"].upper() == ticker.upper()), None)
    if selected is None and plans:
        selected = plans[0]

    if not selected:
        return {"available": False, "plans": [], "selected": None, "bundle": None, "chart": {}, "labels": {}}

    bundle = json.loads(Path(selected["json_path"]).read_text(encoding="utf-8"))
    plan = bundle["plan"]
    profile = bundle["profile"]
    explain = bundle.get("llm_commentary")
    payload = _build_technical_panel_payload(
        selected["ticker"], selected["cutoff"], profile, plan, explain=explain
    )
    return {
        **payload,
        "plans": plans,
        "selected": selected,
        "bundle": bundle,
    }


# ---------------------------------------------------------------------------
# Portfolio, Watchlist, Minimalist Dashboard & Settings (Data Quality Health)
# ---------------------------------------------------------------------------

def _load_portfolio_and_watchlist(as_of: Optional[str] = None) -> Tuple[Dict[str, Any], Dict[str, Any], Optional[str]]:
    """Loads Portfolio + Watchlist deterministically from SQLite + local caches (zero network on page load)."""
    from src.portfolio.config import load as load_pf_cfg
    from src.portfolio.market import fetch_eurusd, fetch_market_batch
    from src.portfolio.metrics import evaluate_portfolio, evaluate_watchlist, latest_fast_quality_map

    cut = as_of or date.today().isoformat()
    cfg = load_pf_cfg()
    conn = _connect_if_exists()
    if conn is None:
        empty_pf = {
            "as_of": cut, "fx_eurusd": None,
            "summary": {
                "open_count": 0, "closed_count": 0, "total_value_usd": 0.0, "total_value_eur": 0.0,
                "cash_eur": 0.0, "capital_eur": 0.0, "cash_weight": None,
                "cost_basis_usd": 0.0, "cost_basis_eur": 0.0, "unrealized_usd": 0.0, "unrealized_eur": 0.0,
                "realized_usd": 0.0, "realized_eur": 0.0, "dividends_net_usd": 0.0, "dividends_net_eur": 0.0,
                "total_pl_usd": 0.0, "total_pl_eur": 0.0, "stock_effect_eur": 0.0, "fx_effect_eur": 0.0,
                "total_return_usd": None, "total_return_eur": None, "twr_usd": None, "twr_eur": None,
                "spy_twr_usd": None, "spy_twr_eur": None, "excess_vs_spy_eur": None, "excess_vs_spy_usd": None,
                "mwr_usd": None, "mwr_eur": None, "span_days": 0, "mwr_short_period": False,
                "weighted_expected_return": None, "deep_coverage_weight": 0.0, "without_deep_weight": 0.0,
                "weighted_beta": None, "beta_coverage_weight": 0.0, "proposed_dividends_count": 0,
            },
            "open_positions": [], "closed_positions": [], "trades": [],
            "proposed_dividends": [], "confirmed_dividends": [], "splits": [],
            "by_strategy": [], "by_sector_ff12": [], "by_sector_ff48": [],
            "correlation": {"tickers": [], "matrix": {}, "alerts": []},
            "twr_series": [], "alerts": [],
        }
        empty_wl = {"as_of": cut, "active": [], "archived": [], "alerts": []}
        return empty_pf, empty_wl, None

    try:
        rows = conn.execute(
            "SELECT ticker FROM portfolio_position UNION SELECT ticker FROM watchlist_item"
        ).fetchall()
        bench = cfg["market"]["benchmark_symbol"]
        symbols = sorted({str(r["ticker"]).upper() for r in rows if r["ticker"]} | {bench})
        mkt = fetch_market_batch(symbols, cut, online=False, cfg=cfg)
        fx_df = fetch_eurusd(cut, online=False, cfg=cfg)
        fq = latest_fast_quality_map()
        pf = evaluate_portfolio(conn, mkt, fx_df, mkt.get(bench), cut, fast_quality=fq, cfg=cfg)
        wl = evaluate_watchlist(conn, mkt, fx_df, cut, fast_quality=fq, cfg=cfg)
        snap_row = conn.execute("SELECT MAX(as_of) AS last_as_of FROM portfolio_snapshot").fetchone()
        last_update = snap_row["last_as_of"] if snap_row and snap_row["last_as_of"] else None
        return pf, wl, last_update
    finally:
        conn.close()


def load_watchlist_view() -> Dict[str, Any]:
    from src.portfolio.config import load as load_pf_cfg

    _, wl, last_update = _load_portfolio_and_watchlist()
    macro = load_macro_view(years=1)
    cfg = load_pf_cfg()
    return {
        "watchlist": wl,
        "macro": macro,
        "last_update": last_update,
        "strategy_choices": [(k, v) for k, v in cfg["strategies"].items() if k != "UNASSIGNED"],
    }


def load_portfolio_view() -> Dict[str, Any]:
    from src.portfolio import journal as pf_journal
    from src.portfolio.config import load as load_pf_cfg
    from src.portfolio.metrics import build_opportunity_cost_points

    pf, wl, last_update = _load_portfolio_and_watchlist()
    opp = build_opportunity_cost_points(pf, wl)
    cfg = load_pf_cfg()
    for tr in pf.get("trades") or []:
        tr["exit_reason_label"] = pf_journal.exit_reason_label(tr.get("exit_reason"), cfg) if tr.get("exit_reason") else ""
    for cp in pf.get("closed_positions") or []:
        cp["close_reason_label"] = pf_journal.exit_reason_label(cp.get("close_reason"), cfg) if cp.get("close_reason") else "—"
    return {
        "portfolio": pf,
        "watchlist": wl,
        "opportunity_cost": opp,
        "last_update": last_update,
        "config": cfg,
        "strategy_choices": list(cfg["strategies"].items()),
        "exit_reasons": pf_journal.exit_reasons(cfg),
        "default_target_weight_pct": round(float(cfg["new_money"]["default_target_position_weight"]) * 100.0, 1),
    }


# ---------------------------------------------------------------------------
# Phase 5: Investment Journal, New Money Assistant & 360° Company View
# ---------------------------------------------------------------------------

def load_journal_view(ticker_filter: Optional[str] = None, strategy_filter: Optional[str] = None) -> Dict[str, Any]:
    """Loads the automatic Investment Journal: lessons by exit reason/strategy, closed post-sale
    evaluation vs S&P 500, frozen buy snapshots and dated personal notes."""
    from src.portfolio import journal as pf_journal
    from src.portfolio.config import load as load_pf_cfg
    from src.portfolio.market import fetch_market_batch

    today_iso = date.today().isoformat()
    cfg = load_pf_cfg()
    pf, _, last_update = _load_portfolio_and_watchlist(as_of=today_iso)
    conn = _connect_if_exists()
    if conn is None:
        return {
            "available": False,
            "closed_eval": {"positions": [], "by_reason": [], "by_strategy": [], "totals": {"count": 0}},
            "snapshots": [],
            "notes": [],
            "open_positions": [],
            "exit_reasons": pf_journal.exit_reasons(cfg),
            "note_tags": pf_journal.note_tags(cfg),
            "strategy_choices": list(cfg["strategies"].items()),
            "ticker_filter": "",
            "strategy_filter": "",
            "last_update": None,
        }

    try:
        bench = cfg["market"]["benchmark_symbol"]
        closed_tks = [cp["ticker"] for cp in pf.get("closed_positions") or []]
        mkt = fetch_market_batch(sorted(set(closed_tks) | {bench}), today_iso, online=False, cfg=cfg)
        closed_eval = pf_journal.evaluate_closed_positions(conn, pf, mkt, mkt.get(bench), today_iso, cfg=cfg)

        tk_f = (ticker_filter or "").strip().upper()
        st_f = (strategy_filter or "").strip()

        if tk_f or st_f:
            closed_eval["positions"] = [
                p for p in closed_eval["positions"]
                if (not tk_f or p["ticker"].upper() == tk_f) and (not st_f or p["strategy_id"] == st_f)
            ]

        snap_rows = conn.execute(
            "SELECT s.*, t.shares, t.commission_usd, t.notes AS trade_notes, t.voided_at "
            "FROM journal_trade_snapshot s JOIN portfolio_trade t ON t.id=s.trade_id "
            "WHERE t.voided_at IS NULL ORDER BY s.trade_date DESC, s.id DESC LIMIT 100"
        ).fetchall()
        snapshots: List[Dict[str, Any]] = []
        for sr in snap_rows:
            d = pf_journal._hydrate_snapshot(dict(sr))
            if tk_f and d["ticker"].upper() != tk_f:
                continue
            if st_f and d["strategy_id"] != st_f:
                continue
            d["strategy_label"] = cfg["strategies"].get(d["strategy_id"], d["strategy_id"])
            snapshots.append(d)

        notes = pf_journal.list_notes(conn)
        if tk_f:
            notes = [n for n in notes if n["ticker"].upper() == tk_f]
        if st_f:
            notes = [n for n in notes if not n["strategy_id"] or n["strategy_id"] == st_f]

        # Known tickers for filter & quick-note datalist
        known_rows = conn.execute(
            "SELECT ticker FROM portfolio_position UNION SELECT ticker FROM watchlist_item "
            "UNION SELECT ticker FROM journal_note WHERE archived_at IS NULL "
            "UNION SELECT DISTINCT c.ticker FROM analysis a JOIN company c ON c.cik=a.cik WHERE a.stage='done'"
        ).fetchall()
        known_tickers = sorted({str(r["ticker"]).upper() for r in known_rows if r["ticker"]})

        return {
            "available": True,
            "closed_eval": closed_eval,
            "snapshots": snapshots,
            "notes": notes,
            "open_positions": pf.get("open_positions") or [],
            "known_tickers": known_tickers,
            "exit_reasons": pf_journal.exit_reasons(cfg),
            "note_tags": pf_journal.note_tags(cfg),
            "strategy_choices": list(cfg["strategies"].items()),
            "ticker_filter": tk_f,
            "strategy_filter": st_f,
            "last_update": last_update,
        }
    finally:
        conn.close()


def load_allocate_view(
    amount: float = 0.0,
    currency: str = "EUR",
    strategy_filter: Optional[str] = None,
) -> Dict[str, Any]:
    """Loads the deterministic New Money Assistant crossing Macro, Portfolio, Watchlist, DEEP & Technical."""
    from src.portfolio import allocator as pf_alloc
    from src.portfolio.config import load as load_pf_cfg
    from src.portfolio.market import fetch_market_batch

    today_iso = date.today().isoformat()
    cfg = load_pf_cfg()
    pf, wl, last_update = _load_portfolio_and_watchlist(as_of=today_iso)
    macro_view = load_macro_view(years=1)
    macro_snap = macro_view.get("snap") if macro_view.get("available") else None

    conn = _connect_if_exists()
    if conn is None:
        return {
            "available": False,
            "result": None,
            "last_update": None,
            "strategy_choices": [(k, v) for k, v in cfg["strategies"].items() if k != "UNASSIGNED"],
        }
    try:
        bench = cfg["market"]["benchmark_symbol"]
        syms = {bench}
        for p in pf.get("open_positions") or []:
            syms.add(p["ticker"].upper())
        for w in wl.get("active") or []:
            syms.add(w["ticker"].upper())
        mkt = fetch_market_batch(sorted(syms), today_iso, online=False, cfg=cfg)
        res = pf_alloc.evaluate_new_money(
            conn=conn,
            amount=amount,
            currency=currency,
            portfolio_view=pf,
            watchlist_view=wl,
            market_data=mkt,
            macro_snap=macro_snap,
            as_of=today_iso,
            strategy_filter=strategy_filter or None,
            cfg=cfg,
        )
        return {
            "available": True,
            "result": res,
            "last_update": last_update,
            "strategy_choices": [(k, v) for k, v in cfg["strategies"].items() if k != "UNASSIGNED"],
        }
    finally:
        conn.close()


def load_company_360_view(
    ticker_or_cik: str,
    strategy_id: Optional[str] = None,
    analysis_id: Optional[int] = None,
    active_tab: str = "resumen",
) -> Optional[Dict[str, Any]]:
    """Unified 360° Company View across 5 internal tabs:
    1. Resumen y mi posición · 2. DEEP (10 preguntas) · 3. Técnico y plan de entrada ·
    4. Novedades, SEC e Insiders · 5. Diario e Hitos.
    Strictly multi-strategy safe under `(cik, strategy_id)`."""
    from src.monitoring.calendar import list_calendar_events
    from src.portfolio import allocator as pf_alloc
    from src.portfolio import journal as pf_journal
    from src.portfolio.config import load as load_pf_cfg
    from src.portfolio.market import fetch_eurusd, fetch_market_batch, latest_close, resolve_us_company
    from src.portfolio.metrics import deep_snapshot_for_pair, evaluate_portfolio, evaluate_watchlist, latest_fast_quality_map
    from src.portfolio.store import normalize_strategy_id

    today_iso = date.today().isoformat()
    cfg = load_pf_cfg()
    conn = _connect_if_exists()
    if conn is None:
        return None

    try:
        try:
            comp = resolve_us_company(conn, ticker_or_cik)
        except ValueError:
            return None

        cik = comp["cik"]
        ticker = comp["ticker"].upper()

        # Gather all strategies where this company exists (Portfolio, Watchlist, DEEP, Technical)
        open_pos_row = conn.execute(
            "SELECT * FROM portfolio_position WHERE cik=? AND status='open' ORDER BY id DESC LIMIT 1",
            (cik,),
        ).fetchone()
        pf_strat = open_pos_row["strategy_id"] if open_pos_row else None

        wl_rows = [
            dict(r) for r in conn.execute(
                "SELECT * FROM watchlist_item WHERE cik=? ORDER BY (status='active') DESC, strategy_id",
                (cik,),
            ).fetchall()
        ]
        deep_rows = [
            dict(r) for r in conn.execute(
                "SELECT a.id, a.cutoff, a.price, a.mode, "
                "COALESCE(NULLIF(a.facts_as_of, ''), a.cutoff) AS facts_as_of, "
                "COALESCE(NULLIF(a.strategy_id, ''), f.strategy_id, '') AS strategy_id "
                "FROM analysis a LEFT JOIN fast_run f ON f.id=a.fast_run_id "
                "WHERE a.cik=? AND a.stage='done' ORDER BY a.id DESC",
                (cik,),
            ).fetchall()
        ]
        tp_rows = [
            dict(r) for r in conn.execute(
                "SELECT DISTINCT strategy_id FROM technical_plan WHERE cik=? AND strategy_id != ''",
                (cik,),
            ).fetchall()
        ]

        strat_set: List[str] = []
        for s in (
            ([pf_strat] if pf_strat else [])
            + [r["strategy_id"] for r in wl_rows if r.get("status") == "active"]
            + [r["strategy_id"] for r in deep_rows if r.get("strategy_id")]
            + [r["strategy_id"] for r in tp_rows if r.get("strategy_id")]
        ):
            if s and s not in strat_set:
                strat_set.append(s)

        # Resolve selected strategy cleanly
        sel_strat = normalize_strategy_id(strategy_id) if strategy_id else ""
        if analysis_id:
            ar_match = next((r for r in deep_rows if int(r["id"]) == int(analysis_id)), None)
            if ar_match and ar_match["strategy_id"] and not sel_strat:
                sel_strat = ar_match["strategy_id"]
        if not sel_strat or (strat_set and sel_strat not in strat_set):
            if pf_strat:
                sel_strat = pf_strat
            elif strat_set:
                sel_strat = strat_set[0]
            else:
                sel_strat = "UNASSIGNED"

        available_strategies = []
        for sid in strat_set:
            has_d = any(r["strategy_id"] == sid for r in deep_rows)
            in_wl = any(r["strategy_id"] == sid and r["status"] == "active" for r in wl_rows)
            available_strategies.append({
                "strategy_id": sid,
                "label": cfg["strategies"].get(sid, sid),
                "is_selected": sid == sel_strat,
                "is_portfolio_strategy": sid == pf_strat,
                "has_deep": has_d,
                "in_watchlist": in_wl,
            })

        # Evaluate full portfolio + watchlist (needed for accurate real weight, correlation & closed post-sale)
        bench = cfg["market"]["benchmark_symbol"]
        all_tks_rows = conn.execute(
            "SELECT ticker FROM portfolio_position UNION SELECT ticker FROM watchlist_item"
        ).fetchall()
        syms = sorted({str(r["ticker"]).upper() for r in all_tks_rows if r["ticker"]} | {ticker, bench})
        mkt = fetch_market_batch(syms, today_iso, online=False, cfg=cfg)
        fx_df = fetch_eurusd(today_iso, online=False, cfg=cfg)
        fq = latest_fast_quality_map()
        pf = evaluate_portfolio(conn, mkt, fx_df, mkt.get(bench), today_iso, fast_quality=fq, cfg=cfg)
        wl = evaluate_watchlist(conn, mkt, fx_df, today_iso, fast_quality=fq, cfg=cfg)

        open_position = next((p for p in pf["open_positions"] if p["cik"] == cik), None)
        wl_for_strat = next((w for w in wl["active"] if w["cik"] == cik and w["strategy_id"] == sel_strat), None)
        wl_any = [w for w in wl["active"] if w["cik"] == cik]

        cur_px, px_date = latest_close(mkt.get(ticker), cutoff=today_iso)
        if cur_px is None and open_position:
            cur_px = open_position.get("price_usd")
            px_date = open_position.get("price_date")

        # DEEP analysis for selected strategy (prevalence rule by default; allow picking older version)
        from src.deep.current import current_analysis as _current_analysis

        strat_analyses = [r for r in deep_rows if r["strategy_id"] == sel_strat]
        sel_aid = None
        if analysis_id and any(int(r["id"]) == int(analysis_id) for r in strat_analyses):
            sel_aid = int(analysis_id)
        else:
            cur_a = _current_analysis(conn, cik, sel_strat) if sel_strat != "UNASSIGNED" else None
            if cur_a is not None:
                sel_aid = int(cur_a["id"])
            elif strat_analyses:
                sel_aid = int(strat_analyses[0]["id"])

        deep_view = load_deep_company_view(sel_aid) if sel_aid else None
        deep_live = deep_snapshot_for_pair(conn, cik, sel_strat, cur_px, today_iso)

        # Live Technical plan adjusted to REAL portfolio weight & user's target position weight
        default_tw = float(cfg["new_money"]["default_target_position_weight"])
        if open_position is not None:
            real_weight = float(open_position["weight"])
            eff_target_w = float(open_position["effective_target_weight"])
            is_custom_tw = bool(open_position["is_custom_target_weight"])
            fill_pct = float(open_position["position_fill_pct"])
        elif wl_for_strat is not None:
            real_weight = 0.0
            eff_target_w = float(wl_for_strat["effective_target_weight"])
            is_custom_tw = bool(wl_for_strat["is_custom_target_weight"])
            fill_pct = 0.0
        else:
            real_weight = 0.0
            eff_target_w = default_tw
            is_custom_tw = False
            fill_pct = 0.0

        macro_view = load_macro_view(years=1)
        macro_contract = (macro_view.get("snap") or {}).get("technical_contract") if macro_view.get("available") else None
        live_tech_raw = pf_alloc.recompute_live_technical_plan(
            conn=conn,
            cik=cik,
            strategy_id=sel_strat,
            as_of=today_iso,
            current_price_usd=cur_px,
            portfolio_weight=real_weight if open_position and open_position["strategy_id"] == sel_strat else 0.0,
            target_position_weight=eff_target_w,
            macro_contract=macro_contract,
        )
        if live_tech_raw["available"]:
            tech_panel = _build_technical_panel_payload(
                ticker=ticker,
                cutoff=today_iso,
                profile=live_tech_raw["profile"],
                plan=live_tech_raw["plan"],
                explain=live_tech_raw.get("explain"),
            )
            tech_panel["plan_cutoff"] = live_tech_raw["plan_cutoff"]
            tech_panel["analysis_id"] = live_tech_raw["analysis_id"]
        else:
            tech_panel = {"available": False, "reason": live_tech_raw.get("reason", "Sin plan técnico")}

        # Monitoring events, Finnhub context news & upcoming calendar for this company
        mon_rows = [
            dict(r) for r in conn.execute(
                "SELECT * FROM monitoring_event WHERE cik=? ORDER BY recommends_deep DESC, event_date DESC, id DESC LIMIT 60",
                (cik,),
            ).fetchall()
        ]
        pending_triggers = [
            e for e in mon_rows
            if (e["recommends_deep"] or e.get("severity") == "trigger") and e["status"] in ("unread", "read")
        ]
        context_events = [
            e for e in mon_rows
            if not (e["recommends_deep"] or e.get("severity") == "trigger") and e["status"] in ("unread", "read")
        ]
        history_events = [e for e in mon_rows if e["status"] in ("resolved", "dismissed")][:20]

        news_rows = [
            dict(r) for r in conn.execute(
                "SELECT * FROM company_news WHERE cik=? ORDER BY published_at DESC, id DESC LIMIT 25",
                (cik,),
            ).fetchall()
        ]
        cal_end = (date.fromisoformat(today_iso) + timedelta(days=180)).isoformat()
        cal_rows = [
            dict(r) for r in conn.execute(
                "SELECT * FROM calendar_event WHERE cik=? AND event_date >= ? AND event_date <= ? ORDER BY event_date ASC",
                (cik, today_iso, cal_end),
            ).fetchall()
        ]
        for cr in cal_rows:
            cr["kind_es"] = _CAL_KIND_ES.get(cr["event_type"], cr["event_type"])
            cr["status_es"] = "Confirmada" if cr["status"] == "confirmed" else "Estimada"

        # Milestones traffic light & unified Day-1 timeline & closed positions for this company
        milestones = pf_journal.load_company_milestones(conn, sel_aid)
        timeline = pf_journal.build_company_timeline(conn, cik, strategy_id=None, cfg=cfg)
        closed_eval_all = pf_journal.evaluate_closed_positions(conn, pf, mkt, mkt.get(bench), today_iso, cfg=cfg)
        company_closed = [p for p in closed_eval_all["positions"] if p["cik"] == cik]

        valid_tabs = ("resumen", "deep", "tecnico", "novedades", "diario")
        tab = active_tab if active_tab in valid_tabs else "resumen"

        return {
            "company": comp,
            "ticker": ticker,
            "cik": cik,
            "active_tab": tab,
            "today_iso": today_iso,
            "fx_eurusd": pf["fx_eurusd"],
            "price_usd": round(cur_px, 2) if cur_px is not None else None,
            "price_date": px_date,
            "selected_strategy": sel_strat,
            "selected_strategy_label": cfg["strategies"].get(sel_strat, sel_strat),
            "available_strategies": available_strategies,
            "portfolio_strategy": pf_strat,
            "open_position": open_position,
            "watchlist_item": wl_for_strat,
            "watchlist_all": wl_any,
            "position_sizing": {
                "portfolio_weight": real_weight,
                "target_weight": eff_target_w,
                "is_custom_target_weight": is_custom_tw,
                "default_target_weight": default_tw,
                "fill_pct": fill_pct,
            },
            "deep_live": deep_live,
            "deep_view": deep_view,
            "strat_analyses": strat_analyses,
            "selected_analysis_id": sel_aid,
            "tech_panel": tech_panel,
            "pending_triggers": pending_triggers,
            "pending_llm_triggers": (deep_view.get("pending_llm_triggers") if deep_view else []),
            "needs_llm_review": bool(deep_live.get("needs_llm_review")),
            "context_events": context_events,
            "history_events": history_events,
            "news": news_rows,
            "calendar": cal_rows,
            "milestones": milestones,
            "timeline": timeline,
            "company_closed": company_closed,
            "exit_reasons": pf_journal.exit_reasons(cfg),
            "note_tags": pf_journal.note_tags(cfg),
            "strategy_choices": list(cfg["strategies"].items()),
        }
    finally:
        conn.close()


def load_deep_diff_view(new_analysis_id: int, prev_analysis_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """Loads differential view comparing `new_analysis_id` against `prev_analysis_id` (or its immediate predecessor)."""
    from src.deep import reconcile as REC

    conn = _connect_if_exists()
    if conn is None:
        return None
    try:
        cur = conn.execute(
            "SELECT a.id, a.cik, a.cutoff, a.mode, c.ticker, c.name, "
            "COALESCE(NULLIF(a.strategy_id, ''), f.strategy_id, '') AS strategy_id "
            "FROM analysis a JOIN company c ON c.cik=a.cik LEFT JOIN fast_run f ON f.id=a.fast_run_id "
            "WHERE a.id=? AND a.stage='done'",
            (new_analysis_id,),
        ).fetchone()
        if not cur:
            return None
        sid = cur["strategy_id"]
        siblings = conn.execute(
            "SELECT a.id, a.cutoff, a.mode, COALESCE(NULLIF(a.strategy_id, ''), f.strategy_id, '') AS strategy_id "
            "FROM analysis a LEFT JOIN fast_run f ON f.id=a.fast_run_id "
            "WHERE a.cik=? AND COALESCE(NULLIF(a.strategy_id, ''), f.strategy_id, '')=? "
            "AND a.stage='done' AND a.mode='llm' ORDER BY a.id DESC",
            (cur["cik"], sid),
        ).fetchall()

        pid = prev_analysis_id or REC.previous_analysis_id(conn, cur["cik"], sid, new_analysis_id)
        if not pid:
            return {
                "available": False,
                "ticker": cur["ticker"],
                "name": cur["name"],
                "strategy_id": sid,
                "new_id": new_analysis_id,
                "new_cutoff": cur["cutoff"],
                "siblings": [dict(s) for s in siblings],
                "reconciliation": None,
            }
        rec = REC.load_reconciliation(conn, new_analysis_id)
        if rec is None or rec["prev_analysis_id"] != pid:
            diff = REC.compute_diff(conn, pid, new_analysis_id)
            rec = {
                "id": None,
                "prev_analysis_id": pid,
                "new_analysis_id": new_analysis_id,
                "cutoff": cur["cutoff"],
                "status": "python_only",
                "llm_key": None,
                "diff": diff,
                "summary": None,
                "updated_at": None,
            }
        return {
            "available": True,
            "ticker": cur["ticker"],
            "name": cur["name"],
            "strategy_id": sid,
            "new_id": new_analysis_id,
            "prev_id": pid,
            "siblings": [dict(s) for s in siblings],
            "reconciliation": rec,
        }
    finally:
        conn.close()


_CAL_COLORS = {
    "earnings": "#2563eb",
    "ex_dividend": "#16a34a",
    "dividend_pay": "#0d9488",
    "milestone": "#d97706",
}

_CAL_KIND_ES = {
    "earnings": "Resultados",
    "ex_dividend": "Ex-dividendo",
    "dividend_pay": "Pago dividendo",
    "milestone": "Hito DEEP",
}


def calendar_events_for_fullcalendar(
    start_iso: str,
    end_iso: str,
    scope: str = "all",
    event_type: str = "all",
) -> List[Dict[str, Any]]:
    from src.monitoring.calendar import list_calendar_events

    conn = _connect_if_exists()
    if conn is None:
        return []
    try:
        rows = list_calendar_events(conn, start_iso[:10], end_iso[:10], scope=scope, event_type=event_type)
        fc = []
        for r in rows:
            col = _CAL_COLORS.get(r["event_type"], "#475569")
            est = r["status"] != "confirmed"
            prefix = "~ " if est else ""
            fc.append({
                "id": str(r["id"]),
                "title": f"{prefix}{r['title']}",
                "start": r["event_date"],
                "allDay": True,
                "url": r["url"],
                "backgroundColor": col,
                "borderColor": col,
                "classNames": ["fc-ev-estimated"] if est else [],
                "extendedProps": {
                    "ticker": r["ticker"],
                    "kind_es": _CAL_KIND_ES.get(r["event_type"], r["event_type"]),
                    "event_type": r["event_type"],
                    "status": r["status"],
                    "status_es": "Confirmada" if r["status"] == "confirmed" else "Estimada",
                    "source": r["source"],
                    "time_hint": r["time_hint"],
                    "detail": r["detail"],
                    "in_portfolio": r["in_portfolio"],
                    "in_watchlist": r["in_watchlist"],
                },
            })
        return fc
    finally:
        conn.close()


def _load_weekly_summary(conn: sqlite3.Connection, today_iso: str) -> Dict[str, Any]:
    from src.monitoring.config import load as load_mon_cfg
    from src.monitoring.triggers import get_last_weekly_review, tracked_targets

    default_days = int(load_mon_cfg()["weekly_summary"]["default_days"])
    last_mark = get_last_weekly_review(conn)
    since_iso = last_mark[:10] if last_mark else (date.fromisoformat(today_iso) - timedelta(days=default_days)).isoformat()
    label = f"Desde tu última revisión ({since_iso})" if last_mark else f"Últimos {default_days} días (desde {since_iso})"

    rows = conn.execute(
        "SELECT * FROM monitoring_event WHERE (event_date >= ? OR SUBSTR(detected_at, 1, 10) >= ?) "
        "ORDER BY recommends_deep DESC, event_date DESC, id DESC",
        (since_iso, since_iso),
    ).fetchall()
    ev_list = [dict(r) for r in rows]
    triggers = [e for e in ev_list if e["recommends_deep"] and e["status"] in ("unread", "read")]
    context = [e for e in ev_list if not e["recommends_deep"] and e["status"] != "dismissed"]
    resolved = [e for e in ev_list if e["status"] == "resolved"]

    tracked = tracked_targets(conn)
    active_ciks = {e["cik"] for e in triggers + context}
    quiet = []
    seen_q = set()
    for t in tracked:
        if t["cik"] not in active_ciks and t["cik"] not in seen_q:
            seen_q.add(t["cik"])
            quiet.append({"cik": t["cik"], "ticker": t["ticker"], "name": t["name"],
                          "in_portfolio": t["in_portfolio"], "in_watchlist": t["in_watchlist"]})

    news_count = conn.execute(
        "SELECT COUNT(*) FROM company_news WHERE published_at >= ?",
        (since_iso,),
    ).fetchone()[0]
    return {
        "since_iso": since_iso,
        "last_reviewed_at": last_mark,
        "label": label,
        "triggers": triggers,
        "context": context,
        "resolved": resolved,
        "quiet_companies": quiet,
        "news_count": news_count,
        "tracked_count": len({t["cik"] for t in tracked}),
    }


def load_news_calendar_view(
    scope: str = "all",
    event_type: str = "all",
    agenda_days: int = 30,
    show_resolved: bool = False,
) -> Dict[str, Any]:
    """Unified view for `/news`: FullCalendar + 15/30/60d agenda + SEC/Insiders tray + weekly summary + grouped news."""
    from src.monitoring.calendar import list_calendar_events
    from src.monitoring.config import load as load_mon_cfg
    from src.monitoring.news import grouped_recent_news
    from src.monitoring.triggers import tracked_targets

    today_iso = date.today().isoformat()
    today_d = date.fromisoformat(today_iso)
    cfg = load_mon_cfg()
    conn = _connect_if_exists()
    if conn is None:
        return {
            "available": False,
            "today_iso": today_iso,
            "scope": scope,
            "event_type": event_type,
            "agenda_days": agenda_days,
            "agenda": [],
            "fc_events": [],
            "triggers": [],
            "context_events": [],
            "resolved_events": [],
            "quiet_companies": [],
            "news_groups": [],
            "weekly": None,
            "tracked_count": 0,
        }
    try:
        win_days = agenda_days if agenda_days in (15, 30, 60) else 30
        agenda_end = (today_d + timedelta(days=win_days)).isoformat()
        agenda_raw = list_calendar_events(conn, today_iso, agenda_end, scope=scope, event_type=event_type)
        for ev in agenda_raw:
            ev["kind_es"] = _CAL_KIND_ES.get(ev["event_type"], ev["event_type"])
            ev["status_es"] = "Confirmada" if ev["status"] == "confirmed" else "Estimada"

        fc_start = (today_d - timedelta(days=30)).isoformat()
        fc_end = (today_d + timedelta(days=180)).isoformat()
        fc_events = calendar_events_for_fullcalendar(fc_start, fc_end, scope=scope, event_type=event_type)

        ev_rows = conn.execute(
            "SELECT * FROM monitoring_event ORDER BY recommends_deep DESC, event_date DESC, id DESC LIMIT 200"
        ).fetchall()
        all_evs = [dict(r) for r in ev_rows]
        triggers = [
            e for e in all_evs
            if (e["recommends_deep"] or e.get("severity") == "trigger") and e["status"] in ("unread", "read")
        ]
        context_events = [
            e for e in all_evs
            if not (e["recommends_deep"] or e.get("severity") == "trigger") and e["status"] in ("unread", "read")
        ]
        resolved_events = [e for e in all_evs if e["status"] in ("resolved", "dismissed")][:40] if show_resolved else []

        tracked = tracked_targets(conn)
        busy_ciks = {e["cik"] for e in triggers + context_events}
        quiet_companies = []
        seen_q = set()
        for t in tracked:
            if t["cik"] not in busy_ciks and t["cik"] not in seen_q:
                seen_q.add(t["cik"])
                quiet_companies.append(t)

        news_groups = grouped_recent_news(conn, as_of=today_iso, days=int(cfg["news"]["display_days"]))
        weekly = _load_weekly_summary(conn, today_iso)
        return {
            "available": True,
            "today_iso": today_iso,
            "scope": scope,
            "event_type": event_type,
            "agenda_days": win_days,
            "agenda": agenda_raw,
            "fc_events": fc_events,
            "triggers": triggers,
            "context_events": context_events,
            "resolved_events": resolved_events,
            "show_resolved": show_resolved,
            "quiet_companies": quiet_companies,
            "news_groups": news_groups,
            "weekly": weekly,
            "tracked_count": len({t["cik"] for t in tracked}),
        }
    finally:
        conn.close()


def _upcoming_15_days(conn: Optional[sqlite3.Connection], today_iso: str) -> List[Dict[str, Any]]:
    """Upcoming 15 days for Homepage: reads unified `calendar_event` first, falling back to DEEP milestones."""
    if conn is None:
        return []
    horizon = (date.fromisoformat(today_iso) + timedelta(days=15)).isoformat()
    try:
        from src.monitoring.calendar import list_calendar_events

        cal_rows = list_calendar_events(conn, today_iso, horizon, scope="all", event_type="all")
        if cal_rows:
            return [
                {
                    "date": r["event_date"],
                    "ticker": r["ticker"],
                    "kind": _CAL_KIND_ES.get(r["event_type"], r["event_type"]),
                    "event_type": r["event_type"],
                    "status": r["status"],
                    "status_es": "Confirmada" if r["status"] == "confirmed" else "Estimada",
                    "title": r["title"],
                    "detail": r["detail"],
                    "url": r["url"],
                }
                for r in cal_rows[:12]
            ]
    except sqlite3.OperationalError:
        pass

    # Fallback when `calendar_event` has not been synced yet
    events: List[Dict[str, Any]] = []
    try:
        from src.deep.current import current_analyses as _current_analyses
        cur_ids = [int(a["id"]) for a in _current_analyses(conn)]
        if cur_ids:
            marks = ",".join("?" for _ in cur_ids)
            ms = conn.execute(
                "SELECT r.deadline, r.description, c.ticker, "
                "COALESCE(NULLIF(a.strategy_id, ''), f.strategy_id, '') AS strategy_id, a.id AS analysis_id "
                "FROM rule r JOIN analysis a ON a.id=r.analysis_id JOIN company c ON c.cik=a.cik "
                "LEFT JOIN fast_run f ON f.id=a.fast_run_id "
                f"WHERE r.kind='confirm' AND r.deadline IS NOT NULL AND r.deadline >= ? AND r.deadline <= ? "
                f"AND a.id IN ({marks}) "
                "ORDER BY r.deadline ASC",
                (today_iso, horizon, *cur_ids),
            ).fetchall()
        else:
            ms = []
        for r in ms:
            events.append({
                "date": r["deadline"][:10],
                "ticker": r["ticker"],
                "kind": "Hito DEEP",
                "event_type": "milestone",
                "status": "confirmed",
                "status_es": "Confirmada",
                "title": r["description"],
                "url": f"/deep/{r['analysis_id']}",
            })

    except sqlite3.OperationalError:
        pass
    events.sort(key=lambda e: (e["date"], e["ticker"]))
    return events[:12]


def load_user_settings_view() -> Dict[str, Any]:
    """The user's adjustable settings grouped for the Ajustes form, with values written as typed."""
    from src import user_settings

    def shown(kind: str, v: Any) -> str:
        if v is None:
            return ""
        if kind == "pct":
            return F.num(v * 100, 1).removesuffix(",0")
        if kind == "tranches":
            return " / ".join(F.num(x * 100, 1).removesuffix(",0") for x in v)
        if kind == "money":
            return F.num(v, 2).removesuffix(",00")
        if kind == "days":
            return str(int(v))
        return str(v)

    groups: Dict[str, List[Dict[str, Any]]] = {}
    for r in user_settings.rows():
        groups.setdefault(r["group"], []).append({
            **r, "shown": shown(r["kind"], r["value"]), "default_shown": shown(r["kind"], r["default"]),
            "unit": {"pct": "%", "money": "€", "days": "días"}.get(r["kind"], ""),
        })
    return {"groups": groups, "any_overridden": any(r["overridden"] for g in groups.values() for r in g)}


def load_settings_health_view() -> Dict[str, Any]:
    """Loads `federales health` reports and pending/recent LLM proposals for Settings · Data Quality."""
    from src.financials import health
    from src.financials.config import load_config

    conn = _connect_if_exists()
    cfg = health.config()
    labels = {r["id"]: r["label"] for r in cfg["categories"]}
    fd = json.loads(health.FINANCIAL_DATA.read_text(encoding="utf-8"))
    concepts = sorted(load_config().concepts.keys())
    no_model_why = health.no_model()

    if conn is None:
        return {
            "available": False,
            "runs": [],
            "pending_proposals": [],
            "decided_proposals": [],
            "concepts": concepts,
            "financial_data_version": fd.get("version"),
            "no_model_why": no_model_why,
            "category_labels": labels,
        }

    try:
        rows = conn.execute(
            "SELECT run_dir, strategy_id, cutoff, review, recorded_at FROM data_quality_run "
            "ORDER BY cutoff DESC, recorded_at DESC"
        ).fetchall()
        seen_strats = set()
        reports: List[Dict[str, Any]] = []
        for r in rows:
            sid = r["strategy_id"]
            if sid in seen_strats:
                continue
            seen_strats.add(sid)
            try:
                rep = health.report(conn, r["run_dir"])
            except Exception:
                continue
            raw_rev = (r["review"] or "").strip()
            if raw_rev == "done":
                rev_es, rev_color = "hecha", "green"
            elif raw_rev == "waiting":
                rev_es, rev_color = "esperando a la skill", "amber"
            elif raw_rev.startswith("skipped"):
                rev_es, rev_color = "omitida sin modelo", "none"
            elif rep["review_due"]:
                rev_es, rev_color = "pendiente de revisar", "amber"
            else:
                rev_es, rev_color = "no hace falta", "green"

            cat_rows = []
            for k in sorted(set(rep["categories"]) | set(rep["categories_before"]), key=lambda x: -rep["categories"].get(x, 0)):
                cat_rows.append({
                    "id": k,
                    "label": labels.get(k, k),
                    "now": rep["categories"].get(k, 0),
                    "before": rep["categories_before"].get(k, 0),
                })

            reports.append({
                "run_dir": r["run_dir"],
                "run_name": Path(r["run_dir"]).name,
                "strategy_id": sid,
                "cutoff": r["cutoff"],
                "previous_cutoff": rep["previous_cutoff"],
                "companies": rep["companies"],
                "categories": cat_rows,
                "regressions": rep["regressions"],
                "regressions_count": len({c["cik"] for c in rep["regressions"]}),
                "review_due": rep["review_due"],
                "review_reasons": rep["review_reasons"],
                "review_status_es": rev_es,
                "review_color": rev_color,
                "review_raw": raw_rev,
            })

        pending = health.proposals(conn, status="pending")
        all_props = health.proposals(conn, status=None)
        decided = [p for p in all_props if p["status"] != "pending"][:15]
        for p in pending + decided:
            p["category_label"] = labels.get(p["category"], p["category"])

        return {
            "available": True,
            "runs": reports,
            "pending_proposals": pending,
            "decided_proposals": decided,
            "concepts": concepts,
            "financial_data_version": fd.get("version"),
            "no_model_why": no_model_why,
            "category_labels": labels,
        }
    finally:
        conn.close()


# Label of each home inbox item: only objective triggers and thesis alerts say «Revisar DEEP».
_ATTENTION_PILL = {
    "concentration_position": "Peso de la posición",
    "concentration_sector": "Peso del sector",
    "above_ceiling": "Sobre el techo DEEP",
    "correlation": "Correlación",
    "corporate_action_notice": "Evento corporativo",
    "deep_alert": "Alerta de tesis",
    "watchlist_price": "Precio",
}


def _first_steps(last_update: Optional[str], deep_count: int, wl_count: int, trades: int) -> Dict[str, Any]:
    """Checklist for a new installation; each step is ticked from the real state of data/."""
    from src import user_settings

    ua = os.getenv("SEC_USER_AGENT", "").strip()
    saved = user_settings.stored()
    steps = [
        {"label": "Escribe tu identificación para la SEC (SEC_USER_AGENT en el fichero .env)",
         "done": bool(ua) and "example" not in ua and "ejemplo" not in ua, "url": None},
        {"label": "Revisa tus Ajustes: liquidez disponible y modo de análisis (con o sin LLM)",
         "done": bool(saved), "url": "/settings"},
        {"label": "Pulsa «Actualizar» para traer precios, Macro, avisos y calendario",
         "done": bool(last_update), "url": None},
        {"label": "Lanza el filtro FAST de una estrategia", "done": bool(list_fast_runs()), "url": "/fast"},
        {"label": "Analiza con DEEP alguna empresa seleccionada", "done": deep_count > 0, "url": "/deep"},
        {"label": "Añade empresas a la Watchlist o registra tu primera operación",
         "done": wl_count > 0 or trades > 0, "url": "/watchlist"},
    ]
    done = sum(s["done"] for s in steps)
    return {"steps": steps, "done": done, "total": len(steps), "complete": done == len(steps)}


def _discover() -> List[Dict[str, Any]]:
    """Latest FAST run per strategy with its age and how many companies it selected for DEEP."""
    today = date.today()
    out, seen = [], set()
    for r in list_fast_runs():
        if r["strategy_id"] in seen or r["name"].startswith("control_"):
            continue
        seen.add(r["strategy_id"])
        v = load_fast_run_view(r["name"])
        fun = v.get("summary") or {}
        try:
            age = (today - date.fromisoformat(r["data_cutoff"][:10])).days
        except ValueError:
            age = None
        out.append({
            "name": r["name"], "strategy_id": r["strategy_id"], "label": strategy_label(r["strategy_id"]),
            "cutoff": r["data_cutoff"], "age_days": age,
            "auto": fun.get("selected", 0), "manual": fun.get("manual_eligible", 0), "scored": fun.get("scored", 0),
        })
    return out


def _deep_progress() -> Dict[str, Any]:
    """Analyses in progress and the state of the LLM queue, for the «Continuar DEEP» button."""
    from src.deep.current import in_progress_analyses

    conn = _connect_if_exists()
    try:
        todo = in_progress_analyses(conn) if conn else []
        llm_on = deep_llm.is_llm_enabled(conn)
    finally:
        if conn:
            conn.close()
    active = [f"{a['ticker'] or a['cik']} ({strategy_label(a['strategy_id'])})" for a in todo if not a.get("paused_needs_llm")]
    paused = [f"{a['ticker'] or a['cik']} ({strategy_label(a['strategy_id'])})" for a in todo if a.get("paused_needs_llm")]
    return {
        "in_progress": active,
        "paused_in_progress": paused,
        "llm_enabled": llm_on,
        "answered": deep_llm.answered(),
        "waiting": deep_llm.pending(),
    }


def load_dashboard_summary() -> Dict[str, Any]:
    """Minimalist 4-block homepage payload: (1) Macro 1-line strip + full Update button,
    (2) 3-tier 'Requiere tu atención' inbox + weekly summary, (3) Compact Portfolio pulse,
    (4) Real Upcoming 15 days from unified calendar."""
    today_iso = date.today().isoformat()
    macro = load_macro_view(years=1)
    pf, wl, last_update = _load_portfolio_and_watchlist(as_of=today_iso)

    needs_review: List[Dict[str, Any]] = []
    context_items: List[Dict[str, Any]] = []

    m = macro.get("snap") if macro.get("available") else None
    tac = (m or {}).get("tactical") or {}
    if tac.get("alert_level"):
        context_items.append({
            "kind": "macro_alert",
            "severity": "red" if tac["alert_level"] >= 3 else "amber",
            "title": f"Aviso Macro «{tac['alert_label']}» (nivel {tac['alert_level']} de 3): conviene revisar la Watchlist",
            "detail": tac.get("note", ""),
            "url": "/watchlist",
            "cta": "Revisar Watchlist",
        })

    # Proposed dividends waiting 1-click confirmation
    if pf["proposed_dividends"]:
        n_div = len(pf["proposed_dividends"])
        tks = ", ".join(sorted({d["ticker"] for d in pf["proposed_dividends"]})[:5])
        context_items.append({
            "kind": "proposed_dividends",
            "severity": "green",
            "title": f"{n_div} dividendo(s) propuesto(s) para confirmar en 1 clic",
            "detail": f"Empresas: {tks}. Retención 15 % precalculada y editable.",
            "url": "/portfolio#dividendos",
            "cta": "Confirmar dividendos",
        })

    # Objective monitoring events (Phase 4 triggers & context)
    conn = _connect_if_exists()
    upcoming: List[Dict[str, Any]] = []
    weekly: Optional[Dict[str, Any]] = None
    quiet_companies: List[Dict[str, Any]] = []
    recent_news_groups: List[Dict[str, Any]] = []
    try:
        if conn is not None:
            upcoming = _upcoming_15_days(conn, today_iso)
            try:
                from src.monitoring.news import grouped_recent_news
                from src.monitoring.triggers import tracked_targets

                mon_rows = conn.execute(
                    "SELECT * FROM monitoring_event WHERE status IN ('unread', 'read') "
                    "ORDER BY recommends_deep DESC, event_date DESC, id DESC LIMIT 60"
                ).fetchall()
                from src.deep.current import resolvable_without_llm_types
                numeric_ev = set(resolvable_without_llm_types())
                llm_on_dash = deep_llm.is_llm_enabled(conn)
                for mr in mon_rows:
                    needs_llm_ev = bool(mr["recommends_deep"] and mr["event_type"] not in numeric_ev and not llm_on_dash)
                    item = {
                        "event_id": mr["id"],
                        "kind": mr["event_type"],
                        "ticker": mr["ticker"],
                        "strategy_id": mr["strategy_id"],
                        "event_date": mr["event_date"],
                        "status": mr["status"],
                        "severity": "red" if mr["recommends_deep"] else ("green" if mr["severity"] == "positive" else "amber"),
                        "title": mr["title"],
                        "detail": mr["detail"],
                        "url": mr["url"] or "/news",
                        "cta": "Ver fuente" if (mr["url"] or "").startswith("http") else "Ver detalle",
                        "recommends_deep": bool(mr["recommends_deep"]),
                        "needs_llm_review": needs_llm_ev,
                    }
                    if mr["recommends_deep"]:
                        needs_review.append(item)
                    else:
                        context_items.append(item)

                recent_news_groups = grouped_recent_news(conn, as_of=today_iso, max_per_company=3)
                weekly = _load_weekly_summary(conn, today_iso)
                busy = {e.get("ticker") for e in needs_review + context_items if e.get("ticker")}
                seen_q = set()
                for t in tracked_targets(conn):
                    if t["ticker"] not in busy and t["ticker"] not in seen_q:
                        seen_q.add(t["ticker"])
                        quiet_companies.append(t)
            except sqlite3.OperationalError:
                pass

            try:
                n_prop = conn.execute("SELECT COUNT(*) FROM data_quality_proposal WHERE status='pending'").fetchone()[0]
                if n_prop > 0:
                    context_items.append({
                        "kind": "data_quality_proposals",
                        "severity": "amber",
                        "title": f"{n_prop} propuesta(s) de calidad de datos pendientes de revisar",
                        "detail": "Etiquetas XBRL sugeridas por `federales health` listas para aceptar, ajustar o rechazar.",
                        "url": "/settings",
                        "cta": "Ir a Ajustes",
                    })
            except sqlite3.OperationalError:
                pass
    finally:
        if conn is not None:
            conn.close()

    # Portfolio & Watchlist alerts: severe ones to needs_review, opportunities/info to context_items
    for al in pf["alerts"] + wl["alerts"]:
        entry = {**al, "cta": "Ver detalle", "pill": _ATTENTION_PILL.get(al.get("kind"), "Atención")}
        if al.get("severity") == "red" or al.get("kind") == "deep_alert":
            needs_review.append(entry)
        else:
            context_items.append(entry)

    # Also surface any finished DEEP company with alert >= 2 not already listed
    seen_deep_alerts = {(a.get("ticker"), a.get("kind")) for a in needs_review}
    deep = list_deep_analyses(latest_only=True)
    for r in deep.get("rows") or []:
        if r.get("alert_level") is not None and r["alert_level"] >= 2 and (r["ticker"], "deep_alert") not in seen_deep_alerts:
            needs_review.append({
                "kind": "deep_alert",
                "severity": "red" if r["alert_level"] >= 3 else "amber",
                "ticker": r["ticker"],
                "strategy_id": r["strategy_id"],
                "recommends_deep": True,
                "title": f"{r['ticker']} (DEEP) — Alerta nivel {r['alert_level']} ({r['alert_label']})",
                "detail": f"Estrategia {strategy_label(r['strategy_id'])} · estado de tesis: {r['review_state']}.",
                "url": f"/company/{r['ticker']}?strategy={r['strategy_id']}&tab=deep",
                "cta": "Abrir 360°",
            })

    sev_ord = {"red": 0, "amber": 1, "green": 2, "none": 3}
    needs_review.sort(key=lambda x: (sev_ord.get(x.get("severity", "none"), 9), x.get("title", "")))
    context_items.sort(key=lambda x: (sev_ord.get(x.get("severity", "none"), 9), x.get("title", "")))
    attention = needs_review + context_items

    return {
        "macro": macro,
        "last_update": last_update,
        "attention": attention,
        "needs_review": needs_review,
        "context_items": context_items,
        "quiet_companies": quiet_companies,
        "recent_news_groups": recent_news_groups,
        "weekly": weekly,
        "portfolio": pf["summary"],
        "watchlist_count": len(wl["active"]),
        "deep_count": len(deep.get("rows") or []),
        "upcoming_15d": upcoming,
        "queue": pending_llm_queue(),
        "first_steps": _first_steps(last_update, len(deep.get("rows") or []), len(wl["active"]), len(pf.get("trades") or [])),
        "discover": _discover(),
        "deep_progress": _deep_progress(),
    }
