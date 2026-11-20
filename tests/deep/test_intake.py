# -*- coding: utf-8 -*-
"""DEEP-0 intake: limitations, grading, eligibility, authority, distress, multi-class, fail-closed (synthetic data)."""

from datetime import date, datetime, timezone

import pytest
from pydantic import ValidationError

from src.deep import examples as ex
from src.deep.errors import FailClosedError
from src.deep.identity import ClassReconciliation, EntityIdentity, Security
from src.deep.intake import (
    AuthorizationRef,
    ComponentGrade,
    DistressCoverage,
    EvidenceGrade,
    FastComponentRef,
    FlowStatus,
    IntakeOrigin,
    MarketRef,
    MetricBasis,
    MetricValue,
    PolicyAuthorityEvidence,
    Verdict,
    build_intake,
    evaluate_eligibility,
    grade_components,
    seal_intake,
    validate_intake,
)
from src.deep.registry import IntakeRegistry, LimitationEntry, LimitationStatus, load_registry
from tests.deep.helpers import redraft


@pytest.fixture(scope="module")
def registry():
    return load_registry()


@pytest.fixture(scope="module")
def pack():
    return ex.build_source_pack()


@pytest.fixture(scope="module")
def pkg(registry, pack):
    return ex.build_synthetic_intake(registry, pack)


def resolved(registry: IntakeRegistry, *ids: str) -> IntakeRegistry:
    entries = tuple(
        e.model_copy(update={"status": LimitationStatus.RESOLVED, "resolution_ref": "governance/synthetic_resolution.json"}) if e.limitation_id in ids else e
        for e in registry.limitations
    )
    return registry.model_copy(update={"limitations": entries})


# --- baseline ---------------------------------------------------------------------

def test_baseline_is_eligible_with_explicit_limitations_and_not_vertical_ready(pkg, registry):
    res = evaluate_eligibility(pkg, registry)
    assert res.verdict is Verdict.ELIGIBLE_WITH_LIMITATIONS
    assert "OPEN_LIMITATION:FAST-INC-01" in res.reasons and "OPEN_LIMITATION:FAST-INC-03" in res.reasons
    assert res.may_start_research is True
    assert res.vertical_ready is False


def test_inc01_and_inc03_are_carried_as_open_limitations_reserved_ones_are_informational(pkg):
    by_id = {l.limitation_id: l for l in pkg.limitations}
    assert by_id["FAST-INC-01"].status is LimitationStatus.OPEN and by_id["FAST-INC-01"].blocks_first_vertical
    assert by_id["FAST-INC-03"].status is LimitationStatus.OPEN and by_id["FAST-INC-03"].blocks_first_vertical
    assert by_id["FAST-INC-02"].status is LimitationStatus.RESERVED_FOR_ARGON and not by_id["FAST-INC-02"].blocks_first_vertical
    assert by_id["FAST-INC-04b"].status is LimitationStatus.RESERVED_FOR_ARGON and not by_id["FAST-INC-04b"].blocks_first_vertical


def test_eligibility_is_not_authorization(registry, pack):
    no_auth = ex.build_synthetic_intake(registry, pack, seal=False)
    no_auth = redraft(no_auth, lambda d: d.update(authorization=None), seal=False)
    res = evaluate_eligibility(no_auth, registry)
    assert res.verdict is Verdict.ELIGIBLE_WITH_LIMITATIONS and res.may_start_research is False
    assert "NO_HUMAN_AUTHORIZATION" in res.reasons


# --- mandatory limitations cannot be removed --------------------------------------------------

def test_removing_a_mandatory_limitation_is_blocking_and_unsealable(pkg, registry):
    tampered = redraft(pkg, lambda d: d.update(limitations=[l for l in d["limitations"] if l["limitation_id"] != "FAST-INC-01"]), seal=False)
    assert "I-MANDATORY-LIMITATION-MISSING" in validate_intake(tampered, registry).codes()
    assert evaluate_eligibility(tampered, registry).verdict is Verdict.NOT_ELIGIBLE
    with pytest.raises(FailClosedError) as exc:
        seal_intake(tampered, registry)
    assert "I-MANDATORY-LIMITATION-MISSING" in exc.value.codes


def test_relabelling_a_limitation_as_resolved_is_blocking(pkg, registry):
    def relabel(d):
        for l in d["limitations"]:
            if l["limitation_id"] == "FAST-INC-03":
                l["status"] = "RESOLVED"

    assert "I-LIMITATION-STATUS-MISMATCH" in validate_intake(redraft(pkg, relabel, seal=False), registry).codes()


