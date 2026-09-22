# -*- coding: utf-8 -*-
"""Federales Parquet v2 Experimental Storage Engine.

Provides isolated, explicit PyArrow columnar persistence for Phase 1 experimental validation.
Writing to production paths is strictly prohibited by governance mandate DEC-20260921-010.
"""

from .schemas import (
    FACTS_SCHEMA,
    FEATURES_SCHEMA,
    SCORES_SCHEMA,
    LINEAGE_SCHEMA,
    PERIODS_SCHEMA,
)
from .writer import ParquetV2Writer
from .reader import ParquetV2Reader
from .validator import ParquetV2Validator
from .dual_comparator import DualCalculationComparator

__all__ = [
    "FACTS_SCHEMA",
    "FEATURES_SCHEMA",
    "SCORES_SCHEMA",
    "LINEAGE_SCHEMA",
    "PERIODS_SCHEMA",
    "ParquetV2Writer",
    "ParquetV2Reader",
    "ParquetV2Validator",
    "DualCalculationComparator",
]
