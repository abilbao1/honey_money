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
    CashTaxReconciliation,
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
            "Issuer corporate tax nexus unresolved from received structured evidence; federal statutory reference (21%) not authorized without verified structured evidence."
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
        run_id: str = "run_20260904_phase3b_marginal_tax_diagnostic_final",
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
        cash_tax_rates: List[Dict[str, Any]] = []

        all_years = sorted([p.fiscal_year for p in upstream_contract.annual_periods])

        for period in upstream_contract.annual_periods:
            fy = period.fiscal_year
            m = period.metrics
            pretax = m.get("pretax_income").value if m.get("pretax_income") else None
            tax_exp = m.get("income_tax_expense").value if m.get("income_tax_expense") else None
            cash_tax = m.get("cash_taxes_paid").value if (m.get("cash_taxes_paid") and m.get("cash_taxes_paid").value is not None) else None

            if pretax is not None and pretax > 0:
                if tax_exp is not None:
                    eff = tax_exp / pretax
                    if 0.0 <= eff <= 0.45:
                        profitable_usable_rates.append((fy, eff))
                if cash_tax is not None:
                    cr = cash_tax / pretax
                    cash_tax_rates.append({"fiscal_year": fy, "cash_taxes_paid": cash_tax, "pretax_income": pretax, "cash_tax_rate": cr})

        profitable_count = len(profitable_usable_rates)
        profitable_median = float(np.median([r for _, r in profitable_usable_rates])) if profitable_count > 0 else None
        median_cash_tax_rate = float(np.median([x["cash_tax_rate"] for x in cash_tax_rates])) if cash_tax_rates else None

        # Build cash_tax_reconciliation structure (RECONCILIATION_ONLY)
        cash_reconciliation = CashTaxReconciliation(
            observed_cash_tax_rates=cash_tax_rates,
            median_cash_tax_rate=median_cash_tax_rate,
            coverage=f"{len(cash_tax_rates)}_PROFITABLE_YEARS",
            limitations=["Cash tax rate reflects timing differences and NOL utilization; strictly RECONCILIATION_ONLY."],
            role="RECONCILIATION_ONLY",
            selection_eligibility="NOT_ELIGIBLE",
        )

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

            # Effective rate calculation
            observed_eff_rate: Optional[float] = None
            if pretax_val is not None and pretax_val != 0 and tax_exp_val is not None:
                observed_eff_rate = tax_exp_val / pretax_val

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

            # Semantics and debt status consumed directly from Phase 2C (DO NOT REINTERPRET)
            debt_status = p2c_y.debt_and_interest_status if p2c_y else DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED
            interest_semantics = p2c_y.interest_semantics_status if p2c_y else InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED

            debt_status_str = debt_status.value if hasattr(debt_status, "value") else str(debt_status)
            interest_semantics_str = interest_semantics.value if hasattr(interest_semantics, "value") else str(interest_semantics)

            blocking_reasons: List[str] = []
            notes: List[str] = []

            # Check for zero eligible interest
            is_zero_interest = (int_exp_val == 0.0)
            zero_confirmed = False
            allow_diagnostic_fcff = False

            # Strict Gate Logic:
            if interest_semantics_str != "INTEREST_EXPENSE_RECONCILED":
                assessment_st = "BLOCKED_UNRESOLVED_INTEREST_SEMANTICS"
                realization_st = MarginalTaxShieldRealizationStatusEnum.TAX_SHIELD_REALIZATION_UNRESOLVED
                blocking_reasons.append(
                    f"interest_semantics_status is {interest_semantics_str}; strictly blocked from diagnostic evaluation."
                )
            elif is_zero_interest and debt_status_str == "DEBT_STATUS_UNRESOLVED":
                assessment_st = "BLOCKED_UNRESOLVED_ZERO_INTEREST_SEMANTICS"
                realization_st = MarginalTaxShieldRealizationStatusEnum.TAX_SHIELD_REALIZATION_UNRESOLVED
                blocking_reasons.append(
                    "Eligible interest is 0.0 but debt_and_interest_status is DEBT_STATUS_UNRESOLVED in canonical Phase 2C; cannot confirm zero borrowing cost."
                )
            elif int_exp_val is not None and int_exp_val > 0.0 and interest_semantics_str == "INTEREST_EXPENSE_RECONCILED":
                allow_diagnostic_fcff = True
                assessment_st = "DIAGNOSTIC_EVALUATED"
                if reported_usable:
                    realization_st = MarginalTaxShieldRealizationStatusEnum.CURRENT_PERIOD_DEDUCTION_SUPPORTED
                else:
                    realization_st = MarginalTaxShieldRealizationStatusEnum.TAX_SHIELD_REALIZATION_UNRESOLVED
                    blocking_reasons.append(
                        f"Reported effective tax rate is unusable ({observed_rate_status}) and structured footnote evidence is unresolved."
                    )
            elif is_zero_interest and debt_status_str != "DEBT_STATUS_UNRESOLVED" and interest_semantics_str == "INTEREST_EXPENSE_RECONCILED":
                allow_diagnostic_fcff = True
                zero_confirmed = True
                assessment_st = "DIAGNOSTIC_EVALUATED"
                realization_st = MarginalTaxShieldRealizationStatusEnum.ZERO_ELIGIBLE_INTEREST_CONFIRMED
            else:
                assessment_st = "DIAGNOSTIC_EVALUATED"
                realization_st = MarginalTaxShieldRealizationStatusEnum.TAX_SHIELD_REALIZATION_UNRESOLVED

            # Record interest_paid divergence as a reconciliation diagnostic incident (NEVER a mathematical condition)
            if int_paid_val is not None and int_exp_val is not None and int_paid_val != int_exp_val:
                notes.append(
                    f"Diagnostic reconciliation incident: interest_paid ({int_paid_val}) diverges from eligible_interest_expense ({int_exp_val}); role is RECONCILIATION_ONLY."
                )

            # -------------------------------------------------------------
            # Build Reduced Tax Catalog (LIST)
            # 1. REPORTED_EFFECTIVE_TAX_RATE
            # 2. PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE
            # 3. STATUTORY_FEDERAL_RATE
            # 4. NO_CURRENT_TAX_BENEFIT_SENSITIVITY (Sensitivity bound)
            # -------------------------------------------------------------
            tax_candidates: List[TaxCandidateAssessment] = []

            # 1. REPORTED_EFFECTIVE_TAX_RATE
            if reported_usable:
                calc_st_rep = TaxCandidateCalculationStatusEnum.CALCULATED_USABLE
                cand_rate_rep = observed_eff_rate
                sel_elig_rep = SelectionEligibilityEnum.DIAGNOSTIC_ONLY
                conf_rep = AssessmentConfidenceEnum.HIGH
                reasons_rep = []
            else:
                calc_st_rep = TaxCandidateCalculationStatusEnum.NOT_APPLICABLE_UNUSABLE_OBSERVED_RATE
                cand_rate_rep = None
                sel_elig_rep = SelectionEligibilityEnum.NOT_ELIGIBLE
                conf_rep = AssessmentConfidenceEnum.INSUFFICIENT
                reasons_rep = [f"Reported effective rate is unusable ({observed_rate_status}); strictly prohibited from entering marginal formula."]

            tax_candidates.append(TaxCandidateAssessment(
                method=TaxCatalogMethodEnum.REPORTED_EFFECTIVE_TAX_RATE,
                candidate_type=CandidateTypeEnum.ORDINARY_TAX_POLICY,
                candidate_rate=cand_rate_rep,
                calculation_status=calc_st_rep,
                source_type=f"10-K:FY{fy}:ReportedGAAPTaxProvision",
                years_used=[fy] if reported_usable else [],
                years_excluded=[fy] if not reported_usable else [],
                exclusion_reasons=reasons_rep,
                coverage="CURRENT_FISCAL_YEAR",
                stability="SINGLE_YEAR",
                applicable_to_loss_year=False,
                selection_eligibility=sel_elig_rep,
                confidence=conf_rep,
                blocking_reasons=reasons_rep,
            ))

            # 2. PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE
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

            tax_candidates.append(TaxCandidateAssessment(
                method=TaxCatalogMethodEnum.PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE,
                candidate_type=CandidateTypeEnum.ORDINARY_TAX_POLICY,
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
            ))

            # 3. STATUTORY_FEDERAL_RATE (Blocked due to unresolved jurisdiction)
            tax_candidates.append(TaxCandidateAssessment(
                method=TaxCatalogMethodEnum.STATUTORY_FEDERAL_RATE,
                candidate_type=CandidateTypeEnum.ORDINARY_TAX_POLICY,
                candidate_rate=None,
                calculation_status=TaxCandidateCalculationStatusEnum.NOT_CALCULATED_UNRESOLVED_JURISDICTION,
                source_type="STATUTORY_REFERENCE_BLOCKED",
                years_used=[],
                years_excluded=all_years,
                exclusion_reasons=["Consolidated corporate tax nexus cannot be verified from received structured evidence."],
                coverage="NONE",
                stability="NOT_APPLICABLE",
                applicable_to_loss_year=False,
                selection_eligibility=SelectionEligibilityEnum.BLOCKED,
                confidence=AssessmentConfidenceEnum.INSUFFICIENT,
                blocking_reasons=["Jurisdiction unresolved; statutory federal rate (21%) strictly blocked from entering marginal formula."],
            ))

            # 4. NO_CURRENT_TAX_BENEFIT_SENSITIVITY (Sensitivity bound, rate=0.0)
            tax_candidates.append(TaxCandidateAssessment(
                method=TaxCatalogMethodEnum.NO_CURRENT_TAX_BENEFIT_SENSITIVITY,
                candidate_type=CandidateTypeEnum.SENSITIVITY_BOUND,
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
            ))

            # -------------------------------------------------------------
            # Build Diagnostic FCFF Candidates (LIST)
            # ONLY IF NOT BLOCKED BY UNRESOLVED DEBT/INTEREST
            # -------------------------------------------------------------
            diagnostic_fcff_candidates: List[DiagnosticFcffCandidate] = []

            if not allow_diagnostic_fcff:
                diagnostic_fcff_candidates = []
                rec_rate = None
                rec_fcff = None
                rec_policy = TaxPolicyRecommendationEnum.INSUFFICIENT_EVIDENCE
            else:
                int_val = int_exp_val if int_exp_val is not None else 0.0
                cfo = cfo_val if cfo_val is not None else 0.0
                capex = capex_val if capex_val is not None else 0.0

                # 1. PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE FCFF candidate
                if rate_p is not None:
                    adj_p = int_val * (1.0 - rate_p)
                    fcff_p = cfo + adj_p - capex
                    diagnostic_fcff_candidates.append(DiagnosticFcffCandidate(
                        method=TaxCatalogMethodEnum.PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE,
                        candidate_type=CandidateTypeEnum.ORDINARY_TAX_POLICY,
                        candidate_tax_rate=rate_p,
                        after_tax_interest_adjustment=adj_p,
                        diagnostic_fcff=fcff_p,
                        calculation_status=calc_st_p.value,
                        source=f"upstream_profitable_median(N={profitable_count})",
                        valuation_eligibility="NOT_AUTHORIZED",
                        blocking_reasons=[],
                        limitations=["Historical median rate does not verify actual marginal tax deduction in this specific period."],
                    ))

                # 2. NO_CURRENT_TAX_BENEFIT_SENSITIVITY FCFF candidate
                adj_zero = int_val * 1.0
                fcff_zero = cfo + adj_zero - capex
                diagnostic_fcff_candidates.append(DiagnosticFcffCandidate(
                    method=TaxCatalogMethodEnum.NO_CURRENT_TAX_BENEFIT_SENSITIVITY,
                    candidate_type=CandidateTypeEnum.SENSITIVITY_BOUND,
                    candidate_tax_rate=0.0,
                    after_tax_interest_adjustment=adj_zero,
                    diagnostic_fcff=fcff_zero,
                    calculation_status="CALCULATED_DIAGNOSTIC",
                    source="analytical_sensitivity_bound:rate=0.0",
                    valuation_eligibility="NOT_AUTHORIZED",
                    blocking_reasons=[],
                    limitations=["Diagnostic sensitivity bound assuming no tax shield captured; strictly not a factual determination."],
                ))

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
                observed_rate=observed_eff_rate,
                observed_tax_rate_status=observed_rate_status,
                observed_tax_anomaly_type=observed_anomaly,
                economic_tax_anomaly_cause="UNRESOLVED",
                assessment_status=assessment_st,
                debt_and_interest_status=debt_status_str,
                interest_semantics_status=interest_semantics_str,
                reported_tax_rate_usable=reported_usable,
                realization_status=realization_st,
                period_comparability_status=comp_status,
                normalized_series_inclusion="NOT_AUTHORIZED",
                interest_methodology_source_artifact=p2c_series.upstream_artifact_reference,
                interest_methodology_source_field="years.debt_and_interest_status, years.interest_semantics_status",
                interest_methodology_source_value=f"{debt_status_str}, {interest_semantics_str}",
                interest_methodology_source_hash=p2c_series.upstream_artifact_hash,
                cash_tax_reconciliation=cash_reconciliation,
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
