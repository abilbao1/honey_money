import pytest
from src.screening.fast_metrics import (
    FastMetricPackV1,
    FastMetricItem,
    calculate_elapsed_years,
    calculate_cagr,
    calculate_fast_metrics,
)

class MockPeriodMetric:
    def __init__(self, val):
        self.value = val

class MockAnnualPeriod:
    def __init__(self, year, end_date, rev, gp=None, cfo=None, op=None, shares=None, sbc=None, int_exp=None):
        self.fiscal_year = year
        self.period_end_date = end_date
        self.metrics = {
            "revenue": MockPeriodMetric(rev),
            "gross_profit": MockPeriodMetric(gp),
            "cfo": MockPeriodMetric(cfo),
            "operating_income": MockPeriodMetric(op),
            "diluted_shares": MockPeriodMetric(shares),
            "sbc": MockPeriodMetric(sbc),
            "interest_expense": MockPeriodMetric(int_exp),
        }

class MockFinancialSeries:
    def __init__(self, periods):
        self.annual_periods = periods


def test_elapsed_years_exact_calendar():
    # 5 full years with leap year
    d0 = "2020-01-01"
    d1 = "2025-01-01"
    ey = calculate_elapsed_years(d0, d1)
    assert 4.99 < ey < 5.01


def test_calculate_cagr_null_not_zero():
    # Null start value must yield null, not 0
    val, status, limits = calculate_cagr(None, 100.0, 5.0)
    assert val is None
    assert status == "INSUFFICIENT_DATA"

    # Negative base must yield null, not 0
    val, status, limits = calculate_cagr(-50.0, 100.0, 5.0)
    assert val is None
    assert status == "NEGATIVE_BASE"


def test_calculate_cagr_math():
    # 100 to 200 in 5 years => 2^(1/5) - 1 ~ 14.87%
    val, status, limits = calculate_cagr(100.0, 200.0, 5.0)
    assert val is not None
    assert status == "AVAILABLE"
    assert round(val, 4) == round(2.0 ** (1 / 5.0) - 1.0, 4)


def test_fast_metric_pack_null_preservation_and_cv():
    periods = [
        MockAnnualPeriod(2020, "2020-12-31", 100.0, 50.0, 20.0, 15.0, 10.0, 2.0, 1.0),
        MockAnnualPeriod(2021, "2021-12-31", 120.0, 60.0, 25.0, 18.0, 10.2, 2.5, 1.0),
        MockAnnualPeriod(2022, "2022-12-31", 140.0, 70.0, 30.0, 22.0, 10.4, 3.0, 1.0),
        MockAnnualPeriod(2023, "2023-12-31", 160.0, 80.0, 35.0, 25.0, 10.5, 3.5, 1.0),
        MockAnnualPeriod(2024, "2024-12-31", 180.0, 90.0, 40.0, 30.0, 10.6, 4.0, 0.0),
    ]
    fin = MockFinancialSeries(periods)
    market_data = {"market_cap": 1000.0, "base_fcff": 50.0, "net_debt": 100.0}

    pack = calculate_fast_metrics(
        ticker="TEST",
        cik="0001234567",
        legal_name="Test Corp",
        financial_series=fin,
        market_data=market_data,
        capital_structure={"net_debt": 100.0},
    )

    # Invariants
    assert pack.ticker == "TEST"
    assert pack.metrics["revenue_cagr"].value is not None
    assert pack.metrics["gross_margin_trend"].value == pytest.approx(0.0, abs=1e-9)  # constant 50 % margin
    assert pack.metrics["revenue_per_diluted_share_cagr"].value is not None
    assert pack.metrics["positive_revenue_growth_ratio"].value == 1.0  # all positive
    assert pack.metrics["maximum_revenue_drawdown"].value == 0.0  # monotonic growth

    # roic strictly null
    assert pack.metrics["roic"].value is None
    assert pack.metrics["roic"].availability_status == "INSUFFICIENT_DATA"

    # current_ratio strictly null
    assert pack.metrics["current_ratio"].value is None

    # interest coverage with zero interest expense in last year: must be None
    assert pack.metrics["interest_coverage"].value is None
    assert pack.metrics["interest_coverage"].availability_status in (
        "NOT_APPLICABLE_CERTIFIED_DEBT_FREE",
        "STANDARD_RATIO_NOT_MEANINGFUL_NET_FINANCIAL_INCOME",
        "UNRELIABLE_ZERO_DENOMINATOR",
    )

    # Determinism: same input produces identical metrics
    pack2 = calculate_fast_metrics(
        ticker="TEST",
        cik="0001234567",
        legal_name="Test Corp",
        financial_series=fin,
        market_data=market_data,
        capital_structure={"net_debt": 100.0},
    )
    assert pack.model_dump(exclude={"generated_at"}) == pack2.model_dump(exclude={"generated_at"})
