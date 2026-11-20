# -*- coding: utf-8 -*-
"""Distress Evidence and Gate Contracts (DEC-20261026-038).

Defines typed schemas, enums, signal data structures, and deterministic evidence
ledger for point-in-time distress identification, lifecycle tracking, and gating.
"""

from enum import Enum
import hashlib
import json
from typing import Any, Dict, List, Optional, Sequence, Tuple
from pydantic import BaseModel, ConfigDict, Field


class IssuerReportingProfileEnum(str, Enum):
    """Classification of SEC reporting profile for distress evidence requirements."""
    DOMESTIC_SEC_FILER = "DOMESTIC_SEC_FILER"
    FOREIGN_PRIVATE_ISSUER = "FOREIGN_PRIVATE_ISSUER"
    NO_RECENT_ANNUAL_REPORT = "NO_RECENT_ANNUAL_REPORT"
    UNKNOWN = "UNKNOWN"


MANDATORY_DISTRESS_SOURCES_BY_PROFILE: Dict[str, Tuple[str, ...]] = {
    IssuerReportingProfileEnum.DOMESTIC_SEC_FILER.value: (
        "SECURITY_MASTER",
        "SEC_ENTITY_NAME",
        "XBRL_COMPANYFACTS",
        "SEC_SUBMISSIONS_8K_ITEMS",
        "SEC_PERIODIC_AUDITOR_OPINION",
        "SEC_PERIODIC_NOTES_DEBT_GC",
    ),
    IssuerReportingProfileEnum.FOREIGN_PRIVATE_ISSUER.value: (
        "SECURITY_MASTER",
        "SEC_ENTITY_NAME",
        "XBRL_COMPANYFACTS",
        "SEC_PERIODIC_AUDITOR_OPINION",
        "SEC_PERIODIC_NOTES_DEBT_GC",
        "UNRATIFIED_FOREIGN_6K_CURRENT_REPORT_EQUIVALENCE",
    ),
    IssuerReportingProfileEnum.NO_RECENT_ANNUAL_REPORT.value: (
        "SECURITY_MASTER",
        "SEC_ENTITY_NAME",
        "XBRL_COMPANYFACTS",
        "SEC_SUBMISSIONS_8K_ITEMS",
        "SEC_PERIODIC_AUDITOR_OPINION",
        "SEC_PERIODIC_NOTES_DEBT_GC",
    ),
    IssuerReportingProfileEnum.UNKNOWN.value: (
        "SECURITY_MASTER",
        "SEC_ENTITY_NAME",
        "XBRL_COMPANYFACTS",
        "SEC_SUBMISSIONS_8K_ITEMS",
        "SEC_PERIODIC_AUDITOR_OPINION",
        "SEC_PERIODIC_NOTES_DEBT_GC",
    ),
}

DOCUMENTARY_MANDATORY_SOURCES: Tuple[str, ...] = (
    "SEC_SUBMISSIONS_8K_ITEMS",
    "SEC_PERIODIC_AUDITOR_OPINION",
    "SEC_PERIODIC_NOTES_DEBT_GC",
)

PRIMARY_SEC_DISTRESS_SOURCES: Tuple[str, ...] = (
    "XBRL_COMPANYFACTS",
    "SEC_SUBMISSIONS_8K_ITEMS",
    "SEC_PERIODIC_AUDITOR_OPINION",
    "SEC_PERIODIC_NOTES_DEBT_GC",
    "SEC_FOREIGN_6K_CURRENT_REPORTS",
)


