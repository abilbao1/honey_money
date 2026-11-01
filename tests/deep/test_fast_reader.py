# -*- coding: utf-8 -*-
"""Passive FAST reader: policy authority, run classes, cross-artifact consistency, entity-by-CIK, DEEP-0.

Synthetic run directories only (tests/deep/fast_fixtures.py), plus one smoke test against the real
persisted legacy run that is skipped when the git-ignored data/runs directory is absent."""

import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.deep import fast_reader as fr
from src.deep.cutoffs import Cutoffs
from src.deep.identity import EntityIdentity, Security
from src.deep.intake import DistressCoverage, IntakeOrigin, Verdict, evaluate_eligibility
from src.deep.registry import load_registry
from tests.deep import fast_fixtures as fx

UTC = timezone.utc
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
CUTS = Cutoffs(financial_cutoff=date(2026, 12, 1), filings_cutoff=date(2026, 12, 1), market_cutoff=date(2026, 12, 1), price_date=date(2026, 12, 1))
REPO = Path(__file__).resolve().parents[2]


@pytest.fixture()
def repo(tmp_path):
    root = tmp_path / "repo"
    fx.write_policy(root)
    return root


@pytest.fixture()
def authority(repo):
    auth, rep = fr.load_policy_authority(repo / "governance" / "fixture_policy_manifest.json", repo)
    assert auth is not None and rep.ok
    return auth


@pytest.fixture()
def runs(tmp_path):
    d = tmp_path / "runs"
    d.mkdir()
    return d


@pytest.fixture(scope="module")
def run_registry():
    return fr.load_run_registry()


@pytest.fixture(scope="module")
def intake_registry():
    return load_registry()


def read(run, authority, registry):
    return fr.read_fast_run(run, authority=authority, registry=registry)


def blocking(result):
    return sorted(set(result.report.codes()))


def identity_for(cik, ticker):
    return EntityIdentity(cik=cik, legal_name=f"Fixture {ticker} Corp", securities=(Security(ticker=ticker),), reference_ticker=ticker)


# --- policy authority --------------------------------------------------------------------------------

def test_policy_authority_is_read_from_governance_and_rehashed_against_the_file(authority):
    assert authority.policy_version == fx.POLICY_VERSION and authority.policy_payload_hash == fx.POLICY_HASH
    assert authority.payload_verified_against_file is True
    ev = authority.evidence(NOW)
    assert ev.expected_policy_hash == fx.POLICY_HASH and "sha256=" in ev.authority_ref


def test_a_warning_records_that_the_policy_manifest_does_not_authorize_deep(repo):
    _, rep = fr.load_policy_authority(repo / "governance" / "fixture_policy_manifest.json", repo)
    assert "R-POLICY-DEEP-CONSUMER-NOT-AUTHORIZED" in {i.code for i in rep.warnings}


def test_tampered_policy_file_or_unratified_status_or_ambiguous_hash_is_refused(tmp_path):
    root = tmp_path / "a"
    manifest = fx.write_policy(root)
    (root / "config" / "policies" / "fixture_policy.json").write_text(json.dumps({"changed": True}), encoding="utf-8")
    auth, rep = fr.load_policy_authority(manifest, root)
    assert auth is None and rep.codes() == ["R-POLICY-FILE-HASH-MISMATCH"]

    root2 = tmp_path / "b"
    manifest2 = fx.write_policy(root2, status="DRAFT")
    auth, rep = fr.load_policy_authority(manifest2, root2)
    assert auth is None and "R-POLICY-NOT-RATIFIED" in rep.codes()

    root3 = tmp_path / "c"
    manifest3 = fx.write_policy(root3)
    data = json.loads(manifest3.read_text(encoding="utf-8"))
    data["canonical_policy_payload_hash"] = "e" * 64
    manifest3.write_text(json.dumps(data), encoding="utf-8")
    auth, rep = fr.load_policy_authority(manifest3, root3)
    assert auth is None and "R-POLICY-HASH-AMBIGUOUS" in rep.codes()


