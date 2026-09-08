"""Fast Valuation Authorization Contract v1 (Block 5).

Defines typed models, enums, policies, manifests, and validation containers for:
- Enterprise Value to Equity Value Bridge (net_debt short form).
- Equity Value per Share based on audited diluted shares outstanding.
- Valuation Range (Low, Mid, High from Bear, Base, Bull).
- Market Comparison (implied returns vs observed market price).
- Classification: VALIDATED, PROVISIONAL, INSUFFICIENT_DATA, INVALID.
- Fast Consumption Eligibility: FAST_ANALYSIS_AUTHORIZED, FAST_ANALYSIS_PROVISIONAL, NOT_AUTHORIZED.
- Strict Invariant: investment_decision_authorization = NOT_AUTHORIZED.
- Strict Invariant: No probabilities, no expected values, no buy/sell recommendations.
"""

import hashlib
import json
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional, Any, Dict
from pydantic import BaseModel, ConfigDict, Field, model_validator


class FastValuationStatusEnum(str, Enum):
    VALIDATED = "VALIDATED"
    PROVISIONAL = "PROVISIONAL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"


class FastConsumptionEligibilityEnum(str, Enum):
    FAST_ANALYSIS_AUTHORIZED = "FAST_ANALYSIS_AUTHORIZED"
    FAST_ANALYSIS_PROVISIONAL = "FAST_ANALYSIS_PROVISIONAL"
    NOT_AUTHORIZED = "NOT_AUTHORIZED"


class InvestmentDecisionAuthorizationEnum(str, Enum):
    NOT_AUTHORIZED = "NOT_AUTHORIZED"


class ValuationRangeStatusEnum(str, Enum):
    CALCULATED = "CALCULATED"
    NOT_CALCULATED = "NOT_CALCULATED"
    INVALID = "INVALID"


class MarketComparisonStatusEnum(str, Enum):
    PROVISIONAL = "PROVISIONAL"
    NOT_CALCULATED = "NOT_CALCULATED"
    STALE = "STALE"
    INVALID = "INVALID"


class ScenarioOrderingStatusEnum(str, Enum):
    VERIFIED = "VERIFIED"
    ORDERING_VIOLATED = "ORDERING_VIOLATED"
    NOT_EVALUATED = "NOT_EVALUATED"


class FastScenarioEquityValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_type: str
    enterprise_value: Optional[float] = None
    bridge_calculation_basis: Optional[str] = None
    net_debt: Optional[float] = None
    equity_value: Optional[float] = None
    diluted_shares_outstanding: Optional[float] = None
    equity_value_per_share: Optional[float] = None
    market_price: Optional[float] = None
    implied_return: Optional[float] = None
    currency: str
    calculation_status: str
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_scenario_equity(self) -> "FastScenarioEquityValue":
        if self.calculation_status == "PROVISIONAL":
            if self.enterprise_value is None or self.net_debt is None or self.equity_value is None:
                raise ValueError("PROVISIONAL requires non-null EV, net debt, and equity value")
            expected_eq = self.enterprise_value - self.net_debt
            if abs(self.equity_value - expected_eq) > max(1e-3, abs(expected_eq) * 1e-6):
                raise ValueError(f"equity_value mismatch: got {self.equity_value}, expected {expected_eq}")
            if self.diluted_shares_outstanding is not None and self.equity_value_per_share is not None:
                expected_ps = self.equity_value / self.diluted_shares_outstanding
                if abs(self.equity_value_per_share - expected_ps) > max(1e-6, abs(expected_ps) * 1e-6):
                    raise ValueError(f"per_share mismatch: got {self.equity_value_per_share}, expected {expected_ps}")
        elif self.calculation_status in ["INSUFFICIENT_DATA", "INVALID"]:
            if self.equity_value is not None or self.equity_value_per_share is not None:
                raise ValueError(f"{self.calculation_status} must have null equity_value and per_share")
        return self


class FastValuationRange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valuation_range_low: Optional[float] = None
    valuation_range_mid: Optional[float] = None
    valuation_range_high: Optional[float] = None
    currency: str
    valuation_range_status: ValuationRangeStatusEnum
    ordering_status: ScenarioOrderingStatusEnum

    @model_validator(mode="after")
    def validate_range(self) -> "FastValuationRange":
        if self.valuation_range_status == ValuationRangeStatusEnum.CALCULATED:
            if (
                self.valuation_range_low is None
                or self.valuation_range_mid is None
                or self.valuation_range_high is None
            ):
                raise ValueError("CALCULATED valuation range requires non-null low, mid, and high values")
            if not (self.valuation_range_low < self.valuation_range_mid < self.valuation_range_high):
                raise ValueError(
                    f"Valuation range ordering violation: {self.valuation_range_low} "
                    f"< {self.valuation_range_mid} < {self.valuation_range_high}"
                )
            if self.ordering_status != ScenarioOrderingStatusEnum.VERIFIED:
                raise ValueError("CALCULATED valuation range requires ordering_status = VERIFIED")
        return self


