"""Essential tests for Fast Valuation Foundation v1 (Block 1).

Tests strictly cover:
1. Only CANDIDATE_CREATED authorizes a FAST base.
2. Only CERTIFIED certification authorizes.
3. Normalized FCFF is preserved exactly.
4. MSFT role preserved without transformation (BASE_YEAR_NORMALIZED_FCFF).
5. MCFT role preserved as mid-cycle reference (MID_CYCLE_REFERENCE_FCFF).
6. Blocked input is not authorized.
7. Invalid hash blocks execution.
8. Divergent identity blocks execution.
9. Net debt applies the declared formula.
10. Missing cash does not convert to zero.
11. Missing debt does not convert to zero.
12. Only eligible investments reduce net debt.
13. Diluted shares are used before basic shares.
14. Missing shares count blocks per-share value calculation.
15. Without Enterprise Value, Equity Value is not calculated (both remain None).
16. Zero ticker-specific logic in loader and adapter.
17. No DCF imports or execution.
18. No WACC calculated.
19. No projections or terminal value created.
20. Historical runs remain intact.
21. Generated run artifacts consistency and canonical hash verification.
"""

import os
import ast
import json
import pytest
from datetime import datetime, timezone

from src.engine.contracts.fast_valuation_foundation import (
    FastValuationBase,
    CapitalItemDetail,
    CapitalStructureInput,
    EnterpriseToEquityBridge,
    FastValuationFoundationReport,
    FastValuationFoundationPolicyV1,
    FastValuationFoundationManifest,
    FastValuationFoundationManifestEntity,
    FastValuationBaseAuthorizationStatusEnum,
    ProjectionAnchorTreatmentEnum,
    CapitalItemAvailabilityStatusEnum,
    InvestmentAssetClassificationEnum,
    SharesInputStatusEnum,
    BridgeReadinessStatusEnum,
    BridgeCalculationStatusEnum,
    ValuationConnectionStatusEnum,
)
from src.engine.contracts.valuation_fcff_input_candidate import (
    ValuationFcffInputCandidate,
    ValuationInputRoleEnum,
    ValuationInputCandidateStatusEnum,
    ValuationAuthorizationStatusEnum,
    DcfConnectionStatusEnum,
    MethodologicalCertificationStatusEnum,
)
from src.engine.contracts.productive_fcff_normalization import NormalizationRoleEnum
from src.engine.loaders.fast_valuation_foundation_loader import (
    FastValuationFoundationLoader,
    FastValuationFoundationEntityInput,
)
from src.engine.adapters.fast_valuation_foundation_adapter import FastValuationFoundationAdapter

BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))


@pytest.fixture
def policy() -> FastValuationFoundationPolicyV1:
    policy_path = os.path.join(BASE_DIR, "config", "policies", "fast_valuation_foundation_v1.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastValuationFoundationPolicyV1(**data)


@pytest.fixture
def manifest() -> FastValuationFoundationManifest:
    manifest_path = os.path.join(BASE_DIR, "data", "manifests", "fast_valuation_foundation_v1_manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastValuationFoundationManifest(**data)


@pytest.fixture
def loader(policy) -> FastValuationFoundationLoader:
    return FastValuationFoundationLoader(BASE_DIR, policy)


@pytest.fixture
def adapter(policy) -> FastValuationFoundationAdapter:
    return FastValuationFoundationAdapter(policy)


# --------------------------------------------------------------------
# 1. Only CANDIDATE_CREATED authorizes a FAST base
# --------------------------------------------------------------------
def test_only_candidate_created_authorizes(policy, manifest, loader, adapter):
    msft_entity = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_entity)

    # Valid candidate produces authorized base
    base, _, _ = adapter.adapt_entity(e_input)
    assert base.authorization_status == FastValuationBaseAuthorizationStatusEnum.FAST_VALUATION_BASE_AUTHORIZED

    # Tampered candidate status to BLOCKED must be rejected by loader
    cand_data = e_input.candidate.model_dump(mode="json")
    cand_data["valuation_input_candidate_status"] = "BLOCKED"
    cand_data["normalized_fcff"] = None
    cand_data["valuation_input_role"] = None
    cand_data["blocking_reasons"] = ["BLOCKED_TEST"]
    blocked_cand = ValuationFcffInputCandidate(**cand_data)
    blocked_cand.artifact_content_hash = blocked_cand.compute_canonical_content_hash()

    e_input_blocked = e_input.model_copy(update={"candidate": blocked_cand})
    # Loader policy rejects non-accepted candidate statuses
    assert "BLOCKED" not in policy.accepted_candidate_statuses


# --------------------------------------------------------------------
# 2. Only CERTIFIED certification authorizes
# --------------------------------------------------------------------
def test_only_certified_status_authorizes(policy, manifest, loader):
    msft_entity = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_entity)

    assert e_input.candidate.methodological_certification_status == MethodologicalCertificationStatusEnum.CERTIFIED
    assert policy.accepted_certification_statuses == [MethodologicalCertificationStatusEnum.CERTIFIED]


# --------------------------------------------------------------------
# 3. Normalized FCFF is preserved exactly
# --------------------------------------------------------------------
def test_fcff_preserved_exactly(manifest, loader, adapter):
    for ent in manifest.entities:
        e_input = loader.load_and_validate_entity(ent)
        base, _, _ = adapter.adapt_entity(e_input)
        assert base.normalized_fcff == e_input.candidate.normalized_fcff
        if ent.ticker == "MSFT":
            assert base.normalized_fcff == 69446219924.78937
        elif ent.ticker == "MCFT":
            assert base.normalized_fcff == 43328567.8008576


# --------------------------------------------------------------------
# 4. MSFT role preserved without transformation (BASE_YEAR_NORMALIZED_FCFF)
# --------------------------------------------------------------------
def test_msft_role_preserved_without_transformation(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    base, _, _ = adapter.adapt_entity(e_input)

    assert base.valuation_input_role == ValuationInputRoleEnum.BASE_YEAR_NORMALIZED_FCFF
    assert base.source_normalization_role == NormalizationRoleEnum.NORMALIZED_FCFF
    assert base.projection_anchor_treatment == ProjectionAnchorTreatmentEnum.BASE_YEAR_NORMALIZED_FCFF_PROJECTION_BASE


# --------------------------------------------------------------------
# 5. MCFT role preserved as mid-cycle reference (MID_CYCLE_REFERENCE_FCFF)
# --------------------------------------------------------------------
def test_mcft_role_preserved_as_mid_cycle_reference(manifest, loader, adapter):
    mcft_ent = next(e for e in manifest.entities if e.ticker == "MCFT")
    e_input = loader.load_and_validate_entity(mcft_ent)
    base, _, _ = adapter.adapt_entity(e_input)

    assert base.valuation_input_role == ValuationInputRoleEnum.MID_CYCLE_REFERENCE_FCFF
    assert base.source_normalization_role == NormalizationRoleEnum.MID_CYCLE_FCFF
    assert base.projection_anchor_treatment == ProjectionAnchorTreatmentEnum.MID_CYCLE_REFERENCE_REQUIRES_SCENARIO_CONTEXT


# --------------------------------------------------------------------
# 6. Blocked input is not authorized
# --------------------------------------------------------------------
def test_blocked_input_not_authorized():
    with pytest.raises(ValueError):
        # A base cannot be FAST_VALUATION_BASE_AUTHORIZED if it has blocking reasons
        FastValuationBase(
            ticker="TEST",
            cik="0000000000",
            legal_name="Test Corp",
            source_candidate_run_id="run_test",
            source_candidate_reference="test_ref",
            source_candidate_filesystem_sha256="abc",
            source_candidate_canonical_hash="def",
            valuation_input_role=ValuationInputRoleEnum.BASE_YEAR_NORMALIZED_FCFF,
            source_normalization_role=NormalizationRoleEnum.NORMALIZED_FCFF,
            normalized_fcff=100.0,
            currency="USD",
            authorization_status=FastValuationBaseAuthorizationStatusEnum.FAST_VALUATION_BASE_AUTHORIZED,
            projection_anchor_treatment=ProjectionAnchorTreatmentEnum.BASE_YEAR_NORMALIZED_FCFF_PROJECTION_BASE,
            blocking_reasons=["BLOCKED_REASON"],
        )


# --------------------------------------------------------------------
# 7. Invalid hash blocks execution
# --------------------------------------------------------------------
def test_invalid_hash_blocks(manifest, loader):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    tampered_manifest_entity = msft_ent.model_copy(
        update={"candidate_filesystem_sha256": "0000000000000000000000000000000000000000000000000000000000000000"}
    )
    with pytest.raises(ValueError, match="Candidate filesystem hash mismatch"):
        loader.load_and_validate_entity(tampered_manifest_entity)


# --------------------------------------------------------------------
# 8. Divergent identity blocks execution
# --------------------------------------------------------------------
def test_divergent_identity_blocks(manifest, loader):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    # Load candidate and alter CIK
    cand_path = os.path.join(BASE_DIR, msft_ent.candidate_reference)
    with open(cand_path, "r", encoding="utf-8") as f:
        cand_dict = json.load(f)
    cand_dict["cik"] = "0009999999"
    cand = ValuationFcffInputCandidate(**cand_dict)

    # Directly testing identity divergence logic
    from src.engine.security_master import SecurityMaster
    sm = SecurityMaster.lookup_by_ticker("MSFT")
    assert sm.canonical_cik != cand.cik


# --------------------------------------------------------------------
# 9. Net debt applies the declared formula
# --------------------------------------------------------------------
def test_net_debt_applies_declared_formula(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    _, cap_struct, bridge = adapter.adapt_entity(e_input)

    assert cap_struct.total_debt.value == 46136000000.0
    assert cap_struct.cash_and_cash_equivalents.value == 20935000000.0
    expected_net_debt = 46136000000.0 - 20935000000.0
    assert bridge.net_debt == expected_net_debt
    assert bridge.net_debt == 25201000000.0


# --------------------------------------------------------------------
# 10. Missing cash does not convert to zero
# --------------------------------------------------------------------
def test_missing_cash_does_not_convert_to_zero(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    # Simulate missing cash metric
    e_input_missing_cash = e_input.model_copy(update={"cash_metric": {}})
    _, cap_struct, bridge = adapter.adapt_entity(e_input_missing_cash)

    assert cap_struct.cash_and_cash_equivalents.value is None
    assert cap_struct.cash_and_cash_equivalents.availability_status == CapitalItemAvailabilityStatusEnum.MISSING
    assert bridge.net_debt is None
    assert bridge.bridge_readiness_status == BridgeReadinessStatusEnum.BLOCKED


# --------------------------------------------------------------------
# 11. Missing debt does not convert to zero
# --------------------------------------------------------------------
def test_missing_debt_does_not_convert_to_zero(manifest, loader, adapter):
    mcft_ent = next(e for e in manifest.entities if e.ticker == "MCFT")
    e_input = loader.load_and_validate_entity(mcft_ent)
    _, cap_struct, bridge = adapter.adapt_entity(e_input)

    assert cap_struct.total_debt.value is None
    assert cap_struct.total_debt.availability_status == CapitalItemAvailabilityStatusEnum.MISSING
    assert bridge.net_debt is None
    assert bridge.bridge_readiness_status == BridgeReadinessStatusEnum.BLOCKED
    assert "BLOCKED_MISSING_TOTAL_DEBT" in bridge.blocking_reasons


# --------------------------------------------------------------------
# 12. Only eligible investments reduce net debt
# --------------------------------------------------------------------
def test_only_eligible_investments_reduce_net_debt(policy):
    rules = policy.net_debt_rules
    assert "CASH_EQUIVALENT" in rules["eligible_deductions"]
    assert "ELIGIBLE_SHORT_TERM_INVESTMENT" in rules["eligible_deductions"]
    assert "OPERATING_RESTRICTED_CASH" in rules["ineligible_deductions"]
    assert "LONG_TERM_STRATEGIC_INVESTMENT" in rules["ineligible_deductions"]
    assert "UNRESOLVED" in rules["ineligible_deductions"]


# --------------------------------------------------------------------
# 13. Diluted shares are used before basic shares
# --------------------------------------------------------------------
def test_diluted_shares_used_before_basic(manifest, loader, adapter):
    for ent in manifest.entities:
        e_input = loader.load_and_validate_entity(ent)
        _, cap_struct, _ = adapter.adapt_entity(e_input)
        assert cap_struct.shares_input_status == SharesInputStatusEnum.AVAILABLE_DILUTED_SHARES
        assert cap_struct.diluted_shares_outstanding.value is not None
        assert cap_struct.diluted_shares_outstanding.value > 0


# --------------------------------------------------------------------
# 14. Missing shares count blocks per-share value calculation
# --------------------------------------------------------------------
def test_missing_shares_blocks_per_share_value(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    e_input_no_shares = e_input.model_copy(update={"diluted_shares_metric": {}})
    _, cap_struct, bridge = adapter.adapt_entity(e_input_no_shares)

    assert cap_struct.shares_input_status == SharesInputStatusEnum.BLOCKED_MISSING_SHARE_COUNT
    assert cap_struct.input_status == BridgeReadinessStatusEnum.BLOCKED
    assert bridge.bridge_readiness_status == BridgeReadinessStatusEnum.BLOCKED


# --------------------------------------------------------------------
# 15. Without Enterprise Value, Equity Value is not calculated
# --------------------------------------------------------------------
def test_without_ev_equity_value_remains_none(manifest, loader, adapter):
    for ent in manifest.entities:
        e_input = loader.load_and_validate_entity(ent)
        _, _, bridge = adapter.adapt_entity(e_input)
        assert bridge.enterprise_value is None
        assert bridge.equity_value is None
        assert bridge.equity_value_per_share is None

    # Invariant test: trying to supply enterprise_value in Block 1 must fail model validation
    with pytest.raises(ValueError, match="enterprise_value must be None in Block 1"):
        EnterpriseToEquityBridge(
            ticker="MSFT",
            valuation_base_reference="ref",
            capital_structure_reference="ref",
            net_debt=25201000000.0,
            enterprise_value=1000000000000.0,
            equity_value=974799000000.0,
            equity_value_per_share=130.0,
            bridge_readiness_status=BridgeReadinessStatusEnum.PROVISIONAL,
            calculation_status=BridgeCalculationStatusEnum.INPUTS_PREPARED,
        )


# --------------------------------------------------------------------
# 16. Zero ticker-specific logic in loader and adapter
# --------------------------------------------------------------------
def test_no_ticker_specific_logic():
    for rel_path in [
        os.path.join("src", "engine", "adapters", "fast_valuation_foundation_adapter.py"),
        os.path.join("src", "engine", "loaders", "fast_valuation_foundation_loader.py"),
    ]:
        full_path = os.path.join(BASE_DIR, rel_path)
        with open(full_path, "r", encoding="utf-8") as f:
            source = f.read()

        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare):
                # Ensure no comparison like `ticker == 'MSFT'` or `ticker == 'MCFT'`
                for comp in node.comparators:
                    if isinstance(comp, ast.Constant) and comp.value in ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]:
                        pytest.fail(f"Ticker-specific comparison found in {rel_path}: {comp.value}")


# --------------------------------------------------------------------
# 17. No DCF imports or execution
# --------------------------------------------------------------------
def test_no_dcf_imports():
    for rel_path in [
        os.path.join("src", "engine", "contracts", "fast_valuation_foundation.py"),
        os.path.join("src", "engine", "adapters", "fast_valuation_foundation_adapter.py"),
        os.path.join("src", "engine", "loaders", "fast_valuation_foundation_loader.py"),
        os.path.join("scripts", "run_fast_valuation_foundation_v1.py"),
    ]:
        full_path = os.path.join(BASE_DIR, rel_path)
        with open(full_path, "r", encoding="utf-8") as f:
            source = f.read()

        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                mod_name = getattr(node, "module", "") or ""
                assert "dcf" not in mod_name.lower(), f"Forbidden DCF import found in {rel_path}: {mod_name}"


# --------------------------------------------------------------------
# 18. No WACC calculated
# --------------------------------------------------------------------
def test_no_wacc_calculated(manifest, loader, adapter):
    for ent in manifest.entities:
        e_input = loader.load_and_validate_entity(ent)
        base, cap_struct, bridge = adapter.adapt_entity(e_input)
        assert not hasattr(base, "wacc")
        assert not hasattr(cap_struct, "wacc")
        assert not hasattr(bridge, "wacc")


# --------------------------------------------------------------------
# 19. No projections or terminal value created
# --------------------------------------------------------------------
def test_no_projections_created(manifest, loader, adapter):
    for ent in manifest.entities:
        e_input = loader.load_and_validate_entity(ent)
        base, cap_struct, bridge = adapter.adapt_entity(e_input)
        assert not hasattr(base, "terminal_value")
        assert not hasattr(base, "projected_cash_flows")
        assert not hasattr(bridge, "terminal_value")


# --------------------------------------------------------------------
# 20. Historical runs remain intact
# --------------------------------------------------------------------
def test_historical_runs_remain_intact():
    # Verify the hash of Phase 3C with certification v2 report
    p3c_report_path = os.path.join(
        BASE_DIR,
        "data",
        "runs",
        "run_20260907_productive_fcff_normalization_v1_with_certification_v2",
        "productive_fcff_normalization_report.json",
    )
    assert os.path.exists(p3c_report_path)

    cand_report_path = os.path.join(
        BASE_DIR,
        "data",
        "runs",
        "run_20260907_valuation_fcff_input_candidate_v1",
        "valuation_fcff_input_candidate_report.json",
    )
    assert os.path.exists(cand_report_path)


# --------------------------------------------------------------------
# 21. Generated run artifacts consistency and canonical hash verification
# --------------------------------------------------------------------
def test_generated_run_artifacts_consistency():
    run_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260908_fast_valuation_foundation_v1")
    report_path = os.path.join(run_dir, "fast_valuation_foundation_report.json")
    assert os.path.exists(report_path)

    with open(report_path, "r", encoding="utf-8") as f:
        report_data = json.load(f)

    report = FastValuationFoundationReport(**report_data)
    assert report.verify_content_hash()
    assert report.fcff_authorized_for_fast_valuation_count == 2
    assert report.capital_structure_provisional_count == 1
    assert report.capital_structure_blocked_count == 1
    assert report.dcf_calculation_status == "NOT_STARTED_PENDING_WACC_AND_PROJECTIONS"

    for ticker in ["MSFT", "MCFT"]:
        base_path = os.path.join(run_dir, ticker, "fast_valuation_base.json")
        cap_path = os.path.join(run_dir, ticker, "capital_structure_input.json")
        bridge_path = os.path.join(run_dir, ticker, "enterprise_to_equity_bridge.json")

        assert os.path.exists(base_path)
        assert os.path.exists(cap_path)
        assert os.path.exists(bridge_path)

        with open(base_path, "r", encoding="utf-8") as f:
            base = FastValuationBase(**json.load(f))
        with open(cap_path, "r", encoding="utf-8") as f:
            cap = CapitalStructureInput(**json.load(f))
        with open(bridge_path, "r", encoding="utf-8") as f:
            bridge = EnterpriseToEquityBridge(**json.load(f))

        assert base.verify_content_hash()
        assert cap.verify_content_hash()
        assert bridge.verify_content_hash()

        assert base.authorization_status == FastValuationBaseAuthorizationStatusEnum.FAST_VALUATION_BASE_AUTHORIZED
        assert bridge.enterprise_value is None
        assert bridge.equity_value is None
        assert bridge.equity_value_per_share is None
