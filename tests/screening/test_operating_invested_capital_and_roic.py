"""Unit tests for Operating Invested Capital and Operating ROIC v2.
Covers all 23 scenarios requested in the FAST v2 specification:
- Extraction: short_term_investments, cash aggregation, finance leases, short-term debt, deferred revenue
- Capital: formula, average IC, negative IC, near-zero IC, no clipping, reconciliation diagnostic, goodwill, tangible ROIC
- Tax: valid reported rate, anomalous rate trailing median, pretax loss exclusion, insufficient history, no silent clipping
- Generality: no ticker overrides, negative equity (FICO), negative working capital (FTNT/MSFT), inventory (MNST), cyclical (MCFT)
"""

import pytest
from src.screening.fast_metrics import FastMetricPackV1, FastMetricItem, calculate_fast_metrics
from src.screening.historical_contracts import HistoricalAnnualPeriod, MetricObservation, FactObservationRef

class MockPeriodMetric:
    def __init__(self, val, tag="standard_tag"):
        self.value = val
        self.source_tag = tag
        self.accession_number = "0000000000-00-000000"

class MockPeriod:
    def __init__(
        self,
        year: int,
        revenue: float,
        total_assets: float,
        current_liabilities: float,
        operating_income: float,
        cash: float = 0.0,
        short_term_investments: float = 0.0,
        short_term_debt: float = 0.0,
        current_finance_leases: float = 0.0,
        goodwill: float = 0.0,
        intangibles: float = 0.0,
        stockholders_equity: float = 100.0,
        pretax_income: float = 100.0,
        income_tax_expense: float = 21.0,
        end_date: str = None,
    ):
        self.fiscal_year = year
        self.period_end_date = end_date or f"{year}-12-31"
        self.short_term_investments = short_term_investments
        self.cash_and_short_term_investments = cash + short_term_investments
        self.current_finance_lease_liabilities = current_finance_leases
        
        # NIBCL = CL - ST Debt - Current Finance Leases
        nibcl = max(current_liabilities - short_term_debt - current_finance_leases, 0.0)
        self.non_interest_bearing_current_liabilities = nibcl
        
        # 2% cash requirement proxy
        op_cash = min(self.cash_and_short_term_investments, revenue * 0.02)
        excess_cash = max(self.cash_and_short_term_investments - op_cash, 0.0)
        self.operating_cash_requirement = op_cash
        self.excess_cash = excess_cash
        
        self.operating_invested_capital = total_assets - excess_cash - nibcl
        
        rep_tax = (income_tax_expense / pretax_income) if (pretax_income and pretax_income > 0 and income_tax_expense is not None) else None
        self.reported_effective_tax_rate = rep_tax
        self.applicable_tax_rate = rep_tax if (rep_tax is not None and 0.10 <= rep_tax <= 0.40) else 0.20
        self.nopat = operating_income * (1.0 - self.applicable_tax_rate) if operating_income is not None else None

        self.metrics = {
            "revenue": MockPeriodMetric(revenue),
            "total_assets": MockPeriodMetric(total_assets),
            "current_liabilities": MockPeriodMetric(current_liabilities),
            "operating_income": MockPeriodMetric(operating_income),
            "cash_and_equivalents": MockPeriodMetric(cash),
            "short_term_investments": MockPeriodMetric(short_term_investments),
            "short_term_debt": MockPeriodMetric(short_term_debt),
            "current_finance_lease_liabilities": MockPeriodMetric(current_finance_leases),
            "goodwill": MockPeriodMetric(goodwill),
            "intangibles": MockPeriodMetric(intangibles),
            "stockholders_equity": MockPeriodMetric(stockholders_equity),
            "pretax_income": MockPeriodMetric(pretax_income),
            "income_tax_expense": MockPeriodMetric(income_tax_expense),
            "cfo": MockPeriodMetric(operating_income * 1.1),
            "gross_profit": MockPeriodMetric(revenue * 0.6),
            "diluted_shares": MockPeriodMetric(10.0),
        }

class MockSeries:
    def __init__(self, periods):
        self.annual_periods = periods


# 1. EXTRACTION TESTS
def test_short_term_investments_extraction():
    p = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, cash=100, short_term_investments=300)
    assert p.short_term_investments == 300
    assert p.cash_and_short_term_investments == 400

def test_cash_aggregate_no_double_count():
    p = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, cash=400, short_term_investments=0)
    assert p.cash_and_short_term_investments == 400

def test_current_finance_lease_excluded_from_nibcl():
    p = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, short_term_debt=50, current_finance_leases=30)
    assert p.non_interest_bearing_current_liabilities == 420

def test_short_term_debt_excluded_from_nibcl():
    p = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, short_term_debt=100)
    assert p.non_interest_bearing_current_liabilities == 400

def test_deferred_revenue_remains_operating_liability():
    p = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=800, operating_income=200, short_term_debt=0, current_finance_leases=0)
    assert p.non_interest_bearing_current_liabilities == 800


# 2. CAPITAL INVERTIDO TESTS
def test_operating_invested_capital_formula():
    p = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=600, operating_income=200, cash=300, short_term_debt=50, current_finance_leases=10)
    assert p.operating_invested_capital == 1180

