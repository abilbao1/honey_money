# -*- coding: utf-8 -*-
"""Distress Evidence and Gate Contracts (DEC-20261026-038).

Defines typed schemas, enums, signal data structures, and deterministic evidence
ledger for point-in-time distress identification, lifecycle tracking, and gating.
"""

from enum import Enum
import hashlib
import json
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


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

    # 13 Mandatory Fields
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


class DistressEvidenceLedger(BaseModel):
    """Immutable point-in-time evidence ledger containing all evaluated signals for an issuer."""

    model_config = ConfigDict(use_enum_values=True)

    cik: str = Field(..., description="10-digit normalized CIK")
    ticker: str = Field(..., description="Canonical ticker symbol")
    legal_entity_name: str = Field(..., description="Normalized legal entity name")
    data_cutoff: str = Field(..., description="Analysis cutoff date (YYYY-MM-DD)")
    distress_evidence_coverage: DistressCoverageEnum = Field(..., description="COMPLETE, PARTIAL, or UNAVAILABLE")
    signals: List[DistressEvidenceSignal] = Field(default_factory=list, description="Extracted distress signals")
    inspected_sources: List[str] = Field(default_factory=list, description="List of evidence sources inspected")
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
