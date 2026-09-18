# -*- coding: utf-8 -*-
"""
test_security_selector_repair_and_cohort_5_protocol.py
======================================================
Comprehensive test suite validating:
1. Two-Level Security Resolution Engine (CIK = legal issuer, Security = canonical common equity).
2. Elimination of naive dictionary inversion.
3. Strict exclusion of warrants, units, rights, preferreds, and ambiguous share classes.
4. Independent evaluation of VRM (Common Stock) vs VRMWW (Equity Warrant).
5. Unambiguous historical recording of Cohort 4 failure without rehabilitation.
6. Cohort 5 protocol draft and exclusion manifest integrity.
7. Shadow.4 frozen policy hash immutability.
8. FAST Activation, Canary/Rollback, and Consumer Authorization contracts (strict pre-activation state).
"""

import os
import json
import pytest

from src.engine.security_master import SecurityMaster
from src.engine.security_selector import (
    SecuritySelector,
    SecurityClassEnum,
    MANDATORY_EXCLUSIONS,
)

SEALS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data", "seals"
)

FROZEN_SHADOW_4_HASH = "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"


@pytest.fixture(autouse=True, scope="module")
def setup_security_master():
    """Ensure real SecurityMaster snapshot is loaded for the selector tests."""
    SecurityMaster.load_and_validate_snapshot(
        snapshot_path=SecurityMaster._DEFAULT_SNAPSHOT_PATH,
        require_production=False
    )
    yield
    # Restore fixture state for other test suites
    SecurityMaster.load_and_validate_snapshot(use_test_fixture=True)


def _load_seal(filename: str):
    path = os.path.join(SEALS_DIR, filename)
    assert os.path.exists(path), f"Artifact missing: {path}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def test_cik_maps_to_all_securities_not_last_security():
    """1. Ensure SecurityMaster indexes all securities per CIK, never overwriting with the last one."""
    # Test Vroom (has VRM and VRMWW)
    vroom_securities = SecurityMaster.lookup_securities_by_cik("0001580864")
    assert len(vroom_securities) >= 2
    tickers = [s.canonical_ticker for s in vroom_securities]
    assert "VRM" in tickers
    assert "VRMWW" in tickers

    # Test Life360 (has LIF and LIFX)
    life_securities = SecurityMaster.lookup_securities_by_cik("0001581760")
    assert len(life_securities) >= 2
    life_tickers = [s.canonical_ticker for s in life_securities]
    assert "LIF" in life_tickers
    assert "LIFX" in life_tickers


def test_warrant_cannot_overwrite_common_equity():
    """2. Ensure warrants cannot overwrite canonical common equity for an issuer CIK."""
    # CIK 0001580864 resolves canonically to VRM, NOT VRMWW
    primary = SecurityMaster.lookup_by_cik("0001580864")
    assert primary is not None
    assert primary.canonical_ticker == "VRM"
    assert primary.canonical_ticker != "VRMWW"

    # SecuritySelector resolution
    res = SecuritySelector.resolve_cik("0001580864")
    assert res.primary_security_ticker == "VRM"
    assert res.primary_security_ticker != "VRMWW"


def test_same_cik_does_not_transfer_security_eligibility():
    """3. Verify that sharing a CIK with an eligible issuer does NOT transfer common-equity eligibility to a derivative."""
    res = SecuritySelector.resolve_cik("0001580864")
    vrm_detail = next(d for d in res.all_securities if d.ticker == "VRM")
    vrmww_detail = next(d for d in res.all_securities if d.ticker == "VRMWW")

    assert vrm_detail.cik == vrmww_detail.cik == "0001580864"
    assert vrm_detail.legal_name == vrmww_detail.legal_name == "Vroom, Inc."
    
    # Eligibility must differ by security class
    assert vrm_detail.security_class == SecurityClassEnum.COMMON_EQUITY
    assert vrm_detail.is_eligible_common_equity is True

    assert vrmww_detail.security_class == SecurityClassEnum.EQUITY_WARRANT
    assert vrmww_detail.is_eligible_common_equity is False
    assert vrmww_detail.security_class in MANDATORY_EXCLUSIONS


