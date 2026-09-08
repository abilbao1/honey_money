"""Tests for Fast Valuation Authorization v1 (Block 5).

Covers:
1. Short-form net debt bridge application (EV - net debt = Equity Value).
2. Per-share equity value using audited diluted shares.
3. Valuation range Low < Mid < High ordering verification for MSFT.
4. Valuation range NOT_CALCULATED and NOT_EVALUATED for MCFT.
5. Market comparison calculation (implied return vs observed price).
6. Zero probabilities invariant (no probability fields or usage).
7. Zero expected values invariant (no weighted/expected value calculations).
8. MSFT valuation_status = PROVISIONAL.
9. MCFT valuation_status = INSUFFICIENT_DATA.
10. MSFT fast_consumption_eligibility = FAST_ANALYSIS_PROVISIONAL.
11. MCFT fast_consumption_eligibility = NOT_AUTHORIZED.
12. Strict non-authorization of investment decisions across all entities.
13. MCFT null equity values and null per-share values.
14. MCFT blocking reasons preservation.
15. Zero ticker-specific logic in adapter (AST inspection).
16. Policy integrity and schema enforcement.
17. Manifest integrity and canonical hash verification.
18. Report integrity and gate outputs.
19. Block 1 (Foundation) upstream run immutability.
20. Block 2 (WACC) upstream run immutability.
21. Block 3 (Projection) upstream run immutability.
22. Block 4 (Scenarios) upstream run immutability.
"""

import ast
import json
import os
import hashlib
import pytest

from src.engine.contracts.fast_valuation_authorization import (
    FastValuationAuthorizationPolicyV1,
    FastValuationManifest,
    FastValuationReport,
    FastValuationAssessment,
    FastValuationStatusEnum,
    FastConsumptionEligibilityEnum,
    InvestmentDecisionAuthorizationEnum,
    ValuationRangeStatusEnum,
    ScenarioOrderingStatusEnum,
    MarketComparisonStatusEnum,
)
from src.engine.loaders.fast_valuation_loader import FastValuationLoader
from src.engine.adapters.fast_valuation_adapter import FastValuationAdapter
from scripts.run_fast_valuation_authorization_v1 import run_fast_valuation_authorization_v1


@pytest.fixture(scope="module")
def base_dir():
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


@pytest.fixture(scope="module")
def manifest(base_dir):
    path = os.path.join(base_dir, "data", "manifests", "fast_valuation_authorization_v1_manifest.json")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastValuationManifest(**data)


@pytest.fixture(scope="module")
def policy(base_dir, manifest):
    path = os.path.join(base_dir, manifest.policy_reference)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastValuationAuthorizationPolicyV1(**data)


@pytest.fixture(scope="module")
def report(base_dir):
    path = os.path.join(
        base_dir,
        "data",
        "runs",
        "run_20260908_fast_valuation_authorization_v1",
        "fast_valuation_authorization_report.json",
    )
    if not os.path.exists(path):
        run_fast_valuation_authorization_v1()
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastValuationReport(**data)


def test_01_short_form_net_debt_bridge(report):
    """EV - Net Debt = Equity Value for all MSFT scenarios."""
    msft = report.assessments["MSFT"]
    net_debt = 25201000000.0

    for scen in [msft.bear, msft.base, msft.bull]:
        assert scen.net_debt == pytest.approx(net_debt, rel=1e-6)
        assert scen.bridge_calculation_basis == "NET_DEBT_SHORT_FORM"
        expected_equity = scen.enterprise_value - net_debt
        assert scen.equity_value == pytest.approx(expected_equity, rel=1e-6)


def test_02_per_share_uses_diluted_shares(report):
    """Equity Value / Diluted Shares = Equity Value per Share for MSFT."""
    msft = report.assessments["MSFT"]
    diluted_shares = 7453000000.0

    for scen in [msft.bear, msft.base, msft.bull]:
        assert scen.diluted_shares_outstanding == diluted_shares
        expected_ps = scen.equity_value / diluted_shares
        assert scen.equity_value_per_share == pytest.approx(expected_ps, rel=1e-6)


def test_03_valuation_range_ordering_msft(report):
    """Valuation range preserves Low < Mid < High for MSFT."""
    msft = report.assessments["MSFT"]
    vr = msft.valuation_range
    assert vr.valuation_range_status == ValuationRangeStatusEnum.CALCULATED
    assert vr.ordering_status == ScenarioOrderingStatusEnum.VERIFIED
    assert vr.valuation_range_low < vr.valuation_range_mid < vr.valuation_range_high
    assert vr.valuation_range_low == pytest.approx(92.137839, rel=1e-4)
    assert vr.valuation_range_mid == pytest.approx(137.401378, rel=1e-4)
    assert vr.valuation_range_high == pytest.approx(206.448996, rel=1e-4)


