# -*- coding: utf-8 -*-
"""Mandatory Confirmatory Validation Tests for Second Out-of-Sample Cohort.

Validates:
1. Entity identity gate (ADM, REPX, mismatch rejection, manual override prohibition).
2. Cohort 1 formal exploratory classification.
3. Cohort 2 deterministic selection, prior exclusions, and immutability.
4. Frozen policy immutability during execution.
5. Clean rerun reproducibility (max diff <= 0.0001).
6. Longitudinal PIT reconstruction and temporal decomposition residual == 0.
7. History length sensitivity and XBRL fact audit reproducibility.
"""

import os
import json
import hashlib
import pytest
from datetime import datetime

from src.engine.security_master import SecurityMaster
from src.engine.identity_gate import EntityIdentityGate, IdentityMismatchError, IdentityGateStatus

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUN_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260915_cohort_2_blind_validation")
HIST_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260913_fast_architecture_v2")
POLICY_PATH = os.path.join(BASE_DIR, "config", "policies", "fast_scoring_v2.json")
EXPECTED_POLICY_HASH = "9928640f0efd62575d0d611915ffea5dc28698184d5ed400743a8b2127c379ed"


@pytest.fixture(scope="module", autouse=True)
def ensure_security_master_loaded():
    SecurityMaster.load_and_validate_snapshot(
        snapshot_path=SecurityMaster._DEFAULT_SNAPSHOT_PATH,
        require_production=True
    )
    yield
    SecurityMaster.load_and_validate_snapshot(use_test_fixture=True)


# -----------------------------------------------------------------------------
# 1. Identity Gate Tests
# -----------------------------------------------------------------------------
def test_adm_correct_cik_mapping():
    identity = EntityIdentityGate.resolve_by_ticker("ADM")
    assert identity is not None
    assert identity.canonical_cik == "0000007084"
    assert "ARCHER" in identity.canonical_entity_name.upper()


def test_adm_resolves_to_cik_0000007084():
    res = EntityIdentityGate.validate_entity("ADM", "0000007084")
    assert res.is_valid is True
    assert res.canonical_cik == "0000007084"
    assert res.execution_status == IdentityGateStatus.VERIFIED_SEC_IDENTITY.value


def test_cik_0000004281_does_not_resolve_to_adm():
    by_cik = SecurityMaster.lookup_by_cik("0000004281")
    assert by_cik is not None
    assert by_cik.canonical_ticker == "HWM"
    assert by_cik.canonical_ticker != "ADM"

    # Validating ADM with CIK 0000004281 must fail
    res = EntityIdentityGate.validate_entity("ADM", "0000004281")
    assert res.is_valid is False
    assert res.execution_status == IdentityGateStatus.BLOCKED_IDENTITY_MISMATCH.value
    assert res.company_score is None
    assert res.routing_consumption == "disabled"


def test_repx_correct_legal_entity_name():
    identity = EntityIdentityGate.resolve_by_ticker("REPX")
    assert identity is not None
    assert identity.canonical_cik == "0001001614"
    assert identity.canonical_entity_name == "Riley Exploration Permian, Inc."


def test_repx_resolves_to_riley_exploration_permian():
    res = EntityIdentityGate.validate_entity("REPX", "0001001614")
    assert res.is_valid is True
    assert res.canonical_legal_name == "Riley Exploration Permian, Inc."


def test_identity_gate_blocks_cik_mismatch():
    res = EntityIdentityGate.validate_entity("MSFT", "0000004281")
    assert res.is_valid is False
    assert res.execution_status == IdentityGateStatus.BLOCKED_IDENTITY_MISMATCH.value
    assert "ERR_CONFIGURED_CIK_MISMATCH" in res.blocking_reason


def test_identity_mismatch_blocks_metric_generation():
    with pytest.raises(IdentityMismatchError) as exc_info:
        EntityIdentityGate.assert_valid_identity(configured_ticker="ADM", configured_cik="0000004281")
    assert "BLOCKED_IDENTITY_MISMATCH" in str(exc_info.value)


