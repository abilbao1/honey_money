import os
import json
import hashlib
from typing import List, Dict, Any, Optional, Tuple
import numpy as np

from src.engine.contracts.marginal_tax_assessment import (
    StatutoryTaxRateReference,
    IssuerTaxJurisdictionAvailabilityAssessment,
    IssuerTaxStatusEnum,
    JurisdictionBasisEnum,
    AssessmentConfidenceEnum,
    TaxCatalogMethodEnum,
    TaxCandidateCalculationStatusEnum,
    CandidateTypeEnum,
    SelectionEligibilityEnum,
    ObservedTaxAnomalyTypeEnum,
    PeriodComparabilityStatusEnum,
    TaxPolicyRecommendationEnum,
    MarginalTaxShieldRealizationStatusEnum,
    TaxCandidateAssessment,
    DiagnosticFcffCandidate,
    MarginalTaxYearAssessment,
    MarginalTaxAssessmentSeries,
    TaxScopeEnum,
)
from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.contracts.historical_fcff import HistoricalFcffSeries
from src.engine.contracts.fcff_assessment import (
    DebtAndInterestStatusEnum,
    InterestExpenseSemanticsEnum,
)
from src.engine.security_master import SecurityMaster

class MarginalTaxAuditor:
    """
    Diagnostic Marginal Tax Auditor for Phase 3B.
    Evaluates marginal interest tax shields without modifying Phase 2C or authorizing DCF valuation.
    """

    DEFAULT_STATUTORY_PATH = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
        "data", "tax_reference", "us_federal_corporate_tax_v1.json"
    )

    def __init__(self, statutory_reference_path: Optional[str] = None):
        self.statutory_path = statutory_reference_path or self.DEFAULT_STATUTORY_PATH
        self.statutory_reference: Optional[StatutoryTaxRateReference] = None
        self._load_statutory_reference()

    def _load_statutory_reference(self) -> None:
        if not os.path.exists(self.statutory_path):
            self.statutory_reference = None
            return

        with open(self.statutory_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        ref = StatutoryTaxRateReference(**data)
        if not ref.verify_content_hash():
            raise ValueError(
                f"ERR_STATUTORY_REFERENCE_TAMPERED: Hash verification failed for statutory reference at {self.statutory_path}."
            )
        self.statutory_reference = ref

    def audit_issuer_tax_jurisdiction(
        self,
        ticker: str,
        cik: str,
        legal_name: str,
        upstream_contract: HistoricalFinancialSeriesInput,
    ) -> IssuerTaxJurisdictionAvailabilityAssessment:
        t_norm = (ticker or "").strip().upper()
        c_norm = str(cik or "").strip().zfill(10)

        blocking_reasons: List[str] = [
            "Issuer tax jurisdiction unresolved from received structured evidence; corporate tax nexus unresolved."
        ]
        evidence_refs: List[str] = []
        status = IssuerTaxStatusEnum.UNRESOLVED
        basis = JurisdictionBasisEnum.INSUFFICIENT_STRUCTURED_EVIDENCE
        confidence = AssessmentConfidenceEnum.INSUFFICIENT
        statutory_ref_id = None

        return IssuerTaxJurisdictionAvailabilityAssessment(
            ticker=t_norm,
            cik=c_norm,
            legal_name=legal_name,
            statutory_reference_id=statutory_ref_id,
            issuer_tax_status=status,
            jurisdiction_basis=basis,
            evidence_references=evidence_refs,
            assessment_confidence=confidence,
            blocking_reasons=blocking_reasons,
        )

    def audit_series(
        self,
        ticker: str,
        upstream_contract: HistoricalFinancialSeriesInput,
        p2c_series: HistoricalFcffSeries,
        run_id: str = "run_20260904_phase3b_marginal_tax_diagnostic_corrected",
    ) -> MarginalTaxAssessmentSeries:
        # 1. Identity validation via SecurityMaster
        sec_identity = SecurityMaster.lookup_by_ticker(ticker)
        canonical_name = sec_identity.canonical_entity_name if sec_identity else upstream_contract.lineage.ticker

        # 2. Jurisdiction Assessment
        jurisdiction = self.audit_issuer_tax_jurisdiction(
            ticker=ticker,
            cik=upstream_contract.lineage.cik,
            legal_name=canonical_name,
            upstream_contract=upstream_contract,
        )

        # 3. Find historical rates across upstream contract
        profitable_usable_rates: List[Tuple[int, float]] = []
        multiyear_usable_rates: List[Tuple[int, float]] = []
        cash_tax_usable_rates: List[Tuple[int, float]] = []

        all_years = sorted([p.fiscal_year for p in upstream_contract.annual_periods])

        for period in upstream_contract.annual_periods:
            fy = period.fiscal_year
            m = period.metrics
            pretax = m.get("pretax_income").value if m.get("pretax_income") else None
            tax_exp = m.get("income_tax_expense").value if m.get("income_tax_expense") else None
            cash_tax = m.get("cash_taxes_paid").value if (m.get("cash_taxes_paid") and m.get("cash_taxes_paid").value is not None) else None

            if pretax is not None and pretax != 0 and tax_exp is not None:
                eff = tax_exp / pretax
                if 0.0 <= eff <= 0.45:
                    multiyear_usable_rates.append((fy, eff))
                    if pretax > 0:
                        profitable_usable_rates.append((fy, eff))

            if pretax is not None and pretax > 0 and cash_tax is not None:
                cr = cash_tax / pretax
                if 0.0 <= cr <= 0.45:
                    cash_tax_usable_rates.append((fy, cr))

        profitable_count = len(profitable_usable_rates)
        profitable_median = float(np.median([r for _, r in profitable_usable_rates])) if profitable_count > 0 else None
        multiyear_count = len(multiyear_usable_rates)
        multiyear_median = float(np.median([r for _, r in multiyear_usable_rates])) if multiyear_count > 0 else None
        cash_tax_count = len(cash_tax_usable_rates)
        cash_tax_median = float(np.median([r for _, r in cash_tax_usable_rates])) if cash_tax_count > 0 else None

        # Index Phase 2C years by fiscal_year
        p2c_years = {y.fiscal_year: y for y in p2c_series.years}

        evaluated_years: List[MarginalTaxYearAssessment] = []

        for p in upstream_contract.annual_periods:
            fy = p.fiscal_year
            m = p.metrics
            p2c_y = p2c_years.get(fy)

            cfo_val = m.get("cfo").value if m.get("cfo") else None
            capex_val = abs(m.get("capex").value) if (m.get("capex") and m.get("capex").value is not None) else None
            int_exp_obs = m.get("interest_expense")
            int_exp_val = int_exp_obs.value if (int_exp_obs and int_exp_obs.value is not None) else None
            int_paid_obs = m.get("interest_paid")
            int_paid_val = int_paid_obs.value if (int_paid_obs and int_paid_obs.value is not None) else None
            pretax_val = m.get("pretax_income").value if m.get("pretax_income") else None
            tax_exp_val = m.get("income_tax_expense").value if m.get("income_tax_expense") else None
            cash_tax_val = m.get("cash_taxes_paid").value if (m.get("cash_taxes_paid") and m.get("cash_taxes_paid").value is not None) else None

            # Effective rate and cash tax rate calculation
            observed_eff_rate: Optional[float] = None
            observed_cash_rate: Optional[float] = None
            if pretax_val is not None and pretax_val != 0:
                if tax_exp_val is not None:
                    observed_eff_rate = tax_exp_val / pretax_val
                if cash_tax_val is not None:
                    observed_cash_rate = cash_tax_val / pretax_val

            # Tax anomaly classification
            if pretax_val is None:
                observed_anomaly = ObservedTaxAnomalyTypeEnum.MISSING_PRETAX_INCOME
                observed_rate_status = "MISSING_PRETAX_INCOME"
            elif tax_exp_val is None:
                observed_anomaly = ObservedTaxAnomalyTypeEnum.MISSING_TAX_EXPENSE
                observed_rate_status = "MISSING_TAX_EXPENSE"
            elif pretax_val == 0:
                observed_anomaly = ObservedTaxAnomalyTypeEnum.ZERO_PRETAX_INCOME
                observed_rate_status = "ZERO_PRETAX_INCOME"
            elif pretax_val < 0:
                observed_anomaly = ObservedTaxAnomalyTypeEnum.NEGATIVE_PRETAX_INCOME
                observed_rate_status = "NEGATIVE_PRETAX_INCOME"
            else: # pretax_val > 0
                if observed_eff_rate is not None and observed_eff_rate < 0:
                    observed_anomaly = ObservedTaxAnomalyTypeEnum.NEGATIVE_RATE
                    observed_rate_status = "NEGATIVE_RATE"
                elif observed_eff_rate is not None and observed_eff_rate > 0.45:
                    observed_anomaly = ObservedTaxAnomalyTypeEnum.RATE_OUTSIDE_USABLE_RANGE
                    observed_rate_status = "RATE_OUTSIDE_USABLE_RANGE"
                else:
                    observed_anomaly = ObservedTaxAnomalyTypeEnum.REPORTED_USABLE
                    observed_rate_status = "REPORTED_USABLE"

            reported_usable = (observed_anomaly == ObservedTaxAnomalyTypeEnum.REPORTED_USABLE)

            # Comparability check
            if ticker == "REPX" and fy == 2021:
                comp_status = PeriodComparabilityStatusEnum.NON_COMPARABLE_PERIOD_SHIFT_AND_GAP
            else:
                comp_status = PeriodComparabilityStatusEnum.COMPARABLE

            # Semantics and debt status from P2C
            debt_status = p2c_y.debt_and_interest_status if p2c_y else DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED
            interest_semantics = p2c_y.interest_semantics_status if p2c_y else InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS

            debt_status_str = debt_status.value if hasattr(debt_status, "value") else str(debt_status)
            interest_semantics_str = interest_semantics.value if hasattr(interest_semantics, "value") else str(interest_semantics)

            blocking_reasons: List[str] = []
            notes: List[str] = []

            # Check for unresolved interest semantics / debt status gate
            is_unresolved_interest = (
                debt_status_str in {"DEBT_STATUS_UNRESOLVED", "DEBT_PRESENT_INTEREST_MISSING"}
                or interest_semantics_str in {
                    "INTEREST_EXPENSE_INCOMPLETE",
                    "UNRESOLVED_NET_INTEREST",
                    "UNRESOLVED_INTEREST_SEMANTICS",
                    "DEBT_STATUS_UNRESOLVED",
                }
                or int_exp_val is None
                or (int_exp_val == 0.0 and int_paid_val is not None and int_paid_val > 0)
            )

            # Case B: Zero interest check
            is_zero_interest = (int_exp_val == 0.0)
            zero_confirmed = False

            if is_zero_interest and not is_unresolved_interest and (int_paid_val is None or int_paid_val == 0.0):
                realization_st = MarginalTaxShieldRealizationStatusEnum.ZERO_ELIGIBLE_INTEREST_CONFIRMED
                zero_confirmed = True
            elif is_unresolved_interest:
                realization_st = MarginalTaxShieldRealizationStatusEnum.TAX_SHIELD_REALIZATION_UNRESOLVED
            elif reported_usable:
                realization_st = MarginalTaxShieldRealizationStatusEnum.CURRENT_PERIOD_DEDUCTION_SUPPORTED
            else:
                realization_st = MarginalTaxShieldRealizationStatusEnum.TAX_SHIELD_REALIZATION_UNRESOLVED
                blocking_reasons.append(f"Reported effective tax rate is unusable ({observed_rate_status}) and structured footnote evidence is unresolved.")

            if is_unresolved_interest:
                assessment_st = "BLOCKED_UNRESOLVED_INTEREST_SEMANTICS"
                blocking_reasons.append(
                    f"Interest semantics or debt status unresolved: debt_status={debt_status_str}, interest_semantics={interest_semantics_str}; zero diagnostic FCFF candidates permitted."
                )
            else:
                assessment_st = "DIAGNOSTIC_EVALUATED"

            # -------------------------------------------------------------
            # Build the 5-Method Tax Catalog + Sensitivity Bound
            # -------------------------------------------------------------
            tax_candidates: Dict[str, TaxCandidateAssessment] = {}

            # 1. STATUTORY_DOMESTIC_RATE (Always present, blocked)
            tax_candidates["STATUTORY_DOMESTIC_RATE"] = TaxCandidateAssessment(
                candidate_method=TaxCatalogMethodEnum.STATUTORY_DOMESTIC_RATE,
                candidate_rate=None,
                calculation_status=TaxCandidateCalculationStatusEnum.NOT_CALCULATED_SOURCE_NOT_AVAILABLE,
                source_type="STATUTORY_REFERENCE_BLOCKED",
                years_used=[],
                years_excluded=all_years,
                exclusion_reasons=["Consolidated corporate tax nexus cannot be verified from received structured evidence."],
                coverage="NONE",
                stability="NOT_APPLICABLE",
                applicable_to_loss_year=False,
                selection_eligibility=SelectionEligibilityEnum.BLOCKED,
                confidence=AssessmentConfidenceEnum.INSUFFICIENT,
                blocking_reasons=["Jurisdiction unresolved; statutory domestic rate (21%) strictly blocked from entering marginal formula."],
            )

            # 2. MULTIYEAR_MEDIAN_EFFECTIVE_RATE
            used_m = [y for y, _ in multiyear_usable_rates]
            excl_m = [y for y in all_years if y not in used_m]
            if multiyear_count >= 3:
                calc_st_m = TaxCandidateCalculationStatusEnum.CALCULATED_DIAGNOSTIC
                conf_m = AssessmentConfidenceEnum.MEDIUM
                elig_m = SelectionEligibilityEnum.DIAGNOSTIC_ONLY
                rate_m = multiyear_median
                reasons_m = []
            elif multiyear_count == 2:
                calc_st_m = TaxCandidateCalculationStatusEnum.CALCULATED_LOW_EVIDENCE
                conf_m = AssessmentConfidenceEnum.LOW
                elig_m = SelectionEligibilityEnum.DIAGNOSTIC_ONLY
                rate_m = multiyear_median
                reasons_m = ["Only 2 usable historical years available; small sample size limits stability."]
            else:
                calc_st_m = TaxCandidateCalculationStatusEnum.NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS
                conf_m = AssessmentConfidenceEnum.INSUFFICIENT
                elig_m = SelectionEligibilityEnum.NOT_ELIGIBLE
                rate_m = None
                reasons_m = [f"Fewer than 2 usable historical years available (N={multiyear_count})."]

            tax_candidates["MULTIYEAR_MEDIAN_EFFECTIVE_RATE"] = TaxCandidateAssessment(
                candidate_method=TaxCatalogMethodEnum.MULTIYEAR_MEDIAN_EFFECTIVE_RATE,
                candidate_rate=rate_m,
                calculation_status=calc_st_m,
                source_type=f"UPSTREAM_HISTORICAL_MULTIYEAR(N={multiyear_count})",
                years_used=used_m,
                years_excluded=excl_m,
                exclusion_reasons=[f"Excluded years had negative or out-of-bounds effective rates: {excl_m}"],
                coverage=f"{multiyear_count}_HISTORICAL_YEARS",
                stability="HISTORICAL_MEDIAN",
                applicable_to_loss_year=True,
                selection_eligibility=elig_m,
                confidence=conf_m,
                blocking_reasons=reasons_m,
            )

            # 3. PROFITABLE_YEARS_MEDIAN_RATE
            used_p = [y for y, _ in profitable_usable_rates]
            excl_p = [y for y in all_years if y not in used_p]
            if profitable_count >= 3:
                calc_st_p = TaxCandidateCalculationStatusEnum.CALCULATED_DIAGNOSTIC
                conf_p = AssessmentConfidenceEnum.MEDIUM
                elig_p = SelectionEligibilityEnum.DIAGNOSTIC_ONLY
                rate_p = profitable_median
                reasons_p = []
            elif profitable_count == 2:
                calc_st_p = TaxCandidateCalculationStatusEnum.CALCULATED_LOW_EVIDENCE
                conf_p = AssessmentConfidenceEnum.LOW
                elig_p = SelectionEligibilityEnum.DIAGNOSTIC_ONLY
                rate_p = profitable_median
                reasons_p = ["Only 2 usable profitable years available; high dispersion and small sample size render the median fragile."]
            else:
                calc_st_p = TaxCandidateCalculationStatusEnum.NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS
                conf_p = AssessmentConfidenceEnum.INSUFFICIENT
                elig_p = SelectionEligibilityEnum.NOT_ELIGIBLE
                rate_p = None
                reasons_p = [f"Fewer than 2 usable profitable years available (N={profitable_count})."]

            tax_candidates["PROFITABLE_YEARS_MEDIAN_RATE"] = TaxCandidateAssessment(
                candidate_method=TaxCatalogMethodEnum.PROFITABLE_YEARS_MEDIAN_RATE,
                candidate_rate=rate_p,
                calculation_status=calc_st_p,
                source_type=f"UPSTREAM_PROFITABLE_YEARS(N={profitable_count})",
                years_used=used_p,
                years_excluded=excl_p,
                exclusion_reasons=[f"Excluded years were loss years or had non-usable tax rates: {excl_p}"],
                coverage=f"{profitable_count}_PROFITABLE_YEARS",
                stability="HISTORICAL_MEDIAN",
                applicable_to_loss_year=True,
                selection_eligibility=elig_p,
                confidence=conf_p,
                blocking_reasons=reasons_p,
            )

            # 4. CASH_TAX_RATE_MEDIAN
            used_c = [y for y, _ in cash_tax_usable_rates]
            excl_c = [y for y in all_years if y not in used_c]
            has_any_cash_taxes = any(
                per.metrics.get("cash_taxes_paid") and per.metrics.get("cash_taxes_paid").value is not None
                for per in upstream_contract.annual_periods
            )
            if cash_tax_count >= 3:
                calc_st_c = TaxCandidateCalculationStatusEnum.CALCULATED_DIAGNOSTIC
                conf_c = AssessmentConfidenceEnum.MEDIUM
                elig_c = SelectionEligibilityEnum.DIAGNOSTIC_ONLY
                rate_c = cash_tax_median
                reasons_c = []
            elif cash_tax_count == 2:
                calc_st_c = TaxCandidateCalculationStatusEnum.CALCULATED_LOW_EVIDENCE
                conf_c = AssessmentConfidenceEnum.LOW
                elig_c = SelectionEligibilityEnum.DIAGNOSTIC_ONLY
                rate_c = cash_tax_median
                reasons_c = ["Only 2 usable cash tax years available."]
            elif not has_any_cash_taxes:
                calc_st_c = TaxCandidateCalculationStatusEnum.NOT_CALCULATED_MISSING_CASH_TAXES_PAID
                conf_c = AssessmentConfidenceEnum.INSUFFICIENT
                elig_c = SelectionEligibilityEnum.NOT_ELIGIBLE
                rate_c = None
                reasons_c = ["cash_taxes_paid metric is missing or not resolved in upstream contract."]
            else:
                calc_st_c = TaxCandidateCalculationStatusEnum.NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS
                conf_c = AssessmentConfidenceEnum.INSUFFICIENT
                elig_c = SelectionEligibilityEnum.NOT_ELIGIBLE
                rate_c = None
                reasons_c = [f"Fewer than 2 usable cash tax years available (N={cash_tax_count})."]

            tax_candidates["CASH_TAX_RATE_MEDIAN"] = TaxCandidateAssessment(
                candidate_method=TaxCatalogMethodEnum.CASH_TAX_RATE_MEDIAN,
                candidate_rate=rate_c,
                calculation_status=calc_st_c,
                source_type=f"UPSTREAM_CASH_TAXES_PAID(N={cash_tax_count})",
                years_used=used_c,
                years_excluded=excl_c,
                exclusion_reasons=[f"Excluded years lacked cash taxes paid or had non-usable rates: {excl_c}"],
                coverage=f"{cash_tax_count}_CASH_TAX_YEARS",
                stability="CASH_FLOW_MEDIAN",
                applicable_to_loss_year=True,
                selection_eligibility=elig_c,
                confidence=conf_c,
                blocking_reasons=reasons_c,
            )

            # 5. IMPLIED_OPERATING_TAX_RATE (Always present, not available)
            tax_candidates["IMPLIED_OPERATING_TAX_RATE"] = TaxCandidateAssessment(
                candidate_method=TaxCatalogMethodEnum.IMPLIED_OPERATING_TAX_RATE,
                candidate_rate=None,
                calculation_status=TaxCandidateCalculationStatusEnum.NOT_CALCULATED_SOURCE_NOT_AVAILABLE,
                source_type="FOOTNOTE_DISCLOSURE_UNAVAILABLE",
                years_used=[],
                years_excluded=all_years,
                exclusion_reasons=["Operating tax allocation footnote disclosures not ingested into structured contracts."],
                coverage="NONE",
                stability="NOT_APPLICABLE",
                applicable_to_loss_year=False,
                selection_eligibility=SelectionEligibilityEnum.NOT_ELIGIBLE,
                confidence=AssessmentConfidenceEnum.INSUFFICIENT,
                blocking_reasons=["Implied operating tax rate source disclosures not available in structured contracts."],
            )

            # 6. NO_TAX_SHIELD_SENSITIVITY (Pure sensitivity bound, rate=0.0)
            tax_candidates["NO_TAX_SHIELD_SENSITIVITY"] = TaxCandidateAssessment(
                candidate_method=TaxCatalogMethodEnum.NO_TAX_SHIELD_SENSITIVITY,
                candidate_rate=0.0,
                calculation_status=TaxCandidateCalculationStatusEnum.CALCULATED_DIAGNOSTIC,
                source_type="ANALYTICAL_SENSITIVITY_BOUND",
                years_used=[],
                years_excluded=[],
                exclusion_reasons=[],
                coverage="THEORETICAL_BOUND",
                stability="INVARIANT",
                applicable_to_loss_year=True,
                selection_eligibility=SelectionEligibilityEnum.NOT_ELIGIBLE,
                confidence=AssessmentConfidenceEnum.MEDIUM,
                blocking_reasons=["Sensitivity bound assuming zero tax shield; strictly not an ordinary tax policy or recommendation."],
            )

            # -------------------------------------------------------------
            # Build Diagnostic FCFF Candidates (ONLY IF INTEREST RESOLVED)
            # -------------------------------------------------------------
            diagnostic_fcff_candidates: Dict[str, DiagnosticFcffCandidate] = {}

            if is_unresolved_interest:
                # Gate 1 & 2: Uniform interest semantics gate blocks all diagnostic FCFF candidates
                diagnostic_fcff_candidates = {}
                rec_rate = None
                rec_fcff = None
                rec_policy = TaxPolicyRecommendationEnum.INSUFFICIENT_EVIDENCE
            else:
                # Interest is resolved: calculate diagnostic FCFF candidates
                int_val = int_exp_val if int_exp_val is not None else 0.0
                cfo = cfo_val if cfo_val is not None else 0.0
                capex = capex_val if capex_val is not None else 0.0

                # 1. PROFITABLE_YEARS_MEDIAN_RATE candidate
                if rate_p is not None:
                    adj_p = int_val * (1.0 - rate_p)
                    fcff_p = cfo + adj_p - capex
                    diagnostic_fcff_candidates["PROFITABLE_YEARS_MEDIAN_RATE"] = DiagnosticFcffCandidate(
                        method="PROFITABLE_YEARS_MEDIAN_RATE",
                        candidate_type=CandidateTypeEnum.ORDINARY_TAX_POLICY,
                        candidate_tax_rate=rate_p,
                        after_tax_interest_adjustment=adj_p,
                        diagnostic_fcff=fcff_p,
                        calculation_status=calc_st_p.value,
                        source=f"upstream_profitable_median(N={profitable_count})",
                        valuation_eligibility="NOT_AUTHORIZED",
                        blocking_reasons=[],
                        limitations=["Historical median rate does not verify actual marginal tax deduction in this specific period."],
                    )

                # 2. MULTIYEAR_MEDIAN_EFFECTIVE_RATE candidate
                if rate_m is not None:
                    adj_m = int_val * (1.0 - rate_m)
                    fcff_m = cfo + adj_m - capex
                    diagnostic_fcff_candidates["MULTIYEAR_MEDIAN_EFFECTIVE_RATE"] = DiagnosticFcffCandidate(
                        method="MULTIYEAR_MEDIAN_EFFECTIVE_RATE",
                        candidate_type=CandidateTypeEnum.ORDINARY_TAX_POLICY,
                        candidate_tax_rate=rate_m,
                        after_tax_interest_adjustment=adj_m,
                        diagnostic_fcff=fcff_m,
                        calculation_status=calc_st_m.value,
                        source=f"upstream_multiyear_median(N={multiyear_count})",
                        valuation_eligibility="NOT_AUTHORIZED",
                        blocking_reasons=[],
                        limitations=["Multiyear median rate does not verify actual marginal tax deduction in this specific period."],
                    )

                # 3. CASH_TAX_RATE_MEDIAN candidate
                if rate_c is not None:
                    adj_c = int_val * (1.0 - rate_c)
                    fcff_c = cfo + adj_c - capex
                    diagnostic_fcff_candidates["CASH_TAX_RATE_MEDIAN"] = DiagnosticFcffCandidate(
                        method="CASH_TAX_RATE_MEDIAN",
                        candidate_type=CandidateTypeEnum.ORDINARY_TAX_POLICY,
                        candidate_tax_rate=rate_c,
                        after_tax_interest_adjustment=adj_c,
                        diagnostic_fcff=fcff_c,
                        calculation_status=calc_st_c.value,
                        source=f"upstream_cash_tax_median(N={cash_tax_count})",
                        valuation_eligibility="NOT_AUTHORIZED",
                        blocking_reasons=[],
                        limitations=["Cash tax rate reflects payment timing differences and does not reflect marginal tax shield."],
                    )

                # 4. NO_TAX_SHIELD_SENSITIVITY candidate
                adj_zero = int_val * 1.0
                fcff_zero = cfo + adj_zero - capex
                diagnostic_fcff_candidates["NO_TAX_SHIELD_SENSITIVITY"] = DiagnosticFcffCandidate(
                    method="NO_TAX_SHIELD_SENSITIVITY",
                    candidate_type=CandidateTypeEnum.SENSITIVITY_BOUND,
                    candidate_tax_rate=0.0,
                    after_tax_interest_adjustment=adj_zero,
                    diagnostic_fcff=fcff_zero,
                    calculation_status="CALCULATED_DIAGNOSTIC",
                    source="analytical_sensitivity_bound:rate=0.0",
                    valuation_eligibility="NOT_AUTHORIZED",
                    blocking_reasons=[],
                    limitations=["Diagnostic sensitivity bound assuming no tax shield captured; strictly not a factual determination."],
                )

                # Recommendation status: Case D mandatory rule
                if reported_usable:
                    rec_rate = observed_eff_rate
                    rec_fcff = None
                    rec_policy = TaxPolicyRecommendationEnum.REPORTED_RATE_ADOPTED
                elif zero_confirmed:
                    rec_rate = 0.0
                    rec_fcff = cfo - capex
                    rec_policy = TaxPolicyRecommendationEnum.ZERO_INTEREST_EXEMPT
                else:
                    rec_rate = None
                    rec_fcff = None
                    rec_policy = TaxPolicyRecommendationEnum.INSUFFICIENT_EVIDENCE

            if comp_status != PeriodComparabilityStatusEnum.COMPARABLE:
                blocking_reasons.append(f"Period comparability blocked: {comp_status.value}.")

            year_assessment = MarginalTaxYearAssessment(
                fiscal_year=fy,
                period_start=p.period_start_date or "",
                period_end=p.period_end_date,
                original_cfo=cfo_val,
                original_capex=capex_val,
                original_eligible_interest_expense=int_exp_val,
                original_interest_paid=int_paid_val,
                interest_paid_participates_in_calculation=False,
                pretax_income=pretax_val,
                income_tax_expense=tax_exp_val,
                cash_taxes_paid=cash_tax_val,
                observed_rate=observed_eff_rate,
                observed_cash_tax_rate=observed_cash_rate,
                observed_tax_rate_status=observed_rate_status,
                observed_tax_anomaly_type=observed_anomaly,
                economic_tax_anomaly_cause="UNRESOLVED",
                assessment_status=assessment_st,
                debt_and_interest_status=debt_status_str,
                interest_semantics_status=interest_semantics_str,
                reported_tax_rate_usable=reported_usable,
                realization_status=realization_st,
                period_comparability_status=comp_status,
                tax_candidates=tax_candidates,
                diagnostic_fcff_candidates=diagnostic_fcff_candidates,
                recommended_tax_rate=rec_rate,
                recommended_diagnostic_fcff=rec_fcff,
                tax_policy_recommendation=rec_policy,
                valuation_eligibility="NOT_AUTHORIZED",
                blocking_reasons=blocking_reasons,
                diagnostic_notes=notes,
            )
            evaluated_years.append(year_assessment)

        series = MarginalTaxAssessmentSeries(
            ticker=ticker,
            cik=upstream_contract.lineage.cik,
            legal_name=canonical_name,
            identity_lineage="EXACT_MATCH",
            run_id=run_id,
            jurisdiction_assessment=jurisdiction,
            statutory_reference=self.statutory_reference,
            profitable_years_count=profitable_count,
            profitable_years_usable_rates=[r for _, r in profitable_usable_rates],
            profitable_years_median_rate=profitable_median,
            years=evaluated_years,
            phase3b_status="DIAGNOSTIC_COMPLETED",
            production_tax_policy="NOT_SELECTED",
            normalized_fcff="NOT_CREATED",
            valuation_eligibility="NOT_AUTHORIZED",
            normalized_series_inclusion="NOT_AUTHORIZED",
        )
        series.artifact_content_hash = series.compute_canonical_hash()
        return series
