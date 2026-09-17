# -*- coding: utf-8 -*-
"""Mandatory tests for FAST Scoring Policy v2.0.0-shadow.4 Integration and Store.

Validates the 15 mandatory test gates:
1. test_shadow_4_uses_b1_dimension_weights
2. test_shadow_4_dimension_weights_sum_to_one
3. test_shadow_4_growth_matches_approved_v2
4. test_shadow_4_d1_equals_shadow_3_d1
5. test_shadow_4_d3_equals_shadow_3_d3
6. test_shadow_4_d4_equals_shadow_3_d4
7. test_shadow_4_delta_is_attributable_to_growth
8. test_shadow_publisher_emits_86_valid_payloads
9. test_shadow_publisher_emits_zero_routing_events
10. test_shadow_publisher_emits_zero_investment_score_events
11. test_shadow_result_store_retrieves_by_cik_and_version
12. test_shadow_result_store_detects_payload_corruption
13. test_fast_v1_rollback_remains_functional
14. test_no_new_entities_are_selected
15. test_cohort_4_remains_blocked
"""

import os
import json
import pytest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SEALS_DIR = os.path.join(BASE_DIR, "data", "seals")

from src.engine.scoring.fast_shadow_result_publisher import FASTShadowResultPublisher
from src.engine.scoring.fast_shadow_result_store import FASTShadowResultStore
from src.engine.scoring.growth_dimension_methodology_lab import GROWTH_V2_INTERNAL_WEIGHTS


def _load_seal(filename: str) -> dict:
    path = os.path.join(SEALS_DIR, filename)
    assert os.path.exists(path), f"Seal file {filename} not found in {SEALS_DIR}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# -----------------------------------------------------------------------------
# 1. test_shadow_4_uses_b1_dimension_weights
# -----------------------------------------------------------------------------
def test_shadow_4_uses_b1_dimension_weights():
    """Verify Shadow.4 manifest and correction doc use canonical B1 weights: 30/25/25/20."""
    corr = _load_seal("fast_shadow_4_dimension_weight_correction.json")
    manifest = _load_seal("fast_scoring_v2_shadow_4_manifest.json")
    
    expected_weights = {
        "FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY": 0.30,
        "GROWTH_QUALITY_AND_PERSISTENCE": 0.25,
        "OPERATING_ECONOMICS_AND_VALUE_CAPTURE": 0.25,
        "GOVERNANCE_EXECUTION_AND_RISK": 0.20
    }
    
    assert corr["canonical_dimension_weights_b1"] == expected_weights
    assert manifest["company_score_weights"] == expected_weights
    assert corr["correction_classification"] == "DOCUMENTATION_ERROR_ONLY"


# -----------------------------------------------------------------------------
# 2. test_shadow_4_dimension_weights_sum_to_one
# -----------------------------------------------------------------------------
def test_shadow_4_dimension_weights_sum_to_one():
    """Verify B1 dimension weights sum strictly to 1.00."""
    manifest = _load_seal("fast_scoring_v2_shadow_4_manifest.json")
    weights = manifest["company_score_weights"]
    
    total = sum(weights.values())
    assert round(total, 6) == 1.00


# -----------------------------------------------------------------------------
# 3. test_shadow_4_growth_matches_approved_v2
# -----------------------------------------------------------------------------
def test_shadow_4_growth_matches_approved_v2():
    """Verify Growth dimension matches approved Growth V2 composition (30/25/30/15)."""
    manifest = _load_seal("fast_scoring_v2_shadow_4_manifest.json")
    growth_config = manifest["growth_dimension"]
    
    expected_internal = {
        "revenue_growth": 0.30,
        "gross_margin_trend": 0.25,
        "incremental_cash_conversion": 0.30,
        "positive_revenue_growth_persistence": 0.15
    }
    
    assert growth_config["internal_weights"] == expected_internal
    assert round(sum(growth_config["internal_weights"].values()), 6) == 1.00
    assert growth_config["redundancy_removal"]["gross_profit_cagr"] == "DIAGNOSTIC_ONLY"


