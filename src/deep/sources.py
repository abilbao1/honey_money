"""Source contracts and point-in-time evaluation.

A SourcePack is a manifest of frozen documents (hash, publication / acceptance instant,
retrieval instant, licence class, point-in-time proof class). It describes files that were
already acquired; this module never downloads anything.
"""

import re
from datetime import date, datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Literal, Optional, Tuple

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from src.deep.cutoffs import Cutoffs, date_within_cutoff, instant_within_cutoff
from src.deep.envelope import SealedArtifact, check_envelope_synthetic
from src.deep.errors import ValidationReport
from src.deep.hashing import SHA256_PATTERN, sha256_file
from src.deep.identity import normalize_cik

SOURCE_ID_PATTERN = r"^SRC-[A-Z0-9][A-Z0-9_\-]{2,40}$"
_ACCESSION_RE = re.compile(r"^\d{10}-\d{2}-\d{6}$")
_SECRET_QUERY_RE = re.compile(r"(api[_-]?key|token|secret|password|passwd|auth)=", re.IGNORECASE)


class SourceKind(str, Enum):
    SEC_FILING = "SEC_FILING"
    SEC_EXHIBIT = "SEC_EXHIBIT"
    SEC_XBRL = "SEC_XBRL"
    COMPANY_DISCLOSURE = "COMPANY_DISCLOSURE"
    TRANSCRIPT = "TRANSCRIPT"
    REGULATOR = "REGULATOR"
    INDUSTRY = "INDUSTRY"
    MARKET_DATA = "MARKET_DATA"
    MARKET_OPINION = "MARKET_OPINION"
    OTHER = "OTHER"


SEC_KINDS = (SourceKind.SEC_FILING, SourceKind.SEC_EXHIBIT, SourceKind.SEC_XBRL)
MARKET_CUTOFF_KINDS = (SourceKind.MARKET_DATA, SourceKind.MARKET_OPINION)


class AuthoredBy(str, Enum):
    ISSUER = "ISSUER"  # authored by a company; `author_cik` says which one
    REGULATOR = "REGULATOR"
    INDEPENDENT_THIRD_PARTY = "INDEPENDENT_THIRD_PARTY"
    MARKET_PARTICIPANT = "MARKET_PARTICIPANT"


class SourceLevel(int, Enum):
    """Six-level hierarchy of the existing deep-research-evidence skill (labels only, no numeric weights)."""

    SEC_STATUTORY_FILING = 1
    OFFICIAL_COMPANY_DISCLOSURE = 2
    STRUCTURED_AGGREGATOR = 3
    REGULATOR_OR_COURT = 4
    CORROBORATED_FINANCIAL_PRESS = 5
    SELL_SIDE_AND_THIRD_PARTY = 6


class LicenseClass(str, Enum):
    PUBLIC_GOVERNMENT = "PUBLIC_GOVERNMENT"
    COPYRIGHTED_EXCERPT_ONLY = "COPYRIGHTED_EXCERPT_ONLY"
    LICENSED = "LICENSED"
    UNKNOWN = "UNKNOWN"


class PitProof(str, Enum):
    SEC_ACCEPTANCE_TS = "SEC_ACCEPTANCE_TS"
    ARCHIVE_SNAPSHOT = "ARCHIVE_SNAPSHOT"
    PUBLISHER_DATE_ONLY = "PUBLISHER_DATE_ONLY"
    NONE = "NONE"


class PitStatus(str, Enum):
    AVAILABLE_PROVEN = "AVAILABLE_PROVEN"
    AVAILABLE_UNPROVEN = "AVAILABLE_UNPROVEN"
    UNAVAILABLE_AFTER_CUTOFF = "UNAVAILABLE_AFTER_CUTOFF"
    UNKNOWN = "UNKNOWN"


