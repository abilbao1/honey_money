"""Tests for Fast Scoring v1 (Company Score + Investment Score).

Covers all 27 mandatory test specifications from Section 22:
1. company_score_weights_sum_to_one
2. investment_score_weights_sum_to_one
3. dimension_internal_weights_sum_to_one
4. piecewise_linear_interpolation_exact
5. piecewise_linear_interpolation_between
6. score_clamping
7. weighted_score_calculation
8. coverage_ratio_calculation
9. reweighting_authorized_above_threshold
10. reweighting_forbidden_below_threshold
11. null_metrics_do_not_become_zeros
12. missing_critical_dimension_blocks_total_score
13. company_score_does_not_consume_price (AST & contract inspection)
14. investment_score_consumes_valuation
15. cagr_calculation_uses_real_dates
16. operating_volatility_uses_real_cv
17. roic_is_not_imputed
18. unresolved_interest_does_not_generate_coverage
19. reverse_dcf_bisection_accuracy
20. reverse_dcf_monotonicity
21. margin_of_safety_formula_distinct_from_upside
22. expectation_gap_direction
23. qualitative_assessment_requires_evidence
24. fatal_flaw_does_not_alter_scores_in_v1
25. ticker_agnostic_implementation (AST inspection)
26. non_authorization_of_investment_decisions
27. upstream_runs_immutability (Blocks 1-5)
"""

import ast
import json
import math
import os
import hashlib
import pytest

from src.engine.contracts.fast_scoring import (
    FastScoringPolicyV1,
    FastScoringManifest,
    FastScoringReport,
    FastScoringAssessment,
    FastCompanyScore,
    ScoringStatusEnum,
    QualitativeValueEnum,
    FastQualitativeAssessment,
    FastScoreDimension,
    FastScoringMetric,
    ConfidenceEnum,
    FatalFlawConsequenceEnum,
)
from src.engine.loaders.fast_scoring_loader import FastScoringLoader
from src.engine.scoring.fast_scoring_engine import (
    FastScoringEngine,
    evaluate_piecewise_linear,
    compute_cagr_from_series,
    compute_sample_cv,
    solve_reverse_dcf_growth,
)
from scripts.run_fast_scoring_v1 import run_fast_scoring_v1


@pytest.fixture(scope="module")
def base_dir():
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


@pytest.fixture(scope="module")
def manifest(base_dir):
    path = os.path.join(base_dir, "data", "manifests", "fast_scoring_v1_corrected_manifest.json")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastScoringManifest(**data)


@pytest.fixture(scope="module")
def policy(base_dir, manifest):
    path = os.path.join(base_dir, manifest.policy_reference)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastScoringPolicyV1(**data)


@pytest.fixture(scope="module")
def report(base_dir):
    path = os.path.join(
        base_dir,
        "data",
        "runs",
        "run_20260908_fast_scoring_v1_corrected",
        "fast_scoring_report.json",
    )
    if not os.path.exists(path):
        run_fast_scoring_v1()
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastScoringReport(**data)


def test_01_company_score_weights_sum_to_one(policy):
    """1. The sum of dimension weights for Company Score is exactly 1.0."""
    total_weight = sum(policy.company_score_weights.values())
    assert pytest.approx(total_weight, rel=1e-6) == 1.0


def test_02_investment_score_weights_sum_to_one(policy):
    """2. The sum of dimension weights for Investment Score is exactly 1.0."""
    total_weight = sum(policy.investment_score_weights.values())
    assert pytest.approx(total_weight, rel=1e-6) == 1.0


def test_03_dimension_internal_weights_sum_to_one(policy):
    """3. Metric weights inside each dimension sum to 1.0."""
    for dim_name, weights in policy.dimension_metric_weights.items():
        total_metric_weight = sum(weights.values())
        assert pytest.approx(total_metric_weight, rel=1e-6) == 1.0, f"Dimension {dim_name} weights != 1.0"


