# -*- coding: utf-8 -*-
"""Mandatory tests for History Window Bake-off Reconciliation.

Validates:
1. test_bakeoff_includes_all_eligible_cohort_1_entities
2. test_pooled_sample_equals_sum_of_cohort_samples
3. test_option_c_has_single_canonical_formula_per_metric
4. test_option_c_cash_conversion_uses_operating_income
5. test_option_c_does_not_modify_frozen_component_definitions
6. test_eligibility_verdict_blocked_when_population_unreconciled
7. test_confirmatory_execution_blocked_without_protected_remote
"""

import os
import json
import hashlib
import pytest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SEALS_DIR = os.path.join(BASE_DIR, "data", "seals")
POLICY_PATH = os.path.join(BASE_DIR, "config", "policies", "fast_scoring_v2.json")
EXPECTED_POLICY_HASH = "9928640f0efd62575d0d611915ffea5dc28698184d5ed400743a8b2127c379ed"


def _load_seal_artifact(filename: str) -> dict:
    path = os.path.join(SEALS_DIR, filename)
    assert os.path.exists(path), f"Required seal artifact {filename} does not exist in {SEALS_DIR}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# -----------------------------------------------------------------------------
# 1. test_bakeoff_includes_all_eligible_cohort_1_entities
# -----------------------------------------------------------------------------
def test_bakeoff_includes_all_eligible_cohort_1_entities():
    """Verify that the reconciled bake-off includes all 21 eligible Cohort 1 entities."""
    data = _load_seal_artifact("history_window_bakeoff_entity_population_reconciliation.json")
    table = data["cohort_1_entity_reconciliation_table"]
    
    included_entities = [e for e in table if e["included"]]
    excluded_entities = [e for e in table if not e["included"]]
    
    # Must have exactly 21 included entities
    assert len(included_entities) == 21, f"Expected 21 included Cohort 1 entities, got {len(included_entities)}"
    
    # Must account for the 2 excluded ADM cases
    assert len(excluded_entities) == 2, f"Expected 2 excluded Cohort 1 CIK entries, got {len(excluded_entities)}"
    excluded_ciks = {e["cik"] for e in excluded_entities}
    assert "0000004281" in excluded_ciks, "Howmet CIK 4281 must be explicitly documented as excluded"
    assert "0000007084" in excluded_ciks, "Canonical ADM CIK 7084 must be explicitly documented as excluded from baseline"
    
    for e in excluded_entities:
        assert e["exclusion_reason"] is not None and len(e["exclusion_reason"]) > 0
    
    # Verify presence of the 11 entities that were previously omitted
    included_tickers = {e["ticker"] for e in included_entities}
    previously_omitted = ["AAPL", "DHR", "INTC", "BA", "HALO", "DUOL", "AVGO", "MU", "TSLA", "COST", "CAT", "PLOW", "IPI", "REPX", "SD"]
    for tk in previously_omitted:
        assert tk in included_tickers, f"Entity {tk} must be included in reconciled Cohort 1"


# -----------------------------------------------------------------------------
# 2. test_pooled_sample_equals_sum_of_cohort_samples
# -----------------------------------------------------------------------------
def test_pooled_sample_equals_sum_of_cohort_samples():
    """Verify that the pooled sample size exactly equals the sum of all 4 cohort samples (5 + 21 + 30 + 30 = 86)."""
    data = _load_seal_artifact("history_window_bakeoff_recalculated_all_cohorts.json")
    summary = data["population_summary"]
    
    n_design = summary["design_cohort_n"]
    n_c1 = summary["cohort_1_exploratory_n"]
    n_c2 = summary["cohort_2_diagnostic_failure_n"]
    n_c3 = summary["cohort_3_diagnostic_history_window_n"]
    n_pooled = summary["total_pooled_n"]
    
    assert n_design == 5, f"Expected 5 design entities, got {n_design}"
    assert n_c1 == 21, f"Expected 21 Cohort 1 entities, got {n_c1}"
    assert n_c2 == 30, f"Expected 30 Cohort 2 entities, got {n_c2}"
    assert n_c3 == 30, f"Expected 30 Cohort 3 entities, got {n_c3}"
    assert n_pooled == 86, f"Expected 86 pooled entities, got {n_pooled}"
    
    # Exact arithmetic identity
    assert n_pooled == n_design + n_c1 + n_c2 + n_c3
    assert summary["arithmetic_identity_verified"] is True
    
    # Verify uniqueness of all 86 entities in details
    entities_opt_a = data["pooled_entity_details"]["OPTION_A"]
    assert len(entities_opt_a) == 86
    ciks = [e["cik"] for e in entities_opt_a]
    assert len(set(ciks)) == 86, "All 86 pooled entities must possess unique CIKs"


# -----------------------------------------------------------------------------
# 3. test_option_c_has_single_canonical_formula_per_metric
# -----------------------------------------------------------------------------
def test_option_c_has_single_canonical_formula_per_metric():
    """Verify that Option C freezes exactly one executed formula per metric family."""
    data = _load_seal_artifact("history_window_option_c_formula_reconciliation.json")
    specs = data["metric_family_specifications"]
    
    required_families = [
        "CAGR_METRICS",
        "LEVEL_METRICS",
        "CASH_CONVERSION_METRICS",
        "TRANSITION_PERSISTENCE_METRICS",
        "STABILITY_DISPERSION_METRICS",
        "DRAWDOWN_RESILIENCE_METRICS",
        "DILUTION_METRICS"
    ]
    
    for fam in required_families:
        assert fam in specs, f"Metric family {fam} missing from Option C formula specification"
        f_spec = specs[fam]
        
        # Check required metadata fields
        assert "implemented_formula" in f_spec and len(f_spec["implemented_formula"]) > 0
        assert "alternative_formula_not_used" in f_spec and len(f_spec["alternative_formula_not_used"]) > 0
        assert "code_path" in f_spec and len(f_spec["code_path"]) > 0
        assert "parameters" in f_spec and isinstance(f_spec["parameters"], (dict, list))
        assert "formula_hash" in f_spec and len(f_spec["formula_hash"]) == 64
    
    # Specific check for CAGR: exactly one formula, log-linear OLS explicitly rejected
    cagr_spec = specs["CAGR_METRICS"]
    assert "Decaying Multi-Span CAGR Blending" in cagr_spec["implemented_formula"]
    assert "Weighted Log-Linear" in cagr_spec["alternative_formula_not_used"]


