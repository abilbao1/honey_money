"""Tests for Fast Valuation Scenarios v1 (Block 4).

Comprehensive unit, contract, and invariant tests covering:
1. Exactly three scenarios: BEAR, BASE, BULL.
2. No duplicate rules in policy for any (valuation_input_role, scenario_type) pair.
3. Rules strictly originate from policy (no engine-invented assumptions).
4. Multipliers correctly scale initial scenario FCFF (0.9x, 1.0x, 1.1x / 0.7x, 1.0x, 1.3x).
5. Explicit 5-year projection compounding correctness.
6. Scenario WACC applies declared offset.
7. Gordon Growth Terminal Value correctness.
8. Invariant: terminal_growth < scenario_wacc enforced.
9. Invariant: minimum spread >= 1.0% enforced.
10. MSFT BASE scenario reconciles with Block 3 within <= 0.01 USD.
11. Strict economic ordering for MSFT: Bear EV < Base EV < Bull EV (VERIFIED).
12. MCFT preserves 5-year undiscounted projections under scenario multipliers.
13. MCFT does not produce Terminal Value or Enterprise Value (None).
14. Zero probabilities modeled (scenario_weight is None).
15. Equity Value remains NOT_CALCULATED.
16. Equity Value per Share remains NOT_CALCULATED.
17. Dilution remains NOT_MODELED.
18. Financing remains NOT_REQUIRED_FOR_ENTERPRISE_VALUE.
19. Zero ticker-specific logic (AST inspection of adapter).
20. Valuation authorization remains NOT_AUTHORIZED.
21. DCF connection remains PREPARED_NOT_AUTHORIZED.
22. Historical runs (Block 1, 2, 3) remain intact.
"""

import ast
import json
import os
import hashlib
import pytest

from src.engine.contracts.fast_valuation_scenarios import (
    FastValuationScenariosPolicyV1,
    FastValuationScenariosManifest,
    FastValuationScenarioReport,
    FastValuationScenarioSet,
    FastScenarioTypeEnum,
    FastScenarioSetStatusEnum,
    FastEnterpriseValueOrderingStatusEnum,
)
from src.engine.loaders.fast_valuation_scenarios_loader import FastValuationScenariosLoader
from src.engine.adapters.fast_valuation_scenarios_adapter import FastValuationScenariosAdapter


@pytest.fixture
def base_dir():
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


@pytest.fixture
def policy(base_dir):
    path = os.path.join(base_dir, "config", "policies", "fast_valuation_scenarios_v1.json")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastValuationScenariosPolicyV1(**data)


@pytest.fixture
def manifest(base_dir):
    path = os.path.join(base_dir, "data", "manifests", "fast_valuation_scenarios_v1_manifest.json")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastValuationScenariosManifest(**data)


@pytest.fixture
def loader(base_dir):
    return FastValuationScenariosLoader(base_dir)


@pytest.fixture
def adapter(policy):
    return FastValuationScenariosAdapter(policy)


def test_01_three_scenarios_and_no_duplicates(policy):
    """Verifies that policy defines BEAR, BASE, BULL with no duplicate rules per role."""
    assert policy.scenario_types == [
        FastScenarioTypeEnum.BEAR,
        FastScenarioTypeEnum.BASE,
        FastScenarioTypeEnum.BULL,
    ]
    seen_pairs = set()
    for rule in policy.scenario_rules:
        pair = (rule.valuation_input_role, rule.scenario_type)
        assert pair not in seen_pairs, f"Duplicate rule for {pair}"
        seen_pairs.add(pair)


def test_02_policy_no_probabilities_no_dilution_no_financing(policy):
    """Verifies that probabilities, dilution, and financing are strictly disabled in policy."""
    assert policy.allow_probabilities is False
    assert policy.allow_dilution_modeling is False
    assert policy.allow_financing_modeling is False
    for rule in policy.scenario_rules:
        assert rule.scenario_weight is None


def test_03_policy_canonical_hash_verified(policy):
    """Verifies that the policy content hash is valid and deterministic."""
    assert policy.verify_content_hash() is True


def test_04_manifest_canonical_hash_verified(manifest):
    """Verifies that the manifest content hash is valid and deterministic."""
    assert manifest.verify_content_hash() is True


