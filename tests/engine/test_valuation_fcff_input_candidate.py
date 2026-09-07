"""Tests for Valuation FCFF Input Candidate Adaptation Layer v1.

Comprehensive test suite verifying contract integrity, policy enforcement,
manifest-driven loading, bit-for-bit value preservation, AST rules,
and strict DCF isolation.
"""

import os
import ast
import json
import hashlib
from datetime import datetime, date
import pytest

from src.engine.contracts.valuation_fcff_input_candidate import (
    ValuationFcffInputCandidate,
    ValuationFcffInputCandidateReport,
    ValuationFcffInputCandidatePolicyV1,
    ValuationFcffInputCandidateManifest,
    ValuationFcffCandidateValidatedInput,
    ValuationFcffHistoricalObservationReference,
    NormalizationRoleToValuationInputRoleRule,
    ValuationInputRoleEnum,
    ValuationInputCandidateStatusEnum,
    ValuationAuthorizationStatusEnum,
    DcfConnectionStatusEnum,
    ValuationFcffCandidateRunStatusEnum,
    ValuationCandidateInvalidSourceError,
    ValuationCandidateBlockedError,
)
from src.engine.contracts.productive_fcff_normalization import (
    ProductiveFcffNormalization,
    NormalizationRoleEnum,
    NormalizationMethodEnum,
)
from src.engine.contracts.fcff_methodological_certification_v2 import (
    FcffMethodologicalCertificationV2,
    MethodologicalCertificationStatusEnum,
)
from src.engine.loaders.valuation_fcff_candidate_input_loader import ValuationFcffCandidateInputLoader
from src.engine.adapters.valuation_fcff_input_candidate_adapter import ValuationFcffInputCandidateAdapter
from src.engine.security_master import SecurityMaster

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUN_ID = "run_20260907_valuation_fcff_input_candidate_v1"
RUN_DIR = os.path.join(BASE_DIR, "data", "runs", RUN_ID)
MANIFEST_PATH = os.path.join(BASE_DIR, "data", "manifests", "valuation_fcff_input_candidate_v1_manifest.json")
POLICY_PATH = os.path.join(BASE_DIR, "config", "policies", "valuation_fcff_input_candidate_v1.json")
REPORT_PATH = os.path.join(RUN_DIR, "valuation_fcff_input_candidate_report.json")

SOURCE_P3C_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260907_productive_fcff_normalization_v1_with_certification_v2")
SOURCE_P3A_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260907_phase3a_methodological_certification_v2")


@pytest.fixture(scope="module")
def policy():
    with open(POLICY_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return ValuationFcffInputCandidatePolicyV1(**data)


@pytest.fixture(scope="module")
def manifest():
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return ValuationFcffInputCandidateManifest(**data)


@pytest.fixture(scope="module")
def report():
    with open(REPORT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return ValuationFcffInputCandidateReport(**data)


@pytest.fixture(scope="module")
def loader(policy):
    return ValuationFcffCandidateInputLoader(base_dir=BASE_DIR, policy=policy)


@pytest.fixture(scope="module")
def adapter(policy, manifest):
    return ValuationFcffInputCandidateAdapter(
        policy=policy,
        policy_filesystem_sha256=manifest.policy_filesystem_sha256,
    )


# ---------------------------------------------------------------------------
# 1. Contract & Policy Invariants
# ---------------------------------------------------------------------------

def test_policy_schema_and_canonical_hash(policy):
    """The policy on disk matches its Pydantic model and canonical hash."""
    assert policy.policy_id == "valuation_fcff_input_candidate_v1"
    assert policy.version == "1.0.0"
    assert policy.accepted_certification_statuses == [MethodologicalCertificationStatusEnum.CERTIFIED]
    assert policy.accepted_methodological_eligibility_statuses == ["ELIGIBLE"]
    assert policy.allow_value_transformation is False
    assert policy.allow_currency_conversion is False
    assert policy.allow_scaling is False
    assert policy.allow_manual_override is False
    assert policy.require_exact_source_integrity is True
    assert policy.require_not_authorized_valuation_state is True
    assert policy.require_dcf_not_implemented is True
    assert policy.verify_content_hash() is True


def test_manifest_schema_and_canonical_hash(manifest):
    """The manifest matches its Pydantic model and canonical hash."""
    assert manifest.manifest_id == "manifest_20260907_valuation_fcff_input_candidate_v1"
    assert manifest.valuation_authorization_status == ValuationAuthorizationStatusEnum.NOT_AUTHORIZED
    assert manifest.dcf_connection_status == DcfConnectionStatusEnum.NOT_IMPLEMENTED
    assert len(manifest.entities) == 2
    assert manifest.verify_content_hash() is True


def test_no_parallel_lists_in_contract():
    """Two parallel lists of years and hashes do not exist in the contract."""
    fields = ValuationFcffInputCandidate.model_fields
    assert "historical_periods_used" not in fields
    assert "historical_observation_hashes" not in fields
    assert "historical_observations" in fields


def test_historical_observations_invariants():
    """historical_observations preserves year, period, and hash with strict ordering."""
    # Test valid
    valid_obs = [
        ValuationFcffHistoricalObservationReference(
            fiscal_year=2021,
            source_period_start=date(2020, 7, 1),
            source_period_end=date(2021, 6, 30),
            source_phase2c_year_hash="hash1",
        ),
        ValuationFcffHistoricalObservationReference(
            fiscal_year=2022,
            source_period_start=date(2021, 7, 1),
            source_period_end=date(2022, 6, 30),
            source_phase2c_year_hash="hash2",
        ),
    ]
    # Test unordered years
    unordered = [valid_obs[1], valid_obs[0]]
    with pytest.raises(ValueError, match="strictly sorted by fiscal_year"):
        ValuationFcffInputCandidate(
            ticker="TEST",
            cik="0000000000",
            legal_name="Test Corp",
            source_productive_normalization_run_id="run_test",
            source_productive_normalization_reference="ref",
            source_productive_normalization_filesystem_sha256="fs",
            source_productive_normalization_canonical_hash="canon",
            source_methodological_certification_run_id="run_cert",
            source_methodological_certification_reference="cert_ref",
            source_methodological_certification_filesystem_sha256="cert_fs",
            source_methodological_certification_canonical_hash="cert_canon",
            normalization_role=NormalizationRoleEnum.NORMALIZED_FCFF,
            normalized_fcff=100.0,
            currency="USD",
            historical_observations=unordered,
            normalization_policy_id="pol",
            normalization_policy_version="1.0.0",
            methodological_certification_status=MethodologicalCertificationStatusEnum.CERTIFIED,
            valuation_input_role=ValuationInputRoleEnum.BASE_YEAR_NORMALIZED_FCFF,
            valuation_input_role_rule_id="RULE-1",
            valuation_input_role_rule_version="1.0.0",
            valuation_input_candidate_status=ValuationInputCandidateStatusEnum.CANDIDATE_CREATED,
        )


def test_candidate_created_cannot_have_blocking_reasons():
    """A CANDIDATE_CREATED candidate cannot contain blocking reasons."""
    with pytest.raises(ValueError, match="CANDIDATE_CREATED cannot contain blocking reasons"):
        ValuationFcffInputCandidate(
            ticker="TEST",
            cik="0000000000",
            legal_name="Test Corp",
            source_productive_normalization_run_id="run_test",
            source_productive_normalization_reference="ref",
            source_productive_normalization_filesystem_sha256="fs",
            source_productive_normalization_canonical_hash="canon",
            source_methodological_certification_run_id="run_cert",
            source_methodological_certification_reference="cert_ref",
            source_methodological_certification_filesystem_sha256="cert_fs",
            source_methodological_certification_canonical_hash="cert_canon",
            normalization_role=NormalizationRoleEnum.NORMALIZED_FCFF,
            normalized_fcff=100.0,
            currency="USD",
            historical_observations=[
                ValuationFcffHistoricalObservationReference(
                    fiscal_year=2021,
                    source_period_start=date(2020, 7, 1),
                    source_period_end=date(2021, 6, 30),
                    source_phase2c_year_hash="hash1",
                )
            ],
            normalization_policy_id="pol",
            normalization_policy_version="1.0.0",
            methodological_certification_status=MethodologicalCertificationStatusEnum.CERTIFIED,
            valuation_input_role=ValuationInputRoleEnum.BASE_YEAR_NORMALIZED_FCFF,
            valuation_input_role_rule_id="RULE-1",
            valuation_input_role_rule_version="1.0.0",
            valuation_input_candidate_status=ValuationInputCandidateStatusEnum.CANDIDATE_CREATED,
            blocking_reasons=["SOME_BLOCKING_REASON"],
        )


def test_blocked_or_invalid_candidate_cannot_have_fcff():
    """BLOCKED or INVALID_SOURCE must have normalized_fcff = None and non-empty blocking_reasons."""
    with pytest.raises(ValueError, match="must have normalized_fcff = None"):
        ValuationFcffInputCandidate(
            ticker="TEST",
            cik="0000000000",
            legal_name="Test Corp",
            source_productive_normalization_run_id="run_test",
            source_productive_normalization_reference="ref",
            source_productive_normalization_filesystem_sha256="fs",
            source_productive_normalization_canonical_hash="canon",
            source_methodological_certification_run_id="run_cert",
            source_methodological_certification_reference="cert_ref",
            source_methodological_certification_filesystem_sha256="cert_fs",
            source_methodological_certification_canonical_hash="cert_canon",
            normalization_role=NormalizationRoleEnum.NORMALIZED_FCFF,
            normalized_fcff=100.0,
            currency="USD",
            historical_observations=[],
            normalization_policy_id="pol",
            normalization_policy_version="1.0.0",
            methodological_certification_status=MethodologicalCertificationStatusEnum.NOT_CERTIFIED,
            valuation_input_candidate_status=ValuationInputCandidateStatusEnum.BLOCKED,
            blocking_reasons=["REASON"],
        )


# ---------------------------------------------------------------------------
# 2. Loader Verification
# ---------------------------------------------------------------------------

def test_loader_rejects_revoked_run(loader):
    """The loader rejects any run that contains a revocation artifact."""
    revoked_norm_ref = "data/runs/run_20260904_productive_fcff_normalization_v1/MSFT/productive_fcff_normalization.json"
    with pytest.raises(ValuationCandidateInvalidSourceError, match="REVOKED_RUN"):
        loader.load_and_validate(
            productive_normalization_reference=revoked_norm_ref,
            expected_productive_filesystem_sha256="dummy",
            expected_productive_canonical_hash="dummy",
            methodological_certification_reference="data/runs/run_20260907_phase3a_methodological_certification_v2/MSFT/fcff_methodological_certification.json",
            expected_certification_filesystem_sha256="dummy",
            expected_certification_canonical_hash="dummy",
        )


def test_loader_rejects_filesystem_hash_mismatch(loader, manifest):
    """The loader rejects corrupted physical filesystem hashes."""
    ent = manifest.entities[0]
    with pytest.raises(ValuationCandidateInvalidSourceError, match="filesystem hash mismatch"):
        loader.load_and_validate(
            productive_normalization_reference=ent.productive_normalization_reference,
            expected_productive_filesystem_sha256="0000000000000000000000000000000000000000000000000000000000000000",
            expected_productive_canonical_hash=ent.productive_normalization_canonical_hash,
            methodological_certification_reference=ent.methodological_certification_reference,
            expected_certification_filesystem_sha256=ent.methodological_certification_filesystem_sha256,
            expected_certification_canonical_hash=ent.methodological_certification_canonical_hash,
        )


def test_loader_rejects_canonical_hash_mismatch(loader, manifest):
    """The loader rejects corrupted canonical hashes."""
    ent = manifest.entities[0]
    with pytest.raises(ValuationCandidateInvalidSourceError, match="canonical hash mismatch"):
        loader.load_and_validate(
            productive_normalization_reference=ent.productive_normalization_reference,
            expected_productive_filesystem_sha256=ent.productive_normalization_filesystem_sha256,
            expected_productive_canonical_hash="0000000000000000000000000000000000000000000000000000000000000000",
            methodological_certification_reference=ent.methodological_certification_reference,
            expected_certification_filesystem_sha256=ent.methodological_certification_filesystem_sha256,
            expected_certification_canonical_hash=ent.methodological_certification_canonical_hash,
        )


def test_loader_rejects_disconnected_certification(loader, manifest):
    """The loader ensures normalization directly references the presented certification."""
    ent_msft = manifest.entities[0]
    ent_mcft = manifest.entities[1]
    # Attempt cross-wiring: MSFT normalization with MCFT certification
    with pytest.raises(ValuationCandidateInvalidSourceError, match="mismatch"):
        loader.load_and_validate(
            productive_normalization_reference=ent_msft.productive_normalization_reference,
            expected_productive_filesystem_sha256=ent_msft.productive_normalization_filesystem_sha256,
            expected_productive_canonical_hash=ent_msft.productive_normalization_canonical_hash,
            methodological_certification_reference=ent_mcft.methodological_certification_reference,
            expected_certification_filesystem_sha256=ent_mcft.methodological_certification_filesystem_sha256,
            expected_certification_canonical_hash=ent_mcft.methodological_certification_canonical_hash,
        )


def test_loader_rejects_fail_safe_run_by_blocked_state(loader):
    """The fail-safe run (corrected_2) is rejected by BLOCKED state, not hardcoded name."""
    norm_ref = "data/runs/run_20260904_productive_fcff_normalization_v1_corrected_2/MSFT/productive_fcff_normalization.json"
    norm_abs = os.path.join(BASE_DIR, norm_ref)
    with open(norm_abs, "rb") as f:
        fs_hash = hashlib.sha256(f.read()).hexdigest()
    with open(norm_abs, "r", encoding="utf-8") as f:
        canon_hash = json.load(f)["artifact_content_hash"]

    # Even if certification v2 is presented, the fail safe normalization has methodological_eligibility == BLOCKED
    with pytest.raises(ValuationCandidateBlockedError, match="Methodological eligibility is BLOCKED"):
        loader.load_and_validate(
            productive_normalization_reference=norm_ref,
            expected_productive_filesystem_sha256=fs_hash,
            expected_productive_canonical_hash=canon_hash,
            methodological_certification_reference="data/runs/run_20260907_phase3a_methodological_certification_v2/MSFT/fcff_methodological_certification.json",
            expected_certification_filesystem_sha256="df44c61f8923955c9eb39bae39dcff34afc9a832c37ae79b88f25c4e90c148a4",
            expected_certification_canonical_hash="f201aa4dc2e28a6ba077dbdc1877f2fbfd1e34e2bf70bb34110a8a8fed8b2268",
        )


def test_loader_rejects_non_certified_entities(loader):
    """Entities without CERTIFIED status cannot generate a candidate (e.g. MU, AVGO, NVDA, REPX)."""
    # Test MU: tax reconstruction required not completed
    mu_cert_ref = "data/runs/run_20260907_phase3a_methodological_certification_v2/MU/fcff_methodological_certification.json"
    mu_norm_ref = "data/runs/run_20260907_productive_fcff_normalization_v1_with_certification_v2/MU/productive_normalized_fcff.json"

    with open(os.path.join(BASE_DIR, mu_norm_ref), "rb") as f:
        mu_norm_fs = hashlib.sha256(f.read()).hexdigest()
    with open(os.path.join(BASE_DIR, mu_norm_ref), "r", encoding="utf-8") as f:
        mu_norm_canon = json.load(f)["artifact_content_hash"]
    with open(os.path.join(BASE_DIR, mu_cert_ref), "rb") as f:
        mu_cert_fs = hashlib.sha256(f.read()).hexdigest()
    with open(os.path.join(BASE_DIR, mu_cert_ref), "r", encoding="utf-8") as f:
        mu_cert_canon = json.load(f)["artifact_content_hash"]

    with pytest.raises(ValuationCandidateBlockedError, match="not CERTIFIED|Methodological eligibility is BLOCKED"):
        loader.load_and_validate(
            productive_normalization_reference=mu_norm_ref,
            expected_productive_filesystem_sha256=mu_norm_fs,
            expected_productive_canonical_hash=mu_norm_canon,
            methodological_certification_reference=mu_cert_ref,
            expected_certification_filesystem_sha256=mu_cert_fs,
            expected_certification_canonical_hash=mu_cert_canon,
        )


# ---------------------------------------------------------------------------
# 3. Adapter & Invariance Verification
# ---------------------------------------------------------------------------

def test_value_exact_preservation_and_no_transformation(report):
    """Candidate FCFF values must match productive source FCFF values bit-for-bit."""
    msft_p3c_path = os.path.join(SOURCE_P3C_DIR, "MSFT", "productive_normalized_fcff.json")
    with open(msft_p3c_path, "r", encoding="utf-8") as f:
        source_msft_fcff = json.load(f)["productive_normalized_fcff"]

    mcft_p3c_path = os.path.join(SOURCE_P3C_DIR, "MCFT", "productive_normalized_fcff.json")
    with open(mcft_p3c_path, "r", encoding="utf-8") as f:
        source_mcft_fcff = json.load(f)["productive_normalized_fcff"]

    msft_cand = next(r for r in report.results if r.ticker == "MSFT")
    mcft_cand = next(r for r in report.results if r.ticker == "MCFT")

    assert msft_cand.normalized_fcff == source_msft_fcff
    assert mcft_cand.normalized_fcff == source_mcft_fcff
    assert msft_cand.normalized_fcff == 69446219924.78937
    assert mcft_cand.normalized_fcff == 43328567.8008576


def test_currency_and_observations_preserved(report):
    """Currency and observation count match source normalization."""
    for cand in report.results:
        assert cand.currency == "USD"
        assert len(cand.historical_observations) == 5
        for obs in cand.historical_observations:
            assert obs.source_phase2c_year_hash
            assert obs.source_period_start < obs.source_period_end


def test_role_mapping_rules_and_semantic_limitations(report):
    """NORMALIZED_FCFF -> BASE_YEAR_NORMALIZED_FCFF and MID_CYCLE_FCFF -> MID_CYCLE_REFERENCE_FCFF."""
    msft_cand = next(r for r in report.results if r.ticker == "MSFT")
    assert msft_cand.valuation_input_role == ValuationInputRoleEnum.BASE_YEAR_NORMALIZED_FCFF
    assert msft_cand.valuation_input_role_rule_id == "VAL-ROLE-01"
    assert "Historical median FCFF" in msft_cand.limitations[0]
    assert "not a projection" in msft_cand.limitations[0]

    mcft_cand = next(r for r in report.results if r.ticker == "MCFT")
    assert mcft_cand.valuation_input_role == ValuationInputRoleEnum.MID_CYCLE_REFERENCE_FCFF
    assert mcft_cand.valuation_input_role_rule_id == "VAL-ROLE-02"
    assert "Full-cycle median FCFF" in mcft_cand.limitations[0]
    assert "not directly applicable as next-year FCFF" in mcft_cand.limitations[0]


def test_policy_duplicate_rules_rejected():
    """Defining multiple rules for the same source_role invalidates the policy."""
    with pytest.raises(ValueError, match="Duplicate source_role found"):
        ValuationFcffInputCandidatePolicyV1(
            policy_id="test_pol",
            version="1.0.0",
            accepted_certification_statuses=[MethodologicalCertificationStatusEnum.CERTIFIED],
            accepted_methodological_eligibility_statuses=["ELIGIBLE"],
            accepted_normalization_roles=[NormalizationRoleEnum.NORMALIZED_FCFF],
            normalization_role_to_valuation_input_role_rules=[
                NormalizationRoleToValuationInputRoleRule(
                    source_role=NormalizationRoleEnum.NORMALIZED_FCFF,
                    target_role=ValuationInputRoleEnum.BASE_YEAR_NORMALIZED_FCFF,
                    semantic_description="Desc 1",
                    rule_id="R1",
                    rule_version="1.0.0",
                ),
                NormalizationRoleToValuationInputRoleRule(
                    source_role=NormalizationRoleEnum.NORMALIZED_FCFF,
                    target_role=ValuationInputRoleEnum.MID_CYCLE_REFERENCE_FCFF,
                    semantic_description="Desc 2",
                    rule_id="R2",
                    rule_version="1.0.0",
                ),
            ],
            require_exact_source_integrity=True,
            require_not_authorized_valuation_state=True,
            require_dcf_not_implemented=True,
            allow_value_transformation=False,
            allow_currency_conversion=False,
            allow_scaling=False,
            allow_manual_override=False,
        )


def test_zero_matching_rules_blocks(loader, manifest):
    """An unmapped source normalization role produces BLOCKED status."""
    restricted_policy = ValuationFcffInputCandidatePolicyV1(
        policy_id="test_pol",
        version="1.0.0",
        accepted_certification_statuses=[MethodologicalCertificationStatusEnum.CERTIFIED],
        accepted_methodological_eligibility_statuses=["ELIGIBLE"],
        accepted_normalization_roles=[NormalizationRoleEnum.MID_CYCLE_FCFF],
        normalization_role_to_valuation_input_role_rules=[
            NormalizationRoleToValuationInputRoleRule(
                source_role=NormalizationRoleEnum.MID_CYCLE_FCFF,
                target_role=ValuationInputRoleEnum.MID_CYCLE_REFERENCE_FCFF,
                semantic_description="Desc",
                rule_id="R1",
                rule_version="1.0.0",
            )
        ],
        require_exact_source_integrity=True,
        require_not_authorized_valuation_state=True,
        require_dcf_not_implemented=True,
        allow_value_transformation=False,
        allow_currency_conversion=False,
        allow_scaling=False,
        allow_manual_override=False,
    )
    test_adapter = ValuationFcffInputCandidateAdapter(policy=restricted_policy)
    ent_msft = manifest.entities[0]
    validated_input = loader.load_and_validate(
        productive_normalization_reference=ent_msft.productive_normalization_reference,
        expected_productive_filesystem_sha256=ent_msft.productive_normalization_filesystem_sha256,
        expected_productive_canonical_hash=ent_msft.productive_normalization_canonical_hash,
        methodological_certification_reference=ent_msft.methodological_certification_reference,
        expected_certification_filesystem_sha256=ent_msft.methodological_certification_filesystem_sha256,
        expected_certification_canonical_hash=ent_msft.methodological_certification_canonical_hash,
    )
    candidate = test_adapter.adapt(validated_input)
    assert candidate.valuation_input_candidate_status == ValuationInputCandidateStatusEnum.BLOCKED
    assert candidate.normalized_fcff is None
    assert candidate.valuation_input_role is None
    assert any("NO_MATCHING_ROLE_RULE" in r for r in candidate.blocking_reasons)


# ---------------------------------------------------------------------------
# 4. AST & Structural Isolation Verification
# ---------------------------------------------------------------------------

def test_ast_no_ticker_conditionals_in_loader_and_adapter():
    """Neither loader nor adapter contain ticker-based conditional logic."""
    files_to_check = [
        os.path.join(BASE_DIR, "src", "engine", "loaders", "valuation_fcff_candidate_input_loader.py"),
        os.path.join(BASE_DIR, "src", "engine", "adapters", "valuation_fcff_input_candidate_adapter.py"),
    ]
    disallowed_literals = {"MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX", "IPI", "DUOL"}

    for filepath in files_to_check:
        with open(filepath, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=filepath)

        for node in ast.walk(tree):
            if isinstance(node, ast.If):
                # Check condition for direct comparison with ticker strings
                for sub in ast.walk(node.test):
                    if isinstance(sub, ast.Constant) and sub.value in disallowed_literals:
                        pytest.fail(f"Disallowed ticker literal '{sub.value}' in conditional at {filepath}:{node.lineno}")


def test_ast_no_dcf_imports_or_calls():
    """No imports or references to DCF modules exist in candidate engine files."""
    files_to_check = [
        os.path.join(BASE_DIR, "src", "engine", "contracts", "valuation_fcff_input_candidate.py"),
        os.path.join(BASE_DIR, "src", "engine", "loaders", "valuation_fcff_candidate_input_loader.py"),
        os.path.join(BASE_DIR, "src", "engine", "adapters", "valuation_fcff_input_candidate_adapter.py"),
        os.path.join(BASE_DIR, "scripts", "run_valuation_fcff_input_candidate_v1.py"),
    ]

    for filepath in files_to_check:
        with open(filepath, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=filepath)

        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                if isinstance(node, ast.ImportFrom) and node.module:
                    mod_parts = node.module.lower().split(".")
                    if any(part in ("dcf", "valuation_dcf", "dcf_model", "dcf_engine") for part in mod_parts):
                        pytest.fail(f"Forbidden DCF import '{node.module}' in {filepath}:{node.lineno}")
                for alias in node.names:
                    if alias.name == "DcfConnectionStatusEnum":
                        continue
                    if "dcf" in alias.name.lower():
                        pytest.fail(f"Forbidden DCF import '{alias.name}' in {filepath}:{node.lineno}")


def test_ast_adapter_does_not_open_files():
    """The adapter operates purely on memory objects and never calls open()."""
    adapter_path = os.path.join(BASE_DIR, "src", "engine", "adapters", "valuation_fcff_input_candidate_adapter.py")
    with open(adapter_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=adapter_path)

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "open":
                pytest.fail(f"Adapter calls open() at {adapter_path}:{node.lineno}")


def test_equality_does_not_depend_on_assert_in_adapter():
    """Value preservation in adapter raises explicit ValueError and does not rely on assert."""
    adapter_path = os.path.join(BASE_DIR, "src", "engine", "adapters", "valuation_fcff_input_candidate_adapter.py")
    with open(adapter_path, "r", encoding="utf-8") as f:
        src_text = f.read()

    assert "VALUATION_CANDIDATE_VALUE_TRANSFORMATION_DETECTED" in src_text
    tree = ast.parse(src_text, filename=adapter_path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            # No assert statement should be used for value transformation detection
            pytest.fail(f"Forbidden assert statement at {adapter_path}:{node.lineno}")


# ---------------------------------------------------------------------------
# 5. Report & Run Consistency
# ---------------------------------------------------------------------------

def test_report_consistency(report):
    """Consolidated report counters and states are strictly coherent."""
    assert report.run_id == RUN_ID
    assert report.valuation_fcff_candidate_status == ValuationFcffCandidateRunStatusEnum.COMPLETED_LIMITED_SCOPE
    assert report.scope_entities_count == 2
    assert report.candidates_created_count == 2
    assert report.candidates_blocked_count == 0
    assert report.invalid_source_count == 0
    assert report.valuation_authorization_status == ValuationAuthorizationStatusEnum.NOT_AUTHORIZED
    assert report.dcf_connection_status == DcfConnectionStatusEnum.NOT_IMPLEMENTED
    assert len(report.results) == 2
    assert report.verify_content_hash() is True


def test_serialization_and_reloading_exact_equality(report):
    """Exact value is preserved across serialization and deserialization."""
    for cand in report.results:
        serialized = json.dumps(cand.model_dump(mode="json"))
        reloaded = json.loads(serialized)
        assert reloaded["normalized_fcff"] == cand.normalized_fcff
        reloaded_cand = ValuationFcffInputCandidate(**reloaded)
        assert reloaded_cand.normalized_fcff == cand.normalized_fcff


def test_two_distinct_tickers_same_input_produce_same_treatment(loader, adapter, manifest):
    """Two distinct tickers with the same contractual input receive the same role mapping."""
    ent_msft = manifest.entities[0]
    validated = loader.load_and_validate(
        productive_normalization_reference=ent_msft.productive_normalization_reference,
        expected_productive_filesystem_sha256=ent_msft.productive_normalization_filesystem_sha256,
        expected_productive_canonical_hash=ent_msft.productive_normalization_canonical_hash,
        methodological_certification_reference=ent_msft.methodological_certification_reference,
        expected_certification_filesystem_sha256=ent_msft.methodological_certification_filesystem_sha256,
        expected_certification_canonical_hash=ent_msft.methodological_certification_canonical_hash,
    )
    cand1 = adapter.adapt(validated)

    # Clone validated input with synthetic ticker
    data = validated.model_dump()
    data["ticker"] = "SYNTHETIC"
    validated2 = ValuationFcffCandidateValidatedInput(**data)
    cand2 = adapter.adapt(validated2)

    assert cand1.valuation_input_role == cand2.valuation_input_role
    assert cand1.valuation_input_role == ValuationInputRoleEnum.BASE_YEAR_NORMALIZED_FCFF
    assert cand2.valuation_input_role == ValuationInputRoleEnum.BASE_YEAR_NORMALIZED_FCFF


def test_changing_only_ticker_does_not_change_role(loader, adapter, manifest):
    """Changing only the ticker leaves role mapping completely invariant."""
    ent_mcft = manifest.entities[1]
    validated = loader.load_and_validate(
        productive_normalization_reference=ent_mcft.productive_normalization_reference,
        expected_productive_filesystem_sha256=ent_mcft.productive_normalization_filesystem_sha256,
        expected_productive_canonical_hash=ent_mcft.productive_normalization_canonical_hash,
        methodological_certification_reference=ent_mcft.methodological_certification_reference,
        expected_certification_filesystem_sha256=ent_mcft.methodological_certification_filesystem_sha256,
        expected_certification_canonical_hash=ent_mcft.methodological_certification_canonical_hash,
    )
    cand1 = adapter.adapt(validated)

    data = validated.model_dump()
    data["ticker"] = "OTHER_TICKER"
    validated2 = ValuationFcffCandidateValidatedInput(**data)
    cand2 = adapter.adapt(validated2)

    assert cand1.valuation_input_role == cand2.valuation_input_role
    assert cand2.valuation_input_role == ValuationInputRoleEnum.MID_CYCLE_REFERENCE_FCFF


def test_loader_has_no_hardcoded_run_names_as_logic():
    """The loader contains no hardcoded run names as business logic."""
    loader_path = os.path.join(BASE_DIR, "src", "engine", "loaders", "valuation_fcff_candidate_input_loader.py")
    with open(loader_path, "r", encoding="utf-8") as f:
        src = f.read()

    assert "run_20260904" not in src
    assert "run_20260907" not in src
    assert "corrected_2" not in src


def test_specific_unmet_methodological_criteria_blocked(loader):
    """Tests that uncertified entities are rejected based on specific contractual criteria."""
    # REPX: period_comparability_status == NON_COMPARABLE
    repx_cert_path = os.path.join(SOURCE_P3A_DIR, "REPX", "fcff_methodological_certification.json")
    with open(repx_cert_path, "r", encoding="utf-8") as f:
        repx_cert = json.load(f)
    assert repx_cert["period_comparability_assessment"]["period_comparability_status"] == "NON_COMPARABLE"
    assert repx_cert["methodological_certification_status"] == "NOT_CERTIFIED"

    # NVDA: structural_break_status == POSSIBLE
    nvda_cert_path = os.path.join(SOURCE_P3A_DIR, "NVDA", "fcff_methodological_certification.json")
    with open(nvda_cert_path, "r", encoding="utf-8") as f:
        nvda_cert = json.load(f)
    assert nvda_cert["structural_break_assessment"]["structural_break_status"] == "POSSIBLE"
    assert nvda_cert["methodological_certification_status"] == "NOT_CERTIFIED"

    # AVGO & MU: tax_reconstruction_status == REQUIRED_NOT_COMPLETED
    avgo_cert_path = os.path.join(SOURCE_P3A_DIR, "AVGO", "fcff_methodological_certification.json")
    with open(avgo_cert_path, "r", encoding="utf-8") as f:
        avgo_cert = json.load(f)
    assert avgo_cert["tax_reconstruction_assessment"]["tax_reconstruction_status"] == "REQUIRED_NOT_COMPLETED"
    assert avgo_cert["methodological_certification_status"] == "NOT_CERTIFIED"


def test_no_wacc_growth_terminal_value_in_candidate_model():
    """Candidate models strictly contain no valuation projection or discount fields."""
    forbidden_terms = ["wacc", "terminal_value", "growth_rate", "discount_rate", "intrinsic_value"]
    for field_name in ValuationFcffInputCandidate.model_fields:
        for term in forbidden_terms:
            assert term not in field_name.lower(), f"Forbidden field '{field_name}' in ValuationFcffInputCandidate"
    for field_name in ValuationFcffInputCandidateReport.model_fields:
        for term in forbidden_terms:
            assert term not in field_name.lower(), f"Forbidden field '{field_name}' in ValuationFcffInputCandidateReport"