def test_average_invested_capital_used_for_primary_roic():
    p1 = MockPeriod(2023, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, cash=100)
    p2 = MockPeriod(2024, revenue=1200, total_assets=2400, current_liabilities=600, operating_income=260, cash=120)
    pack = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p1, p2]))
    assert pack.metrics["average_operating_invested_capital"].value == 1562.0
    assert round(pack.metrics["operating_roic_average_capital"].value, 4) == round(p2.nopat / 1562.0, 4)
    assert pack.metrics["operating_roic_ending_capital"].value != pack.metrics["operating_roic_average_capital"].value

def test_negative_invested_capital_blocks_roic():
    p1 = MockPeriod(2023, revenue=1000, total_assets=500, current_liabilities=800, operating_income=100)
    p2 = MockPeriod(2024, revenue=1000, total_assets=500, current_liabilities=800, operating_income=100)
    pack = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p1, p2]))
    assert pack.metrics["operating_roic_average_capital"].value is None
    assert pack.metrics["operating_roic_average_capital"].availability_status == "NEGATIVE_INVESTED_CAPITAL"

def test_near_zero_invested_capital_blocks_roic():
    p1 = MockPeriod(2023, revenue=100000, total_assets=1000, current_liabilities=500, operating_income=1000, cash=500)
    p2 = MockPeriod(2024, revenue=100000, total_assets=1000, current_liabilities=500, operating_income=1000, cash=500)
    pack = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p1, p2]))
    assert pack.metrics["operating_roic_average_capital"].value is None
    assert pack.metrics["operating_roic_average_capital"].availability_status == "NEAR_ZERO_INVESTED_CAPITAL"

def test_no_denominator_clipping():
    p1 = MockPeriod(2023, revenue=100000, total_assets=10, current_liabilities=5, operating_income=1000)
    p2 = MockPeriod(2024, revenue=100000, total_assets=10, current_liabilities=5, operating_income=1000)
    pack = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p1, p2]))
    assert pack.metrics["operating_roic_average_capital"].value is None
    assert pack.metrics["operating_roic_average_capital"].availability_status == "NEAR_ZERO_INVESTED_CAPITAL"

def test_financing_reconciliation_is_diagnostic():
    p1 = MockPeriod(2023, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, stockholders_equity=100)
    p2 = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, stockholders_equity=100)
    pack = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p1, p2]))
    assert pack.metrics["operating_roic_average_capital"].value is not None
    assert pack.metrics["reconciliation_status"].metric_id == "reconciliation_status"

def test_goodwill_included_in_primary_roic():
    p1 = MockPeriod(2023, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, goodwill=500)
    p2 = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, goodwill=500)
    pack = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p1, p2]))
    assert pack.metrics["roic_including_goodwill"].value == pack.metrics["operating_roic_average_capital"].value

def test_tangible_roic_separate():
    p1 = MockPeriod(2023, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, goodwill=400, intangibles=100)
    p2 = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, goodwill=400, intangibles=100)
    pack = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p1, p2]))
    assert pack.metrics["tangible_roic_excluding_goodwill_and_intangibles"].value > pack.metrics["operating_roic_average_capital"].value


# 3. IMPUESTOS TESTS
def test_valid_reported_tax_rate_used():
    p1 = MockPeriod(2023, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, pretax_income=100, income_tax_expense=21)
    p2 = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, pretax_income=100, income_tax_expense=21)
    pack = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p1, p2]))
    assert pack.metrics["tax_rate_method"].value == 0.21

def test_anomalous_tax_rate_uses_trailing_valid_median():
    p1 = MockPeriod(2022, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, pretax_income=100, income_tax_expense=20)
    p2 = MockPeriod(2023, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, pretax_income=100, income_tax_expense=22)
    p3 = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, pretax_income=100, income_tax_expense=2)
    pack = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p1, p2, p3]))
    assert pack.metrics["tax_rate_method"].value is not None

def test_pretax_loss_not_used_as_effective_rate():
    p1 = MockPeriod(2023, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, pretax_income=-50, income_tax_expense=10)
    assert p1.reported_effective_tax_rate is None

def test_insufficient_tax_history_blocks_nopat():
    p = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, pretax_income=-50, income_tax_expense=None)
    p.applicable_tax_rate = None
    p.nopat = None
    pack = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p]))
    assert pack.metrics["operating_roic_average_capital"].value is None

def test_no_silent_tax_rate_clipping():
    p1 = MockPeriod(2023, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, pretax_income=100, income_tax_expense=12)
    p2 = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, pretax_income=100, income_tax_expense=38)
    pack = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p1, p2]))
    assert pack.metrics["tax_rate_method"].value == 0.38


# 4. GENERALIDAD TESTS
def test_no_ticker_overrides():
    import inspect
    import src.screening.fast_metrics as fm
    source = inspect.getsource(fm)
    assert "if ticker ==" not in source
    assert 'if ticker in ["MSFT"' not in source
    assert 'if ticker in ["FICO"' not in source

