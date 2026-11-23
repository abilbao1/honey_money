"""Base rates of our own universe: what happened next to companies that were where this one is.

From every company of companyfacts.zip (about 20,000, including those that stopped filing), with the
yearly figures of their 10-Ks filed on or before the cutoff:
- growth: compound revenue growth of the next `horizon_years`, by bucket of the growth of the year;
- margin: change of the (FCF − SBC) margin in those years, by bucket of the starting margin;
- reacceleration: share of companies that grew more than 10 % a year in the next 3 years, by bucket of
  the growth of the year before and of the year (for example, from 15 % to 5 %).
Companies that stopped filing before the end of the horizon have no outcome: their share is stored
with every bucket, so the bias of looking only at survivors is visible (`stopped`).

Stored in the base_rate table per cutoff (`federales deep base-rates`). The thesis scenarios are
checked against them: above justify_percentile they need a cited justification, above
reject_percentile they are rejected.
"""
import bisect
import json
import logging
import sqlite3
import zipfile
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from src.deep.config import load

logger = logging.getLogger(__name__)
REVENUE = None
PCTS = (0.10, 0.25, 0.50, 0.75, 0.90, 0.97)


def _yearly(facts: Dict[str, Any], tags: List[str], cutoff: str) -> Dict[str, float]:
    """{fiscal year end: value} of yearly 10-K flows; with several tags in a year, the largest."""
    out: Dict[str, Tuple[str, float]] = {}
    for tag in tags:
        for f in facts.get(tag, {}).get("units", {}).get("USD", []):
            if f.get("form") not in ("10-K", "10-K/A") or f["filed"] > cutoff or not f.get("start"):
                continue
            if not 350 <= (date.fromisoformat(f["end"]) - date.fromisoformat(f["start"])).days <= 380:
                continue
            key = f["end"][:7]
            prev = out.get(key)
            if prev is None or f["filed"] > prev[0] or (f["filed"] == prev[0] and f["val"] > prev[1]):
                out[key] = (f["filed"], f["val"])
    return {k: v for k, (_, v) in out.items()}