def resolve_distress_coverage_for_profile(
    issuer_profile: str,
    inspected_sources: Sequence[str],
) -> Tuple["DistressCoverageEnum", List[str]]:
    """Deterministically resolves distress evidence coverage and missing mandatory sources.

    Rules:
    1. If no primary SEC source (XBRL or documentary) is inspected, coverage is UNAVAILABLE.
    2. When FOREIGN_PRIVATE_ISSUER has verified documentary inspection of 6-K current reports
       ('SEC_FOREIGN_6K_CURRENT_REPORTS'), the foreign 6-K equivalence requirement is satisfied.
       If all mandatory sources are present, coverage resolves to COMPLETE; otherwise PARTIAL
       with 'UNRATIFIED_FOREIGN_6K_CURRENT_REPORT_EQUIVALENCE' (and any missing periodic items).
    3. DOMESTIC_SEC_FILER requires all 6 mandatory sources. If DOCUMENTARY_SIGNALS_INJECTED
       is in inspected_sources, documentary sources are satisfied. If all are present,
       coverage is COMPLETE; otherwise PARTIAL with missing mandatory list.
    4. NO_RECENT_ANNUAL_REPORT / UNKNOWN cannot achieve COMPLETE coverage; if primary SEC sources
       are inspected, coverage is PARTIAL with missing mandatory list.
    """
    profile_str = str(issuer_profile).strip() if issuer_profile else IssuerReportingProfileEnum.UNKNOWN.value
    mandatory = list(
        MANDATORY_DISTRESS_SOURCES_BY_PROFILE.get(
            profile_str,
            MANDATORY_DISTRESS_SOURCES_BY_PROFILE[IssuerReportingProfileEnum.UNKNOWN.value],
        )
    )

    sources_set = set(inspected_sources or [])

    # If DOCUMENTARY_SIGNALS_INJECTED is present, documentary sources are treated as inspected
    effective_sources = set(sources_set)
    if "DOCUMENTARY_SIGNALS_INJECTED" in sources_set:
        effective_sources.update(DOCUMENTARY_MANDATORY_SOURCES)

    if profile_str == IssuerReportingProfileEnum.FOREIGN_PRIVATE_ISSUER.value:
        if "SEC_FOREIGN_6K_CURRENT_REPORTS" in effective_sources:
            effective_sources.add("UNRATIFIED_FOREIGN_6K_CURRENT_REPORT_EQUIVALENCE")

    missing = [s for s in mandatory if s not in effective_sources]

    # Check whether any substantive SEC source was inspected at all
    has_primary_sec_source = any(s in effective_sources for s in PRIMARY_SEC_DISTRESS_SOURCES)
    if not has_primary_sec_source and "DOCUMENTARY_SIGNALS_INJECTED" not in sources_set:
        return DistressCoverageEnum.UNAVAILABLE, missing

    if profile_str == IssuerReportingProfileEnum.FOREIGN_PRIVATE_ISSUER.value:
        if len(missing) == 0:
            return DistressCoverageEnum.COMPLETE, []
        return DistressCoverageEnum.PARTIAL, missing

    if len(missing) == 0:
        return DistressCoverageEnum.COMPLETE, []

    return DistressCoverageEnum.PARTIAL, missing


class DistressCoverageEnum(str, Enum):
    """Taxonomy of distress evidence coverage at data cutoff."""
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"


class DistressGateResultEnum(str, Enum):
    """Taxonomy of distress gate verdicts."""
    NO_BLOCKING_EVIDENCE_FOUND = "NO_BLOCKING_EVIDENCE_FOUND"
    DISTRESS_WARNING_NON_BLOCKING = "DISTRESS_WARNING_NON_BLOCKING"
    DISTRESS_BLOCKED = "DISTRESS_BLOCKED"
    DISTRESS_EVIDENCE_INCOMPLETE = "DISTRESS_EVIDENCE_INCOMPLETE"


class DistressLifecycleStatusEnum(str, Enum):
    """Taxonomy of individual distress signal lifecycle status."""
    ACTIVE = "ACTIVE"
    RESOLVED = "RESOLVED"
    SUPERSEDED = "SUPERSEDED"
    UNKNOWN = "UNKNOWN"