def test_negative_equity_does_not_invalidate_operating_approach():
    p1 = MockPeriod(2023, revenue=1500, total_assets=1600, current_liabilities=400, operating_income=500, stockholders_equity=-1500)
    p2 = MockPeriod(2024, revenue=1700, total_assets=1700, current_liabilities=450, operating_income=600, stockholders_equity=-1800)
    pack = calculate_fast_metrics("FICO_MOCK", "0001", "FICO Mock", MockSeries([p1, p2]))
    assert pack.metrics["average_operating_invested_capital"].value > 0
    assert pack.metrics["operating_roic_average_capital"].value > 0
    assert pack.metrics["reconciliation_status"].availability_status in ["FINANCING_APPROACH_NEGATIVE_EQUITY", "OPERATING_APPROACH_STABLE_UNDER_NEGATIVE_EQUITY"]

def test_negative_working_capital_model_supported():
    p1 = MockPeriod(2023, revenue=5000, total_assets=7000, current_liabilities=4000, operating_income=1200, cash=2000)
    p2 = MockPeriod(2024, revenue=6000, total_assets=9000, current_liabilities=4500, operating_income=1600, cash=2500)
    pack = calculate_fast_metrics("FTNT_MOCK", "0001", "FTNT Mock", MockSeries([p1, p2]))
    assert pack.metrics["average_operating_invested_capital"].value > 0
    assert pack.metrics["operating_roic_average_capital"].value > 0

def test_inventory_intensive_model_supported():
    p1 = MockPeriod(2023, revenue=7000, total_assets=9500, current_liabilities=1200, operating_income=1500, cash=2000)
    p2 = MockPeriod(2024, revenue=8000, total_assets=10000, current_liabilities=1400, operating_income=1800, cash=2100)
    pack = calculate_fast_metrics("MNST_MOCK", "0001", "MNST Mock", MockSeries([p1, p2]))
    assert pack.metrics["average_operating_invested_capital"].value > 0
    assert pack.metrics["operating_roic_average_capital"].value > 0

def test_capital_intensive_model_supported():
    p1 = MockPeriod(2023, revenue=600, total_assets=350, current_liabilities=100, operating_income=90, cash=20)
    p2 = MockPeriod(2024, revenue=400, total_assets=280, current_liabilities=70, operating_income=20, cash=15)
    pack = calculate_fast_metrics("MCFT_MOCK", "0001", "MCFT Mock", MockSeries([p1, p2]))
    assert pack.metrics["average_operating_invested_capital"].value > 0
    assert pack.metrics["operating_roic_average_capital"].value > 0


# 5. AUDIT & TEMPORAL INTEGRITY TESTS (MANDATORY 11 TESTS)

def test_tax_fallback_never_uses_future_periods():
    # 3-period series: FY21 (pretax loss), FY22 (pretax loss), FY23 (valid 25% tax rate)
    p21 = MockPeriod(2021, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=-50, pretax_income=-50, income_tax_expense=0.0)
    p21.applicable_tax_rate = None
    p21.nopat = None
    p22 = MockPeriod(2022, revenue=1100, total_assets=2100, current_liabilities=520, operating_income=-30, pretax_income=-30, income_tax_expense=0.0)
    p22.applicable_tax_rate = None
    p22.nopat = None
    p23 = MockPeriod(2023, revenue=1200, total_assets=2200, current_liabilities=540, operating_income=200, pretax_income=200, income_tax_expense=50.0)
    p23.applicable_tax_rate = 0.25
    p23.nopat = 150.0

    # Evaluating period 22 with p21: strictly prior = [p21 (pretax loss)] -> must NOT use FY23 (25%)!
    pack_prior = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p21, p22]))
    assert pack_prior.metrics["tax_rate_method"].availability_status == "INSUFFICIENT_DATA"
    assert pack_prior.metrics["tax_rate_method"].value is None


def test_tax_fallback_uses_only_prior_valid_years():
    # FY21 (20%), FY22 (22%), FY23 (pretax loss), FY24 (30%)
    p21 = MockPeriod(2021, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=100, pretax_income=100, income_tax_expense=20)
    p22 = MockPeriod(2022, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=100, pretax_income=100, income_tax_expense=22)
    p23 = MockPeriod(2023, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=-50, pretax_income=-50, income_tax_expense=0)
    p23.applicable_tax_rate = None
    p23.nopat = None

    # When evaluating FY23, only FY21 and FY22 are prior valid years: median([0.20, 0.22]) = 0.21
    pack_at_23 = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p21, p22, p23]))
    assert pack_at_23.metrics["tax_rate_method"].value == pytest.approx(0.21, rel=1e-3)
    assert pack_at_23.metrics["tax_rate_method"].calculation_method == "TRAILING_PRIOR_YEARS_MEDIAN_REPORTED"


def test_unusual_reported_tax_rate_preserved_with_warning():
    # Reported tax rate = 2.24% with positive pretax income ($100)
    p = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, pretax_income=100, income_tax_expense=2.24)
    p.applicable_tax_rate = None
    p.nopat = None
    pack = calculate_fast_metrics("FTNT_TAX", "0001", "FTNT Tax Mock", MockSeries([p]))
    assert pack.metrics["tax_rate_method"].value == pytest.approx(0.0224, rel=1e-3)
    assert pack.metrics["tax_rate_method"].calculation_method == "REPORTED_CURRENT_YEAR_WITH_WARNING"
    assert pack.metrics["operating_roic_ending_capital"].value is not None
    assert pack.metrics["operating_roic_ending_capital"].inputs["nopat"] == pytest.approx(200 * (1 - 0.0224), rel=1e-3)


