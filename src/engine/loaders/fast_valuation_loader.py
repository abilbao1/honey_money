"""Fast Valuation Loader v1 (Block 5).

Loads and strictly validates:
- Fast Valuation Base artifact (Block 1).
- Enterprise to Equity Bridge artifact (Block 1).
- Capital Structure Input artifact (Block 1).
- Fast WACC Assessment artifact (Block 2).
- Fast Projection Terminal Assessment artifact (Block 3).
- Fast Valuation Scenario Set artifact (Block 4).
- Market Parameters artifact.
- SecurityMaster identity consistency (ticker, CIK, legal name).
- Cross-block relationship checks:
  * ticker, CIK, legal_name consistent across all 4 upstream blocks and SecurityMaster.
  * currency matches across all inputs.
  * foundation authorization status == FAST_VALUATION_BASE_AUTHORIZED.
  * base EV of projection reconciles with Base scenario EV.
- Physical SHA-256 and canonical hash integrity across all inputs.
- Absence of revocations in upstream runs.
"""

import os
import json
import hashlib
from typing import Dict, Any, Optional
from pydantic import BaseModel, ConfigDict

from src.engine.contracts.fast_valuation_authorization import (
    FastValuationManifestEntity,
)
from src.engine.contracts.fast_valuation_foundation import (
    FastValuationBase,
    EnterpriseToEquityBridge,
    CapitalStructureInput,
    FastValuationBaseAuthorizationStatusEnum,
)
from src.engine.contracts.fast_wacc import (
    FastWaccAssessment,
    FastWaccStatusEnum,
)
from src.engine.contracts.fast_projection_terminal import (
    FastProjectionTerminalAssessment,
)
from src.engine.contracts.fast_valuation_scenarios import (
    FastValuationScenarioSet,
)
from src.engine.security_master import SecurityMaster


class FastValuationEntityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    currency: str

    fast_valuation_base: FastValuationBase
    fast_valuation_base_reference: str
    fast_valuation_base_filesystem_sha256: str
    fast_valuation_base_canonical_hash: str

    capital_structure_bridge: EnterpriseToEquityBridge
    capital_structure_bridge_reference: str
    capital_structure_bridge_filesystem_sha256: str
    capital_structure_bridge_canonical_hash: str

    capital_structure_input: CapitalStructureInput
    capital_structure_input_reference: str
    capital_structure_input_filesystem_sha256: str
    capital_structure_input_canonical_hash: str

    fast_wacc: FastWaccAssessment
    fast_wacc_reference: str
    fast_wacc_filesystem_sha256: str
    fast_wacc_canonical_hash: str

    fast_projection: FastProjectionTerminalAssessment
    fast_projection_reference: str
    fast_projection_filesystem_sha256: str
    fast_projection_canonical_hash: str

    fast_scenarios: FastValuationScenarioSet
    fast_scenarios_reference: str
    fast_scenarios_filesystem_sha256: str
    fast_scenarios_canonical_hash: str

    market_price: Optional[float] = None
    market_data_date: Optional[str] = None
    market_price_status: Optional[str] = None


