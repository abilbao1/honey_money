# -*- coding: utf-8 -*-
"""Mandatory Governance Tests for FAST 2.1 Production Promotion.

Mandate: DEC-20260925-030 / Director Directive on FAST 2.1 Production Scoring Policy Ratification
Validates:
1. test_fast_21_production_payload_matches_rc1
2. test_fast_21_production_hash_is_frozen
3. test_fast_20_hash_remains_unchanged
4. test_screen_and_score_uses_fast_21
5. test_screen_and_score_rejects_fast_21_hash_mismatch
6. test_fast_21_production_routing_remains_disabled
7. test_fast_21_neutral_concentration_excluded_from_primary
8. test_fast_21_non_equity_security_never_scored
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

from src.engine.scoring.fast_activation_policy import PRODUCTION_POLICY_HASH

CANONICAL_FAST_20_HASH = "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"
EXPECTED_FAST_20_FILE_HASH = "9928640f0efd62575d0d611915ffea5dc28698184d5ed400743a8b2127c379ed"
CANONICAL_FAST_21_HASH = "28a59f77d7d61e9398f8d81b316072e87be610d0000a347ffefd942d107c00e6"


@pytest.fixture(scope="module")
def rc1_contract():
    path = os.path.join(ARTIFACT_DIR, "fast_21_rc1_policy_contract.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def prod_contract():
    path = os.path.join(ARTIFACT_DIR, "fast_21_production_policy_contract.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def local_policy():
    path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2_1.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def reconciliation():
    path = os.path.join(ARTIFACT_DIR, "fast_21_preproduction_to_production_reconciliation.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def hash_manifest():
    path = os.path.join(ARTIFACT_DIR, "fast_21_production_policy_hash_manifest.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def activation_manifest():
    path = os.path.join(ARTIFACT_DIR, "fast_21_production_activation_manifest.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def skill_update():
    path = os.path.join(ARTIFACT_DIR, "screen_and_score_fast_21_contract_update.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def test_fast_21_production_payload_matches_rc1(rc1_contract, prod_contract, reconciliation):
    """Test 1: FAST 2.1 production payload matches 2.1-rc1 candidate exactly with zero diffs."""
    comparison = reconciliation["comparison"]
    assert comparison["payload_hashes_exact_match"] is True
    assert comparison["rc1_payload_hash"] == CANONICAL_FAST_21_HASH
    assert comparison["production_payload_hash"] == CANONICAL_FAST_21_HASH

    # Verify zero economic differences in reconciliation artifact
    invariance = reconciliation["economic_invariance_audit"]
    assert invariance["formula_changes_after_rc1"] == 0, "Formulas diff must be 0"
    assert invariance["weight_changes_after_rc1"] == 0, "Weights diff must be 0"
    assert invariance["curve_changes_after_rc1"] == 0, "Curves diff must be 0"
    assert invariance["guard_changes_after_rc1"] == 0, "Guards diff must be 0"
    assert invariance["applicability_changes_after_rc1"] == 0, "Applicability diff must be 0"
    assert invariance["coverage_formula_changes_after_rc1"] == 0, "Coverage formula diff must be 0"

    # Compare actual weight distribution payloads
    rc1_weights = rc1_contract.get("score_weight_distribution", {})
    prod_weights = prod_contract.get("score_weight_distribution", {})
    assert rc1_weights == prod_weights, "Production score_weight_distribution must exactly match 2.1-rc1"


def test_fast_21_production_hash_is_frozen(hash_manifest, prod_contract, local_policy):
    """Test 2: FAST 2.1 production payload hash is frozen and matches canonical SHA-256."""
    assert hash_manifest["production_policy_payload_hash"] == CANONICAL_FAST_21_HASH
    assert hash_manifest["production_policy_hash_frozen"] is True
    assert prod_contract["canonical_fast_21_policy_payload_hash"] == CANONICAL_FAST_21_HASH
    assert local_policy["canonical_fast_21_policy_payload_hash"] == CANONICAL_FAST_21_HASH
    assert prod_contract["status"] == "CANONICAL_PRODUCTION_SCORING"

    # Verify sha256 calculation of score_weight_distribution
    payload = local_policy.get("score_weight_distribution", {})
    payload_str = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    calculated_hash = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()
    assert calculated_hash == CANONICAL_FAST_21_HASH, (
        f"Recomputed hash {calculated_hash} does not match canonical {CANONICAL_FAST_21_HASH}"
    )


def test_fast_20_hash_remains_unchanged(hash_manifest):
    """Test 3: Canonical FAST 2.0 payload hash is immutable, unaffected, and frozen."""
    assert PRODUCTION_POLICY_HASH == CANONICAL_FAST_20_HASH, (
        "FAST 2.0 runtime policy hash must remain invariant"
    )
    assert hash_manifest["canonical_fast_20_policy_payload_hash"] == CANONICAL_FAST_20_HASH
    assert hash_manifest["fast_20_policy_hash_unchanged"] is True

    # Check local v2 file raw byte hash
    v2_path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")
    with open(v2_path, "rb") as f:
        v2_raw_hash = hashlib.sha256(f.read()).hexdigest()
    assert v2_raw_hash == EXPECTED_FAST_20_FILE_HASH, (
        f"FAST 2.0 policy raw file hash must match frozen {EXPECTED_FAST_20_FILE_HASH}"
    )


def test_screen_and_score_uses_fast_21(skill_update):
    """Test 4: Screen-and-score skill Stage 2 points to FAST 2.1.0 with canonical hash."""
    stage_2 = skill_update["stage_2_contract"]
    assert stage_2["fast_scoring_policy_version"] == "2.1.0"
    assert stage_2["canonical_policy_payload_hash"] == CANONICAL_FAST_21_HASH
    assert stage_2["status"] == "READY_WITH_FAST_2_1"

    skill_md = os.path.join(FEDERALES_DIR, ".agents", "skills", "screen-and-score", "SKILL.md")
    with open(skill_md, "r", encoding="utf-8") as f:
        content = f.read()

    assert "FAST 2.1.0" in content, "SKILL.md must document FAST 2.1.0"
    assert CANONICAL_FAST_21_HASH in content, "SKILL.md must document FAST 2.1.0 canonical hash"
    assert "SCREEN_AND_SCORE_MANUAL_20260923_001" in content, (
        "SKILL.md must preserve historical run SCREEN_AND_SCORE_MANUAL_20260923_001"
    )


def test_screen_and_score_rejects_fast_21_hash_mismatch():
    """Test 5: Screen-and-score output contract and validator reject hash mismatches."""
    output_contract_path = os.path.join(
        FEDERALES_DIR, ".agents", "skills", "screen-and-score", "resources", "output_contract.json"
    )
    with open(output_contract_path, "r", encoding="utf-8") as f:
        output_contract = json.load(f)

    allowed_hashes = (
        output_contract["properties"]["company_score"]["properties"]["policy_hash"]["enum"]
    )
    assert CANONICAL_FAST_21_HASH in allowed_hashes, "output_contract must allow FAST 2.1.0 hash"
    assert CANONICAL_FAST_20_HASH in allowed_hashes, "output_contract must allow FAST 2.0.0 hash"

    # Mismatched/corrupted hash must not be allowed
    tampered_hash = "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
    assert tampered_hash not in allowed_hashes, "Tampered hash must be rejected by output contract schema"


def test_fast_21_production_routing_remains_disabled(activation_manifest, prod_contract):
    """Test 6: FAST 2.1 production routing remains strictly disabled and unauthorized."""
    declarations = activation_manifest["normative_declarations"]
    assert declarations["FAST_2_1_PRODUCTION_SCORING"] == "AUTHORIZED"
    assert declarations["FAST_2_1_PRODUCTION_ROUTING"] == "NOT_AUTHORIZED"
    assert declarations["DOWNSTREAM_CONSUMERS"] == "BLOCKED"
    assert declarations["SCREEN_AND_SCORE_AUTOMATIC_ROUTING"] == "NOT_AUTHORIZED"

    attestation = activation_manifest["closure_attestation"]
    assert attestation["scoring_authorized"] is True
    assert attestation["routing_blocked"] is True
    assert attestation["downstream_consumers_blocked"] is True

    assert prod_contract["production_routing_authorized"] is False


def test_fast_21_neutral_concentration_excluded_from_primary(prod_contract, local_policy):
    """Test 7: Customer concentration metric is neutral and excluded from primary score."""
    specs = prod_contract.get("policy_contract_specifications", {})
    conc = specs.get("customer_or_channel_concentration", {})

    assert conc.get("policy_status") == "NOT_IMPLEMENTED"
    assert conc.get("score_primary_contribution") == 0.0, "Concentration primary contribution must be 0.0"
    assert conc.get("activation_denominator_contribution") == 0.0, "Concentration denominator contribution must be 0.0"
    assert conc.get("score_sensitivity_neutral_value") == 50.0, "Concentration sensitivity neutral value must be 50.0"

    # Verify score_weight_distribution does not assign primary weight
    weights = local_policy.get("score_weight_distribution", {})
    for metric_name, w in weights.items():
        if "customer" in metric_name.lower() or "concentration" in metric_name.lower():
            assert w == 0.0, f"Primary weight for concentration metric {metric_name} must be 0.0"


def test_fast_21_non_equity_security_never_scored():
    """Test 8: Non-equity securities (debt notes, preferreds, warrants) are never scored."""
    reconciliation_path = os.path.join(
        ARTIFACT_DIR, "fast_21_population_and_segmentation_reconciliation.json"
    )
    with open(reconciliation_path, "r", encoding="utf-8") as f:
        reconciliation_data = json.load(f)

    non_equities = reconciliation_data.get("non_equity_securities", [])
    assert len(non_equities) >= 1, "At least one non-equity security must be tracked"

    fgsn = next((ne for ne in non_equities if ne.get("ticker") == "FGSN"), None)
    assert fgsn is not None, "FGSN must be identified in non_equity_securities"
    assert "DEBT" in fgsn.get("security_type", "").upper()

    # In reconciliation issuer details, confirm FGSN is not canonical common equity
    mismatches = reconciliation_data.get("segment_mismatches", [])
    fgsn_detail = next((m for m in mismatches if m.get("requested_ticker") == "FGSN"), None)
    assert fgsn_detail is not None, "FGSN must be detailed in segment mismatches"
    assert fgsn_detail.get("canonical_common_equity") is False
    assert fgsn_detail.get("eligible_as_company_observation") is False

    # Verify excluded count in small cap audit
    small_audit_path = os.path.join(
        ARTIFACT_DIR, "fast_21_small_cap_archetype_partition_audit.json"
    )
    with open(small_audit_path, "r", encoding="utf-8") as f:
        small_audit = json.load(f)

    distribution = small_audit["distribution_by_derived_segment"]
    assert distribution["EXCLUDED_NON_EQUITY_SECURITIES"] == 1
    assert distribution["TOTAL_VALID_ISSUERS"] == 29
    assert distribution["TOTAL_REQUESTED_IDENTIFIERS"] == 30
    assert distribution["LARGE"] == 5
    assert distribution["MID"] == 4
    assert distribution["SMALL"] == 20