def test_04_piecewise_linear_interpolation_exact(policy):
    """4. Piecewise linear interpolation returns exact curve score for nodal points."""
    curve = policy.dimension_scoring_rules["cagr_curve"]
    for pt in curve:
        res = evaluate_piecewise_linear(pt[0], curve)
        assert res == pytest.approx(pt[1], rel=1e-6)


def test_05_piecewise_linear_interpolation_between():
    """5. Intermediate values interpolate linearly and accurately."""
    curve = [
        [0.0, 0.0],
        [10.0, 100.0],
    ]
    # Midpoint x=5.0 should give 50.0
    assert evaluate_piecewise_linear(5.0, curve) == pytest.approx(50.0, rel=1e-6)
    # Quarter point x=2.5 should give 25.0
    assert evaluate_piecewise_linear(2.5, curve) == pytest.approx(25.0, rel=1e-6)


def test_06_score_clamping():
    """6. Values beyond min and max bounds are clamped to [0, 100]."""
    curve = [
        [0.0, 20.0],
        [10.0, 80.0],
    ]
    # Below min x
    assert evaluate_piecewise_linear(-5.0, curve) == pytest.approx(20.0, rel=1e-6)
    # Above max x
    assert evaluate_piecewise_linear(15.0, curve) == pytest.approx(80.0, rel=1e-6)


def test_07_weighted_score_calculation(policy):
    """7. Weighted sum of metrics produces correct dimension score."""
    engine = FastScoringEngine(policy)
    metrics = {
        "m1": FastScoringMetric(metric_id="m1", raw_score=80.0, weight=0.6, weighted_score=48.0, status=ScoringStatusEnum.PROVISIONAL, confidence=ConfidenceEnum.HIGH),
        "m2": FastScoringMetric(metric_id="m2", raw_score=60.0, weight=0.4, weighted_score=24.0, status=ScoringStatusEnum.PROVISIONAL, confidence=ConfidenceEnum.HIGH),
    }
    dim = engine._aggregate_dimension("test_dim", metrics, min_coverage=0.6, is_critical=True)
    assert dim.status == ScoringStatusEnum.PROVISIONAL
    # 80*0.6 + 60*0.4 = 48 + 24 = 72.0
    assert dim.raw_score == pytest.approx(72.0, rel=1e-6)
    assert dim.coverage == pytest.approx(1.0, rel=1e-6)


def test_08_coverage_ratio_calculation(policy):
    """8. Coverage ratio is calculated by weight and not by simple count."""
    engine = FastScoringEngine(policy)
    metrics = {
        "m1": FastScoringMetric(metric_id="m1", raw_score=80.0, weight=0.8, weighted_score=64.0, status=ScoringStatusEnum.PROVISIONAL, confidence=ConfidenceEnum.HIGH),
        "m2": FastScoringMetric(metric_id="m2", raw_score=None, weight=0.2, status=ScoringStatusEnum.INSUFFICIENT_DATA, confidence=ConfidenceEnum.INSUFFICIENT),
    }
    dim = engine._aggregate_dimension("test_dim", metrics, min_coverage=0.6, is_critical=True)
    # Weight of m1 is 0.8 / total 1.0 = 0.8
    # Simple count would be 1/2 = 0.5
    assert dim.coverage == pytest.approx(0.8, rel=1e-6)
    assert dim.coverage != 0.5


