"""Intake registry: known upstream limitations and eligibility labels, loaded from config/deep.

The registry is data, not code. It is hashed (canonical JSON) and the hash is recorded in each
intake package, so a package states exactly which limitation registry it was built against.
"""

import json
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.deep.hashing import canonical_sha256

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parents[2] / "config" / "deep" / "intake_registry.json"


class LimitationStatus(str, Enum):
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"
    RESERVED_FOR_ARGON = "RESERVED_FOR_ARGON"
    OBSERVATION = "OBSERVATION"


class AppliesWhen(str, Enum):
    ALWAYS = "ALWAYS"
    FAST_LAYER_PRESENT = "FAST_LAYER_PRESENT"
    DISTRESS_LAYER_PRESENT = "DISTRESS_LAYER_PRESENT"
    MARKET_LAYER_PRESENT = "MARKET_LAYER_PRESENT"


class LimitationEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    limitation_id: str = Field(pattern=r"^[A-Z][A-Za-z0-9\-]{2,30}$")
    title: str = Field(min_length=1, max_length=300)
    status: LimitationStatus
    mandatory_in_intake: bool
    applies_when: AppliesWhen
    blocks_first_vertical: bool
    nonevidential_component_ids: Tuple[str, ...] = ()
    forbids_distress_complete: bool = False
    contract_ref: str
    summary: str = Field(min_length=1, max_length=1000)
    resolution_ref: Optional[str] = None

    @model_validator(mode="after")
    def _resolution(self) -> "LimitationEntry":
        if self.status is LimitationStatus.RESOLVED and not self.resolution_ref:
            raise ValueError("RESOLVED limitation requires resolution_ref")
        if self.status is not LimitationStatus.RESOLVED and self.resolution_ref:
            raise ValueError("resolution_ref is only valid for RESOLVED limitations")
        return self

    @property
    def is_open_mandatory(self) -> bool:
        return self.status is LimitationStatus.OPEN and self.mandatory_in_intake


class EligibilityRules(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    eligible_gate_statuses: Tuple[str, ...] = Field(min_length=1)
    scored_result_statuses: Tuple[str, ...] = Field(min_length=1)
    coverage_tiers_without_limitation: Tuple[str, ...]


class IntakeRegistry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    registry_id: str
    registry_version: str
    status: str
    mandate: str
    note: str
    eligibility_rules: EligibilityRules
    component_status_grades: Dict[str, str]
    limitations: Tuple[LimitationEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique(self) -> "IntakeRegistry":
        ids = [e.limitation_id for e in self.limitations]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate limitation_id in registry")
        return self

    @property
    def sha256(self) -> str:
        return canonical_sha256(self.model_dump(mode="json"))

    def entry(self, limitation_id: str) -> Optional[LimitationEntry]:
        for e in self.limitations:
            if e.limitation_id == limitation_id:
                return e
        return None

    def open_entries(self) -> List[LimitationEntry]:
        return [e for e in self.limitations if e.status is LimitationStatus.OPEN]


def load_registry(path: Optional[Path] = None) -> IntakeRegistry:
    p = Path(path) if path is not None else DEFAULT_REGISTRY_PATH
    with open(p, "r", encoding="utf-8") as f:
        return IntakeRegistry.model_validate(json.load(f))