class DistressEvidenceSignal(BaseModel):
    """Individual point-in-time SEC distress signal with full provenance lineage."""

    model_config = ConfigDict(use_enum_values=True)

    # Mandatory Fields
    cik: str = Field(..., description="10-digit normalized SEC Central Index Key")
    accession: str = Field(..., description="Authoritative SEC filing accession number")
    form: str = Field(..., description="Filing form type (10-K, 10-Q, 8-K, 20-F, etc.)")
    item: Optional[str] = Field(None, description="Item identifier (e.g. Item 1.03, Item 2.04, or None)")
    filed_at: str = Field(..., description="SEC filing date (YYYY-MM-DD)")
    report_date: Optional[str] = Field(None, description="Accounting period end date (YYYY-MM-DD)")
    document_hash: str = Field(..., description="Deterministic content or accession hash")
    source_section: str = Field(..., description="Section of filing (XBRL_FACTS, FORM_8K_ITEM, AUDIT_OPINION, etc.)")
    source_locator: str = Field(..., description="Exact tag or structural locator (e.g. us-gaap:LiabilitiesSubjectToCompromise)")
    extraction_method: str = Field(..., description="Extraction mechanism (XBRL_COMPANYFACTS, SUBMISSION_METADATA, etc.)")
    cutoff_eligibility: bool = Field(..., description="True if filed_at <= data_cutoff; False if post-cutoff")
    lifecycle_status: DistressLifecycleStatusEnum = Field(..., description="ACTIVE, RESOLVED, SUPERSEDED, or UNKNOWN")
    rule_triggered: str = Field(..., description="Governed rule ID (e.g. RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11)")

    # Optional Fields
    numeric_value: Optional[float] = Field(None, description="Observed numeric fact value, if applicable")
    unit: Optional[str] = Field(None, description="Currency or measurement unit (e.g. USD, shares)")
    severity_class: Optional[str] = Field(None, description="BLOCKING, WARNING_NON_BLOCKING, or INFORMATIVE")
    resolution_evidence: Optional[str] = Field(None, description="Description or accession citing resolution event")
    description: Optional[str] = Field(None, description="Detailed explanatory text or disclosure excerpt")
    acceptance_datetime: Optional[str] = Field(None, description="SEC EDGAR acceptanceDateTime ISO timestamp")


class DistressEvidenceLedger(BaseModel):
    """Immutable point-in-time evidence ledger containing all evaluated signals for an issuer."""

    model_config = ConfigDict(use_enum_values=True)

    cik: str = Field(..., description="10-digit normalized CIK")
    ticker: str = Field(..., description="Canonical ticker symbol")
    legal_entity_name: str = Field(..., description="Normalized legal entity name")
    data_cutoff: str = Field(..., description="Analysis cutoff date (YYYY-MM-DD)")
    distress_evidence_coverage: DistressCoverageEnum = Field(..., description="COMPLETE, PARTIAL, or UNAVAILABLE")
    issuer_reporting_profile: str = Field("DOMESTIC_SEC_FILER", description="SEC reporting profile classification")
    signals: List[DistressEvidenceSignal] = Field(default_factory=list, description="Extracted distress signals")
    inspected_sources: List[str] = Field(default_factory=list, description="List of evidence sources inspected")
    missing_mandatory_sources: List[str] = Field(default_factory=list, description="Mandatory sources missing for complete coverage")
    ledger_sha256: Optional[str] = Field(None, description="Canonical SHA-256 digest of ledger payload")
    generated_at_utc: Optional[str] = Field(None, description="Generation timestamp in UTC")

    def compute_sha256(self) -> str:
        """Computes canonical SHA-256 digest over ledger content excluding ledger_sha256."""
        data = self.to_dict()
        data["ledger_sha256"] = None
        canon = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canon).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        """Serializes ledger to standard dictionary."""
        if hasattr(self, "model_dump"):
            return self.model_dump()
        return self.dict()

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DistressEvidenceLedger":
        """Instantiates ledger from dictionary."""
        return cls(**data)

    def to_json(self, indent: Optional[int] = None) -> str:
        """Serializes ledger to JSON string."""
        return json.dumps(self.to_dict(), indent=indent, sort_keys=True)

    @classmethod
    def from_json(cls, json_str: str) -> "DistressEvidenceLedger":
        """Instantiates ledger from JSON string."""
        data = json.loads(json_str)
        return cls.from_dict(data)

