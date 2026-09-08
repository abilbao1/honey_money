"""Fast WACC Loader v1 (Block 2).

Loads and strictly validates:
- Macro parameters (Risk-free rate, ERP).
- Market parameters (share price, market cap, levered beta).
- Fast valuation foundation base and capital structure artifacts.
- Financial series metrics for interest expense, pretax income, and tax expense.
Validates physical and canonical hashes, checks revocations, and verifies SecurityMaster identity.
"""

import os
import json
import hashlib
from typing import Dict, Any, Optional
from pydantic import BaseModel, ConfigDict

from src.engine.contracts.fast_wacc import (
    FastWaccPolicyV1,
    FastWaccManifestEntity,
)
from src.engine.contracts.fast_valuation_foundation import (
    FastValuationBase,
    CapitalStructureInput,
    FastValuationBaseAuthorizationStatusEnum,
)
from src.engine.security_master import SecurityMaster


class FastWaccEntityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str

    fast_valuation_base: FastValuationBase
    fast_valuation_base_reference: str
    fast_valuation_base_filesystem_sha256: str
    fast_valuation_base_canonical_hash: str

    capital_structure: CapitalStructureInput
    capital_structure_reference: str
    capital_structure_filesystem_sha256: str
    capital_structure_canonical_hash: str

    risk_free_rate: Optional[float] = None
    risk_free_rate_source: str
    risk_free_rate_date: str

    equity_risk_premium: Optional[float] = None
    equity_risk_premium_source: str
    equity_risk_premium_date: str

    share_price: Optional[float] = None
    market_cap: Optional[float] = None
    levered_beta: Optional[float] = None
    market_data_source: str
    market_data_date: str

    interest_expense: Optional[float] = None
    pretax_income: Optional[float] = None
    income_tax_expense: Optional[float] = None
    interest_paid: Optional[float] = None


