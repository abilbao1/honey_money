"""Tests for the unified corporate splits registry, reconciliation, IPO cutoff,
mechanical normalizer, health discrepancy reporting, and portfolio integration.
"""
import json
from pathlib import Path
import sqlite3
import pytest

from src.financials import splits
from src.financials.facts import extract


# ---------------------------------------------------------------------------
# Mechanical normalizer & rule (filed, cutoff]
# ---------------------------------------------------------------------------

def test_unsplit_company_control():
    raw_facts = [
        {"end": "2021-12-31", "val": 50_000_000.0, "filed": "2022-02-15", "form": "10-K"},
        {"end": "2022-12-31", "val": 51_000_000.0, "filed": "2023-02-15", "form": "10-K"},
        {"end": "2023-12-31", "val": 52_000_000.0, "filed": "2024-02-15", "form": "10-K"},
    ]
    normalized = splits.normalize_share_facts(raw_facts, [], share_basis="DILUTED_WEIGHTED_AVG", data_cutoff="2026-09-26")
    assert len(normalized) == 3
    for f in normalized:
        assert f["split_adjustment_factor"] == 1.0
        assert f["shares_raw"] == f["shares_adjusted"]
        assert f["adjustment_status"] == "UNADJUSTED_NO_SPLIT"
        assert f["split_events_applied"] == []


def test_single_and_multiple_splits_filing_date_rule():
    events = [
        {"effective_date": "2021-03-01", "ratio": 2.0, "event_type": "split"},
        {"effective_date": "2024-06-01", "ratio": 3.0, "event_type": "split"},
    ]
    raw_facts = [
        {"start": "2019-01-01", "end": "2019-12-31", "val": 100.0, "filed": "2020-02-15", "form": "10-K"},
        {"start": "2022-01-01", "end": "2022-12-31", "val": 205.0, "filed": "2023-02-15", "form": "10-K"},
        {"start": "2022-01-01", "end": "2022-12-31", "val": 615.0, "filed": "2025-02-15", "form": "10-K"},
        {"start": "2025-01-01", "end": "2025-12-31", "val": 620.0, "filed": "2026-02-15", "form": "10-K"},
    ]
    norm = splits.normalize_share_facts(raw_facts, events, data_cutoff="2026-09-26")
    by_key = {(f["end"], f["filed"]): f for f in norm}

    # Filed before both splits -> x6
    assert by_key[("2019-12-31", "2020-02-15")]["shares_adjusted"] == 600.0
    assert by_key[("2019-12-31", "2020-02-15")]["split_adjustment_factor"] == 6.0
    # Filed between split 1 and split 2 -> x3
    assert by_key[("2022-12-31", "2023-02-15")]["shares_adjusted"] == 615.0
    assert by_key[("2022-12-31", "2023-02-15")]["split_adjustment_factor"] == 3.0
    # Comparative restated in post-split 10-K -> x1, no double adjustment
    assert by_key[("2022-12-31", "2025-02-15")]["shares_adjusted"] == 615.0
    assert by_key[("2022-12-31", "2025-02-15")]["split_adjustment_factor"] == 1.0
    assert by_key[("2022-12-31", "2025-02-15")]["adjustment_status"] == "ALREADY_RESTATED_IN_FILING"
    # Post-split -> x1
    assert by_key[("2025-12-31", "2026-02-15")]["shares_adjusted"] == 620.0
    assert by_key[("2025-12-31", "2026-02-15")]["adjustment_status"] == "UNADJUSTED_NO_SPLIT"

    # Idempotency: re-running must not double-multiply
    norm2 = splits.normalize_share_facts(norm, events, data_cutoff="2026-09-26")
    assert [f["shares_adjusted"] for f in norm2] == [f["shares_adjusted"] for f in norm]


def test_point_in_time_effective_date_cutoff():
    """A split effective after `data_cutoff` must NOT adjust facts before its effective date."""
    events = [{"effective_date": "2026-08-11", "ratio": 2.0, "event_type": "split"}]
    fact = {"start": "2026-04-01", "end": "2026-06-30", "val": 988.0, "filed": "2026-08-07", "form": "10-Q"}

    pre = splits.normalize_share_facts([dict(fact)], events, data_cutoff="2026-08-10")
    assert pre[0]["shares_adjusted"] == 988.0
    assert pre[0]["split_adjustment_factor"] == 1.0

    post = splits.normalize_share_facts([dict(fact)], events, data_cutoff="2026-08-11")
    assert post[0]["shares_adjusted"] == 1976.0
    assert post[0]["split_adjustment_factor"] == 2.0


