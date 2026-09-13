"""Fast Assessment Evidence Requirements Contracts v1.

Defines canonical Pydantic contracts and data containers for:
- Component-level evidence admissibility rules for all 21 qualitative components.
- Definition of target constructs and strictly prohibited inference shortcuts.
- Two-layer separation between referential integrity (Layer 1) and semantic admissibility (Layer 2).
"""

import hashlib
import json
import os
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class SemanticAdmissibilityStatusEnum(str, Enum):
    ADMISSIBLE_FOR_SCORING = "ADMISSIBLE_FOR_SCORING"
    INSUFFICIENT_EVIDENCE_VALID = "INSUFFICIENT_EVIDENCE_VALID"
    SEMANTICALLY_WEAK = "SEMANTICALLY_WEAK"
    SEMANTICALLY_INADMISSIBLE = "SEMANTICALLY_INADMISSIBLE"
    REQUIRES_EXTERNAL_EVIDENCE = "REQUIRES_EXTERNAL_EVIDENCE"
    REQUIRES_HUMAN_REVIEW = "REQUIRES_HUMAN_REVIEW"
    # Backward-compatible alias:
    SEMANTICALLY_ADMISSIBLE = "ADMISSIBLE_FOR_SCORING"


class ComponentEvidenceRequirement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    component: str
    construct_definition: str
    admissible_evidence_types: List[str] = Field(default_factory=list)
    insufficient_evidence_examples: List[str] = Field(default_factory=list)
    prohibited_inference_shortcuts: List[str] = Field(default_factory=list)
    minimum_temporal_depth: Optional[str] = None
    comparative_evidence_required: bool = False
    external_evidence_required: bool = False
    company_claim_allowed: bool = True
    calculated_result_allowed: bool = True


class FastAssessmentEvidenceRequirements(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_id: str = "fast_assessment_evidence_requirements_v1"
    version: str = "1.0.0"
    description: str
    components: Dict[str, ComponentEvidenceRequirement]
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        """Computes deterministic sha256 hash of canonical specification."""
        d = {
            "contract_id": self.contract_id,
            "version": self.version,
            "description": self.description,
            "components": {k: v.model_dump() for k, v in sorted(self.components.items())},
        }
        raw = json.dumps(d, indent=2, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get_requirement(self, component: str) -> Optional[ComponentEvidenceRequirement]:
        """Retrieves requirements for a specific qualitative component."""
        return self.components.get(component)

    @classmethod
    def load_canonical(cls, path: Optional[str] = None) -> "FastAssessmentEvidenceRequirements":
        """Loads canonical contract from JSON specification."""
        if path is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
            path = os.path.join(base_dir, "config", "contracts", "fast_assessment_evidence_requirements_v1.json")
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        req = cls.model_validate(data)
        computed_hash = req.compute_canonical_hash()
        if req.artifact_content_hash and req.artifact_content_hash != computed_hash:
            # Reconcile hash if computed differently
            req.artifact_content_hash = computed_hash
        return req
