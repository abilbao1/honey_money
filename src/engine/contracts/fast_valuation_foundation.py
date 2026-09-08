"""Fast Valuation Foundation Contract v1 (Block 1).

Defines the core models, policies, manifests, and enums for Fast Valuation Foundation:
- Authorization of Valuation FCFF candidates into Fast Valuation Bases.
- Inventory of Capital Structure components (cash, debt, investments, shares).
- Verifiable Enterprise-to-Equity Bridge (net debt, EV -> Equity Value formula).
- Strict non-execution of DCF, WACC, and projections in Block 1.
"""

import hashlib
import json
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional, Any, Dict
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.engine.contracts.valuation_fcff_input_candidate import (
    ValuationInputRoleEnum,
    ValuationInputCandidateStatusEnum,
)
from src.engine.contracts.productive_fcff_normalization import NormalizationRoleEnum
from src.engine.contracts.fcff_methodological_certification_v2 import MethodologicalCertificationStatusEnum


class FastValuationBaseAuthorizationStatusEnum(str, Enum):
    FAST_VALUATION_BASE_AUTHORIZED = "FAST_VALUATION_BASE_AUTHORIZED"
    PROVISIONAL = "PROVISIONAL"
    BLOCKED = "BLOCKED"
    INVALID_SOURCE = "INVALID_SOURCE"


class ProjectionAnchorTreatmentEnum(str, Enum):
    BASE_YEAR_NORMALIZED_FCFF_PROJECTION_BASE = "BASE_YEAR_NORMALIZED_FCFF_PROJECTION_BASE"
    MID_CYCLE_REFERENCE_REQUIRES_SCENARIO_CONTEXT = "MID_CYCLE_REFERENCE_REQUIRES_SCENARIO_CONTEXT"
    UNSPECIFIED = "UNSPECIFIED"


class CapitalItemAvailabilityStatusEnum(str, Enum):
    AVAILABLE_VERIFIED = "AVAILABLE_VERIFIED"
    AVAILABLE_PROVISIONAL = "AVAILABLE_PROVISIONAL"
    MISSING = "MISSING"
    STALE = "STALE"
    INCONSISTENT = "INCONSISTENT"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class InvestmentAssetClassificationEnum(str, Enum):
    CASH_EQUIVALENT = "CASH_EQUIVALENT"
    ELIGIBLE_SHORT_TERM_INVESTMENT = "ELIGIBLE_SHORT_TERM_INVESTMENT"
    OPERATING_RESTRICTED_CASH = "OPERATING_RESTRICTED_CASH"
    LONG_TERM_STRATEGIC_INVESTMENT = "LONG_TERM_STRATEGIC_INVESTMENT"
    NON_OPERATING_ASSET = "NON_OPERATING_ASSET"
    UNRESOLVED = "UNRESOLVED"


class SharesInputStatusEnum(str, Enum):
    AVAILABLE_DILUTED_SHARES = "AVAILABLE_DILUTED_SHARES"
    PROVISIONAL_BASIC_SHARES = "PROVISIONAL_BASIC_SHARES"
    BLOCKED_MISSING_SHARE_COUNT = "BLOCKED_MISSING_SHARE_COUNT"


class BridgeReadinessStatusEnum(str, Enum):
    READY = "READY"
    PROVISIONAL = "PROVISIONAL"
    BLOCKED = "BLOCKED"
    INVALID_SOURCE = "INVALID_SOURCE"


class BridgeCalculationStatusEnum(str, Enum):
    INPUTS_PREPARED = "INPUTS_PREPARED"
    NOT_CALCULATED_PENDING_ENTERPRISE_VALUE = "NOT_CALCULATED_PENDING_ENTERPRISE_VALUE"
    BLOCKED = "BLOCKED"


class ValuationConnectionStatusEnum(str, Enum):
    PREPARED_NOT_EXECUTED = "PREPARED_NOT_EXECUTED"
    CONNECTED = "CONNECTED"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"


