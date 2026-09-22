# -*- coding: utf-8 -*-
"""Parquet v2 Reader.

Provides performant columnar reads with:
- Column pruning (reading only requested fields).
- Predicate pushdown (filtering by CIK, cutoff, policy version at reader level).
- Strict null preservation (ensuring nulls are not converted to 0.0).
"""

import os
from typing import Any, Dict, List, Optional
import pyarrow as pa
import pyarrow.parquet as pq


class ParquetV2Reader:
    """Reader for Parquet v2 experimental tables."""

    def __init__(self, file_path: str):
        self.file_path = os.path.abspath(file_path)
        if not os.path.exists(self.file_path):
            raise FileNotFoundError(f"Parquet file not found: {self.file_path}")
        self.parquet_file = pq.ParquetFile(self.file_path)

    @property
    def schema(self) -> pa.Schema:
        return self.parquet_file.schema_arrow

    @property
    def num_rows(self) -> int:
        return self.parquet_file.metadata.num_rows

    @property
    def num_row_groups(self) -> int:
        return self.parquet_file.num_row_groups

    def read_all(self, columns: Optional[List[str]] = None) -> pa.Table:
        """Reads full table or pruned subset of columns."""
        return self.parquet_file.read(columns=columns)

    def read_by_cik(self, cik: str, columns: Optional[List[str]] = None) -> pa.Table:
        """Reads table filtered by 10-digit CIK with predicate pushdown."""
        filters = [("cik", "==", str(cik).zfill(10))]
        return pq.read_table(self.file_path, columns=columns, filters=filters)

    def read_by_policy_version(self, policy_version: str, columns: Optional[List[str]] = None) -> pa.Table:
        """Reads table filtered by policy version with predicate pushdown."""
        filters = [("policy_version", "==", policy_version)]
        return pq.read_table(self.file_path, columns=columns, filters=filters)

    def read_row_group(self, row_group_index: int, columns: Optional[List[str]] = None) -> pa.Table:
        """Reads a single row group for fine-grained chunk processing."""
        return self.parquet_file.read_row_group(row_group_index, columns=columns)

    def close(self):
        """Closes underlying parquet file handle."""
        if hasattr(self, "parquet_file") and self.parquet_file is not None:
            self.parquet_file.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
