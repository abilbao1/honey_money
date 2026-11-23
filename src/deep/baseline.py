"""How much the 10-K text changes from one year to the next across a whole universe (Python only).

For every company of the universe of a FAST run: the last 10-K filed on or before the cutoff and the
one of the year before, the share of sections 1A and 7 that is new or changed (same measure as DEEP)
stored in the `text_change` table. It is the reference distribution of the text-change signal.
Only the text of the two sections is kept (data/cache/deep/text); the 10-K itself is not.
"""
import json
import logging
import sqlite3
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.db import connect
from src.deep import documents as D
from src.deep.collect import ARCHIVES, cache_dir, filings
from src.deep.config import load
from src.fetch.sec_http import fetch_sec_bytes

logger = logging.getLogger(__name__)


def _pair(rows: List[Dict[str, Any]], cutoff: str) -> Optional[Tuple[Dict[str, Any], Dict[str, Any]]]:
    """The last 10-K on or before the cutoff and the one filed 10-14 months before it."""
    tenk = [r for r in rows if r["form"] == "10-K" and r["filingDate"] <= cutoff]
    if len(tenk) < 2:
        return None
    gap = (date.fromisoformat(tenk[0]["filingDate"]) - date.fromisoformat(tenk[1]["filingDate"])).days
    return (tenk[0], tenk[1]) if 300 <= gap <= 430 else None


def _sections(cik: str, r: Dict[str, Any], online: bool) -> Optional[Dict[str, str]]:
    """{section: text} of sections 1A and 7 of one 10-K (cached as text)."""
    secs = load()["signals"]["text_sections"]
    paths = {s: cache_dir() / "text" / f"{r['accessionNumber']}_{s}.txt" for s in secs}
    done = cache_dir() / "text" / f"{r['accessionNumber']}.sections.json"
    if done.is_file():
        return {s: paths[s].read_text(encoding="utf-8") for s in json.loads(done.read_text()) if paths[s].is_file()}
    if not online:
        return None
    url = f"{ARCHIVES}/{int(cik)}/{r['accessionNumber'].replace('-', '')}/{r['primaryDocument']}"
    raw = fetch_sec_bytes(url)
    if raw is None:
        return None
    found = D.tenk_sections(D.html_to_text(raw.decode("utf-8", errors="replace")), secs)
    done.parent.mkdir(parents=True, exist_ok=True)
    for s, body in found.items():
        paths[s].write_text(body, encoding="utf-8")
    done.write_text(json.dumps(sorted(found)), encoding="utf-8")
    return found


def _fetch(cik: str, cutoff: str, online: bool, known: set) -> Optional[Dict[str, Any]]:
    try:
        pair = _pair(filings(cik, online), cutoff)
        if pair is None or pair[0]["accessionNumber"] in known:
            return None
        cur, prior = (_sections(cik, r, online) for r in pair)
    except Exception as e:                      # one company never stops the baseline
        logger.warning(f"  {cik}: {e}")
        return None
    if not cur or not prior:
        return None
    return {"cik": cik, "accession": pair[0]["accessionNumber"], "filed_at": pair[0]["filingDate"],
            "prior_accession": pair[1]["accessionNumber"], "cur": cur, "prior": prior}


def _measure(job: Dict[str, Any]) -> List[Dict[str, Any]]:
    cfg = load()["documents"]
    out = []
    for s, body in job["cur"].items():
        if s in job["prior"]:
            st = D.compare(body, job["prior"][s], cfg["min_paragraph_chars"], cfg["minor_edit_ratio"])
            if st:
                out.append({"accession": job["accession"], "section": s, "cik": job["cik"], "filed_at": job["filed_at"],
                            "prior_accession": job["prior_accession"], "changed_share": D.changed_share(st),
                            "paragraphs": len(st)})
    return out


def run(run_dir: str, online: bool = True, workers: int = 6) -> Dict[str, int]:
    """Measures every company of the universe of the run not measured yet for its last 10-K."""
    cutoff = json.loads((Path(run_dir) / "company_scores.json").read_text(encoding="utf-8"))["data_cutoff"]
    ciks = [c["cik"] for c in json.loads((Path(run_dir) / "universe.json").read_text(encoding="utf-8"))["companies"]]
    conn = connect()
    known = {r[0] for r in conn.execute("SELECT DISTINCT accession FROM text_change")}
    logger.info(f"Cambio de redacción de los 10-K: {len(ciks)} empresas de {Path(run_dir).name} (corte {cutoff})")
    stored = done = 0
    with ThreadPoolExecutor(workers) as threads, ProcessPoolExecutor() as procs:
        fetched = [threads.submit(_fetch, c, cutoff, online, known) for c in ciks]
        measured = []
        for f in as_completed(fetched):
            job = f.result()
            if job:
                measured.append(procs.submit(_measure, job))
        for m in as_completed(measured):
            for r in m.result():
                conn.execute("INSERT OR REPLACE INTO text_change VALUES (:accession,:section,:cik,:filed_at,:prior_accession,"
                             ":changed_share,:paragraphs)", r)
                stored += 1
            done += 1
            if done % 100 == 0:
                conn.commit()
                logger.info(f"  {done}/{len(measured)} medidas")
    conn.commit()
    return {"companies": len(ciks), "measured": len(measured), "rows": stored}


def percentile_of(conn: sqlite3.Connection, section: str, value: float, cutoff: str, days: int = 365) -> Tuple[Optional[float], int]:
    """(share of the 10-Ks filed in the `days` before the cutoff whose text changed less than `value`, how many)."""
    since = date.fromisoformat(cutoff).toordinal() - days
    vals = [r[0] for r in conn.execute("SELECT changed_share FROM text_change WHERE section=? AND filed_at<=? AND filed_at>=?",
                                       (section, cutoff, date.fromordinal(since).isoformat()))]
    return (sum(v < value for v in vals) / len(vals) if vals else None), len(vals)
