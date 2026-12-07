"""Contrast with the 10-K: parsing of the statements and matching of the key figures."""
from src.fetch.sec_statements import parse_statement
from src.scoring import contrast

PAGE = """<table><tr><th>Consolidated Balance Sheets - USD ($) $ in Millions</th><th>Nov. 28, 2025</th></tr>
<tr><td>Cash and cash equivalents</td><td>$ 5,431</td></tr>
<tr><td>Total assets</td><td>29,496</td></tr>
<tr><td>Short-term debt</td><td>1,499</td></tr>
<tr><td>Long-term debt</td><td>4,644</td></tr>
<tr><td>Operating lease liabilities</td><td>(300)</td></tr></table>"""
INCOME = """<table><tr><th>Statements of Income - USD ($) shares in Millions, $ in Millions</th></tr>
<tr><td>Revenue</td><td>$ 23,769</td><td>$ 21,505</td></tr>
<tr><td>Operating income</td><td>8,706</td><td>6,741</td></tr>
<tr><td>Net income</td><td>$ 7,130</td><td>$ 5,560</td></tr>
<tr><td>Shares used to compute diluted net income per share</td><td>429</td><td>450</td></tr></table>"""
CASH = """<table><tr><th>Statements of Cash Flows - USD ($) $ in Millions</th></tr>
<tr><td>Net cash provided by operating activities</td><td>10,031</td></tr>
<tr><td>Purchases of property and equipment</td><td>(179)</td></tr></table>"""


class Debt:
    def __init__(self, total):
        self.total = total


class C:
    def __init__(self, values, debt):
        self.v, self.debt = values, debt

    def fiscal_years(self, n=None):
        return [(2025, "2024-12-01", "2025-11-28")]

    def annual(self, concept, end):
        return None

    def annual_debt(self, end):
        return Debt(self.debt)


def _company(values, debt, monkeypatch):
    import src.financials.metrics as m
    monkeypatch.setattr(m, "annual_value", lambda c, concept, end: c.v.get(concept))
    return C(values, debt)


def test_statement_parsing_reads_scale_and_first_period():
    s = parse_statement(PAGE)
    assert s["scale"] == 1e6 and dict((l, v) for l, v in s["rows"])["Operating lease liabilities"] == -300
    i = parse_statement(INCOME)
    assert i["share_scale"] == 1e6 and i["rows"][0] == ["Revenue", 23769.0]


def test_figures_match_close_and_mismatch(monkeypatch):
    st = {"accession": "A", "statements": [parse_statement(PAGE), parse_statement(INCOME)]}
    good = {"revenue": 23_769e6, "operating_income": 8_706.3e6, "net_income": 7_130e6, "cash_and_equivalents": 5_431e6,
            "total_assets": 29_496e6, "shares_diluted_weighted_avg": 429.2e6}
    r = contrast.check(_company(good, 6_143e6, monkeypatch), st)          # debt = 1,499 + 4,644 (sum of lines)
    assert r["status"] == "MATCH", r
    assert r["figures"]["financial_debt"]["line"].startswith("sum of")
    assert r["figures"]["capex"]["status"] == "NOT_IN_CATALOG"
    # a partial revenue line (x0.7): a blocking figure, the company does not go to DEEP until it is reviewed
    bad = dict(good, revenue=16_600e6)
    r = contrast.check(_company(bad, 6_143e6, monkeypatch), st)
    assert r["status"] == "BLOCKED" and r["mismatches"] == ["revenue"] == r["blocking"]
    # net income 10 % off: not a blocking figure, it goes with a warning
    r = contrast.check(_company(dict(good, net_income=7_850e6), 6_143e6, monkeypatch), st)
    assert r["status"] == "MISMATCH" and r["blocking"] == []
    # debt 2 % above the balance sheet lines: a definition difference, reported as CLOSE
    r = contrast.check(_company(good, 6_270e6, monkeypatch), st)
    assert r["figures"]["financial_debt"]["status"] == "CLOSE" and r["status"] == "MATCH"
    assert contrast.check(_company(good, 0, monkeypatch), None)["status"] == "NOT_CHECKED"


def test_fcf_is_contrasted_and_blocks_beyond_the_close_gap(monkeypatch):
    st = {"accession": "A", "statements": [parse_statement(PAGE), parse_statement(INCOME), parse_statement(CASH)]}
    base = {"revenue": 23_769e6, "operating_income": 8_706e6, "net_income": 7_130e6, "cash_and_equivalents": 5_431e6,
            "total_assets": 29_496e6, "shares_diluted_weighted_avg": 429e6, "operating_cash_flow": 10_031e6, "capex": 179e6}
    r = contrast.check(_company(base, 6_143e6, monkeypatch), st)
    assert r["figures"]["fcf"]["status"] == "MATCH" and r["status"] == "MATCH"
    # capex 3x the statement line (a tag of another scope): FCF 3.6 % off is CLOSE, it passes
    r = contrast.check(_company(dict(base, capex=537e6), 6_143e6, monkeypatch), st)
    assert r["figures"]["fcf"]["status"] == "CLOSE" and r["status"] == "MISMATCH" and r["blocking"] == []
    # capex 5x: FCF more than 5 % off, held back
    r = contrast.check(_company(dict(base, capex=900e6), 6_143e6, monkeypatch), st)
    assert r["figures"]["fcf"]["status"] == "MISMATCH" and r["status"] == "BLOCKED" and r["blocking"] == ["fcf"]


