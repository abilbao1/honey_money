from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional, List, Dict, Any

class TagClassification(str, Enum):
    STANDARD = "STANDARD"
    ACCEPTED_ALIAS = "ACCEPTED_ALIAS"
    CUSTOM_MAPPED = "CUSTOM_MAPPED"
    UNSUPPORTED_CUSTOM = "UNSUPPORTED_CUSTOM"
    AMBIGUOUS = "AMBIGUOUS"

class PeriodType(str, Enum):
    DURATION = "DURATION"
    INSTANT = "INSTANT"

class PeriodQuality(str, Enum):
    NORMAL_FISCAL_YEAR = "NORMAL_FISCAL_YEAR"
    FIFTY_THREE_WEEK_YEAR = "FIFTY_THREE_WEEK_YEAR"
    SHORT_TRANSITION_PERIOD = "SHORT_TRANSITION_PERIOD"
    LONG_TRANSITION_PERIOD = "LONG_TRANSITION_PERIOD"
    FISCAL_YEAR_CHANGE = "FISCAL_YEAR_CHANGE"
    PARTIAL_PERIOD = "PARTIAL_PERIOD"
    NON_COMPARABLE_PERIOD = "NON_COMPARABLE_PERIOD"

class ObservationConfidence(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    AMBIGUOUS = "AMBIGUOUS"

class MetricAvailabilityState(str, Enum):
    REPORTED_VALUE = "REPORTED_VALUE"
    EXPLICIT_ZERO = "EXPLICIT_ZERO"
    NOT_REPORTED = "NOT_REPORTED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    UNRESOLVED = "UNRESOLVED"

class DiscardReason(str, Enum):
    POST_CUTOFF = "POST_CUTOFF"
    SUPERSEDED_BY_RESTATEMENT = "SUPERSEDED_BY_RESTATEMENT"
    INVALID_PERIOD_LENGTH = "INVALID_PERIOD_LENGTH"
    WRONG_UNIT = "WRONG_UNIT"
    DUPLICATE_LOWER_PRIORITY = "DUPLICATE_LOWER_PRIORITY"
    AMBIGUOUS_TAG = "AMBIGUOUS_TAG"
    NOT_ANNUAL_REPORT = "NOT_ANNUAL_REPORT"
    OUT_OF_RANGE_OR_UNMATCHED = "OUT_OF_RANGE_OR_UNMATCHED"

class DerivationStatus(str, Enum):
    CALCULATED = "CALCULATED"
    MISSING_COMPONENTS = "MISSING_COMPONENTS"
    INVALID_INPUT = "INVALID_INPUT"

class CoverageStatus(str, Enum):
    AVAILABLE_AND_RELIABLE = "AVAILABLE_AND_RELIABLE"
    AVAILABLE_WITH_WARNINGS = "AVAILABLE_WITH_WARNINGS"
    PARTIALLY_AVAILABLE = "PARTIALLY_AVAILABLE"
    DERIVABLE = "DERIVABLE"
    AMBIGUOUS = "AMBIGUOUS"
    NOT_AVAILABLE = "NOT_AVAILABLE"

class HistoricalObservation:
    def __init__(
        self,
        metric_id: str,
        value: Optional[float],
        unit: str,
        scale: Optional[int] = None,
        taxonomy: str = "us-gaap",
        source_concept: str = "",
        fiscal_year: int = 0,
        fiscal_period: str = "FY",
        period_start_date: Optional[str] = None,
        period_end_date: str = "",
        period_length_days: Optional[int] = None,
        filed_date: str = "",
        form: str = "",
        accession_number: str = "",
        frame: Optional[str] = None,
        source: str = "SEC-EDGAR",
        confidence: str = "HIGH",
        quality_flags: Optional[List[str]] = None,
        selection_reason: str = "PRIMARY_STANDARD_FILING",
        availability_state: str = "REPORTED_VALUE",
        debt_scope: Optional[str] = None,
        cash_scope: Optional[str] = None,
        component_observation_ids: Optional[List[str]] = None,
        # Keyword aliases
        source_tag: Optional[str] = None,
        period_start: Optional[str] = None,
        period_end: Optional[str] = None,
    ):
        self.metric_id = metric_id
        self.value = value
        self.unit = unit
        self.scale = scale
        self.taxonomy = taxonomy
        self.source_concept = source_tag if source_tag is not None else source_concept
        self.fiscal_year = fiscal_year
        self.fiscal_period = fiscal_period
        self.period_start_date = period_start if period_start is not None else period_start_date
        self.period_end_date = period_end if period_end is not None else period_end_date
        self.period_length_days = period_length_days
        self.filed_date = filed_date
        self.form = form
        self.accession_number = accession_number
        self.frame = frame
        self.source = source
        self.confidence = confidence
        self.quality_flags = list(quality_flags) if quality_flags is not None else []
        self.selection_reason = selection_reason
        self.debt_scope = debt_scope
        self.cash_scope = cash_scope
        self.component_observation_ids = list(component_observation_ids) if component_observation_ids is not None else []

        if self.value is not None:
            if self.value == 0.0:
                self.availability_state = MetricAvailabilityState.EXPLICIT_ZERO.value
            else:
                self.availability_state = MetricAvailabilityState.REPORTED_VALUE.value
        else:
            if not availability_state or availability_state == MetricAvailabilityState.REPORTED_VALUE.value:
                self.availability_state = MetricAvailabilityState.NOT_REPORTED.value
            else:
                self.availability_state = availability_state

    @property
    def source_tag(self) -> str:
        return self.source_concept

    @source_tag.setter
    def source_tag(self, val: str):
        self.source_concept = val

    @property
    def period_start(self) -> Optional[str]:
        return self.period_start_date

    @period_start.setter
    def period_start(self, val: Optional[str]):
        self.period_start_date = val

    @property
    def period_end(self) -> str:
        return self.period_end_date

    @period_end.setter
    def period_end(self, val: str):
        self.period_end_date = val

    @property
    def observation_id(self) -> str:
        acc = self.accession_number or "noacc"
        return f"{self.metric_id}_{self.fiscal_year}_{acc}"

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "observation_id": self.observation_id,
            "value": self.value,
            "unit": self.unit,
            "scale": self.scale,
            "taxonomy": self.taxonomy,
            "source_tag": self.source_tag,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "filed_date": self.filed_date,
            "form": self.form,
            "accession_number": self.accession_number,
            "frame": self.frame,
            "selection_reason": self.selection_reason,
            "confidence": self.confidence,
            "quality_flags": list(self.quality_flags),
            "availability_state": self.availability_state,
        }
        if self.debt_scope:
            d["debt_scope"] = self.debt_scope
        if self.cash_scope:
            d["cash_scope"] = self.cash_scope
        if self.component_observation_ids:
            d["component_observation_ids"] = list(self.component_observation_ids)
        return d

