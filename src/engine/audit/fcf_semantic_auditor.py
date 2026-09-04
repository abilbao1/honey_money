from typing import Dict, Any, List
from datetime import datetime, timezone
from pydantic import BaseModel, Field

from src.engine.contracts.enums import (
    FcfSemanticTypeEnum,
    IssueSeverityEnum,
)

class ComponentSemanticDetail(BaseModel):
    name: str
    accounting_treatment: str
    sec_tags: List[str]
    sign_convention: str
    distortion_potential: str

class FcfSemanticAuditReport(BaseModel):
    audit_id: str = "FCF_SEMANTIC_AUDIT_PHASE2A"
    current_upstream_formula: str = "fcf_ttm = calculate_ttm_flow(operating_cash_flow) - abs(calculate_ttm_flow(capex))"
    upstream_source_files: List[str] = Field(default_factory=lambda: [
        "investment_os/src/metrics.py:375",
        "investment_os/src/enrichment.py:264",
    ])
    components: Dict[str, ComponentSemanticDetail]
    formal_classification: FcfSemanticTypeEnum = FcfSemanticTypeEnum.LEVERED_CASH_FLOW_PROXY
    methodological_incompatibility: Dict[str, Any]
    compatible_alternatives: List[Dict[str, Any]]
    audited_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

