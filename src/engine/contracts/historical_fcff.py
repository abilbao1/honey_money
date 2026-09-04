import json
import hashlib
from enum import Enum
from datetime import date
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict, model_validator

from src.engine.contracts.fcff_assessment import (
    DebtAndInterestStatusEnum,
    InterestExpenseSemanticsEnum,
    CapitalizedInterestRiskEnum,
)

class FcffMethodEnum(str, Enum):
    ACCRUAL_INTEREST_ADJUSTED = "ACCRUAL_INTEREST_ADJUSTED"
    NO_DEBT_UNADJUSTED_CFO = "NO_DEBT_UNADJUSTED_CFO"

class ProductionFcffStatusEnum(str, Enum):
    CALCULATED = "CALCULATED"
    NOT_CALCULATED_MISSING_COMPONENT = "NOT_CALCULATED_MISSING_COMPONENT"
    NOT_CALCULATED_UNRELIABLE_TAX_RATE = "NOT_CALCULATED_UNRELIABLE_TAX_RATE"
    NOT_CALCULATED_UNRESOLVED_INTEREST = "NOT_CALCULATED_UNRESOLVED_INTEREST"
    NOT_CALCULATED_UNRESOLVED_CAPEX = "NOT_CALCULATED_UNRESOLVED_CAPEX"
    NOT_CALCULATED_NON_COMPARABLE_PERIOD = "NOT_CALCULATED_NON_COMPARABLE_PERIOD"
    INVALID_UPSTREAM_CONTRACT = "INVALID_UPSTREAM_CONTRACT"

class ProductionTaxRateSourceEnum(str, Enum):
    REPORTED_EFFECTIVE_TAX_RATE = "REPORTED_EFFECTIVE_TAX_RATE"
    TAX_RECONCILIATION_ONLY = "TAX_RECONCILIATION_ONLY"
    NONE = "NONE"