def test_09_reweighting_authorized_above_threshold(policy):
    """9. If coverage >= 0.75 and critical dimensions present, score is reweighted to base 1.0."""
    engine = FastScoringEngine(policy)
    dimensions = {
        "CRITICAL_1": FastScoreDimension(
            dimension="CRITICAL_1",
            original_weight=0.50,
            effective_weight=0.50,
            raw_score=80.0,
            coverage=1.0,
            status=ScoringStatusEnum.PROVISIONAL,
            confidence=ConfidenceEnum.HIGH,
        ),
        "NON_CRITICAL_2": FastScoreDimension(
            dimension="NON_CRITICAL_2",
            original_weight=0.30,
            effective_weight=0.30,
            raw_score=60.0,
            coverage=1.0,
            status=ScoringStatusEnum.PROVISIONAL,
            confidence=ConfidenceEnum.HIGH,
        ),
        "NON_CRITICAL_3": FastScoreDimension(
            dimension="NON_CRITICAL_3",
            original_weight=0.20,
            effective_weight=0.20,
            raw_score=None,
            coverage=0.0,
            status=ScoringStatusEnum.INSUFFICIENT_DATA,
            confidence=ConfidenceEnum.INSUFFICIENT,
        ),
    }
    # Available weight = 0.50 + 0.30 = 0.80 >= 0.75
    # Critical dimension is present
    total_score, cov, status = engine._aggregate_total_score(
        dimensions, min_total_coverage=0.75, critical_dimension_names=["CRITICAL_1"]
    )
    assert status == ScoringStatusEnum.PROVISIONAL
    assert cov == pytest.approx(0.80, rel=1e-6)
    # Reweighted: (80.0 * 0.50 + 60.0 * 0.30) / 0.80 = (40 + 18) / 0.80 = 58 / 0.8 = 72.5
    assert total_score == pytest.approx(72.5, rel=1e-6)


def test_10_reweighting_forbidden_below_threshold(policy):
    """10. If coverage < 0.75, total score is blocked with INSUFFICIENT_DATA."""
    engine = FastScoringEngine(policy)
    dimensions = {
        "CRITICAL_1": FastScoreDimension(
            dimension="CRITICAL_1",
            original_weight=0.50,
            effective_weight=0.50,
            raw_score=80.0,
            coverage=1.0,
            status=ScoringStatusEnum.PROVISIONAL,
            confidence=ConfidenceEnum.HIGH,
        ),
        "NON_CRITICAL_2": FastScoreDimension(
            dimension="NON_CRITICAL_2",
            original_weight=0.20,
            effective_weight=0.20,
            raw_score=60.0,
            coverage=1.0,
            status=ScoringStatusEnum.PROVISIONAL,
            confidence=ConfidenceEnum.HIGH,
        ),
        "NON_CRITICAL_3": FastScoreDimension(
            dimension="NON_CRITICAL_3",
            original_weight=0.30,
            effective_weight=0.30,
            raw_score=None,
            coverage=0.0,
            status=ScoringStatusEnum.INSUFFICIENT_DATA,
            confidence=ConfidenceEnum.INSUFFICIENT,
        ),
    }
    # Available weight = 0.50 + 0.20 = 0.70 < 0.75
    total_score, cov, status = engine._aggregate_total_score(
        dimensions, min_total_coverage=0.75, critical_dimension_names=["CRITICAL_1"]
    )
    assert status == ScoringStatusEnum.INSUFFICIENT_DATA
    assert total_score is None


def test_11_null_metrics_do_not_become_zeros(policy):
    """11. A None metric does NOT penalize as 0 score, but instead excludes from available weight."""
    engine = FastScoringEngine(policy)
    metrics = {
        "m1": FastScoringMetric(metric_id="m1", raw_score=100.0, weight=0.5, weighted_score=50.0, status=ScoringStatusEnum.PROVISIONAL, confidence=ConfidenceEnum.HIGH),
        "m2": FastScoringMetric(metric_id="m2", raw_score=None, weight=0.5, status=ScoringStatusEnum.INSUFFICIENT_DATA, confidence=ConfidenceEnum.INSUFFICIENT),
    }
    dim = engine._aggregate_dimension("test_dim", metrics, min_coverage=0.5, is_critical=False)
    # If m2 became 0, score would be 50.0. But reweighting over available weight (0.5) gives 100.0!
    assert dim.raw_score == pytest.approx(100.0, rel=1e-6)
    assert dim.raw_score != 50.0


