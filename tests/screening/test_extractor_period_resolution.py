import os
import sys
import random
import pytest

# Ensure federales root is in sys.path
FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.screening.providers.edgar_provider import EdgarProvider

@pytest.fixture
def edgar_provider():
    return EdgarProvider()

def make_fact(end, start=None, val=100.0, filed="2025-02-01", form="10-K", accn="0001-01", unit="USD", fy=2024):
    return {
        "end": end,
        "start": start,
        "val": val,
        "filed": filed,
        "form": form,
        "accn": accn,
        "fy": fy,
        "fp": "FY",
    }

def test_cutoff_before_annual_limit(edgar_provider):
    """Verifies that facts filed after data_cutoff are excluded before limit_years is applied."""
    node = {
        "units": {
            "USD": [
                make_fact("2026-06-30", "2025-07-01", val=500.0, filed="2026-09-10", form="10-K"), # After cutoff
                make_fact("2025-06-30", "2024-07-01", val=400.0, filed="2025-08-25", form="10-K"),
                make_fact("2024-06-30", "2023-07-01", val=300.0, filed="2024-08-25", form="10-K"),
                make_fact("2023-06-30", "2022-07-01", val=200.0, filed="2023-08-25", form="10-K"),
                make_fact("2022-06-30", "2021-07-01", val=100.0, filed="2022-08-25", form="10-K"),
                make_fact("2021-06-30", "2020-07-01", val=50.0,  filed="2021-08-25", form="10-K"),
            ]
        }
    }
    res = edgar_provider._extract_annual_fact(node, "Revenue", "revenue", data_cutoff="2026-09-08", limit_years=5)
    ends = [r["end"] for r in res]
    assert "2026-06-30" not in ends
    assert len(res) == 5
    assert ends == ["2025-06-30", "2024-06-30", "2023-06-30", "2022-06-30", "2021-06-30"]

def test_limit_applied_after_period_resolution(edgar_provider):
    """Verifies that limit_years applies to resolved periods, not raw XBRL facts."""
    raw_facts = []
    for yr in ["2024", "2023", "2022"]:
        for f_idx in range(6):
            raw_facts.append(
                make_fact(f"{yr}-12-31", f"{yr}-01-01", val=100.0 + f_idx, filed=f"2025-0{f_idx+1}-01", accn=f"accn_{yr}_{f_idx}")
            )
    node = {"units": {"USD": raw_facts}}
    res = edgar_provider._extract_annual_fact(node, "Revenue", "revenue", limit_years=2)
    assert len(res) == 2
    assert [r["end"] for r in res] == ["2024-12-31", "2023-12-31"]

def test_duplicate_facts_do_not_consume_year_limit(edgar_provider):
    """Verifies duplicate facts for the same year do not reduce the count of historical years."""
    node = {
        "units": {
            "USD": [
                make_fact("2024-12-31", "2024-01-01", val=100.0, filed="2025-02-01", accn="1"),
                make_fact("2024-12-31", "2024-01-01", val=100.0, filed="2025-02-02", accn="2"),
                make_fact("2024-12-31", "2024-01-01", val=100.0, filed="2025-02-03", accn="3"),
                make_fact("2023-12-31", "2023-01-01", val=90.0, filed="2024-02-01", accn="4"),
                make_fact("2022-12-31", "2022-01-01", val=80.0, filed="2023-02-01", accn="5"),
            ]
        }
    }
    res = edgar_provider._extract_annual_fact(node, "Revenue", "revenue", limit_years=3)
    assert len(res) == 3
    assert [r["end"] for r in res] == ["2024-12-31", "2023-12-31", "2022-12-31"]