def test_unknown_limitation_and_registry_hash_drift_are_blocking(pkg, registry):
    def add_unknown(d):
        d["limitations"].append({"limitation_id": "FAST-INC-99", "status": "OPEN", "blocks_first_vertical": False, "summary": "x", "contract_ref": "x"})

    assert "I-LIMITATION-UNKNOWN" in validate_intake(redraft(pkg, add_unknown, seal=False), registry).codes()
    other_registry = resolved(registry, "FAST-INC-01")
    assert "I-REGISTRY-HASH" in validate_intake(pkg, other_registry).codes()


def test_registry_resolution_flips_grades_and_vertical_readiness_without_code_changes(registry, pack):
    both = resolved(registry, "FAST-INC-01", "FAST-INC-03")
    built = ex.build_synthetic_intake(both, pack)
    grades = {g.component_id: g for g in built.component_grades}
    assert grades["accounting_and_disclosure_integrity"].grade is EvidenceGrade.EVIDENTIAL_AS_REPORTED
    assert not any(l.limitation_id in ("FAST-INC-01", "FAST-INC-03") and l.status is LimitationStatus.OPEN for l in built.limitations)
    assert evaluate_eligibility(built, both).vertical_ready is True
    only_one = resolved(registry, "FAST-INC-01")
    assert evaluate_eligibility(ex.build_synthetic_intake(only_one, pack), only_one).vertical_ready is False


def test_registry_rejects_resolved_without_reference_and_duplicates(registry):
    base = registry.limitations[0].model_dump()
    with pytest.raises(ValidationError):
        LimitationEntry.model_validate({**base, "status": "RESOLVED", "resolution_ref": None})
    with pytest.raises(ValidationError):
        LimitationEntry.model_validate({**base, "status": "OPEN", "resolution_ref": "x"})
    data = registry.model_dump(mode="json")
    data["limitations"].append(dict(data["limitations"][0]))
    with pytest.raises(ValidationError):
        IntakeRegistry.model_validate(data)
    assert registry.sha256 != resolved(registry, "FAST-INC-01").sha256


# --- component grading ------------------------------------------------------------------------

def test_component_grades(pkg, registry):
    g = {x.component_id: x for x in pkg.component_grades}
    assert g["accounting_and_disclosure_integrity"].grade is EvidenceGrade.NON_EVIDENTIAL
    assert g["accounting_and_disclosure_integrity"].reason == "FAST-INC-01"
    assert g["operating_roic_curve_c"].grade is EvidenceGrade.PROVISIONAL
    assert g["revenue_cagr"].grade is EvidenceGrade.EVIDENTIAL_AS_REPORTED
    assert g["operating_loss_frequency"].grade is EvidenceGrade.DIAGNOSTIC_ONLY
    assert g["customer_or_channel_concentration"].grade is EvidenceGrade.NOT_SCORED


def test_unknown_component_status_fails_closed_to_non_evidential(registry):
    layer = ex.build_fast_layer()
    extra = FastComponentRef(component_id="mystery_component", status="SOMETHING_NEW", component_score=50.0, overall_weight=0.01)
    layer = layer.model_copy(update={"components": layer.components + (extra,)})
    g = {x.component_id: x for x in grade_components(layer, registry)}
    assert g["mystery_component"].grade is EvidenceGrade.NON_EVIDENTIAL and g["mystery_component"].reason == "UNKNOWN_COMPONENT_STATUS"


def test_valid_status_without_score_is_not_scored(registry):
    layer = ex.build_fast_layer()
    comp = FastComponentRef(component_id="phantom", status="IMPLEMENTED_VALID", component_score=None, overall_weight=0.01)
    layer = layer.model_copy(update={"components": (comp,)})
    assert grade_components(layer, registry)[0].grade is EvidenceGrade.NOT_SCORED


def test_falsified_grades_are_blocking(pkg, registry):
    def upgrade(d):
        for g in d["component_grades"]:
            if g["component_id"] == "accounting_and_disclosure_integrity":
                g["grade"] = "EVIDENTIAL_AS_REPORTED"
                g["reason"] = None

    assert "I-GRADE-MISMATCH" in validate_intake(redraft(pkg, upgrade, seal=False), registry).codes()


# --- identity / structural fail-closed --------------------------------------------------------------

def test_fast_layer_for_another_issuer_cannot_be_constructed(registry):
    layer = ex.build_fast_layer().model_copy(update={"cik": "9999990009"})
    with pytest.raises(ValidationError):
        build_intake(artifact_id="synthetic-x-0001", generated_at=ex.GENERATED_AT, cutoffs=ex.CUTOFFS, identity=ex.build_identity(),
                     origin=IntakeOrigin.DIAGNOSTIC, registry=registry, synthetic=True, fast_layer=layer)