class FastValuationRunStatusEnum(str, Enum):
    COMPLETED_LIMITED_SCOPE = "COMPLETED_LIMITED_SCOPE"
    COMPLETED_WITH_BLOCKED_ENTITIES = "COMPLETED_WITH_BLOCKED_ENTITIES"
    INVALID_RUN = "INVALID_RUN"


class CapitalItemDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_name: str
    value: Optional[float] = None
    availability_status: CapitalItemAvailabilityStatusEnum
    classification: Optional[InvestmentAssetClassificationEnum] = None
    source_reference: Optional[str] = None
    source_hash: Optional[str] = None
    as_of_date: Optional[str] = None
    confidence: Optional[str] = None
    notes: Optional[str] = None

    @model_validator(mode="after")
    def validate_item(self) -> "CapitalItemDetail":
        if self.availability_status == CapitalItemAvailabilityStatusEnum.AVAILABLE_VERIFIED:
            if self.value is None:
                raise ValueError(f"{self.item_name}: AVAILABLE_VERIFIED requires non-null value")
        elif self.availability_status == CapitalItemAvailabilityStatusEnum.MISSING:
            if self.value is not None:
                raise ValueError(f"{self.item_name}: MISSING item must have None value, got {self.value}")
        return self


class FastValuationBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str

    source_candidate_run_id: str
    source_candidate_reference: str
    source_candidate_filesystem_sha256: str
    source_candidate_canonical_hash: str

    valuation_input_role: ValuationInputRoleEnum
    source_normalization_role: NormalizationRoleEnum
    normalized_fcff: float
    currency: str

    authorization_status: FastValuationBaseAuthorizationStatusEnum
    projection_anchor_treatment: ProjectionAnchorTreatmentEnum
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def validate_base(self) -> "FastValuationBase":
        if self.authorization_status == FastValuationBaseAuthorizationStatusEnum.FAST_VALUATION_BASE_AUTHORIZED:
            if self.normalized_fcff is None:
                raise ValueError("FAST_VALUATION_BASE_AUTHORIZED requires normalized_fcff")
            if len(self.blocking_reasons) > 0:
                raise ValueError(f"FAST_VALUATION_BASE_AUTHORIZED cannot have blocking reasons: {self.blocking_reasons}")
            if self.projection_anchor_treatment == ProjectionAnchorTreatmentEnum.UNSPECIFIED:
                raise ValueError("FAST_VALUATION_BASE_AUTHORIZED requires explicit projection_anchor_treatment")
        elif self.authorization_status == FastValuationBaseAuthorizationStatusEnum.BLOCKED:
            if len(self.blocking_reasons) == 0:
                raise ValueError("BLOCKED base requires blocking_reasons")
        return self

    def compute_canonical_content_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_content_hash() == self.artifact_content_hash


class CapitalStructureInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str

    cash_and_cash_equivalents: CapitalItemDetail
    eligible_short_term_investments: CapitalItemDetail
    total_debt: CapitalItemDetail
    minority_interest: CapitalItemDetail
    preferred_equity: CapitalItemDetail
    eligible_non_operating_assets: CapitalItemDetail
    diluted_shares_outstanding: CapitalItemDetail

    currency: str
    balance_sheet_date: Optional[str] = None
    shares_date: Optional[str] = None
    source_references: List[str] = Field(default_factory=list)
    input_status: BridgeReadinessStatusEnum
    shares_input_status: SharesInputStatusEnum
    blocking_reasons: List[str] = Field(default_factory=list)

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def compute_canonical_content_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_content_hash() == self.artifact_content_hash


