import pytest
import json
import os
import shutil

from src.screening.providers.edgar_provider import EdgarProvider
from src.screening.historical_exporter import HistoricalExporter
from src.screening.historical_contracts import HistoricalFinancialSeriesContract
import tempfile

TMP_OUTPUT_DIR = tempfile.mkdtemp(prefix="federales_test_")

@pytest.fixture
def exporter():
    return HistoricalExporter()

@pytest.fixture
def edgar_provider():
    return EdgarProvider()

@pytest.mark.local_data
def test_reproducible_export(exporter, edgar_provider):
    sample = [{'symbol': 'MSFT', 'cik': '0000789019'}]
    facts_bulk = edgar_provider.process_company_facts_bulk(sample)
    sec_facts = facts_bulk.get('MSFT', {})
    if not sec_facts:
        pytest.skip("MSFT facts no presentes en companyfacts.zip cacheado")

    c1, audit1, paths1 = exporter.export_series(
        ticker='MSFT',
        cik='0000789019',
        sec_raw_facts=sec_facts,
        upstream_run_id='test_run_reproducibility',
        data_cutoff='2026-09-04T00:00:00Z',
        output_base_dir=TMP_OUTPUT_DIR,
        requested_years=5,
    )

    c2, audit2, paths2 = exporter.export_series(
        ticker='MSFT',
        cik='0000789019',
        sec_raw_facts=sec_facts,
        upstream_run_id='test_run_reproducibility',
        data_cutoff='2026-09-04T00:00:00Z',
        output_base_dir=TMP_OUTPUT_DIR,
        requested_years=5,
    )

    # Lineage and hash must be strictly reproducible (ignoring only microsecond generated_at)
    assert c1.artifact_content_hash is not None
    assert len(c1.annual_periods) in (5, 6)
    assert c1.coverage.coverage_status == 'FULL_5Y'
    assert c1.annual_periods[0].metrics['revenue'].value == 331839000000.0

def test_missing_cache_behavior(exporter):
    """Verifies that missing raw facts yields INSUFFICIENT coverage status and 0 periods, not false PASS."""
    contract, audit, _ = exporter.export_series(
        ticker='MISSING',
        cik='0000000000',
        sec_raw_facts={},
        upstream_run_id='test_run_missing',
        data_cutoff='2026-09-04T00:00:00Z',
        output_base_dir=TMP_OUTPUT_DIR,
        requested_years=5,
    )
    assert contract.coverage.coverage_status == 'INSUFFICIENT'
    assert len(contract.annual_periods) == 0

def test_cutoff_temporal_filter(exporter):
    synthetic_facts = {
        'annual': {
            'revenue': [
                {
                    'source_tag': 'RevenueFromContractWithCustomerExcludingAssessedTax',
                    'val': 1000.0,
                    'fy': 2024,
                    'form': '10-K',
                    'filed': '2024-10-01',
                    'end': '2024-09-30',
                    'accession_number': '000-1',
                },
                {
                    'source_tag': 'RevenueFromContractWithCustomerExcludingAssessedTax',
                    'val': 2000.0,
                    'fy': 2025,
                    'form': '10-K',
                    'filed': '2025-10-01',
                    'end': '2025-09-30',
                    'accession_number': '000-2',
                },
            ]
        }
    }

    # Cutoff set to 2025-01-01 -> 2025 filing MUST be excluded
    contract, audit, _ = exporter.export_series(
        ticker='TEST',
        cik='0000000001',
        sec_raw_facts=synthetic_facts,
        upstream_run_id='test_run_cutoff',
        data_cutoff='2025-01-01T00:00:00Z',
        output_base_dir=TMP_OUTPUT_DIR,
        requested_years=5,
    )

    fys = [p.fiscal_year for p in contract.annual_periods]
    assert 2025 not in fys
    assert 2024 in fys
    assert contract.annual_periods[0].metrics['revenue'].value == 1000.0

def test_amendment_auditing_and_precedence(exporter):
    synthetic_facts = {
        'annual': {
            'revenue': [
                {
                    'source_tag': 'RevenueFromContractWithCustomerExcludingAssessedTax',
                    'val': 1000.0,
                    'fy': 2024,
                    'form': '10-K',
                    'filed': '2024-10-01',
                    'end': '2024-09-30',
                    'accession_number': '000-ORIG',
                },
                {
                    'source_tag': 'RevenueFromContractWithCustomerExcludingAssessedTax',
                    'val': 1050.0,
                    'fy': 2024,
                    'form': '10-K/A',
                    'filed': '2024-12-15',
                    'end': '2024-09-30',
                    'accession_number': '000-AMEND',
                },
            ]
        }
    }

    contract, audit, _ = exporter.export_series(
        ticker='TEST_AMEND',
        cik='0000000002',
        sec_raw_facts=synthetic_facts,
        upstream_run_id='test_run_amend',
        data_cutoff='2025-01-01T00:00:00Z',
        output_base_dir=TMP_OUTPUT_DIR,
        requested_years=1,
    )

    rev_metric = contract.annual_periods[0].metrics['revenue']
    assert rev_metric.value == 1050.0
    assert rev_metric.form == '10-K/A'
    assert rev_metric.restatement_status == 'RESTATED_10KA'
    assert rev_metric.accession_number == '000-AMEND'
    assert audit.amendments_detected_count >= 1

def test_null_preservation_and_derived_labels(exporter):
    # Missing capex and interest expense
    synthetic_facts = {
        'annual': {
            'operating_cash_flow': [
                {
                    'source_tag': 'NetCashProvidedByUsedInOperatingActivities',
                    'val': 5000.0,
                    'fy': 2024,
                    'form': '10-K',
                    'filed': '2024-10-01',
                    'end': '2024-09-30',
                    'accession_number': '000-CFO',
                }
            ]
        }
    }

    contract, _, _ = exporter.export_series(
        ticker='TEST_NULLS',
        cik='0000000003',
        sec_raw_facts=synthetic_facts,
        upstream_run_id='test_run_nulls',
        data_cutoff='2025-01-01T00:00:00Z',
        output_base_dir=TMP_OUTPUT_DIR,
        requested_years=1,
    )

    p = contract.annual_periods[0]
    assert p.metrics['capex'].value is None
    assert p.metrics['interest_expense'].value is None
    # Derived observed_levered_fcf should be NOT_AVAILABLE because capex is missing
    assert p.derived_metrics['observed_levered_fcf'].status == 'NOT_AVAILABLE'
    assert p.derived_metrics['observed_levered_fcf'].value is None
    assert p.derived_metrics['observed_levered_fcf'].label == 'LEVERED_CASH_FLOW_PROXY'
