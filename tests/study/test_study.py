"""Behaviour of the historical study: statistics, labels, point-in-time size and the loss-inclusive ROIC."""
import numpy as np
import pandas as pd
import pytest

from src.financials.catalog import Company
from src.financials.facts import extract
from src.study import stats as S
from src.study.analysis import label
from src.study.panel import float_at, size_threshold
from tests.financials.test_extraction_and_catalog import Facts


def test_auc_perfect_inverse_and_ties():
    assert S.auc([1, 2, 3, 4], [False, False, True, True]) == 1.0
    assert S.auc([4, 3, 2, 1], [False, False, True, True]) == 0.0
    assert S.auc([1, 1, 1, 1], [False, True, False, True]) == 0.5
    assert S.auc([1, np.nan, 3], [False, True, True]) == 1.0          # NaN left out


def test_stratified_auc_ignores_level_differences_between_strata():
    # Inside each stratum the variable separates perfectly; pooled, the levels would mix the strata.
    score = [10, 11, 1, 2]
    lab = [False, True, False, True]
    assert S.auc(score, lab) == 0.75
    assert S.stratified_auc(score, lab, ["a", "a", "b", "b"]) == 1.0


def test_spearman_and_percentiles():
    assert S.spearman(list(range(20)), [x * x for x in range(20)]) == pytest.approx(1.0)
    p = S.percentile_within([5, 1, 3, 100, 200], ["x", "x", "x", "y", "y"])
    assert list(p) == [1.0, 0.0, 0.5, 0.0, 1.0]


def test_logistic_recovers_the_sign():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(400, 2))
    y = (x[:, 0] - 0.5 * x[:, 1] + rng.normal(scale=0.5, size=400) > 0).astype(float)
    w = S.logistic_fit(x, y, l2=1.0)
    assert w[1] > 0 > w[2]
    assert S.auc(S.logistic_predict(w, x), y.astype(bool)) > 0.9


def test_labels_are_unknown_when_the_outcome_cannot_decide():
    df = pd.DataFrame({
        "h5_alive": [True, True, True, False, True],
        "h5_rev_cagr": [0.15, 0.15, 0.05, 0.20, 0.15],
        "h5_roic_end": [0.20, 0.08, np.nan, 0.30, np.nan],
        "h5_roic_change": [0.01, -0.05, np.nan, 0.05, np.nan],
    })
    spec = {"rev_cagr_min": 0.10, "roic_end_min": 0.12, "roic_change_min": -0.02}
    y = label(df, 5, spec)
    assert y[0] is True and y[1] is False
    assert y[2] is False                     # growth alone already fails: known even without ROIC
    assert pd.isna(y[3])                     # gone before the horizon
    assert pd.isna(y[4])                     # grew, but ROIC unknown
    fade = label(df, 5, {"rev_cagr_below": 0.03, "roic_end_below": 0.05})
    assert fade[0] is False and pd.isna(fade[4])


def test_public_float_is_point_in_time():
    floats = [("2014-06-30", "2015-02-20", 5e9), ("2015-06-30", "2016-02-20", 9e9)]
    assert float_at(floats, "2015-06-30", 550) == ("2014-06-30", 5e9)      # the 2016 cover is not filed yet
    assert float_at(floats, "2016-06-30", 550) == ("2015-06-30", 9e9)
    assert float_at(floats, "2018-06-30", 550) is None                    # too old


def test_size_threshold_follows_the_market_level():
    spy = pd.Series([100.0, 400.0], index=pd.to_datetime(["2012-06-29", "2026-11-20"]))
    pop = {"min_market_cap_usd": 4e9, "reference_date": "2026-11-20"}
    assert size_threshold(spy, "2012-06-30", pop) == pytest.approx(1e9)


def _annual(f, tag, vals, start_year=2021, form="10-K"):
    for i, v in enumerate(vals):
        y = start_year + i
        f.add(tag, v, f"{y}-12-31", f"{y}-01-01", form=form, filed=f"{y + 1}-02-20")


def _instant(f, tag, vals, start_year=2021):
    for i, v in enumerate(vals):
        y = start_year + i
        f.add(tag, v, f"{y}-12-31", form="10-K", filed=f"{y + 1}-02-20")


def _company(f, cutoff="2025-06-30"):
    return Company(extract(f.root, cutoff, "0000000001"), {}, "TST", cutoff)


def _growing_from_losses():
    f = Facts()
    _annual(f, "Revenues", [100.0, 150.0, 220.0, 300.0])
    _annual(f, "OperatingIncomeLoss", [-20.0, -5.0, 10.0, 40.0])
    _annual(f, "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", [-20.0, -5.0, 10.0, 40.0])
    _instant(f, "Assets", [200.0, 220.0, 240.0, 260.0])
    _instant(f, "LiabilitiesCurrent", [20.0, 20.0, 20.0, 20.0])
    return f


