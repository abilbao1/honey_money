# -*- coding: utf-8 -*-
"""FAST Shadow Result Publisher.

Non-consumer publisher responsible for:
1. Receiving FastCompanyScoreV2 evaluation result dictionaries.
2. Validating results against fast_company_score_output_contract schema.
3. Persisting results with policy hash, lineage, and cryptographic seal.
4. Publishing exclusively to the isolated shadow output channel.
5. Strictly preventing downstream consumption by routing and Investment Score engines.
6. Preserving deterministic fallback to the FAST v1 baseline.

Mandatory States:
    publisher_mode = "SHADOW_ONLY"
    routing_consumption = "DISABLED"
    investment_score_consumption = "DISABLED"
    production_actionable = False
"""

import os
import json
import hashlib
from datetime import datetime, timezone
from typing import Dict, Any, Optional


class FASTShadowResultPublisher:
    """Non-consumer publisher for FAST Company Score evaluations in Shadow mode."""

    def __init__(
        self,
        policy_version: str = "2.0.0-shadow.3",
        storage_dir: Optional[str] = None
    ):
        self.policy_version = policy_version
        self.publisher_mode = "SHADOW_ONLY"
        self.routing_consumption = "DISABLED"
        self.investment_score_consumption = "DISABLED"
        self.production_actionable = False
        self.fallback_policy = "fast_scoring_v1.json"
        
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        self.storage_dir = storage_dir or os.path.join(base_dir, "data", "runs", "shadow")
        os.makedirs(self.storage_dir, exist_ok=True)

    def validate_company_score(self, score_data: Dict[str, Any]) -> bool:
        """Validate result dictionary against fast_company_score_output_contract requirements."""
        required_fields = [
            "ticker", "cik", "policy_version", "score_primary", "dimensions"
        ]
        for field in required_fields:
            if field not in score_data:
                raise ValueError(f"Score payload missing required field: {field}")

        dims = score_data.get("dimensions", {})
        required_dims = [
            "FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY",
            "GROWTH_QUALITY_AND_PERSISTENCE",
            "OPERATING_ECONOMICS_AND_VALUE_CAPTURE",
            "GOVERNANCE_EXECUTION_AND_RISK"
        ]
        for d in required_dims:
            if d not in dims:
                raise ValueError(f"Score payload missing dimension: {d}")

        return True

    def publish(self, score_data: Dict[str, Any]) -> Dict[str, Any]:
        """Publish company score to shadow channel with lineage and cryptographic hash."""
        self.validate_company_score(score_data)
        
        now_iso = datetime.now(timezone.utc).isoformat()
        payload_str = json.dumps(score_data, sort_keys=True)
        provenance_hash = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()[:16]
        
        receipt = {
            "publication_status": "SHADOW_PUBLISHED",
            "publisher_mode": self.publisher_mode,
            "routing_consumption": self.routing_consumption,
            "investment_score_consumption": self.investment_score_consumption,
            "production_actionable": self.production_actionable,
            "ticker": score_data["ticker"],
            "cik": score_data["cik"],
            "policy_version": score_data["policy_version"],
            "published_at": now_iso,
            "provenance_hash": provenance_hash,
            "lineage": {
                "source_engine": "FastScoringEngineV2_Shadow",
                "output_contract": "fast_company_score_output_contract",
                "fallback_target": self.fallback_policy
            }
        }
        
        # Persist shadow file
        filename = f"shadow_score_{score_data['ticker']}_{provenance_hash}.json"
        shadow_path = os.path.join(self.storage_dir, filename)
        with open(shadow_path, "w", encoding="utf-8") as f:
            json.dump({"score_payload": score_data, "publication_receipt": receipt}, f, indent=2)
            
        return receipt

    def route_to_deep_track(self, *args, **kwargs):
        """Strictly blocks feeding routing while consumption is disabled."""
        raise RuntimeError(
            "Routing consumption is DISABLED: publisher_mode is SHADOW_ONLY. Downstream routing prohibited."
        )

    def route_to_investment_score(self, *args, **kwargs):
        """Strictly blocks feeding Investment Score while consumption is disabled."""
        raise RuntimeError(
            "Investment Score consumption is DISABLED: publisher_mode is SHADOW_ONLY. Downstream scoring prohibited."
        )

    def get_fallback_v1(self) -> Dict[str, Any]:
        """Preserve fallback configuration pointing to FAST v1 baseline."""
        return {
            "fallback_status": "PRESERVED",
            "fallback_policy": self.fallback_policy,
            "action": "Deterministic rollback to fast_scoring_v1.json baseline authorized upon trigger."
        }
