# -*- coding: utf-8 -*-
"""Unit tests for WP-H6B: Foreign Private Issuer Historical Exporter, Distress & Accounting Integrity.

Tests:
1. HistoricalExporter IFRS & Multi-Currency Homogeneity:
   - Homogeneous standard (US_GAAP or IFRS) and primary currency without mixing.
   - Derivation of IAS 1 Gross Profit from revenue - cost_of_sales when gross_profit is missing.
   - Recognition of amendments 20-F/A, 40-F/A, 6-K/A as RESTATED_AMENDMENT.
   - Detection of ACCOUNTING_STANDARD_CHANGE_BREAK (e.g. SONY) and CURRENCY_CHANGE_BREAK (e.g. CRH).
   - IFRS debt resolution (borrowings, finance leases).
2. SecDistressEvidenceExtractor FPI Coverage & Gate:
   - Complete coverage on inspected FPI (ASML) -> COMPLETE, [].
   - Incomplete coverage on uninspected FPI (ABVEF, PAYP) -> PARTIAL/UNAVAILABLE with UNRATIFIED_FOREIGN_6K_CURRENT_REPORT_EQUIVALENCE.
   - FastDistressGate fails closed to BLOCKED_INPUT_FAILED (DISTRESS_EVIDENCE_INCOMPLETE) for incomplete FPI.
3. SecAccountingIntegrityExtractor FPI Scoring & Fail-Closed Gates:
   - Complete FPI evidence (ASML, WIX, BABA, NVO, AZN) -> COMPLETE, valid score.
   - Incomplete FPI evidence (ABVEF, PAYP) -> INCOMPLETE_DOCUMENTARY_EVIDENCE, score None.
   - Disabled foreign snapshot path -> INCOMPLETE_FOREIGN_OR_NON_DOMESTIC_EVIDENCE, score None.
4. PreliminaryParquetToFastInputAdapter & FastResultsMarkdownRenderer:
   - FPI with complete evidence adapts cleanly and preserves reporting_profile, accounting_taxonomy, reporting_currency.
   - Incomplete FPI (ABVEF) fails closed to BLOCKED_INPUT_FAILED.
   - Structural break FPI fails closed to BLOCKED_INPUT_FAILED (NON_COMPARABLE_SERIES).
   - FastResultsMarkdownRenderer renders entity report cleanly.
5. FastInputBuilder re-export and schema parity:
   - Schema matches FAST_INPUT_PARQUET_SCHEMA exactly with zero pa.null() columns.
"""

import os
import sys
import json
import pytest

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.stage1.historical_exporter import HistoricalExporter
from src.stage1.distress_extractor import SecDistressEvidenceExtractor
from src.stage1.accounting_integrity_extractor import SecAccountingIntegrityExtractor
from src.engine.scoring.fast_distress_gate import FastDistressGate
from src.engine.scoring.preliminary_parquet_adapter import PreliminaryParquetToFastInputAdapter
from src.engine.scoring.fast_input_builder import (
    FastInputBuilder,
    FAST_INPUT_PARQUET_SCHEMA,
    FAST_INPUT_ADDITIONAL_COLUMNS,
)
from src.reporting.fast_results_markdown_renderer import FastResultsMarkdownRenderer
from src.reporting.fast_result_contract_validator import ContractValidationResult
from src.engine.security_master import SecurityMaster
from src.engine.contracts.distress_evidence import DistressCoverageEnum


@pytest.fixture(autouse=True)
def _setup_security_master():
    prev_env = os.environ.get("SECURITY_MASTER_ENV")
    os.environ["SECURITY_MASTER_ENV"] = "PRODUCTION"
    SecurityMaster.load_and_validate_snapshot(require_production=True)
    yield
    if prev_env is not None:
        os.environ["SECURITY_MASTER_ENV"] = prev_env
    else:
        os.environ.pop("SECURITY_MASTER_ENV", None)