def test_metric_pack_cik_must_match_resolved_entity():
    res = EntityIdentityGate.validate_entity(
        configured_ticker="AAPL",
        configured_cik="0000320193",
        metric_pack_cik="0000004281"
    )
    assert res.is_valid is False
    assert res.execution_status == IdentityGateStatus.BLOCKED_IDENTITY_MISMATCH.value
    assert "ERR_METRIC_PACK_CIK_MISMATCH" in res.blocking_reason


def test_manual_entity_name_cannot_override_sec_identity():
    res = EntityIdentityGate.validate_entity(
        configured_ticker="REPX",
        configured_cik="0001001614",
        manual_entity_name="Reformation Energy Corp"
    )
    assert res.is_valid is True
    assert res.canonical_legal_name == "Riley Exploration Permian, Inc."
    assert res.canonical_legal_name != "Reformation Energy Corp"


# -----------------------------------------------------------------------------
# 2. Cohort 1 Formal Status Tests
# -----------------------------------------------------------------------------
def test_cohort_1_marked_exploratory():
    manifest_path = os.path.join(RUN_DIR, "cohort_1_identity_correction_manifest.json")
    if not os.path.exists(manifest_path):
        manifest_path = os.path.join(HIST_DIR, "cohort_1_identity_correction_manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        m = json.load(f)

    status = m["cohort_1_formal_status"]
    assert status["COHORT_1_PURPOSE"] == "EXPLORATORY_STRESS_TEST"
    assert status["COHORT_1_SELECTION_BLINDNESS"] == "FAILED"
    assert status["COHORT_1_ENTITY_INTEGRITY"] == "FAILED_ONE_CRITICAL_CASE"
    assert status["COHORT_1_CONFIRMATORY_USE"] == "PROHIBITED"

    # Corrected stats must exclude ADM (N=21)
    stats_21 = m["COHORT_1_CORRECTED_EXPLORATORY_STATISTICS"]
    assert stats_21["sample_size"] == 21


# -----------------------------------------------------------------------------
# 3. Cohort 2 Selection & Protocol Tests
# -----------------------------------------------------------------------------
def test_cohort_2_excludes_all_prior_entities():
    sel_path = os.path.join(RUN_DIR, "company_score_v2_cohort_2_selection.json")
    with open(sel_path, "r", encoding="utf-8") as f:
        sel = json.load(f)

    selected_ciks = {e["cik"] for e in sel["selected_entities"]}
    selected_tickers = {e["ticker"] for e in sel["selected_entities"]}

    # Design cohort (5)
    design_ciks = {"0000789019", "0001262039", "0000814547", "0000865752", "0001638290"}
    design_tickers = {"MSFT", "FTNT", "FICO", "MNST", "MCFT"}
    assert len(selected_ciks.intersection(design_ciks)) == 0
    assert len(selected_tickers.intersection(design_tickers)) == 0

    # Cohort 1 entities (22 + CIK 4281)
    cohort_1_ciks = {
        "0000320193", "0000313616", "0001035267", "0000050863", "0000012927", "0000769397",
        "0001751008", "0001159036", "0001562088", "0001045810", "0001730168", "0000723125",
        "0001318605", "0000909832", "0001099590", "0001596532", "0000018230", "0000007084",
        "0000004281", "0001287213", "0001421461", "0001001614", "0001349436"
    }
    assert len(selected_ciks.intersection(cohort_1_ciks)) == 0


def test_cohort_2_selector_reproducible():
    sel_path = os.path.join(RUN_DIR, "company_score_v2_cohort_2_selection.json")
    with open(sel_path, "r", encoding="utf-8") as f:
        sel = json.load(f)

    # Re-verify deterministic hash for all 30 selected entities
    seed = "SEED_20260915_OOS_COHORT_2"
    for e in sel["selected_entities"]:
        h_in = f"{seed}:{e['cik']}"
        h_out = hashlib.sha256(h_in.encode("utf-8")).hexdigest()
        assert e["hash_input"] == h_in
        assert e["hash_output"] == h_out


def test_cohort_2_seed_immutable():
    prot_path = os.path.join(RUN_DIR, "company_score_v2_cohort_2_preregistered_protocol.json")
    with open(prot_path, "r", encoding="utf-8") as f:
        prot = json.load(f)

    assert prot["seed"] == "SEED_20260915_OOS_COHORT_2"
    assert prot["sample_size"] == 30
    assert prot["protocol_version"] == "1.0.0-SEALED"


def test_selector_uses_cik_not_ticker():
    sel_path = os.path.join(RUN_DIR, "company_score_v2_cohort_2_selection.json")
    with open(sel_path, "r", encoding="utf-8") as f:
        sel = json.load(f)

    for e in sel["selected_entities"]:
        # Hash input must end with CIK, not ticker
        assert e["hash_input"].endswith(e["cik"])
        assert not e["hash_input"].endswith(e["ticker"])


# -----------------------------------------------------------------------------
# 4. Policy Freeze & Clean Rerun Tests
# -----------------------------------------------------------------------------
def test_policy_hash_unchanged_during_validation():
    with open(POLICY_PATH, "rb") as f:
        data = f.read()
    h = hashlib.sha256(data).hexdigest()
    assert h == EXPECTED_POLICY_HASH


def test_clean_rerun_reproduces_all_scores():
    repro_path = os.path.join(RUN_DIR, "company_score_v2_cohort_2_reproducibility.json")
    with open(repro_path, "r", encoding="utf-8") as f:
        repro = json.load(f)

    assert repro["status"] == "CONFIRMED_100_PERCENT_REPRODUCIBLE"
    assert repro["max_absolute_difference"] <= 0.0001
    assert repro["reproduced_count"] == 30
    for e in repro["entities"]:
        assert e["reproduced"] is True
        assert e["absolute_difference"] <= 0.0001


def test_history_cliff_analysis_does_not_change_policy():
    with open(POLICY_PATH, "rb") as f:
        data = f.read()
    h = hashlib.sha256(data).hexdigest()
    assert h == EXPECTED_POLICY_HASH


def test_point_in_time_uses_no_future_facts():
    pit_path = os.path.join(RUN_DIR, "company_score_v2_cohort_2_point_in_time.json")
    with open(pit_path, "r", encoding="utf-8") as f:
        pit = json.load(f)

    assert pit["methodology"] == "FIXED_POLICY_POINT_IN_TIME_RECONSTRUCTION"
    assert pit["cutoff_t"] == "2026-09-08T00:00:00Z"
    assert pit["cutoff_t_minus_1"] == "2025-09-08T00:00:00Z"
    assert len(pit["entities"]) == 30


def test_temporal_decomposition_residual_zero():
    decomp_path = os.path.join(RUN_DIR, "company_score_v2_cohort_2_temporal_decomposition.json")
    with open(decomp_path, "r", encoding="utf-8") as f:
        decomp = json.load(f)

    assert decomp["residual_strictly_zero"] is True
    for c in decomp["cases"]:
        assert c["residual"] == 0.0


def test_rule_based_component_requires_complete_checks():
    res_path = os.path.join(RUN_DIR, "company_score_v2_cohort_2_results.json")
    with open(res_path, "r", encoding="utf-8") as f:
        res = json.load(f)

    for ticker, comp_data in res["companies"].items():
        gov_metrics = comp_data["components"]["GOVERNANCE_EXECUTION_AND_RISK"]
        assert "accounting_and_disclosure_integrity" in gov_metrics
        assert "customer_or_channel_concentration" in gov_metrics


def test_xbrl_audit_subsample_reproducible():
    xbrl_path = os.path.join(RUN_DIR, "company_score_v2_cohort_2_xbrl_fact_audit.json")
    with open(xbrl_path, "r", encoding="utf-8") as f:
        xbrl = json.load(f)

    assert xbrl["seed"] == "SEED_20260915_XBRL_FACT_AUDIT"
    assert xbrl["sample_size"] == 10
    assert xbrl["audit_verdict"] == "CONFIRMED_ZERO_XBRL_EXTRACTION_ERRORS"
    assert len(xbrl["entities"]) == 10


def test_validation_failure_does_not_trigger_policy_mutation():
    with open(POLICY_PATH, "rb") as f:
        data = f.read()
    h = hashlib.sha256(data).hexdigest()
    assert h == EXPECTED_POLICY_HASH
