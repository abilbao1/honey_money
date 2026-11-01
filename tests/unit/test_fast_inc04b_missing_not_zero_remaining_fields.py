# -*- coding: utf-8 -*-
"""Unit and contractual tests for FAST-INC-04b / WP-H4R-04:
Eliminate remaining missing-as-zero coercions, remove silent restricted-payload fallback,
and enforce strict null!=0 semantics across Stage 1 enrichment and FAST scoring v2.
"""

import os
import json
import pytest
import pyarrow as pa
import pyarrow.parquet as pq

from src.stage1.models import Candidate, MetricsTTM, ScreeningResult
from src.stage1.enrichment import (
    enrich_candidate,
    build_failed_missing_full_sec_candidate,
    EnrichedCandidate,
)
from src.stage1.candidate_loader import ENRICHED_CANDIDATE_SCHEMA
from src.engine.scoring.fast_scoring_engine_v2 import FastScoringEngineV2
from src.engine.contracts.fast_scoring import (
    FastScoringPolicyV2,
    ComponentStatusEnum,
)
from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.loaders.fast_scoring_loader import FastScoringEntityInput
from src.engine.scoring.preliminary_parquet_adapter import PreliminaryParquetToFastInputAdapter


FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def test_cash_and_debt_missing_not_zero():
    """Verify that absent cash or debt remains None and does not falsely assume zero."""
    cand = Candidate(ticker="TST1", company_name="Test One", cik="0001000001")
    res = ScreeningResult(candidate=cand, metrics=MetricsTTM(ticker="TST1"))

    # Case A: Missing cash and missing debt
    m_missing = MetricsTTM(
        ticker="TST1",
        revenue_ttm=100.0,
        revenue_latest_annual=100.0,
        cash_and_equivalents=None,
        total_financial_debt=None,
        debt_assumed_zero=False,
    )
    res.metrics = m_missing
    e_a = enrich_candidate(res, sec_data={}, yf_data={}, macro_data={}, sub_data={})

    qb_res = e_a.quantitative_baseline["financial_resilience"]
    assert qb_res["cash_and_equivalents"] is None
    assert qb_res["total_financial_debt"] is None
    assert qb_res["debt_status"] == "MISSING"
    assert qb_res["net_debt"] is None
    assert qb_res["cash_to_debt"] is None
    assert e_a.net_debt_to_fcf is None

    # Case B: debt_assumed_zero=True (unverified assumption must map to None)
    m_unverified = MetricsTTM(
        ticker="TST1",
        revenue_ttm=100.0,
        revenue_latest_annual=100.0,
        cash_and_equivalents=50.0,
        total_financial_debt=None,
        debt_assumed_zero=True,
    )
    res.metrics = m_unverified
    e_b = enrich_candidate(res, sec_data={}, yf_data={}, macro_data={}, sub_data={})

    qb_unv = e_b.quantitative_baseline["financial_resilience"]
    assert qb_unv["total_financial_debt"] is None
    assert qb_unv["debt_status"] == "ASSUMED_ZERO_UNVERIFIED"
    assert qb_unv["cash_to_debt"] is None, "Unverified zero debt must not be CERTIFIED_DEBT_FREE"
    assert qb_unv["net_debt"] is None

    # Case C: Certified debt-free (explicit 0.0 with debt_assumed_zero=False)
    m_zero_debt = MetricsTTM(
        ticker="TST1",
        revenue_ttm=100.0,
        revenue_latest_annual=100.0,
        cash_and_equivalents=80.0,
        total_financial_debt=0.0,
        debt_assumed_zero=False,
    )
    res.metrics = m_zero_debt
    e_c = enrich_candidate(res, sec_data={}, yf_data={}, macro_data={}, sub_data={})

    qb_zero = e_c.quantitative_baseline["financial_resilience"]
    assert qb_zero["total_financial_debt"] == 0.0
    assert qb_zero["debt_status"] == "REPORTED"
    assert qb_zero["cash_to_debt"] == "CERTIFIED_DEBT_FREE"
    assert qb_zero["net_debt"] == -80.0