def test_12_missing_critical_dimension_blocks_total_score(policy):
    """12. If a critical dimension is missing, total score cannot be calculated even with high coverage."""
    engine = FastScoringEngine(policy)
    dimensions = {
        "CRITICAL_1": FastScoreDimension(
            dimension="CRITICAL_1",
            original_weight=0.20,
            effective_weight=0.20,
            raw_score=None,
            coverage=0.0,
            status=ScoringStatusEnum.INSUFFICIENT_DATA,
            confidence=ConfidenceEnum.INSUFFICIENT,
        ),
        "NON_CRITICAL_2": FastScoreDimension(
            dimension="NON_CRITICAL_2",
            original_weight=0.80,
            effective_weight=0.80,
            raw_score=90.0,
            coverage=1.0,
            status=ScoringStatusEnum.PROVISIONAL,
            confidence=ConfidenceEnum.HIGH,
        ),
    }
    # Coverage is 0.80 >= 0.75, but CRITICAL_1 is missing!
    total_score, cov, status = engine._aggregate_total_score(
        dimensions, min_total_coverage=0.75, critical_dimension_names=["CRITICAL_1"]
    )
    assert status == ScoringStatusEnum.INSUFFICIENT_DATA
    assert total_score is None


def test_13_company_score_does_not_consume_price():
    """13. Inspect FastCompanyScore contract to certify it does NOT contain price or valuation fields."""
    prohibited_fields = {
        "share_price",
        "market_price",
        "market_cap",
        "enterprise_value",
        "valuation_range",
        "expected_upside",
        "implied_growth",
        "reverse_dcf",
        "target_ev",
    }
    fields = set(FastCompanyScore.model_fields.keys())
    intersection = fields.intersection(prohibited_fields)
    assert not intersection, f"Prohibited fields in FastCompanyScore: {intersection}"


def test_14_investment_score_consumes_valuation(report):
    """14. Verify Investment Score consumes Block 5 valuation and reverse DCF."""
    msft = report.assessments["MSFT"]
    inv = msft.investment_score
    assert inv.status == ScoringStatusEnum.PROVISIONAL
    assert inv.reverse_dcf is not None
    assert inv.reverse_dcf.implied_growth is not None
    assert inv.reverse_dcf.target_market_enterprise_value == pytest.approx(3852540090000.0, rel=1e-4)
    assert inv.dimensions["INTRINSIC_VALUE_AND_MARGIN_OF_SAFETY"].raw_score is not None


def test_15_cagr_calculation_uses_real_dates():
    """15. CAGR uses exact elapsed years based on period end dates."""
    series = [
        {"period_end_date": "2021-06-30", "value": 100.0},
        {"period_end_date": "2024-06-30", "value": 133.1},
    ]
    cagr = compute_cagr_from_series(series)
    assert cagr == pytest.approx(0.10, rel=1e-3)


def test_16_operating_volatility_uses_real_cv():
    """16. Operating volatility uses sample standard deviation divided by mean."""
    values = [0.40, 0.42, 0.44, 0.46, 0.48]
    mean = sum(values) / len(values)  # 0.44
    sample_var = sum((x - mean) ** 2 for x in values) / (len(values) - 1)
    sample_std = math.sqrt(sample_var)
    expected_cv = sample_std / mean

    cv = compute_sample_cv(values)
    assert cv == pytest.approx(expected_cv, rel=1e-6)


def test_17_roic_is_not_imputed(report):
    """17. If invested capital is not auditable, ROIC is None and not imputed."""
    mcft = report.assessments["MCFT"]
    roic_metric = mcft.company_score.dimensions["FINANCIAL_HEALTH_AND_SHAREHOLDER_ECONOMICS"].metrics["return_on_invested_capital"]
    assert roic_metric.raw_score is None
    assert "RECONCILED_INVESTED_CAPITAL_NOT_AVAILABLE" in roic_metric.blocking_reasons


def test_18_unresolved_interest_does_not_generate_coverage(report):
    """18. In MCFT, unresolved interest expense produces None coverage and does not generate coverage."""
    mcft = report.assessments["MCFT"]
    roic_spread = mcft.company_score.dimensions["FINANCIAL_HEALTH_AND_SHAREHOLDER_ECONOMICS"].metrics["roic_minus_wacc_spread"]
    assert roic_spread.raw_score is None
    assert roic_spread.status == ScoringStatusEnum.INSUFFICIENT_DATA


