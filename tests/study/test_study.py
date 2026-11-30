"""Behaviour of the historical study: statistics, labels, point-in-time size and the loss-inclusive ROIC."""
import numpy as np
import pandas as pd
import pytest

from src.financials.catalog import Company
from src.financials.facts import extract
from src.study import stats as S
from src.study.analysis import label
from src.study.panel import float_at, size_threshold
from src.study.variables import roic_with_losses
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


def test_roic_with_losses_gives_a_rising_trend_from_losses():
    f = Facts()
    _annual(f, "Revenues", [100.0, 150.0, 220.0, 300.0])
    _annual(f, "OperatingIncomeLoss", [-20.0, -5.0, 10.0, 40.0])
    _annual(f, "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", [-20.0, -5.0, 10.0, 40.0])
    _instant(f, "Assets", [200.0, 220.0, 240.0, 260.0])
    _instant(f, "LiabilitiesCurrent", [20.0, 20.0, 20.0, 20.0])
    c = Company(extract(f.root, "2025-06-30", "0000000001"), {}, "TST", "2025-06-30")
    s = [v for _, _, v in roic_with_losses(c)]
    assert s[0] is not None and s[-1] is None             # the first year has no previous capital
    vals = [v for v in s if v is not None]
    assert vals[-1] < 0 < vals[0]                          # from losses (oldest) to profit (latest)
    assert vals == sorted(vals, reverse=True)
