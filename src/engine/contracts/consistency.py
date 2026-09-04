from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime, timezone
from src.engine.contracts.enums import IssueSeverityEnum

class ConsistencyIssue(BaseModel):
    issue_id: str
    severity: IssueSeverityEnum
    engine: str
    field: Optional[str] = None
    message: str
    evidence_ids: List[str] = Field(default_factory=list)

class ConsistencyAuditResult(BaseModel):
    is_valid: bool
    has_blocking: bool
    issues: List[ConsistencyIssue] = Field(default_factory=list)
    audited_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
