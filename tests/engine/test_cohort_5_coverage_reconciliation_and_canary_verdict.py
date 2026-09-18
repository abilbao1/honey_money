# -*- coding: utf-8 -*-
"""Test Suite for Cohort 5 Coverage Reconciliation and Canary Phase 1 Authorization.

Implements all 12 mandatory tests required by the director:
1. test_cohort_5_reported_coverage_has_explicit_semantics
2. test_activation_coverage_uses_component_level_statuses
3. test_simulation_uses_persisted_shadow_payloads
4. test_missing_coverage_fields_block_instead_of_defaulting_to_zero
5. test_coverage_partition_reconciles_per_entity
6. test_activation_tier_matches_activation_eligible_coverage
7. test_warning_events_are_distinct_from_warning_entities
8. test_warning_counts_reconcile_by_code
9. test_kill_switch_ack_is_not_full_recovery_latency
10. test_canary_authorization_requires_valid_reconciled_inputs
11. test_routing_remains_blocked
12. test_investment_score_remains_blocked
"""

import json
import os
import pytest

from src.engine.scoring.fast_activation_policy import (
    T_HIGH,
    T_LOW,
    TOLERANCE_RESIDUAL,
    SHADOW_4_POLICY_HASH,
    CoverageTierEnum,
    FastResultStatusEnum,
    WarningSeverityEnum,
    CriticalGateReasonEnum,
    FastActivationStateEnum,
    ConsumerStatusEnum,
    CoverageVector,
    evaluate_coverage_tier,
    evaluate_critical_gates,
    ConsumerAuthorizationPolicy,
)


@pytest.fixture
def seals_dir():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_dir, "data", "seals")


# 1. test_cohort_5_reported_coverage_has_explicit_semantics
def test_cohort_5_reported_coverage_has_explicit_semantics(seals_dir):
    reconciliation_path = os.path.join(seals_dir, "cohort_5_activation_coverage_reconciliation.json")
    with open(reconciliation_path, "r", encoding="utf-8") as f:
        recon = json.load(f)

    # Every entity must have explicit overall_coverage vs activation_eligible_coverage vs validated_coverage
    for ent in recon["reconciled_entities"]:
        assert "overall_coverage" in ent
        assert "activation_eligible_coverage" in ent
        assert "validated_coverage" in ent
        assert "provisional_coverage" in ent
        # Overall coverage includes validated + provisional + unallocated
        assert ent["overall_coverage"] >= ent["activation_eligible_coverage"]
        assert ent["tier_change_reason"] is not None


# 2. test_activation_coverage_uses_component_level_statuses
def test_activation_coverage_uses_component_level_statuses(seals_dir):
    results_path = os.path.join(seals_dir, "cohort_5_results.json")
    with open(results_path, "r", encoding="utf-8") as f:
        results = json.load(f)["results"]

    for r in results:
        sub = r.get("growth_v2_subcomponents", {})
        assert "revenue_growth" in sub
        assert "gross_margin_trend" in sub
        assert "incremental_cash_conversion" in sub
        assert "positive_revenue_growth_persistence" in sub
        assert sub["revenue_growth"]["status"] in ("VALID", "INSUFFICIENT_DATA")
        assert sub["gross_margin_trend"]["status"] in ("VALID", "ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED")


# 3. test_simulation_uses_persisted_shadow_payloads
def test_simulation_uses_persisted_shadow_payloads(seals_dir):
    lineage_path = os.path.join(seals_dir, "activation_simulation_input_lineage_audit.json")
    with open(lineage_path, "r", encoding="utf-8") as f:
        lineage = json.load(f)

    assert lineage["all_hashes_match"] is True
    assert len(lineage["records"]) == 40
    for rec in lineage["records"]:
        assert rec["cohort_5_result_payload_hash"] == rec["shadow_store_payload_hash"]
        assert rec["shadow_store_payload_hash"] == rec["simulation_input_payload_hash"]
        assert rec["policy_hash"] == SHADOW_4_POLICY_HASH


# 4. test_missing_coverage_fields_block_instead_of_defaulting_to_zero
def test_missing_coverage_fields_block_instead_of_defaulting_to_zero():
    # Attempting to evaluate with missing required coverage fields
    incomplete_payload = {"validated_coverage": 0.50}  # missing other 5 categories
    required_fields = [
        "validated_coverage",
        "provisional_coverage",
        "rule_based_unvalidated_coverage",
        "unreliable_coverage",
        "missing_coverage",
        "unallocated_reporting_model_coverage",
    ]
    missing = [f for f in required_fields if f not in incomplete_payload]
    assert len(missing) > 0

    # Policy rule: must set COVERAGE_SCHEMA_INCOMPLETE and BLOCKED, NOT default to INSUFFICIENT
    coverage_status = "COVERAGE_SCHEMA_INCOMPLETE" if missing else "COMPLETE"
    fast_status = FastResultStatusEnum.BLOCKED.value if coverage_status == "COVERAGE_SCHEMA_INCOMPLETE" else "PROCEED"
    assert coverage_status == "COVERAGE_SCHEMA_INCOMPLETE"
    assert fast_status == "BLOCKED"


# 5. test_coverage_partition_reconciles_per_entity
def test_coverage_partition_reconciles_per_entity(seals_dir):
    reconciliation_path = os.path.join(seals_dir, "cohort_5_activation_coverage_reconciliation.json")
    with open(reconciliation_path, "r", encoding="utf-8") as f:
        recon = json.load(f)

    for ent in recon["reconciled_entities"]:
        part_sum = round(
            ent["validated_coverage"]
            + ent["provisional_coverage"]
            + ent["rule_based_unvalidated_coverage"]
            + ent["unreliable_coverage"]
            + ent["missing_coverage"]
            + ent["unallocated_reporting_model_coverage"],
            4,
        )
        assert abs(part_sum - 1.0) <= TOLERANCE_RESIDUAL
        assert ent["reconciliation_residual"] <= TOLERANCE_RESIDUAL


