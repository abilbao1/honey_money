"""Fast Valuation Scenarios Contract v1 (Block 4).

Defines typed models, enums, policies, manifests, and validation containers for:
- Declarative Three-Scenario Framework (BEAR, BASE, BULL).
- Joint variation of initial FCFF multiplier, growth path, WACC offset, and terminal growth.
- Invariants: terminal_growth < scenario_wacc, minimum spread >= 1.0%.
- Strict economic ordering check: Bear EV < Base EV < Bull EV for fully discounted entities.
- Non-discounted scenario path preservation for entities with missing WACC (MCFT).
- Strict non-modeling of probabilities, dilution, financing, Equity Value, and valuation authorization.
"""

import hashlib
import json
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional, Any, Dict
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.engine.contracts.valuation_fcff_input_candidate import ValuationInputRoleEnum


class FastScenarioTypeEnum(str, Enum):
    BEAR = "BEAR"
    BASE = "BASE"
    BULL = "BULL"


class FastScenarioSetStatusEnum(str, Enum):
    PROVISIONAL = "PROVISIONAL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"


class FastEnterpriseValueOrderingStatusEnum(str, Enum):
    VERIFIED = "VERIFIED"
    ORDERING_VIOLATED = "ORDERING_VIOLATED"
    NOT_EVALUATED_MISSING_WACC = "NOT_EVALUATED_MISSING_WACC"
    INVALID = "INVALID"


class FastScenarioRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_id: str
    rule_version: str
    scenario_type: FastScenarioTypeEnum
    valuation_input_role: ValuationInputRoleEnum
    base_fcff_multiplier: float
    growth_path: List[float]
    wacc_offset: float
    terminal_growth_rate: float
    scenario_weight: Optional[float] = None
    limitations: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_rule(self) -> "FastScenarioRule":
        if self.base_fcff_multiplier <= 0:
            raise ValueError(f"base_fcff_multiplier must be positive, got {self.base_fcff_multiplier}")
        if len(self.growth_path) != 5:
            raise ValueError(f"growth_path must have length 5, got {len(self.growth_path)}")
        if self.terminal_growth_rate < 0:
            raise ValueError(f"terminal_growth_rate must be non-negative, got {self.terminal_growth_rate}")
        if self.scenario_weight is not None:
            raise ValueError("scenario_weight must be None in v1 (probabilities not allowed)")
        return self


class FastScenarioProjectedYear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    projection_year: int
    growth_rate: float
    opening_fcff: float
    projected_fcff: float
    discount_factor: Optional[float] = None
    present_value_fcff: Optional[float] = None

    @model_validator(mode="after")
    def validate_invariants(self) -> "FastScenarioProjectedYear":
        expected_projected = self.opening_fcff * (1.0 + self.growth_rate)
        if abs(self.projected_fcff - expected_projected) > max(1e-3, abs(expected_projected) * 1e-6):
            raise ValueError(
                f"projected_fcff mismatch: got {self.projected_fcff}, expected {expected_projected}"
            )
        if self.discount_factor is not None and self.present_value_fcff is not None:
            expected_pv = self.projected_fcff * self.discount_factor
            if abs(self.present_value_fcff - expected_pv) > max(1e-3, abs(expected_pv) * 1e-6):
                raise ValueError(
                    f"present_value_fcff mismatch: got {self.present_value_fcff}, expected {expected_pv}"
                )
        return self


class FastValuationScenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_type: FastScenarioTypeEnum
    source_projection_reference: str
    source_projection_hash: str
    source_wacc_reference: str
    source_wacc_hash: str

    valuation_input_role: ValuationInputRoleEnum
    base_fcff: float
    base_fcff_multiplier: float
    scenario_base_fcff: float
    growth_path: List[float]
    projected_years: List[FastScenarioProjectedYear]

    base_wacc: Optional[float] = None
    wacc_offset: float
    scenario_wacc: Optional[float] = None

    terminal_growth_rate: float
    terminal_value: Optional[float] = None
    present_value_terminal: Optional[float] = None
    present_value_explicit_period: Optional[float] = None
    enterprise_value: Optional[float] = None

    projection_status: str
    discounting_status: str
    terminal_value_status: str
    enterprise_value_status: str
    scenario_status: str

    dilution_assumption_status: str = "NOT_MODELED"
    financing_assumption_status: str = "NOT_REQUIRED_FOR_ENTERPRISE_VALUE"

    rule_id: str
    rule_version: str
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)
    evidence_references: List[Dict[str, Any]] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_scenario(self) -> "FastValuationScenario":
        if self.dilution_assumption_status != "NOT_MODELED":
            raise ValueError("dilution_assumption_status must be NOT_MODELED")
        if self.financing_assumption_status != "NOT_REQUIRED_FOR_ENTERPRISE_VALUE":
            raise ValueError("financing_assumption_status must be NOT_REQUIRED_FOR_ENTERPRISE_VALUE")

        if self.scenario_status == "PROVISIONAL":
            if self.enterprise_value is None:
                raise ValueError("PROVISIONAL scenario requires non-null enterprise_value")
            if self.scenario_wacc is None or self.scenario_wacc <= 0:
                raise ValueError("PROVISIONAL scenario requires positive scenario_wacc")
            if self.terminal_growth_rate >= self.scenario_wacc:
                raise ValueError("terminal_growth_rate must be less than scenario_wacc")
            if self.scenario_wacc - self.terminal_growth_rate < 0.01:
                raise ValueError("scenario_wacc - terminal_growth_rate must be >= 0.01")
        elif self.scenario_status in ["INSUFFICIENT_DATA", "INVALID"]:
            if self.enterprise_value is not None:
                raise ValueError(f"{self.scenario_status} scenario must have enterprise_value = None")
            if len(self.blocking_reasons) == 0:
                raise ValueError(f"{self.scenario_status} scenario requires non-empty blocking_reasons")
        return self


class FastValuationScenarioSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    currency: str

    bear: FastValuationScenario
    base: FastValuationScenario
    bull: FastValuationScenario

    scenario_set_status: FastScenarioSetStatusEnum
    enterprise_value_ordering_status: FastEnterpriseValueOrderingStatusEnum
    valuation_authorization_status: str = "NOT_AUTHORIZED"
    dcf_connection_status: str = "PREPARED_NOT_AUTHORIZED"
    equity_value: str = "NOT_CALCULATED"
    equity_value_per_share: str = "NOT_CALCULATED"

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def validate_set(self) -> "FastValuationScenarioSet":
        if self.valuation_authorization_status != "NOT_AUTHORIZED":
            raise ValueError("valuation_authorization_status must be NOT_AUTHORIZED")
        if self.dcf_connection_status != "PREPARED_NOT_AUTHORIZED":
            raise ValueError("dcf_connection_status must be PREPARED_NOT_AUTHORIZED")
        if self.equity_value != "NOT_CALCULATED":
            raise ValueError("equity_value must be NOT_CALCULATED")
        if self.equity_value_per_share != "NOT_CALCULATED":
            raise ValueError("equity_value_per_share must be NOT_CALCULATED")

        if self.scenario_set_status == FastScenarioSetStatusEnum.PROVISIONAL:
            if (
                self.bear.enterprise_value is None
                or self.base.enterprise_value is None
                or self.bull.enterprise_value is None
            ):
                raise ValueError("PROVISIONAL scenario set requires non-null EVs in all 3 scenarios")
            if not (self.bear.enterprise_value < self.base.enterprise_value < self.bull.enterprise_value):
                raise ValueError(
                    f"Economic ordering violation: bear={self.bear.enterprise_value} "
                    f"base={self.base.enterprise_value} bull={self.bull.enterprise_value}"
                )
            if self.enterprise_value_ordering_status != FastEnterpriseValueOrderingStatusEnum.VERIFIED:
                raise ValueError("PROVISIONAL scenario set requires enterprise_value_ordering_status = VERIFIED")
        elif self.scenario_set_status == FastScenarioSetStatusEnum.INSUFFICIENT_DATA:
            if self.enterprise_value_ordering_status != FastEnterpriseValueOrderingStatusEnum.NOT_EVALUATED_MISSING_WACC:
                raise ValueError("INSUFFICIENT_DATA set requires NOT_EVALUATED_MISSING_WACC ordering status")
        return self

    def compute_canonical_content_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_content_hash() == self.artifact_content_hash


class FastValuationScenarioReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    scenario_block_status: str = "COMPLETED"
    policy_id: str
    policy_version: str
    policy_hash: str
    manifest_reference: str

    entities_evaluated_count: int
    provisional_scenario_set_count: int
    insufficient_data_scenario_set_count: int
    invalid_scenario_set_count: int

    valuation_authorization_status: str = "NOT_AUTHORIZED"
    dcf_connection_status: str = "PREPARED_NOT_AUTHORIZED"

    scenario_sets: Dict[str, FastValuationScenarioSet] = Field(default_factory=dict)

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastValuationScenariosPolicyV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str = "fast_valuation_scenarios_v1"
    version: str = "1.0.0"
    scenario_types: List[FastScenarioTypeEnum]
    scenario_rules: List[FastScenarioRule]
    projection_horizon_years: int = 5
    terminal_value_method: str = "GORDON_GROWTH"
    minimum_wacc_terminal_spread: float = 0.01
    allow_probabilities: bool = False
    allow_dilution_modeling: bool = False
    allow_financing_modeling: bool = False
    allow_currency_conversion: bool = False
    allow_manual_override: bool = False
    valuation_authorization_status: str = "NOT_AUTHORIZED"
    dcf_connection_status: str = "PREPARED_NOT_AUTHORIZED"
    artifact_content_hash: Optional[str] = None

    @model_validator(mode="after")
    def validate_policy(self) -> "FastValuationScenariosPolicyV1":
        if self.projection_horizon_years != 5:
            raise ValueError("projection_horizon_years must be 5")
        if self.terminal_value_method != "GORDON_GROWTH":
            raise ValueError("terminal_value_method must be GORDON_GROWTH")
        if self.minimum_wacc_terminal_spread != 0.01:
            raise ValueError("minimum_wacc_terminal_spread must be 0.01")
        if self.allow_probabilities is not False:
            raise ValueError("allow_probabilities must be False")
        if self.allow_dilution_modeling is not False:
            raise ValueError("allow_dilution_modeling must be False")
        if self.allow_financing_modeling is not False:
            raise ValueError("allow_financing_modeling must be False")
        if self.allow_currency_conversion is not False:
            raise ValueError("allow_currency_conversion must be False")
        if self.allow_manual_override is not False:
            raise ValueError("allow_manual_override must be False")
        if self.valuation_authorization_status != "NOT_AUTHORIZED":
            raise ValueError("valuation_authorization_status must be NOT_AUTHORIZED")
        if self.dcf_connection_status != "PREPARED_NOT_AUTHORIZED":
            raise ValueError("dcf_connection_status must be PREPARED_NOT_AUTHORIZED")
        return self

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastValuationScenariosManifestEntity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    fast_valuation_base_reference: str
    fast_valuation_base_filesystem_sha256: str
    fast_valuation_base_canonical_hash: str
    fast_wacc_reference: str
    fast_wacc_filesystem_sha256: str
    fast_wacc_canonical_hash: str
    fast_projection_reference: str
    fast_projection_filesystem_sha256: str
    fast_projection_canonical_hash: str


class FastValuationScenariosManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_id: str
    version: str
    source_fast_valuation_foundation_run_id: str
    source_fast_wacc_run_id: str
    source_fast_projection_run_id: str
    output_run_id: str
    policy_reference: str
    policy_filesystem_sha256: str
    policy_canonical_hash: str
    entities: List[FastValuationScenariosManifestEntity]
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash
