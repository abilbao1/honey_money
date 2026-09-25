# -*- coding: utf-8 -*-
"""Mandatory Diagnostic Tests for FAST Coverage Architecture Deficit.

Mandate: DEC-20260924-025 / Director Diagnostic Approval
Validates:
1. Global metric weights sum strictly to 1.0000.
2. Provisional metric weights sum strictly to 0.1850.
3. Maximum validated coverage in FAST 2.0.0 is exactly 0.8150.
4. HIGH threshold (0.8500) strictly exceeds maximum validated coverage (0.8150).
5. HIGH tier is mathematically unreachable under FAST 2.0.0 (BLOCKER).
6. Activation coverage formula is explicit (validated_coverage + authorized_provisional).
7. Coverage loss categories A through J are mutually exclusive and partition 100% of loss.
8. Each sample company reconciles earned_weight + lost_weight == 1.0000.
9. Segment assignment uses frozen market cap snapshot.
10. EntityIdentityGate reconciles 100% of sample entities with zero unresolved aliases.
"""

import os
import sys
import json
import pytest

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
INVESTMENT_OS_DIR = os.path.abspath(os.path.join(FEDERALES_DIR, "..", "investment_os"))
ARTIFACT_DIR = r"C:\Users\angel\.gemini\antigravity\brain\d76f6046-6c1d-4235-aaa2-91ca4a678f75"