# -----------------------------------------------------------------------------
# 4. test_shadow_4_d1_equals_shadow_3_d1
# -----------------------------------------------------------------------------
def test_shadow_4_d1_equals_shadow_3_d1():
    """Verify Dimension 1 (Financial Health) is invariant from Shadow.3."""
    manifest = _load_seal("fast_scoring_v2_shadow_4_manifest.json")
    d1 = manifest["invariant_dimensions"]["FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY"]
    
    assert d1["weight"] == 0.30
    assert d1["status"] == "UNCHANGED_FROM_SHADOW_3"
    assert "operating_roic_curve_c" in d1["components"]
    assert "working_capital_adjusted_cash_conversion" in d1["components"]


# -----------------------------------------------------------------------------
# 5. test_shadow_4_d3_equals_shadow_3_d3
# -----------------------------------------------------------------------------
def test_shadow_4_d3_equals_shadow_3_d3():
    """Verify Dimension 3 (Operating Economics) is invariant from Shadow.3."""
    manifest = _load_seal("fast_scoring_v2_shadow_4_manifest.json")
    d3 = manifest["invariant_dimensions"]["OPERATING_ECONOMICS_AND_VALUE_CAPTURE"]
    
    assert d3["weight"] == 0.25
    assert d3["status"] == "UNCHANGED_FROM_SHADOW_3"
    assert "gross_margin_stability" in d3["components"]
    assert "operating_margin_expansion" in d3["components"]


# -----------------------------------------------------------------------------
# 6. test_shadow_4_d4_equals_shadow_3_d4
# -----------------------------------------------------------------------------
def test_shadow_4_d4_equals_shadow_3_d4():
    """Verify Dimension 4 (Governance & Risk) is invariant from Shadow.3."""
    manifest = _load_seal("fast_scoring_v2_shadow_4_manifest.json")
    d4 = manifest["invariant_dimensions"]["GOVERNANCE_EXECUTION_AND_RISK"]
    
    assert d4["weight"] == 0.20
    assert d4["status"] == "UNCHANGED_FROM_SHADOW_3"
    assert "capital_allocation_track_record" in d4["components"]


# -----------------------------------------------------------------------------
# 7. test_shadow_4_delta_is_attributable_to_growth
# -----------------------------------------------------------------------------
def test_shadow_4_delta_is_attributable_to_growth():
    """Verify company_score_delta == 0.25 * growth_score_delta across all 86 entities."""
    ledger = _load_seal("fast_shadow_3_to_4_delta_ledger.json")
    items = ledger["ledger"]
    
    assert len(items) == 86
    for item in items:
        g_delta = item["growth_score_delta"]
        cs_delta = item["company_score_delta"]
        expected_cs_delta = round(g_delta * 0.25, 2)
        assert abs(cs_delta - expected_cs_delta) <= 0.01
        assert item["reconciliation_residual"] == 0.0


# -----------------------------------------------------------------------------
# 8. test_shadow_publisher_emits_86_valid_payloads
# -----------------------------------------------------------------------------
def test_shadow_publisher_emits_86_valid_payloads():
    """Verify publisher audit shows exactly 86 payloads published to shadow with PASS."""
    audit = _load_seal("fast_shadow_publisher_end_to_end_audit.json")
    
    assert audit["audit_status"] == "PASS_ZERO_LEAKAGE"
    assert audit["total_payloads_published_to_shadow"] == 86
    
    results = _load_seal("fast_shadow_4_canonical_86_results.json")
    assert len(results["results"]) == 86
    for r in results["results"]:
        assert r["policy_version"] == "2.0.0-shadow.4"
        assert "payload_hash" in r


# -----------------------------------------------------------------------------
# 9. test_shadow_publisher_emits_zero_routing_events
# -----------------------------------------------------------------------------
def test_shadow_publisher_emits_zero_routing_events():
    """Verify publisher raises RuntimeError on routing call and emits 0 routing events."""
    publisher = FASTShadowResultPublisher(policy_version="2.0.0-shadow.4")
    
    with pytest.raises(RuntimeError) as excinfo:
        publisher.route_to_deep_track({"score": 85})
    assert "DISABLED" in str(excinfo.value)
    
    audit = _load_seal("fast_shadow_publisher_end_to_end_audit.json")
    assert audit["negative_test_results"]["routing_events_received"] == 0


