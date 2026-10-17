DEPRECATED_LEGACY_EXPORTER = True
CANONICAL_EXPORTER_MODULE = "src.stage1.historical_exporter"
CANONICAL_EXPORTER_CLASS = "HistoricalExporter"
CANONICAL_EXPORTER = "src.stage1.historical_exporter.HistoricalExporter"

from src.stage1.historical.models import (
    HistoricalFinancialSeriesContract,
    HistoricalSeriesAudit,
    HistoricalObservation,
    DiscardedObservation,
    DerivedMetricResult,
    CashFlowComponentCoverage,
    FiscalYearData,
    TagClassification,
    PeriodType,
    PeriodQuality,
    ObservationConfidence,
    MetricAvailabilityState,
    DiscardReason,
    DerivationStatus,
    CoverageStatus,
)
from src.stage1.historical.concept_catalog import (
    CATALOG,
    ConceptDefinition,
    TagDefinition,
    get_concept,
    get_all_concepts,
    get_all_tags_set,
    find_concepts_for_tag,
)
from src.stage1.historical.period_analyzer import (
    classify_period_quality,
    compute_period_length_days,
)
from src.stage1.historical.extractor import HistoricalSeriesExtractor
from src.stage1.historical.derivations import derive_annual_metrics
from src.stage1.historical.fcff_auditor import audit_cash_flow_components
from src.stage1.historical.exporter import (
    HistoricalSeriesExporter,
    compute_content_hash,
    verify_contract_hash
)

__all__ = [
    "DEPRECATED_LEGACY_EXPORTER",
    "CANONICAL_EXPORTER_MODULE",
    "CANONICAL_EXPORTER_CLASS",
    "CANONICAL_EXPORTER",
    "HistoricalFinancialSeriesContract",
    "HistoricalSeriesAudit",
    "HistoricalObservation",
    "DiscardedObservation",
    "DerivedMetricResult",
    "CashFlowComponentCoverage",
    "FiscalYearData",
    "TagClassification",
    "PeriodType",
    "PeriodQuality",
    "ObservationConfidence",
    "MetricAvailabilityState",
    "DiscardReason",
    "DerivationStatus",
    "CoverageStatus",
    "CATALOG",
    "ConceptDefinition",
    "TagDefinition",
    "get_concept",
    "get_all_concepts",
    "get_all_tags_set",
    "find_concepts_for_tag",
    "classify_period_quality",
    "compute_period_length_days",
    "HistoricalSeriesExtractor",
    "derive_annual_metrics",
    "audit_cash_flow_components",
    "HistoricalSeriesExporter",
    "compute_content_hash",
    "verify_contract_hash",
]
