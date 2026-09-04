from src.engine.contracts.enums import (
    ValuationProfileEnum,
    CalculationStatusEnum,
    ValuationStatusEnum,
)
from src.engine.contracts.valuation_inputs import ValuationInput
from src.engine.contracts.valuation_results import (
    GeneralOperatingValuationResult,
    ValuationResultUnion,
)
from src.engine.contracts.consistency import ConsistencyAuditResult
from src.engine.bundle.loader import StrategyBundle
from src.engine.profiles.general_operating import GeneralOperatingProfileExecutor
from src.engine.profiles.unsupported import UnsupportedProfileExecutor
from src.engine.consistency_engine import ConsistencyEngine

class ValuationEngine:
    def __init__(self, bundle: StrategyBundle):
        self.bundle = bundle
        self.rules = bundle.valuation_rules
        self.general_executor = GeneralOperatingProfileExecutor()
        self.unsupported_executor = UnsupportedProfileExecutor()

    def run(self, val_input: ValuationInput) -> Tuple[ValuationResultUnion, ConsistencyAuditResult]:
        profile = val_input.valuation_profile

        # 1. Despacho por perfil
        if profile == ValuationProfileEnum.GENERAL_OPERATING_COMPANY:
            raw_res = self.general_executor.execute(val_input, self.rules)
        else:
            raw_res = self.unsupported_executor.execute(val_input, self.rules)

        # 2. Auditoría de coherencia matemática
        if isinstance(raw_res, GeneralOperatingValuationResult):
            audit_res = ConsistencyEngine.audit(val_input, raw_res, self.rules)
            
            # Si hay incidencias BLOCKING y el estado no es INSUFFICIENT_DATA, el estado final DEBE ser INVALID
            if audit_res.has_blocking and raw_res.valuation_status != ValuationStatusEnum.INSUFFICIENT_DATA:
                raw_res.calculation_status = CalculationStatusEnum.INVALID
                raw_res.valuation_status = ValuationStatusEnum.INVALID
                raw_res.status = ValuationStatusEnum.INVALID

            # Si hay incidencias PROV_ y la valoración no es INVALID ni INSUFFICIENT_DATA
            has_prov_issues = any(i.issue_id.startswith("PROV_") for i in audit_res.issues)
            if has_prov_issues and raw_res.valuation_status == ValuationStatusEnum.VALIDATED:
                raw_res.valuation_status = ValuationStatusEnum.PROVISIONAL
                raw_res.status = ValuationStatusEnum.PROVISIONAL

            # Unificar issues en el resultado
            raw_res.issues = audit_res.issues
            return raw_res, audit_res
        else:
            # Perfil no soportado
            audit_res = ConsistencyAuditResult(
                is_valid=False,
                has_blocking=True,
                issues=raw_res.issues,
            )
            return raw_res, audit_res