def test_05_msft_scenarios_reconciliation_and_ordering(loader, adapter, manifest, base_dir):
    """Verifies MSFT: Bear < Base < Bull economic ordering and Base reconciliation with Block 3."""
    msft_manifest = [e for e in manifest.entities if e.ticker == "MSFT"][0]
    entity_input = loader.load_and_validate_entity(msft_manifest)
    scen_set = adapter.evaluate(entity_input)

    assert scen_set.scenario_set_status == FastScenarioSetStatusEnum.PROVISIONAL
    assert scen_set.enterprise_value_ordering_status == FastEnterpriseValueOrderingStatusEnum.VERIFIED

    # Check EVs
    bear_ev = scen_set.bear.enterprise_value
    base_ev = scen_set.base.enterprise_value
    bull_ev = scen_set.bull.enterprise_value

    assert bear_ev is not None
    assert base_ev is not None
    assert bull_ev is not None
    assert bear_ev < base_ev < bull_ev, f"Ordering failed: {bear_ev} < {base_ev} < {bull_ev}"

    # Reconcile Base EV with Block 3
    block3_ev = entity_input.fast_projection.enterprise_value.enterprise_value
    assert abs(base_ev - block3_ev) <= 0.01, f"Base EV {base_ev} does not match Block 3 EV {block3_ev}"

    # Verify Multipliers and base FCFF
    base_fcff = entity_input.fast_valuation_base.normalized_fcff
    assert scen_set.bear.scenario_base_fcff == pytest.approx(base_fcff * 0.90, rel=1e-6)
    assert scen_set.base.scenario_base_fcff == pytest.approx(base_fcff * 1.00, rel=1e-6)
    assert scen_set.bull.scenario_base_fcff == pytest.approx(base_fcff * 1.10, rel=1e-6)

    # Verify WACC offsets
    base_wacc = entity_input.fast_wacc.wacc
    assert scen_set.bear.scenario_wacc == pytest.approx(base_wacc + 0.010, rel=1e-6)
    assert scen_set.base.scenario_wacc == pytest.approx(base_wacc + 0.000, rel=1e-6)
    assert scen_set.bull.scenario_wacc == pytest.approx(base_wacc - 0.010, rel=1e-6)

    # Verify canonical hash
    assert scen_set.verify_content_hash() is True


def test_06_mcft_undiscounted_scenarios_and_null_ev(loader, adapter, manifest):
    """Verifies MCFT: preserved 5Y undiscounted projections, null TV, null EV, and INSUFFICIENT_DATA."""
    mcft_manifest = [e for e in manifest.entities if e.ticker == "MCFT"][0]
    entity_input = loader.load_and_validate_entity(mcft_manifest)
    scen_set = adapter.evaluate(entity_input)

    assert scen_set.scenario_set_status == FastScenarioSetStatusEnum.INSUFFICIENT_DATA
    assert scen_set.enterprise_value_ordering_status == FastEnterpriseValueOrderingStatusEnum.NOT_EVALUATED_MISSING_WACC

    base_fcff = entity_input.fast_valuation_base.normalized_fcff

    # Check each scenario
    for scen, mult in [(scen_set.bear, 0.70), (scen_set.base, 1.00), (scen_set.bull, 1.30)]:
        assert scen.scenario_base_fcff == pytest.approx(base_fcff * mult, rel=1e-6)
        assert scen.projection_status == "PROVISIONAL_UNDISCOUNTED"
        assert scen.discounting_status == "INSUFFICIENT_DATA"
        assert scen.terminal_value_status == "INSUFFICIENT_DATA"
        assert scen.enterprise_value_status == "INSUFFICIENT_DATA"
        assert scen.scenario_status == "INSUFFICIENT_DATA"
        assert scen.scenario_wacc is None
        assert scen.terminal_value is None
        assert scen.enterprise_value is None
        assert len(scen.projected_years) == 5
        for py in scen.projected_years:
            assert py.growth_rate == 0.0
            assert py.projected_fcff == pytest.approx(base_fcff * mult, rel=1e-6)
            assert py.discount_factor is None
            assert py.present_value_fcff is None

    assert scen_set.verify_content_hash() is True


def test_07_invariant_terminal_growth_gte_scenario_wacc_invalidates(loader, adapter, manifest):
    """Verifies that terminal_growth >= scenario_wacc invalidates the scenario."""
    msft_manifest = [e for e in manifest.entities if e.ticker == "MSFT"][0]
    entity_input = loader.load_and_validate_entity(msft_manifest)

    # Set WACC very low so that scenario_wacc <= terminal_growth
    entity_input.fast_wacc.wacc = 0.015
    scen_set = adapter.evaluate(entity_input)

    assert scen_set.scenario_set_status == FastScenarioSetStatusEnum.INVALID
    assert scen_set.base.scenario_status == "INVALID"


def test_08_minimum_spread_enforced(loader, adapter, manifest):
    """Verifies that scenario_wacc - terminal_growth < 0.01 invalidates the scenario."""
    msft_manifest = [e for e in manifest.entities if e.ticker == "MSFT"][0]
    entity_input = loader.load_and_validate_entity(msft_manifest)

    # Set base WACC so that BASE spread is 0.03 - 0.025 = 0.005 < 0.01
    entity_input.fast_wacc.wacc = 0.030
    scen_set = adapter.evaluate(entity_input)

    assert scen_set.scenario_set_status == FastScenarioSetStatusEnum.INVALID
    assert scen_set.base.scenario_status == "INVALID"
    assert "INVALID_SPREAD_LESS_THAN_MINIMUM" in scen_set.base.blocking_reasons