def test_reverse_split_normalization():
    events = [{"effective_date": "2021-08-02", "ratio": 0.125, "event_type": "reverse_split"}]
    raw = [
        {"start": "2020-01-01", "end": "2020-12-31", "val": 8_800.0, "filed": "2021-02-12", "form": "10-K"},
        {"start": "2021-01-01", "end": "2021-12-31", "val": 1_100.0, "filed": "2022-02-11", "form": "10-K"},
    ]
    norm = splits.normalize_share_facts(raw, events, data_cutoff="2026-01-01")
    assert norm[0]["shares_adjusted"] == 1_100.0
    assert norm[0]["split_adjustment_factor"] == 0.125
    assert norm[1]["shares_adjusted"] == 1_100.0


def test_amended_filing_10ka_precedence():
    data = {"facts": {"us-gaap": {"WeightedAverageNumberOfDilutedSharesOutstanding": {"units": {"shares": [
        {"start": "2022-01-01", "end": "2022-12-31", "val": 500.0, "filed": "2023-02-15", "form": "10-K", "accn": "0001-23-0001"},
        {"start": "2022-01-01", "end": "2022-12-31", "val": 520.0, "filed": "2023-05-15", "form": "10-K/A", "accn": "0001-23-0002"},
    ]}}, "NetIncomeLoss": {"units": {"USD": [
        {"start": "2022-01-01", "end": "2022-12-31", "val": 10.0, "filed": "2023-02-15", "form": "10-K", "accn": "0001-23-0001"},
    ]}}}}}
    facts = extract(data, "2026-09-26")
    winner = facts.annual["shares_diluted_weighted_avg"]["2022-12-31"]
    assert winner.val == 520.0 and winner.form == "10-K/A"


def test_near_2x_share_issuance_without_split_not_adjusted():
    raw = [
        {"start": "2021-01-01", "end": "2021-12-31", "val": 100.0, "filed": "2022-02-15", "form": "10-K"},
        {"start": "2022-01-01", "end": "2022-12-31", "val": 198.0, "filed": "2023-02-15", "form": "10-K"},
    ]
    rec = splits.reconcile_company_events("0009990001", "ISSU", [], "2010-01-04", [], [], raw, "2010-03-01", "2026-01-01")
    assert rec["events"] == []
    norm = splits.normalize_share_facts(raw, rec["events"], data_cutoff="2026-01-01")
    assert [f["shares_adjusted"] for f in norm] == [100.0, 198.0]


# ---------------------------------------------------------------------------
# Reconciliation: spin-offs, other-class dividends, stock dividends, inverted XBRL, IPOs
# ---------------------------------------------------------------------------

def test_reconcile_excludes_spinoff_and_keeps_reverse_split():
    shares = [
        {"start": "2019-01-01", "end": "2019-12-31", "val": 8724.0, "filed": "2020-02-24", "form": "10-K"},
        {"start": "2019-01-01", "end": "2019-12-31", "val": 1091.0, "filed": "2022-02-11", "form": "10-K"},
        {"start": "2022-01-01", "end": "2022-12-31", "val": 1101.0, "filed": "2023-02-10", "form": "10-K"},
        {"start": "2022-01-01", "end": "2022-12-31", "val": 1101.0, "filed": "2024-02-02", "form": "10-K"},
        {"start": "2023-01-01", "end": "2023-12-31", "val": 1099.0, "filed": "2024-02-02", "form": "10-K"},
        {"start": "2023-01-01", "end": "2023-12-31", "val": 1099.0, "filed": "2025-02-03", "form": "10-K"},
    ]
    xbrl = [{"end": "2021-07-30", "val": 0.125, "filed": "2021-10-26", "form": "10-Q"}]
    yahoo = [("2021-08-02", 0.125), ("2023-01-04", 1.281), ("2024-04-02", 1.253)]

    rec = splits.reconcile_company_events("0009990002", "SPIN", yahoo, "2010-01-04", [], xbrl, shares, "2010-03-01", "2026-01-01")
    by_date = {e["effective_date"]: e for e in rec["events"]}
    assert by_date["2021-08-02"]["event_type"] == "reverse_split"
    assert by_date["2021-08-02"]["ratio"] == 0.125
    assert by_date["2023-01-04"]["event_type"] == "spinoff"
    assert by_date["2024-04-02"]["event_type"] == "spinoff"

    # Spin-offs are ignored by normalize_share_facts
    norm = splits.normalize_share_facts([dict(s) for s in shares], rec["events"], data_cutoff="2026-01-01")
    fy2023 = [f for f in norm if f["end"] == "2023-12-31" and f["filed"] == "2024-02-02"][0]
    assert fy2023["split_adjustment_factor"] == 1.0
    assert fy2023["shares_adjusted"] == 1099.0


