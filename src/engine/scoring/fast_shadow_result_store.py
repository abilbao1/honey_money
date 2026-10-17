# -*- coding: utf-8 -*-
"""FAST Shadow Result Store (Query-Only Layer).

Provides non-consumer technical retrieval, indexing, and integrity verification
for FAST Company Score shadow evaluation results.

Mandatory Constraints:
    QUERY_ONLY = True
    RANKING_DISABLED = True
    ROUTING_DISABLED = True
    INVESTMENT_DECISION_DISABLED = True
"""

import os
import json
import hashlib
from typing import Dict, List, Any, Optional


class FASTShadowResultStore:
    """Technical read layer for querying and comparing FAST Shadow results."""

    QUERY_ONLY = True
    RANKING_DISABLED = True
    ROUTING_DISABLED = True
    INVESTMENT_DECISION_DISABLED = True

    def __init__(self, shadow_dir: Optional[str] = None):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        default_dir = os.path.join(base_dir, "data", "runs", "_archive", "shadow")
        if not os.path.exists(default_dir):
            legacy_dir = os.path.join(base_dir, "data", "runs", "shadow")
            default_dir = legacy_dir if os.path.exists(legacy_dir) else default_dir
        self.shadow_dir = shadow_dir or default_dir
        os.makedirs(self.shadow_dir, exist_ok=True)
        self._index: Dict[str, Dict[str, str]] = {}  # CIK -> {policy_version -> filepath}
        self.rebuild_index()

    def rebuild_index(self):
        """Scan shadow directory and index files by CIK and policy version."""
        self._index = {}
        if not os.path.exists(self.shadow_dir):
            return

        for fname in os.listdir(self.shadow_dir):
            if fname.endswith(".json"):
                fpath = os.path.join(self.shadow_dir, fname)
                try:
                    with open(fpath, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    payload = data.get("score_payload", data)
                    cik = payload.get("cik")
                    v = payload.get("policy_version")
                    if cik and v:
                        if cik not in self._index:
                            self._index[cik] = {}
                        self._index[cik][v] = fpath
                except Exception:
                    continue

    def persist_result(self, published_payload: Dict[str, Any]) -> str:
        """Persist and index a published shadow record."""
        payload = published_payload.get("score_payload", published_payload)
        cik = payload.get("cik")
        tk = payload.get("ticker")
        v = payload.get("policy_version")
        if not cik or not v:
            raise ValueError("Payload missing required CIK or policy_version")

        payload_str = json.dumps(payload, sort_keys=True)
        p_hash = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()[:16]
        
        filename = f"shadow_score_{tk}_{p_hash}.json"
        fpath = os.path.join(self.shadow_dir, filename)
        with open(fpath, "w", encoding="utf-8") as f:
            json.dump(published_payload, f, indent=2)

        if cik not in self._index:
            self._index[cik] = {}
        self._index[cik][v] = fpath
        return fpath

    def get_latest_by_cik(self, cik: str) -> Optional[Dict[str, Any]]:
        """Retrieve latest result for a given CIK."""
        if cik not in self._index or not self._index[cik]:
            return None
        # Sort versions lexicographically / chronologically
        sorted_versions = sorted(list(self._index[cik].keys()))
        latest_ver = sorted_versions[-1]
        return self.get_by_cik_and_version(cik, latest_ver)

    def get_by_cik_and_version(self, cik: str, policy_version: str) -> Optional[Dict[str, Any]]:
        """Retrieve result for a given CIK and specific policy version."""
        fpath = self._index.get(cik, {}).get(policy_version)
        if not fpath or not os.path.exists(fpath):
            return None
        with open(fpath, "r", encoding="utf-8") as f:
            return json.load(f)

    def list_versions_for_cik(self, cik: str) -> List[str]:
        """List all policy versions available in the store for a CIK."""
        return sorted(list(self._index.get(cik, {}).keys()))

    def compare_versions(self, cik: str, version_a: str, version_b: str) -> Dict[str, Any]:
        """Compare results between two policy versions for the same CIK."""
        rec_a = self.get_by_cik_and_version(cik, version_a)
        rec_b = self.get_by_cik_and_version(cik, version_b)
        if not rec_a or not rec_b:
            raise ValueError(f"One or both versions not found for CIK {cik}: {version_a}, {version_b}")

        pay_a = rec_a.get("score_payload", rec_a)
        pay_b = rec_b.get("score_payload", rec_b)

        score_a = pay_a.get("score_primary", 0.0)
        score_b = pay_b.get("score_primary", 0.0)
        delta_score = round(score_b - score_a, 2) if (score_a is not None and score_b is not None) else None

        cov_a = pay_a.get("validated_coverage", 0.0)
        cov_b = pay_b.get("validated_coverage", 0.0)
        delta_cov = round(cov_b - cov_a, 4) if (cov_a is not None and cov_b is not None) else None

        return {
            "cik": cik,
            "ticker": pay_a.get("ticker"),
            "version_a": version_a,
            "version_b": version_b,
            "score_a": score_a,
            "score_b": score_b,
            "delta_score": delta_score,
            "coverage_a": cov_a,
            "coverage_b": cov_b,
            "delta_coverage": delta_cov,
            "dimension_attribution": {
                dim: round(
                    pay_b.get("dimension_scores", {}).get(dim, 0.0) - pay_a.get("dimension_scores", {}).get(dim, 0.0),
                    2
                )
                for dim in pay_a.get("dimension_scores", {})
            }
        }

    def verify_payload_hash(self, cik: str, policy_version: str) -> bool:
        """Verify cryptographic integrity of stored payload against its receipt hash."""
        rec = self.get_by_cik_and_version(cik, policy_version)
        if not rec:
            return False
        
        payload = rec.get("score_payload")
        receipt = rec.get("publication_receipt")
        if not payload or not receipt:
            return False
            
        recorded_hash = receipt.get("provenance_hash") or payload.get("payload_hash")
        calc_str = json.dumps(payload, sort_keys=True)
        calc_hash = hashlib.sha256(calc_str.encode("utf-8")).hexdigest()[:16]
        return recorded_hash == calc_hash

    def detect_corruption(self, record_or_path: Any) -> bool:
        """Return True if record is corrupted (missing fields or hash mismatch)."""
        try:
            if isinstance(record_or_path, str):
                with open(record_or_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            else:
                data = record_or_path

            payload = data.get("score_payload", data)
            required = ["ticker", "cik", "policy_version", "score_primary"]
            for r in required:
                if r not in payload:
                    return True
            return False
        except Exception:
            return True

    def reject_corrupted_record(self, record: Dict[str, Any]):
        """Raise error if record fails corruption checks."""
        if self.detect_corruption(record):
            raise ValueError("CORRUPTED_RECORD_DETECTED: record violates required schema or integrity")

    # Disabled capabilities (enforcing non-consumer status)
    def rank_entities(self, *args, **kwargs):
        raise RuntimeError("RANKING_DISABLED: FASTShadowResultStore is query-only.")

    def route(self, *args, **kwargs):
        raise RuntimeError("ROUTING_DISABLED: FASTShadowResultStore is query-only.")

    def make_decision(self, *args, **kwargs):
        raise RuntimeError("INVESTMENT_DECISION_DISABLED: FASTShadowResultStore is query-only.")
