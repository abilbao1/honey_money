from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime, timezone

class FilterLineage(BaseModel):
    filter_strategy_id: str
    filter_strategy_version: str
    filter_strategy_hash: str
    filter_engine_version: str
    filter_run_id: str
    filter_result_reference: str
    original_eligibility_status: str
    is_valid_for_analysis: bool
    reasons_failed: List[str] = Field(default_factory=list)
    dual_zone_eligible: Optional[bool] = None

class EngineLineage(BaseModel):
    ticker: str
    run_id: str
    strategy_id: str
    strategy_definition_version: str
    valuation_rules_version: str
    llm_context_version: str
    strategy_definition_hash: str
    valuation_rules_hash: str
    executable_bundle_hash: str
    llm_context_hash: Optional[str] = None
    valuation_engine_version: str = "1.0.0"
    company_assessment_engine_version: str = "1.0.0"
    decision_engine_version: str = "1.0.0"
    input_artifact_references: List[str] = Field(default_factory=list)
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