def test_missing_policy_file_is_only_a_warning_and_leaves_the_hash_unverified(tmp_path):
    root = tmp_path / "r"
    manifest = fx.write_policy(root)
    (root / "config" / "policies" / "fixture_policy.json").unlink()
    auth, rep = fr.load_policy_authority(manifest, root)
    assert auth is not None and auth.payload_verified_against_file is False
    assert "R-POLICY-FILE-MISSING" in {i.code for i in rep.warnings}


# --- a clean legacy run ----------------------------------------------------------------------------------

def test_clean_legacy_run_is_read_and_classified(runs, authority, run_registry):
    run = fx.write_run(runs)
    res = read(run, authority, run_registry)
    assert res.report.ok, res.report.issues
    v = res.view
    assert v.run_class is fr.RunClass.LEGACY and v.manifest_kind == "EXECUTION" and v.recon_format == "THREE_BUCKET"
    assert dict(v.bucket_counts) == {"SCORED": 3, "BLOCKED": 1, "FAILED": 0}
    assert v.ciks == tuple(sorted(fx.ALL)) and v.company_scores_sha256 == v.file_hashes["company_scores.json"]


def test_reading_is_passive_the_run_directory_is_unchanged(runs, authority, run_registry):
    run = fx.write_run(runs)
    before = fx.tree_snapshot(run)
    res = read(run, authority, run_registry)
    fr.build_fast_layer(res.view, "9999990001")
    assert fx.tree_snapshot(run) == before


def test_view_is_immutable(runs, authority, run_registry):
    v = read(fx.write_run(runs), authority, run_registry).view
    with pytest.raises(TypeError):
        v.records["9999990001"]["score_primary"] = 1.0  # type: ignore[index]
    with pytest.raises(TypeError):
        v.records["9999990009"] = {}  # type: ignore[index]
    with pytest.raises(AttributeError):
        v.run_id = "x"  # type: ignore[misc]


# --- negative controls: each corruption is refused with its own code -------------------------------------------

def _set(rec_field, value, cik="9999990001"):
    def hook(recs):
        next(r for r in recs if r["cik"] == cik)[rec_field] = value

    return hook


def _tamper_file(name):
    def hook(run):
        p = run / name
        p.write_bytes(p.read_bytes() + b" ")

    return hook


def _corrupt_and_rehash(name, content, declared_key):
    """Replace a file with `content` and make the manifest declare its new hash, so only the content defect remains."""

    def hook(run):
        (run / name).write_text(content, encoding="utf-8")
        mpath = run / "screen_and_score_execution_manifest.json"
        m = json.loads(mpath.read_text(encoding="utf-8"))
        m["output_hashes"][declared_key] = fx.sha256_file(run / name)
        mpath.write_text(json.dumps(m), encoding="utf-8")

    return hook


LEGACY_CASES = [
    ("json tampered after hashing", dict(after_hook=_tamper_file("company_scores.json")), "R-FILE-HASH-MISMATCH"),
    ("parquet tampered after hashing", dict(after_hook=_tamper_file("company_scores.parquet")), "R-FILE-HASH-MISMATCH"),
    ("reconciliation tampered after hashing", dict(after_hook=_tamper_file("screen_and_score_population_reconciliation.json")), "R-FILE-HASH-MISMATCH"),
    ("reconciliation deleted", dict(after_hook=lambda run: (run / "screen_and_score_population_reconciliation.json").unlink()), "R-FILE-MISSING"),
    ("run directory renamed", dict(records_hook=lambda recs: [r.update(run_id="OTHER_RUN") for r in recs]), "R-RUN-ID-MISMATCH"),
    ("one record under another policy hash", dict(records_hook=_set("policy_hash", "9" * 64)), "R-RECORDS-INCONSISTENT"),
    ("all records under another policy hash", dict(records_hook=lambda recs: [r.update(policy_hash="9" * 64, policy_payload_hash="9" * 64) for r in recs]), "R-POLICY-AUTHORITY-MISMATCH"),
    ("records under another policy version", dict(records_hook=lambda recs: [r.update(policy_version="1.0.0") for r in recs]), "R-POLICY-AUTHORITY-MISMATCH"),
    ("runtime bundle differs", dict(records_hook=lambda recs: [r.update(runtime_bundle_hash="8" * 64) for r in recs]), "R-POLICY-AUTHORITY-MISMATCH"),
    ("manifest policy hash differs", dict(manifest_hook=lambda m: m["input_hashes"].update(policy_payload_hash="7" * 64)), "R-POLICY-AUTHORITY-MISMATCH"),
    ("policy_hash vs policy_payload_hash inside a record", dict(records_hook=lambda recs: [r.update(policy_payload_hash="6" * 64) for r in recs]), "R-POLICY-HASH-AMBIGUOUS"),
    ("record data_cutoff differs from manifest", dict(records_hook=lambda recs: [r.update(data_cutoff="2026-11-30") for r in recs]), "R-DATA-CUTOFF-MISMATCH"),
    ("reconciliation count wrong", dict(recon_hook=lambda r: r["counts"].update(scored_count=4)), "R-RECON-COUNT-MISMATCH"),
    ("selected count wrong", dict(recon_hook=lambda r: r["counts"].update(selected_count=9)), "R-RECON-COUNT-MISMATCH"),
    ("invariant flag false", dict(recon_hook=lambda r: r.update(completion_invariant_passed=False)), "R-RECON-INVARIANT-FAILED"),
    ("cik listed in the wrong bucket", dict(recon_hook=lambda r: (r["scored_ciks"].remove("9999990001"), r["blocked_ciks"].append("9999990001"))), "R-RECON-CIK-LIST-MISMATCH"),
    ("cik listed in two buckets", dict(recon_hook=lambda r: r["blocked_ciks"].append("9999990001")), "R-RECON-CIK-IN-TWO-BUCKETS"),
    ("duplicate cik in scores", dict(records_hook=lambda recs: recs.append(dict(recs[0]))), "R-CIK-DUPLICATE"),
    ("unmapped result_status", dict(records_hook=_set("result_status", "SOMETHING_NEW")), "R-STATUS-UNMAPPED"),
    ("score on a blocked entity", dict(records_hook=_set("score_primary", 50.0, cik="9999990004")), "R-SCORE-ON-UNSCORED"),
    ("scored entity without a score", dict(records_hook=_set("score_primary", None)), "R-SCORE-INVALID"),
    ("score out of range", dict(records_hook=_set("score_primary", 120.0)), "R-SCORE-INVALID"),
    ("coverage out of range", dict(records_hook=_set("validated_coverage", 1.5)), "R-COVERAGE-RANGE"),
    ("scored entity with a blocking gate", dict(records_hook=_set("final_gate_status", "PROFILE_UNRESOLVED")), "R-GATE-CONTRADICTION"),
    ("scored entity without input bundle hash", dict(records_hook=_set("input_bundle_hash", "N/A")), "R-RECORD-HASH-INVALID"),
    ("json and parquet disagree on a cell", dict(parquet_hook=lambda rows: rows[0].update(score_primary=1.0)), "R-JSON-PARQUET-MISMATCH"),
    ("parquet lacks an entity", dict(parquet_hook=lambda rows: rows.pop()), "R-JSON-PARQUET-POPULATION"),
    ("execution did not succeed", dict(manifest_hook=lambda m: m["execution_summary"].update(status="FAILED")), "R-EXECUTION-NOT-SUCCESS"),
    ("manifest total disagrees with reconciliation", dict(manifest_hook=lambda m: m["execution_summary"].update(total_scored=2)), "R-COUNT-SOURCES-DISAGREE"),
    ("manifest wrong artifact id", dict(manifest_hook=lambda m: m.update(artifact_id="something_else")), "R-MANIFEST-IDENTITY"),
    ("json invalid", dict(after_hook=_corrupt_and_rehash("company_scores.json", "{not json", "company_scores_json_sha256")), "R-JSON-UNREADABLE"),
    ("scores payload not a list", dict(after_hook=_corrupt_and_rehash("company_scores.json", json.dumps({"scores": {"a": 1}}), "company_scores_json_sha256")), "R-SCORES-SHAPE"),
    ("manifest declares no data_cutoff", dict(manifest_hook=lambda m: m.pop("data_cutoff")), "R-DATE-INVALID"),
]