def test_reconcile_other_class_dividend_uses_exact_sec_ratio():
    shares = [
        {"start": "2013-01-01", "end": "2013-12-31", "val": 340.0, "filed": "2014-02-12", "form": "10-K"},
        {"start": "2013-01-01", "end": "2013-12-31", "val": 680.0, "filed": "2015-02-06", "form": "10-K"},
    ]
    xbrl = [{"end": "2014-04-02", "val": 2.0, "filed": "2014-04-25", "form": "10-Q"}]
    rec = splits.reconcile_company_events(
        "0009990003", "CLSA", [("2014-04-03", 1.998)], "2010-01-04", ["2014-03-27"], xbrl, shares, "2010-03-01", "2026-01-01"
    )
    assert len(rec["events"]) == 1
    ev = rec["events"][0]
    assert ev["effective_date"] == "2014-04-03"
    assert ev["ratio"] == 2.0
    assert ev["event_type"] == "other_class_dividend"


def test_reconcile_small_stock_dividend_and_inverted_xbrl_discrepancy():
    shares = [
        {"start": "2015-01-01", "end": "2015-12-31", "val": 26.24, "filed": "2016-02-24", "form": "10-K"},
        {"start": "2015-01-01", "end": "2015-12-31", "val": 30.18, "filed": "2018-03-01", "form": "10-K"},
    ]
    rec = splits.reconcile_company_events(
        "0009990004", "DIVS", [("2016-10-06", 1.15)], "2010-01-04", [], [], shares, "2010-03-01", "2026-01-01"
    )
    assert rec["events"][0]["event_type"] == "stock_dividend"
    assert rec["events"][0]["ratio"] == 1.15
    assert rec["events"][0]["sec_confirmed"] is True

    # Inverted XBRL tag (0.5 vs Yahoo 2.0) keeps Yahoo 2.0 and logs discrepancy
    shares2 = [
        {"start": "2018-01-01", "end": "2018-12-31", "val": 100.0, "filed": "2019-02-20", "form": "10-K"},
        {"start": "2018-01-01", "end": "2018-12-31", "val": 200.0, "filed": "2020-02-20", "form": "10-K"},
    ]
    xbrl_inv = [{"end": "2019-06-01", "val": 0.5, "filed": "2019-08-01", "form": "10-Q"}]
    rec2 = splits.reconcile_company_events(
        "0009990005", "INVT", [("2019-06-03", 2.0)], "2010-01-04", [], xbrl_inv, shares2, "2010-03-01", "2026-01-01"
    )
    assert rec2["events"][0]["ratio"] == 2.0
    assert any(d["kind"] == "xbrl_inverted_ratio" for d in rec2["discrepancies"])


