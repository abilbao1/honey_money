import pytest
from src.screening.historical_exporter import HistoricalExporter
from src.screening.historical_contracts import HistoricalFinancialSeriesContract
import tempfile

TMP_OUTPUT_DIR = tempfile.mkdtemp(prefix="federales_test_")

@pytest.fixture
def exporter():
    return HistoricalExporter()

def test_absence_of_debt_tags_yields_unresolved_not_zero(exporter):
    """
    Absence of debt tags MUST yield total_debt=None, UNRESOLVED method, and INSUFFICIENT confidence.
    It must NEVER infer zero debt.
    """
    sec_facts = {
        "annual": {
            "revenue": [
                {
                    "source_tag": "RevenueFromContractWithCustomerExcludingAssessedTax",
                    "val": 1000.0,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2024-09-01",
                    "end": "2024-06-30",
                    "accession_number": "0001",
                }
            ]
        }
    }
    contract, audit_rep, _ = exporter.export_series(
        ticker="NODEBT",
        cik="0009999991",
        sec_raw_facts=sec_facts,
        upstream_run_id="test_debt_unresolved",
        data_cutoff="2024-10-01T00:00:00Z",
        output_base_dir=TMP_OUTPUT_DIR,
        requested_years=1,
    )
    period = contract.annual_periods[0]
    debt_obs = period.metrics.get("total_debt")
    assert debt_obs is not None
    assert debt_obs.value is None
    assert debt_obs.debt_resolution_method == "UNRESOLVED"
    assert debt_obs.confidence == "INSUFFICIENT"

def test_positive_evidence_required_for_debt_free_verified(exporter):
    """
    Zero debt is only certified when positive evidence is present (not from absence of facts).
    """
    sec_facts = {
        "annual": {
            "revenue": [
                {
                    "source_tag": "Revenues",
                    "val": 500.0,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2024-08-01",
                    "end": "2024-06-30",
                    "accession_number": "0002",
                }
            ],
            "total_debt": [
                {
                    "source_tag": "DebtLongtermAndShorttermCombinedAmount",
                    "val": 0.0,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2024-08-01",
                    "end": "2024-06-30",
                    "accession_number": "0002",
                }
            ]
        }
    }
    contract, _, _ = exporter.export_series(
        ticker="VERIFIED_ZERO",
        cik="0009999992",
        sec_raw_facts=sec_facts,
        upstream_run_id="test_debt_zero",
        data_cutoff="2024-10-01T00:00:00Z",
        output_base_dir=TMP_OUTPUT_DIR,
        requested_years=1,
    )
    period = contract.annual_periods[0]
    debt_obs = period.metrics.get("total_debt")
    assert debt_obs is not None
    assert debt_obs.value == 0.0
    assert debt_obs.debt_resolution_method in ("DIRECT_AGGREGATE", "DEBT_FREE_VERIFIED")

def test_interest_paid_net_tagged_as_cash_proxy_provisional(exporter):
    """
    When accrual interest_expense is missing and interest_paid is used,
    it must be explicitly flagged with CASH_INTEREST_PROXY, PROVISIONAL status,
    and ACCRUAL_INTEREST_NOT_AVAILABLE limitation.
    """
    sec_facts = {
        "annual": {
            "revenue": [
                {
                    "source_tag": "Revenues",
                    "val": 2000.0,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2024-08-15",
                    "end": "2024-06-30",
                    "accession_number": "0003",
                }
            ],
            "interest_paid": [
                {
                    "source_tag": "InterestPaidNet",
                    "val": 25.27,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2024-08-15",
                    "end": "2024-06-30",
                    "accession_number": "0003",
                }
            ]
        }
    }
    contract, _, _ = exporter.export_series(
        ticker="PROXY_INT",
        cik="0009999993",
        sec_raw_facts=sec_facts,
        upstream_run_id="test_interest_proxy",
        data_cutoff="2024-10-01T00:00:00Z",
        output_base_dir=TMP_OUTPUT_DIR,
        requested_years=1,
    )
    period = contract.annual_periods[0]
    assert "interest_expense" not in period.metrics or period.metrics["interest_expense"].value is None
    int_paid_obs = period.metrics.get("interest_paid")
    assert int_paid_obs is not None
    assert int_paid_obs.value == 25.27
    assert int_paid_obs.interest_measure == "CASH_INTEREST_PROXY"
    assert int_paid_obs.methodology_status == "PROVISIONAL"
    assert int_paid_obs.limitation == "ACCRUAL_INTEREST_NOT_AVAILABLE"

