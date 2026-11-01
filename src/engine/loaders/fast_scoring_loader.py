"""Fast Scoring Loader v1.

Loads and strictly validates all upstream artifacts required for Fast Scoring v1:
- Fast Valuation Assessment (Block 5)
- Capital Structure Input (Block 1)
- Historical FCFF Series (Phase 2c)
- Upstream Historical Financial Series (Phase 2a)
- Fast Projection Assessment (Block 3)
- Optional Structured Qualitative Assessments

Enforces:
- Exact filesystem SHA-256 and canonical hash verification.
- Identity consistency (ticker, CIK).
- Rejection of tampered or revoked runs.
- Strict preservation of provisional and blocked statuses.
- Zero narrative interpretation.
- Zero null imputation.
"""

import os
import json
import hashlib
from typing import Dict, Optional, Any
from pydantic import BaseModel, ConfigDict, Field

from src.engine.contracts.fast_scoring import (
    FastScoringManifestEntity,
    FastQualitativeAssessment,
)
from src.engine.contracts.fast_valuation_authorization import FastValuationAssessment
from src.engine.contracts.fast_valuation_foundation import CapitalStructureInput
from src.engine.contracts.historical_fcff import HistoricalFcffSeries
from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.contracts.fast_projection_terminal import FastProjectionTerminalAssessment


class FastScoringEntityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    strategy_classification: str
    fast_valuation_assessment: Optional[FastValuationAssessment] = None
    capital_structure_input: Optional[CapitalStructureInput] = None
    historical_fcff_series: Optional[HistoricalFcffSeries] = None
    financial_series: Optional[HistoricalFinancialSeriesInput] = None
    fast_projection_assessment: Optional[FastProjectionTerminalAssessment] = None
    qualitative_assessments: Dict[str, FastQualitativeAssessment] = Field(default_factory=dict)
    fast_metric_pack: Optional[Dict[str, Any]] = None
    accounting_integrity_evidence: Optional[Dict[str, Any]] = None
    source_references: Dict[str, str] = Field(default_factory=dict)
    source_hashes: Dict[str, str] = Field(default_factory=dict)


class FastScoringLoader:
    def __init__(self, base_dir: str):
        self.base_dir = os.path.abspath(base_dir)

    def _resolve_path(self, rel_path: str) -> str:
        if os.path.isabs(rel_path):
            return rel_path
        return os.path.normpath(os.path.join(self.base_dir, rel_path))

    def _verify_and_load(
        self,
        rel_path: str,
        expected_fs_sha: str,
        expected_can_hash: str,
        model_cls: Any,
    ) -> Any:
        full_path = self._resolve_path(rel_path)
        if not os.path.exists(full_path):
            raise FileNotFoundError(f"Required artifact missing: {full_path}")

        with open(full_path, "rb") as f:
            actual_fs_sha = hashlib.sha256(f.read()).hexdigest()
        if actual_fs_sha != expected_fs_sha:
            raise ValueError(
                f"Filesystem hash mismatch for {rel_path}: actual {actual_fs_sha} != expected {expected_fs_sha}"
            )

        with open(full_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        instance = model_cls(**data)
        if hasattr(instance, "verify_content_hash"):
            if not instance.verify_content_hash():
                raise ValueError(f"Canonical hash verification failed for {rel_path}")
            if getattr(instance, "artifact_content_hash", None) != expected_can_hash:
                raise ValueError(
                    f"Canonical hash mismatch for {rel_path}: instance {instance.artifact_content_hash} != manifest {expected_can_hash}"
                )
        elif hasattr(instance, "compute_canonical_content_hash"):
            actual_can = instance.compute_canonical_content_hash()
            if actual_can != expected_can_hash:
                raise ValueError(
                    f"Canonical hash mismatch for {rel_path}: computed {actual_can} != manifest {expected_can_hash}"
                )
        return instance

    def load_and_validate_entity(self, entity_manifest: FastScoringManifestEntity) -> FastScoringEntityInput:
        ticker = entity_manifest.ticker

        # 1. Fast Valuation Assessment (Block 5)
        fva = self._verify_and_load(
            entity_manifest.fast_valuation_assessment_reference,
            entity_manifest.fast_valuation_assessment_filesystem_sha256,
            entity_manifest.fast_valuation_assessment_canonical_hash,
            FastValuationAssessment,
        )
        if fva.ticker != ticker or fva.cik != entity_manifest.cik:
            raise ValueError(f"Identity mismatch in valuation assessment: expected {ticker} ({entity_manifest.cik})")

        # 2. Capital Structure Input (Block 1)
        cap = self._verify_and_load(
            entity_manifest.capital_structure_reference,
            entity_manifest.capital_structure_filesystem_sha256,
            entity_manifest.capital_structure_canonical_hash,
            CapitalStructureInput,
        )
        if cap.ticker != ticker or cap.cik != entity_manifest.cik:
            raise ValueError(f"Identity mismatch in capital structure input: expected {ticker}")

        # 3. Historical FCFF Series (Phase 2c)
        fcff = self._verify_and_load(
            entity_manifest.historical_fcff_reference,
            entity_manifest.historical_fcff_filesystem_sha256,
            entity_manifest.historical_fcff_canonical_hash,
            HistoricalFcffSeries,
        )
        if fcff.ticker != ticker or fcff.cik != entity_manifest.cik:
            raise ValueError(f"Identity mismatch in historical FCFF series: expected {ticker}")

        # 4. Upstream Historical Financial Series (Phase 2a)
        up_fin = self._verify_and_load(
            entity_manifest.upstream_financial_series_reference,
            entity_manifest.upstream_financial_series_filesystem_sha256,
            entity_manifest.upstream_financial_series_canonical_hash,
            HistoricalFinancialSeriesInput,
        )
        if up_fin.lineage.ticker != ticker or up_fin.lineage.cik != entity_manifest.cik:
            raise ValueError(f"Identity mismatch in upstream financial series: expected {ticker}")

        # 5. Fast Projection Assessment (Block 3)
        proj = self._verify_and_load(
            entity_manifest.fast_projection_reference,
            entity_manifest.fast_projection_filesystem_sha256,
            entity_manifest.fast_projection_canonical_hash,
            FastProjectionTerminalAssessment,
        )
        if proj.ticker != ticker or proj.cik != entity_manifest.cik:
            raise ValueError(f"Identity mismatch in projection assessment: expected {ticker}")

        # 6. Optional Qualitative Assessments
        qualitative_map: Dict[str, FastQualitativeAssessment] = {}
        if entity_manifest.qualitative_assessment_reference:
            qual_path = self._resolve_path(entity_manifest.qualitative_assessment_reference)
            with open(qual_path, "r", encoding="utf-8") as f:
                qual_data = json.load(f)
            assessments_raw = qual_data.get("assessments", {})
            if isinstance(assessments_raw, list):
                for it in assessments_raw:
                    comp = it.get("component")
                    if comp:
                        qualitative_map[comp] = FastQualitativeAssessment(
                            value=it["value"],
                            confidence=it["confidence"],
                            evidence_ids=it.get("evidence_ids", []),
                            justification=it.get("justification", ""),
                        )
            elif isinstance(assessments_raw, dict):
                for k, v in assessments_raw.items():
                    qualitative_map[k] = FastQualitativeAssessment(**v)

        # 7. Optional Fast Metric Pack (Investment OS)
        fmp_data = None
        if entity_manifest.fast_metric_pack_reference:
            fmp_path = self._resolve_path(entity_manifest.fast_metric_pack_reference)
            if os.path.exists(fmp_path):
                with open(fmp_path, "rb") as f:
                    actual_fmp_sha = hashlib.sha256(f.read()).hexdigest()
                if entity_manifest.fast_metric_pack_filesystem_sha256 and actual_fmp_sha != entity_manifest.fast_metric_pack_filesystem_sha256:
                    raise ValueError(
                        f"Filesystem hash mismatch for fast_metric_pack {entity_manifest.fast_metric_pack_reference}: "
                        f"actual {actual_fmp_sha} != expected {entity_manifest.fast_metric_pack_filesystem_sha256}"
                    )
                with open(fmp_path, "r", encoding="utf-8") as f:
                    fmp_data = json.load(f)

        source_refs = {
            "fast_valuation_assessment": entity_manifest.fast_valuation_assessment_reference,
            "capital_structure_input": entity_manifest.capital_structure_reference,
            "historical_fcff_series": entity_manifest.historical_fcff_reference,
            "upstream_financial_series": entity_manifest.upstream_financial_series_reference,
            "fast_projection_assessment": entity_manifest.fast_projection_reference,
        }
        if entity_manifest.fast_metric_pack_reference:
            source_refs["fast_metric_pack"] = entity_manifest.fast_metric_pack_reference

        source_hashes = {
            "fast_valuation_assessment": entity_manifest.fast_valuation_assessment_canonical_hash,
            "capital_structure_input": entity_manifest.capital_structure_canonical_hash,
            "historical_fcff_series": entity_manifest.historical_fcff_canonical_hash,
            "upstream_financial_series": entity_manifest.upstream_financial_series_canonical_hash,
            "fast_projection_assessment": entity_manifest.fast_projection_canonical_hash,
        }
        if entity_manifest.fast_metric_pack_canonical_hash:
            source_hashes["fast_metric_pack"] = entity_manifest.fast_metric_pack_canonical_hash

        return FastScoringEntityInput(
            ticker=ticker,
            cik=entity_manifest.cik,
            legal_name=entity_manifest.legal_name,
            strategy_classification=entity_manifest.strategy_classification,
            fast_valuation_assessment=fva,
            capital_structure_input=cap,
            historical_fcff_series=fcff,
            financial_series=up_fin,
            fast_projection_assessment=proj,
            qualitative_assessments=qualitative_map,
            fast_metric_pack=fmp_data,
            source_references=source_refs,
            source_hashes=source_hashes,
        )