def company_rows(args) -> List[Dict[str, Any]]:
    """Observations of one company: one per year with revenue above the minimum."""
    zip_path, name, cutoff, cfg, revenue_tags = args
    with zipfile.ZipFile(zip_path) as z:
        try:
            facts = json.loads(z.read(name)).get("facts", {}).get("us-gaap", {})
        except (KeyError, ValueError):
            return []
    rev = _yearly(facts, revenue_tags, cutoff)
    if len(rev) < 2:
        return []
    ocf = _yearly(facts, ["NetCashProvidedByUsedInOperatingActivities"], cutoff)
    capex = _yearly(facts, ["PaymentsToAcquirePropertyPlantAndEquipment"], cutoff)
    sbc = _yearly(facts, ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"], cutoff)
    years = {int(k[:4]): (k, v) for k, v in rev.items()}
    last = max(years)

    def margin(y: int) -> Optional[float]:
        k, r = years[y]
        return (ocf[k] - capex.get(k, 0.0) - sbc.get(k, 0.0)) / r if k in ocf and r > 0 else None

    h = cfg["horizon_years"]
    cut_year = int(cutoff[:4])
    out = []
    for y, (k, r) in years.items():
        if y < cfg["first_year"] or r < cfg["min_revenue_usd"] or y - 1 not in years or years[y - 1][1] <= 0:
            continue
        if y + h > cut_year - 1:              # the horizon has not closed yet
            continue
        g0 = r / years[y - 1][1] - 1
        row = {"g0": g0, "g_prev": (years[y - 1][1] / years[y - 2][1] - 1) if y - 2 in years and years[y - 2][1] > 0 else None,
               "m0": margin(y), "stopped": last < y + h}
        if y + h in years and years[y + h][1] > 0:
            row["g5"] = (years[y + h][1] / r) ** (1 / h) - 1
            m5, m0 = margin(y + h), row["m0"]
            row["dm5"] = m5 - m0 if m5 is not None and m0 is not None else None
        if y + 3 in years and years[y + 3][1] > 0:
            row["g3"] = (years[y + 3][1] / r) ** (1 / 3) - 1
        out.append(row)
    return out


def bucket(value: Optional[float], edges: List[float]) -> Optional[str]:
    if value is None:
        return None
    i = bisect.bisect_right(edges, value) - 1
    i = min(max(i, 0), len(edges) - 2)
    return f"[{edges[i]:g}, {edges[i + 1]:g})"


def _dist(values: List[float]) -> Dict[str, float]:
    v = sorted(values)
    return {f"p{round(p * 100)}": v[min(len(v) - 1, int(p * len(v)))] for p in PCTS}


def compute(rows: List[Dict[str, Any]], cfg: Dict[str, Any]) -> List[Tuple[str, str, int, Dict[str, Any]]]:
    out = []
    gb, mb = cfg["growth_buckets"], cfg["margin_buckets"]
    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(("growth", bucket(r["g0"], gb)), []).append(r)
        if r["m0"] is not None:
            groups.setdefault(("margin", bucket(r["m0"], mb)), []).append(r)
        if r["g_prev"] is not None:
            groups.setdefault(("reacceleration", f"{bucket(r['g_prev'], gb)} → {bucket(r['g0'], gb)}"), []).append(r)
    for (name, b), rs in sorted(groups.items()):
        stopped = sum(r["stopped"] for r in rs) / len(rs)
        if name == "growth":
            vals = [r["g5"] for r in rs if "g5" in r]
            content = {"stopped": stopped, **(_dist(vals) if vals else {})}
        elif name == "margin":
            vals = [r["dm5"] for r in rs if r.get("dm5") is not None]
            content = {"stopped": stopped, **(_dist(vals) if vals else {})}
        else:
            vals = [r["g3"] for r in rs if "g3" in r]
            content = {"stopped": stopped, "share_above_10pct": sum(v > 0.10 for v in vals) / len(vals) if vals else None}
        if len(vals) >= cfg["min_observations"]:
            out.append((name, b, len(vals), {"values": sorted(vals)[:: max(1, len(vals) // 400)], **content}))
    return out


def run(conn: sqlite3.Connection, cutoff: str, workers: int = 6) -> Dict[str, int]:
    from src.financials.config import load_config
    from src.screening.config.settings import settings

    cfg = load()["base_rates"]
    tags = list(load_config().concepts["revenue"].tags["us-gaap"])
    with zipfile.ZipFile(settings.FACTS_ZIP_PATH) as z:
        names = [n for n in z.namelist() if n.endswith(".json")]
    rows: List[Dict[str, Any]] = []
    args = [(str(settings.FACTS_ZIP_PATH), n, cutoff, cfg, tags) for n in names]
    with ProcessPoolExecutor(workers) as ex:
        for i, r in enumerate(ex.map(company_rows, args, chunksize=200)):
            rows += r
            if i % 5000 == 0:
                logger.info(f"  base rates: {i}/{len(names)} companies, {len(rows)} observations")
    conn.execute("DELETE FROM base_rate WHERE cutoff=?", (cutoff,))
    stats = compute(rows, cfg)
    for name, b, n, content in stats:
        conn.execute("INSERT INTO base_rate VALUES (?,?,?,?,?)", (cutoff, name, b, n, json.dumps(content)))
    conn.commit()
    return {"companies": len(names), "observations": len(rows), "buckets": len(stats)}


def lookup(conn: sqlite3.Connection, cutoff: str, name: str, b: Optional[str]) -> Optional[Dict[str, Any]]:
    row = conn.execute("SELECT * FROM base_rate WHERE name=? AND bucket=? AND cutoff<=? ORDER BY cutoff DESC LIMIT 1",
                       (name, b, cutoff)).fetchone()
    return dict(json.loads(row["content"]), n=row["n"], bucket=b, cutoff=row["cutoff"]) if row else None


def percentile(dist: Dict[str, Any], value: float) -> float:
    vals = dist["values"]
    return bisect.bisect_left(vals, value) / len(vals)


def limits(conn, cutoff: str, growth_now: Optional[float], margin_now: Optional[float]) -> Dict[str, Any]:
    """The base rates of a company: {growth: dist, margin: dist} by its current buckets."""
    cfg = load()["base_rates"]
    return {"growth": lookup(conn, cutoff, "growth", bucket(growth_now, cfg["growth_buckets"])),
            "margin": lookup(conn, cutoff, "margin", bucket(margin_now, cfg["margin_buckets"]))}


def check_scenario(lim: Dict[str, Any], growth: float, margin_change: float) -> List[Tuple[str, float, str]]:
    """[(variable, percentile, 'justify'|'reject')] of the assumptions above the limits."""
    cfg = load()["base_rates"]
    out = []
    for var, dist, v in (("revenue_growth", lim.get("growth"), growth), ("fcf_margin", lim.get("margin"), margin_change)):
        if not dist:
            continue
        p = percentile(dist, v)
        if p > cfg["reject_percentile"]:
            out.append((var, p, "reject"))
        elif p > cfg["justify_percentile"]:
            out.append((var, p, "justify"))
    return out