@pytest.mark.parametrize("label,kwargs,code", LEGACY_CASES, ids=[c[0] for c in LEGACY_CASES])
def test_legacy_corruptions_are_refused(runs, authority, run_registry, label, kwargs, code):
    run = fx.write_run(runs, **kwargs)
    res = read(run, authority, run_registry)
    assert res.view is None, label
    assert code in blocking(res), (label, blocking(res))


def test_negative_control_the_unmodified_fixture_passes_every_check(runs, authority, run_registry):
    assert read(fx.write_run(runs), authority, run_registry).report.ok


def test_a_missing_directory_is_refused(tmp_path, authority, run_registry):
    assert blocking(read(tmp_path / "nope", authority, run_registry)) == ["R-RUN-DIR-MISSING"]


def test_cutoff_label_later_than_the_data_is_a_warning_for_legacy_and_blocking_for_current(runs, authority, run_registry):
    legacy = fx.write_run(runs, manifest_hook=lambda m: m["execution_classification"].update(cli_certification_fixture_cutoff="2026-09-04"))
    res = read(legacy, authority, run_registry)
    assert res.view is not None and "R-CUTOFF-LABEL-LATER-THAN-DATA" in {i.code for i in res.report.warnings}
    assert dict(res.view.cutoff_labels) == {"cli_certification_fixture_cutoff": date(2026, 9, 4)}

    def old_label(m):
        m["execution_classification"] = {"execution_type": "X", "fixture_cutoff": "2026-09-04"}

    cur = fx.write_run(runs, layout="current", run_id="FIX_CUR_1", run_class="DIAGNOSTIC", manifest_hook=old_label)
    assert "R-CUTOFF-LABEL-LATER-THAN-DATA" in blocking(read(cur, authority, run_registry))


# --- run classes and the registry -------------------------------------------------------------------------------

def registry_with(base, *entries):
    data = base.model_dump(mode="json")
    data["runs"] = [dict(e) for e in entries]
    return fr.RunRegistry.model_validate(data)


def test_current_layout_without_a_declared_class_and_no_registry_entry_is_unknown(runs, authority, run_registry):
    run = fx.write_run(runs, layout="current", run_id="FIX_CUR_1")
    assert blocking(read(run, authority, run_registry)) == ["R-RUN-CLASS-UNKNOWN"]


def test_a_manifest_cannot_promote_itself_to_canonical(runs, authority, run_registry):
    run = fx.write_run(runs, layout="current", run_id="FIX_CUR_1", run_class="CANONICAL")
    assert "R-CANONICAL-UNREGISTERED" in blocking(read(run, authority, run_registry))


def test_registry_entry_with_a_decision_makes_a_run_canonical(runs, authority, run_registry):
    run = fx.write_run(runs, layout="current", run_id="FIX_CUR_1", run_class="CANONICAL")
    reg = registry_with(run_registry, dict(run_id="FIX_CUR_1", run_class="CANONICAL", reason="r", authority_ref="DEC-20261201-099"))
    res = read(run, authority, reg)
    assert res.report.ok and res.view.run_class is fr.RunClass.CANONICAL and res.view.manifest_kind == "ISOLATION"


def test_registry_can_classify_an_undeclared_current_run(runs, authority, run_registry):
    run = fx.write_run(runs, layout="current", run_id="FIX_CUR_1")
    reg = registry_with(run_registry, dict(run_id="FIX_CUR_1", run_class="DIAGNOSTIC", reason="r", authority_ref="DEC-20261201-099"))
    assert read(run, authority, reg).view.run_class is fr.RunClass.DIAGNOSTIC