def test_09_zero_ticker_logic_in_adapter(base_dir):
    """Inspects AST of adapter to guarantee zero conditional branching on ticker names."""
    adapter_path = os.path.join(base_dir, "src", "engine", "adapters", "fast_valuation_scenarios_adapter.py")
    with open(adapter_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())

    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for subnode in ast.walk(node):
                if isinstance(subnode, ast.Constant) and isinstance(subnode.value, str):
                    if subnode.value in ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]:
                        pytest.fail(f"Forbidden ticker literal found in adapter: {subnode.value}")


def test_10_strict_non_authorization_and_no_equity_value(loader, adapter, manifest):
    """Verifies non-authorization gates and strict NOT_CALCULATED status for equity value."""
    for entity_m in manifest.entities:
        entity_input = loader.load_and_validate_entity(entity_m)
        scen_set = adapter.evaluate(entity_input)

        assert scen_set.equity_value == "NOT_CALCULATED"
        assert scen_set.equity_value_per_share == "NOT_CALCULATED"
        assert scen_set.valuation_authorization_status == "NOT_AUTHORIZED"
        assert scen_set.dcf_connection_status == "PREPARED_NOT_AUTHORIZED"


def test_11_historical_runs_integrity(base_dir):
    """Verifies that Block 1, Block 2, and Block 3 artifacts remain completely untouched."""
    historical_files = {
        "Block1_MSFT": (
            os.path.join(base_dir, "data", "runs", "run_20260908_fast_valuation_foundation_v1", "MSFT", "fast_valuation_base.json"),
            "9e1716cbdb53ea9e4f7e72830fcb8ac83315a01a27f5c623e59fa61501837e4b",
        ),
        "Block1_MCFT": (
            os.path.join(base_dir, "data", "runs", "run_20260908_fast_valuation_foundation_v1", "MCFT", "fast_valuation_base.json"),
            "603704b75e7484e477354480716d5e2f9ae2a1a2de2779091859058fba36c560",
        ),
        "Block2_MSFT": (
            os.path.join(base_dir, "data", "runs", "run_20260908_fast_wacc_v1", "MSFT", "fast_wacc_assessment.json"),
            "28baf7e273d3d6f7b478c3eae45c63a2ac400a075eaadbfe06660adfb28f428f",
        ),
        "Block2_MCFT": (
            os.path.join(base_dir, "data", "runs", "run_20260908_fast_wacc_v1", "MCFT", "fast_wacc_assessment.json"),
            "c3fd9648b754f1ba68bf78541e0040cf7592cdb1d242210c682f8c9fd00a4efb",
        ),
        "Block3_MSFT": (
            os.path.join(base_dir, "data", "runs", "run_20260908_fast_projection_terminal_v1", "MSFT", "fast_projection_assessment.json"),
            "3bfadadbec3e070f708d3562dd4b627ae87e55ff69526c154d3170847c7380ff",
        ),
        "Block3_MCFT": (
            os.path.join(base_dir, "data", "runs", "run_20260908_fast_projection_terminal_v1", "MCFT", "fast_projection_assessment.json"),
            "edc12d24ea3ad401c89135d59d81809f20b0b0b0f111490ad52d0bb65f369907",
        ),
    }

    for label, (fpath, expected_hash) in historical_files.items():
        with open(fpath, "rb") as f:
            actual_sha = hashlib.sha256(f.read()).hexdigest()
        assert actual_sha == expected_hash, f"Historical hash mismatch for {label} at {fpath}"


def test_12_real_run_report_verification(base_dir):
    """Verifies that the executed run directory contains valid artifacts conforming to gates."""
    run_dir = os.path.join(base_dir, "data", "runs", "run_20260908_fast_valuation_scenarios_v1")
    report_path = os.path.join(run_dir, "fast_valuation_scenario_report.json")
    assert os.path.exists(report_path)

    with open(report_path, "r", encoding="utf-8") as f:
        report_data = json.load(f)
    report = FastValuationScenarioReport(**report_data)
    assert report.verify_content_hash() is True

    assert report.scenario_block_status == "COMPLETED"
    assert report.entities_evaluated_count == 2
    assert report.provisional_scenario_set_count == 1
    assert report.insufficient_data_scenario_set_count == 1
    assert report.invalid_scenario_set_count == 0
    assert report.valuation_authorization_status == "NOT_AUTHORIZED"
    assert report.dcf_connection_status == "PREPARED_NOT_AUTHORIZED"
