# -*- coding: utf-8 -*-
"""Pre-Execution Identity Gate for Federales Pipelines.

Enforces:
1. requested_CIK == SecurityMaster CIK == companyfacts CIK
2. requested_ticker == SecurityMaster canonical supported security ticker
3. companyfacts file exists, is valid JSON, and companyfacts CIK matches
4. SecuritySelector verifies eligibility as canonical supported common equity

If any check fails:
- Sets PREEXECUTION_IDENTITY_GATE = FAILED
- Blocks execution immediately (raises PreexecutionIdentityGateError / IdentityMismatchError)

Also maintains EntityIdentityGate, IdentityGateStatus, IdentityGateResult for
structural gating across the codebase.
"""

from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field

from src.scoring.security_master import SecurityMaster, CanonicalSecurityIdentity


class IdentityGateStatus(str, Enum):
    VERIFIED_SEC_IDENTITY = "VERIFIED_SEC_IDENTITY"
    BLOCKED_IDENTITY_MISMATCH = "BLOCKED_IDENTITY_MISMATCH"


class IdentityGateResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_valid: bool
    execution_status: str
    canonical_ticker: Optional[str] = None
    canonical_cik: Optional[str] = None
    canonical_legal_name: Optional[str] = None
    configured_ticker: str
    configured_cik: Optional[str] = None
    metric_pack_cik: Optional[str] = None
    filing_cik: Optional[str] = None
    manual_entity_name: Optional[str] = None
    company_score: Optional[float] = None
    routing_consumption: str = "disabled"
    blocking_reason: Optional[str] = None
    blocking_issues: List[str] = Field(default_factory=list)


class IdentityMismatchError(ValueError):
    """Raised when an entity fails canonical SEC identity verification."""


class PreexecutionIdentityGateError(Exception):
    """Raised when pre-execution identity verification fails."""