def test_fast_ticker_must_be_a_listed_security(registry):
    layer = ex.build_fast_layer().model_copy(update={"ticker": "ZZZZ"})
    with pytest.raises(ValidationError):
        build_intake(artifact_id="synthetic-x-0002", generated_at=ex.GENERATED_AT, cutoffs=ex.CUTOFFS, identity=ex.build_identity(),
                     origin=IntakeOrigin.DIAGNOSTIC, registry=registry, synthetic=True, fast_layer=layer)


def test_origin_and_fast_layer_must_agree(registry):
    with pytest.raises(ValidationError):
        build_intake(artifact_id="synthetic-x-0003", generated_at=ex.GENERATED_AT, cutoffs=ex.CUTOFFS, identity=ex.build_identity(),
                     origin=IntakeOrigin.NO_FAST_LAYER, registry=registry, synthetic=True, fast_layer=ex.build_fast_layer())
    with pytest.raises(ValidationError):
        build_intake(artifact_id="synthetic-x-0004", generated_at=ex.GENERATED_AT, cutoffs=ex.CUTOFFS, identity=ex.build_identity(),
                     origin=IntakeOrigin.DIAGNOSTIC, registry=registry, synthetic=True)


def test_synthetic_package_cannot_be_canonical(registry):
    with pytest.raises(ValidationError):
        build_intake(artifact_id="synthetic-x-0005", generated_at=ex.GENERATED_AT, cutoffs=ex.CUTOFFS, identity=ex.build_identity(),
                     origin=IntakeOrigin.CANONICAL, registry=registry, synthetic=True, fast_layer=ex.build_fast_layer())


def test_market_price_date_must_match_cutoffs(registry):
    bad = MarketRef(snapshot_sha256="b" * 64, provider="SYNTHETIC", price=10.0, price_date=date(2026, 8, 13))
    with pytest.raises(ValidationError):
        build_intake(artifact_id="synthetic-x-0006", generated_at=ex.GENERATED_AT, cutoffs=ex.CUTOFFS, identity=ex.build_identity(),
                     origin=IntakeOrigin.NO_FAST_LAYER, registry=registry, synthetic=True, market=bad)


def test_multiclass_without_reconciliation_is_not_eligible(registry):
    ident = EntityIdentity(cik="9999990005", legal_name="SYNTHETIC DUAL CLASS CORP",
                           securities=(Security(ticker="SYNA", share_class="A"), Security(ticker="SYNB", share_class="B")),
                           reference_ticker="SYNA", class_reconciliation=ClassReconciliation.UNRECONCILED)
    pk = build_intake(artifact_id="synthetic-mc-0001", generated_at=ex.GENERATED_AT, cutoffs=ex.CUTOFFS, identity=ident,
                      origin=IntakeOrigin.NO_FAST_LAYER, registry=registry, synthetic=True)
    res = evaluate_eligibility(pk, registry)
    assert res.verdict is Verdict.NOT_ELIGIBLE and "ID-MULTICLASS-UNRECONCILED" in res.reasons


def test_reconciled_multiclass_needs_issuer_level_market_cap(registry):
    ident = EntityIdentity(cik="9999990005", legal_name="SYNTHETIC DUAL CLASS CORP",
                           securities=(Security(ticker="SYNA", share_class="A"), Security(ticker="SYNB", share_class="B")),
                           reference_ticker="SYNA", class_reconciliation=ClassReconciliation.RECONCILED)
    incomplete = MarketRef(snapshot_sha256="b" * 64, provider="SYNTHETIC", price=10.0, price_date=ex.CUTOFFS.price_date)
    complete = MarketRef(snapshot_sha256="b" * 64, provider="SYNTHETIC", price=10.0, price_date=ex.CUTOFFS.price_date,
                         issuer_market_cap=5.0e9, classes_included=("A", "B"))
    kw = dict(artifact_id="synthetic-mc-0002", generated_at=ex.GENERATED_AT, cutoffs=ex.CUTOFFS, identity=ident,
              origin=IntakeOrigin.NO_FAST_LAYER, registry=registry, synthetic=True)
    assert "I-MARKET-MULTICLASS-INCOMPLETE" in validate_intake(build_intake(market=incomplete, **kw), registry).codes()
    assert validate_intake(build_intake(market=complete, **kw), registry).ok


# --- origin, cutoffs and policy authority ----------------------------------------------------------

