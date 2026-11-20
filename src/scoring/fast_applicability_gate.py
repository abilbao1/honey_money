# -*- coding: utf-8 -*-
"""FastApplicabilityGate: Profile and Business Stage Applicability Gate for FAST 2.1.

Migrates ProfileSelector into a versioned, canonical pre-scoring applicability gate.
Operates between Stage 1 selection and Stage 2 FAST Standard scoring.

Authorized Scope:
FAST Standard is strictly a quantitative model for operating non-financial companies
with commercial revenues and standardized operating financial statements.

Allowed Verdict Statuses:
- ELIGIBLE_FAST_STANDARD: Non-financial operating company eligible for FAST 2.1 standard scoring.
- OUT_OF_SCOPE_COMMERCIAL_BANK: Commercial bank / depository institution (requires specialized bank equity model).
- OUT_OF_SCOPE_INSURER: Insurance carrier (requires specialized underwriting model).
- OUT_OF_SCOPE_REIT: Real Estate Investment Trust (requires NAV / FFO / AFFO model).
- OUT_OF_SCOPE_PRE_REVENUE_BIOTECH: Pre-revenue clinical development biotech without commercial product sales.
- BLOCKED_UNSUPPORTED_PROFILE: Non-operating vehicle, SPAC, or blank-check entity.
- PROFILE_UNRESOLVED: Insufficient disclosure to resolve industry applicability safely.
"""

from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field


from src.scoring.policy import load_policy


@dataclass
class ApplicabilityGateResult:
    is_eligible: bool
    result_status: str  # One of the allowed verdict statuses
    blocking_reason: Optional[str] = None
    resolved_profile: str = "GENERAL_OPERATING"
    business_stage: Optional[str] = None  # COMMERCIAL_STAGE_BIOPHARMA, PRE_REVENUE_CLINICAL_BIOTECH, etc.
    warnings: List[str] = field(default_factory=list)
    evidence_trail: Dict[str, Any] = field(default_factory=dict)


