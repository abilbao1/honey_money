# -*- coding: utf-8 -*-
"""Fast Input Builder and Self-Contained FAST Input Parquet Schema.

Constructs self-contained fast_input.parquet from enriched Stage 1 Parquet
and local SEC snapshot at data_cutoff, enabling zero raw SEC access during
FAST scoring execution.
"""

import os
import json
import logging
from typing import Dict, Any, List, Optional, Tuple

import pyarrow as pa
import pyarrow.parquet as pq
import pandas as pd


from src.screening.candidate_loader import ENRICHED_CANDIDATE_SCHEMA
from src.scoring.preliminary_parquet_adapter import PreliminaryParquetToFastInputAdapter

logger = logging.getLogger(__name__)

# Self-contained FAST input columns added to the enriched candidate schema
FAST_INPUT_ADDITIONAL_COLUMNS: List[Tuple[str, pa.DataType]] = [
    ("is_self_contained_fast_input", pa.bool_()),
    ("legal_entity_name", pa.string()),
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
    ("distress_evidence_coverage", pa.string()),
    ("distress_gate_result", pa.string()),
    ("distress_lifecycle_status", pa.string()),
    ("distress_evidence_ledger_json", pa.string()),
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


class FastInputBuilder:
    """Builder for self-contained fast_input.parquet."""

    BUILDER_VERSION = "1.0.0"
    SCHEMA = FAST_INPUT_PARQUET_SCHEMA

    @classmethod
    def build_fast_input_parquet(
        cls,
        source_parquet_path: str,
        output_parquet_path: str,
        data_cutoff: str,
        companyfacts_zip_path: Optional[str] = None,
        staging_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Builds a self-contained fast_input.parquet from an enriched Stage 1 Parquet.

        Iterates over the rows of source_parquet_path, uses PreliminaryParquetToFastInputAdapter
        to adapt candidates, serializes financial series, metric packs, and metadata into rows,
        and writes output_parquet_path.
        """
        if not os.path.exists(source_parquet_path):
            raise FileNotFoundError(f"Source parquet not found: {source_parquet_path}")

        source_table = pq.read_table(source_parquet_path)
        source_df = source_table.to_pandas()

        adapter = PreliminaryParquetToFastInputAdapter(
            data_cutoff=data_cutoff,
            companyfacts_zip_path=companyfacts_zip_path,
            staging_dir=staging_dir,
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
                elif fname == "distress_evidence_coverage":
                    row_dict[fname] = meta.get("distress_evidence_coverage")
                elif fname == "distress_gate_result":
                    row_dict[fname] = meta.get("distress_gate_result")
                elif fname == "distress_lifecycle_status":
                    row_dict[fname] = meta.get("distress_lifecycle_status")
                elif fname == "distress_evidence_ledger_json":
                    row_dict[fname] = meta.get("distress_evidence_ledger_json")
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

        return {
            "source_parquet_path": os.path.abspath(source_parquet_path),
            "output_parquet_path": os.path.abspath(output_parquet_path),
            "data_cutoff": data_cutoff,
            "rows_count": rows_count,
            "eligible_rows_count": eligible_rows_count,
            "blocked_rows_count": blocked_rows_count,
            "schema_columns_count": len(FAST_INPUT_PARQUET_SCHEMA),
            "compression": "SNAPPY",
            "builder_version": cls.BUILDER_VERSION,
        }
