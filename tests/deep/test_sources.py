# -*- coding: utf-8 -*-
"""DEEP source contracts: model validation, point-in-time evaluation, pack validation, file verification."""

from datetime import date, datetime, timezone

import pytest
from pydantic import ValidationError

from src.deep import examples as ex
from src.deep.cutoffs import Cutoffs
from src.deep.sources import (
    AuthoredBy,
    LicenseClass,
    PitProof,
    PitStatus,
    SourceDocument,
    SourceKind,
    SourceLevel,
    SourcePack,
    evaluate_pit,
    validate_source_pack,
    verify_source_files,
)
from tests.deep.helpers import make_dir_link, redraft

UTC = timezone.utc


def _src(**kw):
    base = dict(
        source_id="SRC-T-1", kind=SourceKind.SEC_FILING, level=SourceLevel.SEC_STATUTORY_FILING, authored_by=AuthoredBy.ISSUER,
        author_cik="9999990001", title="t", accession="9999990001-26-000009", form="10-K", published_on=date(2026, 2, 1),
        acceptance_datetime=datetime(2026, 2, 1, 12, 0, tzinfo=UTC), retrieved_at=datetime(2026, 8, 20, tzinfo=UTC),
        sha256="a" * 64, size_bytes=10, license=LicenseClass.PUBLIC_GOVERNMENT, pit_proof=PitProof.SEC_ACCEPTANCE_TS,
        storage_ref="synthetic/t.txt",
    )
    base.update(kw)
    return SourceDocument(**base)


# --- model validation (fail closed at construction) --------------------------

@pytest.mark.parametrize("ref", ["../x.txt", "/abs/x.txt", "C:/x.txt", "a\\b.txt", "a/../b.txt", "./x.txt"])
def test_storage_ref_must_be_relative_and_contained(ref):
    with pytest.raises(ValidationError):
        _src(storage_ref=ref)


@pytest.mark.parametrize("url", ["http://example.org/a", "https://user:pw@example.org/a", "https://example.org/a?api_key=abc", "https://example.org/a?token=1"])
def test_url_must_be_https_without_credentials(url):
    with pytest.raises(ValidationError):
        _src(url=url)
    assert _src(url="https://example.org/a").url == "https://example.org/a"


def test_sec_sources_require_accession_and_issuer_authorship():
    with pytest.raises(ValidationError):
        _src(accession=None)
    with pytest.raises(ValidationError):
        _src(accession="bad")
    with pytest.raises(ValidationError):
        _src(authored_by=AuthoredBy.REGULATOR, author_cik=None)


def test_authorship_and_cik_rules():
    with pytest.raises(ValidationError):
        _src(author_cik=None)
    with pytest.raises(ValidationError):
        _src(kind=SourceKind.INDUSTRY, authored_by=AuthoredBy.INDEPENDENT_THIRD_PARTY, accession=None, author_cik="9999990001", pit_proof=PitProof.NONE, acceptance_datetime=None)


def test_proof_class_requires_its_evidence():
    with pytest.raises(ValidationError):
        _src(acceptance_datetime=None)
    with pytest.raises(ValidationError):
        _src(pit_proof=PitProof.PUBLISHER_DATE_ONLY, published_on=None, acceptance_datetime=None)
    with pytest.raises(ValidationError):
        _src(pit_proof=PitProof.ARCHIVE_SNAPSHOT, archive_ref=None)
    with pytest.raises(ValidationError):
        _src(retrieved_at=datetime(2026, 2, 1, 11, 0, tzinfo=UTC))  # before acceptance
    with pytest.raises(ValidationError):
        _src(acceptance_datetime=datetime(2026, 2, 1, 12, 0))  # naive


def test_sha_and_size_validation():
    with pytest.raises(ValidationError):
        _src(sha256="xyz")
    with pytest.raises(ValidationError):
        _src(size_bytes=0)


# --- point-in-time evaluation -----------------------------------------------

C = Cutoffs(financial_cutoff=date(2026, 6, 30), filings_cutoff=date(2026, 8, 14), market_cutoff=date(2026, 8, 10), price_date=date(2026, 8, 10))


def test_sec_acceptance_proof_boundaries():
    inside = _src(acceptance_datetime=datetime(2026, 8, 14, 23, 59, 59, tzinfo=UTC), published_on=date(2026, 8, 14), retrieved_at=datetime(2026, 9, 1, tzinfo=UTC))
    after = _src(acceptance_datetime=datetime(2026, 8, 15, 0, 0, 1, tzinfo=UTC), published_on=date(2026, 8, 15), retrieved_at=datetime(2026, 9, 1, tzinfo=UTC))
    assert evaluate_pit(inside, C) is PitStatus.AVAILABLE_PROVEN
    assert evaluate_pit(after, C) is PitStatus.UNAVAILABLE_AFTER_CUTOFF


def test_retrieval_after_cutoff_is_valid_when_availability_is_proven():
    s = _src(acceptance_datetime=datetime(2026, 3, 1, tzinfo=UTC), published_on=date(2026, 3, 1), retrieved_at=datetime(2026, 10, 1, tzinfo=UTC))
    assert evaluate_pit(s, C) is PitStatus.AVAILABLE_PROVEN


