"""Maintenance of the data extraction: the companies each run leaves out for missing data, over time.

XBRL tags change (a company moves its capex to its own tag, a report never reaches companyfacts), so the fixes of
config/financial_data.json age. Every full screened run records its DATA_QUALITY cases (`data_quality_case`
table of data/federales.db), each missing metric with a category (config/data_health.json). `report()` compares a
run with the previous one of the same strategy:

    new cases     companies left out for missing data that were not in the previous run
    regressions   companies that were measured in the previous run (passed or failed the mandate) and are not now:
                  the usual sign of a changed tag
    categories    how many cases each category has, and how it moved

When a threshold of `review_when` is reached, `review_request()` prepares the LLM review: for each new case or
regression, the metric, its note and the company's own tags of its latest reports that may hold the missing
concept (the evidence). The LLM categorises the cause and proposes a fix citing only those tags; the proposal is
checked against the evidence and written next to the run. Nothing is changed automatically.
"""
import json
import re
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

CONFIG_FILE = Path(__file__).resolve().parents[2] / "config" / "data_health.json"
REASON = re.compile(r"^(?P<metric>[a-z0-9_]+) missing \((?P<status>[A-Z_]+)(?::\s*(?P<note>.*))?\)?$")
TABLE = """
CREATE TABLE IF NOT EXISTS data_quality_case (
    id INTEGER PRIMARY KEY,
    run_dir TEXT,
    strategy_id TEXT,
    cutoff TEXT,
    cik TEXT,
    ticker TEXT,
    metric TEXT,
    status TEXT,
    category TEXT,
    note TEXT,
    UNIQUE (run_dir, cik, metric)
);
CREATE TABLE IF NOT EXISTS data_quality_run (
    run_dir TEXT PRIMARY KEY,
    strategy_id TEXT,
    cutoff TEXT,
    measured TEXT,          -- JSON list of the CIKs measured (passed or failed the mandate)
    recorded_at TEXT
);
"""


@lru_cache(maxsize=1)
def config() -> Dict[str, Any]:
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def parse_reason(reason: str) -> Optional[Tuple[str, str, str]]:
    """(metric, status, note) of a DATA_QUALITY reason of filter.json."""
    m = REASON.match(reason.strip())
    if not m:
        return None
    return m["metric"], m["status"], (m["note"] or "").rstrip(")")


def category(metric: str, status: str, note: str) -> str:
    """First rule of config/data_health.json whose metric, status and note match."""
    for rule in config()["categories"]:
        if "metric" in rule and not metric.startswith(rule["metric"]):
            continue
        if "status" in rule and status != rule["status"]:
            continue
        if "note" in rule and not re.search(rule["note"], note):
            continue
        return rule["id"]
    return "other"


