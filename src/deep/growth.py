"""Three-way independent growth estimation (triangulation) for DEEP:

1. Bottom-Up (Years 1-2): Python computes deseasonalized run-rate, XBRL segment sum-of-parts
   (ONLY when segments cover >= 85% of total revenue), forward book/RPO, organic growth and
   active official guidance; then a BLIND LLM call sees only those numbers + contract/order/
   guidance/segment facts (no base rates, no sector S-curve, no stock price) to estimate Y1-Y2.
2. Top-Down + S-Curve (Years 1-5 & terminal, SEC listed sector): Python computes point-in-time
   listed US sector revenue (SIC4 if >= 8 peers, else FF48), company share, leader share,
   3y/5y sector growth and baseline logistic S-curve; then a BLIND LLM call sees only sector
   structure + competition/moat facts (no run-rate/guidance, no historical analogs, no price)
   to propose plausible 5-year share targets (bear/base/bull), and Python computes the exact
   S-curve 5y CAGR and Year-5/terminal growth.
3. Historical Analogs (pure Python): strictly point-in-time kNN peers from companyfacts.zip
   matched on FF48 sector + size + 1y growth + 3y trend + acceleration + operating margin,
   returning empirical P25/P50/P75 for Y1, Y2, 5y CAGR, year-by-year path (A1..A5), empirical
   long-run Year-5 growth, and the 4 empirically verified regime-break symptoms.

Finally, Python computes the discrepancy spread across the 3 pathways (flagging >= 8 pts as
high discrepancy) and hands all three blind views to the thesis stage for synthesis.
"""
import json
import logging
import math
import re
import statistics
import zipfile
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.deep import fmt as F
from src.deep import signals as S
from src.deep.argue import ask_valid
from src.deep.collect import cache_dir
from src.deep.config import ROOT, load, prompt
from src.deep.validate import Pack, check_claims
from src.financials.config import load_config
from src.financials.facts import CompanyFacts
from src.screening.config.settings import settings

logger = logging.getLogger(__name__)

def _tri_cfg() -> Dict[str, float]:
    return load()["growth_triangulation"]


_SEG_RE = re.compile(r"ingresos de (\d+) meses ([\d.,]+) M\$ \((\d+)\s?% (de los ingresos totales|del total del eje)(?:, parte de ([^)]+))?\)")


# ---------------------------------------------------------------------------
# Compact SEC annual panel (cached once per cutoff for <0.1s lookups)
# ---------------------------------------------------------------------------

def _ff48_cfg() -> Dict[str, Any]:
    return json.loads((ROOT / "config" / "industries_ff48.json").read_text(encoding="utf-8"))


def _ff48_of(sic: str, cfg: Dict[str, Any]) -> str:
    try:
        code = int(str(sic))
    except ValueError:
        return cfg["other"]
    return next((k for k, rs in cfg["industries"].items() if any(lo <= code <= hi for lo, hi in rs)), cfg["other"])


_ZIP_POOL: Dict[str, zipfile.ZipFile] = {}


def _extract_panel_company(args) -> Tuple[str, str, str, Dict[str, Any]]:
    """Worker: extract annual 10-K revenue, operating margin, goodwill, debt, FCF, capex/D&A."""
    zip_path, cik, sic4, ff48, tags = args
    z = _ZIP_POOL.get(zip_path)
    if z is None:
        z = zipfile.ZipFile(zip_path)
        _ZIP_POOL[zip_path] = z
    try:
        facts = json.loads(z.read(f"CIK{cik}.json")).get("facts", {}).get("us-gaap", {})
    except (KeyError, ValueError):
        return cik, sic4, ff48, {}

    def flow(tlist: List[str]) -> Dict[int, Tuple[str, float]]:
        out: Dict[int, Tuple[str, float]] = {}
        for t in tlist:
            for f in facts.get(t, {}).get("units", {}).get("USD", []):
                if f.get("form") not in ("10-K", "10-K/A") or not f.get("start") or not f.get("end"):
                    continue
                try:
                    days = (date.fromisoformat(f["end"]) - date.fromisoformat(f["start"])).days
                except ValueError:
                    continue
                if not 345 <= days <= 385:
                    continue
                fy = int(f["end"][:4])
                fl = f.get("filed") or "9999-12-31"
                v = float(f["val"])
                p = out.get(fy)
                if p is None or fl < p[0] or (fl == p[0] and abs(v) > abs(p[1])):
                    out[fy] = (fl, v)
        return out

    rev = flow(tags["rev"])
    if len(rev) < 2:
        return cik, sic4, ff48, {}
    oi = flow(tags["oi"])
    ser: Dict[str, List[Any]] = {}
    for fy, (fl, r) in rev.items():
        if r > 0:
            om = round(oi[fy][1] / r, 4) if fy in oi else None
            ser[str(fy)] = [round(r, 1), om, fl]
    return cik, sic4, ff48, ser


_SEC_PANEL_CACHE: Dict[str, Dict[str, Any]] = {}


def load_sec_panel(cutoff: str, workers: int = 6) -> Dict[str, Any]:
    """Load (or build & cache) compact SEC annual panel for `cutoff` (memoized in-process).
    Schema: {cik: {sic4, ff48, ser: {fy_str: [rev, op_margin, filed]}}}."""
    if cutoff in _SEC_PANEL_CACHE:
        return _SEC_PANEL_CACHE[cutoff]
    dest = cache_dir() / f"sec_panel_{cutoff}.json"
    if dest.is_file():
        data = json.loads(dest.read_text(encoding="utf-8"))
        _SEC_PANEL_CACHE[cutoff] = data
        return data
    sic_path = settings.DATA_DIR / "sec_edgar" / "sic_codes.json"
    if not (settings.FACTS_ZIP_PATH.is_file() and sic_path.is_file()):
        return {}
    logger.info(f"Building SEC annual panel cache for growth triangulation (cutoff {cutoff})...")
    ff_cfg = _ff48_cfg()
    sic_map = json.loads(sic_path.read_text(encoding="utf-8"))
    cfg_fin = load_config().concepts
    tags = {
        "rev": list(cfg_fin["revenue"].tags["us-gaap"]),
        "oi": list(cfg_fin["operating_income"].tags["us-gaap"]),
    }
    zip_path = str(settings.FACTS_ZIP_PATH)
    with zipfile.ZipFile(zip_path) as z:
        avail = set(z.namelist())
    tasks = [
        (zip_path, cik, str(info.get("sic") or ""), _ff48_of(str(info.get("sic") or ""), ff_cfg), tags)
        for cik, info in sic_map.items()
        if f"CIK{cik}.json" in avail
    ]
    out: Dict[str, Any] = {}
    with ProcessPoolExecutor(workers) as ex:
        for cik, sic4, ff48, ser in ex.map(_extract_panel_company, tasks, chunksize=150):
            if ser:
                # Filter to filings on or before cutoff
                filt = {fy: v for fy, v in ser.items() if v[2] <= cutoff}
                if len(filt) >= 2:
                    out[cik] = {"sic4": sic4, "ff48": ff48, "ser": filt}
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    _SEC_PANEL_CACHE[cutoff] = out
    return out