def test_04_valuation_range_mcft_not_calculated(report):
    """MCFT valuation range is NOT_CALCULATED and NOT_EVALUATED."""
    mcft = report.assessments["MCFT"]
    vr = mcft.valuation_range
    assert vr.valuation_range_status == ValuationRangeStatusEnum.NOT_CALCULATED
    assert vr.ordering_status == ScenarioOrderingStatusEnum.NOT_EVALUATED
    assert vr.valuation_range_low is None
    assert vr.valuation_range_mid is None
    assert vr.valuation_range_high is None


def test_05_market_comparison_implied_return(report):
    """Implied return = (equity_value_per_share / market_price) - 1.0."""
    msft = report.assessments["MSFT"]
    mc = msft.market_comparison
    assert mc.market_price == 513.53
    assert mc.market_comparison_status == MarketComparisonStatusEnum.PROVISIONAL

    expected_bear_ret = (msft.bear.equity_value_per_share / 513.53) - 1.0
    expected_base_ret = (msft.base.equity_value_per_share / 513.53) - 1.0
    expected_bull_ret = (msft.bull.equity_value_per_share / 513.53) - 1.0

    assert mc.bear_implied_return == pytest.approx(expected_bear_ret, rel=1e-6)
    assert mc.base_implied_return == pytest.approx(expected_base_ret, rel=1e-6)
    assert mc.bull_implied_return == pytest.approx(expected_bull_ret, rel=1e-6)

    # Specific return values: Bear ~ -82.06%, Base ~ -73.24%, Bull ~ -59.80%
    assert mc.bear_implied_return == pytest.approx(-0.820579, rel=1e-4)
    assert mc.base_implied_return == pytest.approx(-0.732437, rel=1e-4)
    assert mc.bull_implied_return == pytest.approx(-0.597981, rel=1e-4)


def test_06_zero_probabilities_invariant(report, policy):
    """Ensure no probability fields exist in contracts or policy."""
    assert policy.allow_scenario_probabilities is False

    # Check assessment models
    for ticker, assessment in report.assessments.items():
        data = assessment.model_dump()
        assert "probability" not in str(data).lower()
        assert "weight" not in str(data).lower()


def test_07_zero_expected_values_invariant(report):
    """Ensure no expected value calculations or blended target prices exist."""
    for ticker, assessment in report.assessments.items():
        data = assessment.model_dump()
        assert "expected_value" not in data
        assert "target_price" not in data
        assert "blended_price" not in data


def test_08_provisional_inputs_restrict_msft_status(report):
    """MSFT valuation_status is restricted to PROVISIONAL."""
    msft = report.assessments["MSFT"]
    assert msft.valuation_status == FastValuationStatusEnum.PROVISIONAL


def test_09_incomplete_inputs_restrict_mcft_status(report):
    """MCFT valuation_status is restricted to INSUFFICIENT_DATA."""
    mcft = report.assessments["MCFT"]
    assert mcft.valuation_status == FastValuationStatusEnum.INSUFFICIENT_DATA


def test_10_provisional_authorizes_fast_consumption_msft(report):
    """MSFT fast_consumption_eligibility is FAST_ANALYSIS_PROVISIONAL."""
    msft = report.assessments["MSFT"]
    assert msft.fast_consumption_eligibility == FastConsumptionEligibilityEnum.FAST_ANALYSIS_PROVISIONAL


def test_11_insufficient_data_prohibits_consumption_mcft(report):
    """MCFT fast_consumption_eligibility is NOT_AUTHORIZED."""
    mcft = report.assessments["MCFT"]
    assert mcft.fast_consumption_eligibility == FastConsumptionEligibilityEnum.NOT_AUTHORIZED


def test_12_investment_decision_strictly_not_authorized(report):
    """investment_decision_authorization is strictly NOT_AUTHORIZED for all."""
    assert report.investment_decision_authorization == "NOT_AUTHORIZED"
    for ticker, assessment in report.assessments.items():
        assert assessment.investment_decision_authorization == InvestmentDecisionAuthorizationEnum.NOT_AUTHORIZED


def test_13_mcft_null_equity_and_per_share(report):
    """MCFT has null EV, equity value, per share across all scenarios."""
    mcft = report.assessments["MCFT"]
    for scen in [mcft.bear, mcft.base, mcft.bull]:
        assert scen.enterprise_value is None
        assert scen.net_debt is None
        assert scen.equity_value is None
        assert scen.equity_value_per_share is None
        assert scen.implied_return is None
        assert scen.calculation_status == "INSUFFICIENT_DATA"


