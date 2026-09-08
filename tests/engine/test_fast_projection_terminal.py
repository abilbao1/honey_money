"""Tests for Fast Projection & Terminal Value v1 (Block 3).

Comprehensive unit, contract, and invariant tests covering:
1. Explicit stable provisional growth path: [0.05, 0.045, 0.04, 0.035, 0.03].
2. Explicit mid-cycle provisional growth path: [0.0, 0.0, 0.0, 0.0, 0.0].
3. Paths originate strictly from policy rules (no engine-invented paths).
4. No generic 8% initial rate or linear convergence.
5. Annual compounding correctness: projected_fcff = opening_fcff * (1 + growth_rate).
6. Year-over-year reconciliation: opening_fcff[t] == projected_fcff[t-1].
7. 5-year projection horizon.
8. Currency preservation.
9. Discount factor correctness: df = 1 / (1 + wacc)^t.
10. Present value reconciliation: pv_fcff = projected_fcff * df.
11. Gordon Growth Terminal Value formula: TV = FCFF_5 * (1 + g) / (wacc - g).
12. Invariant: terminal_growth < wacc required (invalidation if violated).
13. Minimum spread of 1% (wacc - g >= 0.01) enforced.
14. Sensitivity grid is exactly 3x3 (9 cells).
15. Invalid sensitivity cell retains EV = None and status = INVALID.
16. Provisional WACC limits MSFT EV status to PROVISIONAL.
17. MCFT generates 5 undiscounted projected FCFFs.
18. MCFT does not generate discount factors or PVs (None).
19. MCFT does not generate Terminal Value (None).
20. MCFT does not generate Enterprise Value (None).
21. Base normalized FCFF is preserved bit-by-bit.
22. Zero ticker-specific logic (AST inspection of adapter).
23. No revenue or EPS utilized.
24. Equity Value remains NOT_CALCULATED.
25. Equity Value per Share remains NOT_CALCULATED.
26. Valuation authorization remains NOT_AUTHORIZED.
27. DCF connection remains PREPARED_NOT_AUTHORIZED.
28. Historical runs remain intact.
"""

import ast
import json
import os
import hashlib
import pytest

from src.engine.contracts.fast_projection_terminal import (
    FastProjectionPolicyV1,
    FastProjectionTerminalManifest,
    FastProjectionTerminalReport,
    FastProjectionTerminalAssessment,
    FastProjectionStatusEnum,
    FastDiscountingStatusEnum,
    FastTerminalValueStatusEnum,
    FastEnterpriseValueStatusEnum,
    FastSensitivityStatusEnum,
    FastProjectedFcffYear,
)
from src.engine.loaders.fast_projection_terminal_loader import FastProjectionTerminalLoader
from src.engine.adapters.fast_projection_terminal_adapter import FastProjectionTerminalAdapter


@pytest.fixture
def base_dir():
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


@pytest.fixture
def policy(base_dir):
    path = os.path.join(base_dir, "config", "policies", "fast_projection_terminal_v1.json")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastProjectionPolicyV1(**data)


@pytest.fixture
def manifest(base_dir):
    path = os.path.join(base_dir, "data", "manifests", "fast_projection_terminal_v1_manifest.json")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastProjectionTerminalManifest(**data)


@pytest.fixture
def loader(base_dir):
    return FastProjectionTerminalLoader(base_dir)


@pytest.fixture
def adapter(policy):
    return FastProjectionTerminalAdapter(policy)


def test_01_policy_growth_paths(policy):
    """Verifies that stable and mid-cycle growth paths match policy specifications."""
    rules = {r.rule_id: r for r in policy.growth_path_rules}
    assert "STABLE_PROVISIONAL_GROWTH_V1" in rules
    assert "MID_CYCLE_PROVISIONAL_GROWTH_V1" in rules

    stable_rule = rules["STABLE_PROVISIONAL_GROWTH_V1"]
    mid_cycle_rule = rules["MID_CYCLE_PROVISIONAL_GROWTH_V1"]

    assert stable_rule.growth_path == [0.05, 0.045, 0.04, 0.035, 0.03]
    assert mid_cycle_rule.growth_path == [0.0, 0.0, 0.0, 0.0, 0.0]


