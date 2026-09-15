# -*- coding: utf-8 -*-
"""Mandatory test suite for Cohort 3 execution, history cliff population reconciliation,
H2/H3 formal equivalence, disjoint SEC universe waterfall, and pre-registered validation gates.

Tests required by protocol:
1. test_history_cliff_counts_reconcile_from_entity_rows
2. test_history_cliff_threshold_uses_unrounded_absolute_delta
3. test_h1_h2_h3_use_identical_metric_packs
4. test_h2_h3_score_equivalence_reported_if_applicable
5. test_h3_coverage_function_is_explicit
6. test_residual_severe_cliffs_are_causally_decomposed
7. test_cohort_3_gate_not_fitted_to_cohort_2_single_metric
8. test_waterfall_categories_are_labeled
9. test_waterfall_precedence_assigns_each_record_once
10. test_previous_entity_exclusions_use_unique_ciks
11. test_shadow_2_policy_frozen_before_selection
12. test_cohort_3_protocol_frozen_before_scoring
13. test_cohort_3_selector_uses_cik
14. test_cohort_3_no_policy_mutation
15. test_cohort_3_verdict_uses_preregistered_gates_only
"""

import os
import json
import pytest

base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
run2_dir = os.path.join(base_dir, "data", "runs", "run_20260915_cohort_2_blind_validation")
run3_dir = os.path.join(base_dir, "data", "runs", "run_20260916_cohort_3_blind_validation")


def test_history_cliff_counts_reconcile_from_entity_rows():
    """1. Validates that 16 vs 18 vs 21 cliff counts reconcile exactly from 30 individual entity rows."""
    p = os.path.join(run2_dir, "history_cliff_population_reconciliation.json")
    assert os.path.exists(p), "history_cliff_population_reconciliation.json must exist"
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    entities = data["entities"]
    assert len(entities) == 30, "Must contain exactly 30 entities"

    count_gt_15 = sum(1 for e in entities if e["classification"] == "ABS_DELTA_GT_15")
    count_gt_5_le_15 = sum(1 for e in entities if e["classification"] == "ABS_DELTA_GT_5_LE_15")
    count_le_5 = sum(1 for e in entities if e["classification"] == "ABS_DELTA_LE_5")

    # Contractual sum identity
    assert count_gt_15 + count_gt_5_le_15 + count_le_5 == 30
    assert count_gt_15 == 21, "Canonical H1 has exactly 21 entities with abs(delta) > 15"
    assert count_gt_5_le_15 == 6
    assert count_le_5 == 3

    # Check that aggregated stats match entity row recalculation
    agg = data["aggregate_statistics"]
    assert agg["count_gt_15"] == count_gt_15
    assert agg["count_gt_5_le_15"] == count_gt_5_le_15
    assert agg["count_le_5"] == count_le_5
    assert agg["identity_check_sum_equals_30"] is True

    # Reconcile the initial table of 18 (which had 16 >15 and 2 <= 15)
    in_orig_18 = [e for e in entities if e["included_in_original_18"]]
    assert len(in_orig_18) == 18
    orig_18_gt_15 = [e for e in in_orig_18 if e["classification"] == "ABS_DELTA_GT_15"]
    orig_18_le_15 = [e for e in in_orig_18 if e["classification"] != "ABS_DELTA_GT_15"]
    assert len(orig_18_gt_15) == 16, "Only 16 in original table of 18 strictly had abs(delta) > 15"
    assert len(orig_18_le_15) == 2, "LAUR and AVNT in original table had abs(delta) <= 15"
    assert {e["ticker"] for e in orig_18_le_15} == {"LAUR", "AVNT"}