def test_14_mcft_blocking_reasons_preserved(report):
    """MCFT retains all blocking reasons."""
    mcft = report.assessments["MCFT"]
    assert "MISSING_WACC" in mcft.blocking_reasons
    assert "MISSING_ENTERPRISE_VALUE" in mcft.blocking_reasons
    assert "MISSING_TOTAL_DEBT" in mcft.blocking_reasons
    assert "MISSING_NET_DEBT" in mcft.blocking_reasons


def test_15_zero_ticker_logic_ast(base_dir):
    """Verify that FastValuationAdapter does not contain hardcoded ticker branching."""
    adapter_path = os.path.join(base_dir, "src", "engine", "adapters", "fast_valuation_adapter.py")
    with open(adapter_path, "r", encoding="utf-8") as f:
        source = f.read()

    tree = ast.parse(source, filename=adapter_path)
    prohibited_tickers = {"MSFT", "MCFT"}

    class TickerVisitor(ast.NodeVisitor):
        def visit_Compare(self, node):
            for comparator in [node.left] + node.comparators:
                if isinstance(comparator, ast.Constant) and comparator.value in prohibited_tickers:
                    pytest.fail(f"Hardcoded ticker comparison found in adapter: {comparator.value}")
            self.generic_visit(node)

        def visit_Match(self, node):
            pytest.fail("Match statement found; pattern matching on ticker prohibited")

    TickerVisitor().visit(tree)


def test_16_policy_integrity(policy, base_dir, manifest):
    """Verify policy canonical hash and filesystem sha256."""
    assert policy.verify_content_hash() is True
    assert policy.artifact_content_hash == manifest.policy_canonical_hash

    policy_path = os.path.join(base_dir, manifest.policy_reference)
    with open(policy_path, "rb") as f:
        actual_sha = hashlib.sha256(f.read()).hexdigest()
    assert actual_sha == manifest.policy_filesystem_sha256


def test_17_manifest_integrity(manifest):
    """Verify manifest canonical hash and entity count."""
    assert manifest.verify_content_hash() is True
    assert len(manifest.entities) == 2


def test_18_report_integrity_and_gate_outputs(report):
    """Verify consolidated report canonical hash and required gate outputs."""
    assert report.verify_content_hash() is True
    assert report.fast_valuation_engine_status == "OPERATIONAL_LIMITED_SCOPE"
    assert report.entities_evaluated_count == 2
    assert report.provisional_valuation_count == 1
    assert report.insufficient_data_valuation_count == 1
    assert report.invalid_valuation_count == 0
    assert report.fast_consumption_provisional_count == 1
    assert report.fast_consumption_not_authorized_count == 1
    assert report.investment_decision_authorization == "NOT_AUTHORIZED"


def test_19_upstream_block1_foundation_integrity(base_dir):
    """Verify that Block 1 foundation run was not altered."""
    path = os.path.join(
        base_dir,
        "data",
        "runs",
        "run_20260908_fast_valuation_foundation_v1",
        "fast_valuation_foundation_report.json",
    )
    assert os.path.exists(path)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["dcf_calculation_status"] == "NOT_STARTED_PENDING_WACC_AND_PROJECTIONS"
    assert data["fcff_authorized_for_fast_valuation_count"] == 2


def test_20_upstream_block2_wacc_integrity(base_dir):
    """Verify that Block 2 WACC run was not altered."""
    path = os.path.join(
        base_dir,
        "data",
        "runs",
        "run_20260908_fast_wacc_v1",
        "fast_wacc_report.json",
    )
    assert os.path.exists(path)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["provisional_wacc_count"] == 1
    assert data["valuation_authorization_status"] == "NOT_AUTHORIZED"


def test_21_upstream_block3_projection_integrity(base_dir):
    """Verify that Block 3 projection run was not altered."""
    path = os.path.join(
        base_dir,
        "data",
        "runs",
        "run_20260908_fast_projection_terminal_v1",
        "fast_projection_report.json",
    )
    assert os.path.exists(path)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["projection_terminal_block_status"] == "COMPLETED"



def test_22_upstream_block4_scenarios_integrity(base_dir):
    """Verify that Block 4 scenarios run was not altered."""
    path = os.path.join(
        base_dir,
        "data",
        "runs",
        "run_20260908_fast_valuation_scenarios_v1",
        "fast_valuation_scenario_report.json",
    )
    assert os.path.exists(path)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["scenario_block_status"] == "COMPLETED"
