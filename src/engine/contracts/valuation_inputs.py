from pydantic import BaseModel, Field, ConfigDict, model_validator
from typing import List, Optional, Union, Annotated, Literal
from src.engine.contracts.enums import (
    ValuationProfileEnum,
    ProfileSupportStatusEnum,
    ConsensusStatusEnum,
    RequestedFcfBasisEnum,
    WaccSourceTypeEnum,
    FcfNormalizationStatusEnum,
    DilutionSourceEnum,
    HistoricalSeriesStatusEnum,
    FcfBaseTypeEnum,
    DiscountRateBasisEnum,
)
from src.engine.contracts.historical_consumption import HistoricalArtifactReference
from src.engine.contracts.historical_fcff import HistoricalFcffArtifactReference
from src.engine.contracts.lineage import FilterLineage, EngineLineage

class PriceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    price: float = Field(gt=0)
    currency: str
    timestamp: str
    source: str

class WaccParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    wacc: float = Field(gt=0.01, lt=0.30)
    cost_of_equity: Optional[float] = None
    after_tax_cost_of_debt: Optional[float] = None
    risk_free_rate: float
    source: str
    source_type: WaccSourceTypeEnum = WaccSourceTypeEnum.UPSTREAM
    timestamp: str = "2026-09-04T10:00:00Z"
    methodology: str

class MarketConsensusData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consensus_status: ConsensusStatusEnum
    consensus_rev_growth_y1: Optional[float] = None
    consensus_eps_growth_y1: Optional[float] = None
    target_price_median: Optional[float] = None
    target_price_dispersion: Optional[float] = None
    analyst_count: Optional[int] = None

class MarketCapReconciliation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    original_price: float
    original_shares: float
    original_market_cap: float
    reconciled_market_cap: float
    discrepancy_abs: float
    discrepancy_rel: float
    is_reconciled: bool

class GrowthHypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    growth_source: str
    growth_method: str
    growth_horizon_years: int = 10
    stage1_rate: Optional[float] = None
    stage1_years: Optional[int] = None
    convergence_years: Optional[int] = None
    terminal_growth_rate: float = 0.025
    annual_projected_rates: List[float] = Field(default_factory=list)
    rationale: str = ""

class GeneralOperatingValuationData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    valuation_profile: Literal[ValuationProfileEnum.GENERAL_OPERATING_COMPANY] = ValuationProfileEnum.GENERAL_OPERATING_COMPANY
    revenue_ttm: Optional[float] = None
    fcf_ttm: Optional[float] = None
    normalized_fcf: Optional[float] = None
    mid_cycle_fcf: Optional[float] = None
    requested_fcf_basis: RequestedFcfBasisEnum = RequestedFcfBasisEnum.TTM
    fcf_base_type: FcfBaseTypeEnum = FcfBaseTypeEnum.TTM
    discount_rate_basis: DiscountRateBasisEnum = DiscountRateBasisEnum.WACC
    fcf_basis_source: str = "quantitative_baseline"
    fcf_normalization_status: FcfNormalizationStatusEnum = FcfNormalizationStatusEnum.TTM_AVAILABLE
    ebitda_ttm: Optional[float] = None
    net_debt: Optional[float] = None
    shares_diluted_ttm: Optional[float] = None
    operating_margin_ttm: Optional[float] = None
    gross_margin_ttm: Optional[float] = None
    annual_dilution_rate: Optional[float] = None
    annual_dilution_path: Optional[List[float]] = None
    dilution_years: Optional[int] = None
    dilution_source: Optional[str] = None
    dilution_confidence: Optional[str] = None
    market_cap_reconciliation: Optional[MarketCapReconciliation] = None
    growth_hypothesis: Optional[GrowthHypothesis] = None

class BankValuationData(BaseModel):
    valuation_profile: Literal[ValuationProfileEnum.BANK] = ValuationProfileEnum.BANK
    support_status: ProfileSupportStatusEnum = ProfileSupportStatusEnum.UNSUPPORTED_PROFILE
    tangible_book_value: Optional[float] = None
    cet1_ratio: Optional[float] = None
    roe_ttm: Optional[float] = None
    shares_diluted_ttm: float = Field(gt=0)

class InsuranceValuationData(BaseModel):
    valuation_profile: Literal[ValuationProfileEnum.INSURANCE] = ValuationProfileEnum.INSURANCE
    support_status: ProfileSupportStatusEnum = ProfileSupportStatusEnum.UNSUPPORTED_PROFILE
    tangible_book_value: Optional[float] = None
    combined_ratio_ttm: Optional[float] = None
    shares_diluted_ttm: float = Field(gt=0)

class ReitValuationData(BaseModel):
    valuation_profile: Literal[ValuationProfileEnum.REIT] = ValuationProfileEnum.REIT
    support_status: ProfileSupportStatusEnum = ProfileSupportStatusEnum.UNSUPPORTED_PROFILE
    affo_ttm: Optional[float] = None
    gross_asset_value: Optional[float] = None
    shares_diluted_ttm: float = Field(gt=0)

class BiotechValuationData(BaseModel):
    valuation_profile: Literal[ValuationProfileEnum.PRE_REVENUE_BIOTECH] = ValuationProfileEnum.PRE_REVENUE_BIOTECH
    support_status: ProfileSupportStatusEnum = ProfileSupportStatusEnum.UNSUPPORTED_PROFILE
    net_cash: Optional[float] = None
    cash_runway_months: Optional[float] = None
    shares_diluted_ttm: float = Field(gt=0)

class CommodityValuationData(BaseModel):
    valuation_profile: Literal[ValuationProfileEnum.COMMODITY_PRODUCER] = ValuationProfileEnum.COMMODITY_PRODUCER
    support_status: ProfileSupportStatusEnum = ProfileSupportStatusEnum.UNSUPPORTED_PROFILE
    ebitda_normalized_5y: Optional[float] = None
    reserve_life_years: Optional[float] = None
    shares_diluted_ttm: float = Field(gt=0)

ValuationProfileDataUnion = Annotated[
    Union[
        GeneralOperatingValuationData,
        BankValuationData,
        InsuranceValuationData,
        ReitValuationData,
        BiotechValuationData,
        CommodityValuationData,
    ],
    Field(discriminator="valuation_profile"),
]

class ValuationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filter_lineage: FilterLineage
    engine_lineage: EngineLineage
    valuation_profile: ValuationProfileEnum
    price_reference: PriceReference
    wacc_parameters: Optional[WaccParameters] = None
    market_consensus: MarketConsensusData
    profile_data: ValuationProfileDataUnion
    historical_reference: Optional[HistoricalArtifactReference] = None
    historical_series_status: HistoricalSeriesStatusEnum = HistoricalSeriesStatusEnum.NOT_PROVIDED
    historical_fcff_reference: Optional[HistoricalFcffArtifactReference] = None

    @model_validator(mode="after")
    def guard_historical_fcff_not_connected_to_fcf_base(self) -> "ValuationInput":
        if self.historical_fcff_reference is not None:
            if hasattr(self.profile_data, "fcf_basis_source"):
                source = getattr(self.profile_data, "fcf_basis_source", "")
                if "historical_fcff" in str(source).lower() or "production_fcff" in str(source).lower():
                    raise ValueError(
                        "Violation: HistoricalFcffArtifactReference cannot be selected as fcf_base."
                    )
        return self