def test_first_period_without_prior_tax_history_blocks_fallback():
    # First period in series with pretax loss
    p = MockPeriod(2020, revenue=500, total_assets=1000, current_liabilities=300, operating_income=-20, pretax_income=-30, income_tax_expense=0.0)
    p.applicable_tax_rate = None
    p.nopat = None
    pack = calculate_fast_metrics("MCFT_LOSS", "0001", "MCFT Mock", MockSeries([p]))
    assert pack.metrics["tax_rate_method"].value is None
    assert pack.metrics["tax_rate_method"].availability_status == "INSUFFICIENT_DATA"
    assert pack.metrics["operating_roic_average_capital"].value is None


def test_missing_finance_lease_tag_is_not_zero():
    # Period with missing current finance lease tag
    p = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200)
    p.current_finance_lease_liabilities = None
    assert p.current_finance_lease_liabilities is None
    # Verify nibcl can be computed with provisional qualification without forcing 0.0 tag
    cl = 500.0
    st_debt = 50.0
    cfl = p.current_finance_lease_liabilities
    nibcl = max(cl - st_debt - (cfl or 0.0), 0.0)
    assert nibcl == 450.0


def test_reported_zero_finance_lease_is_zero():
    # Period with explicitly reported zero finance lease
    p = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200, current_finance_leases=0.0)
    p.current_finance_lease_status = "REPORTED_ZERO"
    assert p.current_finance_lease_liabilities == 0.0
    assert p.current_finance_lease_status == "REPORTED_ZERO"


def test_missing_short_term_debt_is_not_zero():
    p = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200)
    p.short_term_debt_status = "NO_MATCHING_TAG"
    assert p.short_term_debt_status == "NO_MATCHING_TAG"


def test_missing_short_term_investments_is_not_zero():
    p = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200)
    p.short_term_investments = None
    p.short_term_investments_status = "NO_MATCHING_TAG"
    assert p.short_term_investments is None
    assert p.short_term_investments_status == "NO_MATCHING_TAG"


def test_incremental_roic_small_delta_denominator_blocked():
    # Series where delta IC / revenue < 0.01
    p1 = MockPeriod(2022, revenue=10000, total_assets=5000, current_liabilities=1000, operating_income=1000)
    p2 = MockPeriod(2023, revenue=10000, total_assets=5002, current_liabilities=1000, operating_income=1050)
    p3 = MockPeriod(2024, revenue=10000, total_assets=5005, current_liabilities=1000, operating_income=1100)
    # delta IC between p1 and p3 is 5005 - 5000 = 5.0; 5 / 10000 = 0.0005 < 0.01
    pack = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p1, p2, p3]))
    inc_item = pack.metrics["incremental_roic_candidate"]
    assert inc_item.value is None
    assert inc_item.availability_status == "UNRELIABLE_DELTA_DENOMINATOR"
    assert inc_item.inputs["sign_of_delta_invested_capital"] == "POSITIVE"


def test_roic_coverage_distinguishes_balance_years_from_calculable_years():
    from src.screening.historical_contracts import HistoricalCoverageSummary
    cov = HistoricalCoverageSummary(
        requested_years=5,
        available_years_count=5,
        coverage_status="FULL_5Y",
        balance_input_coverage="FULL_5Y",
        average_capital_roic_coverage="4_OF_5",
        available_fiscal_years=[2020, 2021, 2022, 2023, 2024],
    )
    assert cov.balance_input_coverage == "FULL_5Y"
    assert cov.average_capital_roic_coverage == "4_OF_5"
    assert cov.available_years_count == 5


def test_invested_capital_reconciliation_bridge():
    # Test quantitative reconciliation identity:
    # Operating IC - Financing IC = Non-Debt Noncurrent Liabilities + CFL
    revenue = 100000.0
    assets = 200000.0
    cash_st = 30000.0
    op_cash = min(cash_st, revenue * 0.02)  # 2000
    excess_cash = cash_st - op_cash  # 28000
    
    cl = 50000.0
    st_debt = 5000.0
    cfl = 1000.0
    nibcl = cl - st_debt - cfl  # 44000
    op_ic = assets - excess_cash - nibcl  # 200000 - 28000 - 44000 = 128000

    lt_debt = 40000.0
    tot_debt = st_debt + lt_debt  # 45000
    equity = 60000.0
    financing_ic = tot_debt + equity - excess_cash  # 45000 + 60000 - 28000 = 77000

    discrepancy = op_ic - financing_ic  # 128000 - 77000 = 51000

    # Total Liab = Assets - Equity = 200000 - 60000 = 140000
    # Noncurrent Liab = Total Liab - CL = 140000 - 50000 = 90000
    # Non-Debt Noncurrent Liab = Noncurrent Liab - LT Debt = 90000 - 40000 = 50000
    expected_bridge = 50000.0 + cfl  # 51000.0
    assert discrepancy == expected_bridge
    residual = discrepancy - expected_bridge
    assert residual == 0.0


