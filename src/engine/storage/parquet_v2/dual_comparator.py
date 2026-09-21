# -*- coding: utf-8 -*-
"""Dual Calculation Comparison Interface.

Provides deterministic comparison between legacy calculation outputs and experimental
Federales Parquet v2 calculations without modifying production authority.

Enforces:
- continuous residual <= 0.0001
- categorical status exact match
- coverage exact match within 0.0001
- null semantics exact match
- point-in-time lineage exact match
"""

from typing import Any, Dict, List, Optional
import math


class DualCalculationComparator:
    """Compares legacy metric results with Parquet v2 candidate metrics."""

    RESIDUAL_TOLERANCE = 0.0001
    COVERAGE_TOLERANCE = 0.0001

    @classmethod
    def compare_metric(
        cls,
        metric_id: str,
        legacy_record: Dict[str, Any],
        new_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Compares a single metric evaluation between legacy and new engine."""
        legacy_val = legacy_record.get("value")
        new_val = new_record.get("value")
        legacy_status = legacy_record.get("status")
        new_status = new_record.get("status")
        legacy_cov = legacy_record.get("coverage", 1.0)
        new_cov = new_record.get("coverage", 1.0)
        legacy_input_hash = legacy_record.get("input_hash")
        new_input_hash = new_record.get("input_hash")

        # 1. Input Hash Check
        if legacy_input_hash and new_input_hash and legacy_input_hash != new_input_hash:
            return {
                "metric_id": metric_id,
                "classification": "INPUT_MISMATCH",
                "legacy_value": legacy_val,
                "new_value": new_val,
                "legacy_status": legacy_status,
                "new_status": new_status,
                "legacy_coverage": legacy_cov,
                "new_coverage": new_cov,
                "legacy_input_hash": legacy_input_hash,
                "new_input_hash": new_input_hash,
                "residual": None,
                "is_match": False,
                "details": f"Input bundle hashes differ: {legacy_input_hash} vs {new_input_hash}"
            }

        # 2. Status Match Check
        if legacy_status != new_status:
            return {
                "metric_id": metric_id,
                "classification": "STATUS_MISMATCH",
                "legacy_value": legacy_val,
                "new_value": new_val,
                "legacy_status": legacy_status,
                "new_status": new_status,
                "legacy_coverage": legacy_cov,
                "new_coverage": new_cov,
                "legacy_input_hash": legacy_input_hash,
                "new_input_hash": new_input_hash,
                "residual": None,
                "is_match": False,
                "details": f"Status mismatch: legacy='{legacy_status}' vs new='{new_status}'"
            }

        # 3. Coverage Match Check
        cov_delta = abs((legacy_cov or 0.0) - (new_cov or 0.0))
        if cov_delta > cls.COVERAGE_TOLERANCE:
            return {
                "metric_id": metric_id,
                "classification": "COVERAGE_MISMATCH",
                "legacy_value": legacy_val,
                "new_value": new_val,
                "legacy_status": legacy_status,
                "new_status": new_status,
                "legacy_coverage": legacy_cov,
                "new_coverage": new_cov,
                "legacy_input_hash": legacy_input_hash,
                "new_input_hash": new_input_hash,
                "residual": cov_delta,
                "is_match": False,
                "details": f"Coverage delta {cov_delta} exceeds tolerance {cls.COVERAGE_TOLERANCE}"
            }

        # 4. Null Semantics Check
        if (legacy_val is None) != (new_val is None):
            return {
                "metric_id": metric_id,
                "classification": "VALUE_MISMATCH",
                "legacy_value": legacy_val,
                "new_value": new_val,
                "legacy_status": legacy_status,
                "new_status": new_status,
                "legacy_coverage": legacy_cov,
                "new_coverage": new_cov,
                "legacy_input_hash": legacy_input_hash,
                "new_input_hash": new_input_hash,
                "residual": None,
                "is_match": False,
                "details": f"Null semantics mismatch: legacy is {'null' if legacy_val is None else 'present'}, new is {'null' if new_val is None else 'present'}"
            }

        # 5. Continuous Residual Check
        if legacy_val is None and new_val is None:
            residual = 0.0
        else:
            try:
                residual = abs(float(legacy_val) - float(new_val))
            except (ValueError, TypeError) as e:
                return {
                    "metric_id": metric_id,
                    "classification": "SCHEMA_ERROR",
                    "legacy_value": legacy_val,
                    "new_value": new_val,
                    "legacy_status": legacy_status,
                    "new_status": new_status,
                    "legacy_coverage": legacy_cov,
                    "new_coverage": new_cov,
                    "legacy_input_hash": legacy_input_hash,
                    "new_input_hash": new_input_hash,
                    "residual": None,
                    "is_match": False,
                    "details": f"Cannot compute numeric residual: {e}"
                }

        if residual > cls.RESIDUAL_TOLERANCE:
            return {
                "metric_id": metric_id,
                "classification": "VALUE_MISMATCH",
                "legacy_value": legacy_val,
                "new_value": new_val,
                "legacy_status": legacy_status,
                "new_status": new_status,
                "legacy_coverage": legacy_cov,
                "new_coverage": new_cov,
                "legacy_input_hash": legacy_input_hash,
                "new_input_hash": new_input_hash,
                "residual": residual,
                "is_match": False,
                "details": f"Residual {residual:.6f} exceeds tolerance {cls.RESIDUAL_TOLERANCE}"
            }

        return {
            "metric_id": metric_id,
            "classification": "MATCH",
            "legacy_value": legacy_val,
            "new_value": new_val,
            "legacy_status": legacy_status,
            "new_status": new_status,
            "legacy_coverage": legacy_cov,
            "new_coverage": new_cov,
            "legacy_input_hash": legacy_input_hash,
            "new_input_hash": new_input_hash,
            "residual": residual,
            "is_match": True,
            "details": "Exact match within contractual tolerances."
        }

    @classmethod
    def compare_bundle(
        cls,
        legacy_bundle: Dict[str, Dict[str, Any]],
        new_bundle: Dict[str, Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Compares a bundle of multiple metrics."""
        results = []
        all_metric_ids = set(legacy_bundle.keys()) | set(new_bundle.keys())
        matches = 0

        for mid in sorted(all_metric_ids):
            leg = legacy_bundle.get(mid, {})
            new = new_bundle.get(mid, {})
            comp = cls.compare_metric(mid, leg, new)
            results.append(comp)
            if comp["is_match"]:
                matches += 1

        total = len(all_metric_ids)
        return {
            "total_metrics": total,
            "matches": matches,
            "match_rate": (matches / total) if total > 0 else 1.0,
            "all_matched": matches == total,
            "results": results
        }