def test_ipo_excludes_pre_ipo_and_partial_ipo_periods_but_keeps_derived_q4(tmp_path, monkeypatch):
    reg_file = tmp_path / "splits.json"
    reg_file.write_text(json.dumps({
        "version": 1, "complete": True, "by_cik": {
            "0009990010": {"ticker": "IPOX", "ipo_date": "2019-04-18", "events": [], "discrepancies": []}
        }
    }), encoding="utf-8")
    monkeypatch.setenv("FEDERALES_SPLITS_PATH", str(reg_file))
    splits.clear_cache()

    data = {"facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [
            {"start": "2018-02-01", "end": "2019-01-31", "val": 330e6, "filed": "2020-03-20", "form": "10-K"},
            {"start": "2019-02-01", "end": "2020-01-31", "val": 622e6, "filed": "2020-03-20", "form": "10-K"},
            {"start": "2020-02-01", "end": "2021-01-31", "val": 2651e6, "filed": "2021-03-18", "form": "10-K"},
        ]}},
        "WeightedAverageNumberOfDilutedSharesOutstanding": {"units": {"shares": [
            {"start": "2018-02-01", "end": "2019-01-31", "val": 116e6, "filed": "2020-03-20", "form": "10-K"},
            {"start": "2019-02-01", "end": "2019-04-30", "val": 136e6, "filed": "2019-06-07", "form": "10-Q"},
            {"start": "2019-05-01", "end": "2019-07-31", "val": 292e6, "filed": "2019-09-13", "form": "10-Q"},
            {"start": "2019-08-01", "end": "2019-10-31", "val": 293e6, "filed": "2019-12-09", "form": "10-Q"},
            {"start": "2019-02-01", "end": "2019-10-31", "val": 241.5e6, "filed": "2019-12-09", "form": "10-Q"},
            {"start": "2019-02-01", "end": "2020-01-31", "val": 254.3e6, "filed": "2020-03-20", "form": "10-K"},
            {"start": "2020-02-01", "end": "2021-01-31", "val": 298e6, "filed": "2021-03-18", "form": "10-K"},
        ]}},
    }}}
    cf = extract(data, "2021-06-30", cik="0009990010")
    assert cf.ipo_date == "2019-04-18"
    # Revenues untouched (all 3 annual periods kept)
    assert len(cf.annual["revenue"]) == 3
    # Share annual series excludes FY2019 (pre-IPO) AND FY2020 (partial IPO year), keeps FY2021
    assert list(cf.annual["shares_diluted_weighted_avg"].keys()) == ["2021-01-31"]
    # Discrete quarters exclude Q1 (2019-02-01 < ipo_date) but KEEP Q2, Q3 and derived Q4 (2019-11-01 >= ipo_date)
    q_ends = [q.end for q in cf.quarters["shares_diluted_weighted_avg"]]
    assert "2019-04-30" not in q_ends
    assert "2019-07-31" in q_ends and "2019-10-31" in q_ends and "2020-01-31" in q_ends


def test_repeated_xbrl_disclosure_not_treated_as_new_split():
    tag = "WeightedAverageNumberOfDilutedSharesOutstanding"
    split_tag = [
        {"end": "2023-10-20", "val": 2.0, "filed": "2023-10-25", "form": "10-Q"},
        {"end": "2024-12-28", "val": 2.0, "filed": "2025-02-26", "form": "10-K"},
    ]
    shares = [
        {"start": "2022-01-01", "end": "2022-12-31", "val": 56_555_000.0, "filed": "2023-02-28", "form": "10-K", "source_tag": tag},
        {"start": "2022-01-01", "end": "2022-12-31", "val": 113_110_000.0, "filed": "2024-02-28", "form": "10-K", "source_tag": tag},
        {"start": "2022-01-01", "end": "2022-12-31", "val": 113_110_000.0, "filed": "2025-02-26", "form": "10-K", "source_tag": tag},
        {"start": "2024-01-01", "end": "2024-03-30", "val": 114_145_000.0, "filed": "2024-04-24", "form": "10-Q", "source_tag": tag},
        {"start": "2024-01-01", "end": "2024-03-30", "val": 114_145_000.0, "filed": "2025-04-23", "form": "10-Q", "source_tag": tag},
    ]
    rec = splits.reconcile_company_events("0009990011", "", None, None, [], split_tag, shares, "2010-03-01", "2026-11-22")
    assert [e["effective_date"] for e in rec["events"]] == ["2023-10-20"]
    q1 = [f for f in splits.normalize_share_facts(shares, rec["events"], data_cutoff="2026-11-22") if f["end"] == "2024-03-30"]
    assert all(f["val"] == 114_145_000.0 for f in q1)


