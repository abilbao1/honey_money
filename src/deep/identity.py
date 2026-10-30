"""Issuer / security identity. The CIK is the issuer key; the ticker is a market attribute."""

import re
from enum import Enum
from typing import List, Optional, Tuple, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.deep.errors import ValidationReport

SYNTHETIC_CIK_PREFIX = "99999"
_TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,9}$")


def normalize_cik(raw: Union[str, int]) -> str:
    """Normalize to a 10-digit zero-padded string; reject anything that is not a positive integer."""
    if isinstance(raw, bool):
        raise ValueError("CIK cannot be a boolean")
    text = str(raw).strip()
    if not text.isdigit() or len(text) > 10 or int(text) == 0:
        raise ValueError(f"Invalid CIK: {raw!r}")
    return text.zfill(10)


def is_synthetic_cik(cik: str) -> bool:
    return cik.startswith(SYNTHETIC_CIK_PREFIX)


class SecurityType(str, Enum):
    COMMON_EQUITY = "COMMON_EQUITY"
    OTHER = "OTHER"


class ClassReconciliation(str, Enum):
    NOT_APPLICABLE = "NOT_APPLICABLE"  # single class
    RECONCILED = "RECONCILED"  # issuer-level capitalization reconciled across classes
    UNRECONCILED = "UNRECONCILED"


class Security(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    ticker: str
    share_class: Optional[str] = None
    security_type: SecurityType = SecurityType.COMMON_EQUITY
    exchange: Optional[str] = None

    @field_validator("ticker")
    @classmethod
    def _ticker(cls, v: str) -> str:
        v = v.strip().upper()
        if not _TICKER_RE.match(v):
            raise ValueError(f"Invalid ticker: {v!r}")
        return v


class EntityIdentity(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    cik: str
    legal_name: str = Field(min_length=1, max_length=200)
    securities: Tuple[Security, ...] = Field(min_length=1)
    reference_ticker: str
    sic: Optional[str] = Field(default=None, pattern=r"^\d{4}$")
    fiscal_year_end: Optional[str] = Field(default=None, pattern=r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
    class_reconciliation: ClassReconciliation = ClassReconciliation.NOT_APPLICABLE

    @field_validator("cik", mode="before")
    @classmethod
    def _cik(cls, v):
        return normalize_cik(v)

    @field_validator("reference_ticker")
    @classmethod
    def _ref_ticker(cls, v: str) -> str:
        return v.strip().upper()

    @model_validator(mode="after")
    def _consistency(self) -> "EntityIdentity":
        tickers = [s.ticker for s in self.securities]
        if len(set(tickers)) != len(tickers):
            raise ValueError("Duplicate tickers in securities")
        if self.reference_ticker not in tickers:
            raise ValueError("reference_ticker must be one of the listed securities")
        if len(self.securities) > 1 and self.class_reconciliation is ClassReconciliation.NOT_APPLICABLE:
            raise ValueError("Multi-security issuers must declare RECONCILED or UNRECONCILED")
        if len(self.securities) == 1 and self.class_reconciliation is not ClassReconciliation.NOT_APPLICABLE:
            raise ValueError("Single-security issuers must use NOT_APPLICABLE")
        return self

    @property
    def tickers(self) -> List[str]:
        return [s.ticker for s in self.securities]

    @property
    def is_multi_class(self) -> bool:
        return len(self.securities) > 1


def identity_issues(identity: EntityIdentity) -> ValidationReport:
    rep = ValidationReport()
    if identity.is_multi_class and identity.class_reconciliation is not ClassReconciliation.RECONCILED:
        rep.block(
            "ID-MULTICLASS-UNRECONCILED",
            "identity.class_reconciliation",
            "Multi-class issuer without reconciled issuer-level capitalization; no ticker may be chosen silently.",
        )
    return rep


def reconcile_identity(
    identity: EntityIdentity, cik: Union[str, int], ticker: Optional[str] = None, path: str = "other"
) -> ValidationReport:
    """Compare an external reference (CIK, optional ticker) against the declared identity."""
    rep = ValidationReport()
    try:
        norm = normalize_cik(cik)
    except ValueError as exc:
        rep.block("ID-CIK-INVALID", path, str(exc))
        return rep
    if norm != identity.cik:
        rep.block("ID-CIK-MISMATCH", path, f"CIK {norm} != identity CIK {identity.cik}")
    if ticker is not None and ticker.strip().upper() not in identity.tickers:
        rep.block("ID-TICKER-NOT-LISTED", path, f"Ticker {ticker!r} is not a listed security of CIK {identity.cik}")
    return rep