def test_archive_publisher_and_none_proof_classes():
    arch = _src(kind=SourceKind.INDUSTRY, authored_by=AuthoredBy.INDEPENDENT_THIRD_PARTY, author_cik=None, accession=None, form=None,
                acceptance_datetime=None, pit_proof=PitProof.ARCHIVE_SNAPSHOT, archive_ref="arch/1", published_on=date(2026, 4, 1))
    pub = _src(kind=SourceKind.INDUSTRY, authored_by=AuthoredBy.INDEPENDENT_THIRD_PARTY, author_cik=None, accession=None, form=None,
               acceptance_datetime=None, pit_proof=PitProof.PUBLISHER_DATE_ONLY, published_on=date(2026, 4, 1))
    pub_late = pub.model_copy(update={"published_on": date(2026, 9, 1)})
    none = pub.model_copy(update={"pit_proof": PitProof.NONE})
    assert evaluate_pit(arch, C) is PitStatus.AVAILABLE_PROVEN
    assert evaluate_pit(pub, C) is PitStatus.AVAILABLE_UNPROVEN
    assert evaluate_pit(pub_late, C) is PitStatus.UNAVAILABLE_AFTER_CUTOFF
    assert evaluate_pit(none, C) is PitStatus.UNKNOWN


def test_market_kinds_use_the_market_cutoff():
    mk = _src(kind=SourceKind.MARKET_DATA, authored_by=AuthoredBy.MARKET_PARTICIPANT, author_cik=None, accession=None, form=None,
              acceptance_datetime=None, pit_proof=PitProof.ARCHIVE_SNAPSHOT, archive_ref="arch/m", published_on=date(2026, 8, 12), level=SourceLevel.STRUCTURED_AGGREGATOR)
    assert evaluate_pit(mk, C) is PitStatus.UNAVAILABLE_AFTER_CUTOFF  # market cutoff 08-10 < 08-12
    assert evaluate_pit(mk.model_copy(update={"kind": SourceKind.INDUSTRY}), C) is PitStatus.AVAILABLE_PROVEN  # filings cutoff 08-14


# --- pack validation ---------------------------------------------------------

def test_synthetic_pack_has_only_warnings():
    rep = validate_source_pack(ex.build_source_pack())
    assert rep.ok and rep.codes(rep.warnings[0].severity) == ["S-PIT-UNPROVEN"]


def test_pack_with_post_cutoff_source_is_blocking():
    pack = ex.build_source_pack()

    def late(d):
        s = d["sources"][0]
        s["acceptance_datetime"] = "2026-08-15T10:00:00Z"
        s["published_on"] = "2026-08-15"
        s["retrieved_at"] = "2026-08-20T09:00:00Z"

    assert validate_source_pack(redraft(pack, late)).codes() == ["S-AFTER-CUTOFF"]


def test_pack_rejects_duplicate_ids_and_empty():
    pack = ex.build_source_pack()
    with pytest.raises(ValidationError):
        redraft(pack, lambda d: d["sources"].append(dict(d["sources"][0])))
    with pytest.raises(ValidationError):
        redraft(pack, lambda d: d.update(sources=[]))


def test_unknown_license_and_unknown_pit_warn():
    pack = ex.build_source_pack()

    def mutate(d):
        d["sources"][5]["license"] = "UNKNOWN"
        d["sources"][5]["pit_proof"] = "NONE"

    codes = {i.code for i in validate_source_pack(redraft(pack, mutate)).warnings}
    assert {"S-LICENSE-UNKNOWN", "S-PIT-UNKNOWN"} <= codes


# --- file verification --------------------------------------------------------

def _materialize(pack, root):
    for s in pack.sources:
        p = root / s.storage_ref
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(ex.synthetic_file_bytes(s.source_id))


def test_verify_source_files_ok_then_detects_tamper_missing_and_size(tmp_path):
    pack = ex.build_source_pack()
    _materialize(pack, tmp_path)
    assert verify_source_files(pack, tmp_path).ok

    victim = tmp_path / pack.sources[0].storage_ref
    victim.write_bytes(ex.synthetic_file_bytes(pack.sources[0].source_id).replace(b"fictional", b"FICTIONAL"))
    assert set(verify_source_files(pack, tmp_path).codes()) == {"S-HASH-MISMATCH"}

    victim.write_bytes(b"short")
    assert set(verify_source_files(pack, tmp_path).codes()) == {"S-SIZE-MISMATCH", "S-HASH-MISMATCH"}

    victim.unlink()
    assert verify_source_files(pack, tmp_path).codes() == ["S-FILE-MISSING"]


def test_verify_source_files_blocks_escape_via_symlink_or_junction(tmp_path):
    pack = ex.build_source_pack()
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    _materialize(pack, outside)
    # Negative control: the same files verify when they really live under the root.
    inside = tmp_path / "inside"
    inside.mkdir()
    _materialize(pack, inside)
    assert verify_source_files(pack, inside).ok

    mechanism = make_dir_link(root / "synthetic", outside / "synthetic")
    assert mechanism in ("symlink", "junction")
    # The link itself works (files are reachable through it) yet verification refuses to follow it out.
    assert (root / pack.sources[0].storage_ref).is_file()
    assert set(verify_source_files(pack, root).codes()) == {"S-PATH-ESCAPE"}
