"""Recency weighting (policy recency_weighting) and the policy <-> engine contract.

The synthetic cases start from a real company of the golden sample (Microsoft, 2026-10-08)
and make one year bad on purpose: revenue -15 %, an operating loss of 5 % of revenue and
half the operating cash flow. A bad year that is about to leave the window must move the
score much less than the same bad year when it is the latest one.
"""
import json
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from src.scoring.contracts.fast_scoring import FastScoringEntityInput
from src.scoring.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.scoring.fast_scoring_engine_v2 import FastScoringEngineV2
from src.scoring.policy import load_policy
from src.scoring import recency
from src.screening.fast_metrics import calculate_fast_metrics

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "scoring" / "fast_input_sample.parquet"
MSFT = "0000789019"


def test_period_weights_renormalize_with_shorter_history():
    base = load_policy().recency_weighting["period_weights"]
    assert recency.chronological_weights(base, 5) == pytest.approx([0.08, 0.12, 0.20, 0.25, 0.35])
    # Four years: w_i / sum(w_1..w_4), oldest first.
    assert recency.chronological_weights(base, 4) == pytest.approx([0.1304, 0.2174, 0.2717, 0.3804], abs=1e-4)
    # A missing year is dropped and the other weights renormalized.
    assert recency.weighted_mean([None, 1.0, 1.0, 1.0, 0.0]) == pytest.approx(1 - 0.35 / 0.92)


def test_transition_share_weighs_recent_years_more():
    # Growth in every year except the latest one (weight 0.40).
    assert recency.weighted_share([True, True, True, True, False]) == pytest.approx(0.60)
    # Same count of growth years, but the bad one is the oldest transition with weight (0.10).
    assert recency.weighted_share([True, False, True, True, True]) == pytest.approx(0.90)


def test_blended_cagr_mixes_three_four_and_five_year_spans():
    dates = [f"{y}-12-31" for y in range(2019, 2025)]
    values = [100.0, 110.0, 121.0, 133.1, 146.41, 161.051]  # constant 10 % growth
    value, spans = recency.blended_cagr(values, dates)
    assert set(spans) == {"3Y", "4Y", "5Y"}
    assert value == pytest.approx(0.10, abs=2e-3)


def test_old_drawdown_counts_less():
    assert recency.drawdown_decay(0) == 1.0
    assert recency.drawdown_decay(4) == pytest.approx(0.6)
    assert recency.drawdown_decay(9) == load_policy().recency_weighting["drawdown_min_factor"]


def _msft():
    row = pq.read_table(FIXTURE).to_pandas().set_index("cik").loc[MSFT]
    return json.loads(row["financial_series_json"]), json.loads(row["fast_metric_pack_json"])


def _score(series_json, base_pack):
    series = HistoricalFinancialSeriesInput(**series_json)
    pack = calculate_fast_metrics("MSFT", MSFT, "Microsoft", series).model_dump(mode="json")
    pack["accounting_integrity_evidence"] = base_pack.get("accounting_integrity_evidence")
    entity = FastScoringEntityInput(
        ticker="MSFT", cik=MSFT, legal_name="Microsoft", strategy_classification="MID_LARGE_CAP_V1",
        financial_series=series, fast_metric_pack=pack, accounting_integrity_evidence=pack["accounting_integrity_evidence"],
    )
    return FastScoringEngineV2(load_policy()).evaluate_company_score_v2(entity).company_score_v2_raw_observed


def _with_bad_year(series_json, position):
    data = json.loads(json.dumps(series_json))
    periods = sorted(data["annual_periods"], key=lambda p: p["fiscal_year"])
    m = periods[position]["metrics"]
    rev = m["revenue"]["value"] * 0.85
    m["revenue"]["value"] = rev
    m["operating_income"]["value"] = -0.05 * rev
    if m.get("gross_profit") and m["gross_profit"].get("value") is not None:
        m["gross_profit"]["value"] *= 0.80
    for k in ("operating_cash_flow", "cfo"):
        if m.get(k) and m[k].get("value") is not None:
            m[k]["value"] *= 0.5
    data["annual_periods"] = periods
    return data


def test_bad_old_year_moves_the_score_much_less_than_a_bad_recent_year():
    series, pack = _msft()
    clean = _score(series, pack)
    old_bad = _score(_with_bad_year(series, 0), pack)
    recent_bad = _score(_with_bad_year(series, -1), pack)
    # The oldest year is the one that leaves the window at the next annual report: its exit
    # moves the score by clean - old_bad.
    assert abs(clean - old_bad) < 3.0
    assert clean - recent_bad > 3 * abs(clean - old_bad)


def test_every_weighted_component_is_computed_and_nothing_else():
    series, pack = _msft()
    entity = FastScoringEntityInput(
        ticker="MSFT", cik=MSFT, legal_name="Microsoft", strategy_classification="MID_LARGE_CAP_V1",
        financial_series=HistoricalFinancialSeriesInput(**series), fast_metric_pack=pack,
        accounting_integrity_evidence=pack.get("accounting_integrity_evidence"),
    )
    policy = load_policy()
    result = FastScoringEngineV2(policy).evaluate_company_score_v2(entity)
    dims = policy.dimension_weight_sets[policy.primary_weight_set]
    for dim_id, comps in policy.dimension_metric_weights.items():
        out = result.dimensions[dim_id].metrics
        assert set(out) == set(comps), dim_id
        assert sum(comps.values()) == pytest.approx(1.0)
        for comp_id, w in comps.items():
            assert out[comp_id].overall_weight == pytest.approx(dims[dim_id] * w)
            # Microsoft has every input: each weighted component is actually scored.
            assert out[comp_id].component_score is not None, comp_id
    assert sum(dims.values()) == pytest.approx(1.0)
