from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional

class UpstreamInputAuditReport(BaseModel):
    ticker: str
    cik: Optional[str] = None
    exact_dates: Dict[str, str] = Field(default_factory=dict)
    fiscal_period: str = "TTM"
    currency: str = "USD"
    scale_and_units: Dict[str, str] = Field(default_factory=dict)
    split_adjusted: bool = True
    split_notes: Optional[str] = None
    ticker_cik_matched: bool = True
    sec_yahoo_coherence: Dict[str, Any] = Field(default_factory=dict)
    consensus_labels_verified: bool = True
    market_cap_reconciled: bool = True
    reconciliation_gap_pct: float = 0.0
    fcf_margin: Optional[float] = None
    ebitda_margin: Optional[float] = None
    audit_findings: List[str] = Field(default_factory=list)
    audit_status: str = "PASSED" # "PASSED", "WARNING", "BLOCKING"
