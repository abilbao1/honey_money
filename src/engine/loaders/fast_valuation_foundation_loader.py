"""Fast Valuation Foundation Loader v1 (Block 1).

Loads and validates upstream valuation candidates and historical financial series
for capital structure inventory. Validates physical file hashes, canonical content
hashes, SecurityMaster identity, and enforces strict revocation checks.
"""

import os
import json
import hashlib
from typing import Dict, Any, Optional
from pydantic import BaseModel, ConfigDict

from src.engine.contracts.fast_valuation_foundation import (
    FastValuationFoundationPolicyV1,
    FastValuationFoundationManifestEntity,
)
from src.engine.contracts.valuation_fcff_input_candidate import (
    ValuationFcffInputCandidate,
    ValuationInputCandidateStatusEnum,
    ValuationAuthorizationStatusEnum,
    DcfConnectionStatusEnum,
    MethodologicalCertificationStatusEnum,
)
from src.engine.security_master import SecurityMaster


class FastValuationFoundationEntityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    candidate: ValuationFcffInputCandidate
    candidate_filesystem_sha256: str
    candidate_canonical_hash: str
    financial_series_reference: str
    financial_series_filesystem_sha256: str
    latest_fiscal_year: int
    balance_sheet_date: str
    shares_date: str
    cash_metric: Dict[str, Any]
    total_debt_metric: Dict[str, Any]
    diluted_shares_metric: Dict[str, Any]


class FastValuationFoundationLoader:
    """Loads and validates candidate and financial series data for Fast Valuation Foundation."""

    def __init__(self, base_dir: str, policy: FastValuationFoundationPolicyV1):
        self.base_dir = base_dir
        self.policy = policy

    def _resolve_path(self, path: str) -> str:
        if os.path.isabs(path):
            return path
        return os.path.normpath(os.path.join(self.base_dir, path))

    def _compute_file_sha256(self, filepath: str) -> str:
        with open(filepath, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    def _check_revocation(self, filepath: str) -> None:
        """Checks whether the enclosing run directory contains a revocation artifact."""
        current = os.path.dirname(filepath)
        for _ in range(3):
            if os.path.exists(current):
                for fname in os.listdir(current):
                    if fname.endswith("revocation.json"):
                        rev_path = os.path.join(current, fname)
                        try:
                            with open(rev_path, "r", encoding="utf-8") as rf:
                                rdata = json.load(rf)
                                if rdata.get("status") == "REVOKED":
                                    raise ValueError(
                                        f"REVOKED_RUN: Source run at {current} is marked REVOKED in {fname}"
                                    )
                        except (json.JSONDecodeError, OSError):
                            pass
            current = os.path.dirname(current)

    def load_and_validate_entity(
        self,
        entity_manifest: FastValuationFoundationManifestEntity,
    ) -> FastValuationFoundationEntityInput:
        """Loads and strictly validates candidate and financial series for an entity."""
        resolved_cand_path = self._resolve_path(entity_manifest.candidate_reference)
        resolved_series_path = self._resolve_path(entity_manifest.financial_series_reference)

        # 1. Check revocations
        self._check_revocation(resolved_cand_path)
        self._check_revocation(resolved_series_path)

        if not os.path.exists(resolved_cand_path):
            raise FileNotFoundError(f"Candidate file not found: {resolved_cand_path}")
        if not os.path.exists(resolved_series_path):
            raise FileNotFoundError(f"Financial series file not found: {resolved_series_path}")

        # 2. Filesystem hash validation
        actual_cand_sha = self._compute_file_sha256(resolved_cand_path)
        if actual_cand_sha != entity_manifest.candidate_filesystem_sha256:
            raise ValueError(
                f"Candidate filesystem hash mismatch for {entity_manifest.ticker}: "
                f"{actual_cand_sha} != {entity_manifest.candidate_filesystem_sha256}"
            )

        actual_series_sha = self._compute_file_sha256(resolved_series_path)
        if actual_series_sha != entity_manifest.financial_series_filesystem_sha256:
            raise ValueError(
                f"Financial series filesystem hash mismatch for {entity_manifest.ticker}: "
                f"{actual_series_sha} != {entity_manifest.financial_series_filesystem_sha256}"
            )

        # 3. Load candidate and verify content
        with open(resolved_cand_path, "r", encoding="utf-8") as f:
            cand_data = json.load(f)

        candidate = ValuationFcffInputCandidate(**cand_data)

        if not candidate.verify_content_hash():
            raise ValueError(f"Candidate canonical hash verification failed for {candidate.ticker}")

        if candidate.artifact_content_hash != entity_manifest.candidate_canonical_hash:
            raise ValueError(
                f"Candidate canonical hash mismatch with manifest for {candidate.ticker}: "
                f"{candidate.artifact_content_hash} != {entity_manifest.candidate_canonical_hash}"
            )

        # Policy checks on candidate
        if candidate.valuation_input_candidate_status not in self.policy.accepted_candidate_statuses:
            raise ValueError(
                f"Candidate status {candidate.valuation_input_candidate_status} not accepted by policy"
            )

        if candidate.methodological_certification_status not in self.policy.accepted_certification_statuses:
            raise ValueError(
                f"Certification status {candidate.methodological_certification_status} not accepted by policy"
            )

        if candidate.valuation_input_role not in self.policy.accepted_valuation_input_roles:
            raise ValueError(
                f"Valuation input role {candidate.valuation_input_role} not accepted by policy"
            )

        if candidate.normalized_fcff is None:
            raise ValueError(f"Candidate normalized_fcff is None for {candidate.ticker}")

        # Invariant checks: candidate must be NOT_AUTHORIZED and NOT_IMPLEMENTED
        if candidate.valuation_authorization_status != ValuationAuthorizationStatusEnum.NOT_AUTHORIZED:
            raise ValueError(
                f"Source candidate has illegal valuation authorization status: {candidate.valuation_authorization_status}"
            )
        if candidate.dcf_connection_status != DcfConnectionStatusEnum.NOT_IMPLEMENTED:
            raise ValueError(
                f"Source candidate has illegal dcf connection status: {candidate.dcf_connection_status}"
            )

        # 4. Identity validation via SecurityMaster
        sec = SecurityMaster.lookup_by_ticker(candidate.ticker)
        if not sec:
            raise ValueError(f"SecurityMaster entry not found for ticker {candidate.ticker}")
        if candidate.cik.zfill(10) != sec.canonical_cik.zfill(10) or candidate.legal_name != sec.canonical_entity_name:
            raise ValueError(
                f"SecurityMaster identity mismatch for {candidate.ticker}: "
                f"candidate=({candidate.cik}, {candidate.legal_name}) vs "
                f"sec=({sec.canonical_cik}, {sec.canonical_entity_name})"
            )

        # 5. Load financial series and extract capital metrics
        with open(resolved_series_path, "r", encoding="utf-8") as f:
            series_data = json.load(f)

        annual_periods = series_data.get("annual_periods", [])
        if not annual_periods:
            raise ValueError(f"No annual periods found in financial series for {candidate.ticker}")

        latest_period = annual_periods[0]
        fiscal_year = latest_period.get("fiscal_year")
        period_end_date = latest_period.get("period_end_date", "")
        metrics = latest_period.get("metrics", {})

        cash_metric = metrics.get("cash_and_equivalents") or {}
        debt_metric = metrics.get("total_debt") or {}
        shares_metric = metrics.get("diluted_shares") or {}

        # Dates from observations if available
        cash_obs = cash_metric.get("observation_ref") or {}
        filed_date = cash_obs.get("filed_date") or period_end_date

        return FastValuationFoundationEntityInput(
            ticker=candidate.ticker,
            cik=candidate.cik,
            legal_name=candidate.legal_name,
            candidate=candidate,
            candidate_filesystem_sha256=actual_cand_sha,
            candidate_canonical_hash=candidate.artifact_content_hash,
            financial_series_reference=entity_manifest.financial_series_reference,
            financial_series_filesystem_sha256=actual_series_sha,
            latest_fiscal_year=fiscal_year,
            balance_sheet_date=period_end_date,
            shares_date=filed_date,
            cash_metric=cash_metric,
            total_debt_metric=debt_metric,
            diluted_shares_metric=shares_metric,
        )
