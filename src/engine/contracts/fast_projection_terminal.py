"""Fast Projection & Terminal Value Contract v1 (Block 3).

Defines typed models, enums, policies, manifests, and validation containers for:
- Fast Explicit Projection (5-year horizon, annual FCFF path, explicit opening & projected values).
- Fast Growth Path Rules (typed mapping of valuation input role to declared provisional growth path).
- Fast Terminal Value (Gordon Growth model, invariant terminal_growth < wacc, minimum spread).
- Fast Enterprise Value (sum of explicit discounted FCFF and discounted TV).
- Fast Valuation Sensitivity Grid (3x3 matrix across WACC and Terminal Growth offsets).
- Component-separated statuses (projection, discounting, terminal value, enterprise value, sensitivity).
- Strict non-calculation of Equity Value and non-authorization of valuation.
"""

import hashlib
import json
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional, Any, Dict
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.engine.contracts.valuation_fcff_input_candidate import ValuationInputRoleEnum


class FastProjectionStatusEnum(str, Enum):
    VALID = "VALID"
    PROVISIONAL = "PROVISIONAL"
    PROVISIONAL_UNDISCOUNTED = "PROVISIONAL_UNDISCOUNTED"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"


class FastDiscountingStatusEnum(str, Enum):
    VALID = "VALID"
    PROVISIONAL = "PROVISIONAL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"


class FastTerminalValueStatusEnum(str, Enum):
    VALID = "VALID"
    PROVISIONAL = "PROVISIONAL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"


class FastEnterpriseValueStatusEnum(str, Enum):
    VALID = "VALID"
    PROVISIONAL = "PROVISIONAL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"


class FastSensitivityStatusEnum(str, Enum):
    CALCULATED = "CALCULATED"
    NOT_CALCULATED_MISSING_WACC = "NOT_CALCULATED_MISSING_WACC"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"


class FastGrowthSourceEnum(str, Enum):
    STRUCTURED_FORWARD_FCFF_GROWTH = "STRUCTURED_FORWARD_FCFF_GROWTH"
    DECLARED_PROVISIONAL_GROWTH_PATH = "DECLARED_PROVISIONAL_GROWTH_PATH"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class FastTerminalValueMethodEnum(str, Enum):
    GORDON_GROWTH = "GORDON_GROWTH"


class ProjectionGrowthPathRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_id: str
    rule_version: str
    source_valuation_input_role: ValuationInputRoleEnum
    growth_source: FastGrowthSourceEnum
    growth_path: List[float]
    projection_anchor_status: str
    limitations: List[str] = Field(default_factory=list)


class FastProjectedFcffYear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    projection_year: int
    growth_rate: float
    opening_fcff: float
    projected_fcff: float
    currency: str
    growth_source: FastGrowthSourceEnum
    projection_status: FastProjectionStatusEnum
    discount_factor: Optional[float] = None
    present_value_fcff: Optional[float] = None

    @model_validator(mode="after")
    def validate_invariants(self) -> "FastProjectedFcffYear":
        expected_projected = self.opening_fcff * (1.0 + self.growth_rate)
        if abs(self.projected_fcff - expected_projected) > max(1e-3, abs(expected_projected) * 1e-6):
            raise ValueError(
                f"projected_fcff mismatch: got {self.projected_fcff}, expected {expected_projected}"
            )
        if self.projection_status in [FastProjectionStatusEnum.VALID, FastProjectionStatusEnum.PROVISIONAL]:
            if self.discount_factor is not None and self.present_value_fcff is not None:
                expected_pv = self.projected_fcff * self.discount_factor
                if abs(self.present_value_fcff - expected_pv) > max(1e-3, abs(expected_pv) * 1e-6):
                    raise ValueError(
                        f"present_value_fcff mismatch: got {self.present_value_fcff}, expected {expected_pv}"
                    )
        elif self.projection_status == FastProjectionStatusEnum.PROVISIONAL_UNDISCOUNTED:
            if self.discount_factor is not None or self.present_value_fcff is not None:
                raise ValueError("PROVISIONAL_UNDISCOUNTED must have discount_factor and present_value_fcff as None")
        return self