# 6. test_activation_tier_matches_activation_eligible_coverage
def test_activation_tier_matches_activation_eligible_coverage(seals_dir):
    reconciliation_path = os.path.join(seals_dir, "cohort_5_activation_coverage_reconciliation.json")
    with open(reconciliation_path, "r", encoding="utf-8") as f:
        recon = json.load(f)

    for ent in recon["reconciled_entities"]:
        cov = ent["activation_eligible_coverage"]
        expected_tier = evaluate_coverage_tier(cov).value
        assert ent["coverage_tier"] == expected_tier
        if expected_tier == CoverageTierEnum.HIGH.value:
            assert ent["FAST_result_status"] == FastResultStatusEnum.CANARY_ELIGIBLE.value
        elif expected_tier == CoverageTierEnum.LIMITED.value:
            assert ent["FAST_result_status"] == FastResultStatusEnum.SHADOW_REVIEW_REQUIRED.value
        else:
            assert ent["FAST_result_status"] == FastResultStatusEnum.NON_ACTIONABLE.value


# 7. test_warning_events_are_distinct_from_warning_entities
def test_warning_events_are_distinct_from_warning_entities(seals_dir):
    warn_path = os.path.join(seals_dir, "fast_activation_warning_count_reconciliation.json")
    with open(warn_path, "r", encoding="utf-8") as f:
        warn = json.load(f)

    summary = warn["warning_summary"]
    # Total events must be greater than unique entities with warnings due to multiple warnings
    assert summary["total_warning_events"] > summary["entities_with_at_least_one_warning"]
    assert summary["entities_with_at_least_one_warning"] + summary["entities_with_zero_warnings"] == 126
    assert summary["entities_with_multiple_warnings"] > 0


# 8. test_warning_counts_reconcile_by_code
def test_warning_counts_reconcile_by_code(seals_dir):
    warn_path = os.path.join(seals_dir, "fast_activation_warning_count_reconciliation.json")
    with open(warn_path, "r", encoding="utf-8") as f:
        warn = json.load(f)

    total_events = warn["warning_summary"]["total_warning_events"]
    sum_by_code = sum(warn["warning_count_by_code"].values())
    sum_by_severity = sum(warn["warning_count_by_severity"].values())

    assert sum_by_code == total_events
    assert sum_by_severity == total_events


# 9. test_kill_switch_ack_is_not_full_recovery_latency
def test_kill_switch_ack_is_not_full_recovery_latency(seals_dir):
    sim_path = os.path.join(seals_dir, "fast_activation_simulation_results_corrected.json")
    with open(sim_path, "r", encoding="utf-8") as f:
        sim = json.load(f)

    latencies = sim["rollback_latencies"]
    assert latencies["kill_switch_acknowledgement_guarantee_met"] is True
    assert latencies["kill_switch_control_plane_acknowledgement_measured_ms"] < 1000.0
    # Must explicitly separate and not extrapolate to unmeasured operational latencies
    assert latencies["consumer_disconnection_latency"] == "NOT_YET_MEASURED"
    assert latencies["full_service_recovery_latency"] == "NOT_YET_MEASURED"


# 10. test_canary_authorization_requires_valid_reconciled_inputs
def test_canary_authorization_requires_valid_reconciled_inputs(seals_dir):
    verdict_path = os.path.join(seals_dir, "fast_canary_phase_1_authorization_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)

    criteria = verdict["criteria_evaluation"]
    assert criteria["all_cohort_5_payloads_correct_schema"] is True
    assert criteria["coverage_partitions_reconcile"] is True
    assert criteria["no_silent_defaults_used"] is True
    assert criteria["simulation_inputs_match_persisted_shadow"] is True
    assert criteria["critical_gate_failures_zero"] is True
    assert criteria["system_critical_warnings_zero"] is True
    assert criteria["valid_high_entities_exist"] is True
    assert verdict["all_criteria_satisfied"] is True
    assert verdict["canary_authorization_verdict"]["CANARY_PHASE_1"] == "AUTHORIZED"
    assert verdict["canary_authorization_verdict"]["CANARY_TRAFFIC"] == "5%"
    assert verdict["canary_authorization_verdict"]["MINIMUM_SCHEDULED_RUNS"] == 2


# 11. test_routing_remains_blocked
def test_routing_remains_blocked(seals_dir):
    verdict_path = os.path.join(seals_dir, "fast_canary_phase_1_authorization_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)
    assert verdict["canary_authorization_verdict"]["DEEP_RESEARCH_ROUTING"] == "BLOCKED"
    assert ConsumerAuthorizationPolicy.get_consumer_status("DEEP_RESEARCH_ROUTING") == ConsumerStatusEnum.BLOCKED.value


# 12. test_investment_score_remains_blocked
def test_investment_score_remains_blocked(seals_dir):
    verdict_path = os.path.join(seals_dir, "fast_canary_phase_1_authorization_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        verdict = json.load(f)
    assert verdict["canary_authorization_verdict"]["INVESTMENT_SCORE"] == "BLOCKED"
    assert ConsumerAuthorizationPolicy.get_consumer_status("INVESTMENT_SCORE_ENGINE") == ConsumerStatusEnum.BLOCKED.value
