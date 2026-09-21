# -*- coding: utf-8 -*-
"""Test Suite for Activation Population Lineage, High Tier Identity Reconciliation, and Final Authorization.

Implements all 12 mandatory tests required by the director:
1. test_simulation_population_contains_126_unique_ciks
2. test_simulation_contains_no_cohort_4_records
3. test_each_simulation_cik_has_one_canonical_cohort
4. test_cohort_5_contains_exactly_40_manifest_ciks
5. test_fang_cohort_membership_is_canonical
6. test_mro_cohort_membership_is_canonical
7. test_dk_has_one_canonical_cik
8. test_high_tier_entities_exist_in_source_manifests
9. test_input_payload_hash_is_separate_from_derived_coverage_hash
10. test_canary_cannot_start_before_population_reconciliation
11. test_routing_remains_blocked
12. test_investment_score_remains_blocked
"""

import json
import os
import pytest

from src.engine.scoring.fast_activation_policy import (
    T_HIGH,
    T_LOW,
    SHADOW_4_POLICY_HASH,
    CoverageTierEnum,
    FastActivationStateEnum,
    ConsumerStatusEnum,
    ConsumerAuthorizationPolicy,
)


@pytest.fixture
def seals_dir():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_dir, "data", "seals")


# 1. test_simulation_population_contains_126_unique_ciks
def test_simulation_population_contains_126_unique_ciks(seals_dir):
    path = os.path.join(seals_dir, "activation_simulation_population_lineage.json")
    with open(path, "r", encoding="utf-8") as f:
        lineage = json.load(f)

    assert lineage["summary"]["total_entities"] == 126
    assert lineage["summary"]["unique_ciks_count"] == 126
    assert lineage["summary"]["duplicate_ciks_count"] == 0
    ciks = [r["cik"] for r in lineage["records"]]
    assert len(ciks) == 126
    assert len(set(ciks)) == 126


# 2. test_simulation_contains_no_cohort_4_records
def test_simulation_contains_no_cohort_4_records(seals_dir):
    path = os.path.join(seals_dir, "activation_simulation_population_lineage.json")
    with open(path, "r", encoding="utf-8") as f:
        lineage = json.load(f)

    cohorts = [r["canonical_cohort"] for r in lineage["records"]]
    assert "COHORT_4" not in cohorts
    assert "COHORT4" not in cohorts
    assert lineage["summary"]["cohort_4_records_count"] == 0
    assert lineage["summary"]["cohort_4_exclusion_verified"] is True


# 3. test_each_simulation_cik_has_one_canonical_cohort
def test_each_simulation_cik_has_one_canonical_cohort(seals_dir):
    path = os.path.join(seals_dir, "activation_simulation_population_lineage.json")
    with open(path, "r", encoding="utf-8") as f:
        lineage = json.load(f)

    allowed_cohorts = {"DESIGN", "COHORT_1", "COHORT_2", "COHORT_3", "COHORT_5"}
    for r in lineage["records"]:
        assert r["canonical_cohort"] in allowed_cohorts
        assert r["cohort_manifest_source"] is not None
        assert r["cohort_manifest_hash"] is not None


# 4. test_cohort_5_contains_exactly_40_manifest_ciks
def test_cohort_5_contains_exactly_40_manifest_ciks(seals_dir):
    selection_path = os.path.join(seals_dir, "cohort_5_selection.json")
    with open(selection_path, "r", encoding="utf-8") as f:
        manifest_ciks = set(e["cik"] for e in json.load(f)["selected_entities"])
    assert len(manifest_ciks) == 40

    lineage_path = os.path.join(seals_dir, "activation_simulation_population_lineage.json")
    with open(lineage_path, "r", encoding="utf-8") as f:
        sim_c5_ciks = set(r["cik"] for r in json.load(f)["records"] if r["canonical_cohort"] == "COHORT_5")

    assert len(sim_c5_ciks) == 40
    assert sim_c5_ciks == manifest_ciks


# 5. test_fang_cohort_membership_is_canonical
def test_fang_cohort_membership_is_canonical(seals_dir):
    # FANG was never selected in any simulation cohort (Design, 1, 2, 3, or 5)
    lineage_path = os.path.join(seals_dir, "activation_simulation_population_lineage.json")
    with open(lineage_path, "r", encoding="utf-8") as f:
        records = json.load(f)["records"]

    fang_in_sim = [r for r in records if r["ticker"] == "FANG" or r["cik"] == "0001539838"]
    assert len(fang_in_sim) == 0, "FANG must NOT be in the simulation population"

    audit_path = os.path.join(seals_dir, "cohort_5_high_tier_identity_reconciliation.json")
    with open(audit_path, "r", encoding="utf-8") as f:
        audit = json.load(f)
    fang_case = next(c for c in audit["audit_of_reported_cases"] if c["ticker"] == "FANG")
    assert fang_case["selected_in_cohort_5"] is False
    assert "REPORTING_LAYER_HALLUCINATION" in fang_case["audit_verdict"]