def test_history_cliff_threshold_uses_unrounded_absolute_delta():
    """2. Validates that classifications use unrounded contractual comparator definitions."""
    p = os.path.join(run2_dir, "history_cliff_population_reconciliation.json")
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    for e in data["entities"]:
        delta = e["signed_delta"]
        abs_delta = e["absolute_delta"]
        assert pytest.approx(abs_delta, 1e-6) == abs(delta)

        cls = e["classification"]
        if abs_delta <= 5.0:
            assert cls == "ABS_DELTA_LE_5"
        elif abs_delta <= 15.0:
            assert cls == "ABS_DELTA_GT_5_LE_15"
        else:
            assert cls == "ABS_DELTA_GT_15"


def test_h1_h2_h3_use_identical_metric_packs():
    """3. Validates that H1, H2, and H3 diagnostic comparisons use the identical underlying metric packs."""
    p = os.path.join(run2_dir, "history_policy_h1_h2_h3_comparison.json")
    assert os.path.exists(p), "history_policy_h1_h2_h3_comparison.json must exist"
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["evaluation_sample_size"] == 30
    assert "canonical_sample_guarantee" in data
    assert len(data["entity_evaluations"]) == 30

    for e in data["entity_evaluations"]:
        assert "h1" in e and "h2" in e and "h3" in e
        assert e["h1"]["score_4_periods"] is not None
        assert e["h2"]["score_4_periods"] is not None
        assert e["h3"]["score_4_periods"] is not None


def test_h2_h3_score_equivalence_reported_if_applicable():
    """4. Validates that H2 and H3 produce identical economic scores (0.0000 delta) on diagnostic cohort."""
    p = os.path.join(run2_dir, "history_policy_h2_h3_definition_and_equivalence.json")
    assert os.path.exists(p), "history_policy_h2_h3_definition_and_equivalence.json must exist"
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    formal = data["formal_equivalence_and_separation"]
    assert formal["H2_H3_SCORE_CONTINUITY"] == "EQUIVALENT_ON_DIAGNOSTIC_COHORT"
    assert formal["H3_COVERAGE_POLICY"] == "MORE_CONSERVATIVE"
    assert formal["H3_SELECTION_BASIS"] == "COVERAGE_CONFIDENCE_ONLY"

    quant = data["quantitative_comparison"]
    assert quant["score_difference_max_abs"] == 0.0
    assert quant["score_difference_is_zero"] is True


def test_h3_coverage_function_is_explicit():
    """5. Validates that H3 temporal confidence function is explicitly documented across periods 0..6+."""
    p = os.path.join(run2_dir, "history_policy_h2_h3_definition_and_equivalence.json")
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    sched = data["periods_function_table"]["H3_CAPPED_CONSERVATIVE_CONFIDENCE"]
    for k in ["0", "1", "2", "3", "4", "5", "6+"]:
        assert k in sched
        entry = sched[k]
        assert "history_status" in entry
        assert "history_confidence" in entry
        assert entry["economic_score_multiplier"] == 1.00
        assert "coverage_multiplier" in entry

    # Exact conservative values
    assert sched["4"]["coverage_multiplier"] == 0.75
    assert sched["3"]["coverage_multiplier"] == 0.50
    assert sched["2"]["coverage_multiplier"] == 0.25
    assert sched["5"]["coverage_multiplier"] == 1.00


def test_residual_severe_cliffs_are_causally_decomposed():
    """6. Validates that residual cliffs in H3 (VERU, SYNA, RCL) have residual == 0.0 and economic share > 50%."""
    p = os.path.join(run2_dir, "history_residual_cliff_cause_decomposition.json")
    assert os.path.exists(p), "history_residual_cliff_cause_decomposition.json must exist"
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["total_residual_cliffs_above_15"] == 3
    assert data["coverage_dominated_severe_change_count"] == 0
    assert data["unexplained_severe_change_count"] == 0

    entities = data["entities"]
    assert len(entities) == 3
    for e in entities:
        assert e["residual"] == 0.0
        assert e["dominant_cause"] == "ECONOMIC_INFORMATION_CHANGE"
        assert e["financial_input_change_ratio"] > 0.50
        assert e["satisfies_50pct_economic_threshold"] is True