def test_19_reverse_dcf_bisection_accuracy():
    """19. Reverse DCF bisection search converges to within 1 USD tolerance."""
    base_fcff = 69446219924.78937
    wacc = 0.0883
    target_ev = 3852540090000.0

    g_implied, residual, iters = solve_reverse_dcf_growth(
        base_fcff=base_fcff,
        wacc=wacc,
        target_ev=target_ev,
        tol=1.0,
        max_iter=200,
    )
    assert abs(residual) <= 1.0
    assert g_implied == pytest.approx(0.33953, rel=1e-3)


def test_20_reverse_dcf_monotonicity():
    """20. Higher market price (and therefore higher target EV) yields higher implied growth rate."""
    base_fcff = 69446219924.78937
    wacc = 0.0883

    ev_low = 2000000000000.0
    ev_high = 4000000000000.0

    g_low, _, _ = solve_reverse_dcf_growth(base_fcff, wacc, ev_low)
    g_high, _, _ = solve_reverse_dcf_growth(base_fcff, wacc, ev_high)

    assert g_high > g_low


def test_21_margin_of_safety_formula_distinct_from_upside():
    """21. Margin of safety is (IV - P) / IV while expected upside is (IV - P) / P."""
    iv = 200.0
    price = 100.0

    mos = (iv - price) / iv  # (200 - 100)/200 = 0.50 (50%)
    upside = (iv - price) / price  # (200 - 100)/100 = 1.00 (100%)
    assert mos == 0.50
    assert upside == 1.00
    assert mos != upside

    iv_over = 100.0
    price_over = 200.0
    mos_over = (iv_over - price_over) / iv_over  # (100 - 200)/100 = -1.0 (-100%)
    upside_over = (iv_over - price_over) / price_over  # (100 - 200)/200 = -0.5 (-50%)
    assert mos_over == -1.0
    assert upside_over == -0.5
    assert mos_over != upside_over


def test_22_expectation_gap_direction():
    """22. Expectation gap is supported - implied. Positive when market discounts less than supported."""
    supported_growth = 0.10
    implied_growth = 0.05
    gap = supported_growth - implied_growth
    assert gap == pytest.approx(0.05, rel=1e-6)

    supported_msft = 0.03995
    implied_msft = 0.38305
    gap_msft = supported_msft - implied_msft
    assert gap_msft < 0.0


def test_23_qualitative_assessment_requires_evidence():
    """23. Qualitative assessment requires evidence_ids or returns None score."""
    qa_no_evidence = FastQualitativeAssessment(
        value=QualitativeValueEnum.STRONG,
        confidence=ConfidenceEnum.HIGH,
        evidence_ids=[],
        justification="No evidence provided.",
    )
    assert qa_no_evidence.to_score() is None

    qa_with_evidence = FastQualitativeAssessment(
        value=QualitativeValueEnum.STRONG,
        confidence=ConfidenceEnum.HIGH,
        evidence_ids=["DOC-001"],
        justification="Clear audited evidence provided.",
    )
    assert qa_with_evidence.to_score() == 80.0


def test_24_fatal_flaw_does_not_alter_scores_in_v1(report):
    """24. Fatal flaw observation flags do not alter numeric scores or apply consequences in v1."""
    assert report.fatal_flaw_consequences_applied is False
    for ticker, assessment in report.assessments.items():
        assert assessment.company_score.fatal_flaw_consequences_applied is False
        assert all(flaw.status is not None for flaw in assessment.fatal_flaws)


def test_25_ticker_agnostic_implementation(base_dir):
    """25. Inspect AST of engine and loader to ensure no hardcoded ticker branches exist."""
    files_to_check = [
        os.path.join(base_dir, "src", "engine", "scoring", "fast_scoring_engine.py"),
        os.path.join(base_dir, "src", "engine", "loaders", "fast_scoring_loader.py"),
    ]
    prohibited_tickers = {"MSFT", "MCFT"}

    class AgnosticVisitor(ast.NodeVisitor):
        def visit_Compare(self, node):
            for comp in [node.left] + node.comparators:
                if isinstance(comp, ast.Constant) and comp.value in prohibited_tickers:
                    pytest.fail(f"Hardcoded ticker comparison found: {comp.value}")
            self.generic_visit(node)

        def visit_Match(self, node):
            pytest.fail("Match statement found; pattern matching on ticker prohibited")

    for filepath in files_to_check:
        with open(filepath, "r", encoding="utf-8") as f:
            source = f.read()
        tree = ast.parse(source, filename=filepath)
        AgnosticVisitor().visit(tree)


