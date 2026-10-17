import pytest
from src.stage1.filter_engine import FilterEngine
from src.stage1.config.strategies import get_strategy, StrategyConfig, FilterRule, Operator
from src.stage1.models import Candidate, MetricsTTM, GateStatus

def test_invalid_strategy():
    with pytest.raises(ValueError):
        get_strategy("invalid_strat")

def test_config_required_concepts():
    strat = get_strategy("mid-large")
    concepts = strat.get_required_concepts()
    assert "revenue" in concepts
    assert "stockholders_equity" in concepts
    assert len(concepts) > 5

def test_null_values_handling():
    # If a required field is None, it should fail gracefully according to the rule
    strat = get_strategy("mid-large")
    engine = FilterEngine(strat)
    
    cand = Candidate(ticker="NULL", company_name="Null", market_cap=5_000_000_000, cik="123")
    m = MetricsTTM(ticker="NULL", market_cap=5_000_000_000)
    
    # revenue_growth_yoy is None, should fail
    res = engine.evaluate(cand, m)
    assert not res.passed_fundamental_filter
    assert res.failure_type == "ECONOMIC"
    assert "Rev Growth" in res.failure_reasons[0]

def test_small_cap_strategy():
    strat = get_strategy("small-cap")
    engine = FilterEngine(strat)
    
    cand = Candidate(ticker="SML", company_name="Small", market_cap=500_000_000, cik="123")
    m = MetricsTTM(ticker="SML", market_cap=500_000_000)
    
    # Needs gate statuses to pass
    m.revenue_gate_status = GateStatus.PASS
    m.dilution_gate_status = GateStatus.PASS
    m.solvency_gate_status = GateStatus.PASS
    
    res = engine.evaluate(cand, m)
    assert res.passed_fundamental_filter

def test_mid_large_required_concepts_completeness():
    """
    Regression test: Ensures that all accounting concepts needed by calculate_edgar_metrics
    for mid-large rules are explicitly declared in the strategy configuration.
    Specifically checks for concepts that caused the ROIC-WACC spread regression (operating_income, etc.)
    and capex.
    """
    strat = get_strategy("mid-large")
    concepts = set(strat.get_required_concepts())
    
    essential_concepts = [
        "shares_outstanding_point_in_time",
        "revenue",
        "shares_diluted_weighted_avg",
        "shares_basic_weighted_avg",
        "operating_cash_flow",
        "capex",
        "operating_income",
        "income_tax_expense",
        "income_before_tax",
        "total_assets",
        "cash_and_equivalents",
        "short_term_investments",
        "total_current_liabilities",
        "short_term_debt",
        "long_term_debt",
        "finance_lease_liability",
        "interest_expense"
    ]
    
    missing = [c for c in essential_concepts if c not in concepts]
    assert not missing, f"Strategy 'mid-large' is missing essential concepts required for gate calculations: {missing}"

def test_small_cap_required_concepts_completeness():
    """
    Regression test: Ensures essential concepts for small-cap solvency and dilution gates are declared.
    """
    strat = get_strategy("small")
    concepts = set(strat.get_required_concepts())
    
    essential_concepts = [
        "shares_outstanding_point_in_time",
        "revenue",
        "shares_diluted_weighted_avg",
        "operating_income",
        "depreciation_and_amortization",
        "cash_and_equivalents",
        "short_term_debt",
        "long_term_debt",
        "operating_cash_flow",
        "capex"
    ]
    missing = [c for c in essential_concepts if c not in concepts]
    assert not missing, f"Strategy 'small' is missing essential concepts: {missing}"

def test_roic_wacc_spread_calculation_with_partial_concepts():
    """
    Regression test: Simulates partial concept extraction for a company and verifies
    that roic_wacc_spread does not collapse to -9% due to missing operating_income.
    """
    from src.stage1.metrics import calculate_edgar_metrics
    from src.stage1.config.settings import settings
    
    strat = get_strategy("mid-large")
    req = strat.get_required_concepts()
    
    # Minimal facts for a profitable company with 4 quarters of flow data
    q_dates = [
        ("2024-09-30", "2024-07-01"),
        ("2024-06-30", "2024-04-01"),
        ("2024-03-31", "2024-01-01"),
        ("2023-12-31", "2023-10-01")
    ]
    partial_data = {
        "quarterly": {
            "operating_income": [{"end": end, "start": start, "val": 2000.0, "days": 91} for end, start in q_dates],
            "income_tax_expense": [{"end": end, "start": start, "val": 300.0, "days": 91} for end, start in q_dates],
            "income_before_tax": [{"end": end, "start": start, "val": 2000.0, "days": 91} for end, start in q_dates],
            "total_assets": [{"end": "2024-09-30", "val": 15000.0}],
            "cash_and_equivalents": [{"end": "2024-09-30", "val": 2000.0}],
            "short_term_investments": [{"end": "2024-09-30", "val": 1000.0}],
            "total_current_liabilities": [{"end": "2024-09-30", "val": 3000.0}],
            "short_term_debt": [{"end": "2024-09-30", "val": 500.0}],
            "shares_outstanding_point_in_time": [{"end": "2024-09-30", "val": 100.0}]
        },
        "annual": {}
    }
    
    # Ensure all used concept names are in req
    for c in partial_data["quarterly"]:
        assert c in req, f"Concept '{c}' must be in required_concepts!"
        
    metrics = calculate_edgar_metrics("TEST", partial_data, {"price": 100.0})
    assert metrics.roic is not None
    assert metrics.roic > 0.0, f"Expected positive ROIC, got {metrics.roic}"
    assert metrics.roic_wacc_spread is not None
    assert metrics.roic_wacc_spread > 0.0, f"Expected positive ROIC-WACC spread, got {metrics.roic_wacc_spread}"

