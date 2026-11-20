# -*- coding: utf-8 -*-
"""INC-04: a missing SBC TTM must not be serialized as a reported zero.

Validates in enrich_candidate:
1. SBC concept absent from the SEC payload -> sbc_as_pct_revenue is None (not 0.0).
2. SBC reported with four discrete quarters -> ratio against TTM revenue.
3. SBC explicitly reported as zero in all four quarters -> 0.0 (a genuine zero is preserved).
4. SBC present but fewer than four quarters -> None (insufficient history is not zero).
5. The ENRICHED_CANDIDATE_SCHEMA column stays float64 and round-trips None as null.
"""

from tests.conftest import METRIC_GATES
import pyarrow as pa

from src.screening.candidate_loader import ENRICHED_CANDIDATE_SCHEMA
from src.screening.enrichment import enrich_candidate
from src.screening.metrics import calculate_edgar_metrics
from src.screening.models import Candidate, ScreeningResult


def _quarters(values, concept_unit="USD"):
    ends = [
        ("2025-10-01", "2025-12-31", "2026-02-15", "10-K"),
        ("2025-07-01", "2025-09-30", "2025-10-15", "10-Q"),
        ("2025-04-01", "2025-06-30", "2025-07-15", "10-Q"),
        ("2025-01-01", "2025-03-31", "2025-04-15", "10-Q"),
    ]
    return [
        {"start": s, "end": e, "val": v, "unit": concept_unit, "filed": f, "form": form}
        for (s, e, f, form), v in zip(ends, values)
    ]


def _sec_data(sbc_quarters=None):
    quarterly = {
        "revenue": _quarters([250.0, 240.0, 230.0, 220.0]),
        "operating_income": _quarters([50.0, 48.0, 46.0, 44.0]),
    }
    if sbc_quarters is not None:
        quarterly["stock_based_compensation"] = sbc_quarters
    annual = {
        "revenue": [{"start": "2025-01-01", "end": "2025-12-31", "val": 940.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"}],
        "operating_income": [{"start": "2025-01-01", "end": "2025-12-31", "val": 184.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"}],
    }
    return {"quarterly": quarterly, "annual": annual}


def _enrich(sec_data):
    cand = Candidate(ticker="TST", company_name="Test Corp", cik="0000000001", market_cap=1_000_000_000.0)
    m = calculate_edgar_metrics("TST", sec_data, {"price": 100.0, "price_effective_at": "2026-02-15T00:00:00Z"}, gates=METRIC_GATES)
    res = ScreeningResult(candidate=cand, metrics=m, passed_fundamental_filter=True)
    return enrich_candidate(
        res,
        sec_data=sec_data,
        yf_data={},
        macro_data={},
        sub_data={"sic": "7372", "primary_exchange": "NASDAQ", "sic_description": "Services"},
        strategy_id="mid_large",
        strategy_version="1.0.0",
        data_cutoff="2026-09-01T00:00:00Z",
    )


def test_sbc_absent_is_none_not_zero():
    enriched = _enrich(_sec_data(sbc_quarters=None))
    assert enriched.revenue_ttm == 940.0
    assert enriched.sbc_as_pct_revenue is None


def test_sbc_reported_four_quarters_yields_ratio():
    enriched = _enrich(_sec_data(_quarters([10.0, 9.0, 8.0, 7.0])))
    assert enriched.sbc_as_pct_revenue == 34.0 / 940.0


def test_sbc_explicit_reported_zero_is_preserved():
    enriched = _enrich(_sec_data(_quarters([0.0, 0.0, 0.0, 0.0])))
    assert enriched.sbc_as_pct_revenue == 0.0


def test_sbc_insufficient_quarters_is_none_not_zero():
    enriched = _enrich(_sec_data(_quarters([10.0, 9.0, 8.0, 7.0])[:2]))
    assert enriched.sbc_as_pct_revenue is None


def test_schema_column_is_float64_and_round_trips_null():
    field = ENRICHED_CANDIDATE_SCHEMA.field("sbc_as_pct_revenue")
    assert field.type == pa.float64()
    arr = pa.array([None, 0.0, 0.04], type=field.type)
    assert arr.null_count == 1
    assert arr.to_pylist() == [None, 0.0, 0.04]
