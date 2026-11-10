# -*- coding: utf-8 -*-
"""Fast Input Builder and Self-Contained FAST Input Parquet Schema Re-export.

Provides canonical imports for FastInputBuilder and FAST_INPUT_PARQUET_SCHEMA
under src.engine.scoring namespace.
"""

from src.stage1.fast_input_builder import (
    FAST_INPUT_ADDITIONAL_COLUMNS,
    FAST_INPUT_PARQUET_SCHEMA,
    FastInputBuilder,
    compute_fast_input_row_sha256,
)

__all__ = [
    "FAST_INPUT_ADDITIONAL_COLUMNS",
    "FAST_INPUT_PARQUET_SCHEMA",
    "FastInputBuilder",
    "compute_fast_input_row_sha256",
]