def test_mnst_operating_vs_finance_lease_classification(exporter):
    """
    Verifies that operating lease liabilities are NOT merged into total_debt or finance_lease_liability.
    """
    sec_facts = {
        "annual": {
            "revenue": [
                {
                    "source_tag": "Revenues",
                    "val": 7000.0,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2025-02-28",
                    "end": "2024-12-31",
                    "accession_number": "0004",
                }
            ],
            "long_term_debt": [
                {
                    "source_tag": "LongTermDebtNoncurrent",
                    "val": 373951000.0,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2025-02-28",
                    "end": "2024-12-31",
                    "accession_number": "0004",
                }
            ],
            "operating_lease_liability": [
                {
                    "source_tag": "OperatingLeaseLiability",
                    "val": 56390000.0,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2025-02-28",
                    "end": "2024-12-31",
                    "accession_number": "0004",
                }
            ],
            "finance_lease_liability": [
                {
                    "source_tag": "FinanceLeaseLiability",
                    "val": 4250000.0,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2025-02-28",
                    "end": "2024-12-31",
                    "accession_number": "0004",
                }
            ]
        }
    }
    contract, _, _ = exporter.export_series(
        ticker="MNST_SYNTH",
        cik="0009999994",
        sec_raw_facts=sec_facts,
        upstream_run_id="test_lease_segregation",
        data_cutoff="2025-03-01T00:00:00Z",
        output_base_dir=TMP_OUTPUT_DIR,
        requested_years=1,
    )
    period = contract.annual_periods[0]
    debt_obs = period.metrics.get("total_debt")
    assert debt_obs is not None
    assert debt_obs.value == 373951000.0
    assert debt_obs.total_debt_excluding_finance_leases == 373951000.0
    assert period.metrics["finance_lease_liability"].value == 4250000.0
    assert debt_obs.total_debt_including_finance_leases == 373951000.0 + 4250000.0
    assert debt_obs.total_debt_including_finance_leases < 400000000.0

def test_msft_lease_status_pending_and_excluded_from_net_debt(exporter):
    """
    MSFT lease gate: finance leases must remain excluded from net_debt and total_debt_excluding_finance_leases.
    """
    sec_facts = {
        "annual": {
            "revenue": [
                {
                    "source_tag": "RevenueFromContractWithCustomerExcludingAssessedTax",
                    "val": 245122000000.0,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2024-07-30",
                    "end": "2024-06-30",
                    "accession_number": "0005",
                }
            ],
            "long_term_debt": [
                {
                    "source_tag": "LongTermDebtNoncurrent",
                    "val": 42000000000.0,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2024-07-30",
                    "end": "2024-06-30",
                    "accession_number": "0005",
                }
            ],
            "short_term_debt": [
                {
                    "source_tag": "LongTermDebtCurrent",
                    "val": 3000000000.0,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2024-07-30",
                    "end": "2024-06-30",
                    "accession_number": "0005",
                }
            ],
            "finance_lease_liability": [
                {
                    "source_tag": "FinanceLeaseLiability",
                    "val": 66594000000.0,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2024-07-30",
                    "end": "2024-06-30",
                    "accession_number": "0005",
                }
            ],
            "cash_and_equivalents": [
                {
                    "source_tag": "CashAndCashEquivalentsAtCarryingValue",
                    "val": 75000000000.0,
                    "fy": 2024,
                    "form": "10-K",
                    "filed": "2024-07-30",
                    "end": "2024-06-30",
                    "accession_number": "0005",
                }
            ]
        }
    }
    contract, _, _ = exporter.export_series(
        ticker="MSFT_TEST",
        cik="0009999995",
        sec_raw_facts=sec_facts,
        upstream_run_id="test_msft_leases",
        data_cutoff="2024-08-01T00:00:00Z",
        output_base_dir=TMP_OUTPUT_DIR,
        requested_years=1,
    )
    period = contract.annual_periods[0]
    debt_obs = period.metrics.get("total_debt")
    assert debt_obs is not None
    assert debt_obs.value == 45000000000.0
    assert debt_obs.total_debt_excluding_finance_leases == 45000000000.0
    assert period.metrics["finance_lease_liability"].value == 66594000000.0
    cash_val = period.metrics["cash_and_equivalents"].value
    assert cash_val == 75000000000.0
    # Net debt excluding finance leases
    computed_net_debt = debt_obs.total_debt_excluding_finance_leases - cash_val
    assert computed_net_debt == -30000000000.0
    assert debt_obs.includes_finance_leases is False