def test_primary_common_equity_selection_is_deterministic():
    """4. Primary common equity resolution must be 100% deterministic across repeated runs."""
    multi_ciks = ["0000008063", "0000886128", "0001164727", "0001580864", "0001581760"]
    for cik in multi_ciks:
        res1 = SecuritySelector.resolve_cik(cik)
        res2 = SecuritySelector.resolve_cik(cik)
        assert res1.primary_security_ticker == res2.primary_security_ticker
        assert res1.selection_rule == res2.selection_rule
        assert res1.is_eligible == res2.is_eligible


def test_ambiguous_common_equity_class_is_excluded():
    """5. Verify that ambiguous/unresolved share classes are strictly excluded from common equity eligibility."""
    assert SecurityClassEnum.UNRESOLVED_SHARE_CLASS in MANDATORY_EXCLUSIONS
    
    # Verify mandatory exclusions definition
    expected_exclusions = {
        SecurityClassEnum.EQUITY_WARRANT,
        SecurityClassEnum.UNIT,
        SecurityClassEnum.RIGHT,
        SecurityClassEnum.PREFERRED_STOCK,
        SecurityClassEnum.CONVERTIBLE_SECURITY,
        SecurityClassEnum.DEBT_SECURITY,
        SecurityClassEnum.OPTION,
        SecurityClassEnum.DERIVATIVE,
        SecurityClassEnum.FUND_SHARE,
        SecurityClassEnum.HISTORICAL_INACTIVE_SECURITY,
        SecurityClassEnum.UNRESOLVED_SHARE_CLASS,
    }
    assert MANDATORY_EXCLUSIONS == expected_exclusions


def test_vrmww_is_excluded_as_warrant():
    """6. Verify VRMWW is explicitly classified as EQUITY_WARRANT and rejected."""
    sec_class, reason = SecuritySelector.classify_security("VRMWW", ["VRM", "VRMWW"])
    assert sec_class == SecurityClassEnum.EQUITY_WARRANT
    assert sec_class in MANDATORY_EXCLUSIONS
    assert reason is not None


def test_vrm_is_evaluated_independently():
    """7. Verify VRM is classified independently as COMMON_EQUITY and is eligible."""
    sec_class, reason = SecuritySelector.classify_security("VRM", ["VRM", "VRMWW"])
    assert sec_class == SecurityClassEnum.COMMON_EQUITY
    assert sec_class not in MANDATORY_EXCLUSIONS
    assert reason is None


def test_cohort_4_historical_security_gate_is_failed():
    """8. Confirm Cohort 4 is contractually recorded as FAILED on the security identity gate."""
    reassessment = _load_seal("cohort_4_confirmatory_verdict_reassessment.json")
    assert reassessment["COHORT_4_HARD_IDENTITY_GATE"] == "FAILED"
    assert reassessment["SHADOW_4_CONFIRMATORY_VALIDATION"] == "FAILED"
    assert "VRMWW" in reassessment["COHORT_4_FAILURE_REASON"]


def test_cohort_4_is_not_rehabilitated():
    """9. Confirm Cohort 4 is NOT rehabilitated and maintains favorable diagnostic status only."""
    correction = _load_seal("cohort_4_security_gate_historical_test_correction.json")
    assert correction["historical_status_summary"]["cohort_4_verdict"] == "DIAGNOSTICALLY_FAVORABLE_CONFIRMATORILY_FAILED"
    assert correction["historical_status_summary"]["rehabilitation_permitted"] is False