def test_portfolio_uses_unified_registry_and_excludes_spinoffs_and_other_class(tmp_path, monkeypatch):
    from src.db import migrate
    from src.portfolio.store import splits_for_cik

    reg_file = tmp_path / "splits.json"
    reg_file.write_text(json.dumps({
        "version": 1, "complete": True, "by_cik": {
            "0009990020": {
                "ticker": "TEST", "ipo_date": None, "discrepancies": [],
                "events": [
                    {"effective_date": "2022-06-01", "ratio": 2.0, "event_type": "split", "source": "yahoo+xbrl"},
                    {"effective_date": "2023-04-01", "ratio": 2.0, "event_type": "other_class_dividend", "source": "yahoo+xbrl"},
                    {"effective_date": "2024-04-01", "ratio": 1.196, "event_type": "spinoff", "source": "yahoo_spinoff_excluded"},
                ],
            }
        }
    }), encoding="utf-8")
    monkeypatch.setenv("FEDERALES_SPLITS_PATH", str(reg_file))
    splits.clear_cache()

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    migrate(conn)

    # Portfolio only applies same-class split (2022-06-01), ignores other_class_dividend & spinoff
    assert splits_for_cik(conn, "0009990020") == [("2022-06-01", 2.0)]
    notices = splits.portfolio_notices("0009990020", after="2022-01-01", up_to="2025-01-01")
    assert [(n["effective_date"], n["event_type"]) for n in notices] == [
        ("2023-04-01", "other_class_dividend"),
        ("2024-04-01", "spinoff"),
    ]


def test_mid_large_deep_dilution_has_no_red_requires():
    cfg = json.loads(Path("config/deep_strategies/mid_large.json").read_text(encoding="utf-8"))
    dil = cfg["checklist"]["tests"]["dilution"]
    assert "red_requires" not in dil
    assert dil["red_above"] == 0.03


def test_health_splits_report_surfaces_discrepancies(tmp_path, monkeypatch):
    from src.financials import health

    reg_file = tmp_path / "splits.json"
    reg_file.write_text(json.dumps({
        "version": 1, "updated_at": "2026-12-03T22:00:00+00:00", "complete": True,
        "stats": {"sec_events": 10, "excluded_spinoffs": 2, "ipos_detected": 1, "discrepancies": 1},
        "by_cik": {
            "0009990030": {
                "ticker": "DISC", "ipo_date": None, "events": [],
                "discrepancies": [{"kind": "xbrl_inverted_ratio", "date": "2020-05-01", "detail": "0.5 vs 2.0"}],
            }
        }
    }), encoding="utf-8")
    monkeypatch.setenv("FEDERALES_SPLITS_PATH", str(reg_file))
    splits.clear_cache()

    rep = health.splits_report()
    assert rep["registry_present"] is True
    assert rep["discrepancy_count"] == 1
    assert rep["by_kind"] == {"xbrl_inverted_ratio": 1}
    md = health.render_splits(rep)
    assert "DISC" in md and "xbrl_inverted_ratio" in md


# ---------------------------------------------------------------------------
# Real SEC + registry verification (requires local data/corporate_actions/splits.json & companyfacts.zip)
# ---------------------------------------------------------------------------

