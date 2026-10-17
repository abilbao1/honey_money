"""Fast Metric Pack Exporter.

Exports FastMetricPackV1 for candidates into canonical structured storage:
outputs/fast_metrics/<run_id>/<ticker>/fast_metric_pack.json
"""

import os
import json
import hashlib
from typing import Dict, List, Optional, Any
from datetime import datetime, timezone

from src.stage1.fast_metrics import FastMetricPackV1, calculate_fast_metrics
from src.stage1.security_master import UpstreamSecurityMaster


class FastMetricsExporter:
    def __init__(self, base_dir: Optional[str] = None):
        if base_dir is None:
            self.base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        else:
            self.base_dir = os.path.abspath(base_dir)

    def _resolve_path(self, rel_path: str) -> str:
        if os.path.isabs(rel_path):
            return rel_path
        return os.path.normpath(os.path.join(self.base_dir, rel_path))

    def export_candidate_pack(
        self,
        ticker: str,
        cik: str,
        legal_name: str,
        financial_series: Any,
        run_id: str,
        market_data: Optional[Dict[str, Any]] = None,
        capital_structure: Optional[Dict[str, Any]] = None,
        historical_fcff_series: Optional[Any] = None,
        data_cutoff: str = "2026-09-08T00:00:00Z",
        strategy: str = "MID_LARGE_CAP_V1",
    ) -> tuple[FastMetricPackV1, str, str]:
        """Calculates and exports FastMetricPackV1 for a single candidate.

        Returns (pack, target_path, fs_sha256).
        """
        pack = calculate_fast_metrics(
            ticker=ticker,
            cik=cik,
            legal_name=legal_name,
            financial_series=financial_series,
            market_data=market_data,
            capital_structure=capital_structure,
            historical_fcff_series=historical_fcff_series,
            data_cutoff=data_cutoff,
            strategy=strategy,
        )

        out_dir = self._resolve_path(os.path.join("outputs", "fast_metrics", run_id, ticker))
        os.makedirs(out_dir, exist_ok=True)
        target_path = os.path.join(out_dir, "fast_metric_pack.json")

        payload = pack.model_dump()
        raw_bytes = json.dumps(payload, indent=2, ensure_ascii=True).encode("utf-8")
        fs_sha256 = hashlib.sha256(raw_bytes).hexdigest()

        with open(target_path, "wb") as f:
            f.write(raw_bytes)

        return pack, target_path, fs_sha256