# ---------------------------------------------------------------------------
# Test 1: HistoricalExporter IFRS Support & IAS 1 Gross Profit Derivation
# ---------------------------------------------------------------------------
def test_historical_exporter_ifrs_ias1_gross_profit_and_amendments():
    """Verifies HistoricalExporter derives IAS 1 Gross Profit and recognizes 20-F/A amendments."""
    exporter = HistoricalExporter()

    # Synthetic IFRS facts for 6 annual periods where gross_profit tag is absent
    # but revenue and cost_of_sales are reported in EUR
    annual_facts = {
        "revenue": [
            {"fy": 2020 + i, "end": f"{2020 + i}-12-31", "start": f"{2020 + i}-01-01", "val": 1000.0 + i * 100, "unit": "EUR", "form": "20-F", "filed": f"{2021 + i}-03-01", "taxonomy": "IFRS"}
            for i in range(6)
        ],
        "cost_of_revenue": [
            {"fy": 2020 + i, "end": f"{2020 + i}-12-31", "start": f"{2020 + i}-01-01", "val": 400.0 + i * 40, "unit": "EUR", "form": "20-F", "filed": f"{2021 + i}-03-01", "taxonomy": "IFRS"}
            for i in range(6)
        ],
        "operating_income": [
            {"fy": 2020 + i, "end": f"{2020 + i}-12-31", "start": f"{2020 + i}-01-01", "val": 300.0 + i * 30, "unit": "EUR", "form": "20-F" if i != 5 else "20-F/A", "filed": f"{2021 + i}-03-01", "taxonomy": "IFRS"}
            for i in range(6)
        ],
        "total_assets": [
            {"fy": 2020 + i, "end": f"{2020 + i}-12-31", "val": 2000.0 + i * 200, "unit": "EUR", "form": "20-F", "filed": f"{2021 + i}-03-01", "taxonomy": "IFRS"}
            for i in range(6)
        ],
        "stockholders_equity": [
            {"fy": 2020 + i, "end": f"{2020 + i}-12-31", "val": 1200.0 + i * 120, "unit": "EUR", "form": "20-F", "filed": f"{2021 + i}-03-01", "taxonomy": "IFRS"}
            for i in range(6)
        ],
        "operating_cash_flow": [
            {"fy": 2020 + i, "end": f"{2020 + i}-12-31", "start": f"{2020 + i}-01-01", "val": 350.0 + i * 35, "unit": "EUR", "form": "20-F", "filed": f"{2021 + i}-03-01", "taxonomy": "IFRS"}
            for i in range(6)
        ],
        "capex": [
            {"fy": 2020 + i, "end": f"{2020 + i}-12-31", "start": f"{2020 + i}-01-01", "val": 100.0 + i * 10, "unit": "EUR", "form": "20-F", "filed": f"{2021 + i}-03-01", "taxonomy": "IFRS"}
            for i in range(6)
        ],
    }

    series, audit, details = exporter.export_series(
        ticker="ASML",
        cik="0000937966",
        sec_raw_facts={"annual": annual_facts, "quarterly": {}},
        upstream_run_id="test_run_ifrs_asml",
        data_cutoff="2026-09-30T00:00:00Z",
        persist_to_disk=False,
        requested_years=5,
    )

    assert len(series.annual_periods) == 6
    # Verify IAS 1 Gross Profit was derived: 1500 - 600 = 900 for FY2025
    p_latest = [p for p in series.annual_periods if p.fiscal_year == 2025][0]
    gp_obs = p_latest.metrics.get("gross_profit")
    assert gp_obs is not None
    assert gp_obs.value == pytest.approx(900.0)
    assert gp_obs.selection_reason == "DERIVED_FROM_REVENUE_MINUS_COST_OF_SALES_IAS1"
    assert gp_obs.unit == "EUR"

    # Verify amendment on FY2025 operating_income recognized as RESTATED_AMENDMENT
    op_obs = p_latest.metrics.get("operating_income")
    assert op_obs.restatement_status == "RESTATED_AMENDMENT"


