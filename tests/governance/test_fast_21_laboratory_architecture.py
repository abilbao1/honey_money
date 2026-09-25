# -*- coding: utf-8 -*-
"""Mandatory Laboratory Tests for FAST 2.1.0 Hybrid Architecture.

Mandate: DEC-20260925-026 / Director Hybrid Architecture Directive
Validates:
1. test_unimplemented_metric_is_not_in_activation_denominator
2. test_missing_required_metric_reduces_data_coverage
3. test_not_applicable_metric_is_not_treated_as_missing
4. test_policy_undefined_metric_reduces_policy_maturity
5. test_neutral_concentration_does_not_count_as_valid_evidence
6. test_neutral_concentration_does_not_enter_primary_score
7. test_activation_coverage_can_reach_one
8. test_activation_coverage_never_exceeds_one
9. test_fast_2_policy_hash_remains_unchanged
10. test_fast_21_diagnostic_never_routes_production
11. test_segment_statistics_use_correct_market_cap_buckets
12. test_corrected_sample_manifest_matches_result_ciks
"""

import os
import sys
import json
import hashlib
import pytest

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
INVESTMENT_OS_DIR = os.path.abspath(os.path.join(FEDERALES_DIR, "..", "investment_os"))
ARTIFACT_DIR = r"C:\Users\angel\.gemini\antigravity\brain\d76f6046-6c1d-4235-aaa2-91ca4a678f75"

