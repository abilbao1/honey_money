# -*- coding: utf-8 -*-
"""Unit tests for WP-H2A: Canonical HistoricalExporter Authority and NTFS Hardlinks Audit.

Verifies:
1. Single canonical historical exporter authority:
   - HistoricalExporter.IS_CANONICAL_EXPORTER is True
   - HistoricalExporter.CANONICAL_CONTRACT_VERSION == "1.5.0"
   - HistoricalSeriesExporter is marked as deprecated out of productive runtime
   - Legacy instantiation emits DeprecationWarning and enforces runtime guard
2. Zero productive consumers of legacy historical package:
   - No imports of src.stage1.historical. or src.historical across src/ and scripts/
3. Zero delta execution for canonical exporter and FastMetricPack
4. Transitional NTFS hardlinks audit contract and live verification:
   - Verification of governance/h1_transitional_hardlinks_audit.json
   - Live os.stat / os.path.samefile checks on candidates_enriched_mid-large.parquet and market data snapshot
"""

import os
import sys
import json
import ast
import warnings
from pathlib import Path
import pytest

from src.stage1.historical_exporter import (
    HistoricalExporter,
    IS_CANONICAL_EXPORTER,
    CANONICAL_CONTRACT_VERSION,
)
from src.stage1.historical import (
    DEPRECATED_LEGACY_EXPORTER as PKG_DEPRECATED_LEGACY_EXPORTER,
    CANONICAL_EXPORTER_MODULE,
    CANONICAL_EXPORTER_CLASS,
    HistoricalSeriesExporter,
)
from src.stage1.fast_metrics import calculate_fast_metrics


def test_single_canonical_historical_exporter_authority():
    """Gate 1: Verifies single canonical exporter authority and legacy deprecation."""
    # 1. Canonical exporter authority
    assert IS_CANONICAL_EXPORTER is True
    assert CANONICAL_CONTRACT_VERSION == "1.5.0"
    assert HistoricalExporter.IS_CANONICAL_EXPORTER is True
    assert HistoricalExporter.CANONICAL_CONTRACT_VERSION == "1.5.0"

    # 2. Package-level deprecation
    assert PKG_DEPRECATED_LEGACY_EXPORTER is True
    assert CANONICAL_EXPORTER_MODULE == "src.stage1.historical_exporter"
    assert CANONICAL_EXPORTER_CLASS == "HistoricalExporter"

    # 3. Class-level deprecation
    assert HistoricalSeriesExporter.DEPRECATED_LEGACY_EXPORTER is True
    assert HistoricalSeriesExporter.IS_PRODUCTIVE_RUNTIME_EXPORTER is False
    assert HistoricalSeriesExporter.CANONICAL_EXPORTER == "src.stage1.historical_exporter.HistoricalExporter"

    # 4. Runtime guard: explicitly disallowing deprecated legacy raises RuntimeError
    with pytest.raises(RuntimeError, match="deprecated and out of productive runtime"):
        with pytest.deprecated_call():
            HistoricalSeriesExporter(allow_deprecated_legacy=False)

    # 5. Default legacy invocation emits DeprecationWarning
    with pytest.deprecated_call():
        legacy_inst = HistoricalSeriesExporter(output_dir="outputs/test_legacy_deprecation")
        assert legacy_inst.CONTRACT_VERSION == "1.0.0"


def test_zero_productive_consumers_of_legacy_historical_package():
    """Gate 2: Scans all .py files in src/ (except src/stage1/historical/) and scripts/

    Asserts zero imports of src.stage1.historical. or src.historical.
    """
    repo_root = Path(__file__).resolve().parent.parent.parent
    src_dir = repo_root / "src"
    scripts_dir = repo_root / "scripts"
    legacy_pkg_dir = repo_root / "src" / "stage1" / "historical"

    files_to_scan = []
    for d in [src_dir, scripts_dir]:
        for p in d.rglob("*.py"):
            # Exclude the deprecated legacy package itself
            try:
                p.relative_to(legacy_pkg_dir)
                continue
            except ValueError:
                pass
            files_to_scan.append(p)

    violations = []
    for py_file in files_to_scan:
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        except Exception:
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    name = alias.name
                    if name.startswith("src.stage1.historical.") or name.startswith("src.historical"):
                        violations.append((str(py_file.relative_to(repo_root)), name, node.lineno))
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod.startswith("src.stage1.historical.") or mod.startswith("src.historical") or mod == "src.historical_exporter":
                    violations.append((str(py_file.relative_to(repo_root)), mod, node.lineno))

    assert len(violations) == 0, f"Found legacy historical imports in productive codebase: {violations}"