class FastApplicabilityGate:
    """Canonical pre-scoring applicability gate for FAST Standard."""

    GATE_VERSION = "2.1.0"

    @classmethod
    def evaluate(
        cls,
        candidate_data: Dict[str, Any],
        sec_facts: Optional[Dict[str, Any]] = None,
        financial_metrics: Optional[Dict[str, Any]] = None,
        data_cutoff: Optional[str] = None,
    ) -> ApplicabilityGateResult:
        """Evaluates candidate data for profile and business stage eligibility under FAST Standard."""
        warnings: List[str] = []
        evidence: Dict[str, Any] = {}

        ticker = str(candidate_data.get("ticker", "")).strip().upper()
        raw_sic = str(candidate_data.get("sic", "")).strip()
        naics = str(candidate_data.get("naics", "")).strip()
        company_name = str(candidate_data.get("company_name", candidate_data.get("legal_entity_name", ""))).upper()

        # Parse numeric SIC if available
        sic_num = int(raw_sic) if raw_sic.isdigit() else None
        rules = load_policy().applicability

        def _in_ranges(ranges):
            return sic_num is not None and any(lo <= sic_num <= hi for lo, hi in ranges)
        evidence["sic"] = raw_sic
        evidence["ticker"] = ticker

        # -------------------------------------------------------------
        # 1. REIT Check (SIC 6798)
        # -------------------------------------------------------------
        is_reit = (
            raw_sic in rules["reit_sic"]
            or candidate_data.get("is_reit") is True
            or "REIT" in company_name.split()
            or "REAL ESTATE INVESTMENT TRUST" in company_name
        )
        if is_reit:
            evidence["reit_trigger"] = "SIC 6798 or REIT declaration"
            return ApplicabilityGateResult(
                is_eligible=False,
                result_status="OUT_OF_SCOPE_REIT",
                blocking_reason="SIC 6798 (REITs) requires NAV / AFFO valuation; unsupported by FAST operating model",
                resolved_profile="REIT",
                warnings=warnings,
                evidence_trail=evidence,
            )

        # -------------------------------------------------------------
        # 2. Commercial Bank Check
        # -------------------------------------------------------------
        has_bank_sic = sic_num is not None and (
            _in_ranges(rules["bank_sic_ranges"]) or (sic_num == rules["bank_holding_sic"] and (candidate_data.get("has_deposits") or "BANK" in company_name))
        )
        has_bank_naics = naics.startswith("5221")
        has_deposit_taxonomy = bool(
            candidate_data.get("has_deposits")
            or candidate_data.get("is_bank")
            or (sec_facts and ("Deposits" in sec_facts or "InterestBearingDeposits" in sec_facts))
        )
        has_bank_name_evidence = any(
            k in company_name for k in rules["bank_name_keywords"]
        )

        is_business_or_tech_services_sic = _in_ranges([rules["tech_services_sic_range"]])
        if is_business_or_tech_services_sic and not has_bank_naics and not (has_deposit_taxonomy and has_bank_name_evidence):
            evidence["fintech_services_sic_guard"] = f"Non-depository business/technology services (SIC {raw_sic})"
            is_bank = False
        else:
            is_bank = has_bank_sic or has_bank_naics or (has_deposit_taxonomy and has_bank_name_evidence)

        if is_bank:
            evidence["bank_evidence"] = {
                "has_bank_sic": has_bank_sic,
                "has_bank_naics": has_bank_naics,
                "has_deposit_taxonomy": has_deposit_taxonomy,
                "has_bank_name": has_bank_name_evidence,
            }
            return ApplicabilityGateResult(
                is_eligible=False,
                result_status="OUT_OF_SCOPE_COMMERCIAL_BANK",
                blocking_reason="Commercial bank / depository or credit-lending financial institution (SIC 6000-6199) requires specialized financial equity / credit-loss valuation (P-TBV); unsupported by FAST operating model",
                resolved_profile="COMMERCIAL_BANK",
                warnings=warnings,
                evidence_trail=evidence,
            )

        # -------------------------------------------------------------
        # 3. Insurance Carrier Check
        # -------------------------------------------------------------
        has_insurance_sic = _in_ranges(rules["insurance_sic_ranges"])
        has_insurance_taxonomy = bool(
            candidate_data.get("is_insurance")
            or candidate_data.get("has_underwriting_claims")
            or (sec_facts and ("IncurredClaims" in sec_facts or "PolicyholderLiabilities" in sec_facts))
        )
        has_insurance_name = any(k in company_name for k in rules["insurance_name_keywords"])

        is_insurance = has_insurance_sic or (has_insurance_taxonomy and has_insurance_name)

        if is_insurance:
            evidence["insurance_evidence"] = {
                "has_insurance_sic": has_insurance_sic,
                "has_insurance_taxonomy": has_insurance_taxonomy,
            }
            return ApplicabilityGateResult(
                is_eligible=False,
                result_status="OUT_OF_SCOPE_INSURER",
                blocking_reason="Insurance carrier requires underwriting profitability (Combined Ratio, float); unsupported by FAST operating model",
                resolved_profile="INSURER",
                warnings=warnings,
                evidence_trail=evidence,
            )

        # -------------------------------------------------------------
        # 3b. Mining and Commodity Producers (SIC 1000-1499, 2911)
        # -------------------------------------------------------------
        is_commodity_producer = _in_ranges(rules["commodity_sic_ranges"]) or raw_sic in rules["commodity_sic"]
        if is_commodity_producer:
            evidence["commodity_producer_trigger"] = f"SIC {raw_sic} (Mining / Commodity Producer)"
            return ApplicabilityGateResult(
                is_eligible=False,
                result_status="BLOCKED_UNSUPPORTED_PROFILE",
                blocking_reason="Mining / commodity producer (SIC 1000-1499, 2911) requires normalized EBITDA and AISC cost-curve valuation; unsupported by FAST operating model",
                resolved_profile="COMMODITY_PRODUCER",
                warnings=warnings,
                evidence_trail=evidence,
            )

        # -------------------------------------------------------------
        # 4. Biotech / Biopharma Stage Evaluation
        # -------------------------------------------------------------
        is_biotech_or_pharma = (
            raw_sic in rules["biotech_sic"]
            or candidate_data.get("is_biotech") is True
            or candidate_data.get("is_pharma") is True
        )

        if is_biotech_or_pharma:
            # Gather multi-factor stage evidence (prefer revenue_ttm when valid; fallback to revenue_latest_annual)
            def _clean_num(val: Any) -> Optional[float]:
                if val is None or isinstance(val, bool):
                    return None
                try:
                    f = float(val)
                    return f if f == f else None  # guard against NaN
                except (ValueError, TypeError):
                    return None

            rev_ttm_status = str(candidate_data.get("revenue_ttm_status") or "").strip()
            rev_ann_status = str(candidate_data.get("revenue_latest_annual_status") or "").strip()
            revenue = _clean_num(candidate_data.get("revenue_ttm"))
            revenue_basis = "revenue_ttm"
            if revenue is None and rev_ann_status not in ("MISSING_IN_FILING", "NO_ELIGIBLE_FILINGS", "INSUFFICIENT_DATA"):
                revenue = _clean_num(candidate_data.get("revenue_latest_annual"))
                if revenue is not None:
                    revenue_basis = "revenue_latest_annual"
            if revenue is None and financial_metrics:
                revenue = (
                    _clean_num(financial_metrics.get("revenue_ttm"))
                    or _clean_num(financial_metrics.get("revenue_latest_annual"))
                    or _clean_num(financial_metrics.get("revenue"))
                )
                if revenue is not None:
                    revenue_basis = "financial_metrics_fallback"

            rev_num = revenue if revenue is not None else 0.0
            evidence["revenue_basis"] = revenue_basis
            if rev_ttm_status:
                evidence["revenue_ttm_status"] = rev_ttm_status
            if rev_ann_status:
                evidence["revenue_latest_annual_status"] = rev_ann_status

            # Commercial product sales vs milestone/collaboration
            product_sales = candidate_data.get("product_sales_revenue")
            collaboration_rev = candidate_data.get("collaboration_revenue") or candidate_data.get("licensing_revenue")
            has_approved_commercial_products = bool(
                candidate_data.get("has_approved_products")
                or candidate_data.get("commercial_stage") is True
            )
            is_clinical_only = bool(
                candidate_data.get("is_clinical_stage") is True
                or candidate_data.get("pre_revenue") is True
            )

            # Determine Stage Classification
            commercial_min = rules["biotech_commercial_min_revenue_usd"]
            clinical_max = rules["biotech_clinical_max_revenue_usd"]
            if has_approved_commercial_products or rev_num >= commercial_min:
                # Clear commercial scale (e.g. PFE, LLY, JNJ, INCY, VRTX)
                stage = "COMMERCIAL_STAGE_BIOPHARMA"
                evidence["biotech_stage"] = stage
                evidence["revenue"] = rev_num
                # Eligible for FAST standard!
                return ApplicabilityGateResult(
                    is_eligible=True,
                    result_status="ELIGIBLE_FAST_STANDARD",
                    blocking_reason=None,
                    resolved_profile="COMMERCIAL_STAGE_BIOPHARMA",
                    business_stage=stage,
                    warnings=warnings,
                    evidence_trail=evidence,
                )
            elif is_clinical_only or (product_sales == 0.0 and rev_num < clinical_max):
                # Clinical stage without commercial product sales
                stage = "PRE_REVENUE_CLINICAL_BIOTECH"
                evidence["biotech_stage"] = stage
                evidence["product_sales"] = product_sales
                evidence["collaboration_revenue"] = collaboration_rev
                return ApplicabilityGateResult(
                    is_eligible=False,
                    result_status="OUT_OF_SCOPE_PRE_REVENUE_BIOTECH",
                    blocking_reason="Pre-revenue clinical biotech without commercial product sales; pipeline R&D valuation requires specialized clinical risk model; unsupported by FAST operating model",
                    resolved_profile="PRE_REVENUE_CLINICAL_BIOTECH",
                    business_stage=stage,
                    warnings=warnings,
                    evidence_trail=evidence,
                )
            elif rev_num >= clinical_max and rev_num < commercial_min:
                stage = "EARLY_COMMERCIAL_TRANSITION"
                evidence["biotech_stage"] = stage
                warnings.append("BIOTECH_STAGE_WARNING: Early commercial transition biopharma with revenue scaling under $100M.")
                # Permitted with warning
                return ApplicabilityGateResult(
                    is_eligible=True,
                    result_status="ELIGIBLE_FAST_STANDARD",
                    blocking_reason=None,
                    resolved_profile="EARLY_COMMERCIAL_TRANSITION",
                    business_stage=stage,
                    warnings=warnings,
                    evidence_trail=evidence,
                )
            else:
                # Lack of disclosure to classify stage cleanly
                stage = "UNRESOLVED_BIOTECH_STAGE"
                evidence["biotech_stage"] = stage
                return ApplicabilityGateResult(
                    is_eligible=False,
                    result_status="PROFILE_UNRESOLVED",
                    blocking_reason="Unresolved biotech stage: insufficient disclosure to differentiate commercial sales from clinical collaboration",
                    resolved_profile="UNRESOLVED_BIOTECH_STAGE",
                    business_stage=stage,
                    warnings=warnings,
                    evidence_trail=evidence,
                )

        # -------------------------------------------------------------
        # 5. Non-Operating Vehicles (SPACs, Shell Companies)
        # -------------------------------------------------------------
        if raw_sic in rules["spac_sic"] or any(k in company_name for k in rules["spac_name_keywords"]):
            evidence["spac_trigger"] = "SIC 6770 or blank check identification"
            return ApplicabilityGateResult(
                is_eligible=False,
                result_status="BLOCKED_UNSUPPORTED_PROFILE",
                blocking_reason="Non-operating vehicle (SPAC / Blank Check Company); unsupported by FAST operating model",
                resolved_profile="NON_OPERATING_VEHICLE",
                warnings=warnings,
                evidence_trail=evidence,
            )

        # -------------------------------------------------------------
        # 6. Default: Eligible General Operating Company
        # -------------------------------------------------------------
        evidence["operating_model"] = "GENERAL_OPERATING_COMPANY"
        return ApplicabilityGateResult(
            is_eligible=True,
            result_status="ELIGIBLE_FAST_STANDARD",
            blocking_reason=None,
            resolved_profile="GENERAL_OPERATING",
            warnings=warnings,
            evidence_trail=evidence,
        )