class EnterpriseToEquityBridge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    valuation_base_reference: str
    capital_structure_reference: str

    net_debt: Optional[float] = None
    enterprise_value: Optional[float] = None
    equity_value: Optional[float] = None
    equity_value_per_share: Optional[float] = None

    enterprise_to_equity_formula: str = (
        "equity_value = enterprise_value - total_debt + cash_and_cash_equivalents + "
        "eligible_short_term_investments - minority_interest - preferred_equity + eligible_non_operating_assets"
    )
    net_debt_formula: str = "net_debt = total_debt - cash_and_cash_equivalents - eligible_short_term_investments"
    equity_value_per_share_formula: str = "equity_value_per_share = equity_value / diluted_shares_outstanding"

    bridge_readiness_status: BridgeReadinessStatusEnum
    calculation_status: BridgeCalculationStatusEnum
    blocking_reasons: List[str] = Field(default_factory=list)

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def validate_invariants(self) -> "EnterpriseToEquityBridge":
        if self.enterprise_value is not None:
            raise ValueError("enterprise_value must be None in Block 1 (pending DCF)")
        if self.equity_value is not None:
            raise ValueError("equity_value must be None in Block 1 (pending DCF)")
        if self.equity_value_per_share is not None:
            raise ValueError("equity_value_per_share must be None in Block 1 (pending DCF)")

        if self.bridge_readiness_status == BridgeReadinessStatusEnum.READY:
            if self.net_debt is None:
                raise ValueError("READY bridge requires computed net_debt")
        elif self.bridge_readiness_status == BridgeReadinessStatusEnum.BLOCKED:
            if len(self.blocking_reasons) == 0:
                raise ValueError("BLOCKED bridge requires blocking_reasons")

        return self

    def compute_canonical_content_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_content_hash() == self.artifact_content_hash


class FastValuationFoundationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    policy_id: str
    policy_version: str
    policy_hash: str
    manifest_reference: str

    fcff_authorized_for_fast_valuation_count: int
    fcff_blocked_count: int
    capital_structure_ready_count: int
    capital_structure_provisional_count: int
    capital_structure_blocked_count: int

    dcf_calculation_status: str = "NOT_STARTED_PENDING_WACC_AND_PROJECTIONS"

    bases: Dict[str, FastValuationBase] = Field(default_factory=dict)
    capital_structures: Dict[str, CapitalStructureInput] = Field(default_factory=dict)
    bridges: Dict[str, EnterpriseToEquityBridge] = Field(default_factory=dict)

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastValuationFoundationPolicyV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str = "fast_valuation_foundation_v1"
    version: str = "1.0.0"
    accepted_candidate_statuses: List[ValuationInputCandidateStatusEnum]
    accepted_certification_statuses: List[MethodologicalCertificationStatusEnum]
    accepted_valuation_input_roles: List[ValuationInputRoleEnum]
    capital_structure_required_fields: List[str]
    net_debt_rules: Dict[str, Any]
    enterprise_to_equity_rules: Dict[str, Any]
    cash_eligibility_rules: Dict[str, Any]
    share_count_fallback_policy: Dict[str, Any]
    maximum_balance_sheet_age_days: int
    maximum_share_count_age_days: int
    allow_currency_conversion: bool = False
    allow_manual_override: bool = False
    valuation_connection_status: ValuationConnectionStatusEnum = ValuationConnectionStatusEnum.PREPARED_NOT_EXECUTED
    artifact_content_hash: Optional[str] = None

    @model_validator(mode="after")
    def validate_policy_invariants(self) -> "FastValuationFoundationPolicyV1":
        if self.allow_currency_conversion is not False:
            raise ValueError("Policy must prohibit currency conversion (allow_currency_conversion=False).")
        if self.allow_manual_override is not False:
            raise ValueError("Policy must prohibit manual override (allow_manual_override=False).")
        if self.valuation_connection_status != ValuationConnectionStatusEnum.PREPARED_NOT_EXECUTED:
            raise ValueError("Policy requires valuation_connection_status=PREPARED_NOT_EXECUTED.")
        return self

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastValuationFoundationManifestEntity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    candidate_reference: str
    candidate_filesystem_sha256: str
    candidate_canonical_hash: str
    financial_series_reference: str
    financial_series_filesystem_sha256: str


class FastValuationFoundationManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_id: str
    version: str
    source_candidate_run_id: str
    output_run_id: str
    policy_reference: str
    policy_filesystem_sha256: str
    policy_canonical_hash: str
    entities: List[FastValuationFoundationManifestEntity]
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash
