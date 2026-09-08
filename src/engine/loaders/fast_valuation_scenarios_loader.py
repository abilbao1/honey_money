"""Fast Valuation Scenarios Loader v1 (Block 4).

Loads and strictly validates:
- Fast Valuation Base artifact (Block 1).
- Fast WACC Assessment artifact (Block 2).
- Fast Projection & Terminal Value Assessment artifact (Block 3).
- SecurityMaster identity consistency (ticker, CIK, legal name).
- Cross-block relationship checks:
  * foundation.ticker == wacc.ticker == projection.ticker
  * foundation.cik == wacc.cik == projection.cik
  * foundation.legal_name == wacc.legal_name == projection.legal_name
  * foundation.currency == projection.currency
  * foundation.authorization_status == FAST_VALUATION_BASE_AUTHORIZED
  * wacc.wacc_status in [VALID, PROVISIONAL, INSUFFICIENT_DATA] (INVALID raises ValueError)
- Physical SHA-256 and canonical hash integrity across all three source blocks.
- Absence of revocations in upstream runs.
"""

import os
import json
import hashlib
from typing import Dict, Any, Optional
from pydantic import BaseModel, ConfigDict

from src.engine.contracts.fast_valuation_scenarios import (
    FastValuationScenariosManifestEntity,
)
from src.engine.contracts.fast_valuation_foundation import (
    FastValuationBase,
    FastValuationBaseAuthorizationStatusEnum,
)
from src.engine.contracts.fast_wacc import (
    FastWaccAssessment,
    FastWaccStatusEnum,
)
from src.engine.contracts.fast_projection_terminal import (
    FastProjectionTerminalAssessment,
)
from src.engine.security_master import SecurityMaster


class FastValuationScenariosEntityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    currency: str

    fast_valuation_base: FastValuationBase
    fast_valuation_base_reference: str
    fast_valuation_base_filesystem_sha256: str
    fast_valuation_base_canonical_hash: str

    fast_wacc: FastWaccAssessment
    fast_wacc_reference: str
    fast_wacc_filesystem_sha256: str
    fast_wacc_canonical_hash: str

    fast_projection: FastProjectionTerminalAssessment
    fast_projection_reference: str
    fast_projection_filesystem_sha256: str
    fast_projection_canonical_hash: str


