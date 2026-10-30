"""Common sealed-artifact envelope: content hash, parents, supersession, lineage checks."""

import re
from enum import Enum
from typing import Mapping, Optional, Tuple

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from src.deep import SCHEMA_VERSION
from src.deep.cutoffs import Cutoffs, check_generation_instant, cutoffs_widened
from src.deep.errors import FailClosedError, IntegrityError, ValidationReport
from src.deep.hashing import SHA256_PATTERN, canonical_sha256
from src.deep.identity import is_synthetic_cik

ARTIFACT_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.\-]{2,80}$"
_HASH_EXCLUDED = ("content_hash", "status")


class ArtifactStatus(str, Enum):
    DRAFT = "DRAFT"
    SEALED = "SEALED"
    SUPERSEDED = "SUPERSEDED"


class SealedArtifact(BaseModel):
    """Base for DEEP artifacts. `content_hash` covers every field except itself and `status`,
    so marking an artifact SUPERSEDED never breaks its seal."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    artifact_type: str
    artifact_id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    schema_version: str = SCHEMA_VERSION
    synthetic: bool = False
    generated_at: AwareDatetime
    cutoffs: Cutoffs
    parent_hashes: Tuple[str, ...] = ()
    supersedes: Optional[str] = Field(default=None, pattern=SHA256_PATTERN)
    status: ArtifactStatus = ArtifactStatus.DRAFT
    content_hash: Optional[str] = Field(default=None, pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def _envelope(self) -> "SealedArtifact":
        for h in self.parent_hashes:
            if not re.match(SHA256_PATTERN, h):
                raise ValueError(f"Invalid parent hash: {h!r}")
        if len(set(self.parent_hashes)) != len(self.parent_hashes):
            raise ValueError("Duplicate parent hashes")
        rep = check_generation_instant(self.cutoffs, self.generated_at)
        if not rep.ok:
            raise ValueError("; ".join(i.message for i in rep.blocking))
        if self.status in (ArtifactStatus.SEALED, ArtifactStatus.SUPERSEDED):
            if self.content_hash is None:
                raise ValueError("Sealed artifact must carry content_hash")
            if self.compute_hash() != self.content_hash:
                raise ValueError("content_hash does not match artifact content")
        elif self.content_hash is not None and self.compute_hash() != self.content_hash:
            raise ValueError("content_hash does not match artifact content")
        return self

    def hashable_payload(self) -> dict:
        data = self.model_dump(mode="json")
        for key in _HASH_EXCLUDED:
            data.pop(key, None)
        return data

    def compute_hash(self) -> str:
        return canonical_sha256(self.hashable_payload())

    def sealed(self):
        """Return a SEALED copy with its content hash. Raises if the content cannot be validated again."""
        data = self.model_dump(mode="json")
        data["status"] = ArtifactStatus.SEALED.value
        data["content_hash"] = self.compute_hash()
        return type(self).model_validate(data)

    def superseded(self):
        if self.status is not ArtifactStatus.SEALED:
            raise IntegrityError("Only a SEALED artifact can be marked SUPERSEDED")
        data = self.model_dump(mode="json")
        data["status"] = ArtifactStatus.SUPERSEDED.value
        return type(self).model_validate(data)


def verify_seal(artifact: SealedArtifact) -> None:
    if artifact.status is ArtifactStatus.DRAFT or artifact.content_hash is None:
        raise IntegrityError(f"{artifact.artifact_id} is not sealed")
    if artifact.compute_hash() != artifact.content_hash:
        raise IntegrityError(f"{artifact.artifact_id}: content hash mismatch")


def check_envelope_synthetic(artifact: SealedArtifact, subject_cik: str) -> ValidationReport:
    """Synthetic artifacts must use the reserved synthetic CIK range, and real CIKs cannot be flagged synthetic."""
    rep = ValidationReport()
    if artifact.synthetic and not is_synthetic_cik(subject_cik):
        rep.block("E-SYNTHETIC-REAL-CIK", "synthetic", "Synthetic artifact references a non-synthetic CIK")
    if not artifact.synthetic and is_synthetic_cik(subject_cik):
        rep.block("E-REAL-FLAG-SYNTHETIC-CIK", "synthetic", "Synthetic CIK used by an artifact not flagged synthetic")
    return rep


def verify_lineage(child: SealedArtifact, parents: Mapping[str, SealedArtifact]) -> ValidationReport:
    """Every declared parent hash must resolve to a verified sealed artifact; the child can only
    narrow, never widen, any cutoff, and cannot predate a parent."""
    rep = ValidationReport()
    try:
        verify_seal(child)
    except IntegrityError as exc:
        rep.block("L-CHILD-UNSEALED", "child", str(exc))
    for h in child.parent_hashes:
        parent = parents.get(h)
        if parent is None:
            rep.block("L-PARENT-MISSING", f"parent_hashes[{h[:12]}]", "Parent hash not provided")
            continue
        try:
            verify_seal(parent)
        except IntegrityError as exc:
            rep.block("L-PARENT-UNSEALED", f"parent[{h[:12]}]", str(exc))
            continue
        if parent.content_hash != h:
            rep.block("L-PARENT-HASH-KEY", f"parent[{h[:12]}]", "Mapping key differs from parent content_hash")
        if parent.status is ArtifactStatus.SUPERSEDED:
            rep.warn("L-PARENT-SUPERSEDED", f"parent[{h[:12]}]", "Parent has been superseded")
        widened = cutoffs_widened(child.cutoffs, parent.cutoffs)
        if widened:
            rep.block("L-CUTOFF-WIDENED", f"parent[{h[:12]}]", f"Child is later than parent for: {', '.join(widened)}")
        if child.generated_at < parent.generated_at:
            rep.block("L-GENERATED-BEFORE-PARENT", f"parent[{h[:12]}]", "Child generated before its parent")
    return rep


def assert_lineage(child: SealedArtifact, parents: Mapping[str, SealedArtifact]) -> None:
    verify_lineage(child, parents).assert_ok()


__all__ = [
    "ArtifactStatus",
    "SealedArtifact",
    "verify_seal",
    "verify_lineage",
    "assert_lineage",
    "check_envelope_synthetic",
    "FailClosedError",
    "IntegrityError",
]