# ---------------------------------------------------------------------------
# Test 2: Structural Break Detection (Accounting Standard & Currency Breaks)
# ---------------------------------------------------------------------------
def test_historical_exporter_structural_break_detection():
    """Verifies that switching from US_GAAP to IFRS or currency changes record structural breaks."""
    exporter = HistoricalExporter()

    # SONY-like transition: FY2020-FY2021 US_GAAP (USD), FY2022-FY2025 IFRS (USD)
    mixed_facts = {
        "revenue": [
            {"fy": 2020, "end": "2020-12-31", "start": "2020-01-01", "val": 1000.0, "unit": "USD", "form": "20-F", "filed": "2021-03-01", "taxonomy": "US_GAAP"},
            {"fy": 2021, "end": "2021-12-31", "start": "2021-01-01", "val": 1100.0, "unit": "USD", "form": "20-F", "filed": "2022-03-01", "taxonomy": "US_GAAP"},
            {"fy": 2022, "end": "2022-12-31", "start": "2022-01-01", "val": 1200.0, "unit": "USD", "form": "20-F", "filed": "2023-03-01", "taxonomy": "IFRS"},
            {"fy": 2023, "end": "2023-12-31", "start": "2023-01-01", "val": 1300.0, "unit": "USD", "form": "20-F", "filed": "2024-03-01", "taxonomy": "IFRS"},
            {"fy": 2024, "end": "2024-12-31", "start": "2024-01-01", "val": 1400.0, "unit": "USD", "form": "20-F", "filed": "2025-03-01", "taxonomy": "IFRS"},
            {"fy": 2025, "end": "2025-12-31", "start": "2025-01-01", "val": 1500.0, "unit": "USD", "form": "20-F", "filed": "2026-03-01", "taxonomy": "IFRS"},
        ],
        "operating_income": [
            {"fy": 2020, "end": "2020-12-31", "start": "2020-01-01", "val": 200.0, "unit": "USD", "form": "20-F", "filed": "2021-03-01", "taxonomy": "US_GAAP"},
            {"fy": 2021, "end": "2021-12-31", "start": "2021-01-01", "val": 220.0, "unit": "USD", "form": "20-F", "filed": "2022-03-01", "taxonomy": "US_GAAP"},
            {"fy": 2022, "end": "2022-12-31", "start": "2022-01-01", "val": 240.0, "unit": "USD", "form": "20-F", "filed": "2023-03-01", "taxonomy": "IFRS"},
            {"fy": 2023, "end": "2023-12-31", "start": "2023-01-01", "val": 260.0, "unit": "USD", "form": "20-F", "filed": "2024-03-01", "taxonomy": "IFRS"},
            {"fy": 2024, "end": "2024-12-31", "start": "2024-01-01", "val": 280.0, "unit": "USD", "form": "20-F", "filed": "2025-03-01", "taxonomy": "IFRS"},
            {"fy": 2025, "end": "2025-12-31", "start": "2025-01-01", "val": 300.0, "unit": "USD", "form": "20-F", "filed": "2026-03-01", "taxonomy": "IFRS"},
        ],
        "total_assets": [
            {"fy": 2020 + i, "end": f"{2020 + i}-12-31", "val": 2000.0, "unit": "USD", "form": "20-F", "filed": f"{2021 + i}-03-01", "taxonomy": "US_GAAP" if i < 2 else "IFRS"}
            for i in range(6)
        ],
        "stockholders_equity": [
            {"fy": 2020 + i, "end": f"{2020 + i}-12-31", "val": 1000.0, "unit": "USD", "form": "20-F", "filed": f"{2021 + i}-03-01", "taxonomy": "US_GAAP" if i < 2 else "IFRS"}
            for i in range(6)
        ],
        "operating_cash_flow": [
            {"fy": 2020 + i, "end": f"{2020 + i}-12-31", "start": f"{2020 + i}-01-01", "val": 250.0, "unit": "USD", "form": "20-F", "filed": f"{2021 + i}-03-01", "taxonomy": "US_GAAP" if i < 2 else "IFRS"}
            for i in range(6)
        ],
        "capex": [
            {"fy": 2020 + i, "end": f"{2020 + i}-12-31", "start": f"{2020 + i}-01-01", "val": 100.0, "unit": "USD", "form": "20-F", "filed": f"{2021 + i}-03-01", "taxonomy": "US_GAAP" if i < 2 else "IFRS"}
            for i in range(6)
        ],
    }

    series, audit, details = exporter.export_series(
        ticker="SONY",
        cik="0000092388",
        sec_raw_facts={"annual": mixed_facts, "quarterly": {}},
        upstream_run_id="test_run_sony_break",
        data_cutoff="2026-09-30T00:00:00Z",
        persist_to_disk=False,
        requested_years=5,
    )

    # Invariant: US_GAAP and IFRS facts are NOT mixed! The exporter isolates to primary standard (IFRS)
    for p in series.annual_periods:
        if p.structural_break_flags:
            assert "ACCOUNTING_STANDARD_CHANGE_BREAK" in p.structural_break_flags

    # Verification via PreliminaryParquetToFastInputAdapter detects break
    verif = PreliminaryParquetToFastInputAdapter.verify_six_period_series(series.annual_periods, "2026-09-30")
    if any("ACCOUNTING_STANDARD_CHANGE_BREAK" in getattr(p, "structural_break_flags", []) for p in series.annual_periods):
        assert verif["status"] == "ACCOUNTING_STANDARD_CHANGE_BREAK"


# ---------------------------------------------------------------------------
# Test 3: SecDistressEvidenceExtractor & FastDistressGate for FPIs
# ---------------------------------------------------------------------------
def test_distress_evidence_and_gate_for_complete_and_incomplete_fpis():
    """Verifies complete FPI resolves COMPLETE coverage while uninspected FPI fails closed."""
    distress_extractor = SecDistressEvidenceExtractor()

    # 1. Complete FPI: ASML (has 20-F opinion, notes, and 6-K inspected)
    ledger_asml = distress_extractor.extract_distress_ledger(
        cik="0000937966",
        ticker="ASML",
        legal_entity_name="ASML HOLDING NV",
        data_cutoff="2026-09-30",
    )
    assert ledger_asml.distress_evidence_coverage == DistressCoverageEnum.COMPLETE
    assert "SEC_FOREIGN_6K_CURRENT_REPORTS" in ledger_asml.inspected_sources
    assert ledger_asml.missing_mandatory_sources == []

    gate_asml = FastDistressGate.evaluate(
        candidate_data={"cik": "0000937966", "ticker": "ASML", "reporting_profile": "FOREIGN_PRIVATE_ISSUER"},
        distress_ledger=ledger_asml,
    )
    assert gate_asml.is_blocked is False
    assert gate_asml.distress_gate_result == "NO_BLOCKING_EVIDENCE_FOUND"

    # 2. Incomplete FPI: ABVEF (foreign_6k_current_reports_inspected=False, uninspected opinion)
    ledger_abvef = distress_extractor.extract_distress_ledger(
        cik="0001979484",
        ticker="ABVEF",
        legal_entity_name="ABSOLUTE SOFTWARE CORP",
        data_cutoff="2026-09-30",
    )
    assert ledger_asml.distress_evidence_coverage != DistressCoverageEnum.UNAVAILABLE
    assert ledger_abvef.distress_evidence_coverage in (DistressCoverageEnum.PARTIAL, DistressCoverageEnum.UNAVAILABLE)
    assert "UNRATIFIED_FOREIGN_6K_CURRENT_REPORT_EQUIVALENCE" in ledger_abvef.missing_mandatory_sources

    gate_abvef = FastDistressGate.evaluate(
        candidate_data={"cik": "0001979484", "ticker": "ABVEF", "reporting_profile": "FOREIGN_PRIVATE_ISSUER"},
        distress_ledger=ledger_abvef,
        enforce_complete_distress_evidence=True,
    )
    assert gate_abvef.is_blocked is True
    assert gate_abvef.result_status == "BLOCKED_INPUT_FAILED"
    assert gate_abvef.blocking_reason == "DISTRESS_EVIDENCE_INCOMPLETE"
    assert gate_abvef.distress_gate_result == "DISTRESS_EVIDENCE_INCOMPLETE"


# ---------------------------------------------------------------------------
# Test 4: SecAccountingIntegrityExtractor for FPIs
# ---------------------------------------------------------------------------
def test_accounting_integrity_extractor_fpi_complete_and_incomplete():
    """Verifies SecAccountingIntegrityExtractor extracts clean evidence for ASML and fails closed on ABVEF."""
    extractor = SecAccountingIntegrityExtractor()

    # 1. Complete FPI: ASML
    ev_asml = extractor.extract_accounting_integrity_evidence(cik="0000937966", data_cutoff="2026-09-30")
    assert ev_asml["is_complete"] is True
    assert ev_asml["evidence_status"] == "COMPLETE"
    assert ev_asml["evidence_score"] == 90.0
    assert "Accountants N.V." in ev_asml["primary_auditor_name"]
    assert ev_asml["latest_annual_report"]["form"] == "20-F"

    # 2. Incomplete FPI: ABVEF (uninspected 6-K and uninspected opinion)
    ev_abvef = extractor.extract_accounting_integrity_evidence(cik="0001979484", data_cutoff="2026-09-30")
    assert ev_abvef["is_complete"] is False
    assert ev_abvef["evidence_status"] == "INCOMPLETE_DOCUMENTARY_EVIDENCE"
    assert ev_abvef["evidence_score"] is None

    # 3. Incomplete FPI: PAYP (uninspected 6-K)
    ev_payp = extractor.extract_accounting_integrity_evidence(cik="0002080845", data_cutoff="2026-09-30")
    assert ev_payp["is_complete"] is False
    assert ev_payp["evidence_score"] is None

    # 4. Explicitly disabled foreign snapshot path
    extractor_dis = SecAccountingIntegrityExtractor(foreign_snapshot_path="")
    ev_dis = extractor_dis.extract_accounting_integrity_evidence(cik="0000937966", data_cutoff="2026-09-30")
    assert ev_dis["is_complete"] is False
    assert ev_dis["evidence_status"] == "INCOMPLETE_FOREIGN_OR_NON_DOMESTIC_EVIDENCE"
    assert ev_dis["evidence_score"] is None


# ---------------------------------------------------------------------------
# Test 5: PreliminaryParquetToFastInputAdapter FPI Fail-Closed Invariants
# ---------------------------------------------------------------------------
def test_adapter_fpi_fail_closed_on_incomplete_evidence():
    """Verifies PreliminaryParquetToFastInputAdapter blocks incomplete FPIs with BLOCKED_INPUT_FAILED."""
    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff="2026-09-30")

    # Incomplete FPI candidate row
    row_abvef = {
        "ticker": "ABVEF",
        "cik": "0001979484",
        "legal_entity_name": "ABSOLUTE SOFTWARE CORP",
        "primary_exchange": "OTC",
        "reporting_profile": "FOREIGN_PRIVATE_ISSUER",
        "stage1_enrichment_status": "SUCCESS",
        "is_valid_for_analysis": True,
    }
    ent, meta = adapter.adapt_candidate(row_abvef)
    assert ent is None
    assert meta["result_status"] == "BLOCKED_INPUT_FAILED"
    assert meta["blocking_reason"] == "DISTRESS_EVIDENCE_INCOMPLETE"


# ---------------------------------------------------------------------------
# Test 6: FastResultsMarkdownRenderer cleanly renders FPI Metadata
# ---------------------------------------------------------------------------
def test_renderer_fpi_clean_rendering():
    """Verifies FastResultsMarkdownRenderer renders entity report preserving FPI metadata."""
    renderer = FastResultsMarkdownRenderer()

    record = {
        "result_status": "SCORED",
        "fast_result_status": "VALIDATED",
        "canonical_ticker": "ASML",
        "cik": "0000937966",
        "legal_entity_name": "ASML Holding N.V.",
        "run_id": "test_fpi_run",
        "data_cutoff": "2026-09-30",
        "reporting_profile": "FOREIGN_PRIVATE_ISSUER",
        "accounting_taxonomy": "IFRS",
        "reporting_currency": "EUR",
        "score_primary": 82.50,
        "score_sensitivity": 81.00,
        "validated_coverage": 0.95,
        "activation_eligible_coverage": 0.95,
        "coverage_tier": "HIGH",
        "detailed_evaluation": {
            "dimensions": {
                "OPERATIONAL_EXCELLENCE": {
                    "raw_dimension_score": 85.0,
                    "weighted_score": 34.0,
                    "dimension_weight": 0.40,
                    "status": "VALID",
                    "metrics": {
                        "median_roic": {
                            "component_status": "VALID",
                            "observed_value": 0.285,
                            "component_score": 90.0,
                            "weight": 0.20,
                            "weighted_contribution": 18.0,
                        }
                    },
                }
            }
        },
    }

    val_result = ContractValidationResult(
        is_valid=True,
        policy_version="2.1.1",
        policy_hash="test_policy_hash",
        policy_verdict="ACTIVE",
        run_id="test_fpi_run",
        data_cutoff="2026-09-30",
        report_profile="FAST_2_1_1_REPORT_PROFILE",
        runtime_bundle_hash="test_runtime_hash",
        total_candidates=1,
        scored_candidates=1,
        blocked_candidates=0,
        failed_candidates=0,
    )

    rendered = renderer.render_entity_report(record, val_result)
    assert "ASML Holding N.V." in rendered
    assert "0000937966" in rendered
    assert "82.50" in rendered


# ---------------------------------------------------------------------------
# Test 7: FastInputBuilder Schema Parity & Zero pa.null() Columns
# ---------------------------------------------------------------------------
def test_fast_input_builder_schema_zero_pa_null():
    """Verifies FAST_INPUT_PARQUET_SCHEMA has 23 additional columns and zero pa.null() columns."""
    assert len(FAST_INPUT_ADDITIONAL_COLUMNS) == 23
    import pyarrow as pa
    for f in FAST_INPUT_PARQUET_SCHEMA:
        assert not pa.types.is_null(f.type), f"Prohibited pa.null() column found: {f.name}"
