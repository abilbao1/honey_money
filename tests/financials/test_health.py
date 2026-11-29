"""Maintenance of the extraction: categories of the missing-data cases, new cases, regressions and review checks."""
import json
import sqlite3

from src.financials import health


def _run(tmp_path, name, cutoff, companies):
    d = tmp_path / name
    d.mkdir()
    (d / "filter.json").write_text(json.dumps({"data_cutoff": cutoff, "companies": companies}), encoding="utf-8")
    return str(d)


def _co(ticker, failure, reasons=()):
    return {"ticker": ticker, "cik": ticker.rjust(10, "0"), "name": ticker, "failure_type": failure, "reasons": list(reasons)}


def test_categories_of_the_reasons():
    assert health.parse_reason("capex_ttm missing (STALE: capex: last quarter 2019-12-31)") == \
        ("capex_ttm", "STALE", "capex: last quarter 2019-12-31")
    assert health.category("operating_income_ttm", "NOT_COMPUTABLE", "operating_income: missing quarter before 2026-03-31") == "missing_report"
    assert health.category("maintenance_fcf_margin", "STALE", "capex: last quarter 2019-12-31") == "stale_tag"
    assert health.category("market_cap", "NOT_COMPUTABLE", "INSUFFICIENT_MULTI_CLASS_DATA") == "share_classes"
    assert health.category("operating_income_ttm", "NOT_REPORTED", "operating income not reported nor derivable") == "operating_income"


def test_regressions_and_new_cases_against_the_previous_run(tmp_path):
    conn = sqlite3.connect(":memory:")
    a = _run(tmp_path, "a", "2026-11-22", [_co("NEE", ""), _co("XEL", "ECONOMIC"),
                                            _co("ACN", "DATA_QUALITY", ["market_cap missing (NOT_COMPUTABLE: no price)"])])
    b = _run(tmp_path, "b", "2026-12-22", [_co("ACN", ""), _co("XEL", "ECONOMIC"),
                                            _co("NEE", "DATA_QUALITY", ["capex_ttm missing (STALE: capex: last quarter 2026-06-30)"]),
                                            _co("NEW", "DATA_QUALITY", ["revenue_cagr_3y missing (NOT_COMPUTABLE: revenue: insufficient quarterly history)"])])
    health.record(conn, a, "S")
    health.record(conn, b, "S")
    rep = health.report(conn, b)
    assert {c["ticker"] for c in rep["regressions"]} == {"NEE"}          # measured before, a tag changed
    assert {c["ticker"] for c in rep["new"]} == {"NEE", "NEW"}
    assert rep["categories"] == {"stale_tag": 1, "short_history": 1}
    assert not rep["review_due"]                                          # below the thresholds of the config


def test_a_review_may_only_cite_the_evidence_of_its_case():
    allowed = {"NEE": {"custom:CapitalExpendituresOfFPL"}}
    ok = {"cases": [{"ticker": "NEE", "category": "capex", "proposal": {"type": "custom_pattern", "tag": "custom:CapitalExpendituresOfFPL"}}]}
    bad = {"cases": [{"ticker": "NEE", "category": "capex", "proposal": {"type": "add_tag", "tag": "us-gaap:InventedTag"}},
                     {"ticker": "ZZZ", "category": "capex"}]}
    assert health.validate_review(ok, allowed) == []
    assert len(health.validate_review(bad, allowed)) == 2