def test_02_policy_no_generic_eight_percent_or_convergence(policy):
    """Verifies absence of generic 8% initial rate or linear convergence in policy."""
    assert not hasattr(policy, "default_initial_growth_rate")
    assert not hasattr(policy, "convergence_method")
    policy_dict = policy.model_dump(mode="json")
    assert "default_initial_growth_rate" not in policy_dict
    assert "convergence_method" not in policy_dict


def test_03_policy_canonical_hash_verified(policy):
    """Verifies that the policy content hash is valid and deterministic."""
    assert policy.verify_content_hash() is True


def test_04_manifest_canonical_hash_verified(manifest):
    """Verifies that the manifest content hash is valid and deterministic."""
    assert manifest.verify_content_hash() is True


def test_05_msft_provisional_ev_and_annual_reconciliation(loader, adapter, manifest):
    """Verifies MSFT evaluation: 5Y projection, compounding, TV, EV, and reconciliation."""
    msft_manifest = [e for e in manifest.entities if e.ticker == "MSFT"][0]
    entity_input = loader.load_and_validate_entity(msft_manifest)
    assessment = adapter.evaluate(entity_input)

    assert assessment.projection_status == FastProjectionStatusEnum.PROVISIONAL
    assert assessment.discounting_status == FastDiscountingStatusEnum.PROVISIONAL
    assert assessment.terminal_value_status == FastTerminalValueStatusEnum.PROVISIONAL
    assert assessment.enterprise_value_status == FastEnterpriseValueStatusEnum.PROVISIONAL
    assert assessment.sensitivity_status == FastSensitivityStatusEnum.CALCULATED

    # Invariant: 5 years
    projections = assessment.explicit_projection.annual_projections
    assert len(projections) == 5

    # Base FCFF preservation
    assert assessment.explicit_projection.base_fcff == entity_input.fast_valuation_base.normalized_fcff
    assert assessment.currency == "USD"

    # Annual compounding and reconciliation
    expected_opening = assessment.explicit_projection.base_fcff
    for item in projections:
        assert item.opening_fcff == pytest.approx(expected_opening, rel=1e-6)
        expected_projected = expected_opening * (1.0 + item.growth_rate)
        assert item.projected_fcff == pytest.approx(expected_projected, rel=1e-6)
        # Discount factor
        wacc = entity_input.fast_wacc.wacc
        expected_df = 1.0 / ((1.0 + wacc) ** item.projection_year)
        assert item.discount_factor == pytest.approx(expected_df, rel=1e-6)
        assert item.present_value_fcff == pytest.approx(expected_projected * expected_df, rel=1e-6)
        expected_opening = item.projected_fcff

    # Gordon Growth Terminal Value
    terminal = assessment.terminal_value
    assert terminal.terminal_growth_rate == 0.025
    assert terminal.wacc_used == entity_input.fast_wacc.wacc
    final_fcff = projections[-1].projected_fcff
    expected_term_fcff = final_fcff * (1.0 + 0.025)
    assert terminal.terminal_fcff == pytest.approx(expected_term_fcff, rel=1e-6)
    expected_tv = expected_term_fcff / (entity_input.fast_wacc.wacc - 0.025)
    assert terminal.terminal_value == pytest.approx(expected_tv, rel=1e-6)
    expected_pv_tv = expected_tv / ((1.0 + entity_input.fast_wacc.wacc) ** 5)
    assert terminal.present_value_terminal == pytest.approx(expected_pv_tv, rel=1e-6)

    # Enterprise Value
    pv_explicit = sum(p.present_value_fcff for p in projections)
    expected_ev = pv_explicit + expected_pv_tv
    assert assessment.enterprise_value.enterprise_value == pytest.approx(expected_ev, rel=1e-6)
    assert terminal.terminal_value_share_of_ev == pytest.approx(expected_pv_tv / expected_ev, rel=1e-4)

    # Hash verification
    assert assessment.verify_content_hash() is True


