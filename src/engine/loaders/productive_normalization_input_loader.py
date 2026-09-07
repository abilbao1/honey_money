import os
import json
import hashlib
import re
from typing import Dict, Any, Optional, List

from src.engine.contracts.productive_fcff_normalization import (
    ProductiveNormalizationValidatedInput,
    ProductiveFcffNormalizationPolicy,
)
from src.engine.contracts.historical_fcff import HistoricalFcffSeries
from src.engine.contracts.fcff_normalization_assessment import FcffNormalizationMethodAssessment
from src.engine.contracts.fcff_methodological_certification_v2 import FcffMethodologicalCertificationV2
from src.engine.security_master import SecurityMaster


class ProductiveNormalizationInputLoader:
    def __init__(self, base_dir: Optional[str] = None):
        self.base_dir = base_dir or os.path.dirname(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        )

    def check_revocation(self, source_run_id: str) -> None:
        """
        Verifies that source run has not been revoked.
        """
        run_dir = os.path.join(self.base_dir, "data", "runs", source_run_id)
        if not os.path.exists(run_dir):
            return

        for fname in os.listdir(run_dir):
            if fname.endswith("_revocation.json"):
                fpath = os.path.join(run_dir, fname)
                try:
                    with open(fpath, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if data.get("status") == "REVOKED":
                        raise ValueError(
                            f"ERR_REVOKED_SOURCE_RUN: Source run '{source_run_id}' has been REVOKED ({fpath})."
                        )
                except json.JSONDecodeError:
                    pass

    @staticmethod
    def _validate_hash_format(hash_str: str, label: str) -> None:
        if not hash_str or hash_str.lower() in ("dummy", "test", "fake", "none"):
            raise ValueError(f"ERR_INVALID_OR_DUMMY_HASH: {label} has dummy or empty hash '{hash_str}'.")
        if len(hash_str) != 64 or not re.fullmatch(r"[0-9a-fA-F]{64}", hash_str):
            raise ValueError(f"ERR_INVALID_OR_DUMMY_HASH: {label} has invalid hex hash length/format '{hash_str}'.")

    def load_and_validate(
        self,
        ticker: str,
        cik: str,
        p2c_path: str,
        p3a_path: str,
        policy: ProductiveFcffNormalizationPolicy,
        source_phase2c_run_id: str,
        source_phase3a_run_id: str,
        expected_phase2c_physical_hash: Optional[str] = None,
        expected_phase2c_canonical_hash: Optional[str] = None,
        expected_phase3a_physical_hash: Optional[str] = None,
        expected_phase3a_canonical_hash: Optional[str] = None,
        source_certification_v2_path: Optional[str] = None,
        source_certification_v2_run_id: Optional[str] = None,
        expected_certification_v2_physical_hash: Optional[str] = None,
        expected_certification_v2_canonical_hash: Optional[str] = None,
    ) -> ProductiveNormalizationValidatedInput:
        """
        Loads and performs strict physical and canonical hash verification,
        identity reconciliation, source coherence, and optional certification v2 integration.
        """
        # 1. Reject revoked runs
        self.check_revocation(source_phase2c_run_id)
        self.check_revocation(source_phase3a_run_id)

        # 2. Check path existence
        if not os.path.isabs(p2c_path):
            p2c_path = os.path.join(self.base_dir, p2c_path)
        if not os.path.isabs(p3a_path):
            p3a_path = os.path.join(self.base_dir, p3a_path)

        if not os.path.exists(p2c_path):
            raise FileNotFoundError(f"ERR_PHASE2C_NOT_FOUND: Missing Phase 2C artifact at {p2c_path}")
        if not os.path.exists(p3a_path):
            raise FileNotFoundError(f"ERR_PHASE3A_NOT_FOUND: Missing Phase 3A artifact at {p3a_path}")

        # 3. Physical SHA-256 verification for Phase 2C
        with open(p2c_path, "rb") as f:
            p2c_bytes = f.read()
        p2c_phys_hash = hashlib.sha256(p2c_bytes).hexdigest()

        if expected_phase2c_physical_hash is not None:
            self._validate_hash_format(expected_phase2c_physical_hash, "expected_phase2c_physical_hash")
            if p2c_phys_hash != expected_phase2c_physical_hash:
                raise ValueError(
                    f"ERR_PHASE2C_PHYSICAL_HASH_MISMATCH: Computed {p2c_phys_hash}, expected {expected_phase2c_physical_hash}"
                )

        # 4. Physical SHA-256 verification for Phase 3A
        with open(p3a_path, "rb") as f:
            p3a_bytes = f.read()
        p3a_phys_hash = hashlib.sha256(p3a_bytes).hexdigest()

        if expected_phase3a_physical_hash is not None:
            self._validate_hash_format(expected_phase3a_physical_hash, "expected_phase3a_physical_hash")
            if p3a_phys_hash != expected_phase3a_physical_hash:
                raise ValueError(
                    f"ERR_PHASE3A_PHYSICAL_HASH_MISMATCH: Computed {p3a_phys_hash}, expected {expected_phase3a_physical_hash}"
                )

        # 5. Load and parse Pydantic models
        p2c_series = HistoricalFcffSeries(**json.loads(p2c_bytes.decode("utf-8")))
        p3a_assessment = FcffNormalizationMethodAssessment(**json.loads(p3a_bytes.decode("utf-8")))

        # 6. Canonical hash verification for Phase 2C
        p2c_canon_hash = p2c_series.compute_canonical_content_hash()
        if expected_phase2c_canonical_hash is not None:
            self._validate_hash_format(expected_phase2c_canonical_hash, "expected_phase2c_canonical_hash")
            if p2c_canon_hash != expected_phase2c_canonical_hash:
                raise ValueError(
                    f"ERR_PHASE2C_CANONICAL_HASH_MISMATCH: Computed {p2c_canon_hash}, expected {expected_phase2c_canonical_hash}"
                )

        # 7. Canonical hash verification for Phase 3A
        p3a_canon_hash = p3a_assessment.compute_canonical_content_hash()
        if expected_phase3a_canonical_hash is not None:
            self._validate_hash_format(expected_phase3a_canonical_hash, "expected_phase3a_canonical_hash")
            if p3a_canon_hash != expected_phase3a_canonical_hash:
                raise ValueError(
                    f"ERR_PHASE3A_CANONICAL_HASH_MISMATCH: Computed {p3a_canon_hash}, expected {expected_phase3a_canonical_hash}"
                )

        # 8. Identity and entity reconciliation
        sec_identity = SecurityMaster.lookup_by_ticker(ticker)
        canonical_name = sec_identity.canonical_entity_name if sec_identity else p2c_series.ticker

        id_mismatches = []
        if p2c_series.ticker != ticker:
            id_mismatches.append(f"Phase 2C ticker '{p2c_series.ticker}' != expected '{ticker}'")
        if p3a_assessment.ticker != ticker:
            id_mismatches.append(f"Phase 3A ticker '{p3a_assessment.ticker}' != expected '{ticker}'")
        if p2c_series.cik != cik:
            id_mismatches.append(f"Phase 2C CIK '{p2c_series.cik}' != expected '{cik}'")
        if p3a_assessment.cik != cik:
            id_mismatches.append(f"Phase 3A CIK '{p3a_assessment.cik}' != expected '{cik}'")

        # 9. Source coherence: Phase 2C and Phase 3A must reference the same upstream source contract
        if p2c_series.upstream_artifact_hash != p3a_assessment.source_historical_contract_hash:
            id_mismatches.append(
                f"Source contract hash mismatch: Phase 2C ({p2c_series.upstream_artifact_hash}) != "
                f"Phase 3A ({p3a_assessment.source_historical_contract_hash})"
            )

        # 10. Optional certification v2 loading and verification
        cert_v2_obj = None
        cert_v2_rel = None
        cert_v2_phys = None
        cert_v2_canon = None
        cert_v2_verif_status = None

        if source_certification_v2_path is not None:
            if source_certification_v2_run_id:
                self.check_revocation(source_certification_v2_run_id)

            abs_cert_path = (
                source_certification_v2_path
                if os.path.isabs(source_certification_v2_path)
                else os.path.join(self.base_dir, source_certification_v2_path)
            )
            if not os.path.exists(abs_cert_path):
                raise FileNotFoundError(f"ERR_CERTIFICATION_V2_NOT_FOUND: Missing certification at {abs_cert_path}")

            with open(abs_cert_path, "rb") as f:
                cert_bytes = f.read()
            cert_v2_phys = hashlib.sha256(cert_bytes).hexdigest()

            if expected_certification_v2_physical_hash is not None:
                self._validate_hash_format(expected_certification_v2_physical_hash, "expected_certification_v2_physical_hash")
                if cert_v2_phys != expected_certification_v2_physical_hash:
                    raise ValueError(
                        f"ERR_CERTIFICATION_V2_PHYSICAL_HASH_MISMATCH: Computed {cert_v2_phys}, expected {expected_certification_v2_physical_hash}"
                    )

            cert_v2_obj = FcffMethodologicalCertificationV2(**json.loads(cert_bytes.decode("utf-8")))
            cert_v2_canon = cert_v2_obj.compute_canonical_content_hash()

            if expected_certification_v2_canonical_hash is not None:
                self._validate_hash_format(expected_certification_v2_canonical_hash, "expected_certification_v2_canonical_hash")
                if cert_v2_canon != expected_certification_v2_canonical_hash:
                    raise ValueError(
                        f"ERR_CERTIFICATION_V2_CANONICAL_HASH_MISMATCH: Computed {cert_v2_canon}, expected {expected_certification_v2_canonical_hash}"
                    )

            if cert_v2_obj.ticker != ticker:
                id_mismatches.append(f"Certification V2 ticker '{cert_v2_obj.ticker}' != expected '{ticker}'")
            if cert_v2_obj.cik != cik:
                id_mismatches.append(f"Certification V2 CIK '{cert_v2_obj.cik}' != expected '{cik}'")

            cert_v2_rel = os.path.relpath(abs_cert_path, self.base_dir)
            cert_v2_verif_status = "VERIFIED"

        if id_mismatches:
            reconcil_status = "IDENTITY_MISMATCH"
        else:
            reconcil_status = "EXACT_MATCH"

        # 11. Extract currency from upstream financial contract
        currency = "USD"
        up_path = p2c_series.upstream_artifact_reference
        if up_path and os.path.exists(up_path):
            try:
                with open(up_path, "r", encoding="utf-8") as f:
                    up_data = json.load(f)
                periods = up_data.get("annual_periods", [])
                if periods:
                    first_cfo = periods[0].get("metrics", {}).get("cfo", {})
                    if isinstance(first_cfo, dict) and first_cfo.get("unit"):
                        currency = first_cfo.get("unit")
            except Exception:
                currency = "USD"

        return ProductiveNormalizationValidatedInput(
            ticker=ticker,
            cik=cik,
            legal_name=canonical_name,
            currency=currency,
            p2c_series=p2c_series,
            p2c_artifact_reference=os.path.relpath(p2c_path, self.base_dir),
            p2c_artifact_physical_hash=p2c_phys_hash,
            p2c_canonical_hash=p2c_canon_hash,
            p3a_assessment=p3a_assessment,
            p3a_assessment_reference=os.path.relpath(p3a_path, self.base_dir),
            p3a_assessment_physical_hash=p3a_phys_hash,
            p3a_canonical_hash=p3a_canon_hash,
            source_phase2c_run_id=source_phase2c_run_id,
            source_phase3a_run_id=source_phase3a_run_id,
            source_reconciliation_status=reconcil_status,
            policy=policy,
            methodological_certification_v2=cert_v2_obj,
            certification_reference=cert_v2_rel,
            certification_filesystem_sha256=cert_v2_phys,
            certification_canonical_hash=cert_v2_canon,
            certification_verification_status=cert_v2_verif_status,
        )