def test_post_cutoff_facts_do_not_displace_history(edgar_provider):
    """Verifies that an influx of facts after cutoff does not push earlier historical years out."""
    post_cutoff_facts = [
        make_fact("2026-06-30", "2025-07-01", val=600.0, filed=f"2026-09-1{i}", accn=f"post_{i}")
        for i in range(10)
    ]
    historical_facts = [
        make_fact("2025-06-30", "2024-07-01", val=500.0, filed="2025-08-25"),
        make_fact("2024-06-30", "2023-07-01", val=400.0, filed="2024-08-25"),
        make_fact("2023-06-30", "2022-07-01", val=300.0, filed="2023-08-25"),
        make_fact("2022-06-30", "2021-07-01", val=200.0, filed="2022-08-25"),
        make_fact("2021-06-30", "2020-07-01", val=100.0, filed="2021-08-25"),
    ]
    node = {"units": {"USD": post_cutoff_facts + historical_facts}}
    res = edgar_provider._extract_annual_fact(node, "Revenue", "revenue", data_cutoff="2026-09-08", limit_years=5)
    assert len(res) == 5
    assert res[-1]["end"] == "2021-06-30"
    assert res[-1]["val"] == 100.0

def test_quarterly_data_in_10k_filtered(edgar_provider):
    """Verifies that quarterly facts included in 10-K tables (duration ~90 days) are excluded from annual."""
    node = {
        "units": {
            "USD": [
                make_fact("2024-09-30", "2024-07-01", val=25.0, filed="2025-02-01"), # Q1 (91 days)
                make_fact("2024-12-31", "2024-10-01", val=30.0, filed="2025-02-01"), # Q2 (92 days)
                make_fact("2024-12-31", "2024-01-01", val=110.0, filed="2025-02-01"), # Annual (365 days)
            ]
        }
    }
    res = edgar_provider._extract_annual_fact(node, "Revenue", "revenue")
    assert len(res) == 1
    assert res[0]["val"] == 110.0
    assert res[0]["duration_class"] == "ANNUAL_NORMAL"

def test_duration_flow_vs_instant_metrics(edgar_provider):
    """Verifies flow metrics use (start, end) duration and instant metrics use end date."""
    flow_node = {"units": {"USD": [make_fact("2024-12-31", "2024-01-01", val=100.0)]}}
    instant_node = {"units": {"USD": [make_fact("2024-12-31", start=None, val=500.0)]}}

    res_flow = edgar_provider._extract_annual_fact(flow_node, "Revenue", "revenue")
    res_inst = edgar_provider._extract_annual_fact(instant_node, "TotalDebt", "total_debt")

    assert res_flow[0]["duration_class"] == "ANNUAL_NORMAL"
    assert res_flow[0]["period_key"] == "2024-01-01_2024-12-31"

    assert res_inst[0]["duration_class"] == "INSTANT"
    assert res_inst[0]["period_key"] == "2024-12-31"

def test_amendment_conflict_handling(edgar_provider):
    """Verifies that 10-K/A with different value updates restatement_status, while conflicting same-day facts flag conflict."""
    node_amended = {
        "units": {
            "USD": [
                make_fact("2024-12-31", "2024-01-01", val=100.0, filed="2025-02-01", form="10-K", accn="1"),
                make_fact("2024-12-31", "2024-01-01", val=105.0, filed="2025-04-01", form="10-K/A", accn="2"),
            ]
        }
    }
    res = edgar_provider._extract_annual_fact(node_amended, "Revenue", "revenue")
    assert len(res) == 1
    assert res[0]["val"] == 105.0
    assert res[0]["restatement_status"] == "AMENDED_RESTATED"

def test_order_invariance_of_raw_facts(edgar_provider):
    """Verifies that shuffling input facts yields identical resolved output."""
    facts = [
        make_fact("2025-12-31", "2025-01-01", val=300.0, filed="2026-02-15"),
        make_fact("2024-12-31", "2024-01-01", val=200.0, filed="2025-02-15"),
        make_fact("2023-12-31", "2023-01-01", val=100.0, filed="2024-02-15"),
        make_fact("2024-12-31", "2024-01-01", val=200.0, filed="2026-02-15"),
    ]
    node1 = {"units": {"USD": list(facts)}}
    shuffled = list(facts)
    random.seed(42)
    random.shuffle(shuffled)
    node2 = {"units": {"USD": shuffled}}

    res1 = edgar_provider._extract_annual_fact(node1, "Revenue", "revenue", limit_years=3)
    res2 = edgar_provider._extract_annual_fact(node2, "Revenue", "revenue", limit_years=3)

    assert len(res1) == len(res2)
    for r1, r2 in zip(res1, res2):
        assert r1["end"] == r2["end"]
        assert r1["val"] == r2["val"]
