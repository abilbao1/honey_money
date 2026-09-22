# -*- coding: utf-8 -*-
"""Parquet v2 Writer.

Writes canonical tables to data/experimental/parquet_v2/ with:
- PyArrow typed schema enforcement.
- Dictionary encoding.
- Row group sizing.
- ZSTD (level 3) or Snappy compression.
- Strict isolation from production paths.
"""

import os
from typing import Any, Dict, List, Optional, Tuple
import pyarrow as pa
import pyarrow.parquet as pq
import pyarrow.compute as pc

from .schemas import (
    FACTS_SCHEMA,
    FEATURES_SCHEMA,
    SCORES_SCHEMA,
    LINEAGE_SCHEMA,
    PERIODS_SCHEMA,
)
from .validator import ParquetV2Validator, ContractViolationError


class ParquetV2Writer:
    """Writer for Parquet v2 experimental tables."""

    STORAGE_ROOT = os.path.abspath(os.path.join(
        os.path.dirname(__file__), "..", "..", "..", "..", "data", "experimental", "parquet_v2"
    ))

    def __init__(self, base_dir: Optional[str] = None):
        self.base_dir = os.path.abspath(base_dir) if base_dir else self.STORAGE_ROOT
        os.makedirs(self.base_dir, exist_ok=True)
        # Verify isolation
        ParquetV2Validator.validate_destination_path(os.path.join(self.base_dir, "test.parquet"))

    def _sort_table(self, table: pa.Table, sort_keys: List[Tuple[str, str]]) -> pa.Table:
        """Sorts a table while handling dictionary-encoded columns cleanly."""
        if table.num_rows <= 1:
            return table
        sort_arrays = {}
        for i, (col_name, _) in enumerate(sort_keys):
            col = table[col_name]
            if isinstance(col.type, pa.DictionaryType):
                col = pc.cast(col, col.type.value_type)
            sort_arrays[f"k_{i}"] = col
        keys_table = pa.table(sort_arrays)
        key_sort_options = [(f"k_{i}", order) for i, (_, order) in enumerate(sort_keys)]
        indices = pc.sort_indices(keys_table, sort_keys=key_sort_options)
        return pc.take(table, indices)

    def write_facts(
        self,
        table_or_records: Any,
        filename: str = "company_facts.parquet",
        compression: str = "zstd",
        compression_level: int = 3,
        row_group_size: int = 50000,
    ) -> str:
        """Writes company_facts table."""
        table = self._ensure_table(table_or_records, FACTS_SCHEMA)
        ParquetV2Validator.validate_table(
            table,
            FACTS_SCHEMA,
            primary_key=["cik", "fact_id", "fiscal_year", "fiscal_period", "data_cutoff", "accession"],
            table_name="company_facts"
        )
        sorted_table = self._sort_table(
            table,
            sort_keys=[
                ("cik", "ascending"),
                ("data_cutoff", "ascending"),
                ("fact_id", "ascending"),
                ("fiscal_year", "ascending"),
                ("fiscal_period", "ascending")
            ]
        )
        return self._write_parquet(
            sorted_table,
            filename,
            compression=compression,
            compression_level=compression_level,
            row_group_size=row_group_size
        )

    def write_features(
        self,
        table_or_records: Any,
        filename: str = "company_features.parquet",
        compression: str = "zstd",
        compression_level: int = 3,
        row_group_size: int = 50000,
    ) -> str:
        """Writes company_features table."""
        table = self._ensure_table(table_or_records, FEATURES_SCHEMA)
        ParquetV2Validator.validate_table(
            table,
            FEATURES_SCHEMA,
            primary_key=["cik", "feature_id", "data_cutoff", "formula_version"],
            table_name="company_features"
        )
        sorted_table = self._sort_table(
            table,
            sort_keys=[
                ("cik", "ascending"),
                ("data_cutoff", "ascending"),
                ("feature_id", "ascending")
            ]
        )
        return self._write_parquet(
            sorted_table,
            filename,
            compression=compression,
            compression_level=compression_level,
            row_group_size=row_group_size
        )

    def write_scores(
        self,
        table_or_records: Any,
        filename: str = "company_scores.parquet",
        compression: str = "zstd",
        compression_level: int = 3,
        row_group_size: int = 50000,
    ) -> str:
        """Writes company_scores table."""
        table = self._ensure_table(table_or_records, SCORES_SCHEMA)
        ParquetV2Validator.validate_table(
            table,
            SCORES_SCHEMA,
            primary_key=["cik", "policy_version", "data_cutoff"],
            table_name="company_scores"
        )
        sorted_table = self._sort_table(
            table,
            sort_keys=[
                ("policy_version", "ascending"),
                ("data_cutoff", "ascending"),
                ("cik", "ascending")
            ]
        )
        return self._write_parquet(
            sorted_table,
            filename,
            compression=compression,
            compression_level=compression_level,
            row_group_size=row_group_size
        )

    def write_lineage(
        self,
        table_or_records: Any,
        filename: str = "company_lineage.parquet",
        compression: str = "zstd",
        compression_level: int = 3,
        row_group_size: int = 50000,
    ) -> str:
        """Writes company_lineage table."""
        table = self._ensure_table(table_or_records, LINEAGE_SCHEMA)
        ParquetV2Validator.validate_table(
            table,
            LINEAGE_SCHEMA,
            primary_key=["cik", "calculation_id", "data_cutoff"],
            table_name="company_lineage"
        )
        sorted_table = self._sort_table(
            table,
            sort_keys=[
                ("cik", "ascending"),
                ("data_cutoff", "ascending"),
                ("calculation_id", "ascending")
            ]
        )
        return self._write_parquet(
            sorted_table,
            filename,
            compression=compression,
            compression_level=compression_level,
            row_group_size=row_group_size
        )

    def write_periods(
        self,
        table_or_records: Any,
        filename: str = "company_periods.parquet",
        compression: str = "zstd",
        compression_level: int = 3,
        row_group_size: int = 50000,
    ) -> str:
        """Writes reconstructed periods table."""
        table = self._ensure_table(table_or_records, PERIODS_SCHEMA)
        ParquetV2Validator.validate_table(
            table,
            PERIODS_SCHEMA,
            primary_key=["cik", "period_type", "fact_id", "fiscal_year", "fiscal_period", "period_end", "data_cutoff"],
            table_name="company_periods"
        )
        sorted_table = self._sort_table(
            table,
            sort_keys=[
                ("cik", "ascending"),
                ("data_cutoff", "ascending"),
                ("period_type", "ascending"),
                ("fact_id", "ascending"),
                ("fiscal_year", "ascending"),
                ("fiscal_period", "ascending")
            ]
        )
        return self._write_parquet(
            sorted_table,
            filename,
            compression=compression,
            compression_level=compression_level,
            row_group_size=row_group_size
        )

    def _ensure_table(self, data: Any, schema: pa.Schema) -> pa.Table:
        """Converts dict or list of dicts to pa.Table using the explicit schema."""
        if isinstance(data, pa.Table):
            return data
        elif isinstance(data, list):
            # List of dict records
            pydict = {field.name: [row.get(field.name) for row in data] for field in schema}
            return pa.Table.from_pydict(pydict, schema=schema)
        elif isinstance(data, dict):
            # Dict of columns
            return pa.Table.from_pydict(data, schema=schema)
        else:
            raise TypeError(f"Unsupported data type for Parquet conversion: {type(data)}")

    def _write_parquet(
        self,
        table: pa.Table,
        filename: str,
        compression: str,
        compression_level: int,
        row_group_size: int
    ) -> str:
        out_path = os.path.join(self.base_dir, filename)
        ParquetV2Validator.validate_destination_path(out_path)

        # Prohibit tiny partition filenames indicating partitioning by CIK
        if "cik=" in filename.lower():
            raise ContractViolationError(
                "PARTITIONING VIOLATION: Micro-partitioning by CIK is prohibited to prevent file fragmentation."
            )

        pq.write_table(
            table,
            out_path,
            compression=compression,
            compression_level=compression_level if compression.lower() == "zstd" else None,
            row_group_size=row_group_size,
            use_dictionary=True,
            version="2.6"
        )
        return out_path
