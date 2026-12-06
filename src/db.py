"""Local database (SQLite, standard library): one file, data/federales.db, outside git.

Holds what DEEP produces and what later phases follow: companies by CIK, FAST runs with their
provenance, the DEEP selection, documents (index only; texts stay in data/cache), LLM readings and
their facts, signals, theses, scenarios with their assumptions and year-by-year projection, the
measurable rules (invalidation and scenario signposts) with the history of every check, guidance and
base rates. Everything that depends on a date stores that date. A finished analysis is never rewritten:
a change of documents, configuration or cutoff creates a new one (`analysis.inputs_key`); the latest
finished one is the current one.

Schema changes are MIGRATIONS: an ordered list of SQL scripts. `PRAGMA user_version` counts those
applied and `connect` applies the rest, each in one transaction. An applied migration is never edited;
a change is a new one at the end. No migration deletes `llm_call` or `reading`, the only data that
costs tokens to rebuild.
"""
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from src.screening.config.settings import settings

SCHEMA = """
-- 1: the first DEEP schema (databases created before migrations already have it)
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


SCHEMA_2 = """
-- 2: one analysis per set of inputs (a finished one is never rewritten); measurable rules of any kind
--    with the history of every check; guidance read from earnings releases; the year-by-year
--    projection of every scenario; base rates of the universe; implied annual return per scenario.
CREATE TABLE analysis_new (
    id INTEGER PRIMARY KEY, cik TEXT, fast_run_id INTEGER, cutoff TEXT, stage TEXT,
    deep_config_version TEXT, inputs_key TEXT, code_commit TEXT, price REAL, created_at TEXT, updated_at TEXT,
    UNIQUE (cik, fast_run_id, inputs_key)
);
INSERT INTO analysis_new (id, cik, fast_run_id, cutoff, stage, deep_config_version, code_commit, price, created_at, updated_at)
    SELECT id, cik, fast_run_id, cutoff, stage, deep_config_version, code_commit, price, created_at, updated_at FROM analysis;
DROP TABLE analysis;
ALTER TABLE analysis_new RENAME TO analysis;
CREATE TABLE rule (
    id INTEGER PRIMARY KEY, analysis_id INTEGER, cik TEXT,
    kind TEXT,                          -- invalidation | bear | base | bull (signpost of a scenario)
    metric TEXT, operator TEXT, threshold REAL, periods INTEGER, description TEXT, created_at TEXT
);
CREATE TABLE rule_check (
    rule_id INTEGER, checked_at TEXT, cutoff TEXT, status TEXT, last_values TEXT,
    PRIMARY KEY (rule_id, checked_at)
);
INSERT INTO rule (id, analysis_id, cik, kind, metric, operator, threshold, periods, description, created_at)
    SELECT id, analysis_id, cik, 'invalidation', metric, operator, threshold, periods, description, created_at FROM invalidation;
INSERT INTO rule_check (rule_id, checked_at, cutoff, status, last_values)
    SELECT id, COALESCE(last_checked, created_at), created_at, status, last_values FROM invalidation WHERE status IS NOT NULL;