@dataclass
class DiscardedObservation:
    observation: Dict[str, Any]
    reason: str
    explanation: str

@dataclass
class DerivedMetricResult:
    metric_id: str
    fiscal_year: int
    value: Optional[float]
    formula_id: str
    formula_version: str
    component_observation_ids: List[str]
    status: str
    confidence: str
    missing_components: List[str] = field(default_factory=list)
    notes: str = ""
    label: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "metric_id": self.metric_id,
            "fiscal_year": self.fiscal_year,
            "value": self.value,
            "formula_id": self.formula_id,
            "formula_version": self.formula_version,
            "component_observation_ids": list(self.component_observation_ids),
            "status": self.status,
            "confidence": self.confidence,
            "missing_components": list(self.missing_components),
            "notes": self.notes
        }
        if self.label:
            d["label"] = self.label
        return d

@dataclass
class CashFlowComponentCoverage:
    fiscal_year: int
    components: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    effective_tax_rate: Optional[float] = None
    effective_tax_rate_status: str = "NOT_AVAILABLE"
    capitalized_interest_present: bool = False
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

@dataclass
class FiscalYearData:
    fiscal_year: int
    period_quality: str
    period_start: Optional[str]
    period_end: str
    period_length_days: int
    is_comparable: bool
    observations: Dict[str, Any] = field(default_factory=dict)
    derived_metrics: Dict[str, Any] = field(default_factory=dict)
    cash_flow_component_coverage: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "fiscal_year": self.fiscal_year,
            "period_quality": self.period_quality,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "period_length_days": self.period_length_days,
            "is_comparable": self.is_comparable,
            "observations": self.observations,
            "derived_metrics": self.derived_metrics,
            "cash_flow_component_coverage": self.cash_flow_component_coverage
        }

@dataclass
class HistoricalSeriesAudit:
    ticker: str
    cik: str
    data_cutoff: str
    discarded_observations: List[Dict[str, Any]] = field(default_factory=list)
    restatements_detected: List[Dict[str, Any]] = field(default_factory=list)
    period_anomalies: List[Dict[str, Any]] = field(default_factory=list)
    custom_or_ambiguous_tags_seen: List[Dict[str, Any]] = field(default_factory=list)

@dataclass
class HistoricalFinancialSeriesContract:
    ticker: str
    cik: str
    upstream_run_id: str
    contract_version: str = "1.0.0"
    source_dataset_hash: str = ""
    artifact_content_hash: str = ""
    extractor_version: str = "1.0.0"
    metrics_engine_version: str = "1.0.0"
    data_cutoff: str = ""
    generated_at: str = ""
    years: Dict[str, Any] = field(default_factory=dict)
    coverage_summary: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "contract_version": self.contract_version,
            "ticker": self.ticker,
            "cik": self.cik,
            "upstream_run_id": self.upstream_run_id,
            "source_dataset_hash": self.source_dataset_hash,
            "artifact_content_hash": self.artifact_content_hash,
            "extractor_version": self.extractor_version,
            "metrics_engine_version": self.metrics_engine_version,
            "data_cutoff": self.data_cutoff,
            "generated_at": self.generated_at,
            "years": self.years,
            "coverage_summary": self.coverage_summary
        }