class FastValuationScenariosLoader:
    def __init__(self, base_dir: str):
        self.base_dir = os.path.abspath(base_dir)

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
        entity_manifest: FastValuationScenariosManifestEntity,
    ) -> FastValuationScenariosEntityInput:
        """Loads and strictly validates base, WACC, and projection inputs."""
        resolved_base_path = self._resolve_path(entity_manifest.fast_valuation_base_reference)
        resolved_wacc_path = self._resolve_path(entity_manifest.fast_wacc_reference)
        resolved_proj_path = self._resolve_path(entity_manifest.fast_projection_reference)

        # 1. Check revocations
        self._check_revocation(resolved_base_path)
        self._check_revocation(resolved_wacc_path)
        self._check_revocation(resolved_proj_path)

        # 2. Filesystem hash validation
        actual_base_sha = self._compute_file_sha256(resolved_base_path)
        if actual_base_sha != entity_manifest.fast_valuation_base_filesystem_sha256:
            raise ValueError(
                f"Fast valuation base filesystem hash mismatch for {entity_manifest.ticker}: "
                f"{actual_base_sha} != {entity_manifest.fast_valuation_base_filesystem_sha256}"
            )

        actual_wacc_sha = self._compute_file_sha256(resolved_wacc_path)
        if actual_wacc_sha != entity_manifest.fast_wacc_filesystem_sha256:
            raise ValueError(
                f"Fast WACC filesystem hash mismatch for {entity_manifest.ticker}: "
                f"{actual_wacc_sha} != {entity_manifest.fast_wacc_filesystem_sha256}"
            )

        actual_proj_sha = self._compute_file_sha256(resolved_proj_path)
        if actual_proj_sha != entity_manifest.fast_projection_filesystem_sha256:
            raise ValueError(
                f"Fast projection filesystem hash mismatch for {entity_manifest.ticker}: "
                f"{actual_proj_sha} != {entity_manifest.fast_projection_filesystem_sha256}"
            )

        # 3. Load JSON and parse models
        with open(resolved_base_path, "r", encoding="utf-8") as f:
            base_data = json.load(f)
        base = FastValuationBase(**base_data)

        with open(resolved_wacc_path, "r", encoding="utf-8") as f:
            wacc_data = json.load(f)
        wacc = FastWaccAssessment(**wacc_data)

        with open(resolved_proj_path, "r", encoding="utf-8") as f:
            proj_data = json.load(f)
        proj = FastProjectionTerminalAssessment(**proj_data)

        # 4. Canonical content hash verification
        if not base.verify_content_hash():
            raise ValueError(
                f"Fast valuation base canonical hash verification failed for {entity_manifest.ticker}"
            )
        if base.artifact_content_hash != entity_manifest.fast_valuation_base_canonical_hash:
            raise ValueError(
                f"Fast valuation base canonical hash mismatch for {entity_manifest.ticker}: "
                f"{base.artifact_content_hash} != {entity_manifest.fast_valuation_base_canonical_hash}"
            )

        if not wacc.verify_content_hash():
            raise ValueError(
                f"Fast WACC canonical hash verification failed for {entity_manifest.ticker}"
            )
        if wacc.artifact_content_hash != entity_manifest.fast_wacc_canonical_hash:
            raise ValueError(
                f"Fast WACC canonical hash mismatch for {entity_manifest.ticker}: "
                f"{wacc.artifact_content_hash} != {entity_manifest.fast_wacc_canonical_hash}"
            )

        if not proj.verify_content_hash():
            raise ValueError(
                f"Fast projection canonical hash verification failed for {entity_manifest.ticker}"
            )
        if proj.artifact_content_hash != entity_manifest.fast_projection_canonical_hash:
            raise ValueError(
                f"Fast projection canonical hash mismatch for {entity_manifest.ticker}: "
                f"{proj.artifact_content_hash} != {entity_manifest.fast_projection_canonical_hash}"
            )

        # 5. SecurityMaster verification
        sec = SecurityMaster.lookup_by_ticker(entity_manifest.ticker)
        if not sec:
            raise ValueError(f"Entity {entity_manifest.ticker} not found in SecurityMaster")

        if sec.canonical_cik.zfill(10) != entity_manifest.cik.zfill(10):
            raise ValueError(
                f"SecurityMaster CIK mismatch for {entity_manifest.ticker}: "
                f"{sec.canonical_cik} != {entity_manifest.cik}"
            )

        # 6. Upstream relationship verification (Foundation vs WACC vs Projection vs SecurityMaster)
        tickers = {entity_manifest.ticker, base.ticker, wacc.ticker, proj.ticker}
        if len(tickers) != 1:
            raise ValueError(f"Ticker mismatch across inputs for {entity_manifest.ticker}: {tickers}")

        ciks = {entity_manifest.cik.zfill(10), base.cik.zfill(10), wacc.cik.zfill(10), proj.cik.zfill(10), sec.canonical_cik.zfill(10)}
        if len(ciks) != 1:
            raise ValueError(f"CIK mismatch across inputs for {entity_manifest.ticker}: {ciks}")

        legal_names = {sec.canonical_entity_name, base.legal_name, wacc.legal_name, proj.legal_name}
        if len(legal_names) != 1:
            raise ValueError(f"Legal name mismatch across inputs for {entity_manifest.ticker}: {legal_names}")

        # Currency check
        if base.currency != proj.currency:
            raise ValueError(
                f"Currency mismatch between base and projection for {entity_manifest.ticker}: "
                f"{base.currency} != {proj.currency}"
            )

        # 7. Authorization status check
        if base.authorization_status != FastValuationBaseAuthorizationStatusEnum.FAST_VALUATION_BASE_AUTHORIZED:
            raise ValueError(
                f"Foundation base not authorized for {entity_manifest.ticker}: {base.authorization_status}"
            )

        # 8. WACC status check: must be VALID, PROVISIONAL, or INSUFFICIENT_DATA; INVALID is strictly rejected
        if wacc.wacc_status == FastWaccStatusEnum.INVALID:
            raise ValueError(
                f"Fast WACC for {entity_manifest.ticker} is INVALID; cannot proceed with scenario evaluation"
            )
        if wacc.wacc_status not in [
            FastWaccStatusEnum.VALID,
            FastWaccStatusEnum.PROVISIONAL,
            FastWaccStatusEnum.INSUFFICIENT_DATA,
        ]:
            raise ValueError(f"Unsupported WACC status: {wacc.wacc_status}")

        return FastValuationScenariosEntityInput(
            ticker=entity_manifest.ticker,
            cik=entity_manifest.cik,
            legal_name=sec.canonical_entity_name,
            currency=base.currency,
            fast_valuation_base=base,
            fast_valuation_base_reference=entity_manifest.fast_valuation_base_reference,
            fast_valuation_base_filesystem_sha256=entity_manifest.fast_valuation_base_filesystem_sha256,
            fast_valuation_base_canonical_hash=entity_manifest.fast_valuation_base_canonical_hash,
            fast_wacc=wacc,
            fast_wacc_reference=entity_manifest.fast_wacc_reference,
            fast_wacc_filesystem_sha256=entity_manifest.fast_wacc_filesystem_sha256,
            fast_wacc_canonical_hash=entity_manifest.fast_wacc_canonical_hash,
            fast_projection=proj,
            fast_projection_reference=entity_manifest.fast_projection_reference,
            fast_projection_filesystem_sha256=entity_manifest.fast_projection_filesystem_sha256,
            fast_projection_canonical_hash=entity_manifest.fast_projection_canonical_hash,
        )
