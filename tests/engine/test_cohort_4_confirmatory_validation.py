# -*- coding: utf-8 -*-
"""Unit tests for Cohort 4 Final Combined Confirmatory Validation of Shadow.4."""

import os
import json
import pytest

SEALS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "seals")
REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

from src.integrity.validation_seal_registry import verify_validation_seal_registry


def _load(fname):
    p = os.path.join(SEALS_DIR, fname)
    assert os.path.exists(p), f"Missing artifact: {p}"
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def test_cohort_4_confirmatory_verdict():
    v = _load("cohort_4_validation_verdict.json")
    assert v["validation_verdict"] == "SHADOW_4_CONFIRMATORY_VALIDATION_PASSED"
    assert v["readiness_status"] == "READY_FOR_DIRECTOR_SEAL_AND_ACTIVATION"
    assert v["no_additional_growth_cohort_planned"] is True


def test_cohort_4_reproducibility():
    r = _load("cohort_4_reproducibility.json")
    assert r["status"] == "REPRODUCIBILITY_CONFIRMED"
    assert r["categorical_discrepancies_count"] == 0
    assert r["max_observed_residual"] <= 0.0001
    assert r["comparison_summary"]["all_entities_match_within_tolerance"] is True
    assert r["comparison_summary"]["zero_categorical_divergences"] is True


def test_cohort_4_temporal_stability():
    t = _load("cohort_4_temporal_stability.json")
    assert t["status"] == "TEMPORAL_STABILITY_VALIDATED"
    gates = t["protocol_gates"]
    assert gates["severe_window_change_rate"]["passed"] is True
    assert gates["median_abs_4P_5P_change"]["passed"] is True
    assert gates["ordinal_stability_spearman"]["passed"] is True
    assert gates["ordinal_stability_kendall_tau"]["passed"] is True
    assert gates["median_absolute_rank_movement"]["passed"] is True
    assert gates["p90_absolute_rank_movement"]["passed"] is True
    assert t["statistical_metrics"]["spearman_rank_correlation"] >= 0.85
    assert t["statistical_metrics"]["kendall_tau_correlation"] >= 0.70
    assert t["statistical_metrics"]["severe_change_rate"] <= 0.10


def test_cohort_4_growth_v2_architecture():
    g = _load("cohort_4_growth_v2_validation.json")
    assert g["status"] == "GROWTH_V2_VALIDATION_PASSED"
    gates = g["protocol_gates"]
    assert gates["max_component_pair_abs_pearson"]["passed"] is True
    assert gates["min_growth_dimension_std_dev"]["passed"] is True
    assert gates["max_growth_dimension_ceiling_rate"]["passed"] is True
    assert gates["blocked_incremental_cash_metrics_remain_null"]["passed"] is True
    assert gates["gross_margin_missing_weight_remains_unallocated"]["passed"] is True
    assert gates["no_operating_margin_proxy_for_gross_margin"]["passed"] is True
    assert gates["no_non_growth_component_changes"]["passed"] is True
    assert g["dimension_distribution"]["std_dev"] >= 10.0
    assert g["dimension_distribution"]["ceiling_rate"] <= 0.10


def test_cohort_4_xbrl_fact_audit():
    x = _load("cohort_4_xbrl_fact_audit.json")
    assert x["audit_verdict"] == "PASSED_SUBSAMPLE"
    assert x["subsample_size"] == 12
    assert x["primary_concepts_audited_count"] == 19
    assert x["guard_evaluation"]["zero_division_guard_verified"] is True
    assert x["guard_evaluation"]["astronomical_growth_damping_verified"] is True
    assert x["total_primary_facts_verified"] > 200


def test_cohort_4_shadow_integration_and_isolation():
    s = _load("cohort_4_shadow_integration_audit.json")
    assert s["status"] == "SHADOW_INTEGRATION_VERIFIED"
    assert s["publisher_summary"]["events_published"] == 40
    assert s["publisher_summary"]["publisher_mode"] == "SHADOW_ONLY"
    assert s["publisher_summary"]["routing_consumption"] == "DISABLED"
    assert s["publisher_summary"]["investment_score_consumption"] == "DISABLED"
    assert s["publisher_summary"]["production_actionable"] is False
    assert s["store_summary"]["roundtrip_queries_verified"] == 40
    assert s["negative_isolation_gates"]["routing_consumption_events"]["observed"] == 0
    assert s["negative_isolation_gates"]["investment_score_consumption_events"]["observed"] == 0
    assert s["negative_isolation_gates"]["production_output_files_modified"]["observed"] == 0


def test_cohort_4_seal_chain_lifecycle():
    reg_file = os.path.join(SEALS_DIR, "validation_seal_registry.jsonl")
    rep = verify_validation_seal_registry(
        registry_path=reg_file,
        base_dir=REPO_DIR,
        target_validation_id="VAL-20260917-CONFIRMATORY-COHORT4-SHADOW4",
        require_full_lifecycle=True
    )
    assert rep["seal_chain_status"] == "VERIFIED_LOCAL_CHAIN_ONLY"
    assert rep["total_events_verified"] == 7
