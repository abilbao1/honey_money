"""Loader for Valuation FCFF Input Candidate v1.

Loads and validates upstream productive normalizations and methodological
certifications driven strictly by manifest references and policy rules.
"""

import os
import json
import hashlib
from typing import Optional, List, Tuple

from src.engine.contracts.valuation_fcff_input_candidate import (
    ValuationFcffCandidateValidatedInput,
    ValuationFcffInputCandidatePolicyV1,
    ValuationCandidateInvalidSourceError,
    ValuationCandidateBlockedError,
    MethodologicalCertificationStatusEnum,
)
from src.engine.contracts.productive_fcff_normalization import ProductiveFcffNormalization
from src.engine.contracts.fcff_methodological_certification_v2 import FcffMethodologicalCertificationV2
from src.engine.security_master import SecurityMaster


class ValuationFcffCandidateInputLoader:
    """Loads and validates candidate inputs from upstream runs."""

    def __init__(self, base_dir: str, policy: ValuationFcffInputCandidatePolicyV1):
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
        # Check parent directories for any revocation artifact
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
                                    raise ValuationCandidateInvalidSourceError(
                                        f"REVOKED_RUN: Source run at {current} is marked REVOKED in {fname}"
                                    )
                        except (json.JSONDecodeError, OSError):
                            pass
            current = os.path.dirname(current)

    def _extract_run_id_from_path(self, filepath: str) -> str:
        """Extracts run_id from directory path like data/runs/<run_id>/..."""
        parts = os.path.normpath(filepath).split(os.sep)
        for i, part in enumerate(parts):
            if part == "runs" and i + 1 < len(parts):
                return parts[i + 1]
        return ""

    def load_and_validate(
        self,
        productive_normalization_reference: str,
        expected_productive_filesystem_sha256: str,
        expected_productive_canonical_hash: str,
        methodological_certification_reference: str,
        expected_certification_filesystem_sha256: str,
        expected_certification_canonical_hash: str,
        expected_productive_run_id: Optional[str] = None,
        expected_certification_run_id: Optional[str] = None,
    ) -> ValuationFcffCandidateValidatedInput:
        """Loads and strictly validates both artifacts and their bidirectional integrity."""
        resolved_norm_path = self._resolve_path(productive_normalization_reference)
        resolved_cert_path = self._resolve_path(methodological_certification_reference)

        # 1. Check for revocations in either run
        self._check_revocation(resolved_norm_path)
        self._check_revocation(resolved_cert_path)

        if not os.path.exists(resolved_norm_path):
            raise ValuationCandidateInvalidSourceError(
                f"Productive normalization file not found: {resolved_norm_path}"
            )
        if not os.path.exists(resolved_cert_path):
            raise ValuationCandidateInvalidSourceError(
                f"Methodological certification file not found: {resolved_cert_path}"
            )

        # 2. Filesystem hash validation
        actual_norm_fs_hash = self._compute_file_sha256(resolved_norm_path)
        if actual_norm_fs_hash != expected_productive_filesystem_sha256:
            raise ValuationCandidateInvalidSourceError(
                f"Productive normalization filesystem hash mismatch: {actual_norm_fs_hash} != {expected_productive_filesystem_sha256}"
            )

        actual_cert_fs_hash = self._compute_file_sha256(resolved_cert_path)
        if actual_cert_fs_hash != expected_certification_filesystem_sha256:
            raise ValuationCandidateInvalidSourceError(
                f"Methodological certification filesystem hash mismatch: {actual_cert_fs_hash} != {expected_certification_filesystem_sha256}"
            )

        # 3. Parse JSON contents
        with open(resolved_norm_path, "r", encoding="utf-8") as nf:
            norm_raw = json.load(nf)
        with open(resolved_cert_path, "r", encoding="utf-8") as cf:
            cert_raw = json.load(cf)

        # 4. Canonical content hash validation
        norm = ProductiveFcffNormalization(**norm_raw)
        cert = FcffMethodologicalCertificationV2(**cert_raw)

        if norm.artifact_content_hash != expected_productive_canonical_hash:
            raise ValuationCandidateInvalidSourceError(
                f"Productive normalization canonical hash mismatch: {norm.artifact_content_hash} != {expected_productive_canonical_hash}"
            )
        raw_norm_copy = dict(norm_raw)
        raw_norm_copy["artifact_content_hash"] = None
        recomputed_norm_hash = hashlib.sha256(
            json.dumps(raw_norm_copy, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        if recomputed_norm_hash != norm.artifact_content_hash:
            raise ValuationCandidateInvalidSourceError("Productive normalization internal canonical hash verification failed.")

        if cert.artifact_content_hash != expected_certification_canonical_hash:
            raise ValuationCandidateInvalidSourceError(
                f"Methodological certification canonical hash mismatch: {cert.artifact_content_hash} != {expected_certification_canonical_hash}"
            )
        raw_cert_copy = dict(cert_raw)
        raw_cert_copy["artifact_content_hash"] = None
        recomputed_cert_hash = hashlib.sha256(
            json.dumps(raw_cert_copy, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        if recomputed_cert_hash != cert.artifact_content_hash:
            raise ValuationCandidateInvalidSourceError("Methodological certification internal canonical hash verification failed.")

        # 5. Check methodological eligibility & productive FCFF presence
        if norm.methodological_eligibility.value not in self.policy.accepted_methodological_eligibility_statuses:
            raise ValuationCandidateBlockedError(
                f"Methodological eligibility is {norm.methodological_eligibility.value}, not accepted in policy."
            )
        if norm.productive_normalized_fcff is None:
            raise ValuationCandidateBlockedError(
                "Productive normalized FCFF is None (fail-safe or blocked normalization)."
            )

        # 5. Check run IDs against manifest if specified
        norm_run_id = self._extract_run_id_from_path(resolved_norm_path)
        cert_run_id = self._extract_run_id_from_path(resolved_cert_path)

        if expected_productive_run_id and norm_run_id != expected_productive_run_id:
            raise ValuationCandidateInvalidSourceError(
                f"Productive normalization run_id mismatch: {norm_run_id} != {expected_productive_run_id}"
            )
        if expected_certification_run_id and cert_run_id != expected_certification_run_id:
            raise ValuationCandidateInvalidSourceError(
                f"Methodological certification run_id mismatch: {cert_run_id} != {expected_certification_run_id}"
            )

        # 6. Identity verification against SecurityMaster and cross-artifact consistency
        sec = SecurityMaster.lookup_by_ticker(norm.ticker)
        if not sec:
            raise ValuationCandidateInvalidSourceError(f"SecurityMaster entry not found for ticker {norm.ticker}")
        if norm.cik != sec.canonical_cik or norm.legal_name != sec.canonical_entity_name:
            raise ValuationCandidateInvalidSourceError(
                f"SecurityMaster identity mismatch for {norm.ticker}: norm=({norm.cik}, {norm.legal_name}) vs sec=({sec.canonical_cik}, {sec.canonical_entity_name})"
            )
        if cert.ticker != norm.ticker or cert.cik != norm.cik or cert.legal_name != norm.legal_name:
            raise ValuationCandidateInvalidSourceError(
                f"Identity mismatch between normalization and certification: ({norm.ticker}, {norm.cik}) vs ({cert.ticker}, {cert.cik})"
            )

        # 7. Exact linkage verification between Normalization and Certification
        norm_cert_ref = getattr(norm, "source_certification_v2_reference", None)
        if not norm_cert_ref:
            raise ValuationCandidateInvalidSourceError("Normalization lacks source_certification_v2_reference.")

        if os.path.normpath(norm_cert_ref) != os.path.normpath(methodological_certification_reference):
            raise ValuationCandidateInvalidSourceError(
                f"Normalization upstream certification reference mismatch: {os.path.normpath(norm_cert_ref)} != {os.path.normpath(methodological_certification_reference)}"
            )

        norm_cert_fs_hash = getattr(norm, "source_certification_v2_hash", None)
        if norm_cert_fs_hash != actual_cert_fs_hash:
            raise ValuationCandidateInvalidSourceError(
                f"Normalization upstream certification filesystem hash mismatch: {norm_cert_fs_hash} != {actual_cert_fs_hash}"
            )

        norm_cert_canon_hash = getattr(norm, "source_certification_v2_canonical_hash", None)
        if norm_cert_canon_hash != cert.artifact_content_hash:
            raise ValuationCandidateInvalidSourceError(
                f"Normalization upstream certification canonical hash mismatch: {norm_cert_canon_hash} != {cert.artifact_content_hash}"
            )

        # 8. Check certification status compliance
        if cert.methodological_certification_status != MethodologicalCertificationStatusEnum.CERTIFIED:
            raise ValuationCandidateBlockedError(
                f"Certification status is {cert.methodological_certification_status.value}, not CERTIFIED."
            )
        if norm.certification_status != "CERTIFIED":
            raise ValuationCandidateBlockedError(
                f"Normalization certification_status is {norm.certification_status}, not CERTIFIED."
            )

        # 9. Check methodological eligibility & productive FCFF presence
        if norm.methodological_eligibility.value not in self.policy.accepted_methodological_eligibility_statuses:
            raise ValuationCandidateBlockedError(
                f"Methodological eligibility is {norm.methodological_eligibility.value}, not accepted in policy."
            )
        if norm.productive_normalized_fcff is None:
            raise ValuationCandidateBlockedError(
                "Productive normalized FCFF is None (fail-safe or blocked normalization)."
            )

        # 10. Check DCF isolation in source
        if norm.valuation_eligibility != "NOT_AUTHORIZED":
            raise ValuationCandidateInvalidSourceError(
                f"Source normalization valuation_eligibility must be NOT_AUTHORIZED, got {norm.valuation_eligibility}"
            )
        if norm.dcf_connection != "NOT_IMPLEMENTED":
            raise ValuationCandidateInvalidSourceError(
                f"Source normalization dcf_connection must be NOT_IMPLEMENTED, got {norm.dcf_connection}"
            )
        if cert.valuation_eligibility.value != "NOT_AUTHORIZED":
            raise ValuationCandidateInvalidSourceError(
                f"Source certification valuation_eligibility must be NOT_AUTHORIZED, got {cert.valuation_eligibility.value}"
            )

        return ValuationFcffCandidateValidatedInput(
            ticker=norm.ticker,
            cik=norm.cik,
            legal_name=norm.legal_name,
            productive_normalization=norm,
            methodological_certification=cert,
            source_productive_normalization_run_id=norm_run_id,
            source_productive_normalization_reference=productive_normalization_reference,
            source_productive_normalization_filesystem_sha256=actual_norm_fs_hash,
            source_productive_normalization_canonical_hash=norm.artifact_content_hash,
            source_methodological_certification_run_id=cert_run_id,
            source_methodological_certification_reference=methodological_certification_reference,
            source_methodological_certification_filesystem_sha256=actual_cert_fs_hash,
            source_methodological_certification_canonical_hash=cert.artifact_content_hash,
        )
