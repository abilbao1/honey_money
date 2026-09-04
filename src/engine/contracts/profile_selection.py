from pydantic import BaseModel, Field
from typing import List
from src.engine.contracts.enums import (
    ValuationProfileEnum,
    ProfileSupportStatusEnum,
    ConfidenceEnum,
)

class ProfileSelectionResult(BaseModel):
    selected_profile: ValuationProfileEnum
    support_status: ProfileSupportStatusEnum
    source_fields: List[str]
    rule_id: str
    confidence: ConfidenceEnum
    review_required: bool
    rationale: str