def test_statement_with_quarters_before_the_year_reads_the_annual_column():
    # Collegium (10-K 2025): the statement of operations shows the 8 quarters first and then the 3 years
    page = """<table><tr><th rowspan="2">CONSOLIDATED STATEMENTS OF OPERATIONS - USD ($) $ in Thousands</th>
    <th colspan="2">3 Months Ended</th><th colspan="2">12 Months Ended</th></tr>
    <tr><th>Dec. 31, 2025</th><th>Sep. 30, 2025</th><th>Dec. 31, 2025</th><th>Dec. 31, 2024</th></tr>
    <tr><td>Product revenues, net</td><td>$ 205,449</td><td>$ 209,361</td><td>$ 780,567</td><td>$ 631,449</td></tr>
    <tr><td>Income from operations</td><td>58,000</td><td></td><td>179,636</td><td>150,000</td></tr></table>"""
    s = parse_statement(page)
    assert s["rows"] == [["Product revenues, net", 780567.0], ["Income from operations", 179636.0]]


def test_finance_lease_rou_asset_is_excluded_from_debt_and_post_10k_split_uses_raw_shares(monkeypatch):
    # INCY: balance sheet lists Finance lease right-of-use assets alongside Finance lease liabilities (current + noncurrent)
    bs = """<table><tr><th>CONSOLIDATED BALANCE SHEETS - USD ($) $ in Thousands</th><th>Dec. 31, 2025</th></tr>
    <tr><td>Finance lease right-of-use assets, net</td><td>27,520</td></tr>
    <tr><td>Finance lease liabilities</td><td>4,516</td></tr>
    <tr><td>Finance lease liabilities</td><td>30,199</td></tr></table>"""
    # BKNG: post-10-K 25-for-1 split adjusted annual_value to 815.975M while 10-K prints raw 32.639M
    inc = """<table><tr><th>Consolidated Statements of Operations - USD ($) $ in Millions</th></tr>
    <tr><td>Weighted-average number of diluted common shares outstanding (in shares)</td><td>32,639,000</td></tr></table>"""

    class RawShare:
        raw = 32_639_000.0

    st = {"accession": "A", "statements": [parse_statement(bs), parse_statement(inc)]}
    comp = _company({"shares_diluted_weighted_avg": 815_975_000.0}, 34_715_000.0, monkeypatch)
    monkeypatch.setattr(comp, "annual", lambda concept, end: RawShare() if concept == "shares_diluted_weighted_avg" else None)
    r = contrast.check(comp, st)
    assert r["figures"]["financial_debt"]["status"] == "MATCH"
    assert r["figures"]["shares_diluted_weighted_avg"]["status"] == "MATCH"
    assert r["status"] == "MATCH"


def test_a_loss_never_matches_a_profit_of_the_same_size(monkeypatch):
    """CRWD-like: an operating loss of 293.3 must not match a positive line of the same magnitude; it matches
    the loss line in parentheses or a 'loss' line presented as a positive number."""
    def income(line):
        return {"accession": "A", "statements": [parse_statement(
            "<table><tr><th>Statements of Operations - USD ($) $ in Millions</th></tr>"
            "<tr><td>Total revenue</td><td>4,812.0</td></tr>"
            f"{line}<tr><td>Net loss</td><td>(162.5)</td></tr></table>")]}
    vals = {"revenue": 4_812e6, "operating_income": -293.3e6, "net_income": -162.5e6}
    profit = income("<tr><td>Stock-based compensation expense</td><td>293.3</td></tr>")
    r = contrast.check(_company(vals, None, monkeypatch), profit)
    assert r["figures"]["operating_income"]["status"] == "MISMATCH" and r["status"] == "BLOCKED"
    for line in ("<tr><td>Income (loss) from operations</td><td>(293.3)</td></tr>",
                 "<tr><td>Loss from operations</td><td>293.3</td></tr>"):
        r = contrast.check(_company(vals, None, monkeypatch), income(line))
        assert r["figures"]["operating_income"]["status"] == "MATCH", line
        assert r["figures"]["net_income"]["status"] == "MATCH"


def test_debt_on_the_balance_sheet_that_the_extraction_lacks_is_flagged(monkeypatch):
    """HUBS-like: convertible notes on the balance sheet but no debt in the extraction is not 'no debt'."""
    bs = """<table><tr><th>Consolidated Balance Sheets - USD ($) $ in Thousands</th><th>Dec. 31, 2025</th></tr>
    <tr><td>Total assets</td><td>3,854,200</td></tr>
    <tr><td>Convertible senior notes</td><td>458,200</td></tr></table>"""
    st = {"accession": "A", "statements": [parse_statement(bs)]}
    r = contrast.check(_company({"total_assets": 3_854.2e6}, None, monkeypatch), st)
    assert r["figures"]["financial_debt"]["status"] == "MISMATCH"
    assert r["status"] == "MISMATCH" and r["blocking"] == []       # a warning: debt is not a blocking figure
    no_debt = {"accession": "A", "statements": [parse_statement(bs.replace(
        "<tr><td>Convertible senior notes</td><td>458,200</td></tr>", ""))]}
    assert contrast.check(_company({"total_assets": 3_854.2e6}, None, monkeypatch), no_debt)["figures"]["financial_debt"]["status"] == "NONE_REPORTED"