@pytest.mark.parametrize(
    "layout,declared,registered",
    [("legacy", None, "CANONICAL"), ("current", "DIAGNOSTIC", "CANONICAL"), ("current", "CANONICAL", "DIAGNOSTIC"), ("current", "CANONICAL", "LEGACY")],
)
def test_registry_and_structure_must_agree(runs, authority, run_registry, layout, declared, registered):
    run = fx.write_run(runs, layout=layout, run_id="FIX_X", run_class=declared)
    reg = registry_with(run_registry, dict(run_id="FIX_X", run_class=registered, reason="r", authority_ref="DEC-20261201-099"))
    assert "R-CLASS-CONTRADICTION" in blocking(read(run, authority, reg))


def test_registry_entry_validation():
    with pytest.raises(ValidationError):
        fr.RegisteredRun(run_id="X", run_class="CANONICAL", reason="r", authority_ref="somebody said so")
    with pytest.raises(ValidationError):
        fr.RegisteredRun(run_id="X", run_class="UNKNOWN", reason="r", authority_ref="DEC-20261201-099")


def test_bucket_map_rejects_a_status_in_two_buckets(run_registry):
    data = run_registry.model_dump(mode="json")
    data["bucket_maps"]["THREE_BUCKET"]["BLOCKED"].append("SCORED")
    with pytest.raises(ValidationError):
        fr.RunRegistry.model_validate(data)


def test_the_shipped_registry_marks_the_legacy_run_as_legacy(run_registry):
    entry = run_registry.registered("SCREEN_AND_SCORE_MANUAL_20261008_001")
    assert entry is not None and entry.run_class is fr.RunClass.LEGACY


# --- current (isolation) layout ------------------------------------------------------------------------------------

def current(runs, **kw):
    kw.setdefault("run_id", "FIX_CUR_1")
    kw.setdefault("run_class", "DIAGNOSTIC")
    return fx.write_run(runs, layout="current", **kw)


def test_clean_current_diagnostic_run(runs, authority, run_registry):
    res = read(current(runs), authority, run_registry)
    assert res.report.ok, res.report.issues
    v = res.view
    assert v.run_class is fr.RunClass.DIAGNOSTIC and v.recon_format == "SIX_BUCKET" and dict(v.bucket_counts)["OUT_OF_SCOPE"] == 1
    assert set(v.fast_input_rows) == set(fx.ALL)


CURRENT_CASES = [
    ("isolation not enforced", dict(manifest_hook=lambda m: m.update(offline_isolation_enforced=False)), "R-ISOLATION-NOT-ENFORCED"),
    ("raw SEC access during scoring", dict(manifest_hook=lambda m: m.update(raw_sec_access_during_fast_scoring=True)), "R-RAW-SEC-ACCESS"),
    ("fast_input tampered", dict(after_hook=_tamper_file("fast_input.parquet")), "R-FILE-HASH-MISMATCH"),
    ("fast_input deleted", dict(after_hook=lambda run: (run / "fast_input.parquet").unlink()), "R-FILE-MISSING"),
    ("fast_input lacks an entity", dict(fast_input_hook=lambda rows: rows.pop()), "R-FAST-INPUT-POPULATION"),
    ("fast_input declared hash missing", dict(manifest_hook=lambda m: m["input_hashes"].pop("fast_input_parquet_sha256")), "R-HASH-DECLARATION-MISSING"),
    ("execution manifest hash wrong", dict(manifest_hook=lambda m: m["output_hashes"].update(screen_and_score_execution_manifest_sha256="5" * 64)), "R-FILE-HASH-MISMATCH"),
    ("three-bucket reconciliation in a current run", dict(recon_hook=lambda r: (r["counts"].pop("gate_blocked_count"), r["counts"].update(blocked_count=1))), "R-RECON-FORMAT-VS-MANIFEST"),
    ("six-bucket count wrong", dict(recon_hook=lambda r: r["counts"].update(out_of_scope_count=0)), "R-RECON-COUNT-MISMATCH"),
]


