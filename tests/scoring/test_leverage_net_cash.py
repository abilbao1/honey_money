"""A company that never reported debt nor interest in its series, and has cash, counts as net cash
(policy never_reported_debt_is_net_cash). Starts from Microsoft in the golden sample."""
import json
from pathlib import Path

import pyarrow.parquet as pq

from src.scoring.contracts.fast_scoring import FastScoringEntityInput
from src.scoring.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.scoring.fast_scoring_engine_v2 import FastScoringEngineV2
from src.scoring.policy import load_policy
from src.screening.fast_metrics import calculate_fast_metrics

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "scoring" / "fast_input_sample.parquet"
MSFT = "0000789019"
DEBT_KEYS = ("total_debt", "long_term_debt", "short_term_debt", "interest_expense")


def _leverage(series_json):
    series = HistoricalFinancialSeriesInput(**series_json)
    pack = calculate_fast_metrics("MSFT", MSFT, "Microsoft", series).model_dump(mode="json")
    entity = FastScoringEntityInput(
        ticker="MSFT", cik=MSFT, legal_name="Microsoft", strategy_classification="MID_LARGE_CAP_V1",
        financial_series=series, fast_metric_pack=pack, accounting_integrity_evidence=None,
    )
    result = FastScoringEngineV2(load_policy()).evaluate_company_score_v2(entity)
    return result.dimensions["FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY"].metrics["leverage_and_interest_capacity"]


def _without_debt(keep_debt_in_oldest=False):
    row = pq.read_table(FIXTURE).to_pandas().set_index("cik").loc[MSFT]
    data = json.loads(row["financial_series_json"])
    periods = sorted(data["annual_periods"], key=lambda p: p["fiscal_year"])
    for i, p in enumerate(periods):
        if keep_debt_in_oldest and i == 0:
            p["metrics"]["long_term_debt"] = {**p["metrics"]["revenue"], "value": 1.0e9}
            continue
        for k in DEBT_KEYS:
            p["metrics"].pop(k, None)
    data["annual_periods"] = periods
    return data, periods[-1]["metrics"]


def test_never_reported_debt_with_cash_counts_as_net_cash():
    data, latest = _without_debt()
    lev = _leverage(data)
    cash, oi = latest["cash_and_equivalents"]["value"], latest["operating_income"]["value"]
    assert lev.component_score is not None
    assert lev.input_value["net_debt"] == -cash
    assert lev.input_value["net_debt_to_operating_income"] == -cash / oi
    assert any(w.startswith("NO_DEBT_REPORTED_IN_SERIES") for w in lev.warnings)


def test_debt_reported_in_any_year_is_not_net_cash():
    data, _ = _without_debt(keep_debt_in_oldest=True)
    lev = _leverage(data)
    assert lev.component_score is None
    assert not any(w.startswith("NO_DEBT_REPORTED_IN_SERIES") for w in lev.warnings)