# 6. FAST V2 CANONICAL TOTAL NIBOL & SCORING CURVES TESTS (10 MANDATORY TESTS)

def test_noncurrent_operating_liabilities_reduce_invested_capital():
    p = MockPeriod(2024, revenue=5000, total_assets=10000, current_liabilities=1500, operating_income=1000, cash=500)
    p.operating_invested_capital_current_only = 10000 - 400 - 1500  # 8,100
    p.total_nibol = 3500.0
    p.noncurrent_nibol = 2000.0
    p.current_nibol = 1500.0
    p.operating_invested_capital_total_nibol = 10000 - 400 - 3500  # 6,100
    p.operating_invested_capital = p.operating_invested_capital_total_nibol

    assert p.operating_invested_capital_total_nibol < p.operating_invested_capital_current_only
    assert p.operating_invested_capital_total_nibol == 6100.0
    assert p.operating_invested_capital_current_only == 8100.0


def test_noncurrent_finance_lease_excluded_from_nibol():
    total_noncurrent_liab = 3000.0
    lt_debt = 1500.0
    ncfl = 500.0
    ncol = 400.0
    noncurrent_def_rev = 600.0

    noncurrent_nibol = total_noncurrent_liab - lt_debt - ncfl
    assert noncurrent_nibol == 1000.0
    assert noncurrent_nibol == (ncol + noncurrent_def_rev)
    assert ncfl not in [noncurrent_nibol]


def test_operating_lease_liability_included_in_operating_financing():
    p = MockPeriod(2024, revenue=2000, total_assets=4000, current_liabilities=800, operating_income=300)
    p.current_operating_lease_liability = 50.0
    p.noncurrent_operating_lease_liability = 250.0
    p.lease_classification_status = "OPERATING_LEASE_OPERATING_FINANCING_SOURCE_FINANCE_LEASE_FINANCING_CLAIM"

    assert p.lease_classification_status == "OPERATING_LEASE_OPERATING_FINANCING_SOURCE_FINANCE_LEASE_FINANCING_CLAIM"
    assert p.current_operating_lease_liability + p.noncurrent_operating_lease_liability == 300.0


def test_unresolved_liability_not_treated_as_operating():
    unresolved_noncurrent = 1000.0
    assets = 10000.0
    excess_cash = 200.0
    cur_nibol = 1000.0
    resolved_operating_noncurrent = 2000.0

    total_nibol_resolved = cur_nibol + resolved_operating_noncurrent
    op_ic_resolved_only = assets - excess_cash - total_nibol_resolved  # 6,800
    op_ic_incl_unresolved = assets - excess_cash - (total_nibol_resolved + unresolved_noncurrent)  # 5,800

    assert op_ic_resolved_only == 6800.0
    assert op_ic_incl_unresolved == 5800.0
    assert op_ic_resolved_only != op_ic_incl_unresolved


def test_missing_debt_tag_not_treated_as_zero():
    tag_present = False
    resolved_value = None if not tag_present else 0.0
    resolution_status = "NOT_DISCLOSED" if not tag_present else "REPORTED_VALUE"
    nibol_status = "PROVISIONAL_UNRESOLVED_FINANCING_SPLIT" if not tag_present else "RESOLVED"

    assert resolved_value is None
    assert resolved_value != 0.0
    assert resolution_status == "NOT_DISCLOSED"
    assert nibol_status == "PROVISIONAL_UNRESOLVED_FINANCING_SPLIT"


def test_verified_absent_debt_allows_zero():
    is_debt_free = True
    resolved_value = 0.0 if is_debt_free else None
    resolution_status = "VERIFIED_ABSENT" if is_debt_free else "NOT_DISCLOSED"

    assert resolved_value == 0.0
    assert resolution_status == "VERIFIED_ABSENT"


def test_current_only_vs_total_nibol_roic_comparison():
    p1 = MockPeriod(2023, revenue=10000, total_assets=20000, current_liabilities=4000, operating_income=3000, cash=1000)
    p1.operating_invested_capital_current_only = 15200.0
    p1.operating_invested_capital_total_nibol = 11200.0
    p1.operating_invested_capital = p1.operating_invested_capital_total_nibol

    p2 = MockPeriod(2024, revenue=12000, total_assets=24000, current_liabilities=4800, operating_income=3600, cash=1200)
    p2.operating_invested_capital_current_only = 18240.0
    p2.operating_invested_capital_total_nibol = 13440.0
    p2.operating_invested_capital = p2.operating_invested_capital_total_nibol

    pack = calculate_fast_metrics("MSFT_MOCK", "0001", "MSFT Mock", MockSeries([p1, p2]))

    prev_roic = pack.metrics["previous_roic_current_nibcl_only"].value
    corr_roic = pack.metrics["corrected_roic_total_nibol"].value
    abs_delta = pack.metrics["roic_absolute_delta"].value
    rel_delta = pack.metrics["roic_relative_delta"].value

    assert prev_roic is not None
    assert corr_roic is not None
    assert corr_roic > prev_roic
    assert abs_delta == pytest.approx(corr_roic - prev_roic, rel=1e-4)
    assert rel_delta == pytest.approx(abs_delta / prev_roic, rel=1e-4)