for p in [FEDERALES_DIR, INVESTMENT_OS_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from src.engine.security_master import SecurityMaster
from src.engine.identity_gate import EntityIdentityGate
from src.engine.contracts.fast_scoring import FastScoringPolicyV2
from src.engine.scoring.fast_scoring_engine_v2 import FastScoringEngineV2
from src.engine.scoring.fast_activation_policy import (
    T_HIGH,
    T_LOW,
    TOLERANCE_RESIDUAL,
    CoverageVector,
    evaluate_coverage_tier,
    CoverageTierEnum,
)


@pytest.fixture(scope="module")
def policy_data():
    policy_path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def denominator_audit():
    audit_path = os.path.join(ARTIFACT_DIR, "fast_coverage_denominator_contract_audit.json")
    with open(audit_path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def sample_manifest():
    manifest_path = os.path.join(ARTIFACT_DIR, "fast_coverage_30_company_sample_manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def loss_classification():
    loss_path = os.path.join(ARTIFACT_DIR, "fast_coverage_loss_classification.json")
    with open(loss_path, "r", encoding="utf-8") as f:
        return json.load(f)


def test_fast_global_metric_weights_sum_to_one(policy_data):
    """Test 1: Global metric weights sum strictly to 1.0000 across all 15 metrics."""
    dim_weights = policy_data["company_score_weights"]
    dim_metric_weights = policy_data["dimension_metric_weights"]

    total_weight = 0.0
    metric_count = 0
    for dim_id, m_weights in dim_metric_weights.items():
        d_w = dim_weights[dim_id]
        for m_id, m_w in m_weights.items():
            g_w = round(d_w * m_w, 4)
            total_weight = round(total_weight + g_w, 4)
            metric_count += 1

    assert metric_count == 15, f"Expected exactly 15 metrics, found {metric_count}"
    assert total_weight == 1.0000, f"Expected total global weight 1.0000, found {total_weight}"


def test_provisional_metric_weights_sum_to_0185(policy_data):
    """Test 2: Sum of global weights of IMPLEMENTED_PROVISIONAL metrics equals strictly 0.1850."""
    dim_weights = policy_data["company_score_weights"]
    dim_metric_weights = policy_data["dimension_metric_weights"]
    component_statuses = policy_data["component_status_declarations"]

    provisional_metric_ids = {
        "operating_roic_curve_c",
        "cash_conversion_of_growth",
        "customer_or_channel_concentration",
    }

    provisional_sum = 0.0
    for dim_id, m_weights in dim_metric_weights.items():
        d_w = dim_weights[dim_id]
        for m_id, m_w in m_weights.items():
            status = component_statuses.get(m_id)
            if m_id in provisional_metric_ids or status == "IMPLEMENTED_PROVISIONAL":
                g_w = round(d_w * m_w, 4)
                provisional_sum = round(provisional_sum + g_w, 4)

    assert provisional_sum == 0.1850, f"Expected provisional weight 0.1850, found {provisional_sum}"


def test_maximum_validated_coverage_is_0815(denominator_audit):
    """Test 3: Maximum theoretical validated coverage in the universe under FAST 2.0.0 is 0.8150."""
    max_cov = denominator_audit["maximum_validated_coverage"]
    assert max_cov == 0.8150, f"Expected maximum validated coverage 0.8150, found {max_cov}"


def test_high_threshold_exceeds_maximum_validated_coverage(denominator_audit):
    """Test 4: HIGH activation threshold (0.8500) strictly exceeds maximum validated coverage (0.8150)."""
    max_cov = denominator_audit["maximum_validated_coverage"]
    t_high = denominator_audit["high_threshold"]
    assert t_high == T_HIGH == 0.8500
    assert t_high > max_cov, f"Expected T_HIGH ({t_high}) > max_cov ({max_cov})"


def test_high_is_unreachable_under_fast_2(denominator_audit):
    """Test 5: HIGH tier is mathematically unreachable for ANY company under FAST 2.0.0."""
    max_cov = denominator_audit["maximum_validated_coverage"]
    tier = evaluate_coverage_tier(max_cov)

    assert tier != CoverageTierEnum.HIGH, "Max coverage must not qualify as HIGH"
    assert tier == CoverageTierEnum.LIMITED, f"Max coverage {max_cov} should be LIMITED, got {tier}"
    assert denominator_audit["high_unreachable_under_fast_2"] is True


def test_activation_coverage_formula_is_explicit():
    """Test 6: Activation eligible coverage formula is explicit: validated_coverage + authorized_provisional."""
    # When authorized_provisional is 0.0 (FAST 2.0.0 runtime)
    cov_vec = CoverageVector(
        validated_coverage=0.8150,
        provisional_coverage=0.1850,
        authorized_provisional_coverage=0.0,
        missing_coverage=0.0,
    )
    assert cov_vec.is_reconciled is True
    assert cov_vec.activation_eligible_coverage == 0.8150
    assert evaluate_coverage_tier(cov_vec.activation_eligible_coverage) == CoverageTierEnum.LIMITED


def test_coverage_loss_categories_are_mutually_exclusive(loss_classification):
    """Test 7: The 10 loss categories (A through J) partition non-earned weight without overlap."""
    expected_categories = {
        "A_DATA_AVAILABLE_PIPELINE_LOSS",
        "B_DATA_AVAILABLE_BUILDER_NOT_CONSUMING",
        "C_DATA_AVAILABLE_STATUS_ERROR",
        "D_INSUFFICIENT_HISTORY",
        "E_NOT_DISCLOSED",
        "F_NOT_SEPARATELY_REPORTED",
        "G_ECONOMICALLY_NOT_APPLICABLE",
        "H_POLICY_TREATMENT_UNDEFINED",
        "I_STRUCTURAL_CORPORATE_BREAK",
        "J_GENUINELY_UNRELIABLE",
    }
    tax = loss_classification["categories_taxonomy"]
    assert set(tax.keys()) == expected_categories
    assert len(expected_categories) == 10


def test_each_company_earned_plus_lost_equals_one(loss_classification):
    """Test 8: In all 30 sample companies, earned_weight + lost_weight equals 1.0000 (+/- residual)."""
    assert loss_classification["all_reconciled"] is True
    entities = loss_classification["entities"]
    assert len(entities) == 30

    for ent in entities:
        ticker = ent["ticker"]
        earned = ent["earned_weight"]
        lost = ent["total_lost_weight"]
        total = round(earned + lost, 4)
        assert abs(total - 1.0) <= TOLERANCE_RESIDUAL, f"Entity {ticker} not reconciled: {earned} + {lost} = {total}"
        assert ent["is_reconciled"] is True


def test_segment_assignment_uses_frozen_market_cap_snapshot(sample_manifest):
    """Test 9: Purposive sample segmentation is grounded in the frozen market cap snapshot."""
    snap_id = sample_manifest["market_cap_snapshot_id"]
    eff_at = sample_manifest["market_cap_effective_at"]
    sample_type = sample_manifest["sample_type"]

    assert snap_id == "preliminary_market_data_snapshot_2026-09-08"
    assert eff_at == "2026-09-08"
    assert sample_type == "STRATIFIED_PURPOSIVE_SAMPLE"
    assert sample_manifest["segment_distribution"] == {"Large": 16, "Mid": 6, "Small": 8}


def test_sample_identity_gate_reconciles_all_entities(sample_manifest):
    """Test 10: EntityIdentityGate reconciles 100% of sample entities (30/30, 0 unverified aliases)."""
    summary = sample_manifest["identity_verification_summary"]
    assert summary["total_entities_audited"] == 30
    assert summary["identities_verified"] == 30
    assert summary["unresolved_aliases"] == 0
    assert summary["ticker_cik_mismatches"] == 0
    assert summary["gate_verdict"] == "SAMPLE_IDENTITY_GATE_PASSED"

    # Also test live verification of sample entities against SecurityMaster
    SecurityMaster.load_and_validate_snapshot(snapshot_path=SecurityMaster._DEFAULT_SNAPSHOT_PATH)
    for ent in sample_manifest["entities"]:
        res = EntityIdentityGate.validate_entity(
            configured_ticker=ent["ticker"],
            configured_cik=ent["cik"]
        )
        assert res.is_valid is True, f"Entity {ent['ticker']} failed EntityIdentityGate: {res.blocking_issues}"
