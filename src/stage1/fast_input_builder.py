# -*- coding: utf-8 -*-
"""Fast Input Builder and Self-Contained FAST Input Parquet Schema.

Constructs self-contained fast_input.parquet from enriched Stage 1 Parquet
and local SEC snapshot at data_cutoff, enabling zero raw SEC access during
FAST scoring execution.
"""

import os
import sys
import json
import hashlib
import logging
from typing import Dict, Any, List, Optional, Tuple, Union

import pyarrow as pa
import pyarrow.parquet as pq
import pandas as pd

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.stage1.candidate_loader import ENRICHED_CANDIDATE_SCHEMA
from src.engine.scoring.preliminary_parquet_adapter import PreliminaryParquetToFastInputAdapter

logger = logging.getLogger(__name__)

# The 23 additional self-contained FAST input columns (including 5 H4 distress columns)
FAST_INPUT_ADDITIONAL_COLUMNS: List[Tuple[str, pa.DataType]] = [
    ("is_self_contained_fast_input", pa.bool_()),
    ("legal_entity_name", pa.string()),
    ("strategy_hash", pa.string()),
    ("universe_hash", pa.string()),
    ("preliminary_output_hash", pa.string()),
    ("financial_series_json", pa.string()),
    ("fast_metric_pack_json", pa.string()),
    ("series_continuity_status", pa.string()),
    ("series_verification_json", pa.string()),
    ("working_capital_analysis_json", pa.string()),
    ("source_accessions_json", pa.string()),
    ("precomputed_result_status", pa.string()),
    ("precomputed_population_bucket", pa.string()),
    ("precomputed_final_gate_status", pa.string()),
    ("precomputed_blocking_reason", pa.string()),
    ("precomputed_meta_json", pa.string()),
    ("input_bundle_hash", pa.string()),
    ("distress_evidence_coverage", pa.string()),
    ("distress_gate_result", pa.string()),
    ("distress_lifecycle_status", pa.string()),
    ("distress_evidence_ledger_json", pa.string()),
    ("distress_snapshot_sha256", pa.string()),
    ("fast_input_row_sha256", pa.string()),
]

# Explicit pyarrow schema combining ENRICHED_CANDIDATE_SCHEMA + FAST_INPUT_ADDITIONAL_COLUMNS
# Guaranteed 0 pa.null() columns
FAST_INPUT_PARQUET_SCHEMA = pa.schema(
    list(ENRICHED_CANDIDATE_SCHEMA)
    + [pa.field(name, dtype) for name, dtype in FAST_INPUT_ADDITIONAL_COLUMNS]
)

# Contractual invariant: strictly forbid any pa.null() columns in FAST_INPUT_PARQUET_SCHEMA
for _field in FAST_INPUT_PARQUET_SCHEMA:
    if pa.types.is_null(_field.type):
        raise ValueError(f"Prohibited pa.null() column detected in FAST_INPUT_PARQUET_SCHEMA: {_field.name}")


def compute_fast_input_row_sha256(row_dict: Dict[str, Any]) -> str:
    """Computes deterministic SHA-256 hash for a self-contained fast_input row."""
    hash_fields = {
        "cik": str(row_dict.get("cik", "")).strip().zfill(10),
        "ticker": str(row_dict.get("ticker", "")).strip().upper(),
        "data_cutoff": str(row_dict.get("data_cutoff", "")),
        "strategy_hash": str(row_dict.get("strategy_hash", "")),
        "universe_hash": str(row_dict.get("universe_hash", "")),
        "preliminary_output_hash": str(row_dict.get("preliminary_output_hash", "")),
        "precomputed_result_status": str(row_dict.get("precomputed_result_status", "")),
        "precomputed_population_bucket": str(row_dict.get("precomputed_population_bucket", "")),
        "precomputed_final_gate_status": str(row_dict.get("precomputed_final_gate_status", "")),
        "precomputed_blocking_reason": str(row_dict.get("precomputed_blocking_reason", "")),
        "input_bundle_hash": str(row_dict.get("input_bundle_hash", "")),
        "financial_series_json": row_dict.get("financial_series_json") or "",
        "fast_metric_pack_json": row_dict.get("fast_metric_pack_json") or "",
        "series_continuity_status": str(row_dict.get("series_continuity_status", "")),
        "series_verification_json": row_dict.get("series_verification_json") or "",
        "working_capital_analysis_json": row_dict.get("working_capital_analysis_json") or "",
        "source_accessions_json": row_dict.get("source_accessions_json") or "",
        "distress_evidence_coverage": str(row_dict.get("distress_evidence_coverage") or ""),
        "distress_gate_result": str(row_dict.get("distress_gate_result") or ""),
        "distress_lifecycle_status": str(row_dict.get("distress_lifecycle_status") or ""),
        "distress_evidence_ledger_json": str(row_dict.get("distress_evidence_ledger_json") or ""),
        "distress_snapshot_sha256": str(row_dict.get("distress_snapshot_sha256") or ""),
    }
    payload_str = json.dumps(hash_fields, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload_str.encode("utf-8")).hexdigest()