@pytest.mark.parametrize("label,kwargs,code", CURRENT_CASES, ids=[c[0] for c in CURRENT_CASES])
def test_current_layout_corruptions_are_refused(runs, authority, run_registry, label, kwargs, code):
    res = read(current(runs, **kwargs), authority, run_registry)
    assert res.view is None and code in blocking(res), (label, blocking(res))


def test_snapshot_hashes_are_required_for_canonical_and_only_warned_for_diagnostic(runs, authority, run_registry):
    drop = lambda m: m["snapshot_hashes"].pop("market_snapshot_sha256")  # noqa: E731
    diag = read(current(runs, manifest_hook=drop), authority, run_registry)
    assert diag.view is not None and "R-SNAPSHOT-HASH-MISSING" in {i.code for i in diag.report.warnings}
    reg = registry_with(run_registry, dict(run_id="FIX_CUR_2", run_class="CANONICAL", reason="r", authority_ref="DEC-20261201-099"))
    canon = read(current(runs, run_id="FIX_CUR_2", run_class="CANONICAL", manifest_hook=drop), authority, reg)
    assert canon.view is None and "R-SNAPSHOT-HASH-MISSING" in blocking(canon)


# --- entity by CIK -> FastLayer -----------------------------------------------------------------------------------------

@pytest.fixture()
def view(runs, authority, run_registry):
    return read(fx.write_run(runs), authority, run_registry).view


def test_fast_layer_carries_persisted_values_unchanged(view):
    layer, rep = fr.build_fast_layer(view, "9999990001")
    assert rep.ok
    rec = view.records["9999990001"]
    assert layer.score_primary == rec["score_primary"] == 71.25
    assert (layer.input_bundle_hash, layer.output_payload_hash) == (rec["input_bundle_hash"], rec["output_payload_hash"])
    assert layer.policy_hash == fx.POLICY_HASH and layer.manifest_kind == "EXECUTION" and layer.manifest_sha256 == view.manifest_sha256
    assert layer.company_scores_sha256 == view.company_scores_sha256 and layer.execution_type == "CONTROLLED_FIXTURE_SCORING"
    assert [c.component_id for c in layer.components] == ["accounting_and_disclosure_integrity", "operating_margin", "revenue_cagr"]
    assert {c.name: c.value for c in layer.coverages}["validated_coverage"] == 0.8
    assert layer.informational_route == "RUN_DEEP"


def test_entity_is_selected_by_cik_never_by_ticker(view):
    layer, rep = fr.build_fast_layer(view, 9999990001)  # int is normalized
    assert layer is not None
    for bad in ("FXA", "not-a-cik", None, True):
        got, rep = fr.build_fast_layer(view, bad)
        assert got is None and rep.codes() == ["R-CIK-INVALID"], bad
    got, rep = fr.build_fast_layer(view, "9999990099")
    assert got is None and rep.codes() == ["R-ENTITY-NOT-IN-RUN"]


def test_unscored_entity_has_no_fast_layer(view):
    got, rep = fr.build_fast_layer(view, "9999990004")
    assert got is None and rep.codes() == ["R-ENTITY-NOT-SCORED"]
    assert view.bucket_by_cik["9999990004"] == "BLOCKED"


def test_component_defects_are_blocking_not_repaired(runs, authority, run_registry):
    def bad(recs):
        recs[0]["detailed_evaluation"]["dimensions"]["DIM"]["metrics"]["operating_margin"]["overall_weight"] = 5.0

    v = read(fx.write_run(runs, records_hook=bad), authority, run_registry).view
    got, rep = fr.build_fast_layer(v, "9999990001")
    assert got is None and rep.codes() == ["R-COMPONENT-INVALID"]


# --- DEEP-0 -------------------------------------------------------------------------------------------------------------------