class FastMarketComparison(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market_price: Optional[float] = None
    market_data_date: Optional[str] = None
    currency: str
    bear_implied_return: Optional[float] = None
    base_implied_return: Optional[float] = None
    bull_implied_return: Optional[float] = None
    market_comparison_status: MarketComparisonStatusEnum
    limitations: List[str] = Field(default_factory=list)


class FastValuationAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    currency: str

    source_foundation_reference: str
    source_foundation_hash: str
    source_wacc_reference: str
    source_wacc_hash: str
    source_projection_reference: str
    source_projection_hash: str
    source_scenario_reference: str
    source_scenario_hash: str

    bear: FastScenarioEquityValue
    base: FastScenarioEquityValue
    bull: FastScenarioEquityValue

    valuation_range: FastValuationRange
    market_comparison: FastMarketComparison

    valuation_status: FastValuationStatusEnum
    fast_consumption_eligibility: FastConsumptionEligibilityEnum
    investment_decision_authorization: InvestmentDecisionAuthorizationEnum = (
        InvestmentDecisionAuthorizationEnum.NOT_AUTHORIZED
    )

    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)
    evidence_references: List[Dict[str, Any]] = Field(default_factory=list)

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def validate_assessment(self) -> "FastValuationAssessment":
        if self.investment_decision_authorization != InvestmentDecisionAuthorizationEnum.NOT_AUTHORIZED:
            raise ValueError("investment_decision_authorization must strictly be NOT_AUTHORIZED")

        if self.valuation_status == FastValuationStatusEnum.PROVISIONAL:
            if self.fast_consumption_eligibility != FastConsumptionEligibilityEnum.FAST_ANALYSIS_PROVISIONAL:
                raise ValueError("PROVISIONAL valuation requires fast_consumption_eligibility = FAST_ANALYSIS_PROVISIONAL")
            if (
                self.bear.equity_value_per_share is None
                or self.base.equity_value_per_share is None
                or self.bull.equity_value_per_share is None
            ):
                raise ValueError("PROVISIONAL valuation requires non-null equity values per share")
        elif self.valuation_status == FastValuationStatusEnum.INSUFFICIENT_DATA:
            if self.fast_consumption_eligibility != FastConsumptionEligibilityEnum.NOT_AUTHORIZED:
                raise ValueError("INSUFFICIENT_DATA requires fast_consumption_eligibility = NOT_AUTHORIZED")
            if len(self.blocking_reasons) == 0:
                raise ValueError("INSUFFICIENT_DATA requires non-empty blocking_reasons")
        return self

    def compute_canonical_content_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_content_hash() == self.artifact_content_hash


class FastValuationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    fast_valuation_engine_status: str = "OPERATIONAL_LIMITED_SCOPE"
    policy_id: str
    policy_version: str
    policy_hash: str
    manifest_reference: str

    entities_evaluated_count: int
    provisional_valuation_count: int
    insufficient_data_valuation_count: int
    invalid_valuation_count: int

    fast_consumption_provisional_count: int
    fast_consumption_not_authorized_count: int

    investment_decision_authorization: str = "NOT_AUTHORIZED"

    assessments: Dict[str, FastValuationAssessment] = Field(default_factory=dict)

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastValuationAuthorizationPolicyV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str = "fast_valuation_authorization_v1"
    version: str = "1.0.0"
    accepted_upstream_statuses: List[str]
    enterprise_to_equity_formula: str
    share_count_priority: List[str]
    valuation_status_rules: List[Dict[str, Any]]
    fast_consumption_rules: List[Dict[str, Any]]
    market_comparison_rules: Dict[str, Any]
    maximum_market_price_age_days: int
    allow_scenario_probabilities: bool = False
    allow_expected_value_calculation: bool = False
    allow_currency_conversion: bool = False
    allow_manual_override: bool = False
    investment_decision_authorization: str = "NOT_AUTHORIZED"
    artifact_content_hash: Optional[str] = None

    @model_validator(mode="after")
    def validate_policy(self) -> "FastValuationAuthorizationPolicyV1":
        if self.allow_scenario_probabilities is not False:
            raise ValueError("allow_scenario_probabilities must be False")
        if self.allow_expected_value_calculation is not False:
            raise ValueError("allow_expected_value_calculation must be False")
        if self.allow_currency_conversion is not False:
            raise ValueError("allow_currency_conversion must be False")
        if self.allow_manual_override is not False:
            raise ValueError("allow_manual_override must be False")
        if self.investment_decision_authorization != "NOT_AUTHORIZED":
            raise ValueError("investment_decision_authorization must be NOT_AUTHORIZED")
        if self.share_count_priority != ["DILUTED_SHARES_OUTSTANDING", "BASIC_SHARES_PROVISIONAL"]:
            raise ValueError("share_count_priority must be ['DILUTED_SHARES_OUTSTANDING', 'BASIC_SHARES_PROVISIONAL']")
        return self

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastValuationManifestEntity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    fast_valuation_base_reference: str
    fast_valuation_base_filesystem_sha256: str
    fast_valuation_base_canonical_hash: str
    capital_structure_bridge_reference: str
    capital_structure_bridge_filesystem_sha256: str
    capital_structure_bridge_canonical_hash: str
    capital_structure_input_reference: str
    capital_structure_input_filesystem_sha256: str
    capital_structure_input_canonical_hash: str
    fast_wacc_reference: str
    fast_wacc_filesystem_sha256: str
    fast_wacc_canonical_hash: str
    fast_projection_reference: str
    fast_projection_filesystem_sha256: str
    fast_projection_canonical_hash: str
    fast_scenarios_reference: str
    fast_scenarios_filesystem_sha256: str
    fast_scenarios_canonical_hash: str
    market_reference: str
    market_filesystem_sha256: str
    market_canonical_hash: str


class FastValuationManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_id: str
    version: str
    source_fast_valuation_foundation_run_id: str
    source_fast_wacc_run_id: str
    source_fast_projection_run_id: str
    source_fast_scenarios_run_id: str
    output_run_id: str
    policy_reference: str
    policy_filesystem_sha256: str
    policy_canonical_hash: str
    entities: List[FastValuationManifestEntity]
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


FastValuationAuthorizationManifest = FastValuationManifest

