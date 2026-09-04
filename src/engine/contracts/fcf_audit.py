from pydantic import BaseModel, Field
from typing import List, Dict, Optional, Any
from datetime import datetime, timezone

class FcfSemanticAuditReport(BaseModel):
    ticker: str
    cik: str
    upstream_run_id: str
    data_cutoff: str
    artifact_content_hash: str
    current_flow_label: str = "LEVERED_CASH_FLOW_PROXY"
    current_flow_formula: str = "cfo - abs(capex)"
    current_flow_classification: str = "LEVERED_AFTER_DEBT_INTEREST"
    is_valid_as_unlevered_fcff: bool = False
    double_counting_risk_description: str = (
        "CFO under US-GAAP (ASC 230) already subtracts contractual interest paid to debtholders. "
        "Discounting CFO - CapEx at WACC and subsequently subtracting Net Debt double-counts debt obligations."
    )
    unlevered_fcff_prerequisites: Dict[str, bool] = Field(default_factory=dict)
    exploratory_fcff_candidate_summary: Optional[Dict[str, Any]] = None
    audit_findings: List[str] = Field(default_factory=list)
    methodological_recommendation: str = (
        "Adopt Architecture A (FCFF = CFO + interest_expense * (1 - tax_rate) - CapEx) for DCF discounting at WACC, "
        "or Architecture B (FCFE discounted at Cost of Equity without subtracting Net Debt again)."
    )
    audited_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
