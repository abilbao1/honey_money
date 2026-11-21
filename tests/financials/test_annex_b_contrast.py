"""Contrast with the 10-K (annex B of docs/audits/fase0_7.md), debt included.

The fixture holds the real companyfacts facts of each company's latest 10-K (only the tags of the
concepts checked). Expected values are the lines of the 10-K statements (balance sheet, income
statement, cash flow statement), in millions of USD. Debt is financial debt without finance leases;
finance leases are checked apart (D1f adds them to net debt).
"""
import json
from pathlib import Path

import pytest

from src.financials.catalog import Company
from src.financials.facts import extract
from src.financials.metrics import annual_value

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "financials" / "annex_b_companyfacts.json"

# cik: (company, fiscal year end, debt, finance leases, revenue, operating income, net income,
#       operating cash flow, capex, cash, total assets)
EXPECTED = {
    "0000320193": ("AAPL", "2026-09-26", 80111.0, 1456.0, 478834.0, 158063.0, 132175.0, 145097.0, 9041.0, 36305.0, 404548.0),
    "0000789019": ("MSFT", "2026-06-30", 40294.0, 66594.0, 331839.0, 155237.0, 133749.0, 182935.0, 115948.0, 20935.0, 758376.0),
    "0001045810": ("NVDA", "2026-01-25", 8468.0, None, 215938.0, 130387.0, 120067.0, 102718.0, 6042.0, 10605.0, 206803.0),
    "0000318154": ("AMGN", "2025-12-31", 54604.0, None, 36751.0, 9080.0, 7711.0, 9958.0, 1858.0, 9129.0, 90586.0),
    "0001262039": ("FTNT", "2025-12-31", 996.3, None, 6799.6, 2084.7, 1853.4, 2590.6, 364.8, 2495.3, 10389.2),
    # KLAC has no operating income line: derived (D1b) and reconciled with its income before taxes
    "0000319201": ("KLAC", "2026-06-30", 5887.4, None, 13579.5, 5660.8, 4830.8, 4143.1, 375.9, 1649.8, 17951.5),
    "0001373715": ("NOW", "2025-12-31", 1491.0, None, 13278.0, 1824.0, 1748.0, 5444.0, 868.0, 3726.0, 26038.0),
    "0001093557": ("DXCM", "2025-12-31", 1240.9, 60.5, 4662.0, 911.8, 836.3, 1440.7, 363.5, 917.7, 6339.9),
    # HUBS's convertible notes (458.2) are not in companyfacts: a limitation of the source
    "0001404655": ("HUBS", "2025-12-31", None, None, 3131.3, 7.4, 45.9, 760.7, 53.2, 882.2, 3854.2),
    "0001535527": ("CRWD", "2026-01-31", 745.5, None, 4812.0, -293.3, -162.5, 1612.3, 302.1, 5230.1, 11086.7),
    "0001164863": ("NPO", "2025-12-31", 655.3, None, 1143.3, 161.6, 40.5, 201.2, 42.0, 114.7, 2663.0),
    # PCTY: "Total revenues" 1,771.3 (recurring 1,651.4 + interest on funds held for clients)
    "0001591698": ("PCTY", "2026-06-30", 81.2, None, 1771.3, 386.0, 269.7, 533.3, 36.2, 271.9, 4884.4),
    # KMT: lines of credit and notes payable 32.2 + long-term debt 685.3 (that line includes leases)
    "0000055242": ("KMT", "2026-06-30", 717.5, None, 2356.7, 472.5, 342.4, -4.0, 76.9, 95.8, 3166.8),
    # DIOD: lines of credit 30.3 + current portion 1.4 + long-term debt 24.2
    "0000029002": ("DIOD", "2025-12-31", 55.9, 0.1, 1482.1, 35.5, 66.1, 215.5, 78.4, 367.2, 2448.1),
}
LINES = ("revenue", "operating_income", "net_income", "operating_cash_flow", "capex", "cash_and_equivalents", "total_assets")


@pytest.fixture(scope="module")
def companies():
    data = json.loads(FIXTURE.read_text())
    return {cik: Company(extract(d, "2026-11-21", cik), {}, EXPECTED[cik][0], "2026-11-21") for cik, d in data.items()}


def _m(x):
    return None if x is None else round(x / 1e6, 1)


@pytest.mark.parametrize("cik", sorted(EXPECTED))
def test_debt_matches_the_10k_balance_sheet(companies, cik):
    ticker, end, debt, leases = EXPECTED[cik][:4]
    c = companies[cik]
    assert c.fiscal_years(1)[0][2] == end, ticker
    d = c.annual_debt(end)
    assert _m(d.excluding_leases) == debt, ticker
    assert _m(d.finance_leases) == leases, ticker
    if debt is None and leases is None:
        assert d.total is None, ticker
    else:  # debt + finance leases (D1f), rounding of the two lines
        assert abs(_m(d.total) - ((debt or 0) + (leases or 0))) < 0.15, ticker


@pytest.mark.parametrize("cik", sorted(EXPECTED))
def test_lines_match_the_10k_statements(companies, cik):
    ticker, end = EXPECTED[cik][:2]
    got = tuple(_m(annual_value(companies[cik], k, end)) for k in LINES)
    assert got == EXPECTED[cik][4:], ticker
