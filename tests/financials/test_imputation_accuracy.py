"""Accuracy of every way a missing figure is calculated, measured on real companies that do report the figure.

For each method the reported figure is hidden, calculated and compared. The floors are those measured at the
close of phase 1.5 (2026-11-22, 200 survivors of mid_large): a change of the tags or of the code that makes a
method worse fails here. Needs the local snapshots (marked local_data).
"""
import json
import statistics
from functools import lru_cache
from pathlib import Path

import pytest

pytestmark = pytest.mark.local_data
CUTOFF = "2026-11-22"
COMPANIES = 200


@lru_cache(maxsize=1)
def _companies():
    from src.financials import store
    from src.financials.catalog import Company
    from src.fetch.sec_universe import load_universe

    uni = [u for u in load_universe(CUTOFF) if u.get("sic") and not str(u["sic"]).startswith(("60", "61", "63", "67"))]
    out = []
    for u in uni[:: max(1, len(uni) // 1500)]:
        f = store.load(u["cik"], CUTOFF)
        if f is None or not f.fiscal_years:
            continue
        c = Company(f, {}, u["symbol"], CUTOFF)
        if c.annual("operating_income", f.fiscal_years[0][2]) is not None:
            out.append(c)
        if len(out) >= COMPANIES:
            break
    return out


def _share(errors, limit):
    return sum(e <= limit for e in errors) / len(errors)


@pytest.mark.slow
def test_operating_income_calculated_without_its_line():
    from src.financials.metrics import OPINC_INPUTS, derive_operating_income

    errors = []
    for c in _companies():
        end = c.fiscal_years(1)[0][2]
        v = {k: (c.annual(k, end).val if c.annual(k, end) else None) for k in OPINC_INPUTS}
        pre = c.annual("pretax_income", end)
        v["pretax_excludes_equity_income"] = pre is not None and "EquityMethod" in pre.tag
        calc, _ = derive_operating_income(v)
        rep = c.annual("operating_income", end).val
        if calc is not None and rep:
            errors.append(abs(calc - rep) / abs(rep))
    assert len(errors) >= 100
    assert statistics.median(errors) <= 0.01 and _share(errors, 0.10) >= 0.70


def test_shares_calculated_from_net_income_and_eps():
    errors = []
    for c in _companies():
        end = c.fiscal_years(1)[0][2]
        ni, eps, sh = (c.annual(k, end) for k in ("net_income", "eps_diluted", "shares_diluted_weighted_avg"))
        if ni and eps and sh and eps.val and ni.val:
            errors.append(abs(ni.val / eps.val / sh.val - 1))
    assert len(errors) >= 100 and _share(errors, 0.02) >= 0.85


def test_pretax_income_calculated_as_net_income_plus_tax():
    errors = []
    for c in _companies():
        end = c.fiscal_years(1)[0][2]
        ni, tax, pre = (c.annual(k, end) for k in ("net_income", "income_tax_expense", "pretax_income"))
        if ni and tax and pre and pre.val:
            errors.append(abs((ni.val + tax.val) / pre.val - 1))
    assert len(errors) >= 100 and _share(errors, 0.02) >= 0.70


def test_yoy_growth_from_the_comparative_period_of_the_report():
    from src.financials.metrics import _ytd_growth

    errors = []
    for c in _companies():
        g, y = c.get("revenue_growth_ttm_yoy"), _ytd_growth(c, "revenue")
        if g.ok and y is not None:
            errors.append(abs(y.value - g.value))
    assert len(errors) >= 100 and statistics.median(errors) <= 0.02 and _share(errors, 0.05) >= 0.75
