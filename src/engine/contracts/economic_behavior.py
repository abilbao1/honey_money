import hashlib
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime, timezone

class EconomicBehaviorSignals(BaseModel):
    ticker: str
    cik: str
    run_id: str
    data_cutoff: str
    status: str = "DESCRIPTIVE_SIGNALS_ONLY"
    revenue_cagr_available_years: Optional[float] = None
    margin_peak: Optional[float] = None
    margin_trough: Optional[float] = None
    margin_peak_trough_range: Optional[float] = None
    margin_mean: Optional[float] = None
    margin_std: Optional[float] = None
    margin_cv: Optional[float] = None
    fcf_min: Optional[float] = None
    fcf_max: Optional[float] = None
    capex_mean: Optional[float] = None
    da_mean: Optional[float] = None
    capex_to_da_ratio_mean: Optional[float] = None
    temporal_coverage_years: int = 0
    signals_summary: List[str] = Field(default_factory=list)
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def compute_signals_hash(self) -> str:
        serialized = self.model_dump_json(exclude={"generated_at"})
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