# ---------------------------------------------------------------------------
# Pathway 1: Bottom-Up Python numbers (Years 1-2)
# ---------------------------------------------------------------------------

def segment_sum_of_parts(sigs: List[S.Signal], rev_ttm: Optional[float] = None,
                         min_coverage: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """Sum-of-parts 2-year segment projection from XBRL segment signals.
    ONLY computed if non-child segments on an operating/product axis cover >= `min_coverage`
    of ACTUAL total revenue (never a partial axis like Gift Card + Royalty). Flags when segments
    are in distinct growth phases (spread >= 15 pts)."""
    if min_coverage is None:
        min_coverage = float(_tri_cfg()["segment_min_coverage"])
    axes: Dict[str, List[Dict[str, Any]]] = {}
    for s in sigs:
        if not s.name.startswith("segment:") or s.value is None:
            continue
        parts = s.name.split(":", 2)
        if len(parts) != 3:
            continue
        _, axis, label = parts
        if axis not in ("StatementBusinessSegments", "ProductOrService"):
            continue
        m = _SEG_RE.search(s.detail or "")
        if not m or m.group(5):   # skip hierarchical children ("parte de ...")
            continue
        months = int(m.group(1))
        rev_m = float(m.group(2).replace(",", ""))
        share = int(m.group(3)) / 100.0
        basis = m.group(4)
        axes.setdefault(axis, []).append({
            "name": label, "rev_m": rev_m, "share": share, "growth": float(s.value),
            "months": months, "basis": basis,
        })

    best: Optional[Dict[str, Any]] = None
    for axis in ("StatementBusinessSegments", "ProductOrService"):
        rows = axes.get(axis) or []
        if len(rows) < 2:
            continue
        tot0 = sum(r["rev_m"] for r in rows)
        if tot0 <= 0:
            continue
        # Reject partial axes ("del total del eje") unless verified against actual rev_ttm
        is_total_basis = all(r["basis"] == "de los ingresos totales" for r in rows)
        months = rows[0]["months"]
        if rev_ttm and rev_ttm > 0:
            ann_ratio = (tot0 * 1e6 * (12.0 / max(months, 1))) / rev_ttm
            # Allow modest single-quarter seasonality when basis is already total revenue, else enforce >= min_coverage
            min_ann = 0.55 if (is_total_basis and months == 3) else min_coverage
            if ann_ratio < min_ann or ann_ratio > 1.65:
                continue
        elif not is_total_basis:
            continue
        cov = sum(r["share"] for r in rows)
        if cov < min_coverage or cov > 1.08:
            continue
        # Clamp individual segment extrapolations conservatively to [-50%, +80%] to avoid wild explosions
        y1_tot = sum(r["rev_m"] * (1.0 + max(-0.50, min(0.80, r["growth"]))) for r in rows)
        y2_tot = sum(r["rev_m"] * ((1.0 + max(-0.50, min(0.80, r["growth"]))) ** 2) for r in rows)
        g_y1 = y1_tot / tot0 - 1.0
        g_y2 = y2_tot / y1_tot - 1.0 if y1_tot > 0 else g_y1
        major = [r for r in rows if r["share"] >= 0.08]
        spread = (max(r["growth"] for r in major) - min(r["growth"] for r in major)) if len(major) >= 2 else 0.0
        cand = {
            "axis": axis,
            "coverage": round(cov, 3),
            "segments": sorted(
                [{"name": r["name"], "rev_m": r["rev_m"], "share": r["share"], "growth": r["growth"]} for r in rows],
                key=lambda r: -r["rev_m"],
            ),
            "y1_growth": g_y1,
            "y2_growth": g_y2,
            "mix_shift_y2_vs_y1": g_y2 - g_y1,
            "distinct_phases": spread >= 0.15,
            "phase_spread": spread,
        }
        if best is None or (axis == "StatementBusinessSegments" and best["axis"] != axis):
            best = cand
    return best


def bottom_up_summary(cf: CompanyFacts, sigs: List[S.Signal], active_guidance: Dict[str, Any],
                      rev_ttm: Optional[float]) -> Dict[str, Any]:
    """Assemble every deterministic bottom-up input (Y1-Y2) without blindly averaging outliers."""
    by = {s.name: s.value for s in sigs}
    rr = S.deseasonalized_run_rate(cf)
    sop = segment_sum_of_parts(sigs, rev_ttm=rev_ttm)
    g_rev_guid = None
    if "revenue" in (active_guidance or {}) and rev_ttm and rev_ttm > 0:
        gr = active_guidance["revenue"]
        mid = (gr["low"] + gr["high"]) / 2.0
        g_rev_guid = {
            "fiscal_year": gr["fiscal_year"], "end": gr["end"],
            "low_usd": gr["low"], "high_usd": gr["high"], "mid_usd": mid,
            "implied_y1_growth": mid / rev_ttm - 1.0,
        }
    return {
        "revenue_ttm_usd": rev_ttm,
        "revenue_ttm_yoy": by.get("revenue_ttm_yoy"),
        "organic_revenue_growth": by.get("organic_revenue_growth"),
        "run_rate_usd": rr[0] if rr else None,
        "run_rate_growth": rr[1] if rr else None,
        "run_rate_detail": rr[2] if rr else None,
        "forward_book_yoy": by.get("forward_book_yoy"),
        "forward_book_vs_revenue": by.get("forward_book_vs_revenue"),
        "guidance_revenue": g_rev_guid,
        "segments_sop": sop,
    }


# ---------------------------------------------------------------------------
# Pathway 2: Top-Down SEC Listed Sector + Logistic S-Curve
# ---------------------------------------------------------------------------

def s_curve_from_share_target(rev0: float, sector_rev0: float, sector_g: float,
                              target_share_5y: float, horizon: int = 5) -> Dict[str, Any]:
    """Deterministic logistic S-curve given current company revenue, SEC listed sector size/growth,
    and target share at Year `horizon`. Computes year-by-year growth (A1..A5), 5y CAGR, and Year-5
    / saturated long-run growth."""
    th = (_tri_cfg().get("terminal_hints") or {})
    if rev0 <= 0 or sector_rev0 <= 0:
        lo_fb = float(th.get("fallback_min_rate", -0.02))
        hi_h = float(th.get("max_hint_rate", 0.03))
        return {"cagr_5y": sector_g, "year5_growth": sector_g, "terminal_hint": min(hi_h, max(lo_fb, sector_g)), "path": []}
    s0 = max(1e-5, min(0.95, rev0 / sector_rev0))
    s_tgt = max(1e-5, min(0.90, target_share_5y))
    # Smooth logit trajectory from s0 to s_tgt over `horizon` years (natural logistic S-curve)
    logit = lambda p: math.log(p / (1.0 - p))
    inv_logit = lambda x: 1.0 / (1.0 + math.exp(-x))
    l0, l5 = logit(s0), logit(s_tgt)
    dl = l5 - l0
    # Front-loaded logistic decay: 65% of share move happens in early years, tapering smoothly toward year 5
    weights = [0.28, 0.24, 0.20, 0.16, 0.12] if horizon == 5 else [1.0 / horizon] * horizon
    rev_prev = rev0
    sec = sector_rev0
    cum = 0.0
    path = []
    for yr, w in enumerate(weights, start=1):
        cum += w
        s_t = inv_logit(l0 + dl * cum)
        sec *= (1.0 + sector_g)
        rev_t = sec * s_t
        g_t = rev_t / rev_prev - 1.0
        path.append({"year": yr, "share": round(s_t, 5), "revenue": rev_t, "growth": g_t})
        rev_prev = rev_t
    cagr = (rev_prev / rev0) ** (1.0 / horizon) - 1.0
    y5_g = path[-1]["growth"] if path else sector_g
    # Long-run terminal hint: as share movement tapers, company converges toward sector growth
    term_raw = 0.65 * sector_g + 0.35 * y5_g
    term_hint = max(float(th.get("min_rate", -0.025)), min(float(th.get("max_hint_rate", 0.03)), term_raw))
    return {
        "share0": s0,
        "target_share_5y": s_tgt,
        "cagr_5y": cagr,
        "year5_growth": y5_g,
        "terminal_hint": term_hint,
        "path": path,
    }


def sector_top_down(cik: str, rev0: float, g0: float, sic4: str, ff48: str,
                    panel: Dict[str, Any], cutoff: str) -> Optional[Dict[str, Any]]:
    """Point-in-time SEC listed-sector structure (SIC4 if >= 8 peers, else FF48) and baseline S-curve."""
    if not panel or not rev0 or rev0 <= 0:
        return None
    cut_yr = int(cutoff[:4])
    # Choose latest FY where enough peers reported on or before cutoff
    def _peers_for(level: str, val: str, fy: int) -> List[Tuple[str, float]]:
        out = []
        for c, d in panel.items():
            if d.get(level) != val:
                continue
            s = d["ser"].get(str(fy)) or d["ser"].get(str(fy - 1))
            if s and s[2] <= cutoff and s[0] > 0:
                out.append((c, float(s[0])))
        return out

    ref_fy = cut_yr - 1
    sic_peers = _peers_for("sic4", sic4, ref_fy) if sic4 else []
    if len(sic_peers) >= 8:
        peers, level_lbl, level_key, level_val = sic_peers, f"SIC {sic4} (cotizadas EE. UU.)", "sic4", sic4
    else:
        ff_peers = _peers_for("ff48", ff48, ref_fy)
        if len(ff_peers) < 5:
            return None
        ff_name = _ff48_cfg()["names"].get(ff48, ff48)
        peers, level_lbl, level_key, level_val = ff_peers, f"{ff_name} (FF48, cotizadas EE. UU.)", "ff48", ff48

    # Ensure target company is counted in sector total if not yet in peer list
    peer_map = dict(peers)
    if cik not in peer_map:
        peer_map[cik] = rev0
    sec_rev = sum(peer_map.values())
    leader_rev = max(peer_map.values())
    share0 = rev0 / sec_rev if sec_rev > 0 else 0.0
    leader_share = leader_rev / sec_rev if sec_rev > 0 else 0.0

    # Same-cohort 3-year and 5-year median peer CAGR (immune to single-company mega-M&A distortion)
    def _cohort_cagr(years_back: int) -> Optional[float]:
        cagrs = []
        for c in peer_map:
            ser = (panel.get(c) or {}).get("ser") or {}
            sn = ser.get(str(ref_fy))
            so = ser.get(str(ref_fy - years_back))
            if sn and so and sn[0] > 0 and so[0] > 0 and sn[2] <= cutoff:
                cagrs.append((sn[0] / so[0]) ** (1.0 / years_back) - 1.0)
        if len(cagrs) < 5:
            return None
        return max(-0.08, min(0.18, statistics.median(cagrs)))

    sec_g3 = _cohort_cagr(3)
    sec_g5 = _cohort_cagr(5)
    sec_g = sec_g5 if sec_g5 is not None else (sec_g3 if sec_g3 is not None else 0.04)
    # Mechanical baseline S-curve: if holding share -> cagr = sec_g; if gentle drift from g0 towards ceiling
    s_ceil = min(0.55, max(share0 * 1.45, min(0.45, leader_share * 1.15), 0.12))
    # Baseline 5-year share if excess growth fades at 0.72/yr with logistic saturation
    excess = max(-0.15, min(0.35, (g0 or sec_g) - sec_g))
    s_sim = share0
    rev_sim = rev0
    sec_sim = sec_rev
    for _ in range(5):
        sat = max(0.0, 1.0 - s_sim / s_ceil)
        g_t = sec_g + (excess * sat if excess >= 0 else excess)
        excess *= 0.72
        rev_sim *= (1.0 + g_t)
        sec_sim *= (1.0 + sec_g)
        s_sim = max(1e-5, min(s_ceil, rev_sim / sec_sim))
    base_curve = s_curve_from_share_target(rev0, sec_rev, sec_g, s_sim, horizon=5)
    return {
        "sector_label": level_lbl,
        "sector_peers": len(peer_map),
        "sector_revenue_usd": sec_rev,
        "company_share": share0,
        "leader_share": leader_share,
        "ceiling_share_ref": s_ceil,
        "sector_cagr_3y": sec_g3,
        "sector_cagr_5y": sec_g5,
        "sector_growth_used": sec_g,
        "baseline_s_curve": base_curve,
    }


# ---------------------------------------------------------------------------
# Pathway 3: Historical Analogs (pure Python — FF48 + Phase + Size + Trend)
# ---------------------------------------------------------------------------

def historical_analogs(cik: str, rev0: float, g1: Optional[float], g3: Optional[float],
                       om0: Optional[float], ff48: str, panel: Dict[str, Any], cutoff: str,
                       k: int = 60) -> Optional[Dict[str, Any]]:
    """Strictly point-in-time historical analogs from SEC panel matched on
    (log_rev, g1, g3, accel, op_margin, ff48). Returns empirical Y1, Y2, 5y CAGR distribution
    (P25/P50/P75), empirical year-by-year path (A1..A5), and long-run Year-5 growth."""
    if not panel or not rev0 or rev0 <= 0 or g1 is None:
        return None
    g3_eff = g3 if g3 is not None else g1
    accel = g1 - g3_eff
    om_eff = om0 if om0 is not None else 0.12
    log_r = math.log10(rev0)

    pool: List[Dict[str, Any]] = []
    for c, d in panel.items():
        if c == cik:
            continue
        ser = d["ser"]
        fys = sorted(int(y) for y in ser)
        for fy in fys:
            s0 = ser.get(str(fy))
            sp1 = ser.get(str(fy - 1))
            sf5 = ser.get(str(fy + 5))
            if not (s0 and sp1 and sf5 and s0[0] >= 50e6 and sf5[2] <= cutoff):
                continue
            cg1 = s0[0] / sp1[0] - 1.0
            if not (-0.6 <= cg1 <= 3.0):
                continue
            sp3 = ser.get(str(fy - 3))
            cg3 = ((s0[0] / sp3[0]) ** (1.0 / 3.0) - 1.0) if (sp3 and sp3[0] > 0) else cg1
            cg3 = max(-0.5, min(2.0, cg3))
            c5 = (sf5[0] / s0[0]) ** 0.2 - 1.0
            if not (-0.5 <= c5 <= 1.2):
                continue
            sf1, sf2 = ser.get(str(fy + 1)), ser.get(str(fy + 2))
            path5 = None
            if all(str(fy + step) in ser for step in (1, 2, 3, 4, 5)):
                path5 = [ser[str(fy + step)][0] / ser[str(fy + step - 1)][0] - 1.0 for step in (1, 2, 3, 4, 5)]
            pool.append({
                "ff48": d["ff48"], "log_r": math.log10(s0[0]), "g1": cg1, "g3": cg3,
                "accel": cg1 - cg3, "om": s0[1] if s0[1] is not None else 0.10,
                "c1": (sf1[0] / s0[0] - 1.0) if sf1 else None,
                "c2": ((sf2[0] / s0[0]) ** 0.5 - 1.0) if sf2 else None,
                "c5": c5, "path5": path5,
            })

    if len(pool) < 20:
        return None
    same = [r for r in pool if r["ff48"] == ff48]
    if len(same) >= 25:
        use_pool = same
        mode = f"mismo sector FF48 ({ff48}, {len(same)} casos históricos)"
        sec_pen = 0.0
    else:
        use_pool = pool
        mode = f"universo SEC con peso de sector FF48 ({ff48}: {len(same)} casos)"
        sec_pen = 2.0

    scored = []
    for r in use_pool:
        dist = (
            ((r["log_r"] - log_r) / 0.85) ** 2 * 1.4
            + ((r["g1"] - g1) / 0.12) ** 2 * 1.5
            + ((r["g3"] - g3_eff) / 0.10) ** 2 * 1.6
            + ((r["accel"] - accel) / 0.10) ** 2 * 0.8
            + ((r["om"] - om_eff) / 0.12) ** 2 * 0.7
            + (sec_pen if r["ff48"] != ff48 else 0.0)
        )
        scored.append((dist, r))
    scored.sort(key=lambda x: x[0])
    top = [r for _, r in scored[: min(k, len(scored))]]
    c5s = sorted(r["c5"] for r in top)
    c1s = sorted(r["c1"] for r in top if r["c1"] is not None)
    c2s = sorted(r["c2"] for r in top if r["c2"] is not None)
    paths = [r["path5"] for r in top if r["path5"] is not None]
    curve5 = [statistics.median(p[i] for p in paths) for i in range(5)] if len(paths) >= 10 else None
    y5_med = curve5[-1] if curve5 else statistics.median(c5s)
    th = (_tri_cfg().get("terminal_hints") or {})
    return {
        "mode": mode,
        "k": len(top),
        "y1_p50": statistics.median(c1s) if c1s else None,
        "y2_p50": statistics.median(c2s) if c2s else None,
        "cagr_5y_p25": c5s[int(0.25 * len(c5s))],
        "cagr_5y_p50": statistics.median(c5s),
        "cagr_5y_p75": c5s[int(0.75 * len(c5s))],
        "curve5": curve5,
        "year5_median_growth": y5_med,
        "terminal_hint": max(float(th.get("min_rate", -0.025)), min(float(th.get("max_hint_rate", 0.03)), y5_med)),
    }


# ---------------------------------------------------------------------------
# Regime-break symptoms (4 empirically verified indicators over 14,050 SEC cases)
# ---------------------------------------------------------------------------

def regime_break_symptoms(cf: CompanyFacts, sigs: List[S.Signal]) -> List[Dict[str, str]]:
    """Empirically verified symptoms that past growth may NOT continue smoothly.
    Never an automatic formula — surfaced transparently alongside the 3 pathways."""
    by = {s.name: s.value for s in sigs}
    out: List[Dict[str, str]] = []

    # 1. M&A-driven growth distortion (3-year goodwill jump / revenue > 25% or goodwill > 35% assets)
    gw = S.instants(cf, "goodwill")
    rev_t = S.ttm(S.quarters(cf, "revenue"), 0)
    gw_jump = None
    if gw and rev_t and rev_t[1] > 0:
        old_gw = next((v for e, v in gw if (S._d(gw[0][0]) - S._d(e)).days >= 950), None)
        if old_gw is not None:
            gw_jump = (gw[0][1] - old_gw) / rev_t[1]
    gw_a = by.get("goodwill_to_assets")
    if (gw_jump is not None and gw_jump > 0.25) or (gw_a is not None and gw_a > 0.35):
        detail = (f"salto del fondo de comercio en 3 años de {F.pct(gw_jump)} sobre ingresos" if gw_jump and gw_jump > 0.25
                  else f"fondo de comercio del {F.pct(gw_a)} sobre activos")
        out.append({"id": "ma_distortion", "direction": "baja",
                    "text": f"Crecimiento reciente apoyado en adquisiciones ({detail}): el crecimiento orgánico puede quedar por debajo del histórico."})

    # 2. Losing market share inside its own sector
    rel_sec = by.get("revenue_growth_vs_industry")
    if rel_sec is not None and rel_sec < -0.05:
        out.append({"id": "losing_share", "direction": "baja",
                    "text": f"Pierde cuota frente a su industria ({F.pts(rel_sec, 1, True)}): riesgo de que el crecimiento no revierta al ritmo del sector."})

    # 3. Weak reinvestment fuel (heavy debt + weak ROIC or underinvestment)
    nd_fcf, roic, cap_da = by.get("net_debt_to_fcf"), by.get("roic_ttm"), by.get("capex_to_da")
    if (nd_fcf is not None and nd_fcf > 3.0) and ((roic is not None and roic < 0.12) or (cap_da is not None and cap_da < 0.90)):
        out.append({"id": "low_fuel", "direction": "baja",
                    "text": f"Poco margen para reinvertir (deuda neta/FCF {F.num(nd_fcf, 1)}×, ROIC {F.pct(roic) if roic is not None else 'sin dato'}): las empresas grandes con este perfil tendieron históricamente a contraerse."})

    # 4. High reinvestment + gaining share (upside break watch)
    if (rel_sec is not None and rel_sec > 0.08) and (roic is not None and roic > 0.18) and (nd_fcf is None or nd_fcf < 1.0):
        out.append({"id": "upside_momentum", "direction": "alza",
                    "text": f"Gana cuota claramente frente a su industria ({F.pts(rel_sec, 1, True)}) con ROIC alto ({F.pct(roic)}) y balance limpio: vigilar si el crecimiento supera al de los análogos maduros."})

    return out


# ---------------------------------------------------------------------------
# Blind LLM calls for Pathway 1 (Bottom-Up) and Pathway 2 (Top-Down S-Curve)
# ---------------------------------------------------------------------------

def _filter_facts(conn, cik: str, cutoff: str, doc_ids: List[str], topics: set,
                  profile: Optional[Dict[str, Any]] = None) -> Tuple[str, Dict[str, Tuple[str, str]]]:
    """Filtered facts (only selected topics) so each blind pathway only sees its own domain."""
    from src.deep.read import reading_version

    if not doc_ids:
        return "(sin hechos)", {}
    version = reading_version(profile)
    qs = ",".join("?" * len(doc_ids))
    rows = conn.execute(
        f"SELECT f.id, f.topic, f.statement, f.quote, d.form, d.filed_at FROM fact f "
        f"JOIN document d ON d.id=f.document_id WHERE f.verified=1 AND f.questionnaire_version=? "
        f"AND f.document_id IN ({qs}) ORDER BY d.filed_at DESC, f.id",
        (version, *doc_ids),
    ).fetchall()
    lines, fdict = [], {}
    for r in rows:
        if r["topic"] not in topics:
            continue
        k = f"F{r['id']}"
        lines.append(f"- {k} [{r['form']} {r['filed_at']}, {r['topic']}]: {r['statement']} — «{r['quote']}»")
        fdict[k] = (r["statement"], r["quote"])
    return ("\n".join(lines[:90]) or "(sin hechos en estos temas)"), fdict


def _filter_data(conn, doc_ids: List[str], kinds: set,
                 profile: Optional[Dict[str, Any]] = None) -> Tuple[str, Dict[str, Tuple[str, str]]]:
    from src.deep.read import reading_version

    if not doc_ids:
        return "(sin datos)", {}
    version = reading_version(profile)
    qs = ",".join("?" * len(doc_ids))
    rows = conn.execute(
        f"SELECT x.id, x.kind, x.fields, x.quote, d.form, d.filed_at FROM datum x "
        f"JOIN document d ON d.id=x.document_id WHERE x.verified=1 AND x.questionnaire_version=? "
        f"AND x.document_id IN ({qs}) ORDER BY d.filed_at DESC, x.id",
        (version, *doc_ids),
    ).fetchall()
    lines, ddict = [], {}
    for r in rows:
        if r["kind"] not in kinds:
            continue
        k = f"D{r['id']}"
        lines.append(f"- {k} [{r['form']} {r['filed_at']}, {r['kind']}]: {r['fields']} — «{r['quote']}»")
        ddict[k] = (r["fields"], r["quote"])
    return ("\n".join(lines[:40]) or "(sin datos de este tipo)"), ddict


def _format_bottom_up_block(bu: Dict[str, Any]) -> str:
    L = []
    if bu.get("revenue_ttm_usd") is not None:
        L.append(f"- Ingresos 12 meses (S:revenue_ttm): {F.usd(bu['revenue_ttm_usd'])} (YoY: {F.pct(bu.get('revenue_ttm_yoy')) or 'sin dato'})")
    if bu.get("organic_revenue_growth") is not None:
        L.append(f"- Crecimiento orgánico sin compras (S:organic_revenue_growth): {F.pct(bu['organic_revenue_growth'])}")
    if bu.get("run_rate_usd") is not None:
        L.append(f"- Ritmo anualizado actual desestacionalizado (S:revenue_run_rate): {F.usd(bu['run_rate_usd'])} ({F.pct(bu.get('run_rate_growth'), 1, True)} frente a 12 meses; {bu.get('run_rate_detail', '')})")
    if bu.get("forward_book_yoy") is not None:
        L.append(f"- Cartera / ingresos diferidos / RPO YoY (S:forward_book_yoy): {F.pct(bu['forward_book_yoy'])} (frente a ventas: {F.pts(bu.get('forward_book_vs_revenue'), 1, True) or 'sin dato'})")
    gr = bu.get("guidance_revenue")
    if gr:
        L.append(f"- Guía oficial vigente de ingresos FY{gr['fiscal_year']} (cierra {gr['end']}): {F.usd(gr['low_usd'])}–{F.usd(gr['high_usd'])} (centro {F.usd(gr['mid_usd'])}, implica {F.pct(gr['implied_y1_growth'], 1, True)} frente a 12 meses)")
    sop = bu.get("segments_sop")
    min_cov_txt = F.pct(float(_tri_cfg()["segment_min_coverage"]), 0)
    if sop:
        ph = "SÍ (segmentos en fases distintas)" if sop["distinct_phases"] else "no"
        L.append(f"- Suma de segmentos XBRL ({sop['axis']}, cobertura {F.pct(sop['coverage'], 0)} ≥ {min_cov_txt}): "
                 f"Año 1 proyectado {F.pct(sop['y1_growth'])}, Año 2 {F.pct(sop['y2_growth'])} (efecto mezcla {F.pts(sop['mix_shift_y2_vs_y1'], 1, True)}; fases distintas: {ph}):")
        for s in sop["segments"][:6]:
            L.append(f"  · {s['name']}: {F.num(s['rev_m'], 0)} M$ ({F.pct(s['share'], 0)}), YoY {F.pct(s['growth'], 1, True)}")
    else:
        L.append(f"- Suma de segmentos XBRL: no usada (cobertura < {min_cov_txt} de ingresos totales o menos de 2 segmentos en XBRL).")
    return "\n".join(L) or "(sin datos abajo-arriba)"


def _format_top_down_block(td: Dict[str, Any]) -> str:
    bc = td["baseline_s_curve"]
    L = [
        f"- Sector de referencia (cotizadas EE. UU. en SEC): {td['sector_label']} ({td['sector_peers']} empresas)",
        f"- Volumen agregado del sector cotizado: {F.usd(td['sector_revenue_usd'])}",
        f"- Cuota actual de la empresa en el sector cotizado: {F.pct(td['company_share'], 2)} (líder del sector: {F.pct(td['leader_share'], 1)}; techo de referencia: {F.pct(td['ceiling_share_ref'], 1)})",
        f"- Crecimiento histórico agregado del sector cotizado: 3 años {F.pct(td.get('sector_cagr_3y')) or 'sin dato'}, 5 años {F.pct(td.get('sector_cagr_5y')) or 'sin dato'} (usado en curva S: {F.pct(td['sector_growth_used'])})",
        f"- Curva S mecánica de referencia (si la inercia actual frena hacia el techo): cuota año 5 {F.pct(bc['target_share_5y'], 2)} → CAGR 5 años {F.pct(bc['cagr_5y'])}, crecimiento año 5 {F.pct(bc['year5_growth'])}",
    ]
    return "\n".join(L)


def _check_growth_claims(ans: Dict[str, Any], pack: Pack) -> List[str]:
    has_ev_pool = bool(pack.facts or pack.signals or pack.news)
    ev = ans.get("evidence") or []
    if not has_ev_pool and not ev:
        return []
    errors = check_claims(ans, pack)
    if has_ev_pool and not ev:
        errors.append("evidence: falta evidencia citada")
    return errors


def check_bottom_up(ans: Dict[str, Any], pack: Pack) -> List[str]:
    errors = _check_growth_claims(ans, pack)
    for k in ("year1_growth", "year2_growth"):
        v = ans.get(k)
        if not isinstance(v, (int, float)) or not (-0.40 <= float(v) <= 1.20):
            errors.append(f"{k}: debe ser una fracción numérica entre -0.40 y 1.20")
    rng = ans.get("range_y1_y2") or {}
    if not (isinstance(rng.get("low"), (int, float)) and isinstance(rng.get("high"), (int, float)) and rng["low"] <= rng["high"]):
        errors.append("range_y1_y2: falta rango numérico low <= high")
    if ans.get("confidence") not in ("alta", "media", "baja"):
        errors.append("confidence: debe ser alta, media o baja")
    if not str(ans.get("rationale") or "").strip():
        errors.append("rationale: falta explicación")
    return errors


def check_top_down(ans: Dict[str, Any], pack: Pack) -> List[str]:
    errors = _check_growth_claims(ans, pack)
    sh = ans.get("target_share_5y") or {}
    try:
        b, n, u = float(sh["bear"]), float(sh["base"]), float(sh["bull"])
        if not (0.0001 <= b <= n <= u <= 0.90):
            errors.append("target_share_5y: debe cumplir 0 < bear <= base <= bull <= 0.90")
    except (KeyError, TypeError, ValueError):
        errors.append("target_share_5y: faltan bear, base y bull numéricos (fracciones de cuota 0..1)")
    if ans.get("share_direction") not in ("gana", "mantiene", "pierde"):
        errors.append("share_direction: debe ser gana, mantiene o pierde")
    if not str(ans.get("rationale") or "").strip():
        errors.append("rationale: falta explicación")
    return errors


def ask_bottom_up(conn, cik: str, name: str, ticker: str, cutoff: str, doc_ids: List[str],
                  sigs: List[S.Signal], bu: Dict[str, Any], profile: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """Blind LLM call #1: Bottom-Up Y1-Y2 using ONLY run-rate, XBRL segments (>=85%), RPO, guidance & contract facts."""
    facts_txt, fdict = _filter_facts(conn, cik, cutoff, doc_ids, {"negocio", "resultados", "guia", "clientes"}, profile=profile)
    data_txt, ddict = _filter_data(conn, doc_ids, {"guidance", "price_volume", "acquired_revenue"}, profile=profile)
    bu_sigs = {f"S:{s.name}": s.value for s in sigs if s.name in (
        "revenue_ttm", "revenue_ttm_yoy", "organic_revenue_growth", "revenue_run_rate",
        "revenue_run_rate_growth", "forward_book_yoy", "forward_book_vs_revenue",
    ) or s.name.startswith("segment:")}
    pack = Pack({**fdict, **ddict}, bu_sigs)
    user = prompt("growth_bottom_up.md").format(
        company=name, ticker=ticker, cutoff=cutoff,
        bottom_up_numbers=_format_bottom_up_block(bu),
        facts=facts_txt, data=data_txt,
    )
    _, ans, errs = ask_valid(conn, f"growth_bu:{ticker}", user, lambda a: check_bottom_up(a, pack))
    return ans, errs


def ask_top_down(conn, cik: str, name: str, ticker: str, cutoff: str, doc_ids: List[str],
                 td: Dict[str, Any], profile: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """Blind LLM call #2: Top-Down SEC listed sector + S-curve using ONLY sector size/share/growth & competition/moat facts."""
    facts_txt, fdict = _filter_facts(conn, cik, cutoff, doc_ids, {"competencia", "negocio", "riesgo", "inversion"}, profile=profile)
    pack = Pack(fdict, {})
    user = prompt("growth_top_down.md").format(
        company=name, ticker=ticker, cutoff=cutoff,
        top_down_numbers=_format_top_down_block(td),
        facts=facts_txt,
    )
    _, ans, errs = ask_valid(conn, f"growth_td:{ticker}", user, lambda a: check_top_down(a, pack))
    return ans, errs


# ---------------------------------------------------------------------------
# Full triangulation assembly & discrepancy measurement
# ---------------------------------------------------------------------------

def assemble(bu_py: Dict[str, Any], bu_llm: Optional[Dict[str, Any]],
             td_py: Optional[Dict[str, Any]], td_llm: Optional[Dict[str, Any]],
             hist: Optional[Dict[str, Any]], symptoms: List[Dict[str, str]],
             rev0: float) -> Dict[str, Any]:
    """Combine the 3 blind pathways, compute S-curves from LLM share targets, measure discrepancy,
    and derive data-anchored terminal growth hints."""
    # Way 1: Bottom-Up Y1-Y2
    w1_y1 = float(bu_llm["year1_growth"]) if bu_llm else (bu_py.get("run_rate_growth") or bu_py.get("revenue_ttm_yoy"))
    w1_y2 = float(bu_llm["year2_growth"]) if bu_llm else w1_y1
    w1_cagr2 = (((1.0 + w1_y1) * (1.0 + w1_y2)) ** 0.5 - 1.0) if (w1_y1 is not None and w1_y2 is not None) else w1_y1

    # Way 2: Top-Down SEC Sector S-Curve (5y & terminal)
    td_curves: Dict[str, Any] = {}
    w2_base_5y = w2_term = None
    if td_py:
        sec_rev, sec_g = td_py["sector_revenue_usd"], td_py["sector_growth_used"]
        if td_llm and isinstance(td_llm.get("target_share_5y"), dict):
            for k in ("bear", "base", "bull"):
                td_curves[k] = s_curve_from_share_target(rev0, sec_rev, sec_g, float(td_llm["target_share_5y"][k]), horizon=5)
            w2_base_5y = td_curves["base"]["cagr_5y"]
            w2_term = td_curves["base"]["terminal_hint"]
        else:
            bc = td_py["baseline_s_curve"]
            w2_base_5y = bc["cagr_5y"]
            w2_term = bc["terminal_hint"]

    # Way 3: Historical Analogs (5y & terminal)
    w3_base_5y = hist["cagr_5y_p50"] if hist else None
    w3_term = hist["terminal_hint"] if hist else None

    # Discrepancy across the 3 pathways (using w1_cagr2, w2_base_5y, w3_base_5y)
    points = [x for x in (w1_cagr2, w2_base_5y, w3_base_5y) if x is not None]
    spread = (max(points) - min(points)) if len(points) >= 2 else 0.0
    high_disc = spread >= float(_tri_cfg()["discrepancy_high_pts"])

    # Data-anchored terminal growth hints for bear / base / bull (from config/deep.json)
    th = (_tri_cfg().get("terminal_hints") or {})
    min_r = float(th.get("min_rate", -0.025))
    max_base = float(th.get("max_base_rate", 0.025))
    max_bull = float(th.get("max_bull_rate", 0.032))
    def_mid = float(th.get("default_mid_rate", 0.015))
    bear_off = float(th.get("bear_offset", 0.02))
    bear_gap = float(th.get("bear_min_gap", 0.005))
    bull_gap = float(th.get("bull_min_gap", 0.004))
    bull_def = float(th.get("bull_default_offset", 0.007))
    bull_sb = float(th.get("bull_slope_base", 0.018))
    bull_sf = float(th.get("bull_slope_factor", 0.20))

    term_refs = [x for x in (w2_term, w3_term) if x is not None]
    raw_mid = statistics.mean(term_refs) if term_refs else def_mid
    term_mid = max(min_r, min(max_base, raw_mid))
    term_bear = (td_curves["bear"]["terminal_hint"] if "bear" in td_curves else max(min_r, term_mid - bear_off))
    term_bear = max(min_r, min(term_bear, term_mid - bear_gap))
    bull_refs = []
    if "bull" in td_curves and td_curves["bull"].get("year5_growth") is not None:
        bull_refs.append(td_curves["bull"]["year5_growth"])
    if hist and hist.get("cagr_5y_p75") is not None:
        bull_refs.append(0.5 * hist["cagr_5y_p75"])
    if bull_refs:
        raw_bull = max(raw_mid + bull_gap, min(max_bull, bull_sb + bull_sf * max(0.0, statistics.mean(bull_refs))))
        term_bull = max(term_mid + bull_gap, min(max_bull, raw_bull))
    else:
        term_bull = max(term_mid + bull_gap, min(max_bull, term_mid + bull_def))

    return {
        "bottom_up": {"python": bu_py, "llm": bu_llm, "y1": w1_y1, "y2": w1_y2, "cagr_2y": w1_cagr2},
        "top_down": {"python": td_py, "llm": td_llm, "curves": td_curves, "cagr_5y_base": w2_base_5y, "terminal_hint": w2_term},
        "historical": hist,
        "symptoms": symptoms,
        "discrepancy_pts": spread,
        "high_discrepancy": high_disc,
        "terminal_anchors": {"bear": term_bear, "base": term_mid, "bull": term_bull},
    }


def prompt_text(tri: Dict[str, Any]) -> str:
    """Concise Spanish summary of the 3 blind pathways + discrepancy + symptoms for the thesis prompt."""
    L = []
    bu = tri.get("bottom_up") or {}
    bu_llm = bu.get("llm") or {}
    bu_py = bu.get("python") or {}
    sop = bu_py.get("segments_sop")
    L.append(
        f"1. **Vía 1 — Abajo arriba (Años 1–2, ciega):** Año 1 {F.pct(bu.get('y1')) or 'sin dato'}, "
        f"Año 2 {F.pct(bu.get('y2')) or 'sin dato'} (CAGR 2a {F.pct(bu.get('cagr_2y')) or 'sin dato'}"
        + (f"; confianza {bu_llm.get('confidence')}" if bu_llm else "") + "). "
        + (f"Segmentos XBRL ({F.pct(sop['coverage'], 0)} cobertura): A1 {F.pct(sop['y1_growth'])}, A2 {F.pct(sop['y2_growth'])}"
           + (" [fases distintas]" if sop["distinct_phases"] else "") + ". " if sop else "")
        + (f"Razonamiento ciego: {bu_llm.get('rationale', '')}" if bu_llm else "")
    )
    td = tri.get("top_down") or {}
    td_py = td.get("python") or {}
    td_llm = td.get("llm") or {}
    curves = td.get("curves") or {}
    if td_py:
        if curves:
            c_txt = ", ".join(
                f"{lbl} cuota 5a {F.pct(curves[k]['target_share_5y'], 2)} → CAGR 5a {F.pct(curves[k]['cagr_5y'])} (año 5 {F.pct(curves[k]['year5_growth'])})"
                for k, lbl in (("bear", "bajista"), ("base", "normal"), ("bull", "alcista")) if k in curves
            )
        else:
            bc = td_py["baseline_s_curve"]
            c_txt = f"CAGR 5a base {F.pct(bc['cagr_5y'])} (año 5 {F.pct(bc['year5_growth'])})"
        L.append(
            f"2. **Vía 2 — Arriba abajo + Curva S ({td_py['sector_label']}, ciega):** cuota hoy {F.pct(td_py['company_share'], 2)} "
            f"(líder {F.pct(td_py['leader_share'], 1)}), crecimiento sectorial {F.pct(td_py['sector_growth_used'])}. "
            f"Curva S resultante: {c_txt}. "
            + (f"Dirección cuota: {td_llm.get('share_direction', '?')}. {td_llm.get('rationale', '')}" if td_llm else "")
        )
    else:
        L.append("2. **Vía 2 — Arriba abajo + Curva S:** sin suficientes cotizadas comparables en el sector SEC.")
    h = tri.get("historical")
    if h:
        crv = (" → ".join(F.pct(g, 1) for g in h["curve5"]) if h.get("curve5") else "sin curva")
        L.append(
            f"3. **Vía 3 — Histórica (Python puro, {h['mode']}, k={h['k']}):** "
            f"Año 1 mediana {F.pct(h.get('y1_p50')) or '—'}, CAGR 5a mediana **{F.pct(h['cagr_5y_p50'])}** "
            f"(banda P25–P75: {F.pct(h['cagr_5y_p25'])} a {F.pct(h['cagr_5y_p75'])}). "
            f"Curva empírica año a año (A1→A5): {crv}."
        )
    else:
        L.append("3. **Vía 3 — Histórica:** sin análogos históricos suficientes.")
    disc_lbl = "**DISCREPANCIA ALTA** (en el backtest el error real se duplica cuando discrepan ≥ 8 pts; justifica bien qué vía pesa más)" if tri.get("high_discrepancy") else "acuerdo razonable entre vías"
    L.append(f"- **Contraste entre vías:** discrepancia de **{F.pts(tri.get('discrepancy_pts'), 1)}** ({disc_lbl}).")
    ta = tri.get("terminal_anchors") or {}
    L.append(
        f"- **Referencia de crecimiento terminal anclada en datos** (sector + año 5 de análogos/curva S, sin 2,5 % automático): "
        f"bajista ~{F.pct(ta.get('bear'))}, normal ~{F.pct(ta.get('base'))}, alcista ~{F.pct(ta.get('bull'))}."
    )
    syms = tri.get("symptoms") or []
    if syms:
        L.append("- **Síntomas de posible ruptura del patrón previo:** " + " | ".join(f"[{s['direction']}] {s['text']}" for s in syms))
    else:
        L.append("- **Síntomas de posible ruptura del patrón previo:** ninguno destacado en las cuentas.")
    return "\n".join(L)