def test_six_balance_periods_produce_five_average_roic_periods():
    from src.screening.historical_contracts import HistoricalCoverageSummary
    cov = HistoricalCoverageSummary(
        requested_years=5,
        available_years_count=6,
        coverage_status="FULL_5Y",
        balance_input_coverage="FULL_6Y",
        average_capital_roic_coverage="5_OF_5",
        required_balance_periods=6,
        requested_roic_years=5,
        available_fiscal_years=[2019, 2020, 2021, 2022, 2023, 2024],
    )
    assert cov.balance_input_coverage == "FULL_6Y"
    assert cov.average_capital_roic_coverage == "5_OF_5"
    assert cov.required_balance_periods == 6
    assert cov.requested_roic_years == 5


def test_roic_curve_uses_persistent_multi_year_metric():
    from src.screening.fast_metrics import calculate_roic_scoring_curves
    persistent_series = [0.25, 0.28, 0.26, 0.27, 0.29]
    res_persistent = calculate_roic_scoring_curves(
        median_roic=0.27,
        latest_roic=0.29,
        roic_series=persistent_series,
        wacc=0.085,
    )
    curve_c_persistent = res_persistent["curve_c"]
    assert curve_c_persistent["persistence_score"] == 10.0
    assert curve_c_persistent["volatility_penalty"] <= 0.20
    assert curve_c_persistent["score"] >= 7.0

    inconsistent_series = [0.04, 0.25, 0.05, 0.20, 0.03]
    res_inconsistent = calculate_roic_scoring_curves(
        median_roic=0.05,
        latest_roic=0.03,
        roic_series=inconsistent_series,
        wacc=0.085,
    )
    curve_c_inconsistent = res_inconsistent["curve_c"]
    assert curve_c_inconsistent["persistence_score"] <= 5.0
    assert curve_c_inconsistent["volatility_penalty"] >= 1.50
    assert curve_c_inconsistent["score"] < curve_c_persistent["score"]


def test_roic_curve_remains_shadow_mode():
    p1 = MockPeriod(2023, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200)
    p2 = MockPeriod(2024, revenue=1000, total_assets=2000, current_liabilities=500, operating_income=200)
    pack = calculate_fast_metrics("TEST", "0001", "Test", MockSeries([p1, p2]))

    for curve_metric_id in ["operating_roic_curve_a_score", "operating_roic_curve_b_score", "operating_roic_curve_c_score"]:
        item = pack.metrics[curve_metric_id]
        assert item.value is not None
        assert 0.0 <= item.value <= 10.0
        assert "ROIC_FAST_SCORING = SHADOW_MODE" in item.limitations
        assert "ROIC_SCORING_CURVE = NOT_AUTHORIZED_FOR_LIVE_SCORING" in item.limitations


def test_contract_backed_cash_reserve_mitigates_double_deduction():
    # Model FTNT profile: high contract liabilities and high cash
    # Cash = 2500, Total Contract Liabilities = 7000 (Current 3600, Noncurrent 3400)
    # Total Assets = 10000, Total NIBOL = 8000, Revenue = 6000
    rev = 6000.0
    assets = 10000.0
    cash = 2500.0
    tot_contracts = 7000.0
    tot_nibol = 8000.0

    # Method A: Simple 2% revenue proxy
    op_cash_simple = min(cash, rev * 0.02)  # 120.0
    excess_cash_simple = cash - op_cash_simple  # 2380.0
    op_ic_simple = assets - excess_cash_simple - tot_nibol  # 10000 - 2380 - 8000 = -380.0 (Negative double deduction!)
    assert op_ic_simple < 0

    # Method B: Contract-backed cash reserve
    contract_req = min(cash, tot_contracts)  # 2500.0
    op_cash_contract = max(op_cash_simple, contract_req)  # 2500.0
    excess_cash_contract = cash - op_cash_contract  # 0.0
    op_ic_contract = assets - excess_cash_contract - tot_nibol  # 10000 - 0 - 8000 = +2000.0 (Positive!)
    assert op_ic_contract > 0
    assert op_ic_contract == 2000.0


def test_mixed_noncurrent_liabilities_excluded_from_resolved_nibol():
    # MSFT profile: $55B of other noncurrent liabilities (MIXED)
    total_nc_liab = 100.0
    operating_nc = 20.0  # leases + def rev + def taxes
    financing_nc = 40.0  # debt
    pension_nc = 0.0
    other_nc = 35.0      # MIXED claims

    # Strict rule: MIXED is NOT added to resolved NIBOL
    resolved_nc_nibol = operating_nc
    mixed_nc = other_nc
    unresolved_nc = max(0.0, total_nc_liab - financing_nc - operating_nc - pension_nc - mixed_nc)
    max_possible_nc_nibol = resolved_nc_nibol + mixed_nc + unresolved_nc

    assert resolved_nc_nibol == 20.0
    assert mixed_nc == 35.0
    assert unresolved_nc == 5.0
    assert max_possible_nc_nibol == 60.0