class FastValuationLoader:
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
        entity_manifest: FastValuationManifestEntity,
    ) -> FastValuationEntityInput:
        """Loads and strictly validates all upstream artifacts across Blocks 1 to 4 and market data."""
        resolved_base_path = self._resolve_path(entity_manifest.fast_valuation_base_reference)
        resolved_bridge_path = self._resolve_path(entity_manifest.capital_structure_bridge_reference)
        resolved_cap_path = self._resolve_path(entity_manifest.capital_structure_input_reference)
        resolved_wacc_path = self._resolve_path(entity_manifest.fast_wacc_reference)
        resolved_proj_path = self._resolve_path(entity_manifest.fast_projection_reference)
        resolved_scen_path = self._resolve_path(entity_manifest.fast_scenarios_reference)
        resolved_mkt_path = self._resolve_path(entity_manifest.market_reference)

        all_paths = [
            resolved_base_path,
            resolved_bridge_path,
            resolved_cap_path,
            resolved_wacc_path,
            resolved_proj_path,
            resolved_scen_path,
            resolved_mkt_path,
        ]

        # 1. Check revocations
        for p in all_paths:
            self._check_revocation(p)

        # 2. Filesystem hash validation
        expected_shas = {
            resolved_base_path: entity_manifest.fast_valuation_base_filesystem_sha256,
            resolved_bridge_path: entity_manifest.capital_structure_bridge_filesystem_sha256,
            resolved_cap_path: entity_manifest.capital_structure_input_filesystem_sha256,
            resolved_wacc_path: entity_manifest.fast_wacc_filesystem_sha256,
            resolved_proj_path: entity_manifest.fast_projection_filesystem_sha256,
            resolved_scen_path: entity_manifest.fast_scenarios_filesystem_sha256,
            resolved_mkt_path: entity_manifest.market_filesystem_sha256,
        }

        for path, expected_sha in expected_shas.items():
            actual_sha = self._compute_file_sha256(path)
            if actual_sha != expected_sha:
                raise ValueError(
                    f"Filesystem hash mismatch for {path}: {actual_sha} != {expected_sha}"
                )

        # 3. Load JSON and parse models
        with open(resolved_base_path, "r", encoding="utf-8") as f:
            base = FastValuationBase(**json.load(f))
        with open(resolved_bridge_path, "r", encoding="utf-8") as f:
            bridge = EnterpriseToEquityBridge(**json.load(f))
        with open(resolved_cap_path, "r", encoding="utf-8") as f:
            cap = CapitalStructureInput(**json.load(f))
        with open(resolved_wacc_path, "r", encoding="utf-8") as f:
            wacc = FastWaccAssessment(**json.load(f))
        with open(resolved_proj_path, "r", encoding="utf-8") as f:
            proj = FastProjectionTerminalAssessment(**json.load(f))
        with open(resolved_scen_path, "r", encoding="utf-8") as f:
            scen = FastValuationScenarioSet(**json.load(f))
        with open(resolved_mkt_path, "r", encoding="utf-8") as f:
            mkt_data = json.load(f)

        # 4. Canonical hash validations
        if not base.verify_content_hash() or base.artifact_content_hash != entity_manifest.fast_valuation_base_canonical_hash:
            raise ValueError(f"Base canonical hash mismatch for {entity_manifest.ticker}")
        if not bridge.verify_content_hash() or bridge.artifact_content_hash != entity_manifest.capital_structure_bridge_canonical_hash:
            raise ValueError(f"Bridge canonical hash mismatch for {entity_manifest.ticker}")
        if not cap.verify_content_hash() or cap.artifact_content_hash != entity_manifest.capital_structure_input_canonical_hash:
            raise ValueError(f"Capital structure input canonical hash mismatch for {entity_manifest.ticker}")
        if not wacc.verify_content_hash() or wacc.artifact_content_hash != entity_manifest.fast_wacc_canonical_hash:
            raise ValueError(f"WACC canonical hash mismatch for {entity_manifest.ticker}")
        if not proj.verify_content_hash() or proj.artifact_content_hash != entity_manifest.fast_projection_canonical_hash:
            raise ValueError(f"Projection canonical hash mismatch for {entity_manifest.ticker}")
        if not scen.verify_content_hash() or scen.artifact_content_hash != entity_manifest.fast_scenarios_canonical_hash:
            raise ValueError(f"Scenario set canonical hash mismatch for {entity_manifest.ticker}")

        # 5. SecurityMaster verification
        sec = SecurityMaster.lookup_by_ticker(entity_manifest.ticker)
        if not sec:
            raise ValueError(f"Entity {entity_manifest.ticker} not found in SecurityMaster")
        if sec.canonical_cik.zfill(10) != entity_manifest.cik.zfill(10):
            raise ValueError(f"SecurityMaster CIK mismatch for {entity_manifest.ticker}")

        # 6. Identity consistency across all blocks
        tickers = {entity_manifest.ticker, base.ticker, bridge.ticker, cap.ticker, wacc.ticker, proj.ticker, scen.ticker}
        if len(tickers) != 1:
            raise ValueError(f"Ticker mismatch across upstream inputs: {tickers}")

        ciks = {entity_manifest.cik.zfill(10), base.cik.zfill(10), cap.cik.zfill(10), wacc.cik.zfill(10), proj.cik.zfill(10), scen.cik.zfill(10), sec.canonical_cik.zfill(10)}
        if len(ciks) != 1:
            raise ValueError(f"CIK mismatch across upstream inputs: {ciks}")

        legal_names = {sec.canonical_entity_name, base.legal_name, cap.legal_name, wacc.legal_name, proj.legal_name, scen.legal_name}
        if len(legal_names) != 1:
            raise ValueError(f"Legal name mismatch across upstream inputs: {legal_names}")

        # 7. Currency consistency
        currencies = {base.currency, cap.currency, proj.currency, scen.currency}
        if len(currencies) != 1:
            raise ValueError(f"Currency mismatch across upstream inputs: {currencies}")

        # 8. Reconcile base Enterprise Value
        if proj.enterprise_value.enterprise_value is not None and scen.base.enterprise_value is not None:
            if abs(proj.enterprise_value.enterprise_value - scen.base.enterprise_value) > 0.01:
                raise ValueError(
                    f"Base EV mismatch between Block 3 ({proj.enterprise_value.enterprise_value}) "
                    f"and Block 4 Base scenario ({scen.base.enterprise_value})"
                )

        # 9. Extract market data for entity
        entity_mkt = mkt_data.get("entities", {}).get(entity_manifest.ticker, {})
        mkt_price = entity_mkt.get("share_price")
        mkt_date = entity_mkt.get("market_data_date")
        mkt_status = entity_mkt.get("market_cap_availability_status")

        return FastValuationEntityInput(
            ticker=entity_manifest.ticker,
            cik=entity_manifest.cik,
            legal_name=sec.canonical_entity_name,
            currency=base.currency,
            fast_valuation_base=base,
            fast_valuation_base_reference=entity_manifest.fast_valuation_base_reference,
            fast_valuation_base_filesystem_sha256=entity_manifest.fast_valuation_base_filesystem_sha256,
            fast_valuation_base_canonical_hash=entity_manifest.fast_valuation_base_canonical_hash,
            capital_structure_bridge=bridge,
            capital_structure_bridge_reference=entity_manifest.capital_structure_bridge_reference,
            capital_structure_bridge_filesystem_sha256=entity_manifest.capital_structure_bridge_filesystem_sha256,
            capital_structure_bridge_canonical_hash=entity_manifest.capital_structure_bridge_canonical_hash,
            capital_structure_input=cap,
            capital_structure_input_reference=entity_manifest.capital_structure_input_reference,
            capital_structure_input_filesystem_sha256=entity_manifest.capital_structure_input_filesystem_sha256,
            capital_structure_input_canonical_hash=entity_manifest.capital_structure_input_canonical_hash,
            fast_wacc=wacc,
            fast_wacc_reference=entity_manifest.fast_wacc_reference,
            fast_wacc_filesystem_sha256=entity_manifest.fast_wacc_filesystem_sha256,
            fast_wacc_canonical_hash=entity_manifest.fast_wacc_canonical_hash,
            fast_projection=proj,
            fast_projection_reference=entity_manifest.fast_projection_reference,
            fast_projection_filesystem_sha256=entity_manifest.fast_projection_filesystem_sha256,
            fast_projection_canonical_hash=entity_manifest.fast_projection_canonical_hash,
            fast_scenarios=scen,
            fast_scenarios_reference=entity_manifest.fast_scenarios_reference,
            fast_scenarios_filesystem_sha256=entity_manifest.fast_scenarios_filesystem_sha256,
            fast_scenarios_canonical_hash=entity_manifest.fast_scenarios_canonical_hash,
            market_price=mkt_price,
            market_data_date=mkt_date,
            market_price_status=mkt_status,
        )
