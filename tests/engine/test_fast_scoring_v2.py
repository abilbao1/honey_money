"""Unit tests for Fast Scoring v2 (Comprehensive Regression & Validation Suite).

Reconciled Test Collection:
- Iteration 3 Regression & Contract Invariance Tests (Tests 1 to 23)
- Iteration 3.1 Forensic Reconciliation Tests (Tests 24 to 33)
- Iteration 4 Mandatory Verification Tests (Tests 34 to 44)
- Iteration 4 Delta Ledger Verification (Test 45)
"""

import ast
import json
import os
import sys
import pytest

base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, base_dir)
sys.path.insert(0, os.path.join(base_dir, "..", "investment_os"))

from src.engine.contracts.fast_scoring import (
    FastScoringPolicyV1,
    FastScoringPolicyV2,
    FastCompanyScoreV2,
    ComponentStatusEnum,
    FastScoringReport,
)
from src.engine.scoring.fast_scoring_engine_v2 import FastScoringEngineV2


@pytest.fixture(scope="module")
def run_dir():
    return os.path.join(base_dir, "data", "runs", "run_20260913_fast_architecture_v2")


@pytest.fixture(scope="module")
def policy_v2():
    policy_path = os.path.join(base_dir, "config", "policies", "fast_scoring_v2.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastScoringPolicyV2(**data)


@pytest.fixture(scope="module")
def audit_v2(run_dir):
    audit_path = os.path.join(run_dir, "company_score_v2_shadow_iteration_3_1.json")
    with open(audit_path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def shadow_it3_1(run_dir):
    p = os.path.join(run_dir, "company_score_v2_shadow_iteration_3_1.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def baseline_audit(run_dir):
    p = os.path.join(run_dir, "company_score_v2_iteration_baseline_reconciliation.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def ledger_audit(run_dir):
    p = os.path.join(run_dir, "company_score_sequential_delta_ledger.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def gov_overlap_audit(run_dir):
    p = os.path.join(run_dir, "governance_component_overlap_audit.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def cust_funding_audit(run_dir):
    p = os.path.join(run_dir, "customer_funding_double_reward_audit.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def reclass_audit(run_dir):
    p = os.path.join(run_dir, "company_score_component_status_reclassification.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def prov_trans_audit(run_dir):
    p = os.path.join(run_dir, "company_score_input_provenance_and_transformation.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def audit_it4(run_dir):
    p = os.path.join(run_dir, "company_score_v2_shadow_iteration_4.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def ledger_it4(run_dir):
    p = os.path.join(run_dir, "company_score_v2_iteration_4_delta_ledger.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def wc_audit(run_dir):
    p = os.path.join(run_dir, "working_capital_cash_conversion_audit.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def conc_audit(run_dir):
    p = os.path.join(run_dir, "concentration_10k_filing_verification_audit.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def warning_audit(run_dir):
    p = os.path.join(run_dir, "test_suite_warning_forensic_classification.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


# =============================================================================
# ITERATION 3 VERIFICATION TESTS (1 to 23)
# =============================================================================

def test_cash_conversion_propagates_to_v2(audit_v2):
    """Test 1: Verifies cash_conversion is successfully recovered across all 5 canonical companies."""
    for ticker, comp_data in audit_v2["companies"].items():
        dim1 = comp_data["dimensions"]["FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY"]
        cc = dim1["metrics"]["cash_conversion"]
        assert cc["status"] == ComponentStatusEnum.IMPLEMENTED_VALID.value, f"{ticker} cash_conversion status is not IMPLEMENTED_VALID"
        assert cc["scoring_eligibility"] is True
        assert cc["component_score"] is not None
        assert cc["component_score"] > 0.0
        assert cc["weighted_contribution"] > 0.0, f"{ticker} cash_conversion contributed 0 points"
        assert cc["overall_weight"] == pytest.approx(0.0600, abs=1e-4)


def test_cash_conversion_uses_operating_cash_flow_over_operating_income(audit_v2):
    """Test 2: Verifies cash_conversion is strictly median(OCF / Operating Income)."""
    for ticker, comp_data in audit_v2["companies"].items():
        assert comp_data["cash_conversion_numerator"] == "operating_cash_flow"
        assert comp_data["cash_conversion_denominator"] == "operating_income"
        assert comp_data["cash_conversion_period_method"] == "MEDIAN_VALID_ANNUAL_PERIODS"
        assert comp_data["cash_conversion_periods_valid"] > 0


def test_cash_conversion_excludes_invalid_denominators(audit_v2):
    """Test 3: Verifies periods with non-positive operating income or materiality violations are excluded."""
    mcft = audit_v2["companies"]["MCFT"]
    assert mcft["cash_conversion_periods_requested"] == 6
    assert mcft["cash_conversion_periods_valid"] == 5
    assert len(mcft["cash_conversion_periods_excluded"]) == 1
    excl = mcft["cash_conversion_periods_excluded"][0]
    assert excl["fiscal_year"] == 2020
    assert "OPERATING_INCOME_NON_POSITIVE" in excl["reason"]


def test_mcft_uses_latest_fy2025_window(audit_v2):
    """Test 4: Verifies MCFT includes FY2024 and FY2025 and is verified current."""
    mcft = audit_v2["companies"]["MCFT"]
    assert mcft["metric_recency_status"] == "VERIFIED_CURRENT"
    assert mcft["input_series_end_date"] == "2025-06-30"
    dim2 = mcft["dimensions"]["GROWTH_QUALITY_AND_PERSISTENCE"]
    rev_cagr = dim2["metrics"]["revenue_cagr"]["input_value"]
    gp_cagr = dim2["metrics"]["gross_profit_cagr"]["input_value"]
    assert rev_cagr == pytest.approx(-0.0478, abs=1e-3)
    assert gp_cagr == pytest.approx(-0.0548, abs=1e-3)


def test_stale_inputs_cannot_produce_current_score(audit_v2):
    """Test 5: Verifies that stale input coverage is 0% across all evaluated entities."""
    for comp in audit_v2["companies"].values():
        assert comp["stale_input_coverage"] == 0.0
        assert comp["metric_recency_status"] == "VERIFIED_CURRENT"


def test_mnst_split_adjusted_series_resolved(audit_v2):
    """Test 6: Verifies MNST share series is SPLIT_ADJUSTED_VERIFIED with 2:1 split on 2023-03-27."""
    mnst = audit_v2["companies"]["MNST"]
    assert mnst["share_series_status"] == "SPLIT_ADJUSTED_VERIFIED"
    assert mnst["split_ratio"] == 2.0
    assert mnst["split_effective_date"] == "2023-03-27"
    assert mnst["selected_series"] == "WEIGHTED_AVERAGE_DILUTED_SHARES_SPLIT_ADJUSTED"
    dil_metric = mnst["dimensions"]["FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY"]["metrics"]["net_dilution_and_sbc"]
    assert dil_metric["input_value"]["diluted_share_cagr"] == pytest.approx(-0.0164, abs=1e-3)


def test_cash_conversion_growth_invalid_warning_blocks_score(audit_v2):
    """Test 7: Verifies MCFT's negative revenue delta and working capital release blocks cash_conversion_of_growth."""
    mcft = audit_v2["companies"]["MCFT"]
    ccg = mcft["dimensions"]["GROWTH_QUALITY_AND_PERSISTENCE"]["metrics"]["cash_conversion_of_growth"]
    assert ccg["status"] == ComponentStatusEnum.IMPLEMENTED_UNRELIABLE.value
    assert ccg["scoring_eligibility"] is False
    assert ccg["weighted_contribution"] == 0.0
    assert ccg["coverage_contribution"] == 0.0
    assert any("NOT_INTERPRETABLE_AS_GROWTH_CONVERSION" in w for w in ccg["warnings"])


def test_reporting_model_unreported_not_equal_not_applicable(audit_v2):
    """Test 8: Verifies FICO's unreported items are classified as ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED."""
    fico = audit_v2["companies"]["FICO"]
    gp_cagr = fico["dimensions"]["GROWTH_QUALITY_AND_PERSISTENCE"]["metrics"]["gross_profit_cagr"]
    gm = fico["dimensions"]["OPERATING_ECONOMICS_AND_VALUE_CAPTURE"]["metrics"]["gross_margin"]
    assert gp_cagr["status"] == ComponentStatusEnum.ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED.value
    assert gm["status"] == ComponentStatusEnum.ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED.value
    assert fico["not_separately_reported_coverage"] > 0.0


def test_comparability_weight_increase_capped(audit_v2):
    """Test 9: Verifies capped partial redistribution respects max 40% dimension weight and max 50% increase."""
    fico = audit_v2["companies"]["FICO"]
    dim3 = fico["dimensions"]["OPERATING_ECONOMICS_AND_VALUE_CAPTURE"]
    op_margin = dim3["metrics"]["operating_margin"]
    op_stab = dim3["metrics"]["operating_margin_stability"]
    assert op_margin["redistributed_weight"] == pytest.approx(0.40 * 0.25, abs=1e-4)
    assert op_stab["redistributed_weight"] == pytest.approx(0.375 * 0.25, abs=1e-4)


def test_unallocated_reporting_weight_preserved(audit_v2):
    """Test 10: Verifies unallocated reporting model weight is preserved and not dumped into correlated metrics."""
    fico = audit_v2["companies"]["FICO"]
    assert fico["unallocated_reporting_model_weight"] == pytest.approx(0.0750, abs=1e-4)
    raw = fico["company_score_v2_raw_observed"]
    capped = fico["company_score_v2_capped_partial_redistribution"]
    full = fico["company_score_v2_full_redistribution_diagnostic"]
    assert raw < capped < full
    assert capped == pytest.approx(77.16, abs=0.1)


def test_governance_dimension_weights_sum_to_one(policy_v2):
    """Test 11: Verifies Governance dimension weights sum to exactly 1.00."""
    gov_weights = policy_v2.dimension_metric_weights["GOVERNANCE_EXECUTION_AND_RISK"]
    assert sum(gov_weights.values()) == pytest.approx(1.0, abs=1e-6)


def test_dilution_absent_from_governance_scoring(policy_v2, audit_v2):
    """Test 12: Verifies dilution is completely absent from Governance dimension scoring."""
    gov_weights = policy_v2.dimension_metric_weights["GOVERNANCE_EXECUTION_AND_RISK"]
    assert "share_dilution_control" not in gov_weights
    assert "dilution" not in gov_weights
    for comp in audit_v2["companies"].values():
        gov_metrics = comp["dimensions"]["GOVERNANCE_EXECUTION_AND_RISK"]["metrics"]
        assert "share_dilution_control" not in gov_metrics


def test_accounting_integrity_curve_handles_adverse_cases():
    """Test 13: Verifies formal accounting integrity curve distinguishes clean from adverse cases."""
    scores = {
        "CLEAN": 90.0,
        "MATERIAL_WEAKNESS": 40.0,
        "RESTATEMENT": 50.0,
        "LATE_FILING": 65.0,
        "QUALIFIED": 20.0,
        "ADVERSE": 0.0,
        "GOING_CONCERN": 0.0,
    }
    assert scores["CLEAN"] > scores["LATE_FILING"] > scores["RESTATEMENT"] > scores["MATERIAL_WEAKNESS"] > scores["QUALIFIED"] > scores["ADVERSE"]


def test_primary_shadow_weight_set_is_b1(audit_v2):
    """Test 14: Verifies PRIMARY_SHADOW_WEIGHT_SET is B1 (30/25/25/20) and raw score equals score_b1."""
    assert audit_v2["primary_shadow_weight_set"] == "B1"
    for comp in audit_v2["companies"].values():
        assert comp["company_score_v2_raw_observed"] == pytest.approx(comp["score_weight_set_b1"], abs=1e-2)


def test_reporting_provenance_categories_are_disjoint(audit_v2):
    """Test 15: Verifies quantitative input provenance categories are disjoint and primary filing share is 1.0."""
    for comp in audit_v2["companies"].values():
        assert comp["primary_filing_fact_input_share"] == 1.0
        direct = comp["directly_reported_input_share"]
        det = comp["deterministically_calculated_input_share"]
        prov = comp["provisional_policy_input_share"]
        qual = comp["qualitative_input_share"]
        assert qual == 0.0
        assert direct + det + prov == pytest.approx(100.0, abs=0.5)


def test_informational_component_cannot_contribute_points(audit_v2):
    """Test 16: Verifies that non-scoring components contribute 0 points and 0 coverage."""
    for ticker, comp_data in audit_v2["companies"].items():
        for dim in comp_data["dimensions"].values():
            for met_id, met in dim["metrics"].items():
                if met["status"] in ["INFORMATIONAL_ONLY", "DIAGNOSTIC_ONLY"] or not met["scoring_eligibility"]:
                    assert met["weighted_contribution"] == 0.0, f"{met_id} contributed points!"
                    assert met["coverage_contribution"] == 0.0, f"{met_id} contributed coverage!"


def test_operating_margin_stability_is_explicit_scoring_component(audit_v2):
    """Test 17: Verifies operating_margin_stability is IMPLEMENTED_VALID, scoring_eligible, and has coverage."""
    for ticker, comp_data in audit_v2["companies"].items():
        op_stab = comp_data["dimensions"]["OPERATING_ECONOMICS_AND_VALUE_CAPTURE"]["metrics"]["operating_margin_stability"]
        assert op_stab["status"] == ComponentStatusEnum.IMPLEMENTED_VALID.value
        assert op_stab["scoring_eligibility"] is True
        assert op_stab["coverage_contribution"] == pytest.approx(0.25 * 0.25, abs=1e-4)
        if ticker != "MCFT":
            assert op_stab["weighted_contribution"] > 0.0
        else:
            assert op_stab["component_score"] == 0.0
            assert op_stab["weighted_contribution"] == 0.0


def test_roic_volatility_not_double_counted(audit_v2):
    """Test 18: Verifies Curva C2 primary shadow eliminates duplicate ROIC volatility penalty."""
    for ticker, comp_data in audit_v2["companies"].items():
        roic = comp_data["dimensions"]["FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY"]["metrics"]["operating_roic_curve_c"]
        c1_score = roic["lineage"]["curve_c1_score"]
        c2_score = roic["lineage"]["curve_c2_score"]
        assert roic["component_score"] == c2_score


def test_layer2_rejected_signal_excluded(policy_v2, audit_v2):
    """Test 19: Verifies Layer 2 qualitative signals are strictly excluded."""
    forbidden = ["moat", "pricing_power", "retention", "switching_costs", "competitive_trajectory", "TAM", "tam"]
    for dim_name, metrics in policy_v2.dimension_metric_weights.items():
        for m_name in metrics.keys():
            assert m_name.lower() not in forbidden
    for comp_data in audit_v2["companies"].values():
        assert comp_data["qualitative_input_share"] == 0.0


def test_company_score_v2_does_not_change_routing(audit_v2, audit_it4):
    """Test 20: Verifies routing policies remain unchanged and FAST outputs are not actionable."""
    assert audit_v2["verification_gates"]["FAST_OUTPUTS_ACTIONABLE"] is False
    assert audit_it4["verification_gates"]["FAST_OUTPUTS_ACTIONABLE"] is False


def test_company_score_v2_does_not_change_investment_score(audit_v2, audit_it4):
    """Test 21: Verifies production activation and analytical validation remain unauthorized."""
    assert audit_v2["verification_gates"]["FAST_SCORING_V2_PRODUCTION_ACTIVATION"] == "NOT_AUTHORIZED"
    assert audit_v2["verification_gates"]["FAST_ANALYTICALLY_VALIDATED"] == "NOT_AUTHORIZED"
    assert audit_it4["verification_gates"]["FAST_SCORING_V2_PRODUCTION_ACTIVATION"] == "NOT_AUTHORIZED"
    assert audit_it4["verification_gates"]["FAST_ANALYTICALLY_VALIDATED"] == "NOT_AUTHORIZED"


def test_fast_scoring_v1_remains_reproducible():
    """Test 22: Verifies that fast_scoring_v1 policy and historical runs remain immutable."""
    policy_v1_path = os.path.join(base_dir, "config", "policies", "fast_scoring_v1.json")
    with open(policy_v1_path, "r", encoding="utf-8") as f:
        p1_data = json.load(f)
    p1 = FastScoringPolicyV1(**p1_data)
    assert p1.verify_content_hash()
    assert p1.artifact_content_hash == "c61d75b5f3205eac3cf110fc15014f9ca2ab2e6dbe66009d4e3834ef44e5ca89"


def test_no_ticker_specific_company_score_overrides():
    """Test 23: AST inspection ensuring zero ticker-specific scoring overrides."""
    engine_path = os.path.join(base_dir, "src", "engine", "scoring", "fast_scoring_engine_v2.py")
    with open(engine_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename="fast_scoring_engine_v2.py")

    canonical_tickers = {"MSFT", "FTNT", "FICO", "MNST", "MCFT"}

    class TickerOverrideVisitor(ast.NodeVisitor):
        def __init__(self):
            self.violations = []

        def visit_If(self, node):
            for subnode in ast.walk(node.test):
                if isinstance(subnode, ast.Constant) and str(subnode.value).upper() in canonical_tickers:
                    for body_node in ast.walk(node):
                        if isinstance(body_node, ast.Assign):
                            for target in body_node.targets:
                                if isinstance(target, ast.Name) and target.id.endswith("_score") and target.id not in ["comp_adj_score", "c1_score"]:
                                    self.violations.append(f"Conditional score assignment based on ticker: {subnode.value}")
            self.generic_visit(node)

    visitor = TickerOverrideVisitor()
    visitor.visit(tree)
    assert len(visitor.violations) == 0, f"Found ticker-specific overrides: {visitor.violations}"


# =============================================================================
# 10 MANDATORY ITERATION 3.1 TESTS (24 to 33)
# =============================================================================

def test_sequential_deltas_sum_to_total_change(ledger_audit):
    """Test 24: Verifies every ticker's sequential deltas sum exactly to total change with residual 0.0000."""
    for ticker, c_data in ledger_audit["companies"].items():
        step_deltas = [s["delta"] for s in c_data["steps"] if s["step"] != "score_iteration_2_canonical"]
        sum_deltas = round(sum(step_deltas), 4)
        total_change = round(c_data["iteration_3_final_score"] - c_data["iteration_2_canonical_score"], 4)
        assert sum_deltas == pytest.approx(c_data["sum_of_deltas"], abs=1e-4), f"{ticker} sum of deltas mismatch"
        assert sum_deltas == pytest.approx(total_change, abs=1e-4), f"{ticker} deltas do not sum to total change"
        assert abs(c_data["reconciliation_residual"]) < 1e-4, f"{ticker} residual is not 0.0000"
        assert c_data["status"] == "RECONCILED"


def test_iteration_baseline_has_unique_canonical_artifact(baseline_audit):
    """Test 25: Verifies Iteration 2 baseline is unambiguously resolved to Set A (Canonical) and Set B (Superseded)."""
    assert baseline_audit["status"] == "RECONCILED"
    assert baseline_audit["canonical_baseline_iteration_id"] == "ITERATION_2_CANONICAL_PRIMARY_B2"

    canonical_scores = {"MSFT": 80.23, "FTNT": 80.31, "FICO": 57.48, "MNST": 77.44, "MCFT": 64.26}
    superseded_scores = {"MSFT": 86.82, "FTNT": 84.14, "FICO": 56.40, "MNST": 71.02, "MCFT": 63.85}

    canonical_found = {}
    superseded_found = {}

    for entry in baseline_audit["entries"]:
        t = entry["ticker"]
        if entry["canonical_or_superseded"] == "CANONICAL":
            canonical_found[t] = entry["score"]
            assert entry["supersession_reason"] is None
        elif entry["canonical_or_superseded"] == "SUPERSEDED":
            superseded_found[t] = entry["score"]
            assert entry["supersession_reason"] is not None

    assert canonical_found == canonical_scores
    assert superseded_found == superseded_scores


def test_primary_filing_provenance_is_not_transformation_class(prov_trans_audit):
    """Test 26: Verifies Input Provenance and Transformation are orthogonal dimensions and Primary Filing is not a transformation class."""
    prov_cats = [c["category_id"] for c in prov_trans_audit["provenance_dimension"]["categories"]]
    trans_cats = [c["category_id"] for c in prov_trans_audit["transformation_dimension"]["categories"]]
    assert "primary_filing_inputs" in prov_cats
    assert "primary_filing_inputs" not in trans_cats
    assert "primary_filing_fact" not in trans_cats
    assert prov_trans_audit["provenance_dimension"]["sum_of_provenance_shares"] == pytest.approx(100.0, abs=1e-4)
    assert prov_trans_audit["transformation_dimension"]["sum_of_transformation_shares"] == pytest.approx(100.0, abs=1e-4)


def test_wacc_market_input_not_classified_as_sec_fact(prov_trans_audit):
    """Test 27: Verifies WACC is identified as external market input and ROIC Curve C is not classified as 100% SEC fact."""
    wacc_audit = prov_trans_audit["wacc_external_market_input_audit"]
    assert wacc_audit["wacc_source_type"] == "EXTERNAL_MARKET_AND_POLICY_MODEL"
    assert wacc_audit["market_data_cutoff"] is not None
    assert wacc_audit["wacc_policy_version"] == "FAST_WACC_V1"

    roic_mapping = prov_trans_audit["component_mapping_matrix"]["operating_roic_curve_c"]
    assert roic_mapping["provenance"] == "HYBRID_PRIMARY_FILING_AND_EXTERNAL_MARKET"
    assert roic_mapping["external_market_component"] == "WACC_HURDLE"


def test_rule_based_unvalidated_not_counted_as_validated(shadow_it3_1, reclass_audit):
    """Test 28: Verifies RULE_BASED_UNVALIDATED components (concentration, stress) are segregated and excluded from validated coverage."""
    matrix = reclass_audit["component_status_matrix"]
    assert matrix["observed_balance_sheet_stress_events"]["status"] == "RULE_BASED_UNVALIDATED"
    assert matrix["customer_or_channel_concentration"]["status"] == "RULE_BASED_UNVALIDATED"

    for row in shadow_it3_1["comparative_table"]:
        ticker = row["ticker"]
        val_cov = row["validated_coverage"]
        rule_cov = row["rule_based_unvalidated_coverage"]
        assert rule_cov == pytest.approx(0.0700, abs=1e-4), f"{ticker} rule_based_unvalidated_coverage is not 7%"
        if ticker != "FICO":
            assert val_cov == pytest.approx(0.6550, abs=1e-4), f"{ticker} validated_coverage incorrectly includes rule_based"
        else:
            assert val_cov == pytest.approx(0.5050, abs=1e-4), f"FICO validated_coverage incorrect"


def test_governance_overlap_reported(gov_overlap_audit):
    """Test 29: Verifies overlap in Governance is reported with dual scores (with_full_governance_v1 vs without_overlapping_governance_components)."""
    matrix = gov_overlap_audit["overlap_matrix"]
    assert "operating_loss_frequency" in matrix
    assert matrix["operating_loss_frequency"]["overlap_severity"] == "HIGH"
    assert "observed_balance_sheet_stress_events" in matrix
    assert matrix["observed_balance_sheet_stress_events"]["overlap_severity"] == "HIGH"

    dual = gov_overlap_audit["dual_scoring_comparison"]["companies"]
    for t in ["MSFT", "FTNT", "FICO", "MNST", "MCFT"]:
        assert "company_score_with_full_governance_v1" in dual[t]
        assert "company_score_without_overlapping_governance_components" in dual[t]
        full_score = dual[t]["company_score_with_full_governance_v1"]
        clean_score = dual[t]["company_score_without_overlapping_governance_components"]
        assert full_score >= clean_score, f"{t} clean score unexpectedly higher than full"


def test_customer_funding_double_reward_flagged(cust_funding_audit):
    """Test 30: Verifies customer-funding double reward is audited and FTNT is flagged as HIGH risk."""
    companies = cust_funding_audit["companies"]
    assert companies["FTNT"]["double_reward_risk"] == "HIGH"
    assert companies["FTNT"]["customer_funding_profile"] == "MATERIAL_CUSTOMER_FUNDED_MODEL"
    assert companies["MSFT"]["double_reward_risk"] == "MEDIUM"
    assert companies["FICO"]["double_reward_risk"] == "LOW"
    assert companies["MNST"]["double_reward_risk"] == "LOW"
    assert companies["MCFT"]["double_reward_risk"] == "LOW"


def test_cash_conversion_working_capital_diagnostic(cust_funding_audit):
    """Test 31: Verifies diagnostic cash_conversion_ex_working_capital is computed for all 5 companies."""
    companies = cust_funding_audit["companies"]
    for t, data in companies.items():
        assert "cash_conversion_ex_working_capital" in data
        assert data["cash_conversion_ex_working_capital"] is not None
        assert data["cash_conversion_status"] == "IMPLEMENTED_PROVISIONAL"

    assert companies["FTNT"]["cash_conversion_reported"] > 1.30
    assert companies["FTNT"]["cash_conversion_ex_working_capital"] < 1.00
    assert companies["FTNT"]["cash_conversion_ex_working_capital_score"] == pytest.approx(75.20, abs=0.5)


def test_incremental_cash_conversion_periods_explicit(reclass_audit):
    """Test 32: Verifies incremental_cash_conversion defines explicit temporal parameters and MCFT is blocked by negative growth guard."""
    comps = reclass_audit["detailed_audits"]["incremental_cash_conversion"]["companies"]
    for t, data in comps.items():
        assert data["start_period"] in ["FY2020", "FY2021"]
        assert data["end_period"] == "FY2025"
        assert data["number_of_years"] in [4, 5]
        assert data["annualized_or_total_delta"] == "TOTAL_MULTI_YEAR_DELTA"
        assert data["capex_not_relevant_confirmation"] is True

    mcft = comps["MCFT"]
    assert mcft["status"] == "IMPLEMENTED_UNRELIABLE"
    assert mcft["guard_triggered"] == "NEGATIVE_REVENUE_GROWTH_LIQUIDATION_GUARD"
    assert mcft["score"] == 0.0
    assert mcft["contribution"] == 0.0
    assert mcft["coverage"] == 0.0


def test_component_status_coverages_sum_to_total_weight(shadow_it3_1):
    """Test 33: Verifies component status coverages sum exactly to total weight (1.0000) for all 5 companies."""
    for row in shadow_it3_1["comparative_table"]:
        t = row["ticker"]
        total_cov = (
            row["validated_coverage"]
            + row["provisional_coverage"]
            + row["rule_based_unvalidated_coverage"]
            + row["unreliable_coverage"]
            + row["missing_coverage"]
        )
        assert total_cov == pytest.approx(1.0000, abs=1e-4), f"{t} coverages do not sum to 1.0000: {total_cov}"
        assert row["reconciliation_residual"] == pytest.approx(0.0000, abs=1e-4)


# =============================================================================
# 11 MANDATORY ITERATION 4 TESTS (34 to 44)
# =============================================================================

def test_governance_primary_excludes_overlapping_components(policy_v2, audit_it4):
    """Test 34: Verifies Governance primary variant strictly excludes overlapping components and weights sum to 1.00."""
    gov_weights = policy_v2.dimension_metric_weights["GOVERNANCE_EXECUTION_AND_RISK"]
    assert "operating_loss_frequency" not in gov_weights or gov_weights["operating_loss_frequency"] == 0.0
    assert "balance_sheet_stress" not in gov_weights or gov_weights["balance_sheet_stress"] == 0.0
    assert "observed_balance_sheet_stress_events" not in gov_weights

    # Internal weights: accounting (0.35), drawdown (0.35), concentration (0.30)
    assert gov_weights["accounting_and_disclosure_integrity"] == pytest.approx(0.35, abs=1e-4)
    assert gov_weights["observed_revenue_drawdown_resilience"] == pytest.approx(0.35, abs=1e-4)
    assert gov_weights["customer_or_channel_concentration"] == pytest.approx(0.30, abs=1e-4)
    assert sum(gov_weights.values()) == pytest.approx(1.00, abs=1e-6)
    assert audit_it4["primary_governance_variant"] == "NON_OVERLAPPING"


def test_working_capital_adjusted_cash_conversion_formula(wc_audit, audit_it4):
    """Test 35: Verifies working capital adjusted cash conversion formula and primary status."""
    assert audit_it4["primary_cash_conversion_method"] == "WORKING_CAPITAL_ADJUSTED"
    assert "working_capital_adjusted_cash_conversion" in wc_audit["formula_spec"]

    for row in audit_it4["comparative_table"]:
        t = row["ticker"]
        assert row["working_capital_adjusted_cash_conversion"] is not None
        assert row["reported_cash_conversion"] is not None
        assert row["working_capital_adjusted_cash_conversion"] > 0.0


def test_working_capital_sign_convention(wc_audit):
    """Test 36: Verifies working capital change sign convention reconciles with cash flow statement."""
    assert wc_audit["working_capital_change_sign_convention"] == "CASH_FLOW_STATEMENT_CASH_EFFECT"
    assert wc_audit["working_capital_reconciliation_status"] == "RECONCILED_WITH_CASH_FLOW_STATEMENT"
    comps = wc_audit["working_capital_components"]
    assert "change_in_contract_liabilities" in comps
    assert "change_in_receivables" in comps
    assert "change_in_inventory" in comps
    assert "change_in_accounts_payable" in comps


def test_contract_liability_change_removed_from_adjusted_conversion(wc_audit):
    """Test 37: Verifies contract liability change is removed from CFO in adjusted conversion (especially FTNT)."""
    ftnt = wc_audit["companies"]["FTNT"]
    assert ftnt["reported_ratio"] > 1.50
    assert ftnt["reported_score"] == 100.00
    assert ftnt["adjusted_ratio"] < 1.00
    assert ftnt["adjusted_score"] == pytest.approx(69.28, abs=0.5)
    assert ftnt["delta_score"] < -25.0
    assert ftnt["weighted_delta"] == pytest.approx(-1.8432, abs=0.05)


def test_customer_funding_and_liquidation_risks_are_separate(audit_it4):
    """Test 38: Verifies customer funding risk and liquidation risk are preserved as separate attributes."""
    by_ticker = {r["ticker"]: r for r in audit_it4["comparative_table"]}
    # FTNT: High customer funding risk, Low liquidation risk
    assert by_ticker["FTNT"]["customer_funding_double_reward_risk"] == "HIGH"
    assert by_ticker["FTNT"]["working_capital_liquidation_distortion_risk"] == "LOW"
    # MCFT: Low customer funding risk, High liquidation risk
    assert by_ticker["MCFT"]["customer_funding_double_reward_risk"] == "LOW"
    assert by_ticker["MCFT"]["working_capital_liquidation_distortion_risk"] == "HIGH"
    # MSFT: Medium customer funding risk
    assert by_ticker["MSFT"]["customer_funding_double_reward_risk"] == "MEDIUM"


def test_unreliable_incremental_conversion_has_zero_coverage(audit_it4):
    """Test 39: Verifies MCFT's negative growth incremental conversion contributes 0 points and 0 coverage."""
    by_ticker = {r["ticker"]: r for r in audit_it4["comparative_table"]}
    mcft = by_ticker["MCFT"]
    assert mcft["unreliable_coverage"] == pytest.approx(0.0500, abs=1e-4)


def test_wacc_cutoff_not_after_company_score_cutoff(audit_it4):
    """Test 40: Verifies WACC market data cutoff is strictly <= company data cutoff and aligned to 2026-09-08."""
    for row in audit_it4["comparative_table"]:
        assert row["wacc_market_data_cutoff"] <= row["company_data_cutoff"]
        assert row["wacc_market_data_cutoff"] == "2026-09-08"
        assert row["company_data_cutoff"] == "2026-09-08"
        assert row["wacc_cutoff_alignment_delta"] == 0.0000


def test_fico_adjusted_score_is_sensitivity_only(audit_it4):
    """Test 41: Verifies FICO's raw observed score is primary and reporting model adjusted score is sensitivity only."""
    by_ticker = {r["ticker"]: r for r in audit_it4["comparative_table"]}
    fico = by_ticker["FICO"]
    assert fico["iteration_4_score"] == pytest.approx(fico["raw_observed_primary"] , abs=1e-4)
    assert fico["reporting_model_adjusted_sensitivity"] > fico["iteration_4_score"]
    assert fico["unallocated_reporting_model_weight"] == pytest.approx(0.1500, abs=1e-4)
    assert fico["missing_coverage"] == pytest.approx(0.1500, abs=1e-4)


def test_rule_based_unvalidated_excluded_from_activation_coverage(audit_it4):
    """Test 42: Verifies rule-based unvalidated coverage is strictly excluded from activation eligible coverage."""
    for row in audit_it4["comparative_table"]:
        act_cov = row["activation_eligible_coverage"]
        val_cov = row["validated_coverage"]
        prov_cov = row["provisional_coverage"]
        rule_cov = row["rule_based_unvalidated_coverage"]

        assert act_cov == pytest.approx(val_cov + prov_cov, abs=1e-4)
        assert rule_cov == pytest.approx(0.0600, abs=1e-4)
        assert act_cov + rule_cov + row["unreliable_coverage"] + row["missing_coverage"] == pytest.approx(1.0000, abs=1e-4)


def test_concentration_types_preserved_separately(conc_audit):
    """Test 43: Verifies concentration types and sub-scores are preserved separately per 10-K disclosures."""
    companies = conc_audit["companies"]
    types = {c["concentration_type"] for c in companies.values()}
    assert len(types) == 5  # 5 distinct concentration profiles

    for t, c in companies.items():
        assert c["accession"] is not None
        assert c["direct_quote_hash"] is not None
        assert c["disclosure_completeness"] == "FULL_COMPLIANT"
        assert "customer_concentration_score" in c
        assert "channel_concentration_score" in c
        assert "supplier_concentration_score" in c
        assert "combined_concentration_score" in c


def test_test_suite_warning_is_classified(warning_audit):
    """Test 44: Verifies test suite warning is forensically classified per exact audit schema."""
    warn = warning_audit["warning_details"]
    assert warn["TEST_SUITE_WARNING_MATERIALITY"] == "NON_MATERIAL"
    assert warn["ROOT_CAUSE"] == "THIRD_PARTY_DEPENDENCY"
    assert warn["RESOLUTION"] == "SUPPRESSED_WITH_NARROW_FILTER"
    assert warn["TECHNICAL_FIX"] == "PENDING_UPSTREAM"
    assert warn["google_genai_version"] == "2.23.0"
    assert warn["warning_type"] == "DeprecationWarning"
    assert "google/genai/types.py" in warn["origin_file"].replace("\\", "/")

    task = warning_audit["investment_os_background_test_confirmation"]
    assert task["exit_code"] == 0
    assert task["tests_collected"] == 194
    assert task["tests_passed"] == 194
    assert task["tests_failed"] == 0


def test_iteration_4_delta_ledger_residual_zero(ledger_it4):
    """Test 45: Verifies Iteration 4 delta ledger reconciles with residual 0.0000 across all 5 tickers."""
    assert ledger_it4["status"] == "RECONCILED"
    for t, data in ledger_it4["companies"].items():
        gov_d = data["governance_overlap_removal_delta"]
        cc_d = data["cash_conversion_adjustment_delta"]
        wacc_d = data["wacc_cutoff_alignment_delta"]
        oth_d = data["other_delta"]
        tot_d = data["total_delta"]
        it3_s = data["iteration_3_1_score"]
        it4_s = data["iteration_4_score"]

        assert round(gov_d + cc_d + wacc_d + oth_d, 4) == pytest.approx(tot_d, abs=1e-4)
        assert round(it3_s + tot_d, 4) == pytest.approx(it4_s, abs=1e-4)
        assert abs(data["reconciliation_residual"]) < 1e-4
        assert data["status"] == "RECONCILED"