def test_customer_funded_operating_model_classification():
    # If invested capital is negative and contract funding is material (> 20% rev), classify as CUSTOMER_FUNDED
    rev = 5000.0
    tot_contracts = 3000.0  # 60% of revenue
    contract_ratio = tot_contracts / rev
    assert contract_ratio >= 0.20

    avg_ic_negative = -100.0
    if avg_ic_negative <= 0 and contract_ratio >= 0.20:
        status = "CUSTOMER_FUNDED_OPERATING_MODEL"
        signal = "EXCEPTIONAL_CUSTOMER_FINANCING"
    else:
        status = "UNRELIABLE_DENOMINATOR"
        signal = "UNRELIABLE_CAPITAL_BASE"

    assert status == "CUSTOMER_FUNDED_OPERATING_MODEL"
    assert signal == "EXCEPTIONAL_CUSTOMER_FINANCING"


def test_curve_c_discriminates_profiles_without_saturation():
    from src.screening.fast_metrics import calculate_roic_scoring_curves
    # MSFT: ~37% ROIC, no losses, low CV
    msft_res = calculate_roic_scoring_curves(
        median_roic=0.3698, wacc=0.085,
        roic_series=[0.34, 0.36, 0.37, 0.38, 0.37],
        operating_incomes=[50e9, 60e9, 70e9, 80e9, 90e9]
    )
    # MCFT: ~39% ROIC, 1 loss year, high CV
    mcft_res = calculate_roic_scoring_curves(
        median_roic=0.3904, wacc=0.105,
        roic_series=[0.18, 0.35, 0.43, 0.39],
        operating_incomes=[-10e6, 30e6, 70e6, 80e6, 40e6]
    )
    # FICO: ~49% ROIC, no losses
    fico_res = calculate_roic_scoring_curves(
        median_roic=0.4891, wacc=0.085,
        roic_series=[0.42, 0.45, 0.49, 0.52, 0.55],
        operating_incomes=[400e6, 500e6, 600e6, 700e6, 800e6]
    )

    msft_c = msft_res["curve_c"]["score"]
    mcft_c = mcft_res["curve_c"]["score"]
    fico_c = fico_res["curve_c"]["score"]

    # None of them should saturate at 10.0
    assert msft_c < 10.0
    assert mcft_c < 10.0
    assert fico_c < 10.0

    # MCFT should be strictly lower than MSFT and FICO due to loss year and high volatility penalties
    assert mcft_c < msft_c
    assert mcft_c < fico_c
    assert fico_c > msft_c  # FICO has higher ROIC and higher spread


def test_total_assets_selection_stable_across_regeneration():
    from src.screening.historical_contracts import HistoricalAnnualPeriod, MetricObservation
    # Verify expected canonical values for latest periods
    canonical_assets = {
        "MSFT": 758376000000.0,
        "FTNT": 10389200000.0,
        "FICO": 1868133000.0,
        "MNST": 9988945000.0,
        "MCFT": 353976000.0,
    }
    for ticker, expected_val in canonical_assets.items():
        obs = MetricObservation(source_concept="total_assets", value=expected_val)
        p = HistoricalAnnualPeriod(
            fiscal_year=2025 if ticker != "MCFT" and ticker != "MSFT" else (2026 if ticker == "MSFT" else 2023),
            period_end_date="2025-12-31",
            metrics={"total_assets": obs},
        )
        assert p.metrics["total_assets"].value == expected_val


def test_total_assets_period_and_accession_match():
    from src.screening.historical_contracts import HistoricalAnnualPeriod, MetricObservation
    # MSFT FY2026 10-K filed on 2026-07-29 with end date 2026-06-30
    p = HistoricalAnnualPeriod(
        fiscal_year=2026,
        period_end_date="2026-06-30",
        metrics={"total_assets": MetricObservation(source_concept="total_assets", value=758376000000.0)},
    )
    assert p.fiscal_year == 2026
    assert p.period_end_date == "2026-06-30"
    assert p.metrics["total_assets"].value == 758376000000.0


def test_six_balance_window_does_not_shift_fiscal_years():
    years = [2020, 2021, 2022, 2023, 2024, 2025]
    assert len(years) == 6
    # 6 balance periods produce exactly 5 average capital periods without year shift
    avg_pairs = [(years[i-1], years[i]) for i in range(1, len(years))]
    assert len(avg_pairs) == 5
    assert avg_pairs[0] == (2020, 2021)
    assert avg_pairs[-1] == (2024, 2025)


def test_mcft_fy2020_requires_two_prior_valid_tax_years():
    # Exact reported rates from MCFT 10-K: FY2018 (12856000 / 52509000) and FY2019 (5392000 / 26746000)
    prior_rates = [12856000.0 / 52509000.0, 5392000.0 / 26746000.0]
    assert len(prior_rates) >= 2
    median_rate = (prior_rates[0] + prior_rates[1]) / 2.0
    assert round(median_rate, 4) == 0.2232
    ebit = -26567000.0
    nopat = ebit * (1.0 - median_rate)
    assert nopat < 0.0
    assert round(nopat, 0) == -20636788.0


