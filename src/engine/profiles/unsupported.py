from typing import Dict, Any
from src.engine.contracts.enums import (
    CalculationStatusEnum,
    ValuationStatusEnum,
    IssueSeverityEnum,
)
from src.engine.contracts.consistency import ConsistencyIssue
from src.engine.contracts.valuation_inputs import ValuationInput
from src.engine.contracts.valuation_results import UnsupportedValuationResult
from src.engine.profiles.base import BaseValuationProfile

class UnsupportedProfileExecutor(BaseValuationProfile):
    def execute(self, val_input: ValuationInput, rules: Dict[str, Any]) -> UnsupportedValuationResult:
        profile = val_input.valuation_profile
        msg = f"El perfil {profile.value} no está soportado en la Fase 1 Vertical. Requiere métricas y modelos especializados."
        issue = ConsistencyIssue(
            issue_id="ERR_UNSUPPORTED_PROFILE_PHASE_1",
            severity=IssueSeverityEnum.BLOCKING,
            engine="ValuationEngine",
            field="valuation_profile",
            message=msg,
        )
        return UnsupportedValuationResult(
            valuation_profile=profile,
            calculation_status=CalculationStatusEnum.NOT_RUN,
            valuation_status=ValuationStatusEnum.UNSUPPORTED_PROFILE,
            status=ValuationStatusEnum.UNSUPPORTED_PROFILE,
            message=msg,
            issues=[issue],
        )