def test_canonical_exporter_and_fast_metric_pack_zero_delta(tmp_path):
    """Gate 3: Runs HistoricalExporter and calculate_fast_metrics on synthetic facts.

    Verifies 100% deterministic reproducibility:
    - historical_series_delta_count == 0
    - fast_metric_pack_delta_count == 0
    """
    synthetic_facts = {
        "annual": {
            "revenue": [
                {"source_tag": "RevenueFromContractWithCustomerExcludingAssessedTax", "val": 1000.0, "fy": 2020, "form": "10-K", "filed": "2020-10-01", "end": "2020-09-30", "accession_number": "000-2020"},
                {"source_tag": "RevenueFromContractWithCustomerExcludingAssessedTax", "val": 1200.0, "fy": 2021, "form": "10-K", "filed": "2021-10-01", "end": "2021-09-30", "accession_number": "000-2021"},
                {"source_tag": "RevenueFromContractWithCustomerExcludingAssessedTax", "val": 1500.0, "fy": 2022, "form": "10-K", "filed": "2022-10-01", "end": "2022-09-30", "accession_number": "000-2022"},
                {"source_tag": "RevenueFromContractWithCustomerExcludingAssessedTax", "val": 1800.0, "fy": 2023, "form": "10-K", "filed": "2023-10-01", "end": "2023-09-30", "accession_number": "000-2023"},
                {"source_tag": "RevenueFromContractWithCustomerExcludingAssessedTax", "val": 2200.0, "fy": 2024, "form": "10-K", "filed": "2024-10-01", "end": "2024-09-30", "accession_number": "000-2024"},
            ],
            "operating_income": [
                {"source_tag": "OperatingIncomeLoss", "val": 200.0, "fy": 2020, "form": "10-K", "filed": "2020-10-01", "end": "2020-09-30", "accession_number": "000-2020"},
                {"source_tag": "OperatingIncomeLoss", "val": 250.0, "fy": 2021, "form": "10-K", "filed": "2021-10-01", "end": "2021-09-30", "accession_number": "000-2021"},
                {"source_tag": "OperatingIncomeLoss", "val": 300.0, "fy": 2022, "form": "10-K", "filed": "2022-10-01", "end": "2022-09-30", "accession_number": "000-2022"},
                {"source_tag": "OperatingIncomeLoss", "val": 380.0, "fy": 2023, "form": "10-K", "filed": "2023-10-01", "end": "2023-09-30", "accession_number": "000-2023"},
                {"source_tag": "OperatingIncomeLoss", "val": 450.0, "fy": 2024, "form": "10-K", "filed": "2024-10-01", "end": "2024-09-30", "accession_number": "000-2024"},
            ],
            "gross_profit": [
                {"source_tag": "GrossProfit", "val": 400.0, "fy": 2020, "form": "10-K", "filed": "2020-10-01", "end": "2020-09-30", "accession_number": "000-2020"},
                {"source_tag": "GrossProfit", "val": 500.0, "fy": 2021, "form": "10-K", "filed": "2021-10-01", "end": "2021-09-30", "accession_number": "000-2021"},
                {"source_tag": "GrossProfit", "val": 650.0, "fy": 2022, "form": "10-K", "filed": "2022-10-01", "end": "2022-09-30", "accession_number": "000-2022"},
                {"source_tag": "GrossProfit", "val": 750.0, "fy": 2023, "form": "10-K", "filed": "2023-10-01", "end": "2023-09-30", "accession_number": "000-2023"},
                {"source_tag": "GrossProfit", "val": 900.0, "fy": 2024, "form": "10-K", "filed": "2024-10-01", "end": "2024-09-30", "accession_number": "000-2024"},
            ],
            "cfo": [
                {"source_tag": "NetCashProvidedByUsedInOperatingActivities", "val": 300.0, "fy": 2020, "form": "10-K", "filed": "2020-10-01", "end": "2020-09-30", "accession_number": "000-2020"},
                {"source_tag": "NetCashProvidedByUsedInOperatingActivities", "val": 350.0, "fy": 2021, "form": "10-K", "filed": "2021-10-01", "end": "2021-09-30", "accession_number": "000-2021"},
                {"source_tag": "NetCashProvidedByUsedInOperatingActivities", "val": 420.0, "fy": 2022, "form": "10-K", "filed": "2022-10-01", "end": "2022-09-30", "accession_number": "000-2022"},
                {"source_tag": "NetCashProvidedByUsedInOperatingActivities", "val": 500.0, "fy": 2023, "form": "10-K", "filed": "2023-10-01", "end": "2023-09-30", "accession_number": "000-2023"},
                {"source_tag": "NetCashProvidedByUsedInOperatingActivities", "val": 600.0, "fy": 2024, "form": "10-K", "filed": "2024-10-01", "end": "2024-09-30", "accession_number": "000-2024"},
            ],
            "capex": [
                {"source_tag": "PaymentsToAcquirePropertyPlantAndEquipment", "val": 50.0, "fy": 2020, "form": "10-K", "filed": "2020-10-01", "end": "2020-09-30", "accession_number": "000-2020"},
                {"source_tag": "PaymentsToAcquirePropertyPlantAndEquipment", "val": 60.0, "fy": 2021, "form": "10-K", "filed": "2021-10-01", "end": "2021-09-30", "accession_number": "000-2021"},
                {"source_tag": "PaymentsToAcquirePropertyPlantAndEquipment", "val": 70.0, "fy": 2022, "form": "10-K", "filed": "2022-10-01", "end": "2022-09-30", "accession_number": "000-2022"},
                {"source_tag": "PaymentsToAcquirePropertyPlantAndEquipment", "val": 80.0, "fy": 2023, "form": "10-K", "filed": "2023-10-01", "end": "2023-09-30", "accession_number": "000-2023"},
                {"source_tag": "PaymentsToAcquirePropertyPlantAndEquipment", "val": 90.0, "fy": 2024, "form": "10-K", "filed": "2024-10-01", "end": "2024-09-30", "accession_number": "000-2024"},
            ],
            "diluted_shares": [
                {"source_tag": "WeightedAverageNumberOfDilutedSharesOutstanding", "val": 100.0, "fy": 2020, "form": "10-K", "filed": "2020-10-01", "end": "2020-09-30", "accession_number": "000-2020"},
                {"source_tag": "WeightedAverageNumberOfDilutedSharesOutstanding", "val": 100.0, "fy": 2021, "form": "10-K", "filed": "2021-10-01", "end": "2021-09-30", "accession_number": "000-2021"},
                {"source_tag": "WeightedAverageNumberOfDilutedSharesOutstanding", "val": 100.0, "fy": 2022, "form": "10-K", "filed": "2022-10-01", "end": "2022-09-30", "accession_number": "000-2022"},
                {"source_tag": "WeightedAverageNumberOfDilutedSharesOutstanding", "val": 100.0, "fy": 2023, "form": "10-K", "filed": "2023-10-01", "end": "2023-09-30", "accession_number": "000-2023"},
                {"source_tag": "WeightedAverageNumberOfDilutedSharesOutstanding", "val": 100.0, "fy": 2024, "form": "10-K", "filed": "2024-10-01", "end": "2024-09-30", "accession_number": "000-2024"},
            ],
        }
    }

    exporter = HistoricalExporter()
    c1, a1, p1 = exporter.export_series(
        ticker="TEST",
        cik="0001234567",
        sec_raw_facts=synthetic_facts,
        upstream_run_id="run_h2a_test",
        data_cutoff="2024-12-31T00:00:00Z",
        output_base_dir=str(tmp_path),
        requested_years=5,
    )
    c2, a2, p2 = exporter.export_series(
        ticker="TEST",
        cik="0001234567",
        sec_raw_facts=synthetic_facts,
        upstream_run_id="run_h2a_test",
        data_cutoff="2024-12-31T00:00:00Z",
        output_base_dir=str(tmp_path),
        requested_years=5,
    )

    # Historical series delta calculation across annual periods
    assert len(c1.annual_periods) == len(c2.annual_periods) == 5
    hist_series_deltas = 0
    for p_a, p_b in zip(c1.annual_periods, c2.annual_periods):
        assert p_a.fiscal_year == p_b.fiscal_year
        all_metrics = set(p_a.metrics.keys()) | set(p_b.metrics.keys())
        for m in all_metrics:
            v_a = p_a.metrics[m].value if m in p_a.metrics else None
            v_b = p_b.metrics[m].value if m in p_b.metrics else None
            if v_a != v_b:
                hist_series_deltas += 1

    assert hist_series_deltas == 0, f"Expected 0 historical series deltas, got {hist_series_deltas}"

    # Fast metric pack delta calculation across all 50 metrics
    pack1 = calculate_fast_metrics("TEST", "0001234567", "Test Corp", c1)
    pack2 = calculate_fast_metrics("TEST", "0001234567", "Test Corp", c2)

    fast_metric_deltas = 0
    all_pack_keys = set(pack1.metrics.keys()) | set(pack2.metrics.keys())
    for k in all_pack_keys:
        v_a = pack1.metrics[k].value if k in pack1.metrics else None
        v_b = pack2.metrics[k].value if k in pack2.metrics else None
        if v_a != v_b:
            fast_metric_deltas += 1

    assert fast_metric_deltas == 0, f"Expected 0 FastMetricPack deltas, got {fast_metric_deltas}"
    assert "revenue_cagr" in pack1.metrics


def test_transitional_ntfs_hardlinks_audit_contract():
    """Gate 4: Validates the transitional NTFS hardlinks audit artifact and performs live OS checks."""
    repo_root = Path(__file__).resolve().parent.parent.parent
    inv_root = repo_root.parent / "investment_os"
    audit_file = repo_root / "governance" / "h1_transitional_hardlinks_audit.json"

    assert audit_file.exists(), f"Missing audit artifact: {audit_file}"
    with open(audit_file, "r", encoding="utf-8") as f:
        audit = json.load(f)

    # 1. Mandatory top-level status fields
    assert audit["superseded_by"] == "governance/h3a_snapshot_independence_manifest.json"
    assert audit["classification"] == "TRANSITIONAL_LOCAL_DATA_LINK"
    assert audit["code_runtime_isolation"] == "VERIFIED"
    assert audit["data_storage_physical_independence"] == "NOT_YET_VERIFIED"
    assert audit["current_hardlinks"] == "TRANSITIONAL_ONLY"
    assert audit["h3_replacement_plan"] == "PHYSICAL_HASH_VERIFIED_SNAPSHOT_COPIES_OR_CONTENT_ADDRESSED_STORE"

    # 2. Live verification of representative hardlinks after H3A replacement
    fed_cand = repo_root / "outputs" / "candidates_enriched_mid-large.parquet"
    inv_cand = inv_root / "outputs" / "candidates_enriched_mid-large.parquet"

    assert fed_cand.exists()
    assert inv_cand.exists()
    assert os.path.samefile(fed_cand, inv_cand) is False
    assert os.stat(fed_cand).st_nlink == 1

    # Check market data snapshot
    fed_mkt_26 = repo_root / "data" / "market_data" / "preliminary_market_data_snapshot_2026-09-26.parquet"
    inv_mkt_26 = inv_root / "data" / "market_data" / "preliminary_market_data_snapshot_2026-09-26.parquet"

    assert fed_mkt_26.exists()
    assert inv_mkt_26.exists()
    assert os.path.samefile(fed_mkt_26, inv_mkt_26) is False
    assert os.stat(fed_mkt_26).st_nlink == 1

    # 3. Verify all audited representative items in audit manifest
    items = audit.get("audited_representative_files", [])
    assert len(items) >= 6

    for item in items:
        dst = repo_root / item["destination_path"]
        src = inv_root / item["source_path"]
        assert dst.exists(), f"Destination missing: {dst}"
        assert src.exists(), f"Source missing: {src}"
        # On live filesystem after H3A replacement:
        assert os.path.samefile(src, dst) is False
        assert os.stat(dst).st_nlink == 1
        # Historical audit fields recorded during H1/H2:
        assert item["same_file_identity"] is True
        assert item["hardlink_count"] >= 2
        assert item["classification"] == "TRANSITIONAL_LOCAL_DATA_LINK"