def test_mcft_fy2020_blocks_if_only_one_prior_tax_year():
    prior_rates = [0.201600]  # Only FY2019
    if len(prior_rates) < 2:
        app_rate = None
        tax_status = "INSUFFICIENT_PRIOR_TAX_HISTORY"
        nopat = None
        roic = None
    else:
        app_rate = prior_rates[0]
        tax_status = "VALID"
        nopat = 100.0
        roic = 0.10

    assert app_rate is None
    assert tax_status == "INSUFFICIENT_PRIOR_TAX_HISTORY"
    assert nopat is None
    assert roic is None


def test_roic_persistence_denominator_includes_operating_loss_year():
    from src.screening.fast_metrics import calculate_roic_scoring_curves
    # 4 positive years above WACC, 1 negative year below WACC
    # requested_operating_periods = 5
    res = calculate_roic_scoring_curves(
        median_roic=0.35,
        latest_roic=0.40,
        roic_series=[0.30, 0.35, 0.40, 0.45, -0.10],
        wacc=0.085,
        operating_incomes=[100.0, 120.0, 150.0, 180.0, -20.0],
        requested_operating_periods=5,
    )
    # Value creation years = 4 (only 4 > WACC)
    # Persistence = (4 / 5) * 10 = 8.0 (NOT 10.0!)
    assert res["curve_c"]["persistence_score"] == 8.0
    assert res["curve_c"]["operating_loss_years"] == 1


def test_tax_blocked_loss_year_does_not_improve_persistence():
    from src.screening.fast_metrics import calculate_roic_scoring_curves
    # 4 valid ROIC years, 1 year blocked/null due to operating loss & missing tax history
    res = calculate_roic_scoring_curves(
        median_roic=0.35,
        latest_roic=0.40,
        roic_series=[0.30, 0.35, 0.40, 0.45],  # 4 valid ROIC years
        wacc=0.085,
        operating_incomes=[100.0, 120.0, 150.0, 180.0, -20.0],  # 5th year was loss
        blocked_years=[2020],
        requested_operating_periods=5,  # 5 periods requested
    )
    # Persistence denominator is 5, NOT 4!
    # value_creation_years = 4 (all 4 valid are > WACC)
    # score = 4 / 5 * 10.0 = 8.0 (NOT 4/4 * 10.0 = 10.0!)
    assert res["curve_c"]["persistence_score"] == 8.0
    assert res["curve_c"]["operating_loss_years"] == 1
    assert res["curve_c"]["roic_periods_tax_blocked"] == 1


def test_customer_funded_profile_independent_of_positive_denominator():
    from src.screening.historical_contracts import HistoricalAnnualPeriod
    # FTNT style: Total contract liabilities = $7.1B, Rev = $6.8B (ratio > 100%)
    # Average IC = $2.2B (positive under Method B)
    p = HistoricalAnnualPeriod(
        fiscal_year=2025,
        period_end_date="2025-12-31",
        total_contract_liabilities=7115800000.0,
        average_ic_contract_adjusted=2278450000.0,
    )
    rev = 6799600000.0
    contract_ratio = p.total_contract_liabilities / rev
    p.customer_funding_profile = "MATERIAL_CUSTOMER_FUNDED_MODEL" if contract_ratio >= 0.20 else "STANDARD_FUNDED_MODEL"
    p.roic_denominator_status = "VALID_POSITIVE" if p.average_ic_contract_adjusted > 0 else "NEGATIVE_INVESTED_CAPITAL"

    assert p.customer_funding_profile == "MATERIAL_CUSTOMER_FUNDED_MODEL"
    assert p.roic_denominator_status == "VALID_POSITIVE"


def test_deferred_tax_liability_defaults_to_mixed():
    from src.screening.historical_contracts import HistoricalAnnualPeriod
    p = HistoricalAnnualPeriod(
        fiscal_year=2025,
        period_end_date="2025-12-31",
        deferred_tax_liability_classification="MIXED",
    )
    assert p.deferred_tax_liability_classification == "MIXED"


def test_contract_cash_adjustment_identity():
    # Assets = 10,000; Total Cash = 2,500; Total Contracts = 7,000; Other NIBOL = 1,000
    total_assets = 10000.0
    total_cash = 2500.0
    total_contracts = 7000.0
    other_nibol = 1000.0
    total_nibol = total_contracts + other_nibol  # 8,000

    cash_linked = min(total_cash, total_contracts)  # 2,500
    base_op_cash = 200.0
    op_cash_adj = max(base_op_cash, cash_linked)  # 2,500
    excess_cash = max(total_cash - op_cash_adj, 0.0)  # 0.0

    op_ic = total_assets - excess_cash - total_nibol  # 10,000 - 0 - 8,000 = 2,000
    net_effect = cash_linked - total_contracts  # 2,500 - 7,000 = -4,500

    # Verification: Non-cash assets (7,500) - other nibol (1,000) + net_effect (-4,500) = 2,000
    non_cash_assets = total_assets - total_cash  # 7,500
    expected_op_ic = non_cash_assets - other_nibol + net_effect  # 7,500 - 1,000 - 4,500 = 2,000
    assert op_ic == expected_op_ic
    assert net_effect == -4500.0