class FcffConfidenceEnum(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"

class SeriesStatusEnum(str, Enum):
    AVAILABLE = "AVAILABLE"
    PARTIAL = "PARTIAL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID = "INVALID"

class SeriesConfidenceEnum(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    INSUFFICIENT = "INSUFFICIENT"

class ValuationEligibilityEnum(str, Enum):
    NOT_AUTHORIZED = "NOT_AUTHORIZED"
    AUTHORIZED = "AUTHORIZED"

class HistoricalFcffPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_version: str = "1.0.0"
    methodology_version: str = "1.0.0-accrual-primary"
    interest_policy_version: str = "1.0.0-reconciled-gross-only"
    tax_policy_version: str = "1.0.0-observed-usable-only"
    minimum_calculated_years: int = 3
    maximum_usable_tax_rate: float = 0.45
    near_zero_pretax_margin_threshold: float = 0.01
    material_interest_divergence_threshold: float = 0.10
    capitalized_interest_risk_threshold: float = 0.15

    def compute_policy_hash(self) -> str:
        dump = self.model_dump(mode="json")
        canonical_bytes = json.dumps(dump, sort_keys=True, indent=2).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

class FcffComponentLineage(BaseModel):
    """
    Component lineage for historical FCFF calculations.

    Formal structure of observation_id:
        observation_id = metric_name + ":" + accession_number
        Example: "cfo:0001628280-21-025024"

    CRITICAL ARCHITECTURAL PRINCIPLE:
        The substring following ":" is the SEC accession_number (e.g. "0001628280-21-025024").
        Its first 10 digits represent the accession_prefix, NOT the issuer_cik.
        Explicitly: accession_prefix is not issuer_cik.
        The accession number may belong to the filing agent or technical submitter.
        Company identity MUST be verified from the filing metadata or official SEC company facts,
        never by parsing or splitting the accession number.
    """
    model_config = ConfigDict(extra="forbid")

    observation_id_version: str = "1.0.0"
    operating_cash_flow_observation_id: Optional[str] = None
    capex_observation_id: Optional[str] = None
    interest_expense_observation_id: Optional[str] = None
    pretax_income_observation_id: Optional[str] = None
    income_tax_expense_observation_id: Optional[str] = None
    zero_debt_confirmation_refs: List[str] = Field(default_factory=list)

    @staticmethod
    def parse_observation_id(observation_id: str) -> dict:
        """
        Parses an observation_id into metric_name, accession_number, and accession_prefix.
        Explicitly documents: accession_prefix is NOT issuer_cik.
        """
        if not observation_id or ":" not in observation_id:
            return {
                "metric_name": observation_id or "",
                "accession_number": "",
                "accession_prefix": "",
            }
        metric_name, accession_number = observation_id.split(":", 1)
        accession_prefix = accession_number.split("-", 1)[0] if "-" in accession_number else accession_number[:10]
        return {
            "metric_name": metric_name,
            "accession_number": accession_number,
            "accession_prefix": accession_prefix,
        }

class HistoricalFcffYear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    period_start: Optional[date] = None
    period_end: Optional[date] = None
    fcff_method: Optional[FcffMethodEnum] = None
    production_status: ProductionFcffStatusEnum
    operating_cash_flow: Optional[float] = None
    eligible_interest_expense: Optional[float] = None
    interest_adjustment: Optional[float] = None
    applied_tax_rate: Optional[float] = None
    tax_rate_source: Optional[ProductionTaxRateSourceEnum] = None
    capex: Optional[float] = None
    historical_fcff: Optional[float] = None
    confidence: Optional[FcffConfidenceEnum] = None
    confidence_reasons: List[str] = Field(default_factory=list)
    interest_semantics_status: InterestExpenseSemanticsEnum
    debt_and_interest_status: DebtAndInterestStatusEnum
    capitalized_interest_risk: CapitalizedInterestRiskEnum
    component_lineage: FcffComponentLineage = Field(default_factory=FcffComponentLineage)
    upstream_artifact_hash: str
    methodology_version: str
    quality_flags: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)

    @property
    def component_observation_ids(self) -> List[str]:
        obs_ids: List[str] = []
        if self.component_lineage.operating_cash_flow_observation_id:
            obs_ids.append(self.component_lineage.operating_cash_flow_observation_id)
        if self.component_lineage.capex_observation_id:
            obs_ids.append(self.component_lineage.capex_observation_id)
        if self.component_lineage.interest_expense_observation_id:
            obs_ids.append(self.component_lineage.interest_expense_observation_id)
        if self.component_lineage.pretax_income_observation_id:
            obs_ids.append(self.component_lineage.pretax_income_observation_id)
        if self.component_lineage.income_tax_expense_observation_id:
            obs_ids.append(self.component_lineage.income_tax_expense_observation_id)
        for ref in self.component_lineage.zero_debt_confirmation_refs:
            obs_ids.append(ref)
        return obs_ids

    @model_validator(mode="after")
    def validate_year_invariants(self) -> "HistoricalFcffYear":
        if self.production_status == ProductionFcffStatusEnum.CALCULATED:
            if self.fcff_method is None:
                raise ValueError("CALCULATED requires fcff_method to be specified.")
            if self.operating_cash_flow is None:
                raise ValueError("CALCULATED requires operating_cash_flow.")
            if self.capex is None:
                raise ValueError("CALCULATED requires capex.")
            if self.historical_fcff is None:
                raise ValueError("CALCULATED requires historical_fcff.")
            if self.confidence not in (FcffConfidenceEnum.HIGH, FcffConfidenceEnum.MEDIUM):
                raise ValueError(f"CALCULATED requires confidence HIGH or MEDIUM, got {self.confidence}.")
            if len(self.blocking_reasons) > 0:
                raise ValueError(f"CALCULATED cannot contain blocking_reasons, got {self.blocking_reasons}.")
            
            # Check lineage
            if not self.component_lineage.operating_cash_flow_observation_id:
                raise ValueError("CALCULATED requires operating_cash_flow_observation_id in lineage.")
            if not self.component_lineage.capex_observation_id:
                raise ValueError("CALCULATED requires capex_observation_id in lineage.")

            if self.fcff_method == FcffMethodEnum.ACCRUAL_INTEREST_ADJUSTED:
                if self.eligible_interest_expense is None:
                    raise ValueError("ACCRUAL_INTEREST_ADJUSTED requires eligible_interest_expense.")
                if self.interest_adjustment is None:
                    raise ValueError("ACCRUAL_INTEREST_ADJUSTED requires interest_adjustment.")
                if self.applied_tax_rate is None:
                    raise ValueError("ACCRUAL_INTEREST_ADJUSTED requires applied_tax_rate.")
                if self.tax_rate_source != ProductionTaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE:
                    raise ValueError("ACCRUAL_INTEREST_ADJUSTED requires REPORTED_EFFECTIVE_TAX_RATE as tax_rate_source.")
                if not self.component_lineage.interest_expense_observation_id:
                    raise ValueError("ACCRUAL_INTEREST_ADJUSTED requires interest_expense_observation_id in lineage.")
                if not self.component_lineage.pretax_income_observation_id:
                    raise ValueError("ACCRUAL_INTEREST_ADJUSTED requires pretax_income_observation_id in lineage.")
                if not self.component_lineage.income_tax_expense_observation_id:
                    raise ValueError("ACCRUAL_INTEREST_ADJUSTED requires income_tax_expense_observation_id in lineage.")
            elif self.fcff_method == FcffMethodEnum.NO_DEBT_UNADJUSTED_CFO:
                if self.debt_and_interest_status != DebtAndInterestStatusEnum.NO_DEBT_CONFIRMED:
                    raise ValueError("NO_DEBT_UNADJUSTED_CFO requires debt_and_interest_status == NO_DEBT_CONFIRMED.")
                if self.eligible_interest_expense != 0.0:
                    raise ValueError("NO_DEBT_UNADJUSTED_CFO requires eligible_interest_expense == 0.0.")
                if self.interest_adjustment != 0.0:
                    raise ValueError("NO_DEBT_UNADJUSTED_CFO requires interest_adjustment == 0.0.")
                if len(self.component_lineage.zero_debt_confirmation_refs) == 0:
                    raise ValueError("NO_DEBT_UNADJUSTED_CFO requires zero_debt_confirmation_refs in lineage.")
        else:
            if self.historical_fcff is not None:
                raise ValueError("Non-CALCULATED year must have historical_fcff == None.")
            if self.confidence is not None:
                raise ValueError("Non-CALCULATED year must have confidence == None.")
            if len(self.blocking_reasons) == 0:
                raise ValueError("Non-CALCULATED year must have non-empty blocking_reasons.")
        return self

class HistoricalFcffSeries(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    upstream_run_id: str
    upstream_artifact_reference: str
    upstream_artifact_hash: str
    methodology_version: str
    policy_version: str
    policy_hash: str
    years: List[HistoricalFcffYear]
    calculated_years: List[int]
    non_calculated_years: List[int]
    non_comparable_years: List[int]
    series_status: SeriesStatusEnum
    series_confidence: SeriesConfidenceEnum
    valuation_eligibility: ValuationEligibilityEnum = ValuationEligibilityEnum.NOT_AUTHORIZED
    blocking_issues: List[str] = Field(default_factory=list)
    artifact_content_hash: Optional[str] = None
    generated_at: str

    def compute_canonical_content_hash(self) -> str:
        dump = self.model_dump(mode="json")
        dump["artifact_content_hash"] = None
        canonical_bytes = json.dumps(dump, sort_keys=True, indent=2).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

class HistoricalFcffArtifactReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artifact_reference: str
    artifact_hash: str
    methodology_version: str
    policy_version: str
    policy_hash: str
    series_status: SeriesStatusEnum
    data_cutoff: str
    generated_at: str
    valuation_eligibility: ValuationEligibilityEnum = ValuationEligibilityEnum.NOT_AUTHORIZED
