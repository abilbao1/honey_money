from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional, Union

class ValuationAssumptionItem(BaseModel):
    name: str
    value: Any
    unit: str
    source: str
    source_date: Optional[str] = None
    source_type: str # "UPSTREAM", "STRATEGY_RULE", "MANUAL_CONTROLLED_ASSUMPTION", "EXTERNAL_VERIFIED"
    methodology: str
    confidence: str # "HIGH", "MEDIUM", "LOW"
    status: str # "PROVISIONAL", "VALIDATED"
    applies_to_years: str

class ValuationAssumptionsDocument(BaseModel):
    ticker: str
    run_id: str
    observed_data: Dict[str, Any]
    derived_data: Dict[str, Any]
    strategy_parameters: Dict[str, Any]
    manual_parameters: Dict[str, Any]
    hypotheses: List[ValuationAssumptionItem]
    calculated_results_summary: Dict[str, Any]