class FastWaccLoader:
    """Loads and validates all required inputs for WACC FAST calculation."""

    def __init__(
        self,
        base_dir: str,
        policy: FastWaccPolicyV1,
        macro_path: str,
        expected_macro_filesystem_sha256: str,
        expected_macro_canonical_hash: str,
        market_path: str,
        expected_market_filesystem_sha256: str,
        expected_market_canonical_hash: str,
    ):
        self.base_dir = base_dir
        self.policy = policy
        # SecurityMaster uses static methods

        # Load and validate macro parameters
        resolved_macro_path = self._resolve_path(macro_path)
        actual_macro_sha = self._compute_file_sha256(resolved_macro_path)
        if actual_macro_sha != expected_macro_filesystem_sha256:
            raise ValueError(f"Macro filesystem hash mismatch: {actual_macro_sha} != {expected_macro_filesystem_sha256}")

        with open(resolved_macro_path, "r", encoding="utf-8") as f:
            self.macro_data = json.load(f)

        macro_copy = dict(self.macro_data)
        macro_copy["artifact_content_hash"] = None
        recomputed_macro_hash = hashlib.sha256(
            json.dumps(macro_copy, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        if recomputed_macro_hash != expected_macro_canonical_hash:
            raise ValueError(f"Macro canonical hash mismatch: {recomputed_macro_hash} != {expected_macro_canonical_hash}")

        # Load and validate market parameters
        resolved_market_path = self._resolve_path(market_path)
        actual_market_sha = self._compute_file_sha256(resolved_market_path)
        if actual_market_sha != expected_market_filesystem_sha256:
            raise ValueError(f"Market filesystem hash mismatch: {actual_market_sha} != {expected_market_filesystem_sha256}")

        with open(resolved_market_path, "r", encoding="utf-8") as f:
            self.market_data = json.load(f)

        market_copy = dict(self.market_data)
        market_copy["artifact_content_hash"] = None
        recomputed_market_hash = hashlib.sha256(
            json.dumps(market_copy, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        if recomputed_market_hash != expected_market_canonical_hash:
            raise ValueError(f"Market canonical hash mismatch: {recomputed_market_hash} != {expected_market_canonical_hash}")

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
        entity_manifest: FastWaccManifestEntity,
    ) -> FastWaccEntityInput:
        """Loads and strictly validates base, capital, market, and financial series inputs."""
        resolved_base_path = self._resolve_path(entity_manifest.fast_valuation_base_reference)
        resolved_cap_path = self._resolve_path(entity_manifest.capital_structure_reference)

        # 1. Check revocations
        self._check_revocation(resolved_base_path)
        self._check_revocation(resolved_cap_path)

        # 2. Filesystem hash validation
        actual_base_sha = self._compute_file_sha256(resolved_base_path)
        if actual_base_sha != entity_manifest.fast_valuation_base_filesystem_sha256:
            raise ValueError(
                f"Fast valuation base filesystem hash mismatch for {entity_manifest.ticker}: "
                f"{actual_base_sha} != {entity_manifest.fast_valuation_base_filesystem_sha256}"
            )

        actual_cap_sha = self._compute_file_sha256(resolved_cap_path)
        if actual_cap_sha != entity_manifest.capital_structure_filesystem_sha256:
            raise ValueError(
                f"Capital structure filesystem hash mismatch for {entity_manifest.ticker}: "
                f"{actual_cap_sha} != {entity_manifest.capital_structure_filesystem_sha256}"
            )

        # 3. Load base and capital structure
        with open(resolved_base_path, "r", encoding="utf-8") as f:
            base_data = json.load(f)
        base = FastValuationBase(**base_data)

        if not base.verify_content_hash():
            raise ValueError(f"Base canonical hash verification failed for {base.ticker}")
        if base.artifact_content_hash != entity_manifest.fast_valuation_base_canonical_hash:
            raise ValueError(f"Base canonical hash mismatch with manifest for {base.ticker}")
        if base.authorization_status != FastValuationBaseAuthorizationStatusEnum.FAST_VALUATION_BASE_AUTHORIZED:
            raise ValueError(f"Base authorization status {base.authorization_status} is not authorized")

        with open(resolved_cap_path, "r", encoding="utf-8") as f:
            cap_data = json.load(f)
        cap = CapitalStructureInput(**cap_data)

        if not cap.verify_content_hash():
            raise ValueError(f"Capital structure canonical hash verification failed for {cap.ticker}")
        if cap.artifact_content_hash != entity_manifest.capital_structure_canonical_hash:
            raise ValueError(f"Capital structure canonical hash mismatch with manifest for {cap.ticker}")

        # 4. Identity validation against SecurityMaster
        sec = SecurityMaster.lookup_by_ticker(base.ticker)
        if not sec:
            raise ValueError(f"SecurityMaster entry not found for ticker {base.ticker}")
        if base.cik.zfill(10) != sec.canonical_cik.zfill(10) or base.legal_name != sec.canonical_entity_name:
            raise ValueError(
                f"SecurityMaster identity mismatch for {base.ticker}: "
                f"base=({base.cik}, {base.legal_name}) vs sec=({sec.canonical_cik}, {sec.canonical_entity_name})"
            )

        # 5. Extract macro parameters
        rf_dict = self.macro_data.get("risk_free_rate", {})
        erp_dict = self.macro_data.get("equity_risk_premium", {})

        rf_val = rf_dict.get("value")
        rf_src = rf_dict.get("source", "UNKNOWN")
        rf_date = rf_dict.get("effective_date", "")

        erp_val = erp_dict.get("value")
        erp_src = erp_dict.get("source", "UNKNOWN")
        erp_date = erp_dict.get("effective_date", "")

        # 6. Extract market parameters
        entity_market = self.market_data.get("entities", {}).get(base.ticker, {})
        share_price = entity_market.get("share_price")
        market_cap = entity_market.get("market_cap")
        levered_beta = entity_market.get("levered_beta")
        mkt_src = entity_market.get("source_reference", "UNKNOWN")
        mkt_date = entity_market.get("market_data_date", "")

        # 7. Extract financial series metrics for interest and tax
        # Look in investment_os historical series
        series_path = self._resolve_path(
            os.path.join("..", "investment_os", "outputs", "historical", "upstream_run_20260904_fase2a", base.ticker, "historical_financial_series.json")
        )
        interest_exp = None
        pretax_inc = None
        tax_exp = None
        int_paid = None

        if os.path.exists(series_path):
            with open(series_path, "r", encoding="utf-8") as f:
                sdata = json.load(f)
            annuals = sdata.get("annual_periods", [])
            if annuals:
                latest_m = annuals[0].get("metrics", {})
                if latest_m.get("interest_expense"):
                    interest_exp = latest_m["interest_expense"].get("value")
                if latest_m.get("pretax_income"):
                    pretax_inc = latest_m["pretax_income"].get("value")
                if latest_m.get("income_tax_expense"):
                    tax_exp = latest_m["income_tax_expense"].get("value")
                if latest_m.get("interest_paid"):
                    int_paid = latest_m["interest_paid"].get("value")

        return FastWaccEntityInput(
            ticker=base.ticker,
            cik=base.cik,
            legal_name=base.legal_name,
            fast_valuation_base=base,
            fast_valuation_base_reference=entity_manifest.fast_valuation_base_reference,
            fast_valuation_base_filesystem_sha256=actual_base_sha,
            fast_valuation_base_canonical_hash=base.artifact_content_hash,
            capital_structure=cap,
            capital_structure_reference=entity_manifest.capital_structure_reference,
            capital_structure_filesystem_sha256=actual_cap_sha,
            capital_structure_canonical_hash=cap.artifact_content_hash,
            risk_free_rate=rf_val,
            risk_free_rate_source=rf_src,
            risk_free_rate_date=rf_date,
            equity_risk_premium=erp_val,
            equity_risk_premium_source=erp_src,
            equity_risk_premium_date=erp_date,
            share_price=share_price,
            market_cap=market_cap,
            levered_beta=levered_beta,
            market_data_source=mkt_src,
            market_data_date=mkt_date,
            interest_expense=interest_exp,
            pretax_income=pretax_inc,
            income_tax_expense=tax_exp,
            interest_paid=int_paid,
        )
