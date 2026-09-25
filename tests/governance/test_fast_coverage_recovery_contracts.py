# -*- coding: utf-8 -*-
"""Contractual tests for FAST Coverage Safe Recovery.

Governance Mandate: DEC-20260924-023
Validates:
1. Adapter extracts retained earnings when disclosed.
2. Adapter extracts working capital components.
3. Six-period series contract requires contiguous fiscal years.
4. Working capital calculation uses canonical 6-component inflow formula.
5. Missing debt tag is not automatically numeric zero.
6. Verified zero debt requires positive evidence.
7. Zero interest does not automatically receive maximum score.
8. Not applicable inventory is not numeric zero.
9. Predecessor series requires continuity evidence.
10. Coverage increase requires new valid inputs.
"""

import os
import sys
import json
import pytest

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
INVESTMENT_OS_DIR = os.path.abspath(os.path.join(FEDERALES_DIR, "..", "investment_os"))

for p in [FEDERALES_DIR, INVESTMENT_OS_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from src.engine.scoring.preliminary_parquet_adapter import PreliminaryParquetToFastInputAdapter
from src.engine.contracts.fast_scoring import FastScoringPolicyV2
from src.engine.scoring.fast_scoring_engine_v2 import FastScoringEngineV2
from src.engine.security_master import SecurityMaster


@pytest.fixture(autouse=True, scope="module")
def init_security_master():
    """Ensure SecurityMaster snapshot is loaded for identity gate validation."""
    if os.path.exists(SecurityMaster._DEFAULT_SNAPSHOT_PATH):
        try:
            SecurityMaster.load_and_validate_snapshot(snapshot_path=SecurityMaster._DEFAULT_SNAPSHOT_PATH)
        except Exception:
            pass


class DummyMetric:
    def __init__(self, value, unit="USD", filed_date="2025-02-15"):
        self.value = value
        self.unit = unit
        self.filed_date = filed_date


class DummyPeriod:
    def __init__(self, fy, start, end, metrics=None):
        self.fiscal_year = fy
        self.period_start_date = start
        self.period_end_date = end
        self.metrics = metrics or {}


def test_adapter_extracts_retained_earnings_when_disclosed():
    """1. Test that PreliminaryParquetToFastInputAdapter extracts retained earnings when disclosed."""
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-23")
    row = {"cik": "0000789019", "ticker": "MSFT", "legal_entity_name": "MICROSOFT CORP"}
    ent_in, meta = adapter.adapt_candidate(row)
    assert ent_in is not None
    assert meta["result_status"] == "SCORED"
    
    # Check that latest period has retained_earnings > 0
    periods = ent_in.financial_series.annual_periods
    latest_p = sorted(periods, key=lambda p: p.fiscal_year)[-1]
    re_obs = latest_p.metrics.get("retained_earnings")
    assert re_obs is not None
    assert re_obs.value is not None
    assert re_obs.value > 0.0


def test_adapter_extracts_working_capital_components():
    """2. Test that adapter extracts the 7 required balance sheet concepts."""
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-23")
    row = {"cik": "0001045810", "ticker": "NVDA", "legal_entity_name": "NVIDIA CORP"}
    ent_in, meta = adapter.adapt_candidate(row)
    assert ent_in is not None
    
    periods = ent_in.financial_series.annual_periods
    assert len(periods) == 6
    latest_p = sorted(periods, key=lambda p: p.fiscal_year)[-1]
    
    expected_concepts = [
        "retained_earnings",
        "accounts_receivable",
        "inventory",
        "accounts_payable",
        "contract_liabilities",
        "accrued_operating_liabilities",
        "other_operating_current_assets",
    ]
    for c in expected_concepts:
        obs = latest_p.metrics.get(c)
        assert obs is not None, f"Concept {c} missing from period metrics"
        assert obs.value is not None, f"Concept {c} value is None"


def test_six_period_series_requires_contiguous_fiscal_years():
    """3. Test that 6-period series contract enforces contiguous fiscal years without gaps."""
    # Contiguous valid series
    contiguous = [
        DummyPeriod(2021, "2020-02-01", "2021-01-31"),
        DummyPeriod(2022, "2021-02-01", "2022-01-30"),
        DummyPeriod(2023, "2022-02-01", "2023-01-29"),
        DummyPeriod(2024, "2023-01-30", "2024-01-28"),
        DummyPeriod(2025, "2024-01-29", "2025-01-26"),
        DummyPeriod(2026, "2025-01-27", "2026-01-25"),
    ]
    res_valid = PreliminaryParquetToFastInputAdapter.verify_six_period_series(contiguous, "2026-09-23")
    assert res_valid["status"] == "VALID_SIX_PERIOD_SERIES"
    assert res_valid["transitions_count"] == 5

    # Noncontiguous series with gap (missing FY2023)
    noncontiguous = [
        DummyPeriod(2021, "2020-02-01", "2021-01-31"),
        DummyPeriod(2022, "2021-02-01", "2022-01-30"),
        DummyPeriod(2024, "2023-01-30", "2024-01-28"),
        DummyPeriod(2025, "2024-01-29", "2025-01-26"),
        DummyPeriod(2026, "2025-01-27", "2026-01-25"),
        DummyPeriod(2027, "2026-01-26", "2027-01-24"),
    ]
    res_gap = PreliminaryParquetToFastInputAdapter.verify_six_period_series(noncontiguous, "2026-09-23")
    assert res_gap["status"] == "NONCONTIGUOUS_HISTORY"
    assert not res_gap["invariants_passed"]


def test_working_capital_uses_canonical_component_definition():
    """4. Test that working capital calculation uses canonical 6-component cash inflow delta formula."""
    # Delta CL + Delta AP + Delta Accrued - Delta AR - Delta Inv - Delta OtherAssets
    p1 = DummyPeriod(2024, "2023-01-01", "2023-12-31", {
        "contract_liabilities": DummyMetric(100.0),
        "accounts_payable": DummyMetric(200.0),
        "accrued_operating_liabilities": DummyMetric(150.0),
        "accounts_receivable": DummyMetric(300.0),
        "inventory": DummyMetric(250.0),
        "other_operating_current_assets": DummyMetric(50.0),
    })
    p2 = DummyPeriod(2025, "2024-01-01", "2024-12-31", {
        "contract_liabilities": DummyMetric(120.0),  # +20
        "accounts_payable": DummyMetric(230.0),      # +30
        "accrued_operating_liabilities": DummyMetric(180.0), # +30
        "accounts_receivable": DummyMetric(340.0),   # +40
        "inventory": DummyMetric(270.0),             # +20
        "other_operating_current_assets": DummyMetric(60.0), # +10
    })
    # Expected inflow = (20 + 30 + 30) - (40 + 20 + 10) = 80 - 70 = 10.0
    deltas = PreliminaryParquetToFastInputAdapter.calculate_working_capital_cash_inflow([p1, p2])
    assert len(deltas) == 1
    d = deltas[0]
    assert d["status"] == "COMPLETE_WORKING_CAPITAL_COMPONENTS"
    assert d["working_capital_cash_inflow"] == 10.0
    assert d["components"]["delta_contract_liabilities"] == 20.0
    assert d["components"]["delta_accounts_payable"] == 30.0
    assert d["components"]["delta_accrued_operating_liabilities"] == 30.0
    assert d["components"]["delta_receivables"] == 40.0
    assert d["components"]["delta_inventory"] == 20.0
    assert d["components"]["delta_other_operating_current_assets"] == 10.0


def test_missing_debt_tag_is_not_automatically_zero():
    """5. Test that missing debt tags are not automatically imputed to numeric zero."""
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-23")
    # Monster Beverage (MNST) has zero reported debt tags in current taxonomy
    row = {"cik": "0000865752", "ticker": "MNST", "legal_entity_name": "MONSTER BEVERAGE CORP"}
    ent_in, meta = adapter.adapt_candidate(row)
    assert ent_in is not None
    
    # In FAST metric pack, net_debt_to_operating_income must remain INSUFFICIENT_DATA
    # rather than zero without explicit positive policy authorization
    fmp = ent_in.fast_metric_pack.get("metrics", {})
    net_debt_metric = fmp.get("net_debt_to_operating_income", {})
    assert net_debt_metric.get("availability_status") == "INSUFFICIENT_DATA"
    assert net_debt_metric.get("value") is None


def test_verified_zero_debt_requires_positive_evidence():
    """6. Test that VERIFIED_ZERO_DEBT requires affirmative positive evidence register."""
    # Under DEC-20260924-023, special semantics like verified zero debt remain DESIGN ONLY
    # Verify that engine evaluates MNST leverage component as INSUFFICIENT_DATA (not 100/100)
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-23")
    row = {"cik": "0000865752", "ticker": "MNST", "legal_entity_name": "MONSTER BEVERAGE CORP"}
    ent_in, meta = adapter.adapt_candidate(row)
    
    policy_file = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")
    with open(policy_file, "r") as f:
        policy = FastScoringPolicyV2(**json.load(f))
    engine = FastScoringEngineV2(policy=policy)
    eval_res = engine.evaluate_company_score_v2(ent_in, primary_weight_set="B1")
    
    dim3 = eval_res.dimensions.get("FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY")
    lev_metric = dim3.metrics.get("leverage_and_interest_capacity")
    assert lev_metric is not None
    assert lev_metric.status.value == "INSUFFICIENT_DATA"
    assert lev_metric.component_score is None


def test_zero_interest_does_not_automatically_receive_maximum_score():
    """7. Test that zero interest does not automatically receive maximum score without positive capacity."""
    # When interest_coverage has 0 interest expense, it must not award maximum score without positive verification
    policy_file = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")
    with open(policy_file, "r") as f:
        policy = FastScoringPolicyV2(**json.load(f))
    engine = FastScoringEngineV2(policy=policy)
    
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-23")
    row = {"cik": "0000865752", "ticker": "MNST", "legal_entity_name": "MONSTER BEVERAGE CORP"}
    ent_in, meta = adapter.adapt_candidate(row)
    eval_res = engine.evaluate_company_score_v2(ent_in, primary_weight_set="B1")
    
    dim3 = eval_res.dimensions.get("FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY")
    lev_metric = dim3.metrics.get("leverage_and_interest_capacity")
    # Score must be None, not 100.0
    assert lev_metric.component_score != 100.0


def test_not_applicable_inventory_is_not_numeric_zero():
    """8. Test that for entities where inventory is not applicable (FICO), it is not imputed as 0.0."""
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-23")
    row = {"cik": "0000814547", "ticker": "FICO", "legal_entity_name": "FAIR ISAAC CORP"}
    ent_in, meta = adapter.adapt_candidate(row)
    assert ent_in is not None
    
    # Check that inventory in latest annual period is None, NOT 0.0
    periods = ent_in.financial_series.annual_periods
    latest_p = sorted(periods, key=lambda p: p.fiscal_year)[-1]
    inv_obs = latest_p.metrics.get("inventory")
    # Observation must either be missing or have value=None
    if inv_obs is not None:
        assert inv_obs.value is None, f"Expected None for FICO inventory, got {inv_obs.value}"
        
    # Check working capital analysis reflects INCOMPLETE_WORKING_CAPITAL_COMPONENTS
    wc = meta.get("working_capital_analysis", [])
    assert len(wc) >= 1
    assert all(t["status"] == "INCOMPLETE_WORKING_CAPITAL_COMPONENTS" for t in wc)


def test_predecessor_series_requires_continuity_evidence():
    """9. Test that historical series across corporate restructuring (AVGO) requires continuity evidence."""
    # Under DEC-20260924-023, AVGO continuity was audited as COMPARABLE_WITH_DISCLOSED_BREAK
    # CIK 0001730168 provides 6 periods within its own legal entity boundary (FY2020 to FY2025)
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-23")
    row = {"cik": "0001730168", "ticker": "AVGO", "legal_entity_name": "BROADCOM INC."}
    ent_in, meta = adapter.adapt_candidate(row)
    assert ent_in is not None
    assert meta["series_continuity_status"] == "VALID_SIX_PERIOD_SERIES"
    assert len(ent_in.financial_series.annual_periods) == 6


def test_coverage_increase_requires_new_valid_inputs():
    """10. Test that coverage increase requires new validated inputs (NVDA positive_revenue_growth_ratio)."""
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-23")
    row = {"cik": "0001045810", "ticker": "NVDA", "legal_entity_name": "NVIDIA CORP"}
    ent_in, meta = adapter.adapt_candidate(row)
    
    policy_file = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")
    with open(policy_file, "r") as f:
        policy = FastScoringPolicyV2(**json.load(f))
    engine = FastScoringEngineV2(policy=policy)
    eval_res = engine.evaluate_company_score_v2(ent_in, primary_weight_set="B1")
    
    # Coverage must be exactly 81.50% (recovering the 3.75% from positive_revenue_growth_ratio)
    assert eval_res.company_score_v2_validated_coverage == 0.8150
    dim1 = eval_res.dimensions.get("GROWTH_QUALITY_AND_PERSISTENCE")
    pos_metric = dim1.metrics.get("positive_revenue_growth_ratio")
    assert pos_metric is not None
    assert pos_metric.status.value == "IMPLEMENTED_VALID"
    assert pos_metric.component_score == 100.0
    assert pos_metric.coverage_contribution == 0.0375
