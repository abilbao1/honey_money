from typing import Dict, Any, Optional, List
from src.engine.contracts.enums import (
    ValuationProfileEnum,
    ProfileSupportStatusEnum,
    ConfidenceEnum,
)
from src.engine.contracts.profile_selection import ProfileSelectionResult

def select_valuation_profile(
    sector_classification: Dict[str, Any],
    financial_metrics: Optional[Dict[str, Any]] = None,
) -> ProfileSelectionResult:
    """Selects the valuation profile deterministically based on SIC code and sector flags.
    
    The Context Agent cannot modify or override this selection.
    """
    sic = str(sector_classification.get("sic") or "").strip()
    is_bank = bool(sector_classification.get("is_bank", False))
    is_insurance = bool(sector_classification.get("is_insurance", False))
    is_biotech = bool(sector_classification.get("is_biotech", False))

    rev_ttm = None
    if financial_metrics:
        rev_ttm = financial_metrics.get("revenue") or financial_metrics.get("revenue_ttm")

    # 1. BANK
    if is_bank or (sic.isdigit() and 6000 <= int(sic) <= 6199):
        return ProfileSelectionResult(
            selected_profile=ValuationProfileEnum.BANK,
            support_status=ProfileSupportStatusEnum.UNSUPPORTED_PROFILE,
            source_fields=["sector_classification.is_bank", "sector_classification.sic"],
            rule_id="RULE_PROFILE_BANK",
            confidence=ConfidenceEnum.HIGH,
            review_required=True,
            rationale="Institución financiera o de crédito; requiere modelo Gordon Growth / P-TBV / Excess Returns.",
        )

    # 2. INSURANCE
    if is_insurance or (sic.isdigit() and 6300 <= int(sic) <= 6499):
        return ProfileSelectionResult(
            selected_profile=ValuationProfileEnum.INSURANCE,
            support_status=ProfileSupportStatusEnum.UNSUPPORTED_PROFILE,
            source_fields=["sector_classification.is_insurance", "sector_classification.sic"],
            rule_id="RULE_PROFILE_INSURANCE",
            confidence=ConfidenceEnum.HIGH,
            review_required=True,
            rationale="Aseguradora; requiere modelo P-TBV y análisis de Combined Ratio.",
        )

    # 3. REIT
    if sic == "6798":
        return ProfileSelectionResult(
            selected_profile=ValuationProfileEnum.REIT,
            support_status=ProfileSupportStatusEnum.UNSUPPORTED_PROFILE,
            source_fields=["sector_classification.sic"],
            rule_id="RULE_PROFILE_REIT",
            confidence=ConfidenceEnum.HIGH,
            review_required=True,
            rationale="Fondo inmobiliario cotizado; requiere modelo NAV / AFFO.",
        )

    # 4. PRE_REVENUE_BIOTECH
    if (is_biotech or sic in ("2834", "2836")) and rev_ttm is not None and float(rev_ttm) < 10_000_000:
        return ProfileSelectionResult(
            selected_profile=ValuationProfileEnum.PRE_REVENUE_BIOTECH,
            support_status=ProfileSupportStatusEnum.UNSUPPORTED_PROFILE,
            source_fields=["sector_classification.is_biotech", "sector_classification.sic", "revenue_ttm"],
            rule_id="RULE_PROFILE_PRE_REVENUE_BIOTECH",
            confidence=ConfidenceEnum.HIGH,
            review_required=True,
            rationale="Biotecnología pre-comercial con ingresos < $10M; requiere modelo de Net Cash y Runway.",
        )

    # 5. COMMODITY_PRODUCER
    if (sic.isdigit() and 1000 <= int(sic) <= 1499) or sic == "2911":
        return ProfileSelectionResult(
            selected_profile=ValuationProfileEnum.COMMODITY_PRODUCER,
            support_status=ProfileSupportStatusEnum.UNSUPPORTED_PROFILE,
            source_fields=["sector_classification.sic"],
            rule_id="RULE_PROFILE_COMMODITY_PRODUCER",
            confidence=ConfidenceEnum.HIGH,
            review_required=True,
            rationale="Productor de materias primas o minería; requiere EBITDA normalizado y curva de costes AISC.",
        )

    # 6. GENERAL_OPERATING_COMPANY (Default supported)
    return ProfileSelectionResult(
        selected_profile=ValuationProfileEnum.GENERAL_OPERATING_COMPANY,
        support_status=ProfileSupportStatusEnum.SUPPORTED,
        source_fields=["sector_classification.sic"],
        rule_id="RULE_PROFILE_GENERAL_OPERATING",
        confidence=ConfidenceEnum.HIGH,
        review_required=False,
        rationale="Empresa operativa general estándar; valorable mediante DCF formal, Reverse DCF y múltiplos.",
    )
