"""Local database (SQLite, standard library): one file, data/federales.db, outside git.

Holds what DEEP produces and what later phases follow: companies by CIK, FAST runs with their
provenance, the DEEP selection, documents (index only; texts stay in data/cache), LLM readings and
their facts, signals, theses, scenarios with their assumptions and invalidation criteria.
Everything that depends on a date stores that date.
"""
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from src.screening.config.settings import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS company (
    cik TEXT PRIMARY KEY, ticker TEXT, name TEXT, sic TEXT, industry TEXT
);
CREATE TABLE IF NOT EXISTS fast_run (
    id INTEGER PRIMARY KEY, run_dir TEXT UNIQUE, strategy_id TEXT, strategy_version TEXT,
    data_cutoff TEXT, code_commit TEXT, companyfacts_modified TEXT, imported_at TEXT
);
CREATE TABLE IF NOT EXISTS deep_selection (
    fast_run_id INTEGER REFERENCES fast_run(id), cik TEXT REFERENCES company(cik),
    rank INTEGER, quality REAL, valuation REAL, combined REAL, reason TEXT,
    PRIMARY KEY (fast_run_id, cik)
);
CREATE TABLE IF NOT EXISTS document (
    id TEXT PRIMARY KEY,                -- accession:section
    cik TEXT, form TEXT, accession TEXT, section TEXT, items TEXT,
    filed_at TEXT, period_end TEXT, url TEXT, text_path TEXT, text_sha256 TEXT, tokens INTEGER,
    prior_id TEXT, changed_share REAL
);
CREATE TABLE IF NOT EXISTS llm_call (
    key TEXT PRIMARY KEY,               -- sha256 of stage + prompt: the same prompt is never asked twice
    stage TEXT, backend TEXT, provider TEXT, model TEXT, tokens_in INTEGER, tokens_out INTEGER,
    seconds REAL, created_at TEXT, response TEXT
);
CREATE TABLE IF NOT EXISTS reading (
    document_id TEXT, questionnaire_version TEXT, chunk INTEGER, llm_key TEXT,
    status TEXT, created_at TEXT,
    PRIMARY KEY (document_id, questionnaire_version, chunk)
);
CREATE TABLE IF NOT EXISTS fact (
    id INTEGER PRIMARY KEY, document_id TEXT, questionnaire_version TEXT, chunk INTEGER,
    topic TEXT, type TEXT, statement TEXT, quote TEXT, verified INTEGER
);
CREATE TABLE IF NOT EXISTS analysis (
    id INTEGER PRIMARY KEY, cik TEXT, fast_run_id INTEGER, cutoff TEXT, stage TEXT,
    deep_config_version TEXT, code_commit TEXT, price REAL, created_at TEXT, updated_at TEXT,
    UNIQUE (cik, fast_run_id)
);
CREATE TABLE IF NOT EXISTS signal (
    analysis_id INTEGER, name TEXT, value REAL, as_of TEXT, detail TEXT, color TEXT,
    PRIMARY KEY (analysis_id, name)
);
CREATE TABLE IF NOT EXISTS argument (
    analysis_id INTEGER, kind TEXT, llm_key TEXT, content TEXT, valid INTEGER, errors TEXT,
    PRIMARY KEY (analysis_id, kind)
);
CREATE TABLE IF NOT EXISTS scenario (
    analysis_id INTEGER, name TEXT, probability REAL, probability_basis TEXT,
    value_low REAL, value_mid REAL, value_high REAL,
    PRIMARY KEY (analysis_id, name)
);
CREATE TABLE IF NOT EXISTS assumption (
    analysis_id INTEGER, scenario TEXT, variable TEXT, year_from INTEGER, year_to INTEGER,
    value REAL, rationale TEXT, evidence TEXT,
    PRIMARY KEY (analysis_id, scenario, variable)
);
CREATE TABLE IF NOT EXISTS text_change (
    accession TEXT, section TEXT, cik TEXT, filed_at TEXT, prior_accession TEXT,
    changed_share REAL, paragraphs INTEGER,      -- 10-K text change against the 10-K of the year before
    PRIMARY KEY (accession, section)
);
CREATE TABLE IF NOT EXISTS invalidation (
    id INTEGER PRIMARY KEY, analysis_id INTEGER, cik TEXT, metric TEXT, operator TEXT,
    threshold REAL, periods INTEGER, description TEXT, created_at TEXT,
    status TEXT, last_checked TEXT, last_values TEXT
);
"""


def db_path() -> Path:
    return settings.DATA_DIR / "federales.db"


def connect(path: Optional[Path] = None) -> sqlite3.Connection:
    p = Path(path or db_path())
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p, timeout=120)      # another federales process may be writing
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def upsert(conn: sqlite3.Connection, table: str, row: Dict[str, Any], keys: Iterable[str]) -> None:
    """Insert or replace one row (keys: the columns that identify it)."""
    row = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v) for k, v in row.items()}
    cols = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    updates = ", ".join(f"{c}=excluded.{c}" for c in row if c not in set(keys)) or f"{next(iter(keys))}=excluded.{next(iter(keys))}"
    conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks}) ON CONFLICT({', '.join(keys)}) DO UPDATE SET {updates}",
                 tuple(row.values()))