def test_shares_out_missing_not_zero():
    """Verify that absent shares outstanding yields None and never 0."""
    cand = Candidate(ticker="TST2", company_name="Test Two", cik="0001000002")
    m_no_shares = MetricsTTM(
        ticker="TST2",
        revenue_ttm=200.0,
        revenue_latest_annual=200.0,
        shares_outstanding_point_in_time=None,
        diluted_shares_ttm=None,
    )
    res = ScreeningResult(candidate=cand, metrics=m_no_shares)
    e = enrich_candidate(res, sec_data={}, yf_data={"fast_info": {"lastPrice": 25.0}}, macro_data={}, sub_data={})

    assert e.current_price == 25.0
    assert e.issuer_total_shares is None
    assert e.market_cap_internal is None
    assert e.enterprise_value_internal is None


def test_capital_allocation_missing_not_zero():
    """Verify that absent capital allocation items yield None with MISSING status, not 0.0."""
    cand = Candidate(ticker="TST3", company_name="Test Three", cik="0001000003")
    m = MetricsTTM(
        ticker="TST3",
        revenue_ttm=300.0,
        revenue_latest_annual=300.0,
        ttm_fcf=50.0,
    )
    res = ScreeningResult(candidate=cand, metrics=m)

    # Empty quarterly data -> absent dividends, buybacks, acquisitions
    e_missing = enrich_candidate(res, sec_data={"quarterly": {}, "annual": {}}, yf_data={}, macro_data={}, sub_data={})
    qb_ca = e_missing.quantitative_baseline["capital_allocation"]

    assert qb_ca["dividends_paid"] is None
    assert qb_ca["dividends_status"] == "MISSING"
    assert qb_ca["dividends_to_fcf"] is None

    assert qb_ca["share_repurchases"] is None
    assert qb_ca["buybacks_status"] == "MISSING"
    assert qb_ca["buybacks_to_fcf"] is None

    assert qb_ca["acquisitions_net_of_cash"] is None
    assert qb_ca["acquisitions_status"] == "MISSING"
    assert qb_ca["acquisition_intensity"] is None

    # Explicit zero data -> reported 0.0
    sec_data_zero = {
        "quarterly": {
            "dividends_paid": [
                {"start": "2025-01-01", "end": "2025-03-31", "val": 0.0, "unit": "USD", "filed": "2025-04-15", "form": "10-Q"},
                {"start": "2025-04-01", "end": "2025-06-30", "val": 0.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
                {"start": "2025-07-01", "end": "2025-09-30", "val": 0.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
                {"start": "2025-10-01", "end": "2025-12-31", "val": 0.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
            ],
            "share_repurchases": [
                {"start": "2025-01-01", "end": "2025-03-31", "val": 0.0, "unit": "USD", "filed": "2025-04-15", "form": "10-Q"},
                {"start": "2025-04-01", "end": "2025-06-30", "val": 0.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
                {"start": "2025-07-01", "end": "2025-09-30", "val": 0.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
                {"start": "2025-10-01", "end": "2025-12-31", "val": 0.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
            ],
            "acquisitions_net_of_cash": [
                {"start": "2025-01-01", "end": "2025-03-31", "val": 0.0, "unit": "USD", "filed": "2025-04-15", "form": "10-Q"},
                {"start": "2025-04-01", "end": "2025-06-30", "val": 0.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
                {"start": "2025-07-01", "end": "2025-09-30", "val": 0.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
                {"start": "2025-10-01", "end": "2025-12-31", "val": 0.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
            ],
        },
        "annual": {}
    }
    e_zero = enrich_candidate(res, sec_data=sec_data_zero, yf_data={}, macro_data={}, sub_data={})
    qb_ca_zero = e_zero.quantitative_baseline["capital_allocation"]

    assert qb_ca_zero["dividends_paid"] == 0.0
    assert qb_ca_zero["dividends_status"] == "REPORTED"
    assert qb_ca_zero["dividends_to_fcf"] == 0.0

    assert qb_ca_zero["share_repurchases"] == 0.0
    assert qb_ca_zero["buybacks_status"] == "REPORTED"
    assert qb_ca_zero["buybacks_to_fcf"] == 0.0

    assert qb_ca_zero["acquisitions_net_of_cash"] == 0.0
    assert qb_ca_zero["acquisitions_status"] == "REPORTED"
    assert qb_ca_zero["acquisition_intensity"] == 0.0


def test_revenue_growth_yoy_deterministic_population():
    """Verify that revenue_growth_yoy is populated from TTM YoY revenue or fallback, and never pa.null()."""
    cand = Candidate(ticker="TST4", company_name="Test Four", cik="0001000004")

    # Case 1: TTM T0 and T1 available
    q_rev = [
        # T0 quarters (2025)
        {"start": "2025-10-01", "end": "2025-12-31", "val": 30.0, "unit": "USD", "filed": "2026-02-15", "form": "10-K"},
        {"start": "2025-07-01", "end": "2025-09-30", "val": 30.0, "unit": "USD", "filed": "2025-10-15", "form": "10-Q"},
        {"start": "2025-04-01", "end": "2025-06-30", "val": 30.0, "unit": "USD", "filed": "2025-07-15", "form": "10-Q"},
        {"start": "2025-01-01", "end": "2025-03-31", "val": 30.0, "unit": "USD", "filed": "2025-04-15", "form": "10-Q"},
        # T1 quarters (2024)
        {"start": "2024-10-01", "end": "2024-12-31", "val": 25.0, "unit": "USD", "filed": "2025-02-15", "form": "10-K"},
        {"start": "2024-07-01", "end": "2024-09-30", "val": 25.0, "unit": "USD", "filed": "2024-10-15", "form": "10-Q"},
        {"start": "2024-04-01", "end": "2024-06-30", "val": 25.0, "unit": "USD", "filed": "2024-07-15", "form": "10-Q"},
        {"start": "2024-01-01", "end": "2024-03-31", "val": 25.0, "unit": "USD", "filed": "2024-04-15", "form": "10-Q"},
    ]
    res = ScreeningResult(candidate=cand, metrics=MetricsTTM(ticker="TST4"))
    sec_data = {"quarterly": {"revenue": q_rev}, "annual": {}}
    e1 = enrich_candidate(res, sec_data=sec_data, yf_data={}, macro_data={}, sub_data={})

    # T0 = 120.0, T1 = 100.0 -> YoY = (120/100) - 1 = +0.20
    assert e1.revenue_growth_yoy is not None
    assert pytest.approx(e1.revenue_growth_yoy, rel=1e-5) == 0.20

    # Case 2: Only m.revenue_growth_ttm_yoy available
    m2 = MetricsTTM(ticker="TST4", revenue_ttm=100.0, revenue_growth_ttm_yoy=0.15)
    res2 = ScreeningResult(candidate=cand, metrics=m2)
    e2 = enrich_candidate(res2, sec_data={}, yf_data={}, macro_data={}, sub_data={})
    assert pytest.approx(e2.revenue_growth_yoy, rel=1e-5) == 0.15

    # Case 3: Completely missing revenue growth
    m3 = MetricsTTM(ticker="TST4")
    res3 = ScreeningResult(candidate=cand, metrics=m3)
    e3 = enrich_candidate(res3, sec_data={}, yf_data={}, macro_data={}, sub_data={})
    assert e3.revenue_growth_yoy is None

    # Parquet contract check: schema must be float64, not pa.null()
    field = ENRICHED_CANDIDATE_SCHEMA.field("revenue_growth_yoy")
    assert field.type == pa.float64()


def test_build_failed_missing_full_sec_candidate_and_adapter_mapping():
    """Verify that build_failed_missing_full_sec_candidate sets closed failure status and maps to BLOCKED_INPUT_FAILED."""
    cand = Candidate(ticker="FAIL1", company_name="Failed Co", cik="0001000005")
    res = ScreeningResult(candidate=cand, metrics=MetricsTTM(ticker="FAIL1"))

    e = build_failed_missing_full_sec_candidate(
        res,
        sub_data={"sic": "7370", "primary_exchange": "NYSE"},
        strategy_id="mid-large",
        strategy_version="1.0.0",
        data_cutoff="2026-09-04T00:00:00Z",
    )

    assert e.is_valid_for_analysis is False
    assert e.stage1_enrichment_status == "FAILED_MISSING_FULL_SEC_PAYLOAD"
    assert e.enrichment_status == "FAILED_MISSING_FULL_SEC_PAYLOAD"
    assert e.reasons_failed == "FAILED_MISSING_FULL_SEC_PAYLOAD"
    assert e.validation_error_count == 1
    assert e.revenue_ttm is None
    assert e.revenue_latest_annual is None

    # Adapter mapping: feed candidate dictionary to PreliminaryParquetToFastInputAdapter
    adapter = PreliminaryParquetToFastInputAdapter(
        data_cutoff="2026-09-04T00:00:00Z",
        companyfacts_zip_path=os.path.join(FEDERALES_DIR, "data", "sec_edgar", "companyfacts.zip"),
        staging_dir=os.path.join(FEDERALES_DIR, "tests", "fixtures"),
        forbid_raw_sec_access=False,
    )

    import dataclasses
    row = dataclasses.asdict(e)
    ent_in, meta = adapter.adapt_candidate(row)

    assert ent_in is None
    assert meta["result_status"] == "BLOCKED_INPUT_FAILED"
    assert meta["population_bucket"] == "INPUT_FAILED"
    assert meta["final_gate_status"] == "BLOCKED_INPUT_FAILED"


def test_scoring_engine_zero_cfo_and_missing_capex_and_stress_invariants():
    """Verify FastScoringEngineV2 handles 0.0 CFO truthiness, missing capex, and stress observations without coercions."""
    from types import SimpleNamespace

    policy_path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")
    with open(policy_path, "r", encoding="utf-8") as pf:
        p_data = json.load(pf)
    policy = FastScoringPolicyV2(**p_data)
    engine = FastScoringEngineV2(policy=policy)

    # 1. 0.0 CFO in cash_conversion does not fall back to None or fail truthiness check
    series_zero_cfo = {
        "annual_periods": [
            {"fiscal_year": 2024, "metrics": {"revenue": 100_000_000.0, "operating_income": 10_000_000.0, "operating_cash_flow": 0.0}},
            {"fiscal_year": 2025, "metrics": {"revenue": 120_000_000.0, "operating_income": 12_000_000.0, "operating_cash_flow": 5_000_000.0}},
        ]
    }
    ent_zero_cfo = SimpleNamespace(
        ticker="ZOCF",
        cik="0001000006",
        legal_name="Zero CFO Inc",
        strategy_classification="MID_LARGE_CAP_V1",
        financial_series=series_zero_cfo,
        fast_metric_pack={},
        accounting_integrity_evidence=None,
    )
    res_z = engine.evaluate_company_score_v2(ent_zero_cfo)
    dim1 = res_z.dimensions["FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY"].metrics
    cc_metric = dim1.get("cash_conversion") or dim1.get("working_capital_adjusted_cash_conversion")
    # Ratio for 2024 is 0.0 / 10_000_000.0 = 0.0, NOT excluded for missing data
    assert cc_metric.status == ComponentStatusEnum.IMPLEMENTED_VALID

    # 2. Missing capex in cash_conversion_of_growth: diagnostic FCF is None, not computed from 0.0 capex
    series_missing_capex = {
        "annual_periods": [
            {"fiscal_year": 2023, "metrics": {"revenue": 100_000_000.0, "operating_income": 10_000_000.0, "operating_cash_flow": 10_000_000.0, "capex": None}},
            {"fiscal_year": 2025, "metrics": {"revenue": 150_000_000.0, "operating_income": 20_000_000.0, "operating_cash_flow": 25_000_000.0, "capex": None}},
        ]
    }
    ent_no_capex = SimpleNamespace(
        ticker="NOCP",
        cik="0001000007",
        legal_name="No Capex Inc",
        strategy_classification="MID_LARGE_CAP_V1",
        financial_series=series_missing_capex,
        fast_metric_pack={},
        accounting_integrity_evidence=None,
    )
    res_nc = engine.evaluate_company_score_v2(ent_no_capex)
    ccg_metric = res_nc.dimensions["GROWTH_QUALITY_AND_PERSISTENCE"].metrics["cash_conversion_of_growth"]
    assert ccg_metric.input_value["incremental_fcf_conversion"] is None
    assert "FCF diagnostic unavailable" in ccg_metric.warnings[0]

    # 3. Completely missing debt, cash, and CFO in balance_sheet_stress yields INSUFFICIENT_DATA, not 100.0
    series_no_stress_data = {
        "annual_periods": [
            {"fiscal_year": 2024, "metrics": {"revenue": 50_000_000.0}},
            {"fiscal_year": 2025, "metrics": {"revenue": 60_000_000.0}},
        ]
    }
    ent_no_stress = SimpleNamespace(
        ticker="NOST",
        cik="0001000008",
        legal_name="No Stress Data Inc",
        strategy_classification="MID_LARGE_CAP_V1",
        financial_series=series_no_stress_data,
        fast_metric_pack={},
        accounting_integrity_evidence=None,
    )
    res_ns = engine.evaluate_company_score_v2(ent_no_stress)
    bss_metric = res_ns.dimensions["GOVERNANCE_EXECUTION_AND_RISK"].metrics["balance_sheet_stress"]
    assert bss_metric.status == ComponentStatusEnum.INSUFFICIENT_DATA
    assert bss_metric.component_score is None
    assert bss_metric.input_value["observable_stress_periods"] == 0