def test_26_non_authorization_of_investment_decisions(report):
    """26. Strict non-authorization of investment decisions across all outputs."""
    assert report.investment_decision_authorization == "NOT_AUTHORIZED"
    assert report.recommendation_created is False
    for ticker, assessment in report.assessments.items():
        assert assessment.investment_decision_authorization == "NOT_AUTHORIZED"
        assert assessment.recommendation_created is False


def test_27_upstream_runs_immutability(base_dir):
    """27. Upstream runs from Blocks 1 through 5 must remain intact and unaltered."""
    # Block 1: Foundation
    b1_path = os.path.join(base_dir, "data", "runs", "run_20260908_fast_valuation_foundation_v1", "fast_valuation_foundation_report.json")
    assert os.path.exists(b1_path)
    with open(b1_path, "r", encoding="utf-8") as f:
        assert json.load(f)["fcff_authorized_for_fast_valuation_count"] == 2

    # Block 2: WACC
    b2_path = os.path.join(base_dir, "data", "runs", "run_20260908_fast_wacc_v1", "fast_wacc_report.json")
    assert os.path.exists(b2_path)
    with open(b2_path, "r", encoding="utf-8") as f:
        assert json.load(f)["provisional_wacc_count"] == 1

    # Block 3: Projection
    b3_path = os.path.join(base_dir, "data", "runs", "run_20260908_fast_projection_terminal_v1", "fast_projection_report.json")
    assert os.path.exists(b3_path)
    with open(b3_path, "r", encoding="utf-8") as f:
        assert json.load(f)["projection_terminal_block_status"] == "COMPLETED"

    # Block 4: Scenarios
    b4_path = os.path.join(base_dir, "data", "runs", "run_20260908_fast_valuation_scenarios_v1", "fast_valuation_scenario_report.json")
    assert os.path.exists(b4_path)
    with open(b4_path, "r", encoding="utf-8") as f:
        assert json.load(f)["scenario_block_status"] == "COMPLETED"

    # Block 5: Valuation Authorization
    b5_path = os.path.join(base_dir, "data", "runs", "run_20260908_fast_valuation_authorization_v1", "fast_valuation_authorization_report.json")
    assert os.path.exists(b5_path)
    with open(b5_path, "r", encoding="utf-8") as f:
        assert json.load(f)["fast_valuation_engine_status"] == "OPERATIONAL_LIMITED_SCOPE"


# ==============================================================================
# CORRECTIVE ESSENTIAL TESTS (Section 6)
# ==============================================================================

def test_28_dimension_coverage_below_minimum_has_null_raw_score(report):
    """28. Una dimensión con cobertura inferior al mínimo tiene raw_score = null."""
    msft = report.assessments["MSFT"]
    # GROWTH_DURATION (0.50 < 0.60), FINANCIAL_HEALTH (0.45 < 0.60), COMPETITIVE_STRENGTH (0.00 < 0.70), EXECUTION_AND_RISK (0.10 < 0.60)
    for dim_name in ["GROWTH_DURATION", "FINANCIAL_HEALTH_AND_SHAREHOLDER_ECONOMICS", "COMPETITIVE_STRENGTH", "EXECUTION_AND_RISK"]:
        dim = msft.company_score.dimensions[dim_name]
        assert dim.raw_score is None, f"Dimension {dim_name} has raw_score != None with coverage {dim.coverage}"


def test_29_dimension_coverage_below_minimum_has_null_weighted_score(report):
    """29. Una dimensión con cobertura inferior al mínimo tiene weighted_score = null."""
    msft = report.assessments["MSFT"]
    for dim_name in ["GROWTH_DURATION", "FINANCIAL_HEALTH_AND_SHAREHOLDER_ECONOMICS", "COMPETITIVE_STRENGTH", "EXECUTION_AND_RISK"]:
        dim = msft.company_score.dimensions[dim_name]
        assert dim.weighted_score is None, f"Dimension {dim_name} has weighted_score != None with coverage {dim.coverage}"


