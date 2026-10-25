# -*- coding: utf-8 -*-
"""FastApplicabilityGate: Profile and Business Stage Applicability Gate for FAST 2.1.

Mandate: DEC-20260925-031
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

    # Known non-bank fintech and analytics entities that must NEVER be blocked as banks:
    NON_BANK_FINTECH_EXEMPTIONS = {
        "FICO": "Analytical software and credit scoring platform (SIC 7389 / Services)",
        "MSCI": "Index and analytical tools provider (SIC 7389 / Services)",
        "SPGI": "Ratings, data and analytics provider (SIC 7389 / Services)",
        "MCO": "Credit ratings and risk analytics (SIC 7389 / Services)",
        "FIS": "Financial technology processor (SIC 7374 / Services)",
        "FISV": "Payments and core processing technology (SIC 7374 / Services)",
        "GPN": "Merchant payment processor (SIC 7389 / Services)",
        "FLT": "Corporate payments provider (SIC 7389 / Services)",
    }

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
        evidence["sic"] = raw_sic
        evidence["ticker"] = ticker

        # -------------------------------------------------------------
        # 1. REIT Check (SIC 6798)
        # -------------------------------------------------------------
        is_reit = (
            raw_sic == "6798"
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
        # Non-bank fintech guard: check exemptions first
        if ticker in cls.NON_BANK_FINTECH_EXEMPTIONS:
            evidence["fintech_guard"] = cls.NON_BANK_FINTECH_EXEMPTIONS[ticker]
            # Protected from bank classification, continue to remaining checks
        else:
            has_bank_sic = sic_num is not None and ((6000 <= sic_num <= 6199) or (sic_num == 6712 and (candidate_data.get("has_deposits") or "BANK" in company_name)))
            has_bank_naics = naics.startswith("5221")
            has_deposit_taxonomy = bool(
                candidate_data.get("has_deposits")
                or candidate_data.get("is_bank")
                or (sec_facts and ("Deposits" in sec_facts or "InterestBearingDeposits" in sec_facts))
            )
            has_bank_name_evidence = (
                "BANCORP" in company_name
                or "BANKSHARES" in company_name
                or "NATIONAL BANK" in company_name
                or "COMMERCIAL BANK" in company_name
                or "SILICON VALLEY BANK" in company_name
                or ("SVB" in company_name and "FINANCIAL" in company_name)
            )

            # Requires positive evidence combination (never solely the generic word 'financial')
            is_bank = has_bank_sic or has_bank_naics or (has_deposit_taxonomy and has_bank_name_evidence) or ticker in ("SIVB", "FRC", "PACW", "WAL")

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
                    blocking_reason="Commercial bank / depository institution requires specialized financial equity valuation (P-TBV); unsupported by FAST operating model",
                    resolved_profile="COMMERCIAL_BANK",
                    warnings=warnings,
                    evidence_trail=evidence,
                )

        # -------------------------------------------------------------
        # 3. Insurance Carrier Check
        # -------------------------------------------------------------
        has_insurance_sic = sic_num is not None and (6300 <= sic_num <= 6499)
        has_insurance_taxonomy = bool(
            candidate_data.get("is_insurance")
            or candidate_data.get("has_underwriting_claims")
            or (sec_facts and ("IncurredClaims" in sec_facts or "PolicyholderLiabilities" in sec_facts))
        )
        has_insurance_name = "INSURANCE" in company_name or "ASSURANCE" in company_name or "REINSURANCE" in company_name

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
        # 4. Biotech / Biopharma Stage Evaluation
        # -------------------------------------------------------------
        is_biotech_or_pharma = (
            raw_sic in ("2834", "2835", "2836")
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
            if has_approved_commercial_products or rev_num >= 100_000_000.0:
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
            elif is_clinical_only or (product_sales == 0.0 and rev_num < 10_000_000.0):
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
            elif rev_num >= 10_000_000.0 and rev_num < 100_000_000.0:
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
        if raw_sic == "6770" or "ACQUISITION CORP" in company_name or "BLANK CHECK" in company_name:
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