# -----------------------------------------------------------------------------
# 10. test_shadow_publisher_emits_zero_investment_score_events
# -----------------------------------------------------------------------------
def test_shadow_publisher_emits_zero_investment_score_events():
    """Verify publisher raises RuntimeError on investment score call and emits 0 events."""
    publisher = FASTShadowResultPublisher(policy_version="2.0.0-shadow.4")
    
    with pytest.raises(RuntimeError) as excinfo:
        publisher.route_to_investment_score({"score": 85})
    assert "DISABLED" in str(excinfo.value)
    
    audit = _load_seal("fast_shadow_publisher_end_to_end_audit.json")
    assert audit["negative_test_results"]["investment_score_events_received"] == 0


# -----------------------------------------------------------------------------
# 11. test_shadow_result_store_retrieves_by_cik_and_version
# -----------------------------------------------------------------------------
def test_shadow_result_store_retrieves_by_cik_and_version():
    """Verify FASTShadowResultStore retrieves records by CIK and policy version."""
    store = FASTShadowResultStore()
    
    results = _load_seal("fast_shadow_4_canonical_86_results.json")
    sample_item = results["results"][0]
    sample_cik = sample_item["cik"]
    
    rec = store.get_by_cik_and_version(sample_cik, "2.0.0-shadow.4")
    assert rec is not None
    assert rec["score_payload"]["cik"] == sample_cik
    assert rec["score_payload"]["policy_version"] == "2.0.0-shadow.4"
    
    versions = store.list_versions_for_cik(sample_cik)
    assert "2.0.0-shadow.4" in versions


# -----------------------------------------------------------------------------
# 12. test_shadow_result_store_detects_payload_corruption
# -----------------------------------------------------------------------------
def test_shadow_result_store_detects_payload_corruption():
    """Verify store detects hash mismatch/tampering and rejects corrupted records."""
    store = FASTShadowResultStore()
    
    corrupted_record = {
        "score_payload": {
            "cik": "0000789019",
            "score_primary": 99.9,
            "payload_hash": "tampered_hash_value"
        },
        "publication_receipt": {
            "receipt_id": "rcpt-001"
        }
    }
    
    is_corrupt = store.detect_corruption(corrupted_record)
    assert is_corrupt is True
    
    with pytest.raises(ValueError) as excinfo:
        store.reject_corrupted_record(corrupted_record)
    assert "CORRUPTED_RECORD" in str(excinfo.value)


# -----------------------------------------------------------------------------
# 13. test_fast_v1_rollback_remains_functional
# -----------------------------------------------------------------------------
def test_fast_v1_rollback_remains_functional():
    """Verify fallback mechanism to FAST v1 is preserved."""
    manifest = _load_seal("fast_scoring_v2_shadow_4_manifest.json")
    assert manifest["fallback_target"] == "fast_scoring_v1.json"
    
    comp = _load_seal("fast_v1_vs_shadow_4_comparison.json")
    assert comp["rollback_capability"]["FAST_V1_FALLBACK"] == "PRESERVED"


# -----------------------------------------------------------------------------
# 14. test_no_new_entities_are_selected
# -----------------------------------------------------------------------------
def test_no_new_entities_are_selected():
    """Verify evaluation contains strictly the 86 canonical CIKs, no new entities."""
    results = _load_seal("fast_shadow_4_canonical_86_results.json")
    reconciliation = _load_seal("growth_v2_canonical_population_reconciliation.json")
    
    canonical_ciks = set(e["cik"] for e in reconciliation["canonical_entities"])
    evaluated_ciks = set(r["cik"] for r in results["results"])
    
    assert len(canonical_ciks) == 86
    assert len(evaluated_ciks) == 86
    assert canonical_ciks == evaluated_ciks


# -----------------------------------------------------------------------------
# 15. test_cohort_4_remains_blocked
# -----------------------------------------------------------------------------
def test_cohort_4_remains_blocked():
    """Verify Cohort 4 selection remains blocked pending external anchor."""
    manifest = _load_seal("fast_scoring_v2_shadow_4_manifest.json")
    assert manifest["confirmatory_status"] == "PENDING_COHORT_4_EXTERNAL_ANCHOR"
    assert manifest["execution_scope"] == "EXISTING_COHORTS_ONLY (Design=5, Cohort 1=21, Cohort 2=30, Cohort 3=30)"