DROP TABLE invalidation;
CREATE TABLE datum (                -- structured data of a reading (guidance, adjusted EPS, one-offs, dates...)
    id INTEGER PRIMARY KEY, document_id TEXT, questionnaire_version TEXT, chunk INTEGER,
    kind TEXT, fields TEXT, quote TEXT, verified INTEGER
);
CREATE TABLE projection (
    analysis_id INTEGER, scenario TEXT, year INTEGER, period_end TEXT, growth REAL, revenue REAL,
    fcf_margin REAL, cash_flow REAL, net_margin REAL, net_income REAL, shares REAL, eps REAL,
    PRIMARY KEY (analysis_id, scenario, year)
);
CREATE TABLE base_rate (
    cutoff TEXT, name TEXT, bucket TEXT, n INTEGER, content TEXT,    -- content: JSON with the distribution
    PRIMARY KEY (cutoff, name, bucket)
);
ALTER TABLE scenario ADD COLUMN implied_return REAL;
"""

SCHEMA_3 = """
-- 3: what Python computes for an analysis beyond the scenario rows (sensitivity, coherence of the DCF,
--    balance in the bear case, implied returns, guidance checks, base rates used, dates), as JSON.
CREATE TABLE result (
    analysis_id INTEGER, name TEXT, content TEXT,
    PRIMARY KEY (analysis_id, name)
);
"""

SCHEMA_4 = """
-- 4: the text of the page, written by the model with markers ({S:...}, {R:...}, {F<n>}) and filled by
--    Python: the summary, the diagnosis of the slowdown and one text per question (part q1..q10).
CREATE TABLE narrative (
    analysis_id INTEGER, part TEXT, template TEXT, text TEXT, tone TEXT, llm_key TEXT, valid INTEGER,
    PRIMARY KEY (analysis_id, part)
);
"""

SCHEMA_5 = """
-- 5: Round 6 — confirmation milestones with deadline/source/rationale/evidence on `rule`, and the
--    `review` log of every `federales deep check` (thesis state, exit alert level, expected vs actual path).
ALTER TABLE rule ADD COLUMN deadline TEXT;
ALTER TABLE rule ADD COLUMN source TEXT;
ALTER TABLE rule ADD COLUMN rationale TEXT;
ALTER TABLE rule ADD COLUMN evidence TEXT;
CREATE TABLE review (
    id INTEGER PRIMARY KEY,
    analysis_id INTEGER REFERENCES analysis(id),
    cik TEXT,
    reviewed_at TEXT,
    cutoff TEXT,
    reason TEXT,
    thesis_state TEXT,
    alert_level INTEGER,
    alert_label TEXT,
    alert_cause TEXT,
    price REAL,
    price_as_of TEXT,
    implied_return REAL,
    path_closest TEXT,
    path_detail TEXT,
    template TEXT,
    text TEXT,
    llm_key TEXT
);
"""

SCHEMA_6 = """
-- 6: Phase 2 — technical profile and valuation-constrained position plans (`federales technical`).
CREATE TABLE IF NOT EXISTS technical_plan (
    id INTEGER PRIMARY KEY,
    cik TEXT,
    ticker TEXT,
    analysis_id INTEGER REFERENCES analysis(id),
    cutoff TEXT,
    config_version TEXT,
    price REAL,
    max_acceptable_price REAL,
    plan_status TEXT,
    regime TEXT,
    extension TEXT,
    technical_reliability TEXT,
    allow_average_down INTEGER,
    allow_pyramiding INTEGER,
    thesis_state TEXT,
    alert_level INTEGER,
    macro_review_watchlist INTEGER,
    profile_json TEXT,
    plan_json TEXT,
    explain_json TEXT,
    created_at TEXT,
    UNIQUE (cik, cutoff)
);
"""

SCHEMA_7 = """
-- 7: Phase 1.5 — maintenance of the data extraction (`federales health`, src/financials/health.py).
DROP TABLE IF EXISTS data_quality_case;          -- ad-hoc versions of the same tables during the phase
DROP TABLE IF EXISTS data_quality_run;
CREATE TABLE data_quality_run (                  -- one row per screened run: kept, it is small
    run_dir TEXT PRIMARY KEY,
    strategy_id TEXT,
    cutoff TEXT,
    measured TEXT,          -- JSON list of the CIKs measured (passed or failed the mandate)
    missing TEXT,           -- JSON list of the CIKs left out for missing data
    categories TEXT,        -- JSON {category: companies}
    review TEXT,            -- '' | skipped: <why> | waiting | done
    recorded_at TEXT
);
CREATE TABLE data_quality_case (                 -- the missing data of each company: deleted once reviewed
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
CREATE TABLE data_quality_proposal (             -- what the LLM review proposes; the user accepts or rejects it
    id INTEGER PRIMARY KEY,
    run_dir TEXT,
    strategy_id TEXT,
    cutoff TEXT,
    ticker TEXT,
    cik TEXT,
    category TEXT,
    cause TEXT,
    type TEXT,              -- add_tag | custom_pattern | imputation | leave_out
    concept TEXT,
    tag TEXT,
    how TEXT,
    status TEXT,            -- pending | accepted | rejected
    created_at TEXT,
    decided_at TEXT,
    UNIQUE (cik, type, concept, tag)
);
"""

SCHEMA_8 = """
-- 8: Phase 3 — multi-strategy technical plans, manual FAST->DEEP requests, Watchlist, Portfolio,
--    corporate splits, dividends and day-1 periodic snapshots (archive, never delete).
CREATE TABLE technical_plan_new (
    id INTEGER PRIMARY KEY,
    cik TEXT,
    strategy_id TEXT NOT NULL DEFAULT '',
    ticker TEXT,
    analysis_id INTEGER REFERENCES analysis(id),
    cutoff TEXT,
    config_version TEXT,
    price REAL,
    max_acceptable_price REAL,
    plan_status TEXT,
    regime TEXT,
    extension TEXT,
    technical_reliability TEXT,
    allow_average_down INTEGER,
    allow_pyramiding INTEGER,
    thesis_state TEXT,
    alert_level INTEGER,
    macro_review_watchlist INTEGER,
    profile_json TEXT,
    plan_json TEXT,
    explain_json TEXT,
    created_at TEXT,
    UNIQUE (cik, strategy_id, cutoff)
);
INSERT INTO technical_plan_new (
    id, cik, strategy_id, ticker, analysis_id, cutoff, config_version, price, max_acceptable_price,
    plan_status, regime, extension, technical_reliability, allow_average_down, allow_pyramiding,
    thesis_state, alert_level, macro_review_watchlist, profile_json, plan_json, explain_json, created_at
)
SELECT
    tp.id, tp.cik, COALESCE(f.strategy_id, ''), tp.ticker, tp.analysis_id, tp.cutoff, tp.config_version,
    tp.price, tp.max_acceptable_price, tp.plan_status, tp.regime, tp.extension, tp.technical_reliability,
    tp.allow_average_down, tp.allow_pyramiding, tp.thesis_state, tp.alert_level, tp.macro_review_watchlist,
    tp.profile_json, tp.plan_json, tp.explain_json, tp.created_at
FROM technical_plan tp
LEFT JOIN analysis a ON a.id = tp.analysis_id
LEFT JOIN fast_run f ON f.id = a.fast_run_id;
DROP TABLE technical_plan;
ALTER TABLE technical_plan_new RENAME TO technical_plan;

CREATE TABLE IF NOT EXISTS deep_manual_request (
    id INTEGER PRIMARY KEY,
    run_dir TEXT NOT NULL,
    strategy_id TEXT NOT NULL,
    cik TEXT NOT NULL,
    ticker TEXT NOT NULL,
    combined REAL,
    ten_k_status TEXT,
    source TEXT NOT NULL DEFAULT 'manual',
    requested_at TEXT NOT NULL,
    UNIQUE (run_dir, cik)
);

CREATE TABLE IF NOT EXISTS watchlist_item (
    id INTEGER PRIMARY KEY,
    cik TEXT NOT NULL,
    ticker TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    strategy_id TEXT NOT NULL,
    sic TEXT NOT NULL DEFAULT '',
    industry_ff12 TEXT NOT NULL DEFAULT '',
    industry_ff48 TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    target_price REAL,
    notes TEXT NOT NULL DEFAULT '',
    added_at TEXT NOT NULL,
    archived_at TEXT,
    archive_reason TEXT NOT NULL DEFAULT '',
    UNIQUE (cik, strategy_id)
);

CREATE TABLE IF NOT EXISTS portfolio_position (
    id INTEGER PRIMARY KEY,
    cik TEXT NOT NULL,
    ticker TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    strategy_id TEXT NOT NULL,
    sic TEXT NOT NULL DEFAULT '',
    industry_ff12 TEXT NOT NULL DEFAULT '',
    industry_ff48 TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    opened_at TEXT NOT NULL,
    closed_at TEXT,
    close_reason TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_portfolio_position_cik_status ON portfolio_position (cik, status);

CREATE TABLE IF NOT EXISTS portfolio_trade (
    id INTEGER PRIMARY KEY,
    position_id INTEGER NOT NULL REFERENCES portfolio_position(id),
    cik TEXT NOT NULL,
    ticker TEXT NOT NULL,
    trade_type TEXT NOT NULL,
    trade_date TEXT NOT NULL,
    shares REAL NOT NULL,
    price_usd REAL NOT NULL,
    fx_eurusd REAL NOT NULL,
    commission_usd REAL NOT NULL DEFAULT 0.0,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    voided_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_portfolio_trade_pos ON portfolio_trade (position_id, trade_date);

CREATE TABLE IF NOT EXISTS corporate_split (
    id INTEGER PRIMARY KEY,
    cik TEXT NOT NULL,
    ticker TEXT NOT NULL,
    split_date TEXT NOT NULL,
    ratio REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'yahoo',
    created_at TEXT NOT NULL,
    UNIQUE (cik, split_date)
);

CREATE TABLE IF NOT EXISTS portfolio_dividend (
    id INTEGER PRIMARY KEY,
    position_id INTEGER NOT NULL REFERENCES portfolio_position(id),
    cik TEXT NOT NULL,
    ticker TEXT NOT NULL,
    ex_date TEXT NOT NULL,
    pay_date TEXT,
    shares_at_ex REAL NOT NULL,
    amount_per_share_usd REAL NOT NULL,
    gross_usd REAL NOT NULL,
    withholding_rate REAL NOT NULL DEFAULT 0.15,
    withholding_usd REAL NOT NULL DEFAULT 0.0,
    net_usd REAL NOT NULL,
    fx_eurusd REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'proposed',
    source TEXT NOT NULL DEFAULT 'yahoo',
    created_at TEXT NOT NULL,
    decided_at TEXT,
    UNIQUE (position_id, ex_date, source)
);
CREATE INDEX IF NOT EXISTS idx_portfolio_div_pos ON portfolio_dividend (position_id, status);

CREATE TABLE IF NOT EXISTS tracking_snapshot (
    as_of TEXT NOT NULL,
    cik TEXT NOT NULL,
    strategy_id TEXT NOT NULL,
    context TEXT NOT NULL,
    ticker TEXT NOT NULL,
    price_usd REAL,
    fx_eurusd REAL,
    expected_return REAL,
    max_acceptable_price REAL,
    thesis_state TEXT,
    alert_level INTEGER,
    alert_label TEXT,
    tech_status TEXT,
    PRIMARY KEY (as_of, cik, strategy_id, context)
);

CREATE TABLE IF NOT EXISTS portfolio_snapshot (
    as_of TEXT PRIMARY KEY,
    total_value_usd REAL,
    total_value_eur REAL,
    cost_basis_usd REAL,
    cost_basis_eur REAL,
    dividends_net_usd REAL,
    dividends_net_eur REAL,
    twr_usd REAL,
    twr_eur REAL,
    spy_twr_usd REAL,
    spy_twr_eur REAL,
    mwr_usd REAL,
    mwr_eur REAL,
    weighted_expected_return REAL,
    deep_coverage_weight REAL,
    weighted_beta REAL,
    fx_eurusd REAL,
    positions_count INTEGER
);
"""

SCHEMA_9 = """
-- 9: Phase 4 — incremental SEC/Insiders/News sync watermarks, objective monitoring triggers &
--    context events, Finnhub context news, unified calendar and blind DEEP reconciliation diffs.
CREATE TABLE IF NOT EXISTS company_sync_state (
    cik TEXT PRIMARY KEY,
    ticker TEXT NOT NULL DEFAULT '',
    last_sec_filed_at TEXT,
    last_form4_filed_at TEXT,
    last_news_date TEXT,
    last_calendar_sync TEXT,
    last_updated_at TEXT
);

CREATE TABLE IF NOT EXISTS monitoring_event (
    id INTEGER PRIMARY KEY,
    cik TEXT NOT NULL,
    strategy_id TEXT NOT NULL DEFAULT '',
    ticker TEXT NOT NULL,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL,              -- trigger | context | positive
    source TEXT NOT NULL,                -- sec | insiders | deep_check | market | freshness
    event_date TEXT NOT NULL,
    detected_at TEXT NOT NULL,
    dedup_key TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL DEFAULT '{}',
    url TEXT NOT NULL DEFAULT '',
    recommends_deep INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'unread',  -- unread | read | resolved | dismissed
    resolved_by_analysis_id INTEGER REFERENCES analysis(id),
    decided_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_monitoring_event_status ON monitoring_event (status, recommends_deep, event_date);
CREATE INDEX IF NOT EXISTS idx_monitoring_event_cik ON monitoring_event (cik, strategy_id, event_date);

CREATE TABLE IF NOT EXISTS company_news (
    id INTEGER PRIMARY KEY,
    cik TEXT NOT NULL,
    ticker TEXT NOT NULL,
    published_at TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    headline TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    dedup_key TEXT NOT NULL UNIQUE,
    fetched_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_company_news_cik_date ON company_news (cik, published_at DESC);

CREATE TABLE IF NOT EXISTS calendar_event (
    id INTEGER PRIMARY KEY,
    cik TEXT NOT NULL,
    ticker TEXT NOT NULL,
    strategy_id TEXT NOT NULL DEFAULT '',
    event_type TEXT NOT NULL,            -- earnings | ex_dividend | dividend_pay | milestone
    event_date TEXT NOT NULL,
    time_hint TEXT NOT NULL DEFAULT '',  -- bmo | amc | dmh | ''
    status TEXT NOT NULL DEFAULT 'estimated',  -- confirmed | estimated
    source TEXT NOT NULL DEFAULT '',     -- finnhub | yahoo | sec_cadence | deep_rule | sec_datum
    title TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL DEFAULT '{}',
    dedup_key TEXT NOT NULL UNIQUE,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_calendar_event_date ON calendar_event (event_date, cik);

CREATE TABLE IF NOT EXISTS analysis_reconciliation (
    id INTEGER PRIMARY KEY,
    cik TEXT NOT NULL,
    strategy_id TEXT NOT NULL DEFAULT '',
    prev_analysis_id INTEGER NOT NULL REFERENCES analysis(id),
    new_analysis_id INTEGER NOT NULL REFERENCES analysis(id),
    cutoff TEXT NOT NULL,
    diff_json TEXT NOT NULL,
    llm_key TEXT,
    summary_json TEXT,
    status TEXT NOT NULL DEFAULT 'python_only',  -- python_only | waiting | done | invalid
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (prev_analysis_id, new_analysis_id)
);
CREATE INDEX IF NOT EXISTS idx_reconciliation_new ON analysis_reconciliation (new_analysis_id);

CREATE TABLE IF NOT EXISTS monitoring_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

SCHEMA_10 = """
-- 10: Phase 5 — automatic investment journal (frozen purchase snapshots, structured exit reasons,
--     dated personal notes) and optional user-defined target position weights per company.
ALTER TABLE portfolio_position ADD COLUMN target_weight REAL;
ALTER TABLE watchlist_item ADD COLUMN target_weight REAL;
ALTER TABLE portfolio_trade ADD COLUMN exit_reason TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS journal_trade_snapshot (
    id INTEGER PRIMARY KEY,
    trade_id INTEGER NOT NULL UNIQUE REFERENCES portfolio_trade(id),
    position_id INTEGER NOT NULL REFERENCES portfolio_position(id),
    cik TEXT NOT NULL,
    ticker TEXT NOT NULL,
    strategy_id TEXT NOT NULL DEFAULT '',
    trade_date TEXT NOT NULL,
    entry_price_usd REAL NOT NULL,
    fx_eurusd REAL NOT NULL,
    has_deep INTEGER NOT NULL DEFAULT 0,
    analysis_id INTEGER REFERENCES analysis(id),
    deep_cutoff TEXT,
    deep_config_version TEXT,
    strategy_version TEXT,
    thesis_headline TEXT NOT NULL DEFAULT '',
    weighted_value_usd REAL,
    bear_mid_usd REAL,
    base_low_usd REAL,
    base_mid_usd REAL,
    base_high_usd REAL,
    bull_mid_usd REAL,
    max_acceptable_price_usd REAL,
    expected_return_at_entry REAL,
    margin_of_safety_at_entry REAL,
    discount_rate REAL,
    risk_level TEXT NOT NULL DEFAULT '',
    strengths_summary TEXT NOT NULL DEFAULT '',
    thesis_state_at_entry TEXT NOT NULL DEFAULT '',
    alert_level_at_entry INTEGER,
    alert_label_at_entry TEXT NOT NULL DEFAULT '',
    milestones_json TEXT NOT NULL DEFAULT '[]',
    macro_context_line TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_journal_snap_cik ON journal_trade_snapshot (cik, strategy_id, trade_date);
CREATE INDEX IF NOT EXISTS idx_journal_snap_pos ON journal_trade_snapshot (position_id, trade_date);

CREATE TABLE IF NOT EXISTS journal_note (
    id INTEGER PRIMARY KEY,
    cik TEXT NOT NULL,
    ticker TEXT NOT NULL,
    strategy_id TEXT NOT NULL DEFAULT '',
    position_id INTEGER REFERENCES portfolio_position(id),
    note_date TEXT NOT NULL,
    tag TEXT NOT NULL DEFAULT 'reflexion',
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    archived_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_journal_note_cik ON journal_note (cik, note_date DESC);
"""

SCHEMA_11 = """
-- The calendar keeps results, dividends and DEEP milestones: dates quoted in filings (regulatory
-- deadlines and the like) are no longer shown.
DELETE FROM calendar_event WHERE event_type = 'sec_date';

-- The user's own choices from Ajustes (src/settings.py). config/ keeps the defaults; a key here
-- overrides one default for this installation only (outside git, so `git pull` never clashes).
-- The Macro alert has three levels (Vigilancia, Tensión, Pánico) instead of a yes/no flag.
ALTER TABLE technical_plan RENAME COLUMN macro_review_watchlist TO macro_alert_level;

CREATE TABLE user_setting (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,      -- JSON
    updated_at TEXT NOT NULL
);
"""

SCHEMA_12 = """
-- 12: Block D — explicit execution mode ('llm' | 'mechanical') on analysis, review and
--     technical_plan, direct strategy_id and facts_as_of on analysis for deterministic
--     prevalence (newer financial results always win; on the same results, LLM wins).
ALTER TABLE analysis ADD COLUMN mode TEXT NOT NULL DEFAULT 'llm' CHECK (mode IN ('llm', 'mechanical'));
ALTER TABLE analysis ADD COLUMN strategy_id TEXT NOT NULL DEFAULT '';
ALTER TABLE analysis ADD COLUMN facts_as_of TEXT;

UPDATE analysis SET mode = 'mechanical', stage = 'done' WHERE stage = 'basic';
UPDATE analysis
   SET strategy_id = COALESCE((SELECT f.strategy_id FROM fast_run f WHERE f.id = analysis.fast_run_id), '')
 WHERE strategy_id = '';
UPDATE analysis
   SET facts_as_of = COALESCE(
       (SELECT s.as_of FROM signal s WHERE s.analysis_id = analysis.id AND s.name = 'revenue_ttm' AND s.as_of IS NOT NULL AND s.as_of != ''),
       (SELECT MAX(d.period_end) FROM document d WHERE d.cik = analysis.cik AND d.form IN ('10-K', '10-Q') AND d.filed_at <= analysis.cutoff AND d.period_end IS NOT NULL AND d.period_end != ''),
       analysis.cutoff
   )
 WHERE facts_as_of IS NULL;

CREATE INDEX IF NOT EXISTS idx_analysis_current
    ON analysis (cik, strategy_id, stage, facts_as_of DESC, mode, cutoff DESC, id DESC);

ALTER TABLE review ADD COLUMN mode TEXT NOT NULL DEFAULT 'llm' CHECK (mode IN ('llm', 'mechanical'));
ALTER TABLE review ADD COLUMN needs_llm_review INTEGER NOT NULL DEFAULT 0 CHECK (needs_llm_review IN (0, 1));
UPDATE review
   SET mode = CASE
       WHEN llm_key IS NOT NULL THEN 'llm'
       WHEN text LIKE 'Revisión sin LLM:%' THEN 'mechanical'
       ELSE 'llm'
   END;

ALTER TABLE technical_plan ADD COLUMN analysis_mode TEXT NOT NULL DEFAULT 'llm' CHECK (analysis_mode IN ('llm', 'mechanical'));
UPDATE technical_plan
   SET analysis_mode = COALESCE((SELECT a.mode FROM analysis a WHERE a.id = technical_plan.analysis_id), 'llm');
"""

MIGRATIONS = [SCHEMA, SCHEMA_2, SCHEMA_3, SCHEMA_4, SCHEMA_5, SCHEMA_6, SCHEMA_7, SCHEMA_8, SCHEMA_9, SCHEMA_10,
              SCHEMA_11, SCHEMA_12]     # applied in order; an applied migration is never edited


def db_path() -> Path:
    return settings.DATA_DIR / "federales.db"


def migrate(conn: sqlite3.Connection) -> int:
    """Applies the migrations not applied yet (`PRAGMA user_version` counts them); returns the version."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for n, script in enumerate(MIGRATIONS[version:], start=version + 1):
        conn.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {n};\nCOMMIT;")
    return len(MIGRATIONS)


def connect(path: Optional[Path] = None) -> sqlite3.Connection:
    p = Path(path or db_path())
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p, timeout=120)      # another federales process may be writing
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    migrate(conn)
    return conn


def backup_bytes() -> bytes:
    """A consistent copy of data/federales.db (SQLite online backup, safe while other processes write)."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        dest_path = Path(tmp) / "federales.db"
        src, dest = connect(), sqlite3.connect(dest_path)
        try:
            src.backup(dest)
        finally:
            dest.close()
            src.close()
        return dest_path.read_bytes()


def upsert(conn: sqlite3.Connection, table: str, row: Dict[str, Any], keys: Iterable[str]) -> None:
    """Insert or replace one row (keys: the columns that identify it)."""
    row = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v) for k, v in row.items()}
    cols = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    updates = ", ".join(f"{c}=excluded.{c}" for c in row if c not in set(keys)) or f"{next(iter(keys))}=excluded.{next(iter(keys))}"
    conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks}) ON CONFLICT({', '.join(keys)}) DO UPDATE SET {updates}",
                 tuple(row.values()))