class FastExplicitProjection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    projection_horizon_years: int
    base_fcff: float
    currency: str
    growth_source: FastGrowthSourceEnum
    growth_rule_id: str
    annual_projections: List[FastProjectedFcffYear]
    pv_explicit_fcff_sum: Optional[float] = None
    projection_status: FastProjectionStatusEnum
    discounting_status: FastDiscountingStatusEnum


class FastTerminalValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    terminal_method: FastTerminalValueMethodEnum = FastTerminalValueMethodEnum.GORDON_GROWTH
    terminal_growth_rate: float
    terminal_fcff: Optional[float] = None
    wacc_used: Optional[float] = None
    spread_wacc_terminal_growth: Optional[float] = None
    terminal_value: Optional[float] = None
    present_value_terminal: Optional[float] = None
    terminal_value_share_of_ev: Optional[float] = None
    terminal_value_status: FastTerminalValueStatusEnum
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)


class FastEnterpriseValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enterprise_value: Optional[float] = None
    pv_explicit_fcff: Optional[float] = None
    pv_terminal_value: Optional[float] = None
    currency: str
    enterprise_value_status: FastEnterpriseValueStatusEnum
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)


class FastValuationSensitivityCell(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wacc: float
    wacc_offset: float
    terminal_growth: float
    terminal_growth_offset: float
    spread: float
    status: str
    enterprise_value: Optional[float] = None
    pv_explicit_fcff: Optional[float] = None
    pv_terminal_value: Optional[float] = None
    invalidation_reason: Optional[str] = None


class FastValuationSensitivityGrid(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wacc_offsets: List[float]
    terminal_growth_offsets: List[float]
    grid_dimension: str = "3x3"
    cells: List[FastValuationSensitivityCell]
    sensitivity_status: FastSensitivityStatusEnum


class FastProjectionTerminalAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    currency: str

    source_fast_valuation_base_reference: str
    source_fast_valuation_base_hash: str
    source_fast_wacc_reference: str
    source_fast_wacc_hash: str

    projection_status: FastProjectionStatusEnum
    discounting_status: FastDiscountingStatusEnum
    terminal_value_status: FastTerminalValueStatusEnum
    enterprise_value_status: FastEnterpriseValueStatusEnum
    sensitivity_status: FastSensitivityStatusEnum

    explicit_projection: FastExplicitProjection
    terminal_value: FastTerminalValue
    enterprise_value: FastEnterpriseValue
    sensitivity_grid: Optional[FastValuationSensitivityGrid] = None

    equity_value: str = "NOT_CALCULATED"
    equity_value_per_share: str = "NOT_CALCULATED"
    valuation_authorization_status: str = "NOT_AUTHORIZED"
    dcf_connection_status: str = "PREPARED_NOT_AUTHORIZED"

    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)
    evidence_references: List[Dict[str, Any]] = Field(default_factory=list)

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def validate_invariants(self) -> "FastProjectionTerminalAssessment":
        if self.valuation_authorization_status != "NOT_AUTHORIZED":
            raise ValueError("valuation_authorization_status must be NOT_AUTHORIZED in Block 3")
        if self.dcf_connection_status != "PREPARED_NOT_AUTHORIZED":
            raise ValueError("dcf_connection_status must be PREPARED_NOT_AUTHORIZED in Block 3")
        if self.equity_value != "NOT_CALCULATED":
            raise ValueError("equity_value must be NOT_CALCULATED in Block 3")
        if self.equity_value_per_share != "NOT_CALCULATED":
            raise ValueError("equity_value_per_share must be NOT_CALCULATED in Block 3")

        if self.enterprise_value_status in [FastEnterpriseValueStatusEnum.VALID, FastEnterpriseValueStatusEnum.PROVISIONAL]:
            if self.enterprise_value.enterprise_value is None:
                raise ValueError(f"{self.enterprise_value_status} requires non-null enterprise_value")
            if self.terminal_value.terminal_value is None:
                raise ValueError(f"{self.enterprise_value_status} requires non-null terminal_value")
        elif self.enterprise_value_status in [FastEnterpriseValueStatusEnum.INSUFFICIENT_DATA, FastEnterpriseValueStatusEnum.INVALID]:
            if self.enterprise_value.enterprise_value is not None:
                raise ValueError(f"{self.enterprise_value_status} must have enterprise_value = None")
            if len(self.blocking_reasons) == 0:
                raise ValueError(f"{self.enterprise_value_status} requires non-empty blocking_reasons")

        return self

    def compute_canonical_content_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_content_hash() == self.artifact_content_hash


class FastProjectionTerminalReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    projection_terminal_block_status: str = "COMPLETED"
    policy_id: str
    policy_version: str
    policy_hash: str
    manifest_reference: str

    entities_evaluated_count: int
    provisional_ev_count: int
    insufficient_data_ev_count: int
    invalid_ev_count: int

    valuation_authorization_status: str = "NOT_AUTHORIZED"
    dcf_connection_status: str = "PREPARED_NOT_AUTHORIZED"

    assessments: Dict[str, FastProjectionTerminalAssessment] = Field(default_factory=dict)

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastProjectionPolicyV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str = "fast_projection_terminal_v1"
    version: str = "1.0.0"
    projection_horizon_years: int = 5
    allowed_growth_sources: List[str]
    growth_path_rules: List[ProjectionGrowthPathRule]
    terminal_value_method: str = "GORDON_GROWTH"
    terminal_growth_rate: float = 0.025
    minimum_wacc_terminal_spread: float = 0.01
    wacc_sensitivity_offsets: List[float]
    terminal_growth_sensitivity_offsets: List[float]
    allow_negative_projected_fcff: bool = True
    allow_currency_conversion: bool = False
    allow_manual_override: bool = False
    valuation_authorization_status: str = "NOT_AUTHORIZED"
    dcf_connection_status: str = "PREPARED_NOT_AUTHORIZED"
    artifact_content_hash: Optional[str] = None

    @model_validator(mode="after")
    def validate_policy(self) -> "FastProjectionPolicyV1":
        if self.projection_horizon_years != 5:
            raise ValueError("projection_horizon_years must be 5")
        if self.terminal_value_method != "GORDON_GROWTH":
            raise ValueError("terminal_value_method must be GORDON_GROWTH")
        if self.allow_currency_conversion is not False:
            raise ValueError("allow_currency_conversion must be False")
        if self.allow_manual_override is not False:
            raise ValueError("allow_manual_override must be False")
        if self.valuation_authorization_status != "NOT_AUTHORIZED":
            raise ValueError("valuation_authorization_status must be NOT_AUTHORIZED")
        if self.dcf_connection_status != "PREPARED_NOT_AUTHORIZED":
            raise ValueError("dcf_connection_status must be PREPARED_NOT_AUTHORIZED")
        if len(self.wacc_sensitivity_offsets) != 3:
            raise ValueError("wacc_sensitivity_offsets must have exactly 3 offsets")
        if len(self.terminal_growth_sensitivity_offsets) != 3:
            raise ValueError("terminal_growth_sensitivity_offsets must have exactly 3 offsets")
        return self

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastProjectionTerminalManifestEntity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    fast_valuation_base_reference: str
    fast_valuation_base_filesystem_sha256: str
    fast_valuation_base_canonical_hash: str
    fast_wacc_reference: str
    fast_wacc_filesystem_sha256: str
    fast_wacc_canonical_hash: str


class FastProjectionTerminalManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_id: str
    version: str
    source_fast_valuation_foundation_run_id: str
    source_fast_wacc_run_id: str
    output_run_id: str
    policy_reference: str
    policy_filesystem_sha256: str
    policy_canonical_hash: str
    entities: List[FastProjectionTerminalManifestEntity]
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash
