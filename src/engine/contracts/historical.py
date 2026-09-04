"""
Historical contracts integration module.
Exposes canonical consumption models from historical_consumption.py
and provides backwards-compatibility aliases.
"""

from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field

from src.engine.contracts.historical_consumption import (
    FactObservationRef,
    HistoricalObservationInput,
    HistoricalDerivedMetricInput,
    CashFlowComponentCoverageInput,
    HistoricalYearInput,
    HistoricalLineageInput,
    HistoricalCoverageSummaryInput,
    HistoricalFinancialSeriesInput,
    HistoricalArtifactReference,
    HistoricalContractAuditResult,
)

class CandidateObservation(BaseModel):
    source_tag: str
    concept: str
    form: str
    filed_date: str
    accession_number: str
    val: float
    unit: str = "USD"
    status: str
    reason: str

# Backwards-compatibility aliases
MetricObservation = HistoricalObservationInput
DerivedFinancialMetric = HistoricalDerivedMetricInput
HistoricalAnnualPeriod = HistoricalYearInput
HistoricalLineage = HistoricalLineageInput
HistoricalCoverageSummary = HistoricalCoverageSummaryInput
HistoricalFinancialSeriesContract = HistoricalFinancialSeriesInput
UpstreamHistoricalContractAudit = HistoricalContractAuditResult

__all__ = [
    "FactObservationRef",
    "CandidateObservation",
    "HistoricalObservationInput",
    "HistoricalDerivedMetricInput",
    "CashFlowComponentCoverageInput",
    "HistoricalYearInput",
    "HistoricalLineageInput",
    "HistoricalCoverageSummaryInput",
    "HistoricalFinancialSeriesInput",
    "HistoricalArtifactReference",
    "HistoricalContractAuditResult",
    "MetricObservation",
    "DerivedFinancialMetric",
    "HistoricalAnnualPeriod",
    "HistoricalLineage",
    "HistoricalCoverageSummary",
    "HistoricalFinancialSeriesContract",
    "UpstreamHistoricalContractAudit",
]
