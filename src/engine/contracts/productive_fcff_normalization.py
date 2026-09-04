import json
import hashlib
from datetime import datetime, timezone
from enum import Enum
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, ConfigDict, Field

class NormalizationRoleEnum(str, Enum):
    NORMALIZED_FCFF = "NORMALIZED_FCFF"
    MID_CYCLE_FCFF = "MID_CYCLE_FCFF"

class NormalizationMethodEnum(str, Enum):
    HISTORICAL_MEDIAN = "HISTORICAL_MEDIAN"

class MethodologicalEligibilityEnum(str, Enum):
    ELIGIBLE = "ELIGIBLE"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    BLOCKED = "BLOCKED"

class ValuationInputEligibilityEnum(str, Enum):
    ELIGIBLE_FOR_VALUATION_ADAPTATION = "ELIGIBLE_FOR_VALUATION_ADAPTATION"
    NOT_AUTHORIZED = "NOT_AUTHORIZED"

class ProductiveFcffNormalizationPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str
    version: str
    allowed_classifications: List[str]
    minimum_calculated_years: int
    require_contiguous_history: bool
    require_exact_phase2c_reconciliation: bool
    require_phase3a_methodological_validity: bool
    allowed_methods: List[NormalizationMethodEnum]
    class_to_role_mapping: Dict[str, NormalizationRoleEnum]
    prohibited_exclusions: List[str]
    valuation_connection_status: str
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump()
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash

class ProductiveFcffNormalization(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    source_phase2c_run_id: str
    source_phase2c_artifact_reference: str
    source_phase2c_artifact_hash: str
    source_phase3a_run_id: str
    source_phase3a_assessment_reference: str
    source_phase3a_assessment_hash: str
    normalization_policy_id: str
    normalization_policy_hash: str
    economic_classification: Optional[str] = None
    normalization_role: Optional[NormalizationRoleEnum] = None
    normalization_method: Optional[NormalizationMethodEnum] = None
    years_used: List[int] = Field(default_factory=list)
    historical_fcff_values: Dict[str, float] = Field(default_factory=dict)
    normalized_fcff: Optional[float] = None
    currency: str = "USD"
    source_reconciliation_status: str = "EXACT_MATCH"
    methodological_eligibility: MethodologicalEligibilityEnum
    valuation_input_eligibility: ValuationInputEligibilityEnum
    blocking_reasons: List[str] = Field(default_factory=list)
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump()
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash

class ProductiveFcffNormalizationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    policy_id: str
    policy_hash: str
    scope_entities_count: int
    eligible_entities_count: int
    blocked_entities_count: int
    productive_normalization_status: str = "COMPLETED_LIMITED_SCOPE"
    valuation_input_eligibility: str = "ELIGIBLE_FOR_VALUATION_ADAPTATION"
    dcf_connection: str = "NOT_IMPLEMENTED"
    evaluations: List[ProductiveFcffNormalization] = Field(default_factory=list)
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump()
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()