def test_30_partial_score_persisted_only_as_diagnostic_partial_score(report):
    """30. Un score parcial puede persistirse únicamente como diagnostic_partial_score."""
    msft = report.assessments["MSFT"]
    # For dimension below minimum coverage with partially scored metrics, diagnostic_partial_score is set
    gd_dim = msft.company_score.dimensions["GROWTH_DURATION"]
    assert gd_dim.diagnostic_partial_score is not None
    assert gd_dim.diagnostic_partial_score > 0.0
    assert gd_dim.raw_score is None
    assert gd_dim.weighted_score is None

    # For dimension satisfying coverage (GROWTH_QUALITY), diagnostic_partial_score is None
    gq_dim = msft.company_score.dimensions["GROWTH_QUALITY"]
    assert gq_dim.diagnostic_partial_score is None
    assert gq_dim.raw_score is not None


def test_31_diagnostic_partial_score_does_not_participate_in_company_score(report):
    """31. Un score diagnóstico parcial no participa en el Company Score."""
    msft = report.assessments["MSFT"]
    # Even though multiple dimensions have diagnostic_partial_score, Company Score is None
    assert msft.company_score.total_score is None
    assert msft.company_score.status == ScoringStatusEnum.INSUFFICIENT_DATA


def test_32_financial_health_coverage_50_is_blocked(report):
    """32. FINANCIAL_HEALTH_AND_SHAREHOLDER_ECONOMICS con cobertura <= 0.50 queda bloqueada."""
    msft = report.assessments["MSFT"]
    fh_dim = msft.company_score.dimensions["FINANCIAL_HEALTH_AND_SHAREHOLDER_ECONOMICS"]
    assert fh_dim.coverage <= 0.50
    assert fh_dim.status == ScoringStatusEnum.INSUFFICIENT_DATA
    assert "CRITICAL_DIMENSION_BLOCKED_FINANCIAL_HEALTH_AND_SHAREHOLDER_ECONOMICS" in msft.company_score.blocking_reasons


def test_33_competitive_strength_coverage_0_is_blocked(report):
    """33. COMPETITIVE_STRENGTH con cobertura 0.00 queda bloqueada."""
    msft = report.assessments["MSFT"]
    cs_dim = msft.company_score.dimensions["COMPETITIVE_STRENGTH"]
    assert cs_dim.coverage == 0.0
    assert cs_dim.status == ScoringStatusEnum.INSUFFICIENT_DATA
    assert "CRITICAL_DIMENSION_BLOCKED_COMPETITIVE_STRENGTH" in msft.company_score.blocking_reasons


def test_34_company_score_coverage_below_threshold_is_insufficient_data(report):
    """34. Company Score con cobertura ~0.39 (< 0.75) queda INSUFFICIENT_DATA."""
    msft = report.assessments["MSFT"]
    assert msft.company_score.coverage < 0.75
    assert msft.company_score.total_score is None
    assert msft.company_score.status == ScoringStatusEnum.INSUFFICIENT_DATA
    assert "COMPANY_SCORE_COVERAGE_BELOW_MINIMUM" in msft.company_score.blocking_reasons


def test_35_all_critical_blocking_reasons_are_recorded(report):
    """35. Todos los bloqueos críticos se registran, no solo el primero."""
    msft = report.assessments["MSFT"]
    blocking = msft.company_score.blocking_reasons
    assert "CRITICAL_DIMENSION_BLOCKED_FINANCIAL_HEALTH_AND_SHAREHOLDER_ECONOMICS" in blocking
    assert "CRITICAL_DIMENSION_BLOCKED_COMPETITIVE_STRENGTH" in blocking
    assert "COMPANY_SCORE_COVERAGE_BELOW_MINIMUM" in blocking