def test_roic_with_losses_gives_a_rising_trend_from_losses():
    c = _company(_growing_from_losses())
    s = [v for _, _, v in c.get("roic_with_losses_annual").value]
    assert s[-1] is None                                   # the first year has no previous capital
    vals = [v for v in s if v is not None]
    assert vals[-1] < 0 < vals[0]                          # from losses (oldest) to profit (latest)
    assert vals == sorted(vals, reverse=True)
    assert c.get("nopat_with_losses_annual").value[-1][2] == pytest.approx(-20.0 * 0.79)


def test_leverage_with_losses_and_acquisitions():
    f = _growing_from_losses()
    _annual(f, "PaymentsToAcquireBusinessesNetOfCashAcquired", [0.0, 30.0, 0.0, 15.0])
    c = _company(f)
    assert c.value("acquisitions_to_revenue_3y") == pytest.approx(45.0 / 300.0)
    _instant(f, "LongTermDebtNoncurrent", [60.0, 70.0, 80.0, 80.0])
    _instant(f, "CashAndCashEquivalentsAtCarryingValue", [0.0, 0.0, 0.0, 0.0])
    assert _company(f).value("net_debt_to_operating_income_or_loss") == pytest.approx(80.0 / 40.0)   # profitable: the ratio
    g = Facts()
    _annual(g, "Revenues", [100.0, 120.0])
    _annual(g, "OperatingIncomeLoss", [-10.0, -5.0])
    _instant(g, "Assets", [200.0, 210.0])
    _instant(g, "LongTermDebtNoncurrent", [80.0, 90.0])
    assert _company(g).value("net_debt_to_operating_income_or_loss") == 10.0       # debt and losses: the worst
    h = Facts()
    _annual(h, "Revenues", [100.0, 120.0])
    _annual(h, "OperatingIncomeLoss", [-10.0, -5.0])
    _instant(h, "Assets", [200.0, 210.0])
    _instant(h, "CashAndCashEquivalentsAtCarryingValue", [50.0, 60.0])
    assert _company(h).value("net_debt_to_operating_income_or_loss") == -1.0       # losses but net cash


def test_growth_volatility_aggregate():
    from src.scoring.aggregate import change_std

    steady = [(2025, "2025-12-31", 121.0), (2024, "2024-12-31", 110.0), (2023, "2023-12-31", 100.0), (2022, "2022-12-31", 100.0 / 1.1)]
    assert change_std(steady, {})[0] == pytest.approx(0.0, abs=1e-9)
    bumpy = [(2025, "", 150.0), (2024, "", 100.0), (2023, "", 110.0), (2022, "", 100.0)]
    assert change_std(bumpy, {})[0] > 0.2
    assert change_std(bumpy[:3], {})[0] is None            # fewer than 3 changes


def test_implied_return_rises_with_growth_and_falls_with_price():
    from src.scoring.valuation import implied_return

    base = implied_return(5.0, 100.0, 0.0, 0.025, 10, 0.25)
    assert 0.06 < base < 0.08
    assert implied_return(5.0, 100.0, 0.15, 0.025, 10, 0.25) > base
    assert implied_return(5.0, 200.0, 0.0, 0.025, 10, 0.25) < base
    assert implied_return(5.0, 100.0, 0.60, 0.025, 10, 0.25) == implied_return(5.0, 100.0, 0.25, 0.025, 10, 0.25)
    assert implied_return(-1.0, 100.0, 0.1, 0.025, 10, 0.25) is None


def test_traded_price_undoes_later_splits_and_total_return_uses_adjusted_close():
    from src.study.prices import Prices, total_return, traded_price

    long = pd.DataFrame({"date": pd.to_datetime(["2020-06-30", "2021-06-30", "2021-07-20", "2022-06-30"]),
                         "ticker": "X", "close": [25.0, 50.0, 52.0, 60.0], "adj": [24.0, 48.0, 50.0, 60.0],
                         "split": [0.0, 0.0, 4.0, 0.0]})
    px = Prices(long)
    assert traded_price(px, "X", "2021-06-30") == ("2021-06-30", 200.0)          # before the 4:1 split
    assert traded_price(px, "X", "2022-06-30") == ("2022-06-30", 60.0)
    assert traded_price(px, "X", "2023-06-30") is None                           # no recent close
    assert total_return(px, "X", "2020-06-30", "2022-06-30") == pytest.approx(1.5)