class FastInputBuilder:
    """Builder for self-contained fast_input.parquet."""

    BUILDER_VERSION = "1.0.0"
    SCHEMA = FAST_INPUT_PARQUET_SCHEMA

    @classmethod
    def compute_row_sha256(cls, row_dict: Dict[str, Any]) -> str:
        return compute_fast_input_row_sha256(row_dict)

    @classmethod
    def build_fast_input_parquet(
        cls,
        source_parquet_path: str,
        output_parquet_path: str,
        data_cutoff: str,
        companyfacts_zip_path: Optional[str] = None,
        strategy_hash: str = "UNKNOWN_STRATEGY_HASH",
        universe_hash: str = "UNKNOWN_UNIVERSE_HASH",
        preliminary_output_hash: str = "UNKNOWN_PRELIM_HASH",
        staging_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Builds a self-contained fast_input.parquet from an enriched Stage 1 Parquet.

        Iterates over the rows of source_parquet_path, uses PreliminaryParquetToFastInputAdapter
        to adapt candidates, serializes financial series, metric packs, and metadata into rows,
        computes deterministic fast_input_row_sha256, and writes output_parquet_path.
        """
        if not os.path.exists(source_parquet_path):
            raise FileNotFoundError(f"Source parquet not found: {source_parquet_path}")

        with open(source_parquet_path, "rb") as f:
            source_parquet_sha256 = hashlib.sha256(f.read()).hexdigest()

        source_table = pq.read_table(source_parquet_path)
        source_df = source_table.to_pandas()

        adapter = PreliminaryParquetToFastInputAdapter(
            data_cutoff=data_cutoff,
            companyfacts_zip_path=companyfacts_zip_path,
            staging_dir=staging_dir,
            strategy_hash=strategy_hash,
            universe_hash=universe_hash,
            preliminary_output_hash=preliminary_output_hash,
            forbid_raw_sec_access=False,
        )

        rows_count = len(source_df)
        eligible_rows_count = 0
        blocked_rows_count = 0
        output_rows: List[Dict[str, Any]] = []

        for _, row in source_df.iterrows():
            ent_in, meta = adapter.adapt_candidate(row)

            if ent_in is not None and meta.get("result_status") == "SCORED":
                eligible_rows_count += 1
                fin_dump = (
                    ent_in.financial_series.model_dump(mode="json")
                    if hasattr(ent_in.financial_series, "model_dump")
                    else ent_in.financial_series
                )
                financial_series_json = json.dumps(fin_dump, sort_keys=True, separators=(",", ":"))
                fast_metric_pack_json = json.dumps(ent_in.fast_metric_pack, sort_keys=True, separators=(",", ":"))
                input_bundle_hash = ent_in.source_hashes.get("input_bundle_hash") or meta.get("input_bundle_hash")
                series_continuity_status = meta.get("series_continuity_status")
                series_verification_json = (
                    json.dumps(meta.get("series_verification"), sort_keys=True, separators=(",", ":"))
                    if meta.get("series_verification")
                    else None
                )
                working_capital_analysis_json = (
                    json.dumps(meta.get("working_capital_analysis"), sort_keys=True, separators=(",", ":"))
                    if meta.get("working_capital_analysis")
                    else None
                )
                source_accessions_json = (
                    json.dumps(meta.get("source_accessions"), sort_keys=True, separators=(",", ":"))
                    if meta.get("source_accessions")
                    else None
                )
                precomputed_result_status = "SCORED"
                precomputed_population_bucket = "SCORED"
                precomputed_final_gate_status = meta.get("final_gate_status", "PASSED_FAST_STANDARD")
                precomputed_blocking_reason = None
            else:
                blocked_rows_count += 1
                financial_series_json = None
                fast_metric_pack_json = None
                input_bundle_hash = meta.get("input_bundle_hash")
                series_continuity_status = meta.get("series_continuity_status")
                series_verification_json = (
                    json.dumps(meta.get("series_verification"), sort_keys=True, separators=(",", ":"))
                    if meta.get("series_verification")
                    else None
                )
                working_capital_analysis_json = (
                    json.dumps(meta.get("working_capital_analysis"), sort_keys=True, separators=(",", ":"))
                    if meta.get("working_capital_analysis")
                    else None
                )
                source_accessions_json = (
                    json.dumps(meta.get("source_accessions"), sort_keys=True, separators=(",", ":"))
                    if meta.get("source_accessions")
                    else None
                )
                precomputed_result_status = meta.get("result_status")
                precomputed_population_bucket = meta.get("population_bucket")
                precomputed_final_gate_status = meta.get("final_gate_status")
                precomputed_blocking_reason = meta.get("blocking_reason")

            precomputed_meta_json = json.dumps(meta, sort_keys=True, separators=(",", ":"))

            row_dict: Dict[str, Any] = {}

            # Populate fields defined in FAST_INPUT_PARQUET_SCHEMA
            for field in FAST_INPUT_PARQUET_SCHEMA:
                fname = field.name
                ftype = field.type

                # 1. Self-contained specific FAST columns
                if fname == "is_self_contained_fast_input":
                    row_dict[fname] = True
                elif fname == "legal_entity_name":
                    row_dict[fname] = meta.get("legal_entity_name") or str(
                        row.get("company_name", row.get("ticker", ""))
                    )
                elif fname == "strategy_hash":
                    row_dict[fname] = strategy_hash
                elif fname == "universe_hash":
                    row_dict[fname] = universe_hash
                elif fname == "preliminary_output_hash":
                    row_dict[fname] = preliminary_output_hash
                elif fname == "financial_series_json":
                    row_dict[fname] = financial_series_json
                elif fname == "fast_metric_pack_json":
                    row_dict[fname] = fast_metric_pack_json
                elif fname == "series_continuity_status":
                    row_dict[fname] = series_continuity_status
                elif fname == "series_verification_json":
                    row_dict[fname] = series_verification_json
                elif fname == "working_capital_analysis_json":
                    row_dict[fname] = working_capital_analysis_json
                elif fname == "source_accessions_json":
                    row_dict[fname] = source_accessions_json
                elif fname == "precomputed_result_status":
                    row_dict[fname] = precomputed_result_status
                elif fname == "precomputed_population_bucket":
                    row_dict[fname] = precomputed_population_bucket
                elif fname == "precomputed_final_gate_status":
                    row_dict[fname] = precomputed_final_gate_status
                elif fname == "precomputed_blocking_reason":
                    row_dict[fname] = precomputed_blocking_reason
                elif fname == "precomputed_meta_json":
                    row_dict[fname] = precomputed_meta_json
                elif fname == "input_bundle_hash":
                    row_dict[fname] = input_bundle_hash
                elif fname == "distress_evidence_coverage":
                    row_dict[fname] = meta.get("distress_evidence_coverage")
                elif fname == "distress_gate_result":
                    row_dict[fname] = meta.get("distress_gate_result")
                elif fname == "distress_lifecycle_status":
                    row_dict[fname] = meta.get("distress_lifecycle_status")
                elif fname == "distress_evidence_ledger_json":
                    row_dict[fname] = meta.get("distress_evidence_ledger_json")
                elif fname == "distress_snapshot_sha256":
                    row_dict[fname] = meta.get("distress_snapshot_sha256")
                elif fname == "fast_input_row_sha256":
                    continue  # calculated after all other fields
                # 2. Stage 1 base columns
                elif pa.types.is_float64(ftype):
                    val = row.get(fname)
                    if val is None or pd.isna(val):
                        if fname == "revenue_ttm":
                            val = meta.get("resolved_revenue_ttm")
                        elif fname == "revenue_latest_annual":
                            val = meta.get("resolved_revenue_latest_annual")
                        elif fname == "operating_income_ttm":
                            val = meta.get("resolved_operating_income_ttm")
                        elif fname == "operating_income_latest_annual":
                            val = meta.get("resolved_operating_income_latest_annual")
                    if val is not None and not pd.isna(val):
                        try:
                            row_dict[fname] = float(val)
                        except (ValueError, TypeError):
                            row_dict[fname] = None
                    else:
                        row_dict[fname] = None
                elif pa.types.is_int64(ftype):
                    val = row.get(fname)
                    if val is not None and not pd.isna(val):
                        try:
                            row_dict[fname] = int(val)
                        except (ValueError, TypeError):
                            row_dict[fname] = None
                    else:
                        row_dict[fname] = None
                elif pa.types.is_boolean(ftype):
                    val = row.get(fname)
                    if val is not None and not pd.isna(val):
                        if isinstance(val, bool):
                            row_dict[fname] = val
                        elif str(val).strip().lower() in ("true", "1"):
                            row_dict[fname] = True
                        elif str(val).strip().lower() in ("false", "0"):
                            row_dict[fname] = False
                        else:
                            row_dict[fname] = None
                    else:
                        row_dict[fname] = None
                elif pa.types.is_string(ftype):
                    val = row.get(fname)
                    if val is None or pd.isna(val) or str(val).strip().lower() in ("nan", "none"):
                        if fname == "revenue_ttm_status":
                            val = meta.get("resolved_revenue_ttm_status")
                        elif fname == "revenue_latest_annual_status":
                            val = meta.get("resolved_revenue_latest_annual_status")
                        elif fname == "operating_income_ttm_status":
                            val = meta.get("resolved_operating_income_ttm_status")
                        elif fname == "operating_income_latest_annual_status":
                            val = meta.get("resolved_operating_income_latest_annual_status")
                        elif fname == "stage1_enrichment_status":
                            val = meta.get(
                                "stage1_enrichment_status",
                                "SUCCESS" if row.get("is_valid_for_analysis") else "FAILED",
                            )
                        elif fname == "cik":
                            val = str(row.get("cik", "")).strip().zfill(10)
                        elif fname == "ticker":
                            val = str(row.get("ticker", "")).strip().upper()
                        elif fname == "data_cutoff":
                            val = data_cutoff
                        else:
                            val = None
                    if val is not None and not pd.isna(val):
                        s = str(val).strip()
                        row_dict[fname] = s if s and s.lower() not in ("nan", "none") else None
                    else:
                        row_dict[fname] = None
                else:
                    row_dict[fname] = None

            # 3. Compute row SHA256 and store
            row_dict["fast_input_row_sha256"] = cls.compute_row_sha256(row_dict)
            output_rows.append(row_dict)

        # Build PyArrow Table
        arrays = []
        for field in FAST_INPUT_PARQUET_SCHEMA:
            col_vals = [r.get(field.name) for r in output_rows]
            arr = pa.array(col_vals, type=field.type)
            arrays.append(arr)

        out_table = pa.Table.from_arrays(arrays, schema=FAST_INPUT_PARQUET_SCHEMA)

        output_dir = os.path.dirname(os.path.abspath(output_parquet_path))
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)

        pq.write_table(out_table, output_parquet_path, compression="SNAPPY")

        with open(output_parquet_path, "rb") as f:
            fast_input_parquet_sha256 = hashlib.sha256(f.read()).hexdigest()

        return {
            "source_parquet_path": os.path.abspath(source_parquet_path),
            "source_parquet_sha256": source_parquet_sha256,
            "output_parquet_path": os.path.abspath(output_parquet_path),
            "fast_input_parquet_sha256": fast_input_parquet_sha256,
            "data_cutoff": data_cutoff,
            "strategy_hash": strategy_hash,
            "universe_hash": universe_hash,
            "preliminary_output_hash": preliminary_output_hash,
            "rows_count": rows_count,
            "eligible_rows_count": eligible_rows_count,
            "blocked_rows_count": blocked_rows_count,
            "schema_columns_count": len(FAST_INPUT_PARQUET_SCHEMA),
            "compression": "SNAPPY",
            "builder_version": cls.BUILDER_VERSION,
        }