@pytest.mark.local_data
def test_real_sec_cases_and_zero_company_specific_rules():
    """Verifies CPRT, MNST, NVDA, AAPL, UAA, GOOGL, CRVL, GE (reverse split + spin-offs),
    MMM/EBAY (spin-offs), ZM (IPO), APH (point-in-time), and zero hardcoded company tokens in src/."""
    from src.financials import store
    from src.financials.catalog import Company

    if not splits.registry_path().is_file():
        pytest.skip("splits registry not built yet (`federales fetch splits`)")

    # 1. CPRT at 2017-06-30 (post-2017 split, pre-2022/2023 splits): all years continuous ~244-307M
    cprt_17 = store.load("0000900075", "2017-06-30")
    sh_17 = {e[:4]: f.val / 1e6 for e, f in cprt_17.annual["shares_diluted_weighted_avg"].items()}
    assert 240 <= sh_17["2016"] <= 265
    assert 250 <= sh_17["2015"] <= 275
    assert 250 <= sh_17["2014"] <= 275
    assert 250 <= sh_17["2013"] <= 275

    # 2. MNST: 2026-08-11 ex-date vs 2026-08-07 10-Q -> pre-split cutoff (2026-08-10) ~988M, post-split (2026-11-22) ~1976M
    mnst_pre = Company(store.load("0000865752", "2026-08-10"), {}, "MNST", "2026-08-10")
    mnst_post = Company(store.load("0000865752", "2026-11-22"), {}, "MNST", "2026-11-22")
    assert 950e6 <= mnst_pre.value("diluted_shares_ttm") <= 1_050e6
    assert 1_900e6 <= mnst_post.value("diluted_shares_ttm") <= 2_050e6

    # 3. NVDA & AAPL: smooth recent annual diluted shares
    for cik in ("0001045810", "0000320193"):
        cf = store.load(cik, "2026-11-22")
        vals = [f.val for _, f in sorted(cf.annual["shares_diluted_weighted_avg"].items())[-5:]]
        assert max(vals) / min(vals) < 1.3

    # 4. UAA (0001336917): 2016 Class C dividend -> SEC series smooth (~420-470M), event_type=other_class_dividend
    uaa_evs = splits.sec_events("0001336917", "2026-11-22")
    assert any(e["effective_date"] == "2016-04-08" and e["event_type"] == "other_class_dividend" for e in uaa_evs)
    assert not any(e["effective_date"] == "2016-04-08" for e in splits.portfolio_events("0001336917"))

    # 5. GOOGL (0001652044): 2014 Class C exact 2.0 + 2022 20:1
    googl_evs = {e["effective_date"]: e for e in splits.sec_events("0001652044", "2026-11-22")}
    assert googl_evs["2014-04-03"]["ratio"] == 2.0
    assert googl_evs["2014-04-03"]["event_type"] == "other_class_dividend"
    assert googl_evs["2022-07-18"]["ratio"] == 20.0

    # 6. CRVL (0000874866): 2013 2:1 and 2024 3:1 -> smooth ~51-58M
    crvl = store.load("0000874866", "2026-11-22")
    crvl_vals = [f.val / 1e6 for _, f in sorted(crvl.annual["shares_diluted_weighted_avg"].items())[-5:]]
    assert all(48 <= v <= 62 for v in crvl_vals)

    # 7. GE (0000040545): 2021 1:8 reverse split applied, 2023/2024 spin-offs excluded -> smooth ~1060-1150M
    ge = store.load("0000040545", "2026-11-22")
    ge_vals = [f.val / 1e6 for _, f in sorted(ge.annual["shares_diluted_weighted_avg"].items())[-6:]]
    assert all(1000 <= v <= 1200 for v in ge_vals)

    # 8. MMM (0000066740) & EBAY (0001065088): spin-offs excluded from SEC events
    assert splits.sec_events("0000066740", "2026-11-22") == []
    assert splits.sec_events("0001065088", "2026-11-22") == []

    # 9. ZM (0001585521): IPO 2019-04-18 -> at 2021-06-30 pre-IPO excluded, realistic YoY dilution (< 10%, not +56%)
    zm = Company(store.load("0001585521", "2021-06-30"), {}, "ZM", "2021-06-30")
    assert zm.facts.ipo_date == "2019-04-18"
    assert -0.05 <= zm.value("diluted_shares_growth_yoy") <= 0.10

    # 10. APH (0000820313): point-in-time across 2026-09-03 2:1 split
    aph_pre = Company(store.load("0000820313", "2026-07-01"), {}, "APH", "2026-07-01")
    aph_post = Company(store.load("0000820313", "2026-09-26"), {}, "APH", "2026-09-26")
    assert 1_200e6 <= aph_pre.value("diluted_shares_ttm") <= 1_350e6
    assert 2_450e6 <= aph_post.value("diluted_shares_ttm") <= 2_700e6

    # 11. Zero company-specific rules in src/
    prohibited_tokens = ["APH", "MNST", "ALSN", "0000820313", "0000865752", "0001411207"]
    for src_path in Path("src").rglob("*.py"):
        source_code = src_path.read_text(encoding="utf-8")
        for token in prohibited_tokens:
            assert token not in source_code, f"PROHIBITED company-specific token '{token}' found in {src_path}!"