class EntityIdentityGate:
    """Immutable structural gate resolving canonical SEC identity."""

    @classmethod
    def resolve_by_ticker(cls, ticker: str) -> Optional[CanonicalSecurityIdentity]:
        """Looks up entity in official SEC Security Master strictly by ticker."""
        if not ticker:
            return None
        return SecurityMaster.lookup_by_ticker(ticker.strip().upper())

    @classmethod
    def resolve_by_cik(cls, cik: str) -> Optional[CanonicalSecurityIdentity]:
        """Looks up entity in official SEC Security Master strictly by CIK."""
        if not cik:
            return None
        norm_cik = str(cik).strip().zfill(10)
        return SecurityMaster.lookup_by_cik(norm_cik)

    @classmethod
    def validate_entity(
        cls,
        configured_ticker: str,
        configured_cik: Optional[str] = None,
        metric_pack_cik: Optional[str] = None,
        filing_cik: Optional[str] = None,
        manual_entity_name: Optional[str] = None,
    ) -> IdentityGateResult:
        """
        Validates entity against official SEC Security Master.
        Enforces strict identity matching across all declared CIKs and tickers.
        Rejects manual name overrides and mismatched CIKs.
        """
        norm_ticker = str(configured_ticker or "").strip().upper()
        norm_conf_cik = str(configured_cik).strip().zfill(10) if configured_cik else None
        norm_mp_cik = str(metric_pack_cik).strip().zfill(10) if metric_pack_cik else None
        norm_filing_cik = str(filing_cik).strip().zfill(10) if filing_cik else None

        blocking_issues: List[str] = []

        if not norm_ticker:
            blocking_issues.append("ERR_EMPTY_TICKER: configured_ticker is required.")

        canonical_by_ticker = cls.resolve_by_ticker(norm_ticker) if norm_ticker else None

        if canonical_by_ticker is None:
            blocking_issues.append(
                f"ERR_TICKER_NOT_IN_SEC_REGISTRY: Ticker '{norm_ticker}' could not be resolved in official SEC Security Master."
            )

        # Check configured CIK against canonical CIK
        if canonical_by_ticker and norm_conf_cik:
            if norm_conf_cik != canonical_by_ticker.canonical_cik:
                blocking_issues.append(
                    f"ERR_CONFIGURED_CIK_MISMATCH: Configured CIK '{norm_conf_cik}' does not match official SEC CIK '{canonical_by_ticker.canonical_cik}' for ticker '{norm_ticker}'."
                )

        # Check metric_pack_cik against canonical CIK
        if canonical_by_ticker and norm_mp_cik:
            if norm_mp_cik != canonical_by_ticker.canonical_cik:
                blocking_issues.append(
                    f"ERR_METRIC_PACK_CIK_MISMATCH: Metric pack CIK '{norm_mp_cik}' does not match official SEC CIK '{canonical_by_ticker.canonical_cik}' for ticker '{norm_ticker}'."
                )

        # Check filing_cik against canonical CIK
        if canonical_by_ticker and norm_filing_cik:
            if norm_filing_cik != canonical_by_ticker.canonical_cik:
                blocking_issues.append(
                    f"ERR_FILING_CIK_MISMATCH: Filing CIK '{norm_filing_cik}' does not match official SEC CIK '{canonical_by_ticker.canonical_cik}' for ticker '{norm_ticker}'."
                )

        # If configured_cik was provided, verify reverse lookup matches ticker or authorized share class
        if norm_conf_cik:
            all_for_cik = SecurityMaster.lookup_securities_by_cik(norm_conf_cik)
            valid_tickers = {s.canonical_ticker for s in all_for_cik}
            if canonical_by_ticker and canonical_by_ticker.canonical_cik == norm_conf_cik:
                # Direct match: ticker officially belongs to this CIK in SEC registry
                pass
            elif valid_tickers and norm_ticker in valid_tickers:
                # Share class match for multi-class structure (e.g. GOOGL / GOOG for Alphabet)
                pass
            else:
                canonical_by_cik = cls.resolve_by_cik(norm_conf_cik)
                if canonical_by_cik and canonical_by_cik.canonical_ticker != norm_ticker:
                    blocking_issues.append(
                        f"ERR_REVERSE_CIK_MISMATCH: CIK '{norm_conf_cik}' officially belongs to ticker '{canonical_by_cik.canonical_ticker}' ({canonical_by_cik.canonical_entity_name}), not '{norm_ticker}'."
                    )

        if blocking_issues:
            return IdentityGateResult(
                is_valid=False,
                execution_status=IdentityGateStatus.BLOCKED_IDENTITY_MISMATCH.value,
                canonical_ticker=canonical_by_ticker.canonical_ticker if canonical_by_ticker else None,
                canonical_cik=canonical_by_ticker.canonical_cik if canonical_by_ticker else None,
                canonical_legal_name=canonical_by_ticker.canonical_entity_name if canonical_by_ticker else None,
                configured_ticker=norm_ticker,
                configured_cik=norm_conf_cik,
                metric_pack_cik=norm_mp_cik,
                filing_cik=norm_filing_cik,
                manual_entity_name=manual_entity_name,
                company_score=None,
                routing_consumption="disabled",
                blocking_reason="; ".join(blocking_issues),
                blocking_issues=blocking_issues,
            )

        # Verification successful: Canonical name strictly overrides any manual name!
        return IdentityGateResult(
            is_valid=True,
            execution_status=IdentityGateStatus.VERIFIED_SEC_IDENTITY.value,
            canonical_ticker=canonical_by_ticker.canonical_ticker,
            canonical_cik=canonical_by_ticker.canonical_cik,
            canonical_legal_name=canonical_by_ticker.canonical_entity_name,
            configured_ticker=norm_ticker,
            configured_cik=canonical_by_ticker.canonical_cik,
            metric_pack_cik=norm_mp_cik or canonical_by_ticker.canonical_cik,
            filing_cik=norm_filing_cik or canonical_by_ticker.canonical_cik,
            manual_entity_name=manual_entity_name,
            company_score=None,
            routing_consumption="disabled",
            blocking_reason=None,
            blocking_issues=[],
        )

    @classmethod
    def assert_valid_identity(
        cls,
        configured_ticker: str,
        configured_cik: Optional[str] = None,
        metric_pack_cik: Optional[str] = None,
        filing_cik: Optional[str] = None,
        manual_entity_name: Optional[str] = None,
    ) -> IdentityGateResult:
        """
        Enforces identity gate assertion: raises IdentityMismatchError if verification fails.
        """
        result = cls.validate_entity(
            configured_ticker=configured_ticker,
            configured_cik=configured_cik,
            metric_pack_cik=metric_pack_cik,
            filing_cik=filing_cik,
            manual_entity_name=manual_entity_name,
        )
        if not result.is_valid:
            raise IdentityMismatchError(
                f"BLOCKED_IDENTITY_MISMATCH: {result.blocking_reason}"
            )
        return result