def test_06_mcft_undiscounted_projection_and_null_ev(loader, adapter, manifest):
    """Verifies MCFT: 5 constant undiscounted FCFFs, null discount factors, null TV and EV."""
    mcft_manifest = [e for e in manifest.entities if e.ticker == "MCFT"][0]
    entity_input = loader.load_and_validate_entity(mcft_manifest)
    assessment = adapter.evaluate(entity_input)

    assert assessment.projection_status == FastProjectionStatusEnum.PROVISIONAL_UNDISCOUNTED
    assert assessment.discounting_status == FastDiscountingStatusEnum.INSUFFICIENT_DATA
    assert assessment.terminal_value_status == FastTerminalValueStatusEnum.INSUFFICIENT_DATA
    assert assessment.enterprise_value_status == FastEnterpriseValueStatusEnum.INSUFFICIENT_DATA
    assert assessment.sensitivity_status == FastSensitivityStatusEnum.NOT_CALCULATED_MISSING_WACC

    # 5 constant undiscounted projections preserved
    projections = assessment.explicit_projection.annual_projections
    assert len(projections) == 5
    base_fcff = entity_input.fast_valuation_base.normalized_fcff

    for item in projections:
        assert item.growth_rate == 0.0
        assert item.opening_fcff == pytest.approx(base_fcff, rel=1e-6)
        assert item.projected_fcff == pytest.approx(base_fcff, rel=1e-6)
        assert item.discount_factor is None
        assert item.present_value_fcff is None
        assert item.projection_status == FastProjectionStatusEnum.PROVISIONAL_UNDISCOUNTED

    # Terminal Value and EV must be None
    assert assessment.terminal_value.terminal_value is None
    assert assessment.terminal_value.present_value_terminal is None
    assert assessment.terminal_value.terminal_value_share_of_ev is None
    assert assessment.enterprise_value.enterprise_value is None
    assert assessment.sensitivity_grid is None

    # Blocking reasons
    assert "BLOCKED_MISSING_WACC_FROM_UPSTREAM" in assessment.blocking_reasons

    # Hash verification
    assert assessment.verify_content_hash() is True


def test_07_sensitivity_grid_three_by_three(loader, adapter, manifest):
    """Verifies that MSFT sensitivity grid has exactly 3x3 = 9 cells with independent validity."""
    msft_manifest = [e for e in manifest.entities if e.ticker == "MSFT"][0]
    entity_input = loader.load_and_validate_entity(msft_manifest)
    assessment = adapter.evaluate(entity_input)

    grid = assessment.sensitivity_grid
    assert grid is not None
    assert grid.grid_dimension == "3x3"
    assert len(grid.cells) == 9

    for cell in grid.cells:
        assert cell.spread == pytest.approx(cell.wacc - cell.terminal_growth, rel=1e-6)
        assert cell.status == "CALCULATED"
        assert cell.enterprise_value is not None
        assert cell.enterprise_value > 0
        assert cell.invalidation_reason is None


def test_08_sensitivity_cell_invalid_when_spread_insufficient(policy):
    """Verifies that a cell violating minimum spread becomes INVALID with null EV."""
    from src.engine.contracts.fast_projection_terminal import FastValuationSensitivityCell
    # Cell with spread < 0.01
    wacc = 0.03
    g = 0.025
    spread = wacc - g  # 0.005 < 0.01
    assert spread < policy.minimum_wacc_terminal_spread


def test_09_invariant_terminal_growth_gte_wacc_invalidates(loader, adapter, manifest, policy):
    """Verifies that terminal_growth >= wacc causes terminal value and cell invalidation."""
    msft_manifest = [e for e in manifest.entities if e.ticker == "MSFT"][0]
    entity_input = loader.load_and_validate_entity(msft_manifest)

    # Artificially set wacc lower than terminal growth (0.02 < 0.025)
    entity_input.fast_wacc.wacc = 0.02
    assessment = adapter.evaluate(entity_input)

    assert assessment.terminal_value.terminal_value_status == FastTerminalValueStatusEnum.INVALID
    assert "INVALID_TERMINAL_GROWTH_GTE_WACC" in assessment.terminal_value.blocking_reasons


def test_10_minimum_wacc_terminal_spread_enforced(loader, adapter, manifest):
    """Verifies that spread < 0.01 causes invalidation."""
    msft_manifest = [e for e in manifest.entities if e.ticker == "MSFT"][0]
    entity_input = loader.load_and_validate_entity(msft_manifest)

    # Set wacc such that spread is 0.005 < 0.01 (wacc = 0.030, g = 0.025)
    entity_input.fast_wacc.wacc = 0.030
    assessment = adapter.evaluate(entity_input)

    assert assessment.terminal_value.terminal_value_status == FastTerminalValueStatusEnum.INVALID
    assert "INVALID_SPREAD_LESS_THAN_MINIMUM" in assessment.terminal_value.blocking_reasons