# -----------------------------------------------------------------------------
# 4. test_option_c_cash_conversion_uses_operating_income
# -----------------------------------------------------------------------------
def test_option_c_cash_conversion_uses_operating_income():
    """Verify that cash conversion strictly uses operating_income as denominator, never EBITDA."""
    # Check formula specification
    formula_data = _load_seal_artifact("history_window_option_c_formula_reconciliation.json")
    cc_spec = formula_data["metric_family_specifications"]["CASH_CONVERSION_METRICS"]
    
    assert cc_spec["parameters"]["denominator"] == "operating_income"
    assert "EBITDA" not in cc_spec["implemented_formula"]
    assert "EBITDA" in cc_spec["alternative_formula_not_used"]
    assert "operating_income" in cc_spec["implemented_formula"]
    
    # Check formal audit deliverable
    audit_data = _load_seal_artifact("history_window_option_c_cash_conversion_contract_audit.json")
    findings = audit_data["findings"]
    assert findings["prior_delivered_specification"]["classification"] == "OPTION_C_RESULTS = INVALID_METHOD_MUTATION"
    assert findings["contractual_baseline"]["canonical_denominator"] == "operating_income"
    assert "EBITDA" in findings["contractual_baseline"]["forbidden_metrics"]
    assert findings["compliance_status"] == "FULL_CONTRACT_COMPLIANCE_RESTORED"


# -----------------------------------------------------------------------------
# 5. test_option_c_does_not_modify_frozen_component_definitions
# -----------------------------------------------------------------------------
def test_option_c_does_not_modify_frozen_component_definitions():
    """Verify that fast_scoring_v2.json remains byte-identical and growth redesign is deferred."""
    # Verify policy file hash
    with open(POLICY_PATH, "rb") as f:
        policy_bytes = f.read()
    actual_hash = hashlib.sha256(policy_bytes).hexdigest()
    assert actual_hash == EXPECTED_POLICY_HASH, f"Policy hash mismatch: {actual_hash} != {EXPECTED_POLICY_HASH}"
    
    # Verify policy contents
    policy = json.loads(policy_bytes.decode("utf-8"))
    assert policy["policy_id"] == "fast_scoring_v2"
    
    # Verify growth redesign deferred flag in verdict
    verdict = _load_seal_artifact("history_window_option_eligibility_verdict_corrected.json")
    assert verdict["normative_constraints"]["GROWTH_REDESIGN"] == "DEFERRED"


# -----------------------------------------------------------------------------
# 6. test_eligibility_verdict_blocked_when_population_unreconciled
# -----------------------------------------------------------------------------
def test_eligibility_verdict_blocked_when_population_unreconciled():
    """Verify that policy adoption is not authorized and provisional statuses are maintained."""
    verdict = _load_seal_artifact("history_window_option_eligibility_verdict_corrected.json")
    constraints = verdict["normative_constraints"]
    
    # Policy selection must be blocked
    assert constraints["HISTORY_WINDOW_POLICY_SELECTION"] == "NOT_AUTHORIZED"
    assert constraints["COHORT_4"] == "NOT_AUTHORIZED"
    
    # Provisional statuses must be preserved
    statuses = verdict["provisional_option_statuses"]
    assert statuses["OPTION_A"] == "PENDING_RECONCILED_BAKEOFF"
    assert statuses["OPTION_B"] == "PENDING_RECONCILED_BAKEOFF"
    assert statuses["OPTION_C"] == "INVALID_PENDING_FORMULA_RECONCILIATION"
    assert statuses["OPTION_D"] == "PENDING_RECONCILED_BAKEOFF"
    assert statuses["OPTION_E"] == "PENDING_RECONCILED_BAKEOFF"


# -----------------------------------------------------------------------------
# 7. test_confirmatory_execution_blocked_without_protected_remote
# -----------------------------------------------------------------------------
def test_confirmatory_execution_blocked_without_protected_remote():
    """Verify that confirmatory execution remains strictly blocked pending remote anchor verification."""
    verdict = _load_seal_artifact("history_window_option_eligibility_verdict_corrected.json")
    constraints = verdict["normative_constraints"]
    
    assert constraints["PROTECTED_REMOTE_ANCHOR"] == "PENDING_EFFECTIVE_VERIFICATION"
    assert constraints["CONFIRMATORY_EXECUTION"] == "BLOCKED"
    
    # Check effective remote configuration audit
    remote_audit = _load_seal_artifact("protected_remote_effective_configuration_audit.json")
    flags = remote_audit["status_flags"]
    assert flags["PROTECTED_REMOTE_ANCHOR"] == "NOT_YET_VERIFIED"
    assert flags["REMOTE_PROTECTION_CONFIGURATION"] == "PENDING_VERIFICATION"