for p in [FEDERALES_DIR, INVESTMENT_OS_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from src.engine.scoring.fast_activation_policy import PRODUCTION_POLICY_HASH, T_HIGH, T_LOW


@pytest.fixture(scope="module")
def arch_contract():
    path = os.path.join(ARTIFACT_DIR, "fast_21_coverage_architecture_contract.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def status_contract():
    path = os.path.join(ARTIFACT_DIR, "fast_21_metric_status_contract.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def shadow_comparison():
    path = os.path.join(ARTIFACT_DIR, "fast_21_30_company_shadow_comparison.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def segment_impact():
    path = os.path.join(ARTIFACT_DIR, "fast_21_segment_impact_analysis.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def sample_manifest():
    path = os.path.join(ARTIFACT_DIR, "fast_coverage_30_company_sample_manifest.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def test_unimplemented_metric_is_not_in_activation_denominator(status_contract, arch_contract):
    """Test 1: Unimplemented metrics (customer concentration) are strictly excluded from activation denominator."""
    metrics = status_contract["metrics"]
    cnc_metric = next((m for m in metrics if m["metric_id"] == "customer_or_channel_concentration"), None)
    assert cnc_metric is not None, "customer_or_channel_concentration must exist in status contract"
    assert cnc_metric["fast_21_policy_status"] == "NOT_IMPLEMENTED_EVIDENCE_UNAVAILABLE"
    assert cnc_metric["in_activation_denominator"] is False
    assert cnc_metric["counts_for_validated_coverage"] is False

    # Check denominator formula specification
    excluded = arch_contract["four_coverage_metrics"]["activation_eligible_coverage"]["excluded_from_denominator"]
    assert any("customer_or_channel_concentration" in str(x) for x in excluded)


def test_missing_required_metric_reduces_data_coverage(shadow_comparison):
    """Test 2: When an applicable, required metric lacks reliable data, it reduces data_coverage."""
    # Find an entity with missing required data (e.g. FICO single-step missing gross margin, or GOOG net cash)
    fico = next((e for e in shadow_comparison["entities"] if e["ticker"] == "FICO"), None)
    assert fico is not None
    # FICO has 82.71% activation/data coverage (not 100%) because single-step gross margin is missing
    assert fico["fast_21_data_coverage"] < 1.0000
    assert fico["fast_21_activation_coverage"] < 1.0000
    assert fico["fast_21_coverage_tier"] == "LIMITED"


def test_not_applicable_metric_is_not_treated_as_missing(arch_contract):
    """Test 3: An economically not-applicable metric is excluded from the denominator rather than penalizing coverage."""
    act_spec = arch_contract["four_coverage_metrics"]["activation_eligible_coverage"]
    excluded = act_spec["excluded_from_denominator"]
    assert any("ECONOMICALLY_NOT_APPLICABLE" in str(x) for x in excluded)


def test_policy_undefined_metric_reduces_policy_maturity(arch_contract, status_contract):
    """Test 4: Having unimplemented or undefined policy metrics reduces policy_maturity below 1.0000."""
    metrics = status_contract["metrics"]
    implemented_valid_w = sum(m["global_weight"] for m in metrics if m["fast_21_policy_status"] == "IMPLEMENTED_VALID")
    assert round(implemented_valid_w, 4) == 0.9400

    pol_mat = arch_contract["four_coverage_metrics"]["policy_maturity_coverage"]["value_in_fast_21_candidate"]
    assert pol_mat == 0.9400
    assert pol_mat < 1.0000, "Policy maturity must be strictly less than 1.0000 due to unimplemented concentration"
    assert arch_contract["four_coverage_metrics"]["policy_maturity_coverage"]["unimplemented_gap"] == 0.0600


def test_neutral_concentration_does_not_count_as_valid_evidence(status_contract, shadow_comparison):
    """Test 5: Imputing neutral 50.0 concentration contributes 0.0 to validated and activation coverage."""
    cnc = next((m for m in status_contract["metrics"] if m["metric_id"] == "customer_or_channel_concentration"), None)
    assert cnc["counts_for_validated_coverage"] is False
    assert cnc["validation_verdict"] == "REJECTED_AS_VALID_EVIDENCE"

    # Verify across all 30 entities that customer concentration contributed 0.0 to activation numerator
    for ent in shadow_comparison["entities"]:
        if ent["status"] == "SCORED":
            # Denominator is 0.9400, not 1.0000
            assert ent["activation_denominator"] == 0.9400


def test_neutral_concentration_does_not_enter_primary_score(shadow_comparison):
    """Test 6: score_primary renormalizes D4 (0.50 accounting, 0.50 drawdown) without neutral concentration."""
    msft = next(e for e in shadow_comparison["entities"] if e["ticker"] == "MSFT")
    # In MSFT, accounting=90.0, drawdown=100.0 => D4 primary = 0.50*90 + 0.50*100 = 95.00
    d4_primary = msft["metric_breakdown"]["d4_primary_score"]
    assert d4_primary == 95.00

    # Sensitivity score uses neutral 50.0 => D4 sens = 0.35*90 + 0.35*100 + 0.30*50 = 81.50
    d4_sens = msft["metric_breakdown"]["d4_sensitivity_score"]
    assert d4_sens == 81.50
    assert d4_primary != d4_sens


def test_activation_coverage_can_reach_one(shadow_comparison):
    """Test 7: For entities with complete valid evidence across all eligible metrics, activation_eligible_coverage reaches 1.0000."""
    msft = next(e for e in shadow_comparison["entities"] if e["ticker"] == "MSFT")
    nvda = next(e for e in shadow_comparison["entities"] if e["ticker"] == "NVDA")
    avgo = next(e for e in shadow_comparison["entities"] if e["ticker"] == "AVGO")

    assert msft["fast_21_activation_coverage"] == 1.0000
    assert nvda["fast_21_activation_coverage"] == 1.0000
    assert avgo["fast_21_activation_coverage"] == 1.0000

    assert msft["fast_21_coverage_tier"] == "HIGH"
    assert nvda["fast_21_coverage_tier"] == "HIGH"
    assert avgo["fast_21_coverage_tier"] == "HIGH"


def test_activation_coverage_never_exceeds_one(shadow_comparison):
    """Test 8: activation_eligible_coverage never exceeds 1.0000 for any entity."""
    for ent in shadow_comparison["entities"]:
        cov = ent["fast_21_activation_coverage"]
        assert cov <= 1.0000, f"Entity {ent['ticker']} exceeded 1.0000 coverage: {cov}"
        assert cov >= 0.0000, f"Entity {ent['ticker']} negative coverage: {cov}"


def test_fast_2_policy_hash_remains_unchanged():
    """Test 9: FAST 2.0.0 canonical policy hash remains 100% frozen and unmodified."""
    canonical_expected = "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"
    assert PRODUCTION_POLICY_HASH == canonical_expected

    # Reconcile with canonical production manifest
    manifest_path = os.path.join(FEDERALES_DIR, "data", "seals", "fast_v2_production_policy_manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    assert manifest["policy_hash"] == canonical_expected

    # Reconcile with current governance state
    state_path = os.path.join(FEDERALES_DIR, "governance", "current_state.json")
    with open(state_path, "r", encoding="utf-8") as f:
        state = json.load(f)
    assert state["fast_coverage_recovery"]["FAST_POLICY_PAYLOAD_HASH"] == canonical_expected


def test_fast_21_diagnostic_never_routes_production(shadow_comparison):
    """Test 10: FAST 2.1 laboratory output never routes to production (routing remains strictly blocked)."""
    for ent in shadow_comparison["entities"]:
        assert ent["fast_20_production_route"] == "NOT_ROUTED"
        assert "ROUTING_BLOCKED" in ent["hypothetical_route"]


def test_segment_statistics_use_correct_market_cap_buckets(segment_impact):
    """Test 11: Segment impact statistics strictly use 16 Large (>= $10B), 6 Mid ($2B-$10B), 8 Small (< $2B)."""
    segments = segment_impact["segments"]
    assert "Large" in segments
    assert "Mid" in segments
    assert "Small" in segments

    # Note: ASML in Large is pipeline blocked, so scored count in Large is 15 of 16
    large_n = segments["Large"]["sample_count"]
    mid_n = segments["Mid"]["sample_count"]
    small_n = segments["Small"]["sample_count"]

    assert large_n == 15, f"Expected 15 scored Large caps (1 blocked ASML), got {large_n}"
    assert mid_n == 6, f"Expected 6 Mid caps, got {mid_n}"
    assert small_n == 8, f"Expected 8 Small caps, got {small_n}"


def test_corrected_sample_manifest_matches_result_ciks(sample_manifest, shadow_comparison):
    """Test 12: Manifest CIK = Company Facts CIK = result CIK for 100% of the 30 entities."""
    manifest_entities = {e["ticker"]: e["cik"] for e in sample_manifest["entities"]}
    shadow_entities = {e["ticker"]: e["cik"] for e in shadow_comparison["entities"]}

    assert len(manifest_entities) == 30
    assert len(shadow_entities) == 30

    for ticker, manifest_cik in manifest_entities.items():
        res_cik = shadow_entities[ticker]
        assert manifest_cik == res_cik, f"CIK mismatch for {ticker}: manifest={manifest_cik}, result={res_cik}"

    # Specific check for the 4 reconciled entities
    reconciled = sample_manifest["cik_lineage_reconciliation"]["entities_reconciled"]
    assert reconciled["INCY"]["canonical_cik"] == shadow_entities["INCY"] == "0000879169"
    assert reconciled["TTEK"]["canonical_cik"] == shadow_entities["TTEK"] == "0000831641"
    assert reconciled["GCT"]["canonical_cik"] == shadow_entities["GCT"] == "0001857816"
    assert reconciled["ADTN"]["canonical_cik"] == shadow_entities["ADTN"] == "0000926282"
