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
    # a partial revenue line (x0.7): the figure must be reviewed
    bad = dict(good, revenue=16_600e6)
    r = contrast.check(_company(bad, 6_143e6, monkeypatch), st)
    assert r["status"] == "MISMATCH" and r["mismatches"] == ["revenue"]
    # debt 2 % above the balance sheet lines: a definition difference, reported as CLOSE
    r = contrast.check(_company(good, 6_270e6, monkeypatch), st)
    assert r["figures"]["financial_debt"]["status"] == "CLOSE" and r["status"] == "MATCH"
    assert contrast.check(_company(good, 0, monkeypatch), None)["status"] == "NOT_CHECKED"