def test_cohort_5_excludes_all_cohort_4_ciks():
    """10. Verify Cohort 5 exclusion manifest contains all 40 Cohort 4 CIKs and total 126 excluded CIKs."""
    manifest = _load_seal("cohort_5_previous_cik_exclusion_manifest.json")
    assert manifest["breakdown_by_cohort"]["COHORT_4"] == 40
    assert manifest["total_excluded_ciks"] == 126
    
    # Verify Vroom CIK is among excluded
    assert "0001580864" in manifest["previously_observed_CIKs"]
    assert len(manifest["previously_observed_CIKs"]) == 126

    # Verify Protocol Draft
    protocol = _load_seal("cohort_5_confirmatory_protocol_draft.json")
    assert protocol["sample_size"] == 40
    assert protocol["selection_status"] == "BLOCKED_PENDING_EXTERNAL_ANCHOR"
    assert protocol["eligible_universe_count"] == 770


def test_shadow_4_policy_hash_is_unchanged():
    """11. Verify Shadow.4 policy hash and parameters are 100% frozen and intact."""
    manifest = _load_seal("fast_scoring_v2_shadow_4_frozen_manifest.json")
    assert manifest["policy_hash"] == FROZEN_SHADOW_4_HASH
    weights = manifest["dimension_weights"]
    assert weights["FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY"] == 0.30
    assert weights["GROWTH_QUALITY_AND_PERSISTENCE"] == 0.25
    assert weights["OPERATING_ECONOMICS_AND_VALUE_CAPTURE"] == 0.25
    assert weights["GOVERNANCE_EXECUTION_AND_RISK"] == 0.20
    assert manifest["temporal_methodology"]["method"] == "OPTION_C_RECENCY_WEIGHTED"
    assert manifest["growth_dimension"]["version"] == "GROWTH_DIRECTOR_CANDIDATE_V2"


def test_activation_contract_does_not_enable_consumers():
    """12. Verify FAST activation state machine is in SHADOW_ONLY and consumers are unauthorized."""
    sm = _load_seal("fast_activation_state_machine_contract.json")
    assert sm["production_activation_authorized"] is False
    assert sm["current_operational_state"] == "SHADOW_ONLY"

    consumers = _load_seal("fast_consumer_authorization_contract.json")
    auth_state = consumers["current_authorization_state"]
    assert auth_state["ROUTING_CONSUMPTION"] == "DISABLED"
    assert auth_state["INVESTMENT_SCORE_CONSUMPTION"] == "DISABLED"
    for c in consumers["consumer_registry"]:
        assert c["current_status"] == "BLOCKED"


def test_routing_remains_disabled():
    """13. Verify routing consumption remains strictly disabled."""
    consumers = _load_seal("fast_consumer_authorization_contract.json")
    assert consumers["current_authorization_state"]["ROUTING_CONSUMPTION"] == "DISABLED"

    reassessment = _load_seal("cohort_4_confirmatory_verdict_reassessment.json")
    assert reassessment["ROUTING_CONSUMPTION"] == "DISABLED"


def test_investment_score_remains_disabled():
    """14. Verify investment score consumption remains strictly disabled and outputs non-actionable."""
    consumers = _load_seal("fast_consumer_authorization_contract.json")
    assert consumers["current_authorization_state"]["INVESTMENT_SCORE_CONSUMPTION"] == "DISABLED"

    reassessment = _load_seal("cohort_4_confirmatory_verdict_reassessment.json")
    assert reassessment["INVESTMENT_SCORE_CONSUMPTION"] == "DISABLED"
    assert reassessment["FAST_OUTPUTS_ACTIONABLE"] is False


def test_fast_v1_fallback_remains_available():
    """15. Verify FAST V1 fallback engine is active and rollback guarantees are preserved."""
    canary = _load_seal("fast_canary_and_rollback_contract.json")
    v1_fb = canary["rollback_and_kill_switch"]["fast_v1_fallback"]
    assert v1_fb["policy_target"] == "fast_scoring_v1.json"
    assert "Preserved 100% invariant" in v1_fb["fallback_behavior"]

    reassessment = _load_seal("cohort_4_confirmatory_verdict_reassessment.json")
    assert reassessment["FAST_V1_FALLBACK"] == "PRESERVED"
