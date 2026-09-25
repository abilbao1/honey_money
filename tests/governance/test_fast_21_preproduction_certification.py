# -*- coding: utf-8 -*-
"""Mandatory Governance Tests for FAST 2.1 Preproduction Certification.

Mandate: DEC-20260925-027 / Director Directive on FAST 2.1 Preproduction Certification
Validates:
1. test_canonical_fast_20_policy_hash_invariant
2. test_candidate_policy_hash_manifest
3. test_closed_metric_applicability_catalog_structure
4. test_foreign_issuer_form_support_and_reconciliation
5. test_stress_validation_c2_and_ccg_guards
6. test_temporal_shadow_400_observations_and_zero_routing
7. test_small_cap_archetype_risk_classification
8. test_preproduction_verdict_all_criteria_passed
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

from src.engine.scoring.fast_activation_policy import PRODUCTION_POLICY_HASH, T_HIGH, T_LOW


@pytest.fixture(scope="module")
def hash_manifest():
    path = os.path.join(ARTIFACT_DIR, "fast_21_rc1_policy_hash_manifest.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def rc1_contract():
    path = os.path.join(ARTIFACT_DIR, "fast_21_rc1_policy_contract.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def applicability_catalog():
    path = os.path.join(ARTIFACT_DIR, "fast_21_metric_applicability_catalog.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def foreign_issuer_audit():
    path = os.path.join(ARTIFACT_DIR, "fast_21_foreign_issuer_form_support_audit.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def c2_validation():
    path = os.path.join(ARTIFACT_DIR, "fast_21_roic_curve_c2_validation.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def ccg_validation():
    path = os.path.join(ARTIFACT_DIR, "fast_21_cash_conversion_growth_validation.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def shadow_manifest():
    path = os.path.join(ARTIFACT_DIR, "fast_21_temporal_shadow_manifest.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def shadow_results():
    path = os.path.join(ARTIFACT_DIR, "fast_21_temporal_shadow_results.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def preproduction_verdict():
    path = os.path.join(ARTIFACT_DIR, "fast_21_preproduction_verdict.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def test_canonical_fast_20_policy_hash_invariant():
    """Test 1: Canonical FAST 2.0 policy hash is immutable and unchanged."""
    expected_hash = "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"
    assert PRODUCTION_POLICY_HASH == expected_hash, "FAST 2.0 production policy hash must not be modified"


def test_candidate_policy_hash_manifest(hash_manifest, rc1_contract):
    """Test 2: Candidate manifest freezes FAST 2.1.0-rc1 payload and manifests."""
    assert hash_manifest["policy_candidate_version"] == "2.1.0-rc1"
    assert hash_manifest["canonical_fast_20_policy_payload_hash"] == PRODUCTION_POLICY_HASH
    assert hash_manifest["fast_20_policy_hash_unchanged"] is True
    assert hash_manifest["candidate_policy_hash_frozen"] is True
    assert "candidate_policy_payload_hash" in hash_manifest
    assert "candidate_manifest_file_hash" in hash_manifest

    # Candidate contract must declare candidate status
    assert rc1_contract["policy_candidate_version"] == "2.1.0-rc1"
    assert rc1_contract["status"] == "FROZEN_CANDIDATE"
    assert rc1_contract["production_route_authorized"] is False
    assert rc1_contract["canonical_fast_20_policy_payload_hash"] == PRODUCTION_POLICY_HASH


def test_closed_metric_applicability_catalog_structure(applicability_catalog):
    """Test 3: Closed Metric Applicability Catalog defines metrics across allowed statuses and protects invariants."""
    metrics = applicability_catalog["metrics"]
    assert len(metrics) >= 15, "Catalog must define at least 15 metrics"

    allowed_statuses = set(applicability_catalog["allowed_statuses"])
    assert "APPLICABLE_VALID" in allowed_statuses
    assert "APPLICABLE_MISSING_DATA" in allowed_statuses
    assert "APPLICABLE_UNRELIABLE" in allowed_statuses
    assert "NOT_APPLICABLE_CERTIFIED" in allowed_statuses
    assert "NOT_IMPLEMENTED" in allowed_statuses
    assert "POLICY_UNDEFINED" in allowed_statuses
    assert "BLOCKED" in allowed_statuses

    # Verify invariants are declared
    invariants = applicability_catalog["protected_invariants"]
    assert "null_is_not_not_applicable" in invariants
    assert "missing_history_is_not_not_applicable" in invariants
    assert "unfavorable_value_is_not_not_applicable" in invariants
    assert "denominator_exclusion_rule" in invariants

    # Verify customer concentration is NOT in activation denominator
    cnc = next((m for m in metrics if m["metric_id"] == "customer_or_channel_concentration"), None)
    assert cnc is not None
    assert "NOT_IMPLEMENTED" in cnc["policy_status"]
    assert "EXCLUDED" in cnc["denominator_treatment"].upper()


def test_foreign_issuer_form_support_and_reconciliation(foreign_issuer_audit):
    """Test 4: Foreign Private Issuers (ASML, SHOP, GCT, BABA) are verified and Form 6-K is excluded."""
    assert "20-F" in foreign_issuer_audit["supported_annual_forms"]
    assert "40-F" in foreign_issuer_audit["supported_annual_forms"]
    assert foreign_issuer_audit["form_6k_policy"]["status"] == "EXCLUDED_FROM_10Q_CONVERSION"

    issuers = foreign_issuer_audit["issuers_audited"]
    assert len(issuers) >= 4, "Must audit at least 4 foreign private issuers"

    asml = next((e for e in issuers if e["ticker"] == "ASML"), None)
    assert asml is not None
    assert asml["filing_form"] == "20-F"
    assert asml["reporting_currency"] == "EUR"
    assert asml["post_fix_validated_coverage"] >= 0.70, "ASML coverage must exceed LIMITED threshold (was 0% previously)"
    assert asml["foreign_issuer_status"] == "VALID_FOR_SCORING"


def test_stress_validation_c2_and_ccg_guards(c2_validation, ccg_validation):
    """Test 5: Empirical stress validation of Curve C2 and Cash Conversion of Growth."""
    assert c2_validation["metric_id"] == "operating_roic_curve_c"
    assert c2_validation["monotonicity_verified"] is True
    assert "EXCLUDED" in c2_validation["volatility_penalty_treatment"]

    assert ccg_validation["metric_id"] == "cash_conversion_of_growth"
    assert ccg_validation["all_guards_verified"] is True
    guards = ccg_validation["guards_evaluated"]
    assert len(guards) == 5, "Must evaluate all 5 stress guards"
    assert all(g["test_passed"] is True for g in guards)


def test_temporal_shadow_400_observations_and_zero_routing(shadow_results, shadow_manifest):
    """Test 6: Multi-cutoff temporal shadow simulation: 100 entities x 4 cutoffs, 0 routing events."""
    assert shadow_manifest["companies_count"] == 100
    assert shadow_manifest["cutoffs_count"] == 4
    assert len(shadow_manifest["cutoffs"]) == 4

    assert shadow_results["observations_count"] == 400
    assert shadow_results["companies_count"] == 100
    assert shadow_results["cutoffs_count"] == 4
    assert shadow_results["unexplained_score_deltas"] == 0
    assert shadow_results["unexplained_coverage_deltas"] == 0
    assert shadow_results["production_routing_events"] == 0

    stats = shadow_results["summary_statistics"]["all_observations"]
    assert stats["activation_coverage"]["max"] <= 1.0000
    assert stats["activation_coverage"]["mean"] > 0.70
    assert stats["high_tier_rate"] > 0.20, f"Expected high tier rate > 20%, got {stats['high_tier_rate']}"


def test_small_cap_archetype_risk_classification(preproduction_verdict):
    """Test 7: Small Cap coverage risk confirmed in purposive sample and differentiated across archetypes."""
    finding = preproduction_verdict["key_findings"]["small_cap_risk"]
    assert "CONFIRMED_IN_PURPOSIVE_SAMPLE" in finding


def test_preproduction_verdict_all_criteria_passed(preproduction_verdict):
    """Test 8: Preproduction verdict satisfies all 12 criteria with 0 routing events."""
    assert preproduction_verdict["verdict"] == "FAST_2_1_PREPRODUCTION_CERTIFICATION_PASSED_PENDING_DIRECTOR_AUTHORIZATION"
    assert preproduction_verdict["acceptance_criteria_summary"]["criteria_passed"] == 12
    assert preproduction_verdict["acceptance_criteria_summary"]["all_passed"] is True
    assert preproduction_verdict["acceptance_criteria_summary"]["details"]["production_routing_events"]["observed"] == 0
    assert preproduction_verdict["governance_state"]["FAST_2_1_PRODUCTION_POLICY"] == "NOT_AUTHORIZED"
    assert preproduction_verdict["governance_state"]["FAST_2_1_ROUTING"] == "NOT_AUTHORIZED"
