# -*- coding: utf-8 -*-
"""DEEP foundations: hashing, cutoffs, identity, sealed envelope and lineage (synthetic data only)."""

from datetime import date, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from src.deep import examples as ex
from src.deep.cutoffs import Cutoffs, cutoffs_widened, instant_within_cutoff
from src.deep.envelope import ArtifactStatus, check_envelope_synthetic, verify_lineage, verify_seal
from src.deep.errors import FailClosedError, IntegrityError
from src.deep.evidence import EvidenceLedger
from src.deep.hashing import canonical_json, canonical_sha256, is_sha256
from src.deep.identity import (
    ClassReconciliation,
    EntityIdentity,
    Security,
    identity_issues,
    normalize_cik,
    reconcile_identity,
)
from src.deep.sources import SourcePack
from tests.deep.helpers import redraft


# --- hashing ---------------------------------------------------------------

def test_canonical_json_is_order_independent_and_rejects_nan():
    assert canonical_json({"b": 1, "a": [2, 1]}) == canonical_json({"a": [2, 1], "b": 1})
    assert canonical_sha256({"a": 1}) == canonical_sha256({"a": 1})
    assert canonical_sha256({"a": 1}) != canonical_sha256({"a": 2})
    with pytest.raises(ValueError):
        canonical_json({"x": float("nan")})
    assert is_sha256("a" * 64) and not is_sha256("A" * 64) and not is_sha256("a" * 63)


# --- identity --------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [("1", "0000000001"), (320193, "0000320193"), (" 0000012345 ", "0000012345")])
def test_normalize_cik_valid(raw, expected):
    assert normalize_cik(raw) == expected


@pytest.mark.parametrize("raw", ["", "abc", "0", 0, "12345678901", "-5", True, "1.5"])
def test_normalize_cik_invalid(raw):
    with pytest.raises(ValueError):
        normalize_cik(raw)


def _two_class(reconciliation):
    return EntityIdentity(
        cik="9999990005",
        legal_name="SYNTHETIC DUAL CLASS CORP",
        securities=(Security(ticker="SYNA", share_class="A"), Security(ticker="SYNB", share_class="B")),
        reference_ticker="SYNA",
        class_reconciliation=reconciliation,
    )


def test_identity_multiclass_rules_fail_closed():
    with pytest.raises(ValidationError):
        _two_class(ClassReconciliation.NOT_APPLICABLE)
    unreconciled = _two_class(ClassReconciliation.UNRECONCILED)
    assert identity_issues(unreconciled).codes() == ["ID-MULTICLASS-UNRECONCILED"]
    assert identity_issues(_two_class(ClassReconciliation.RECONCILED)).ok
    with pytest.raises(ValidationError):
        EntityIdentity(cik="9999990001", legal_name="X", securities=(Security(ticker="SYNW"),), reference_ticker="OTHR")
    with pytest.raises(ValidationError):
        EntityIdentity(cik="9999990001", legal_name="X", securities=(Security(ticker="SYNW"), Security(ticker="SYNW")),
                       reference_ticker="SYNW", class_reconciliation=ClassReconciliation.RECONCILED)
    with pytest.raises(ValidationError):
        EntityIdentity(cik="9999990001", legal_name="X", securities=(Security(ticker="SYNW"),), reference_ticker="SYNW",
                       class_reconciliation=ClassReconciliation.RECONCILED)


def test_reconcile_identity_uses_cik_as_key_and_ticker_as_attribute():
    ident = ex.build_identity()
    assert reconcile_identity(ident, 9999990001, "synw").ok
    assert reconcile_identity(ident, "9999990009").codes() == ["ID-CIK-MISMATCH"]
    assert reconcile_identity(ident, "9999990001", "ZZZZ").codes() == ["ID-TICKER-NOT-LISTED"]
    assert reconcile_identity(ident, "bad").codes() == ["ID-CIK-INVALID"]


# --- cutoffs ---------------------------------------------------------------

def test_cutoffs_price_date_cannot_follow_market_cutoff():
    with pytest.raises(ValidationError):
        Cutoffs(financial_cutoff=date(2026, 6, 30), filings_cutoff=date(2026, 8, 14), market_cutoff=date(2026, 8, 14), price_date=date(2026, 8, 15))


def test_instant_boundary_is_end_of_cutoff_day_utc_and_conservative():
    cutoff = date(2026, 8, 14)
    assert instant_within_cutoff(datetime(2026, 8, 14, 23, 59, 59, tzinfo=timezone.utc), cutoff)
    assert not instant_within_cutoff(datetime(2026, 8, 15, 0, 0, 0, tzinfo=timezone.utc), cutoff)
    # 20:30 US Eastern on the cutoff day is 00:30 UTC the next day: excluded (conservative convention).
    eastern = timezone(timedelta(hours=-4))
    assert not instant_within_cutoff(datetime(2026, 8, 14, 20, 30, tzinfo=eastern), cutoff)
    with pytest.raises(ValueError):
        instant_within_cutoff(datetime(2026, 8, 14, 1, 0), cutoff)


def test_cutoffs_widened_lists_later_fields_only():
    base = ex.CUTOFFS
    later = Cutoffs(financial_cutoff=date(2026, 7, 31), filings_cutoff=base.filings_cutoff, market_cutoff=base.market_cutoff, price_date=base.price_date)
    assert cutoffs_widened(later, base) == ["financial_cutoff"]
    assert cutoffs_widened(base, later) == []


