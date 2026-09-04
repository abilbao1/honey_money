from pydantic import BaseModel, Field
from typing import List, Optional, Union, Literal, Dict, Any
from src.engine.contracts.enums import (
    ValuationProfileEnum,
    CalculationStatusEnum,
    ValuationStatusEnum,
    FcfBaseTypeEnum,
    FcfBasisStatusEnum,
    ReverseDcfStatusEnum,
    MultiplesStatusEnum,
)
from src.engine.contracts.consistency import ConsistencyIssue

class DcfAssumptions(BaseModel):
    years: int
    wacc_used: float
    terminal_growth_rate: float
    spread_wacc_terminal_growth: float
    growth_source: str
    growth_method: str
    growth_horizon: int
    annual_growth_rates_applied: List[float]
    annual_projected_fcf: List[float]
    applied_dilution_rate: float
    dilution_years_applied: int
    applied_fcf_basis: FcfBaseTypeEnum
    fcf_base_amount: float
    fcf_basis_status: FcfBasisStatusEnum
    fcf_fallback_applied: bool = False
    fcf_fallback_reason: Optional[str] = None

class DcfExecutionResult(BaseModel):
    pv_projected_fcf: float
    terminal_value: float
    pv_terminal_value: float
    terminal_value_share: float
    enterprise_value: float
    net_debt: float
    equity_value: float
    shares_diluted_ttm: float
    shares_projected_at_horizon: float
    target_price: float
    assumptions: DcfAssumptions

class ReverseDcfFixedVariables(BaseModel):
    wacc: float
    terminal_growth: float
    years: int
    shares_out: float
    net_debt: float

class ReverseDcfResult(BaseModel):
    solved_variable: str = "implied_growth_cagr"
    metric_description: str = "constant_fcf_growth_equivalent"
    status: ReverseDcfStatusEnum
    fixed_variables: ReverseDcfFixedVariables
    held_constant_variables: Dict[str, Any] = Field(default_factory=dict)
    search_interval: List[float]
    converged: bool
    final_residual: float
    iterations: int
    solution_found: Optional[float] = None
    interpretation_notes: str

class MultiplesSnapshot(BaseModel):
    status: MultiplesStatusEnum
    p_fcf_current: Optional[float] = None
    ev_ebitda_current: Optional[float] = None
    ev_sales_current: Optional[float] = None
    fcf_yield_current: Optional[float] = None
    historical_percentile: Optional[float] = None
    peer_percentile: Optional[float] = None

class GeneralOperatingValuationResult(BaseModel):
    valuation_profile: Literal[ValuationProfileEnum.GENERAL_OPERATING_COMPANY] = ValuationProfileEnum.GENERAL_OPERATING_COMPANY
    calculation_status: CalculationStatusEnum = CalculationStatusEnum.VALID
    valuation_status: ValuationStatusEnum = ValuationStatusEnum.VALIDATED
    status: ValuationStatusEnum = ValuationStatusEnum.VALIDATED
    dcf: Optional[DcfExecutionResult] = None
    reverse_dcf: Optional[ReverseDcfResult] = None
    multiples: MultiplesSnapshot
    margin_of_safety: Optional[float] = None
    expected_upside: Optional[float] = None
    issues: List[ConsistencyIssue] = Field(default_factory=list)

class UnsupportedValuationResult(BaseModel):
    valuation_profile: ValuationProfileEnum
    calculation_status: CalculationStatusEnum = CalculationStatusEnum.NOT_RUN
    valuation_status: ValuationStatusEnum = ValuationStatusEnum.UNSUPPORTED_PROFILE
    status: ValuationStatusEnum = ValuationStatusEnum.UNSUPPORTED_PROFILE
    message: str
    issues: List[ConsistencyIssue] = Field(default_factory=list)

ValuationResultUnion = Union[GeneralOperatingValuationResult, UnsupportedValuationResult]