def test_legacy_origin_is_compatibility_only(registry, pack):
    legacy = ex.build_synthetic_intake(registry, pack, seal=False)
    legacy = redraft(legacy, lambda d: d.update(origin="LEGACY_INTAKE_TEST"), seal=False)
    res = evaluate_eligibility(legacy, registry)
    assert res.verdict is Verdict.COMPATIBILITY_TEST_ONLY and res.may_start_research is False


def test_fast_cutoff_label_after_financial_cutoff(registry, pack):
    def later(d):
        d["fast_layer"]["reported_data_cutoff"] = "2026-07-15"

    base = ex.build_synthetic_intake(registry, pack, seal=False)
    diag = redraft(base, later, seal=False)
    assert "I-FAST-CUTOFF-AFTER-FINANCIAL" in validate_intake(diag, registry).codes()
    legacy = redraft(base, lambda d: (later(d), d.update(origin="LEGACY_INTAKE_TEST")), seal=False)
    rep = validate_intake(legacy, registry)
    assert rep.ok and "I-FAST-CUTOFF-LABEL" in [i.code for i in rep.warnings]


def test_fast_not_scored_or_gate_not_eligible_is_not_eligible(registry, pack):
    base = ex.build_synthetic_intake(registry, pack, seal=False)
    blocked = redraft(base, lambda d: d["fast_layer"].update(result_status="PROFILE_UNRESOLVED", final_gate_status="BLOCKED", score_primary=None), seal=False)
    res = evaluate_eligibility(blocked, registry)
    assert res.verdict is Verdict.NOT_ELIGIBLE
    assert "FAST_RESULT_NOT_SCORED:PROFILE_UNRESOLVED" in res.reasons and "FAST_GATE_NOT_ELIGIBLE:BLOCKED" in res.reasons


def test_route_label_is_recorded_but_never_decides(pkg, registry):
    assert pkg.fast_layer.informational_route == "RUN_DEEP"
    other = redraft(pkg, lambda d: d["fast_layer"].update(informational_route="MONITOR"), seal=False)
    assert evaluate_eligibility(other, registry).verdict is evaluate_eligibility(pkg, registry).verdict


def test_limited_coverage_tier_adds_a_limitation_reason(registry, pack):
    base = ex.build_synthetic_intake(registry, pack, seal=False)
    limited = redraft(base, lambda d: d["fast_layer"].update(coverage_tier="LIMITED"), seal=False)
    assert "COVERAGE_TIER:LIMITED" in evaluate_eligibility(limited, registry).reasons


def test_no_fast_layer_is_eligible_with_limitations_at_most(registry):
    pk = build_intake(artifact_id="synthetic-nf-0001", generated_at=ex.GENERATED_AT, cutoffs=ex.CUTOFFS, identity=ex.build_identity(),
                      origin=IntakeOrigin.NO_FAST_LAYER, registry=registry, synthetic=True)
    res = evaluate_eligibility(pk, registry)
    assert res.verdict is Verdict.ELIGIBLE_WITH_LIMITATIONS and "FAST_LAYER_ABSENT" in res.reasons
    assert pk.component_grades == () and not any(l.limitation_id == "FAST-INC-01" for l in pk.limitations)


def test_canonical_origin_requires_matching_policy_authority(registry):
    ident = EntityIdentity(cik="0000000007", legal_name="TEST FIXTURE ISSUER", securities=(Security(ticker="TESTX"),), reference_ticker="TESTX")
    layer = ex.build_fast_layer().model_copy(update={"cik": "0000000007", "ticker": "TESTX"})
    kw = dict(artifact_id="test-canonical-0001", generated_at=ex.GENERATED_AT, cutoffs=ex.CUTOFFS, identity=ident,
              origin=IntakeOrigin.CANONICAL, registry=registry, fast_layer=layer)
    assert "I-POLICY-AUTHORITY-MISSING" in validate_intake(build_intake(**kw), registry).codes()
    good = PolicyAuthorityEvidence(expected_policy_version=layer.policy_version, expected_policy_hash=layer.policy_hash,
                                   authority_ref="governance/synthetic_registry.json", verified_at=datetime(2026, 9, 1, tzinfo=timezone.utc))
    assert "I-POLICY-AUTHORITY-MISSING" not in validate_intake(build_intake(policy_authority=good, **kw), registry).codes()
    bad = good.model_copy(update={"expected_policy_hash": "c" * 64})
    assert "I-POLICY-AUTHORITY-MISMATCH" in validate_intake(build_intake(policy_authority=bad, **kw), registry).codes()


def test_non_canonical_without_authority_only_warns(pkg, registry):
    rep = validate_intake(pkg, registry)
    assert rep.ok and "I-POLICY-AUTHORITY-UNVERIFIED" in [i.code for i in rep.warnings]


# --- distress is never presented as absence of evidence ---------------------------------------------------------

def test_distress_complete_is_forbidden_while_inc03_is_open(pkg, registry):
    complete = redraft(pkg, lambda d: d["distress"].update(deep_coverage_assessed="COMPLETE", documentary_source_ids=["SRC-SYN-10K"]), seal=False)
    assert "I-DISTRESS-COMPLETE-FORBIDDEN" in validate_intake(complete, registry).codes()


def test_distress_complete_after_resolution_still_needs_documents(registry, pack):
    reg = resolved(registry, "FAST-INC-01", "FAST-INC-03")
    base = ex.build_synthetic_intake(reg, pack, seal=False)
    no_docs = redraft(base, lambda d: d["distress"].update(deep_coverage_assessed="COMPLETE"), seal=False)
    assert "I-DISTRESS-COMPLETE-NO-DOCUMENTS" in validate_intake(no_docs, reg).codes()
    with_docs = redraft(base, lambda d: d["distress"].update(deep_coverage_assessed="COMPLETE", documentary_source_ids=["SRC-SYN-10K"]), seal=False)
    assert validate_intake(with_docs, reg).ok


def test_default_distress_assessment_is_partial_even_when_fast_says_complete(pkg):
    assert pkg.distress.fast_coverage_reported is DistressCoverage.COMPLETE
    assert pkg.distress.deep_coverage_assessed is DistressCoverage.PARTIAL


def test_distress_snapshot_after_financial_cutoff_is_blocking(pkg, registry):
    late = redraft(pkg, lambda d: d["distress"].update(snapshot_cutoff="2026-07-31"), seal=False)
    assert "I-DISTRESS-CUTOFF-AFTER-FINANCIAL" in validate_intake(late, registry).codes()


# --- metric values: missing is not zero ----------------------------------------------------------------------------

def _mv(**kw):
    base = dict(metric_id="sbc_ttm", value=1.0, unit="USD_M", status=FlowStatus.VALID_DERIVED, basis=MetricBasis.TTM, as_of=date(2026, 6, 30))
    base.update(kw)
    return MetricValue(**base)


def test_missing_is_not_zero_at_contract_level():
    assert _mv(value=None, status=FlowStatus.INSUFFICIENT_DATA).value is None
    assert _mv(value=0.0, status=FlowStatus.REPORTED_ZERO).value == 0.0
    with pytest.raises(ValidationError):
        _mv(value=0.0, status=FlowStatus.VALID_REPORTED)  # zero must be declared as reported zero
    with pytest.raises(ValidationError):
        _mv(value=None, status=FlowStatus.VALID_REPORTED)
    with pytest.raises(ValidationError):
        _mv(value=3.0, status=FlowStatus.INSUFFICIENT_HISTORY)
    with pytest.raises(ValidationError):
        _mv(value=1.0, status=FlowStatus.REPORTED_ZERO)
    with pytest.raises(ValidationError):
        _mv(value=float("nan"))


def test_annual_fallback_is_never_a_ttm():
    assert _mv(status=FlowStatus.ANNUAL_FALLBACK_AVAILABLE, basis=MetricBasis.ANNUAL).basis is MetricBasis.ANNUAL
    with pytest.raises(ValidationError):
        _mv(status=FlowStatus.ANNUAL_FALLBACK_AVAILABLE, basis=MetricBasis.TTM)


def test_flow_status_vocabulary_mirrors_stage1():
    from src.screening.models import STAGE1_FLOW_METRIC_STATUSES

    assert set(STAGE1_FLOW_METRIC_STATUSES) <= {s.value for s in FlowStatus}
    assert {s.value for s in FlowStatus} - set(STAGE1_FLOW_METRIC_STATUSES) == {"REPORTED_ZERO"}


# --- sealing --------------------------------------------------------------------------------------------------------

def test_sealed_intake_roundtrips_and_is_deterministic(registry, pack, pkg):
    again = ex.build_synthetic_intake(registry, pack)
    assert again.content_hash == pkg.content_hash
    from src.deep.intake import DeepIntakePackage

    assert DeepIntakePackage.model_validate_json(pkg.model_dump_json()).content_hash == pkg.content_hash
    assert pkg.limitations_registry_sha256 == registry.sha256


def test_authorization_reference_format():
    with pytest.raises(ValidationError):
        AuthorizationRef(decision_id="dec-1", authorized_by="x", authorized_at=datetime(2026, 9, 1, tzinfo=timezone.utc))
    assert ComponentGrade(component_id="a", grade=EvidenceGrade.NOT_SCORED).reason is None