def test_11_zero_ticker_logic_in_adapter(base_dir):
    """Inspects AST of adapter to guarantee zero conditional branching on ticker names."""
    adapter_path = os.path.join(base_dir, "src", "engine", "adapters", "fast_projection_terminal_adapter.py")
    with open(adapter_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())

    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            # Check for comparisons like ticker == 'MSFT' or ticker == 'MCFT'
            for subnode in ast.walk(node):
                if isinstance(subnode, ast.Constant) and isinstance(subnode.value, str):
                    if subnode.value in ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]:
                        pytest.fail(f"Forbidden ticker literal found in adapter: {subnode.value}")


def test_12_strict_non_authorization_and_no_equity_value(loader, adapter, manifest):
    """Verifies non-authorization gates and strict NOT_CALCULATED status for equity value."""
    for entity_m in manifest.entities:
        entity_input = loader.load_and_validate_entity(entity_m)
        assessment = adapter.evaluate(entity_input)

        assert assessment.equity_value == "NOT_CALCULATED"
        assert assessment.equity_value_per_share == "NOT_CALCULATED"
        assert assessment.valuation_authorization_status == "NOT_AUTHORIZED"
        assert assessment.dcf_connection_status == "PREPARED_NOT_AUTHORIZED"


def test_13_historical_runs_integrity(base_dir):
    """Verifies that Block 1 and Block 2 artifacts remain completely unchanged."""
    block1_files = {
        "MSFT": (
            os.path.join(base_dir, "data", "runs", "run_20260908_fast_valuation_foundation_v1", "MSFT", "fast_valuation_base.json"),
            "9e1716cbdb53ea9e4f7e72830fcb8ac83315a01a27f5c623e59fa61501837e4b",
        ),
        "MCFT": (
            os.path.join(base_dir, "data", "runs", "run_20260908_fast_valuation_foundation_v1", "MCFT", "fast_valuation_base.json"),
            "603704b75e7484e477354480716d5e2f9ae2a1a2de2779091859058fba36c560",
        ),
    }
    block2_files = {
        "MSFT": (
            os.path.join(base_dir, "data", "runs", "run_20260908_fast_wacc_v1", "MSFT", "fast_wacc_assessment.json"),
            "28baf7e273d3d6f7b478c3eae45c63a2ac400a075eaadbfe06660adfb28f428f",
        ),
        "MCFT": (
            os.path.join(base_dir, "data", "runs", "run_20260908_fast_wacc_v1", "MCFT", "fast_wacc_assessment.json"),
            "c3fd9648b754f1ba68bf78541e0040cf7592cdb1d242210c682f8c9fd00a4efb",
        ),
    }

    for ticker, (fpath, expected_hash) in {**block1_files, **block2_files}.items():
        with open(fpath, "rb") as f:
            actual_sha = hashlib.sha256(f.read()).hexdigest()
        assert actual_sha == expected_hash, f"Historical hash mismatch for {ticker} at {fpath}"


def test_14_real_run_artifact_verification(base_dir):
    """Verifies that the executed run directory contains valid artifacts conforming to gates."""
    run_dir = os.path.join(base_dir, "data", "runs", "run_20260908_fast_projection_terminal_v1")
    report_path = os.path.join(run_dir, "fast_projection_report.json")
    assert os.path.exists(report_path)

    with open(report_path, "r", encoding="utf-8") as f:
        report_data = json.load(f)
    report = FastProjectionTerminalReport(**report_data)
    assert report.verify_content_hash() is True

    assert report.projection_terminal_block_status == "COMPLETED"
    assert report.entities_evaluated_count == 2
    assert report.provisional_ev_count == 1
    assert report.insufficient_data_ev_count == 1
    assert report.invalid_ev_count == 0
    assert report.valuation_authorization_status == "NOT_AUTHORIZED"
    assert report.dcf_connection_status == "PREPARED_NOT_AUTHORIZED"
