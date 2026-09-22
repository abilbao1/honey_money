# -*- coding: utf-8 -*-
"""PyArrow schemas for Federales Parquet v2 Architecture.

Enforces:
1. Zero untyped null columns (pa.null() prohibited).
2. Dictionary encoding for categorical fields and entity identifiers.
3. Native Arrow list types instead of stringified JSON.
4. Strict null preservation (prohibiting null-to-zero conversion).
"""

import pyarrow as pa

# Low-cardinality string dictionary type (statuses, units, forms, etc.)
dict_cat = pa.dictionary(pa.int8(), pa.string())

# Entity & metric identifier dictionary type (up to 2 billion entities/features)
dict_id = pa.dictionary(pa.int32(), pa.string())

# 1. Layer A: Facts Schema (Long Format)
FACTS_SCHEMA = pa.schema([
    pa.field("cik", dict_id, nullable=False),
    pa.field("canonical_ticker", dict_id, nullable=False),
    pa.field("fact_id", dict_id, nullable=False),
    pa.field("value", pa.float64(), nullable=True),
    pa.field("unit", dict_cat, nullable=False),
    pa.field("period_start", pa.string(), nullable=True),
    pa.field("period_end", pa.string(), nullable=False),
    pa.field("fiscal_year", pa.int32(), nullable=False),
    pa.field("fiscal_period", dict_cat, nullable=False),
    pa.field("form", dict_cat, nullable=False),
    pa.field("filed_at", pa.string(), nullable=False),
    pa.field("accession", pa.string(), nullable=False),
    pa.field("selected", pa.bool_(), nullable=False),
    pa.field("selection_reason", dict_cat, nullable=False),
    pa.field("point_in_time_eligible", pa.bool_(), nullable=False),
    pa.field("fact_version", dict_cat, nullable=False),
    pa.field("source_hash", pa.string(), nullable=False),
    pa.field("data_cutoff", dict_cat, nullable=False),
])

# 2. Layer B: Features Schema (Long/Hybrid Format)
FEATURES_SCHEMA = pa.schema([
    pa.field("cik", dict_id, nullable=False),
    pa.field("canonical_ticker", dict_id, nullable=False),
    pa.field("feature_id", dict_id, nullable=False),
    pa.field("feature_value", pa.float64(), nullable=True),
    pa.field("feature_status", dict_cat, nullable=False),
    pa.field("feature_coverage", pa.float64(), nullable=False),
    pa.field("formula_version", dict_cat, nullable=False),
    pa.field("input_bundle_hash", pa.string(), nullable=False),
    pa.field("warning_code", dict_cat, nullable=True),
    pa.field("data_cutoff", dict_cat, nullable=False),
    pa.field("policy_version", dict_cat, nullable=False),
    pa.field("calculated_at", pa.string(), nullable=False),
])

# 3. Layer C: Scores Schema (Wide Format)
SCORES_SCHEMA = pa.schema([
    pa.field("cik", dict_id, nullable=False),
    pa.field("canonical_ticker", dict_id, nullable=False),
    pa.field("policy_version", dict_cat, nullable=False),
    pa.field("policy_hash", pa.string(), nullable=False),
    pa.field("data_cutoff", dict_cat, nullable=False),
    pa.field("score_primary", pa.float64(), nullable=False),
    pa.field("score_sensitivity", pa.float64(), nullable=True),
    pa.field("D1", pa.float64(), nullable=False),
    pa.field("D2", pa.float64(), nullable=False),
    pa.field("D3", pa.float64(), nullable=False),
    pa.field("D4", pa.float64(), nullable=False),
    pa.field("validated_coverage", pa.float64(), nullable=False),
    pa.field("activation_eligible_coverage", pa.float64(), nullable=False),
    pa.field("coverage_tier", dict_cat, nullable=False),
    pa.field("result_status", dict_cat, nullable=False),
    pa.field("routing_status", dict_cat, nullable=False),
    pa.field("warning_summary", pa.string(), nullable=True),
    pa.field("input_bundle_hash", pa.string(), nullable=False),
    pa.field("output_payload_hash", pa.string(), nullable=False),
])

# 4. Layer D: Lineage Schema (Normalized / Native Arrow List)
LINEAGE_SCHEMA = pa.schema([
    pa.field("cik", dict_id, nullable=False),
    pa.field("calculation_id", pa.string(), nullable=False),
    pa.field("source_accessions", pa.list_(pa.string()), nullable=False),
    pa.field("source_fact_hashes", pa.list_(pa.string()), nullable=False),
    pa.field("formula_version", dict_cat, nullable=False),
    pa.field("code_hash", pa.string(), nullable=False),
    pa.field("input_bundle_hash", pa.string(), nullable=False),
    pa.field("output_hash", pa.string(), nullable=False),
    pa.field("created_at", pa.string(), nullable=False),
    pa.field("data_cutoff", dict_cat, nullable=False),
])

# 5. Layer A.2: Reconstructed Periods Schema
PERIODS_SCHEMA = pa.schema([
    pa.field("cik", dict_id, nullable=False),
    pa.field("canonical_ticker", dict_id, nullable=False),
    pa.field("period_type", dict_cat, nullable=False),
    pa.field("fact_id", dict_id, nullable=False),
    pa.field("fiscal_year", pa.int32(), nullable=False),
    pa.field("fiscal_period", dict_cat, nullable=False),
    pa.field("period_start", pa.string(), nullable=True),
    pa.field("period_end", pa.string(), nullable=False),
    pa.field("value", pa.float64(), nullable=True),
    pa.field("unit", dict_cat, nullable=False),
    pa.field("status", dict_cat, nullable=False),
    pa.field("reconstruction_method", dict_cat, nullable=False),
    pa.field("source_accessions", pa.list_(pa.string()), nullable=False),
    pa.field("point_in_time_eligible", pa.bool_(), nullable=False),
    pa.field("data_cutoff", dict_cat, nullable=False),
])