class SourceDocument(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: str = Field(pattern=SOURCE_ID_PATTERN)
    kind: SourceKind
    level: SourceLevel
    authored_by: AuthoredBy
    author_cik: Optional[str] = None
    title: str = Field(min_length=1, max_length=300)
    accession: Optional[str] = None
    form: Optional[str] = Field(default=None, max_length=20)
    url: Optional[str] = Field(default=None, max_length=500)
    published_on: Optional[date] = None
    acceptance_datetime: Optional[AwareDatetime] = None
    retrieved_at: AwareDatetime
    sha256: str = Field(pattern=SHA256_PATTERN)
    size_bytes: int = Field(gt=0)
    license: LicenseClass = LicenseClass.UNKNOWN
    pit_proof: PitProof = PitProof.NONE
    archive_ref: Optional[str] = Field(default=None, max_length=300)
    storage_ref: str = Field(min_length=1, max_length=300)

    @field_validator("author_cik", mode="before")
    @classmethod
    def _author_cik(cls, v):
        return None if v is None else normalize_cik(v)

    @field_validator("storage_ref")
    @classmethod
    def _storage_ref(cls, v: str) -> str:
        if "\\" in v or v.startswith("/") or re.match(r"^[A-Za-z]:", v):
            raise ValueError("storage_ref must be a relative POSIX path")
        segments = v.split("/")
        if any(seg in ("", ".", "..") for seg in segments):
            raise ValueError("storage_ref must not contain empty, '.' or '..' segments")
        return v

    @field_validator("url")
    @classmethod
    def _url(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        if not v.startswith("https://"):
            raise ValueError("url must be https")
        if "@" in v.split("/", 3)[2] or _SECRET_QUERY_RE.search(v):
            raise ValueError("url must not embed credentials or tokens")
        return v

    @model_validator(mode="after")
    def _consistency(self) -> "SourceDocument":
        if self.authored_by is AuthoredBy.ISSUER and self.author_cik is None:
            raise ValueError("ISSUER-authored sources must declare author_cik")
        if self.authored_by is not AuthoredBy.ISSUER and self.author_cik is not None:
            raise ValueError("author_cik is only valid for ISSUER-authored sources")
        if self.kind in SEC_KINDS:
            if self.accession is None or not _ACCESSION_RE.match(self.accession):
                raise ValueError("SEC sources require a valid accession number")
            if self.authored_by is not AuthoredBy.ISSUER:
                raise ValueError("SEC filings and exhibits are issuer-authored")
        if self.accession is not None and not _ACCESSION_RE.match(self.accession):
            raise ValueError("Invalid accession number")
        if self.pit_proof is PitProof.SEC_ACCEPTANCE_TS:
            if self.kind not in SEC_KINDS or self.acceptance_datetime is None:
                raise ValueError("SEC_ACCEPTANCE_TS requires an SEC source with acceptance_datetime")
        if self.pit_proof is PitProof.ARCHIVE_SNAPSHOT and (self.archive_ref is None or self.published_on is None):
            raise ValueError("ARCHIVE_SNAPSHOT requires archive_ref and published_on")
        if self.pit_proof is PitProof.PUBLISHER_DATE_ONLY and self.published_on is None:
            raise ValueError("PUBLISHER_DATE_ONLY requires published_on")
        retrieved = self.retrieved_at.astimezone(timezone.utc)
        if self.acceptance_datetime is not None and retrieved < self.acceptance_datetime.astimezone(timezone.utc):
            raise ValueError("retrieved_at precedes acceptance_datetime")
        if self.published_on is not None and retrieved.date() < self.published_on:
            raise ValueError("retrieved_at precedes published_on")
        return self


def cutoff_for(source: SourceDocument, cutoffs: Cutoffs) -> date:
    return cutoffs.market_cutoff if source.kind in MARKET_CUTOFF_KINDS else cutoffs.filings_cutoff


def evaluate_pit(source: SourceDocument, cutoffs: Cutoffs) -> PitStatus:
    """Was the source available at the relevant cutoff, and can that be proven?

    Retrieval after the cutoff is irrelevant when the proof class establishes availability earlier."""
    cutoff = cutoff_for(source, cutoffs)
    if source.pit_proof is PitProof.SEC_ACCEPTANCE_TS:
        assert source.acceptance_datetime is not None
        return (
            PitStatus.AVAILABLE_PROVEN
            if instant_within_cutoff(source.acceptance_datetime, cutoff)
            else PitStatus.UNAVAILABLE_AFTER_CUTOFF
        )
    if source.pit_proof is PitProof.ARCHIVE_SNAPSHOT:
        assert source.published_on is not None
        return (
            PitStatus.AVAILABLE_PROVEN
            if date_within_cutoff(source.published_on, cutoff)
            else PitStatus.UNAVAILABLE_AFTER_CUTOFF
        )
    if source.pit_proof is PitProof.PUBLISHER_DATE_ONLY:
        assert source.published_on is not None
        return (
            PitStatus.AVAILABLE_UNPROVEN
            if date_within_cutoff(source.published_on, cutoff)
            else PitStatus.UNAVAILABLE_AFTER_CUTOFF
        )
    return PitStatus.UNKNOWN


class SourcePack(SealedArtifact):
    artifact_type: Literal["deep.source_pack"] = "deep.source_pack"
    subject_cik: str
    sources: Tuple[SourceDocument, ...] = Field(min_length=1)

    @field_validator("subject_cik", mode="before")
    @classmethod
    def _cik(cls, v):
        return normalize_cik(v)

    @model_validator(mode="after")
    def _unique_ids(self) -> "SourcePack":
        ids = [s.source_id for s in self.sources]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate source_id in SourcePack")
        return self

    def source(self, source_id: str) -> Optional[SourceDocument]:
        for s in self.sources:
            if s.source_id == source_id:
                return s
        return None


def validate_source_pack(pack: SourcePack) -> ValidationReport:
    rep = ValidationReport()
    rep.extend(check_envelope_synthetic(pack, pack.subject_cik))
    seen_hashes = {}
    for s in pack.sources:
        path = f"sources[{s.source_id}]"
        status = evaluate_pit(s, pack.cutoffs)
        if status is PitStatus.UNAVAILABLE_AFTER_CUTOFF:
            rep.block("S-AFTER-CUTOFF", path, "Source was not available at the cutoff; it must not be in the pack")
        elif status is PitStatus.UNKNOWN:
            rep.warn("S-PIT-UNKNOWN", path, "No point-in-time proof; unusable for material claims")
        elif status is PitStatus.AVAILABLE_UNPROVEN:
            rep.warn("S-PIT-UNPROVEN", path, "Publisher date only; usable as non-material context at most")
        if s.license is LicenseClass.UNKNOWN:
            rep.warn("S-LICENSE-UNKNOWN", path, "Licence class unknown; keep private and do not redistribute")
        if s.kind in SEC_KINDS and s.level not in (SourceLevel.SEC_STATUTORY_FILING, SourceLevel.OFFICIAL_COMPANY_DISCLOSURE):
            rep.warn("S-LEVEL-UNUSUAL", path, "SEC source with an unusual hierarchy level")
        if s.sha256 in seen_hashes:
            rep.warn("S-DUPLICATE-CONTENT", path, f"Same content hash as {seen_hashes[s.sha256]}")
        seen_hashes[s.sha256] = s.source_id
    return rep


def verify_source_files(pack: SourcePack, root: Path) -> ValidationReport:
    """Re-hash the stored files against the manifest. Missing / modified / escaping paths are blocking."""
    rep = ValidationReport()
    root_resolved = Path(root).resolve()
    for s in pack.sources:
        path = f"sources[{s.source_id}]"
        target = (root_resolved / s.storage_ref).resolve()
        try:
            target.relative_to(root_resolved)
        except ValueError:
            rep.block("S-PATH-ESCAPE", path, "storage_ref resolves outside the storage root")
            continue
        if not target.is_file():
            rep.block("S-FILE-MISSING", path, f"File not found: {s.storage_ref}")
            continue
        if target.stat().st_size != s.size_bytes:
            rep.block("S-SIZE-MISMATCH", path, "File size differs from manifest")
        if sha256_file(target) != s.sha256:
            rep.block("S-HASH-MISMATCH", path, "File content hash differs from manifest")
    return rep