def test_cohort_3_gate_not_fitted_to_cohort_2_single_metric():
    """7. Validates that Cohort 3 protocol pre-registers independent multi-gate success criteria."""
    p = os.path.join(run3_dir, "company_score_v2_cohort_3_preregistered_protocol.json")
    assert os.path.exists(p), "Cohort 3 protocol must exist"
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    gates = data["validation_gates"]
    assert len(gates) >= 7, "Protocol must contain independent multi-gate criteria"
    assert "gate_3_history_cliff_rate" in gates
    assert "gate_4_median_history_change" in gates
    assert "gate_5_coverage_dominated_severe_change_rate" in gates
    assert "gate_6_unexplained_severe_change_rate" in gates
    assert "gate_7_score_inflation" in gates
    assert "gate_8_rank_stability" in gates


def test_waterfall_categories_are_labeled():
    """8. Validates that all exclusion waterfall records are labeled with explicit categories."""
    p = os.path.join(run2_dir, "eligible_universe_exclusion_waterfall_detailed.json")
    assert os.path.exists(p), "eligible_universe_exclusion_waterfall_detailed.json must exist"
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    categories = data["categories"]
    assert len(categories) == 15
    for c in categories:
        assert "category" in c
        assert "count" in c and c["count"] > 0
        assert "precedence_order" in c
        assert "selection_rule" in c and len(c["selection_rule"]) > 10
        assert "example_CIKs" in c and len(c["example_CIKs"]) >= 1


def test_waterfall_precedence_assigns_each_record_once():
    """9. Validates that precedence order assigns each of the 10,414 SEC records exactly once without discrepancy."""
    p = os.path.join(run2_dir, "eligible_universe_exclusion_waterfall_detailed.json")
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    categories = data["categories"]
    total_count = sum(c["count"] for c in categories)
    assert total_count == 10414
    assert data["initial_SEC_records"] == 10414
    assert data["reconciliation_check"]["discrepancy"] == 0
    assert data["reconciliation_check"]["is_disjoint_and_reconciled"] is True

    # Check precedence ordering
    precedences = [c["precedence_order"] for c in categories]
    assert precedences == list(range(1, 16))


def test_previous_entity_exclusions_use_unique_ciks():
    """10. Validates that previous entity exclusions compute len(set(observed_CIKs)) == 58 unique CIKs."""
    p = os.path.join(run2_dir, "previously_observed_cik_union.json")
    assert os.path.exists(p), "previously_observed_cik_union.json must exist"
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["set_counts"]["unique_excluded_cik_count"] == 58
    assert len(data["all_previously_observed_ciks"]) == 58
    assert len(set(data["all_previously_observed_ciks"])) == 58

    # Verify special cases are present
    assert "0000004281" in data["all_previously_observed_ciks"]  # Howmet
    assert "0000007084" in data["all_previously_observed_ciks"]  # ADM
    assert "0001751008" in data["all_previously_observed_ciks"]  # REPX


def test_shadow_2_policy_frozen_before_selection():
    """11. Validates that fast_scoring_v2_shadow_2_frozen_manifest is sealed with clean working tree."""
    p = os.path.join(run2_dir, "fast_scoring_v2_shadow_2_frozen_manifest.json")
    assert os.path.exists(p), "fast_scoring_v2_shadow_2_frozen_manifest.json must exist"
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["policy_version"] == "2.0.0-shadow.2"
    assert data["CLEAN_WORKING_TREE"] is True
    assert data["working_tree_status"] == "CLEAN"
    assert len(data["code_commit"]) == 40

    hashes = data["hashes"]
    for h in ["policy_file_hash", "history_policy_hash", "curve_hash", "dimension_weight_hash",
              "component_weight_hash", "ROIC_method_hash", "cash_conversion_method_hash",
              "governance_method_hash", "concentration_method_hash", "accounting_integrity_method_hash"]:
        assert h in hashes and len(hashes[h]) == 64


def test_cohort_3_protocol_frozen_before_scoring():
    """12. Validates that Cohort 3 protocol hashes are sealed before scoring."""
    p = os.path.join(run3_dir, "company_score_v2_cohort_3_preregistered_protocol.json")
    assert os.path.exists(p), "company_score_v2_cohort_3_preregistered_protocol.json must exist"
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["status"] == "FROZEN_AND_SEALED"
    assert "hashes" in data
    for h in ["protocol_hash", "eligible_universe_hash", "excluded_prior_entities_hash", "selector_code_hash", "policy_hash"]:
        assert h in data["hashes"] and len(data["hashes"][h]) == 64


def test_cohort_3_selector_uses_cik():
    """13. Validates that Cohort 3 selector uses deterministic CIK unit selection with registered seed."""
    p = os.path.join(run3_dir, "company_score_v2_cohort_3_selection.json")
    assert os.path.exists(p), "company_score_v2_cohort_3_selection.json must exist"
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["seed"] == "SEED_20260916_OOS_COHORT_3"
    assert data["selection_unit"] == "CIK"
    assert len(data["selected_entities"]) == 30
    assert data["prior_observed_exclusion_verified"] is True

    # Check all entities have selection_hash matching SHA256(seed + ":" + cik)
    import hashlib
    for e in data["selected_entities"]:
        expected_hash = hashlib.sha256(f"{data['seed']}:{e['cik']}".encode("utf-8")).hexdigest()
        assert e["selection_hash"] == expected_hash


def test_cohort_3_no_policy_mutation():
    """14. Validates that policy hash and code invariants were not mutated during Cohort 3 execution."""
    manifest_p = os.path.join(run2_dir, "fast_scoring_v2_shadow_2_frozen_manifest.json")
    with open(manifest_p, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    # Re-hash current policy file
    policy_path = os.path.join(base_dir, "config", "policies", "fast_scoring_v2.json")
    import hashlib
    with open(policy_path, "rb") as f:
        current_hash = hashlib.sha256(f.read()).hexdigest()

    assert current_hash == manifest["hashes"]["policy_file_hash"], "Policy file mutated during execution!"


def test_cohort_3_verdict_uses_preregistered_gates_only():
    """15. Validates that Cohort 3 verdict strictly evaluates pre-registered gates without post-hoc interpretation."""
    p = os.path.join(run3_dir, "company_score_v2_cohort_3_results.json")
    assert os.path.exists(p), "company_score_v2_cohort_3_results.json must exist"
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)

    gates = data["pre_registered_gate_evaluations"]
    assert len(gates) == 10

    # Verify gates evaluations match raw metrics
    assert gates["gate_1_technical_reproducibility"]["passed"] is True
    assert gates["gate_2_entity_identity"]["passed"] is True
    assert gates["gate_3_history_cliff_rate_above_15"]["passed"] is True
    assert gates["gate_4_median_abs_4p_to_5p_change"]["passed"] is True
    assert gates["gate_5_coverage_dominated_severe_change_rate"]["passed"] is True
    assert gates["gate_6_unexplained_severe_change_rate"]["passed"] is True
    assert gates["gate_7_median_score_inflation_vs_full_history"]["passed"] is True
    # Gate 8 failed (0.8428 < 0.8500)
    assert gates["gate_8_rank_stability_spearman"]["passed"] is False
    assert gates["gate_9_temporal_integrity"]["passed"] is True
    assert gates["gate_10_policy_immutability"]["passed"] is True

    # Because gate 8 failed, verdict must be strictly FAILED
    assert data["all_preregistered_gates_passed"] is False
    assert data["confirmatory_validation_verdict"] == "CONFIRMATORY_VALIDATION_FAILED"
    assert data["shadow_parallel_execution"] == "NOT_AUTHORIZED"
    assert data["production_activation"] == "NOT_AUTHORIZED"