def build_fcf_semantic_audit() -> FcfSemanticAuditReport:
    components = {
        "formula": ComponentSemanticDetail(
            name="Formula Basica",
            accounting_treatment="Resta directa de CapEx del CFO: FCF = CFO - |CapEx|.",
            sec_tags=["operating_cash_flow", "capex"],
            sign_convention="CFO con signo contable (positivo si entrada, negativo si consumo), CapEx forzado positivo mediante abs() y restado.",
            distortion_potential="No distingue entre flujo operativo no apalancado (FCFF) y flujo residual para el accionista (FCFE)."
        ),
        "operating_cash_flow": ComponentSemanticDetail(
            name="CFO (Cash Flow from Operations)",
            accounting_treatment="Calculado via metodo indirecto a partir de Net Income (GAAP), ajustado por partidas no monetarias y variacion de NWC.",
            sec_tags=[
                "us-gaap:NetCashProvidedByUsedInOperatingActivities",
                "us-gaap:NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"
            ],
            sign_convention="Positivo si inflow neto, negativo si outflow neto.",
            distortion_potential="Ya tiene deducido el gasto por intereses de la deuda (cost of debt service), por lo que NO es un flujo para la firma completa (FCFF)."
        ),
        "capex": ComponentSemanticDetail(
            name="Capital Expenditures (CapEx)",
            accounting_treatment="Pagos en efectivo para adquirir propiedad, planta y equipo o activos productivos.",
            sec_tags=[
                "us-gaap:PaymentsToAcquirePropertyPlantAndEquipment",
                "us-gaap:PaymentsToAcquireProductiveAssets"
            ],
            sign_convention="Forzado a valor absoluto positivo en Python y restado de CFO.",
            distortion_potential="Mezcla CapEx de mantenimiento (reemplazo de depreciacion) y CapEx de crecimiento (expansion discrecional)."
        ),
        "interest_treatment": ComponentSemanticDetail(
            name="Tratamiento de Intereses",
            accounting_treatment="Bajo US-GAAP (ASC 230), los intereses pagados se clasifican obligatoriamente como flujo operativo en CFO. Net Income ya deduce Interest Expense.",
            sec_tags=["us-gaap:InterestExpense", "us-gaap:InterestPaidNet"],
            sign_convention="Deducido previamente en CFO.",
            distortion_potential="Al estar los intereses deducidos en CFO, el flujo de caja resultante ya esta apalancado (post-deuda). Descontarlo con WACC duplica el coste de la deuda."
        ),
        "taxes_treatment": ComponentSemanticDetail(
            name="Tratamiento de Impuestos",
            accounting_treatment="Impuestos pagados en efectivo (cash taxes) deducidos dentro de CFO.",
            sec_tags=["us-gaap:IncomeTaxesPaidNet", "us-gaap:IncomeTaxesPaid"],
            sign_convention="Deducido en CFO.",
            distortion_potential="Al deducir impuestos reales post-intereses, no se anade el escudo fiscal (interest tax shield) necesario para reconstruir NOPAT."
        ),
        "debt_financing_treatment": ComponentSemanticDetail(
            name="Tratamiento de Deuda Emitida o Amortizada",
            accounting_treatment="Emision y amortizacion de deuda se registran en Cash Flow from Financing (CFF).",
            sec_tags=["us-gaap:ProceedsFromIssuanceOfLongTermDebt", "us-gaap:RepaymentsOfLongTermDebt"],
            sign_convention="Completamente ignorados por la formula actual.",
            distortion_potential="No es un FCFE completo porque no computa la variacion neta de deuda (Net Debt Issued)."
        ),
        "acquisitions_treatment": ComponentSemanticDetail(
            name="Tratamiento de Adquisiciones de Negocios",
            accounting_treatment="Pagos por adquisiciones de empresas se clasifican en Cash Flow from Investing (CFI), pero fuera de CapEx.",
            sec_tags=["us-gaap:PaymentsToAcquireBusinessesNetOfCashAcquired"],
            sign_convention="Excluido de CapEx.",
            distortion_potential="Empresas con crecimiento inorganico intensivo (e.g. roll-ups o Tech M&A) muestran un FCF aparentemente elevado porque la expansion se financia via M&A no restado en CapEx."
        ),
        "working_capital_treatment": ComponentSemanticDetail(
            name="Tratamiento de Capital Circulante (Working Capital)",
            accounting_treatment="Variaciones en cuentas por cobrar, inventarios y proveedores integradas dentro de CFO.",
            sec_tags=["us-gaap:IncreaseDecreaseInOperatingCapital"],
            sign_convention="Deducido/sumado en CFO.",
            distortion_potential="En empresas ciclicas, el capital circulante fluctua violentamente entre auges y caidas, distorsionando el FCF anual."
        ),
        "sbc_treatment": ComponentSemanticDetail(
            name="Tratamiento de Compensacion Basada en Acciones (SBC)",
            accounting_treatment="Gasto no monetario sumado de nuevo (add-back) a Net Income dentro de CFO.",
            sec_tags=["us-gaap:ShareBasedCompensation"],
            sign_convention="Sumado positivamente en CFO.",
            distortion_potential="Infla artificialmente el CFO reportado si la empresa compensa masivamente en equity (dilucion futura no reflejada en cash flow)."
        )
    }

    incompatibility = {
        "issue_id": "ERR_METHODOLOGICAL_DCF_CASH_FLOW_MISMATCH",
        "severity": IssueSeverityEnum.BLOCKING.value,
        "classification": "DOUBLE_COUNTING_DEBT_INCONSISTENCY",
        "diagnosis": (
            "El flujo actual fcf_ttm = CFO - CapEx es un proxy apalancado (LEVERED_CASH_FLOW_PROXY) porque el CFO bajo US-GAAP "
            "ya incorpora la deduccion del gasto por intereses de la deuda (coste de servicio financiero). "
            "Al proyectar este flujo y descontarlo con WACC (tasa para toda la firma) para calcular Enterprise Value (EV), "
            "y posteriormente restar de nuevo la Deuda Neta (Net Debt) para llegar al Equity Value, el modelo penaliza la deuda "
            "por partida doble: (1) como menor flujo de caja en el numerador, y (2) como deduccion de principal en el puente EV a Equity Value. "
            "Adicionalmente, aplicar WACC a un flujo apalancado viola la congruencia financiera de la tasa de descuento."
        ),
        "impact": "BLOCKING. Requiere resolucion metodologica en la definicion de contratos de la Fase 2B antes de aplicar DCF."
    }

    alternatives = [
        {
            "alternative_id": "ALT_1_UNLEVERED_FCFF_WACC",
            "name": "DCF No Apalancado (FCFF descontado con WACC para obtener Enterprise Value)",
            "flow_formula": "FCFF = CFO + Interest_Expense * (1 - Tax_Rate) - CapEx  (o NOPAT + D&A - CapEx - Delta_NWC)",
            "discount_rate": "WACC (Weighted Average Cost of Capital)",
            "target_valuation_level": "Enterprise Value (EV)",
            "equity_bridge": "Equity Value = Enterprise Value - Total Debt + Cash & Equivalents",
            "per_share_value": "Equity Value / Diluted Shares",
            "pros": "Estandar universal institucional. Independiente de la estructura de capital coyuntural.",
            "cons": "Requiere extraer con exactitud el gasto por intereses y el tipo impositivo efectivo o marginal."
        },
        {
            "alternative_id": "ALT_2_LEVERED_FCFE_COST_OF_EQUITY",
            "name": "DCF Apalancado para el Accionista (FCFE descontado con Cost of Equity para obtener Equity Value)",
            "flow_formula": "FCFE = CFO - CapEx + Net_Debt_Issued (Emision de deuda - Amortizacion de deuda)",
            "discount_rate": "Cost of Equity (Ke via CAPM)",
            "target_valuation_level": "Equity Value directo",
            "equity_bridge": "Ninguno (Equity Value ya es el valor de los fondos propios; PROHIBIDO restar Net Debt de nuevo)",
            "per_share_value": "Equity Value / Diluted Shares",
            "pros": "Mide directamente el efectivo disponible para distribucion al accionista (dividendos/recompras).",
            "cons": "Depende fuertemente de la politica de endeudamiento futuro y de la volatilidad del apalancamiento."
        }
    ]

    return FcfSemanticAuditReport(
        components=components,
        formal_classification=FcfSemanticTypeEnum.LEVERED_CASH_FLOW_PROXY,
        methodological_incompatibility=incompatibility,
        compatible_alternatives=alternatives,
    )