def deep0(view, authority, intake_registry, cik="9999990001", ticker="FXA", **kw):
    args = dict(artifact_id="deep0-fixture", generated_at=NOW, cutoffs=CUTS, identity=identity_for(cik, ticker),
                registry=intake_registry, authority=authority, verified_at=NOW, synthetic=True)
    args.update(kw)
    return fr.build_deep0(view, cik, **args)


def test_legacy_run_yields_compatibility_only_never_eligible(view, authority, intake_registry):
    pkg, rep = deep0(view, authority, intake_registry)
    assert pkg is not None, rep.issues
    assert pkg.origin is IntakeOrigin.LEGACY_INTAKE_TEST and pkg.status.value == "DRAFT"
    res = evaluate_eligibility(pkg, intake_registry)
    assert res.verdict is Verdict.COMPATIBILITY_TEST_ONLY and not res.may_start_research and not res.vertical_ready
    grades = {g.component_id: g.grade.value for g in pkg.component_grades}
    assert grades["accounting_and_disclosure_integrity"] == "NON_EVIDENTIAL"  # FAST-INC-01 is open in the registry
    assert grades["operating_margin"] == "EVIDENTIAL_AS_REPORTED" and grades["revenue_cagr"] == "PROVISIONAL"
    assert {l.limitation_id for l in pkg.limitations} >= {"FAST-INC-01", "FAST-INC-03" if pkg.distress else "FAST-INC-01"}


def test_deep0_refuses_a_wrong_identity_and_a_foreign_authority(view, authority, intake_registry, tmp_path):
    pkg, rep = deep0(view, authority, intake_registry, identity=identity_for("9999990001", "ZZZ"))
    assert pkg is None and "ID-TICKER-NOT-LISTED" in rep.codes()
    pkg, rep = deep0(view, authority, intake_registry, identity=identity_for("9999990002", "FXA"))
    assert pkg is None and "ID-CIK-MISMATCH" in rep.codes()
    other = fr.PolicyAuthority(**{**authority.__dict__, "policy_payload_hash": "a" * 64})
    pkg, rep = deep0(view, other, intake_registry)
    assert pkg is None and "R-POLICY-AUTHORITY-MISMATCH" in rep.codes()


def test_deep0_for_unscored_or_unknown_entity_is_refused(view, authority, intake_registry):
    pkg, rep = deep0(view, authority, intake_registry, cik="9999990004", ticker="FXD")
    assert pkg is None and rep.codes() == ["R-ENTITY-NOT-SCORED"]


def test_diagnostic_run_is_eligible_with_limitations_and_carries_distress_as_partial(runs, authority, run_registry, intake_registry):
    v = read(current(runs, distress_coverage="COMPLETE"), authority, run_registry).view
    pkg, rep = deep0(v, authority, intake_registry)
    assert pkg is not None, rep.issues
    assert pkg.origin is IntakeOrigin.DIAGNOSTIC and pkg.fast_layer.manifest_kind == "ISOLATION"
    # FAST reports COMPLETE, but DEEP does not inherit it while FAST-INC-03 is open (documentary evidence has no producer).
    assert pkg.distress.fast_coverage_reported is DistressCoverage.COMPLETE
    assert pkg.distress.deep_coverage_assessed is DistressCoverage.PARTIAL
    assert "R-DISTRESS-SNAPSHOT-CUTOFF-ASSUMED" in {i.code for i in rep.warnings}
    res = evaluate_eligibility(pkg, intake_registry)
    assert res.verdict is Verdict.ELIGIBLE_WITH_LIMITATIONS and "DIAGNOSTIC_ORIGIN" in res.reasons and not res.vertical_ready


def test_unknown_distress_coverage_value_is_refused(runs, authority, run_registry, intake_registry):
    v = read(current(runs, distress_coverage="MOSTLY"), authority, run_registry).view
    pkg, rep = deep0(v, authority, intake_registry)
    assert pkg is None and "R-DISTRESS-COVERAGE-UNKNOWN" in rep.codes()


