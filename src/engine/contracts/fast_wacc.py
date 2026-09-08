"""Fast WACC Contract v1 (Block 2).

Defines typed models, policies, manifests, and validation containers for:
- Cost of Equity (CAPM via Risk-Free Rate + Beta * ERP).
- Cost of Debt (pre-tax cost of debt * (1 - tax_rate)).
- Capital Weights (Market Equity & Market/Book Debt weights summing to 1.0).
- WACC Assessment (VALID, PROVISIONAL, INSUFFICIENT_DATA, INVALID).
- Strict non-authorization of valuation and zero DCF connection.
"""

import hashlib
import json
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional, Any, Dict
from pydantic import BaseModel, ConfigDict, Field, model_validator


class FastWaccStatusEnum(str, Enum):
    VALID = "VALID"
    PROVISIONAL = "PROVISIONAL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"


class CostOfDebtMethodEnum(str, Enum):
    OBSERVED_MARKET_YIELD = "OBSERVED_MARKET_YIELD"
    IMPLIED_AVERAGE_DEBT_RATE = "IMPLIED_AVERAGE_DEBT_RATE"
    IMPLIED_ENDING_DEBT_RATE_PROVISIONAL = "IMPLIED_ENDING_DEBT_RATE_PROVISIONAL"
    EXPLICIT_ZERO = "EXPLICIT_ZERO"
    MISSING = "MISSING"
    INVALID = "INVALID"


class MarginalTaxRateMethodEnum(str, Enum):
    MARGINAL_CERTIFIED = "MARGINAL_CERTIFIED"
    STATUTORY_VERIFIED = "STATUTORY_VERIFIED"
    REPORTED_EFFECTIVE_PROVISIONAL = "REPORTED_EFFECTIVE_PROVISIONAL"
    NOT_APPLICABLE_ZERO_DEBT = "NOT_APPLICABLE_ZERO_DEBT"
    MISSING = "MISSING"
    INVALID = "INVALID"


class CapitalWeightingBasisEnum(str, Enum):
    MARKET_VALUE = "MARKET_VALUE"
    BOOK_DEBT_PROXY = "BOOK_DEBT_PROXY"
    EQUITY_ONLY_ZERO_DEBT = "EQUITY_ONLY_ZERO_DEBT"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"


class FastCostOfEquity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    risk_free_rate: Optional[float] = None
    equity_risk_premium: Optional[float] = None
    levered_beta: Optional[float] = None
    cost_of_equity: Optional[float] = None
    status: FastWaccStatusEnum
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)


class FastCostOfDebt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interest_expense: Optional[float] = None
    total_debt: Optional[float] = None
    pre_tax_cost_of_debt: Optional[float] = None
    marginal_tax_rate: Optional[float] = None
    after_tax_cost_of_debt: Optional[float] = None
    debt_method: CostOfDebtMethodEnum
    tax_method: MarginalTaxRateMethodEnum
    status: FastWaccStatusEnum
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)


class FastCapitalWeights(BaseModel):
    model_config = ConfigDict(extra="forbid")

    share_price: Optional[float] = None
    diluted_shares: Optional[float] = None
    market_value_of_equity: Optional[float] = None
    market_value_of_debt: Optional[float] = None
    total_capital: Optional[float] = None
    equity_weight: Optional[float] = None
    debt_weight: Optional[float] = None
    weighting_basis: CapitalWeightingBasisEnum
    status: FastWaccStatusEnum
    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)


class FastWaccAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str

    source_fast_valuation_base_reference: str
    source_fast_valuation_base_hash: str
    source_capital_structure_reference: str
    source_capital_structure_hash: str

    cost_of_equity_details: FastCostOfEquity
    cost_of_debt_details: FastCostOfDebt
    capital_weights_details: FastCapitalWeights

    risk_free_rate: Optional[float] = None
    equity_risk_premium: Optional[float] = None
    levered_beta: Optional[float] = None
    cost_of_equity: Optional[float] = None

    pre_tax_cost_of_debt: Optional[float] = None
    marginal_tax_rate: Optional[float] = None
    after_tax_cost_of_debt: Optional[float] = None

    market_value_of_equity: Optional[float] = None
    market_value_of_debt: Optional[float] = None
    equity_weight: Optional[float] = None
    debt_weight: Optional[float] = None
    weighting_basis: Optional[CapitalWeightingBasisEnum] = None

    wacc: Optional[float] = None
    wacc_status: FastWaccStatusEnum

    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)
    evidence_references: List[Dict[str, Any]] = Field(default_factory=list)

    valuation_authorization_status: str = "NOT_AUTHORIZED"
    dcf_connection_status: str = "NOT_IMPLEMENTED"

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def validate_invariants(self) -> "FastWaccAssessment":
        if self.valuation_authorization_status != "NOT_AUTHORIZED":
            raise ValueError("valuation_authorization_status must be NOT_AUTHORIZED in Block 2")
        if self.dcf_connection_status != "NOT_IMPLEMENTED":
            raise ValueError("dcf_connection_status must be NOT_IMPLEMENTED in Block 2")

        if self.wacc_status in [FastWaccStatusEnum.VALID, FastWaccStatusEnum.PROVISIONAL]:
            if self.wacc is None:
                raise ValueError(f"{self.wacc_status} requires non-null wacc")
            if self.equity_weight is None or self.debt_weight is None:
                raise ValueError(f"{self.wacc_status} requires non-null equity and debt weights")
            if abs(self.equity_weight + self.debt_weight - 1.0) > 1e-12:
                raise ValueError(f"Capital weights do not sum to 1.0: {self.equity_weight} + {self.debt_weight}")
        elif self.wacc_status in [FastWaccStatusEnum.INSUFFICIENT_DATA, FastWaccStatusEnum.INVALID]:
            if self.wacc is not None:
                raise ValueError(f"{self.wacc_status} must have wacc = None, got {self.wacc}")
            if len(self.blocking_reasons) == 0:
                raise ValueError(f"{self.wacc_status} requires non-empty blocking_reasons")

        return self

    def compute_canonical_content_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_content_hash() == self.artifact_content_hash


class FastWaccReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    policy_id: str
    policy_version: str
    policy_hash: str
    manifest_reference: str

    entities_evaluated_count: int
    valid_wacc_count: int
    provisional_wacc_count: int
    insufficient_data_wacc_count: int
    invalid_wacc_count: int

    valuation_authorization_status: str = "NOT_AUTHORIZED"
    dcf_connection_status: str = "NOT_IMPLEMENTED"

    assessments: Dict[str, FastWaccAssessment] = Field(default_factory=dict)

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastWaccPolicyV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str = "fast_wacc_v1"
    version: str = "1.0.0"
    cost_of_equity_formula: str
    cost_of_debt_priority: List[str]
    tax_rate_priority: List[str]
    capital_weight_priority: List[str]
    plausibility_ranges: Dict[str, List[float]]
    allowed_provisional_methods: List[str]
    maximum_market_data_age_days: int
    maximum_balance_sheet_age_days: int
    allow_currency_conversion: bool = False
    allow_manual_override: bool = False
    valuation_authorization_status: str = "NOT_AUTHORIZED"
    dcf_connection_status: str = "NOT_IMPLEMENTED"
    artifact_content_hash: Optional[str] = None

    @model_validator(mode="after")
    def validate_policy(self) -> "FastWaccPolicyV1":
        if self.allow_currency_conversion is not False:
            raise ValueError("allow_currency_conversion must be False")
        if self.allow_manual_override is not False:
            raise ValueError("allow_manual_override must be False")
        if self.valuation_authorization_status != "NOT_AUTHORIZED":
            raise ValueError("valuation_authorization_status must be NOT_AUTHORIZED")
        if self.dcf_connection_status != "NOT_IMPLEMENTED":
            raise ValueError("dcf_connection_status must be NOT_IMPLEMENTED")
        return self

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class FastWaccManifestEntity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    fast_valuation_base_reference: str
    fast_valuation_base_filesystem_sha256: str
    fast_valuation_base_canonical_hash: str
    capital_structure_reference: str
    capital_structure_filesystem_sha256: str
    capital_structure_canonical_hash: str


class FastWaccManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_id: str
    version: str
    source_fast_valuation_foundation_run_id: str
    output_run_id: str
    policy_reference: str
    policy_filesystem_sha256: str
    policy_canonical_hash: str
    macro_reference: str
    macro_filesystem_sha256: str
    macro_canonical_hash: str
    market_reference: str
    market_filesystem_sha256: str
    market_canonical_hash: str
    entities: List[FastWaccManifestEntity]
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash
