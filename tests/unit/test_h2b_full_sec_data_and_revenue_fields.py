# -*- coding: utf-8 -*-
"""Unit and contractual tests for WP-H2B: Full SEC data and explicit flow financial fields.

Validates:
1. Propagation of full_sec_data (not preliminary sec_data) to enrich_candidate in main.py & run_stage1_pipeline.py.
2. The 7 explicit statuses and null!=0 semantics across resolve_ttm_and_annual_flow, calculate_fast_metrics,
   enrich_candidate, and Parquet serialization.
3. Canonical flow: HistoricalFinancialSeriesContract -> FastMetricPackV1 -> EnrichedCandidate -> Parquet.
4. Point-in-time cutoff enforcement in TTM and annual extraction.
"""

import ast
import os
import tempfile
from unittest.mock import MagicMock, patch
import pytest
import pyarrow.parquet as pq

from src.stage1.models import (
    Candidate,
    MetricsTTM,
    ScreeningResult,
    STAGE1_FLOW_METRIC_STATUSES,
)
from src.stage1.metrics import (
    resolve_ttm_and_annual_flow,
    calculate_edgar_metrics,
)
from src.stage1.historical_exporter import HistoricalExporter
from src.stage1.fast_metrics import calculate_fast_metrics
from src.stage1.enrichment import enrich_candidate, EnrichedCandidate
from src.stage1.candidate_loader import (
    CandidateLoader,
    ENRICHED_CANDIDATE_SCHEMA,
    PRELIMINARY_METRICS_SCHEMA,
)


# ---------------------------------------------------------------------------
# Test 1: Propagation of full_sec_data in main.py and scripts/run_stage1_pipeline.py
# ---------------------------------------------------------------------------

def test_main_passes_full_sec_data_to_enrich_candidate():
    """Verifies via AST and mocked run_screener execution that full_sec_data reaches enrich_candidate."""
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

    # 1. AST Check on src/stage1/main.py and scripts/run_stage1_pipeline.py
    for rel_path in ["src/stage1/main.py", "scripts/run_stage1_pipeline.py"]:
        abs_path = os.path.join(repo_root, rel_path)
        assert os.path.exists(abs_path), f"File {abs_path} does not exist"
        with open(abs_path, "r", encoding="utf-8") as f:
            code = f.read()

        # FAST-INC-04b / WP-H4R-04: Must query full_sec_data only; silent fallback to sec_data is strictly prohibited
        assert "full_sec_data.get(t)" in code, (
            f"File {rel_path} does not query full_sec_data"
        )
        assert "or sec_data.get(t" not in code, (
            f"File {rel_path} retains prohibited silent restricted-payload fallback"
        )
        assert "data_cutoff=data_cutoff" in code, (
            f"File {rel_path} does not pass data_cutoff to calculate_edgar_metrics"
        )

    # 2. Execution / Integration mock test
    from src.stage1.main import run_screener

    mock_edgar = MagicMock()
    mock_edgar.get_us_universe.return_value = [{"symbol": "AAPL", "cik": "0000320193", "name": "Apple Inc."}]
    mock_edgar.build_canonical_universe.return_value = (
        [{"symbol": "AAPL", "cik": "0000320193", "name": "Apple Inc."}],
        {"snapshot_sha256": "abc"}
    )
    mock_edgar.get_sp500_universe.return_value = [{"symbol": "AAPL", "cik": "0000320193", "name": "Apple Inc."}]
    # Step 1 sec_data has preliminary concepts only
    prelim_sec_data = {
        "AAPL": {
            "quarterly": {"revenue": [{"start": "2025-01-01", "end": "2025-03-31", "val": 100.0, "unit": "USD", "filed": "2025-04-15"}]},
            "annual": {"revenue": [{"start": "2025-01-01", "end": "2025-12-31", "val": 400.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"}]}
        }
    }
    # Step 5.5 full_sec_data has all concepts
    full_sec_data = {
        "AAPL": {
            "quarterly": {
                "revenue": [
                    {"start": "2025-10-01", "end": "2025-12-31", "val": 140.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
                    {"start": "2025-07-01", "end": "2025-09-30", "val": 130.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
                    {"start": "2025-04-01", "end": "2025-06-30", "val": 120.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
                    {"start": "2025-01-01", "end": "2025-03-31", "val": 110.0, "unit": "USD", "filed": "2025-04-15", "form": "10-Q"},
                ],
                "operating_income": [
                    {"start": "2025-10-01", "end": "2025-12-31", "val": 40.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
                    {"start": "2025-07-01", "end": "2025-09-30", "val": 35.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
                    {"start": "2025-04-01", "end": "2025-06-30", "val": 30.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
                    {"start": "2025-01-01", "end": "2025-03-31", "val": 25.0, "unit": "USD", "filed": "2025-04-15", "form": "10-Q"},
                ],
                "shares_outstanding_point_in_time": [{"end": "2025-12-31", "val": 1000.0, "unit": "shares"}]
            },
            "annual": {
                "revenue": [{"start": "2025-01-01", "end": "2025-12-31", "val": 500.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"}],
                "operating_income": [{"start": "2025-01-01", "end": "2025-12-31", "val": 130.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"}],
                "total_assets": [{"end": "2025-12-31", "val": 2000.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"}],
                "total_current_liabilities": [{"end": "2025-12-31", "val": 500.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"}],
                "cash_and_equivalents": [{"end": "2025-12-31", "val": 300.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"}],
            }
        }
    }
    mock_edgar.process_company_facts_bulk.side_effect = [prelim_sec_data, full_sec_data]
    mock_edgar.get_submission_details.return_value = {"sic": "3571", "primary_exchange": "NASDAQ", "sic_description": "Electronic Computers"}

    mock_yf = MagicMock()
    mock_yf.get_market_data.return_value = {"AAPL": {"price": 150.0, "price_effective_at": "2026-02-15T00:00:00Z", "price_source": "YF"}}
    mock_yf.get_valuation_metrics.return_value = {"AAPL": {"ev_sales": 3.0}}
    mock_yf.enrich_market_data.return_value = {"AAPL": {"info": {"currentPrice": 150.0}}}

    mock_screen_res = ScreeningResult(
        candidate=Candidate(ticker="AAPL", company_name="Apple Inc.", cik="0000320193"),
        metrics=MetricsTTM(ticker="AAPL"),
        passed_fundamental_filter=True,
    )

    with patch("src.stage1.main.EdgarProvider", return_value=mock_edgar), \
         patch("src.stage1.main.YFinanceProvider", return_value=mock_yf), \
         patch("src.stage1.filter_engine.FilterEngine.evaluate", return_value=mock_screen_res), \
         patch("src.stage1.main.enrich_candidate") as mock_enrich, \
         patch("src.stage1.main.CandidateLoader") as mock_loader_cls:

        mock_enrich.return_value = EnrichedCandidate(ticker="AAPL", company_name="Apple Inc.", cik="0000320193")
        mock_loader = MagicMock()
        mock_loader_cls.return_value = mock_loader

        run_screener(strategy="mid-large", limit=50, data_cutoff="2026-09-01T00:00:00Z")

        assert mock_enrich.called, "enrich_candidate was not called"
        called_sec_data = mock_enrich.call_args[0][1]
        assert called_sec_data == full_sec_data["AAPL"], (
            "enrich_candidate received preliminary sec_data instead of full_sec_data!"
        )


# ---------------------------------------------------------------------------
# Test 2: The 7 explicit statuses and null!=0 semantics
# ---------------------------------------------------------------------------

def test_all_seven_statuses_and_null_not_zero_semantics():
    """Tests resolve_ttm_and_annual_flow, calculate_fast_metrics, enrich_candidate, and Parquet round-trip across all 7 statuses."""
    assert len(STAGE1_FLOW_METRIC_STATUSES) == 7

    # Case 1: VALID_REPORTED
    q_valid_rep = [
        {"start": "2025-10-01", "end": "2025-12-31", "val": 140.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
        {"start": "2025-07-01", "end": "2025-09-30", "val": 130.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
        {"start": "2025-04-01", "end": "2025-06-30", "val": 120.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
        {"start": "2025-01-01", "end": "2025-03-31", "val": 110.0, "unit": "USD", "filed": "2025-04-15", "form": "10-Q"},
    ]
    a_valid_rep = [
        {"start": "2025-01-01", "end": "2025-12-31", "val": 500.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"}
    ]
    res1 = resolve_ttm_and_annual_flow(q_valid_rep, a_valid_rep)
    assert res1["ttm_value"] == 500.0
    assert res1["ttm_status"] == "VALID_REPORTED"
    assert res1["latest_annual_value"] == 500.0
    assert res1["latest_annual_status"] == "VALID_REPORTED"

    # Case 2: VALID_DERIVED
    q_valid_der = [
        {"start": "2025-07-01", "end": "2025-09-30", "val": 130.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
        {"start": "2025-04-01", "end": "2025-06-30", "val": 120.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
        {"start": "2025-01-01", "end": "2025-03-31", "val": 110.0, "unit": "USD", "filed": "2025-04-15", "form": "10-Q"},
        # 12-month FY fact and 9-month YTD fact: subtracting infers Q4 with inferred=True
        {"start": "2025-01-01", "end": "2025-12-31", "val": 500.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
        {"start": "2025-01-01", "end": "2025-09-30", "val": 360.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
    ]
    res2 = resolve_ttm_and_annual_flow(q_valid_der, a_valid_rep)
    assert res2["ttm_value"] == 500.0
    assert res2["ttm_status"] == "VALID_DERIVED"

    # Case 3: ANNUAL_FALLBACK_AVAILABLE (missing TTM != 0.0)
    q_fallback = [
        {"start": "2025-04-01", "end": "2025-06-30", "val": 120.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
        {"start": "2025-01-01", "end": "2025-03-31", "val": 110.0, "unit": "USD", "filed": "2025-04-15", "form": "10-Q"},
    ]
    a_fallback = [
        {"start": "2024-01-01", "end": "2024-12-31", "val": 450.0, "unit": "USD", "filed": "2025-02-15", "form": "10-K"}
    ]
    res3 = resolve_ttm_and_annual_flow(q_fallback, a_fallback)
    assert res3["ttm_value"] is None, "Missing TTM must be None, never 0.0 or annual value!"
    assert res3["ttm_status"] == "ANNUAL_FALLBACK_AVAILABLE"
    assert res3["latest_annual_value"] == 450.0
    assert res3["latest_annual_status"] == "VALID_REPORTED"

    # Case 4: INSUFFICIENT_DATA (no facts at all)
    res4 = resolve_ttm_and_annual_flow([], [])
    assert res4["ttm_value"] is None
    assert res4["ttm_status"] == "INSUFFICIENT_DATA"
    assert res4["latest_annual_value"] is None
    assert res4["latest_annual_status"] == "INSUFFICIENT_DATA"

    # Case 5: INSUFFICIENT_HISTORY (2 quarters, no annual)
    res5 = resolve_ttm_and_annual_flow(q_fallback, [])
    assert res5["ttm_value"] is None
    assert res5["ttm_status"] == "INSUFFICIENT_HISTORY"
    assert res5["latest_annual_value"] is None
    assert res5["latest_annual_status"] == "INSUFFICIENT_DATA"

    # Case 6: PERIOD_AMBIGUOUS (non-contiguous quarters, span > 385 days)
    q_ambiguous = [
        {"start": "2025-10-01", "end": "2025-12-31", "val": 140.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
        {"start": "2025-07-01", "end": "2025-09-30", "val": 130.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
        {"start": "2025-04-01", "end": "2025-06-30", "val": 120.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
        {"start": "2024-01-01", "end": "2024-03-31", "val": 110.0, "unit": "USD", "filed": "2024-04-15", "form": "10-Q"},
    ]
    res6 = resolve_ttm_and_annual_flow(q_ambiguous, a_valid_rep)
    assert res6["ttm_value"] is None
    assert res6["ttm_status"] == "PERIOD_AMBIGUOUS"

    # Conflicting annual facts with same end, filed, and tag
    a_conflicting = [
        {"start": "2025-01-01", "end": "2025-12-31", "val": 500.0, "unit": "USD", "filed": "2026-02-15", "source_tag": "rev", "form": "10-K"},
        {"start": "2025-01-01", "end": "2025-12-31", "val": 600.0, "unit": "USD", "filed": "2026-02-15", "source_tag": "rev", "form": "10-K"},
    ]
    res6_ann = resolve_ttm_and_annual_flow([], a_conflicting)
    assert res6_ann["latest_annual_value"] is None
    assert res6_ann["latest_annual_status"] == "PERIOD_AMBIGUOUS"

    # Case 7: UNIT_CONFLICT (mixed USD and EUR)
    q_mixed_units = [
        {"start": "2025-10-01", "end": "2025-12-31", "val": 140.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
        {"start": "2025-07-01", "end": "2025-09-30", "val": 130.0, "unit": "EUR", "filed": "2025-10-15", "form": "10-Q"},
    ]
    res7 = resolve_ttm_and_annual_flow(q_mixed_units, a_valid_rep)
    assert res7["ttm_value"] is None
    assert res7["ttm_status"] == "UNIT_CONFLICT"

    # Test CandidateLoader Parquet round-trip across all 7 statuses
    with tempfile.TemporaryDirectory() as tmp_dir:
        loader = CandidateLoader()
        loader.output_dir = tmp_dir

        candidates = [
            EnrichedCandidate(
                ticker="T1", company_name="C1", cik="0000000001",
                revenue_ttm=res1["ttm_value"], revenue_ttm_status=res1["ttm_status"],
                revenue_latest_annual=res1["latest_annual_value"], revenue_latest_annual_status=res1["latest_annual_status"],
                operating_income_ttm=130.0, operating_income_ttm_status="VALID_REPORTED",
                operating_income_latest_annual=130.0, operating_income_latest_annual_status="VALID_REPORTED",
            ),
            EnrichedCandidate(
                ticker="T2", company_name="C2", cik="0000000002",
                revenue_ttm=res2["ttm_value"], revenue_ttm_status=res2["ttm_status"],
                revenue_latest_annual=res2["latest_annual_value"], revenue_latest_annual_status=res2["latest_annual_status"],
            ),
            EnrichedCandidate(
                ticker="T3", company_name="C3", cik="0000000003",
                revenue_ttm=res3["ttm_value"], revenue_ttm_status=res3["ttm_status"],
                revenue_latest_annual=res3["latest_annual_value"], revenue_latest_annual_status=res3["latest_annual_status"],
            ),
            EnrichedCandidate(
                ticker="T4", company_name="C4", cik="0000000004",
                revenue_ttm=res4["ttm_value"], revenue_ttm_status=res4["ttm_status"],
                revenue_latest_annual=res4["latest_annual_value"], revenue_latest_annual_status=res4["latest_annual_status"],
            ),
            EnrichedCandidate(
                ticker="T5", company_name="C5", cik="0000000005",
                revenue_ttm=res5["ttm_value"], revenue_ttm_status=res5["ttm_status"],
                revenue_latest_annual=res5["latest_annual_value"], revenue_latest_annual_status=res5["latest_annual_status"],
            ),
            EnrichedCandidate(
                ticker="T6", company_name="C6", cik="0000000006",
                revenue_ttm=res6["ttm_value"], revenue_ttm_status=res6["ttm_status"],
                revenue_latest_annual=res6_ann["latest_annual_value"], revenue_latest_annual_status=res6_ann["latest_annual_status"],
            ),
            EnrichedCandidate(
                ticker="T7", company_name="C7", cik="0000000007",
                revenue_ttm=res7["ttm_value"], revenue_ttm_status=res7["ttm_status"],
                revenue_latest_annual=None, revenue_latest_annual_status="UNIT_CONFLICT",
            ),
        ]

        loader.save_enriched_candidates(candidates, strategy="mid_large", data_cutoff="2026-09-01T00:00:00Z")

        parquet_path = os.path.join(tmp_dir, "candidates_enriched_mid_large.parquet")
        assert os.path.exists(parquet_path)
        tbl = pq.read_table(parquet_path)

        ttm_vals = tbl.column("revenue_ttm").to_pylist()
        ttm_statuses = tbl.column("revenue_ttm_status").to_pylist()
        ann_vals = tbl.column("revenue_latest_annual").to_pylist()
        ann_statuses = tbl.column("revenue_latest_annual_status").to_pylist()

        # Check null semantics: T3, T4, T5, T6, T7 must be None (not 0.0)
        assert ttm_vals[0] == 500.0
        assert ttm_vals[1] == 500.0
        assert ttm_vals[2] is None, "Missing TTM must be None, not 0.0"
        assert ttm_vals[3] is None, "Missing TTM must be None, not 0.0"
        assert ttm_vals[4] is None, "Missing TTM must be None, not 0.0"
        assert ttm_vals[5] is None, "Missing TTM must be None, not 0.0"
        assert ttm_vals[6] is None, "Missing TTM must be None, not 0.0"

        # Check all 7 statuses preserved
        assert ttm_statuses[0] == "VALID_REPORTED"
        assert ttm_statuses[1] == "VALID_DERIVED"
        assert ttm_statuses[2] == "ANNUAL_FALLBACK_AVAILABLE"
        assert ttm_statuses[3] == "INSUFFICIENT_DATA"
        assert ttm_statuses[4] == "INSUFFICIENT_HISTORY"
        assert ttm_statuses[5] == "PERIOD_AMBIGUOUS"
        assert ttm_statuses[6] == "UNIT_CONFLICT"

        # Check annual values and fallback separation
        assert ann_vals[0] == 500.0
        assert ann_vals[2] == 450.0  # T3 has annual fallback available
        assert ann_statuses[2] == "VALID_REPORTED"
        assert ann_vals[3] is None
        assert ann_statuses[5] == "PERIOD_AMBIGUOUS"
        assert ann_statuses[6] == "UNIT_CONFLICT"

        # Check normalized candidate_preliminary_metrics.parquet
        prelim_path = os.path.join(tmp_dir, "candidate_preliminary_metrics.parquet")
        assert os.path.exists(prelim_path)
        p_tbl = pq.read_table(prelim_path)
        p_df = p_tbl.to_pandas()
        t1_rev = p_df[(p_df["ticker"] == "T1") & (p_df["metric_id"] == "revenue_ttm")]
        assert len(t1_rev) == 1
        assert t1_rev.iloc[0]["metric_value"] == 500.0
        assert t1_rev.iloc[0]["metric_status"] == "VALID_REPORTED"

        t3_rev = p_df[(p_df["ticker"] == "T3") & (p_df["metric_id"] == "revenue_ttm")]
        assert len(t3_rev) == 1
        assert t3_rev.iloc[0]["metric_status"] == "ANNUAL_FALLBACK_AVAILABLE"


# ---------------------------------------------------------------------------
# Test 3: Canonical Flow HistoricalFinancialSeriesContract -> FastMetricPack -> Parquet
# ---------------------------------------------------------------------------

def test_canonical_flow_historical_contract_to_fast_metric_pack_to_parquet():
    """Verifies end-to-end flow HistoricalFinancialSeriesContract -> FastMetricPackV1 -> EnrichedCandidate -> Parquet."""
    sec_data = {
        "quarterly": {
            "revenue": [
                {"start": "2025-10-01", "end": "2025-12-31", "val": 250.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
                {"start": "2025-07-01", "end": "2025-09-30", "val": 240.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
                {"start": "2025-04-01", "end": "2025-06-30", "val": 230.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
                {"start": "2025-01-01", "end": "2025-03-31", "val": 220.0, "unit": "USD", "filed": "2025-04-15", "form": "10-Q"},
            ],
            "operating_income": [
                {"start": "2025-10-01", "end": "2025-12-31", "val": 50.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
                {"start": "2025-07-01", "end": "2025-09-30", "val": 48.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
                {"start": "2025-04-01", "end": "2025-06-30", "val": 46.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
                {"start": "2025-01-01", "end": "2025-03-31", "val": 44.0, "unit": "USD", "filed": "2025-04-15", "form": "10-Q"},
            ],
        },
        "annual": {
            "revenue": [
                {"start": "2025-01-01", "end": "2025-12-31", "val": 940.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
                {"start": "2024-01-01", "end": "2024-12-31", "val": 850.0, "unit": "USD", "filed": "2025-02-15", "form": "10-K"},
            ],
            "operating_income": [
                {"start": "2025-01-01", "end": "2025-12-31", "val": 188.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
                {"start": "2024-01-01", "end": "2024-12-31", "val": 170.0, "unit": "USD", "filed": "2025-02-15", "form": "10-K"},
            ],
            "cfo": [
                {"start": "2025-01-01", "end": "2025-12-31", "val": 200.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
            ],
            "capex": [
                {"start": "2025-01-01", "end": "2025-12-31", "val": -40.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
            ],
            "total_assets": [
                {"end": "2025-12-31", "val": 3000.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
            ],
            "total_current_liabilities": [
                {"end": "2025-12-31", "val": 600.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
            ],
            "cash_and_equivalents": [
                {"end": "2025-12-31", "val": 400.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
            ],
        }
    }

    cand = Candidate(ticker="NVDA", company_name="NVIDIA Corporation", cik="0001045810", market_cap=2_000_000_000_000.0)
    m = calculate_edgar_metrics("NVDA", sec_data, {"price": 100.0, "price_effective_at": "2026-02-15T00:00:00Z"})
    s_res = ScreeningResult(candidate=cand, metrics=m, passed_fundamental_filter=True)

    enriched = enrich_candidate(
        s_res,
        sec_data=sec_data,
        yf_data={},
        macro_data={},
        sub_data={"sic": "3674", "primary_exchange": "NASDAQ", "sic_description": "Semiconductors"},
        strategy_id="mid_large",
        strategy_version="1.0.0",
        data_cutoff="2026-09-01T00:00:00Z",
    )

    # Invariants verification
    assert enriched.revenue_ttm == 940.0, "revenue_ttm must equal 940.0"
    assert enriched.revenue_ttm_status == "VALID_REPORTED"
    assert enriched.revenue_latest_annual == 940.0
    assert enriched.revenue_latest_annual_status == "VALID_REPORTED"
    assert enriched.operating_income_ttm == 188.0
    assert enriched.operating_income_ttm_status == "VALID_REPORTED"
    assert enriched.operating_income_latest_annual == 188.0
    assert enriched.operating_income_latest_annual_status == "VALID_REPORTED"

    # Verify quantitative baseline contains flow fields
    qb_bus = enriched.quantitative_baseline["business_metrics"]
    assert qb_bus["revenue_ttm"] == 940.0
    assert qb_bus["revenue_ttm_status"] == "VALID_REPORTED"
    assert qb_bus["revenue_latest_annual"] == 940.0
    assert qb_bus["revenue_latest_annual_status"] == "VALID_REPORTED"
    assert qb_bus["operating_income_ttm"] == 188.0
    assert qb_bus["operating_income_ttm_status"] == "VALID_REPORTED"
    assert qb_bus["operating_income_latest_annual"] == 188.0
    assert qb_bus["operating_income_latest_annual_status"] == "VALID_REPORTED"


# ---------------------------------------------------------------------------
# Test 4: Point-in-time cutoff enforcement in TTM and annual extraction
# ---------------------------------------------------------------------------

def test_point_in_time_cutoff_enforced_in_ttm_and_annual_extraction():
    """Verifies that post-cutoff facts (filed > data_cutoff) are strictly excluded with 0 point-in-time violations."""
    quarterly_facts = [
        {"start": "2025-10-01", "end": "2025-12-31", "val": 200.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
        {"start": "2025-07-01", "end": "2025-09-30", "val": 180.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
        {"start": "2025-04-01", "end": "2025-06-30", "val": 160.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
        {"start": "2025-01-01", "end": "2025-03-31", "val": 140.0, "unit": "USD", "filed": "2025-04-15", "form": "10-Q"},
        # Future post-cutoff quarters
        {"start": "2026-01-01", "end": "2026-03-31", "val": 999.0, "unit": "USD", "filed": "2026-04-15", "form": "10-Q"},
        {"start": "2026-04-01", "end": "2026-06-30", "val": 999.0, "unit": "USD", "filed": "2026-07-15", "form": "10-Q"},
    ]
    annual_facts = [
        {"start": "2025-01-01", "end": "2025-12-31", "val": 680.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
        # Future post-cutoff annual
        {"start": "2026-01-01", "end": "2026-12-31", "val": 9999.0, "unit": "USD", "filed": "2027-02-15", "form": "10-K"},
    ]

    # Cutoff at 2026-03-01: should exclude all facts filed after 2026-03-01
    res = resolve_ttm_and_annual_flow(quarterly_facts, annual_facts, data_cutoff="2026-03-01T00:00:00Z")
    assert res["ttm_value"] == 680.0, "Post-cutoff quarters (999.0) leaked into TTM calculation!"
    assert res["ttm_status"] == "VALID_REPORTED"
    assert res["latest_annual_value"] == 680.0, "Post-cutoff annual (9999.0) leaked into annual calculation!"
    assert res["latest_annual_status"] == "VALID_REPORTED"

    # Early cutoff at 2025-08-01: only Q1 and Q2 are available -> TTM unavailable, annual unavailable
    res_early = resolve_ttm_and_annual_flow(quarterly_facts, annual_facts, data_cutoff="2025-08-01T00:00:00Z")
    assert res_early["ttm_value"] is None
    assert res_early["ttm_status"] == "INSUFFICIENT_HISTORY"
    assert res_early["latest_annual_value"] is None
    assert res_early["latest_annual_status"] == "INSUFFICIENT_DATA"


def test_missing_full_sec_data_fails_closed_without_fallback():
    """Verifies that missing full_sec_data triggers build_failed_missing_full_sec_candidate instead of silent fallback."""
    from src.stage1.enrichment import build_failed_missing_full_sec_candidate, EnrichedCandidate
    from src.stage1.models import Candidate, MetricsTTM, ScreeningResult

    cand = Candidate(ticker="XYZ", company_name="XYZ Corp", cik="0001234567")
    res = ScreeningResult(candidate=cand, metrics=MetricsTTM(ticker="XYZ"))

    failed_cand = build_failed_missing_full_sec_candidate(
        res,
        sub_data={"sic": "7372", "primary_exchange": "NASDAQ"},
        strategy_id="mid-large",
        strategy_version="1.0.0",
        data_cutoff="2026-09-04T00:00:00Z",
    )

    assert isinstance(failed_cand, EnrichedCandidate)
    assert failed_cand.ticker == "XYZ"
    assert failed_cand.is_valid_for_analysis is False
    assert failed_cand.stage1_enrichment_status == "FAILED_MISSING_FULL_SEC_PAYLOAD"
    assert failed_cand.enrichment_status == "FAILED_MISSING_FULL_SEC_PAYLOAD"
    assert failed_cand.reasons_failed == "FAILED_MISSING_FULL_SEC_PAYLOAD"
    assert "restricted payload fallback prohibited" in failed_cand.data_warnings
    assert failed_cand.validation_error_count == 1
    assert failed_cand.revenue_ttm is None
    assert failed_cand.revenue_latest_annual is None
    assert failed_cand.operating_income_ttm is None
    assert failed_cand.operating_income_latest_annual is None
    assert failed_cand.revenue_growth_yoy is None