def cases(filter_json: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One case per missing metric of each DATA_QUALITY company of a screened run."""
    out = []
    for c in filter_json["companies"]:
        if c["failure_type"] != "DATA_QUALITY":
            continue
        for r in c["reasons"]:
            p = parse_reason(r)
            if p is None:
                continue
            metric, status, note = p
            out.append({"cik": c["cik"], "ticker": c["ticker"], "name": c.get("name", ""), "metric": metric,
                        "status": status, "note": note, "category": category(metric, status, note)})
    return out


def record(conn: sqlite3.Connection, run_dir: str, strategy_id: str) -> int:
    """Stores the DATA_QUALITY cases of a screened run (replacing those of the same run directory)."""
    from datetime import datetime, timezone

    conn.executescript(TABLE)
    f = json.loads((Path(run_dir) / "filter.json").read_text(encoding="utf-8"))
    run_dir = str(Path(run_dir).resolve())
    rows = cases(f)
    measured = sorted(c["cik"] for c in f["companies"] if c["failure_type"] in ("", "ECONOMIC"))
    with conn:
        conn.execute("DELETE FROM data_quality_case WHERE run_dir = ?", (run_dir,))
        conn.executemany("INSERT OR REPLACE INTO data_quality_case (run_dir, strategy_id, cutoff, cik, ticker, metric, status, "
                         "category, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         [(run_dir, strategy_id, f["data_cutoff"], r["cik"], r["ticker"], r["metric"], r["status"],
                           r["category"], r["note"][:300]) for r in rows])
        conn.execute("INSERT OR REPLACE INTO data_quality_run VALUES (?, ?, ?, ?, ?)",
                     (run_dir, strategy_id, f["data_cutoff"], json.dumps(measured), datetime.now(timezone.utc).isoformat()))
    return len(rows)


def _run_cases(conn, run_dir: str) -> List[Dict[str, Any]]:
    cur = conn.execute("SELECT cik, ticker, metric, status, category, note FROM data_quality_case WHERE run_dir = ?", (run_dir,))
    return [dict(zip(("cik", "ticker", "metric", "status", "category", "note"), r)) for r in cur]


def report(conn: sqlite3.Connection, run_dir: str) -> Dict[str, Any]:
    """New cases, regressions and categories of a recorded run against the previous recorded run of its strategy."""
    conn.executescript(TABLE)
    run_dir = str(Path(run_dir).resolve())
    row = conn.execute("SELECT strategy_id, cutoff FROM data_quality_run WHERE run_dir = ?", (run_dir,)).fetchone()
    if row is None:
        raise ValueError(f"{run_dir}: not recorded (run `federales health --run-dir {run_dir}` after a full screen)")
    strategy_id, cutoff = row
    prev = conn.execute("SELECT run_dir, cutoff, measured FROM data_quality_run WHERE strategy_id = ? AND run_dir != ? "
                        "AND cutoff <= ? ORDER BY cutoff DESC, recorded_at DESC LIMIT 1", (strategy_id, run_dir, cutoff)).fetchone()
    now = _run_cases(conn, run_dir)
    before = _run_cases(conn, prev[0]) if prev else []
    before_ciks = {c["cik"] for c in before}
    measured_before = set(json.loads(prev[2])) if prev else set()
    count = lambda rows: {k: len({r["cik"] for r in rows if r["category"] == k}) for k in {r["category"] for r in rows}}
    cats_now, cats_before = count(now), count(before)
    new = [c for c in now if c["cik"] not in before_ciks]
    regressions = [c for c in now if c["cik"] in measured_before]
    rw = config()["review_when"]
    reasons = []
    if prev and len({c["cik"] for c in regressions}) >= rw["regressions"]:
        reasons.append(f"{len({c['cik'] for c in regressions})} regressions (>= {rw['regressions']})")
    if prev and len({c["cik"] for c in new}) >= rw["new_cases"]:
        reasons.append(f"{len({c['cik'] for c in new})} new companies left out for missing data (>= {rw['new_cases']})")
    for k, n in cats_now.items():
        b = cats_before.get(k, 0)
        if prev and n >= rw["category_growth_min_cases"] and n > b * (1 + rw["category_growth"]):
            reasons.append(f"category {k}: {b} -> {n} companies")
    return {"run_dir": run_dir, "strategy_id": strategy_id, "cutoff": cutoff, "previous": prev[0] if prev else None,
            "previous_cutoff": prev[1] if prev else None, "companies": len({c["cik"] for c in now}),
            "categories": cats_now, "categories_before": cats_before, "cases": now, "new": new, "regressions": regressions,
            "review_due": bool(reasons), "review_reasons": reasons}


# ---------------------------------------------------------------------------
# LLM review
# ---------------------------------------------------------------------------

def _concept_of(case: Dict[str, Any]) -> str:
    """The concept the case is missing: the first word of the note when it is a concept, else the metric's."""
    from src.financials.config import load_config

    concepts = load_config().concepts
    head = case["note"].split(":")[0].strip()
    if head in concepts:
        return head
    for name in sorted(concepts, key=len, reverse=True):
        if case["metric"].startswith(name):
            return name
    return case["metric"]


def evidence(case: Dict[str, Any], cutoff: str) -> List[Dict[str, Any]]:
    """Tags of the company's latest reports (companyfacts + XBRL of its reports) whose names contain a keyword of the
    missing concept and that the catalog does not use for it: the only tags the LLM may propose."""
    from src.fetch import sec_xbrl
    from src.financials.config import load_config
    from src.screening.config.settings import settings
    from src.screening.facts_cache import read_company_facts

    rv = config()["review"]
    concept = _concept_of(case)
    words = rv["evidence_keywords"].get(concept) or rv["evidence_keywords"].get(case["metric"].split("_ttm")[0]) or []
    if not words:
        return []
    cfg = load_config().concepts.get(concept)
    used = set(cfg.tags.get("us-gaap", ())) | set(cfg.parts.get("us-gaap", ())) if cfg else set()
    data = sec_xbrl.merge(read_company_facts(settings.FACTS_ZIP_PATH, case["cik"]) or {}, sec_xbrl.load(case["cik"]))
    found: Dict[str, Dict[str, Any]] = {}
    for tax, nodes in data.get("facts", {}).items():
        if tax not in ("us-gaap", "custom"):
            continue
        for tag, node in nodes.items():
            if tag in used or not any(w.lower() in tag.lower() for w in words):
                continue
            items = [x for u in node.get("units", {}).values() for x in u if x.get("filed", "") <= cutoff]
            if not items:
                continue
            last = max(items, key=lambda x: (x["end"], x.get("filed", "")))
            found[f"{tax}:{tag}"] = {"tag": f"{tax}:{tag}", "last_period_end": last["end"], "value": last["val"],
                                     "form": last.get("form", "")}
    ranked = sorted(found.values(), key=lambda x: x["last_period_end"], reverse=True)
    return ranked[: rv["evidence_tags_per_case"]]


def review_request(rep: Dict[str, Any]) -> Tuple[str, str, Dict[str, set]]:
    """(system prompt, user prompt, {ticker: allowed tags}) of the LLM review of a report."""
    prompts = CONFIG_FILE.parent / "health_prompts"
    system = (prompts / "review_system.md").read_text(encoding="utf-8")
    template = (prompts / "review_user.md").read_text(encoding="utf-8")
    labels = {r["id"]: r["label"] for r in config()["categories"]}
    picked, seen = [], set()
    for c in (rep["regressions"] + rep["new"]) or rep["cases"]:   # asked for without new cases: the current ones
        if c["cik"] in seen:
            continue
        seen.add(c["cik"])
        picked.append(c)
        if len(picked) >= config()["review"]["max_cases"]:
            break
    allowed, blocks = {}, []
    for c in picked:
        ev = evidence(c, rep["cutoff"])
        allowed[c["ticker"]] = {e["tag"] for e in ev}
        kind = "regression" if c in rep["regressions"] else "new"
        blocks.append({"ticker": c["ticker"], "kind": kind, "metric": c["metric"], "status": c["status"], "note": c["note"],
                       "category": c["category"], "evidence_tags": ev})
    user = template.format(categories=json.dumps(labels, ensure_ascii=False), cases=json.dumps(blocks, ensure_ascii=False, indent=1))
    return system, user, allowed


def validate_review(answer: Dict[str, Any], allowed: Dict[str, set]) -> List[str]:
    """A proposal may only cite tags of its case's evidence; categories must be those of the config."""
    ids = {r["id"] for r in config()["categories"]}
    errors = []
    for x in answer.get("cases", []):
        t = x.get("ticker")
        if t not in allowed:
            errors.append(f"{t}: not a case of the request")
            continue
        if x.get("category") not in ids:
            errors.append(f"{t}: unknown category {x.get('category')!r}")
        tag = (x.get("proposal") or {}).get("tag")
        if tag and tag not in allowed[t]:
            errors.append(f"{t}: tag {tag} is not in its evidence")
    return errors


def render(rep: Dict[str, Any], review: Optional[Dict[str, Any]] = None) -> str:
    labels = {r["id"]: r["label"] for r in config()["categories"]}
    lines = [f"# Calidad de datos: {rep['strategy_id']} a {rep['cutoff']}", "",
             f"Ejecución anterior: {rep['previous_cutoff'] or 'ninguna'}. Empresas sin dato: {rep['companies']}.", "",
             "| Categoría | Ahora | Antes |", "|---|---:|---:|"]
    for k in sorted(set(rep["categories"]) | set(rep["categories_before"]), key=lambda k: -rep["categories"].get(k, 0)):
        lines.append(f"| {labels.get(k, k)} | {rep['categories'].get(k, 0)} | {rep['categories_before'].get(k, 0)} |")
    lines += ["", f"Regresiones (se medían en la ejecución anterior): {len({c['cik'] for c in rep['regressions']})}"]
    lines += [f"- {c['ticker']}: {c['metric']} ({c['status']}: {c['note'][:120]})" for c in rep["regressions"]]
    lines += ["", f"Revisión con LLM: {'sí — ' + '; '.join(rep['review_reasons']) if rep['review_due'] else 'no hace falta'}"]
    if review:
        lines += ["", "## Propuestas del LLM (no aplicadas: cada cambio de config/financial_data.json lo aprueba el usuario)", ""]
        for x in review.get("cases", []):
            p = x.get("proposal") or {}
            lines.append(f"- **{x['ticker']}** [{labels.get(x.get('category'), x.get('category'))}] {x.get('cause', '')} "
                         f"→ {p.get('type', '')} {p.get('concept', '')} {p.get('tag', '')}".rstrip())
        for g in review.get("patterns", []):
            lines.append(f"- Patrón común: {g}")
    return "\n".join(lines) + "\n"