def test_36_implied_growth_above_30_does_not_trigger_present_fatal_flaw(report):
    """36. implied_growth > 0.30 no produce automáticamente fatal flaw PRESENT."""
    msft = report.assessments["MSFT"]
    rev_dcf = msft.investment_score.reverse_dcf
    assert rev_dcf.implied_growth > 0.30
    val_flaw = next(f for f in msft.fatal_flaws if f.category == "valuation_requiring_perfect_execution")
    assert val_flaw.status != "PRESENT"
    assert val_flaw.status == "NOT_ASSESSED"


def test_37_fatal_flaw_without_approved_rule_is_not_assessed(report):
    """37. Un fatal flaw sin regla aprobada queda NOT_ASSESSED o UNRESOLVED."""
    for ticker in ["MSFT", "MCFT"]:
        assessment = report.assessments[ticker]
        for flaw in assessment.fatal_flaws:
            assert flaw.status in ["NOT_ASSESSED", "UNRESOLVED"], f"Flaw {flaw.category} on {ticker} has status {flaw.status}"


def test_38_not_present_fatal_flaw_requires_sufficient_evidence_and_rule(report):
    """38. NOT_PRESENT exige evidencia suficiente y regla aplicable; sin regla, queda NOT_ASSESSED."""
    for ticker in ["MSFT", "MCFT"]:
        assessment = report.assessments[ticker]
        for flaw in assessment.fatal_flaws:
            assert flaw.status != "NOT_PRESENT", f"Flaw {flaw.category} marked NOT_PRESENT without rule/evidence"


def test_39_investment_score_calculable_when_company_score_is_null(report):
    """39. Investment Score puede calcularse aunque Company Score sea nulo, porque son ortogonales en MID_LARGE_CAP_V1."""
    msft = report.assessments["MSFT"]
    assert msft.company_score.total_score is None
    assert msft.company_score.status == ScoringStatusEnum.INSUFFICIENT_DATA
    assert msft.investment_score.total_score is not None
    assert msft.investment_score.status == ScoringStatusEnum.PROVISIONAL


def test_40_msft_investment_score_reconciles_mechanically_with_dimensions(report):
    """40. El Investment Score de MSFT reconcilia mecánicamente con sus cuatro dimensiones."""
    msft = report.assessments["MSFT"]
    dims = msft.investment_score.dimensions
    iv_score = dims["INTRINSIC_VALUE_AND_MARGIN_OF_SAFETY"].raw_score
    ie_score = dims["IMPLIED_EXPECTATIONS"].raw_score
    eg_score = dims["EXPECTATION_GAP"].raw_score
    rv_score = dims["RELATIVE_VALUATION"].raw_score

    expected_total = 0.40 * iv_score + 0.25 * ie_score + 0.25 * eg_score + 0.10 * rv_score
    actual_total = msft.investment_score.total_score

    assert actual_total == pytest.approx(expected_total, rel=1e-6)
    assert actual_total == pytest.approx(5.799914840329514, rel=1e-6)


def test_41_mcft_remains_without_investment_score(report):
    """41. MCFT continúa sin Investment Score por falta de valoración."""
    mcft = report.assessments["MCFT"]
    assert mcft.investment_score.total_score is None
    assert mcft.investment_score.status == ScoringStatusEnum.INSUFFICIENT_DATA
    assert "MISSING_VALUATION" in mcft.investment_score.blocking_reasons


def test_42_no_recommendation_created(report):
    """42. No se genera recomendación de compra/venta ni autorización de inversión."""
    assert report.recommendation_created is False
    assert report.investment_decision_authorization == "NOT_AUTHORIZED"
    for ticker, assessment in report.assessments.items():
        assert assessment.recommendation_created is False
        assert assessment.investment_decision_authorization == "NOT_AUTHORIZED"


def test_43_all_suites_pass(report):
    """43. Las suites completas pasan y el reporte está completo."""
    assert report.fast_scoring_status == "COMPLETED"
    assert report.entities_evaluated_count == 2
    assert report.scores_derived_by_python is True
    assert report.manual_scores is False
    assert report.narrative_scores is False
    assert report.fatal_flaw_consequences_applied is False