def test_artifact_cannot_be_generated_before_its_latest_cutoff():
    pack = ex.build_source_pack()
    with pytest.raises(ValidationError):
        redraft(pack, lambda d: d.update(generated_at="2026-08-13T00:00:00Z"))
    with pytest.raises(ValidationError):
        redraft(pack, lambda d: d.update(generated_at="2026-09-01T12:00:00"))  # naive


# --- envelope --------------------------------------------------------------

def test_seal_is_deterministic_and_verifiable():
    a, b = ex.build_source_pack(), ex.build_source_pack()
    assert a.content_hash == b.content_hash and is_sha256(a.content_hash)
    assert a.status is ArtifactStatus.SEALED
    verify_seal(a)


def test_tampered_content_with_old_hash_is_rejected():
    pack = ex.build_source_pack()
    data = pack.model_dump(mode="json")
    data["sources"][0]["title"] = "tampered"
    with pytest.raises(ValidationError):
        SourcePack.model_validate(data)


def test_draft_is_not_sealed_and_superseded_keeps_a_valid_seal():
    draft = redraft(ex.build_source_pack(), seal=False)
    assert draft.status is ArtifactStatus.DRAFT
    with pytest.raises(IntegrityError):
        verify_seal(draft)
    with pytest.raises(IntegrityError):
        draft.superseded()
    sealed = draft.sealed()
    old = sealed.superseded()
    assert old.status is ArtifactStatus.SUPERSEDED and old.content_hash == sealed.content_hash
    verify_seal(old)


def test_artifacts_are_immutable():
    pack = ex.build_source_pack()
    with pytest.raises(ValidationError):
        pack.subject_cik = "9999990009"  # type: ignore[misc]
    assert isinstance(pack.sources, tuple)


def test_json_roundtrip_preserves_hash():
    pack = ex.build_source_pack()
    again = SourcePack.model_validate_json(pack.model_dump_json())
    assert again.content_hash == pack.content_hash and again.compute_hash() == pack.content_hash


def test_extra_fields_are_rejected():
    data = ex.build_source_pack().model_dump(mode="json")
    data["surprise"] = 1
    with pytest.raises(ValidationError):
        SourcePack.model_validate(data)


def test_synthetic_flag_and_cik_range_must_agree():
    pack = ex.build_source_pack()
    assert check_envelope_synthetic(pack, pack.subject_cik).ok
    assert check_envelope_synthetic(pack, "0000000007").codes() == ["E-SYNTHETIC-REAL-CIK"]
    real_flag = redraft(pack, lambda d: d.update(synthetic=False))
    assert check_envelope_synthetic(real_flag, real_flag.subject_cik).codes() == ["E-REAL-FLAG-SYNTHETIC-CIK"]


# --- lineage ---------------------------------------------------------------

def test_lineage_resolves_declared_parents():
    pack = ex.build_source_pack()
    ledger = ex.build_ledger(pack)
    assert verify_lineage(ledger, {pack.content_hash: pack}).ok


def test_lineage_missing_parent_and_wrong_key_fail_closed():
    pack = ex.build_source_pack()
    ledger = ex.build_ledger(pack)
    assert verify_lineage(ledger, {}).codes() == ["L-PARENT-MISSING"]
    other = redraft(pack, lambda d: d["sources"][0].update(title="other"))
    assert "L-PARENT-HASH-KEY" in verify_lineage(ledger, {pack.content_hash: other}).codes()


def test_lineage_blocks_widened_cutoffs_and_time_travel():
    pack = ex.build_source_pack()

    def widen(d):
        d["cutoffs"]["filings_cutoff"] = "2026-08-20"
        d["cutoffs"]["market_cutoff"] = "2026-08-20"
        d["cutoffs"]["price_date"] = "2026-08-20"
        d["claims"] = []
        d["search_log"] = []

    base_ledger = ex.build_ledger(pack)
    widened = redraft(base_ledger, widen)
    assert "L-CUTOFF-WIDENED" in verify_lineage(widened, {pack.content_hash: pack}).codes()

    early = redraft(base_ledger, lambda d: d.update(generated_at="2026-08-30T00:00:00Z"))
    assert "L-GENERATED-BEFORE-PARENT" in verify_lineage(early, {pack.content_hash: pack}).codes()


def test_lineage_warns_when_parent_is_superseded():
    pack = ex.build_source_pack()
    ledger = ex.build_ledger(pack)
    report = verify_lineage(ledger, {pack.content_hash: pack.superseded()})
    assert report.ok and "L-PARENT-SUPERSEDED" in report.codes(report.warnings[0].severity)


def test_assert_ok_raises_with_codes():
    pack = ex.build_source_pack()
    ledger = ex.build_ledger(pack)
    with pytest.raises(FailClosedError) as exc:
        verify_lineage(ledger, {}).assert_ok()
    assert exc.value.codes == ("L-PARENT-MISSING",)


def test_ledger_must_list_its_source_pack_as_parent():
    pack = ex.build_source_pack()
    ledger = ex.build_ledger(pack)
    with pytest.raises(ValidationError):
        redraft(ledger, lambda d: d.update(parent_hashes=[]))
    assert isinstance(ledger, EvidenceLedger)