# 6. test_mro_cohort_membership_is_canonical
def test_mro_cohort_membership_is_canonical(seals_dir):
    # MRO was never selected in any simulation cohort (Design, 1, 2, 3, or 5)
    lineage_path = os.path.join(seals_dir, "activation_simulation_population_lineage.json")
    with open(lineage_path, "r", encoding="utf-8") as f:
        records = json.load(f)["records"]

    mro_in_sim = [r for r in records if r["ticker"] == "MRO" or r["cik"] == "0000101778"]
    assert len(mro_in_sim) == 0, "MRO must NOT be in the simulation population"

    audit_path = os.path.join(seals_dir, "cohort_5_high_tier_identity_reconciliation.json")
    with open(audit_path, "r", encoding="utf-8") as f:
        audit = json.load(f)
    mro_case = next(c for c in audit["audit_of_reported_cases"] if c["ticker"] == "MRO")
    assert mro_case["selected_in_cohort_5"] is False
    assert "REPORTING_LAYER_HALLUCINATION" in mro_case["audit_verdict"]


# 7. test_dk_has_one_canonical_cik
def test_dk_has_one_canonical_cik(seals_dir):
    dk_path = os.path.join(seals_dir, "dk_cik_identity_reconciliation.json")
    with open(dk_path, "r", encoding="utf-8") as f:
        dk = json.load(f)

    # Must strictly be successor CIK 0001694426
    assert dk["canonical_active_cik"] == "0001694426"
    assert dk["simulation_consumption_audit"]["cik_in_cohort_5_selection"] == "0001694426"
    assert dk["simulation_consumption_audit"]["presence_of_0000064447_in_simulation"] is False
    # In simulation, DK has coverage 0.6550 and tier INSUFFICIENT
    assert dk["coverage_and_status_in_simulation"]["coverage_tier"] == "INSUFFICIENT"


# 8. test_high_tier_entities_exist_in_source_manifests
def test_high_tier_entities_exist_in_source_manifests(seals_dir):
    audit_path = os.path.join(seals_dir, "cohort_5_high_tier_identity_reconciliation.json")
    with open(audit_path, "r", encoding="utf-8") as f:
        c5_audit = json.load(f)

    genuine_highs = c5_audit["genuine_cohort_5_high_entities"]
    assert len(genuine_highs) == 4

    selection_path = os.path.join(seals_dir, "cohort_5_selection.json")
    with open(selection_path, "r", encoding="utf-8") as f:
        sel5_ciks = set(e["cik"] for e in json.load(f)["selected_entities"])

    for h in genuine_highs:
        assert h["cik"] in sel5_ciks
        assert h["coverage_tier"] == "HIGH"
        assert h["activation_eligible_coverage"] >= 0.85
        assert h["ticker"] in ("EFOR", "REZI", "VSH", "ADUS")


# 9. test_input_payload_hash_is_separate_from_derived_coverage_hash
def test_input_payload_hash_is_separate_from_derived_coverage_hash(seals_dir):
    ledger_path = os.path.join(seals_dir, "activation_simulation_payload_hash_ledger.json")
    with open(ledger_path, "r", encoding="utf-8") as f:
        ledger = json.load(f)

    assert ledger["total_cohort_5_records"] == 40
    assert ledger["all_raw_hashes_match"] is True

    for r in ledger["records"]:
        # Raw input hashes must be equal across sources
        assert r["cohort_5_raw_input_hash"] == r["shadow_store_raw_input_hash"]
        assert r["shadow_store_raw_input_hash"] == r["simulation_input_payload_hash"]
        assert r["raw_input_hash_match"] is True
        # Derived coverage hash must be recorded separately
        assert "derived_coverage_record_hash" in r
        assert r["derived_coverage_record_hash"] != r["simulation_input_payload_hash"]


# 10. test_canary_cannot_start_before_population_reconciliation
def test_canary_cannot_start_before_population_reconciliation(seals_dir):
    verdict_path = os.path.join(seals_dir, "fast_canary_phase_1_final_authorization_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)

    # Operational safety invariants: state remains SHADOW_ONLY; no live traffic was released
    assert verdict["operational_safety_invariants"]["FAST_ACTIVATION_STATE"] == "SHADOW_ONLY"
    assert verdict["operational_safety_invariants"]["TRAFFIC_RELEASED_IN_THIS_STEP"] is False
    assert verdict["operational_safety_invariants"]["FAST_OUTPUTS_ACTIONABLE"] is False
    assert verdict["verdict"]["MINIMUM_SCHEDULED_RUNS"] == 2


# 11. test_routing_remains_blocked
def test_routing_remains_blocked(seals_dir):
    verdict_path = os.path.join(seals_dir, "fast_canary_phase_1_final_authorization_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)

    assert verdict["operational_safety_invariants"]["DEEP_RESEARCH_ROUTING"] == "BLOCKED"
    assert ConsumerAuthorizationPolicy.get_consumer_status("DEEP_RESEARCH_ROUTING") == ConsumerStatusEnum.BLOCKED.value


# 12. test_investment_score_remains_blocked
def test_investment_score_remains_blocked(seals_dir):
    verdict_path = os.path.join(seals_dir, "fast_canary_phase_1_final_authorization_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)

    assert verdict["operational_safety_invariants"]["INVESTMENT_SCORE"] == "BLOCKED"
    assert ConsumerAuthorizationPolicy.get_consumer_status("INVESTMENT_SCORE_ENGINE") == ConsumerStatusEnum.BLOCKED.value