def test_synthetic_canonical_intake_is_refused_without_raising(runs, authority, run_registry, intake_registry):
    reg = registry_with(run_registry, dict(run_id="FIX_CUR_1", run_class="CANONICAL", reason="r", authority_ref="DEC-20261201-099"))
    v = read(current(runs, run_class="CANONICAL"), authority, reg).view
    pkg, rep = deep0(v, authority, intake_registry)
    assert pkg is None and rep.codes() == ["R-INTAKE-NOT-BUILDABLE"]


def test_fast_layer_later_than_the_financial_cutoff_is_blocked_for_non_legacy_origins(runs, authority, run_registry, intake_registry):
    v = read(current(runs), authority, run_registry).view
    early = Cutoffs(financial_cutoff=date(2026, 11, 1), filings_cutoff=date(2026, 11, 1), market_cutoff=date(2026, 11, 1), price_date=date(2026, 11, 1))
    pkg, rep = deep0(v, authority, intake_registry, cutoffs=early)
    assert pkg is None and "I-FAST-CUTOFF-AFTER-FINANCIAL" in rep.codes()


def test_legacy_origin_only_warns_about_the_cutoff_label(view, authority, intake_registry):
    early = Cutoffs(financial_cutoff=date(2026, 11, 1), filings_cutoff=date(2026, 11, 1), market_cutoff=date(2026, 11, 1), price_date=date(2026, 11, 1))
    pkg, rep = deep0(view, authority, intake_registry, cutoffs=early)
    assert pkg is not None and "I-FAST-CUTOFF-LABEL" in {i.code for i in rep.warnings}


# --- real persisted artifacts (git-ignored; skipped when absent) --------------------------------------------------------------------

REAL_RUN = REPO / "data" / "runs" / "SCREEN_AND_SCORE_MANUAL_20261008_001"
REAL_POLICY = REPO / "governance" / "fast_211_production_policy_manifest.json"


@pytest.mark.skipif(not (REAL_RUN.is_dir() and REAL_POLICY.is_file()), reason="real FAST run not present in this checkout")
def test_real_legacy_run_reads_cleanly_and_stays_compatibility_only(run_registry, intake_registry):
    auth, rep = fr.load_policy_authority(REAL_POLICY, REPO)
    assert auth is not None, rep.issues
    assert auth.payload_verified_against_file, "the 2.1.1 payload hash is the canonical hash of the whole policy file"
    before = fx.tree_snapshot(REAL_RUN)
    res = fr.read_fast_run(REAL_RUN, authority=auth, registry=run_registry)
    assert res.view is not None, res.report.issues
    assert fx.tree_snapshot(REAL_RUN) == before
    v = res.view
    assert v.run_class is fr.RunClass.LEGACY and v.execution_type == "CONTROLLED_FIXTURE_SCORING"
    assert dict(v.bucket_counts) == {"SCORED": 47, "BLOCKED": 3, "FAILED": 0} and len(v.records) == 50
    assert {i.code for i in res.report.warnings} == {"R-CUTOFF-LABEL-LATER-THAN-DATA"}
    scored = next(c for c in v.ciks if v.bucket_by_cik[c] == "SCORED")
    rec = v.records[scored]
    ident = identity_for(scored, rec["canonical_ticker"])
    pkg, prep = fr.build_deep0(v, scored, artifact_id="deep0-real-compat", generated_at=NOW, cutoffs=CUTS, identity=ident,
                               registry=intake_registry, authority=auth, verified_at=NOW)
    assert pkg is not None, prep.issues
    assert evaluate_eligibility(pkg, intake_registry).verdict is Verdict.COMPATIBILITY_TEST_ONLY
    blocked = next(c for c in v.ciks if v.bucket_by_cik[c] == "BLOCKED")
    assert fr.build_fast_layer(v, blocked)[1].codes() == ["R-ENTITY-NOT-SCORED"]
