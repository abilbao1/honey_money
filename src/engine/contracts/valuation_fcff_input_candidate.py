"""Valuation FCFF Input Candidate Contract v1.

Defines the typed intermediate valuation candidate models, policies, manifests,
and validation containers. Enforces strict non-authorization of valuation and
zero DCF connection.
"""

import hashlib
import json
from datetime import datetime, date, timezone
from enum import Enum
from typing import List, Optional, Any, Dict
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.engine.contracts.productive_fcff_normalization import (
    NormalizationRoleEnum,
    NormalizationMethodEnum,
    ProductiveFcffNormalization,
)
from src.engine.contracts.fcff_methodological_certification_v2 import (
    MethodologicalCertificationStatusEnum,
    FcffMethodologicalCertificationV2,
)


class ValuationInputRoleEnum(str, Enum):
    BASE_YEAR_NORMALIZED_FCFF = "BASE_YEAR_NORMALIZED_FCFF"
    MID_CYCLE_REFERENCE_FCFF = "MID_CYCLE_REFERENCE_FCFF"


class ValuationInputCandidateStatusEnum(str, Enum):
    CANDIDATE_CREATED = "CANDIDATE_CREATED"
    BLOCKED = "BLOCKED"
    INVALID_SOURCE = "INVALID_SOURCE"


class ValuationAuthorizationStatusEnum(str, Enum):
    NOT_AUTHORIZED = "NOT_AUTHORIZED"


class DcfConnectionStatusEnum(str, Enum):
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"


class ValuationFcffCandidateRunStatusEnum(str, Enum):
    COMPLETED_LIMITED_SCOPE = "COMPLETED_LIMITED_SCOPE"
    COMPLETED_WITH_BLOCKED_ENTITIES = "COMPLETED_WITH_BLOCKED_ENTITIES"
    INVALID_RUN = "INVALID_RUN"


class ValuationCandidateInvalidSourceError(Exception):
    """Raised when source integrity, identity, hash, or linkage fails."""
    pass


class ValuationCandidateBlockedError(Exception):
    """Raised when source is structurally valid but blocked by methodological criteria."""
    pass


class ValuationFcffHistoricalObservationReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fiscal_year: int
    source_period_start: date
    source_period_end: date
    source_phase2c_year_hash: str


class NormalizationRoleToValuationInputRoleRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_role: NormalizationRoleEnum
    target_role: ValuationInputRoleEnum
    semantic_description: str
    rule_id: str
    rule_version: str


class ValuationCandidateEvidenceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_artifact_reference: str
    source_artifact_filesystem_sha256: str
    source_artifact_canonical_hash: str
    source_field_path: str
    observed_value: Any
    evidence_role: str


class ValuationFcffInputCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str

    source_productive_normalization_run_id: str
    source_productive_normalization_reference: str
    source_productive_normalization_filesystem_sha256: str
    source_productive_normalization_canonical_hash: str

    source_methodological_certification_run_id: str
    source_methodological_certification_reference: str
    source_methodological_certification_filesystem_sha256: str
    source_methodological_certification_canonical_hash: str

    normalization_role: NormalizationRoleEnum
    normalization_method: Optional[NormalizationMethodEnum] = None
    normalized_fcff: Optional[float] = None
    currency: str

    historical_observations: List[ValuationFcffHistoricalObservationReference] = Field(default_factory=list)
    normalization_policy_id: str
    normalization_policy_version: str
    methodological_certification_status: MethodologicalCertificationStatusEnum

    valuation_input_role: Optional[ValuationInputRoleEnum] = None
    valuation_input_role_rule_id: Optional[str] = None
    valuation_input_role_rule_version: Optional[str] = None

    valuation_input_candidate_status: ValuationInputCandidateStatusEnum
    valuation_authorization_status: ValuationAuthorizationStatusEnum = ValuationAuthorizationStatusEnum.NOT_AUTHORIZED
    dcf_connection_status: DcfConnectionStatusEnum = DcfConnectionStatusEnum.NOT_IMPLEMENTED

    limitations: List[str] = Field(default_factory=list)
    blocking_reasons: List[str] = Field(default_factory=list)
    evidence_references: List[ValuationCandidateEvidenceReference] = Field(default_factory=list)

    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def validate_invariants(self) -> "ValuationFcffInputCandidate":
        if self.valuation_authorization_status != ValuationAuthorizationStatusEnum.NOT_AUTHORIZED:
            raise ValueError(
                f"valuation_authorization_status must be NOT_AUTHORIZED, got {self.valuation_authorization_status}"
            )
        if self.dcf_connection_status != DcfConnectionStatusEnum.NOT_IMPLEMENTED:
            raise ValueError(
                f"dcf_connection_status must be NOT_IMPLEMENTED, got {self.dcf_connection_status}"
            )

        if self.valuation_input_candidate_status == ValuationInputCandidateStatusEnum.CANDIDATE_CREATED:
            if self.normalized_fcff is None:
                raise ValueError("CANDIDATE_CREATED requires non-null normalized_fcff.")
            if self.valuation_input_role is None:
                raise ValueError("CANDIDATE_CREATED requires non-null valuation_input_role.")
            if self.valuation_input_role_rule_id is None:
                raise ValueError("CANDIDATE_CREATED requires valuation_input_role_rule_id.")
            if self.valuation_input_role_rule_version is None:
                raise ValueError("CANDIDATE_CREATED requires valuation_input_role_rule_version.")
            if len(self.blocking_reasons) > 0:
                raise ValueError(f"CANDIDATE_CREATED cannot contain blocking reasons: {self.blocking_reasons}")
            if len(self.historical_observations) == 0:
                raise ValueError("CANDIDATE_CREATED requires at least one historical observation.")

            # Invariants on historical observations
            years = [obs.fiscal_year for obs in self.historical_observations]
            if len(years) != len(set(years)):
                raise ValueError(f"Historical observation fiscal years must be unique: {years}")
            if years != sorted(years):
                raise ValueError(f"Historical observations must be strictly sorted by fiscal_year: {years}")

            periods = [(obs.source_period_start, obs.source_period_end) for obs in self.historical_observations]
            if len(periods) != len(set(periods)):
                raise ValueError("Historical observation periods must be unique.")

            for i in range(len(self.historical_observations)):
                obs = self.historical_observations[i]
                if not obs.source_phase2c_year_hash or obs.source_phase2c_year_hash.strip() == "":
                    raise ValueError(f"Historical observation hash cannot be empty for year {obs.fiscal_year}")
                if obs.source_period_end < obs.source_period_start:
                    raise ValueError(f"source_period_end before start in year {obs.fiscal_year}")
                if i > 0:
                    prev_obs = self.historical_observations[i - 1]
                    if obs.source_period_start < prev_obs.source_period_end:
                        raise ValueError(
                            f"Overlapping periods detected: year {prev_obs.fiscal_year} ends {prev_obs.source_period_end} "
                            f"and year {obs.fiscal_year} starts {obs.source_period_start}"
                        )
        else:
            # BLOCKED or INVALID_SOURCE
            if self.normalized_fcff is not None:
                raise ValueError(f"{self.valuation_input_candidate_status} must have normalized_fcff = None.")
            if self.valuation_input_role is not None:
                raise ValueError(f"{self.valuation_input_candidate_status} must have valuation_input_role = None.")
            if len(self.blocking_reasons) == 0:
                raise ValueError(f"{self.valuation_input_candidate_status} requires non-empty blocking_reasons.")

        return self

    def compute_canonical_content_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_content_hash() == self.artifact_content_hash


class ValuationFcffInputCandidateReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    valuation_fcff_candidate_status: ValuationFcffCandidateRunStatusEnum
    policy_id: str
    policy_version: str
    policy_hash: str
    manifest_reference: str
    source_productive_normalization_run_id: str
    source_methodological_certification_run_id: str
    scope_entities_count: int
    candidates_created_count: int
    candidates_blocked_count: int
    invalid_source_count: int
    valuation_authorization_status: ValuationAuthorizationStatusEnum = ValuationAuthorizationStatusEnum.NOT_AUTHORIZED
    dcf_connection_status: DcfConnectionStatusEnum = DcfConnectionStatusEnum.NOT_IMPLEMENTED
    results: List[ValuationFcffInputCandidate] = Field(default_factory=list)
    artifact_content_hash: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def validate_report_invariants(self) -> "ValuationFcffInputCandidateReport":
        total = len(self.results)
        if self.scope_entities_count != total:
            raise ValueError(f"scope_entities_count ({self.scope_entities_count}) != len(results) ({total})")
        if self.candidates_created_count + self.candidates_blocked_count + self.invalid_source_count != total:
            raise ValueError("Candidate status counts do not sum to total scope entities count.")
        if self.valuation_authorization_status != ValuationAuthorizationStatusEnum.NOT_AUTHORIZED:
            raise ValueError("Report valuation_authorization_status must be NOT_AUTHORIZED.")
        if self.dcf_connection_status != DcfConnectionStatusEnum.NOT_IMPLEMENTED:
            raise ValueError("Report dcf_connection_status must be NOT_IMPLEMENTED.")

        created_count = sum(1 for r in self.results if r.valuation_input_candidate_status == ValuationInputCandidateStatusEnum.CANDIDATE_CREATED)
        blocked_count = sum(1 for r in self.results if r.valuation_input_candidate_status == ValuationInputCandidateStatusEnum.BLOCKED)
        invalid_count = sum(1 for r in self.results if r.valuation_input_candidate_status == ValuationInputCandidateStatusEnum.INVALID_SOURCE)

        if self.candidates_created_count != created_count:
            raise ValueError(f"candidates_created_count ({self.candidates_created_count}) != actual ({created_count})")
        if self.candidates_blocked_count != blocked_count:
            raise ValueError(f"candidates_blocked_count ({self.candidates_blocked_count}) != actual ({blocked_count})")
        if self.invalid_source_count != invalid_count:
            raise ValueError(f"invalid_source_count ({self.invalid_source_count}) != actual ({invalid_count})")

        return self

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class ValuationFcffInputCandidatePolicyV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str
    version: str
    accepted_certification_statuses: List[MethodologicalCertificationStatusEnum]
    accepted_methodological_eligibility_statuses: List[str]
    accepted_normalization_roles: List[NormalizationRoleEnum]
    normalization_role_to_valuation_input_role_rules: List[NormalizationRoleToValuationInputRoleRule]
    require_exact_source_integrity: bool
    require_not_authorized_valuation_state: bool
    require_dcf_not_implemented: bool
    allow_value_transformation: bool
    allow_currency_conversion: bool
    allow_scaling: bool
    allow_manual_override: bool
    artifact_content_hash: Optional[str] = None

    @model_validator(mode="after")
    def validate_policy_invariants(self) -> "ValuationFcffInputCandidatePolicyV1":
        if self.accepted_certification_statuses != [MethodologicalCertificationStatusEnum.CERTIFIED]:
            raise ValueError("Policy only accepts [CERTIFIED] certification status.")
        if self.accepted_methodological_eligibility_statuses != ["ELIGIBLE"]:
            raise ValueError("Policy only accepts [ELIGIBLE] methodological eligibility.")
        if self.allow_value_transformation is not False:
            raise ValueError("Policy must strictly prohibit value transformation (allow_value_transformation=False).")
        if self.allow_currency_conversion is not False:
            raise ValueError("Policy must strictly prohibit currency conversion (allow_currency_conversion=False).")
        if self.allow_scaling is not False:
            raise ValueError("Policy must strictly prohibit scaling (allow_scaling=False).")
        if self.allow_manual_override is not False:
            raise ValueError("Policy must strictly prohibit manual override (allow_manual_override=False).")
        if self.require_exact_source_integrity is not True:
            raise ValueError("Policy requires require_exact_source_integrity=True.")
        if self.require_not_authorized_valuation_state is not True:
            raise ValueError("Policy requires require_not_authorized_valuation_state=True.")
        if self.require_dcf_not_implemented is not True:
            raise ValueError("Policy requires require_dcf_not_implemented=True.")

        source_roles = [r.source_role for r in self.normalization_role_to_valuation_input_role_rules]
        if len(source_roles) != len(set(source_roles)):
            raise ValueError("Duplicate source_role found in normalization_role_to_valuation_input_role_rules.")

        return self

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class ValuationFcffCandidateManifestEntity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    productive_normalization_reference: str
    productive_normalization_filesystem_sha256: str
    productive_normalization_canonical_hash: str
    methodological_certification_reference: str
    methodological_certification_filesystem_sha256: str
    methodological_certification_canonical_hash: str


class ValuationFcffInputCandidateManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_id: str
    version: str
    source_productive_normalization_run_id: str
    source_methodological_certification_run_id: str
    output_run_id: str
    policy_reference: str
    policy_filesystem_sha256: str
    policy_canonical_hash: str
    loader_version: str
    adapter_version: str
    valuation_authorization_status: ValuationAuthorizationStatusEnum
    dcf_connection_status: DcfConnectionStatusEnum
    entities: List[ValuationFcffCandidateManifestEntity]
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(mode="json")
        data["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def verify_content_hash(self) -> bool:
        return self.compute_canonical_hash() == self.artifact_content_hash


class ValuationFcffCandidateValidatedInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    productive_normalization: ProductiveFcffNormalization
    methodological_certification: FcffMethodologicalCertificationV2
    source_productive_normalization_run_id: str
    source_productive_normalization_reference: str
    source_productive_normalization_filesystem_sha256: str
    source_productive_normalization_canonical_hash: str
    source_methodological_certification_run_id: str
    source_methodological_certification_reference: str
    source_methodological_certification_filesystem_sha256: str
    source_methodological_certification_canonical_hash: str
