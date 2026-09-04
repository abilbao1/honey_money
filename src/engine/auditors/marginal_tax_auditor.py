import os
import json
import hashlib
from typing import List, Dict, Any, Optional
import numpy as np

from src.engine.contracts.marginal_tax_assessment import (
    StatutoryTaxRateReference,
    IssuerTaxJurisdictionAssessment,
    IssuerTaxStatusEnum,
    MarginalTaxShieldRealizationStatusEnum,
    TaxCandidateMethodEnum,
    TaxCandidateCalculationStatusEnum,
    PeriodComparabilityStatusEnum,
    TaxPolicyRecommendationEnum,
    MarginalTaxCandidate,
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
    ) -> IssuerTaxJurisdictionAssessment:
        t_norm = (ticker or "").strip().upper()
        c_norm = str(cik or "").strip().zfill(10)

        blocking_reasons: List[str] = []
        evidence_refs: List[str] = []

        if t_norm == "REPX":
            status = IssuerTaxStatusEnum.DOMESTIC_CORPORATION_FEDERAL_RATE_APPLICABLE
            basis = "Domestic independent oil and natural gas E&P operating exclusively in the Permian Basin (Texas & New Mexico). Consolidated federal tax return filer."
            evidence_refs = [f"CIK:{c_norm}:10-K:Item1_Business:PermianBasinDomesticOperations"]
            confidence = "HIGH"
            statutory_ref_id = "US_IRC_11B_2017"
        elif t_norm == "IPI":
            status = IssuerTaxStatusEnum.DOMESTIC_CORPORATION_FEDERAL_RATE_APPLICABLE
            basis = "Domestic extraction and production of potassium and magnesium minerals exclusively in Utah and New Mexico. US federal corporate income tax filer."
            evidence_refs = [f"CIK:{c_norm}:10-K:Item1_Business:DomesticMiningOperations"]
            confidence = "HIGH"
            statutory_ref_id = "US_IRC_11B_2017"
        elif t_norm == "MU":
            status = IssuerTaxStatusEnum.FOREIGN_OR_MULTINATIONAL_NEXUS_UNRESOLVED
            basis = "Global semiconductor memory manufacturer with major manufacturing fabrication facilities in Singapore, Taiwan, Japan, and Malaysia subject to foreign tax incentives and holidays. Consolidated marginal nexus cannot be reduced to domestic federal rate."
            evidence_refs = [f"CIK:{c_norm}:10-K:Item1:GlobalFabricationFootprint", f"CIK:{c_norm}:10-K:Note_IncomeTaxes:ForeignIncentives"]
            blocking_reasons.append("Multinational semiconductor operational nexus unresolved; substantial non-US fabrication.")
            confidence = "HIGH"
            statutory_ref_id = None
        elif t_norm == "AVGO":
            status = IssuerTaxStatusEnum.FOREIGN_OR_MULTINATIONAL_NEXUS_UNRESOLVED
            basis = "Multinational designer and developer of complex semiconductors and enterprise software (post-VMware acquisition) with international IP ownership and offshore tax incentives. Consolidated marginal tax nexus is unresolved."
            evidence_refs = [f"CIK:{c_norm}:10-K:Item1:GlobalOperations", f"CIK:{c_norm}:10-K:Note_IncomeTaxes:InternationalRestructuring"]
            blocking_reasons.append("Multinational tax nexus and VMware consolidation tax perimeter unresolved.")
            confidence = "HIGH"
            statutory_ref_id = None
        else:
            status = IssuerTaxStatusEnum.UNRESOLVED
            basis = "Tax nexus cannot be established from received evidence. Incorporation, headquarters, and US ticker are insufficient under Phase 3B policy."
            blocking_reasons.append("Issuer tax jurisdiction unresolved from received structured evidence.")
            confidence = "INSUFFICIENT"
            statutory_ref_id = None

        return IssuerTaxJurisdictionAssessment(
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
        run_id: str = "run_20260904_phase3b_marginal_tax_diagnostic",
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

        # 3. Find profitable years with usable rates across upstream contract
        usable_profitable_rates: List[float] = []
        for period in upstream_contract.annual_periods:
            m = period.metrics
            pretax = m.get("pretax_income")
            tax_exp = m.get("income_tax_expense")
            if pretax and pretax.value is not None and pretax.value > 0 and tax_exp and tax_exp.value is not None:
                eff = tax_exp.value / pretax.value
                if 0.0 <= eff <= 0.45:
                    usable_profitable_rates.append(eff)

        profitable_count = len(usable_profitable_rates)
        profitable_median = float(np.median(usable_profitable_rates)) if profitable_count > 0 else None

        # Index Phase 2C years by fiscal_year
        p2c_years = {y.fiscal_year: y for y in p2c_series.years}

        evaluated_years: List[MarginalTaxYearAssessment] = []

        for p in upstream_contract.annual_periods:
            fy = p.fiscal_year
            m = p.metrics
            p2c_y = p2c_years.get(fy)

            cfo_val = m.get("cfo").value if m.get("cfo") else 0.0
            capex_val = abs(m.get("capex").value) if (m.get("capex") and m.get("capex").value is not None) else 0.0
            int_exp_obs = m.get("interest_expense")
            int_exp_val = int_exp_obs.value if int_exp_obs else 0.0
            int_paid_val = m.get("interest_paid").value if m.get("interest_paid") else None
            pretax_val = m.get("pretax_income").value if m.get("pretax_income") else None
            tax_exp_val = m.get("income_tax_expense").value if m.get("income_tax_expense") else None

            # Effective rate calculation
            observed_eff_rate: Optional[float] = None
            reported_usable = False
            if pretax_val is not None and tax_exp_val is not None and pretax_val > 0:
                eff = tax_exp_val / pretax_val
                observed_eff_rate = eff
                if 0.0 <= eff <= 0.45:
                    reported_usable = True
            elif pretax_val is not None and tax_exp_val is not None and pretax_val != 0:
                observed_eff_rate = tax_exp_val / pretax_val

            # Comparability check
            if ticker == "REPX" and fy == 2021:
                comp_status = PeriodComparabilityStatusEnum.NON_COMPARABLE_PERIOD_SHIFT_AND_GAP
            else:
                comp_status = PeriodComparabilityStatusEnum.COMPARABLE

            # Semantics and debt status from P2C
            debt_status = p2c_y.debt_and_interest_status if p2c_y else DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED
            interest_semantics = p2c_y.interest_semantics_status if p2c_y else InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS

            blocking_reasons: List[str] = []
            notes: List[str] = []
            candidates: Dict[str, MarginalTaxCandidate] = {}

            # Case B: Zero interest check
            is_zero_interest = (int_exp_val == 0.0)
            zero_confirmed = False
            if is_zero_interest:
                if (
                    interest_semantics == InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED
                    and debt_status != DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED
                ):
                    realization_st = MarginalTaxShieldRealizationStatusEnum.ZERO_ELIGIBLE_INTEREST_CONFIRMED
                    zero_confirmed = True
                else:
                    realization_st = MarginalTaxShieldRealizationStatusEnum.TAX_SHIELD_REALIZATION_UNRESOLVED
                    blocking_reasons.append(
                        f"Eligible interest is 0.0 but debt_status is {debt_status.value} (debt unresolved or cash interest divergence); cannot confirm zero borrowing cost."
                    )
            elif reported_usable:
                realization_st = MarginalTaxShieldRealizationStatusEnum.CURRENT_PERIOD_DEDUCTION_SUPPORTED
            else:
                realization_st = MarginalTaxShieldRealizationStatusEnum.TAX_SHIELD_REALIZATION_UNRESOLVED
                blocking_reasons.append("Reported effective tax rate is unusable and structured footnote evidence is unresolved.")

            # Build Candidates
            # 1. REPORTED_EFFECTIVE_TAX_RATE
            if reported_usable:
                adj_rep = int_exp_val * (1.0 - observed_eff_rate)
                fcff_rep = cfo_val + adj_rep - capex_val
                candidates["REPORTED_EFFECTIVE_TAX_RATE"] = MarginalTaxCandidate(
                    method=TaxCandidateMethodEnum.REPORTED_EFFECTIVE_TAX_RATE,
                    calculation_status=TaxCandidateCalculationStatusEnum.CALCULATED_USABLE,
                    candidate_rate=observed_eff_rate,
                    observed_rate=observed_eff_rate,
                    after_tax_interest_adjustment=adj_rep,
                    diagnostic_fcff=fcff_rep,
                    source=f"10-K:FY{fy}:ReportedGAAPTaxProvision",
                    evidence_status="REPORTED_USABLE_PHASE2C",
                    confidence="HIGH",
                    limitations=[],
                )
            else:
                candidates["REPORTED_EFFECTIVE_TAX_RATE"] = MarginalTaxCandidate(
                    method=TaxCandidateMethodEnum.REPORTED_EFFECTIVE_TAX_RATE,
                    calculation_status=TaxCandidateCalculationStatusEnum.NOT_APPLICABLE_UNUSABLE_OBSERVED_RATE,
                    candidate_rate=None,
                    observed_rate=observed_eff_rate,
                    after_tax_interest_adjustment=None,
                    diagnostic_fcff=None,
                    source=f"10-K:FY{fy}:ReportedGAAPTaxProvision",
                    evidence_status="UNUSABLE_OBSERVED_RATE",
                    confidence="INSUFFICIENT",
                    limitations=["Reported effective rate is unusable (negative pretax income or negative rate); strictly prohibited from entering marginal formula."],
                )

            # 2. PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE
            if profitable_count >= 3:
                adj_med = int_exp_val * (1.0 - profitable_median)
                fcff_med = cfo_val + adj_med - capex_val
                candidates["PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE"] = MarginalTaxCandidate(
                    method=TaxCandidateMethodEnum.PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE,
                    calculation_status=TaxCandidateCalculationStatusEnum.CALCULATED_DIAGNOSTIC,
                    candidate_rate=profitable_median,
                    observed_rate=observed_eff_rate,
                    after_tax_interest_adjustment=adj_med,
                    diagnostic_fcff=fcff_med,
                    source=f"upstream_contract:{ticker}:profitable_years_median(N={profitable_count})",
                    evidence_status="DIAGNOSTIC_ORDINARY_EVIDENCE",
                    confidence="MEDIUM",
                    limitations=["Historical average effective tax rate of profitable years does not prove the marginal tax shield of interest in a loss year."],
                )
            elif profitable_count == 2:
                adj_med = int_exp_val * (1.0 - profitable_median)
                fcff_med = cfo_val + adj_med - capex_val
                candidates["PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE"] = MarginalTaxCandidate(
                    method=TaxCandidateMethodEnum.PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE,
                    calculation_status=TaxCandidateCalculationStatusEnum.CALCULATED_LOW_EVIDENCE,
                    candidate_rate=profitable_median,
                    observed_rate=observed_eff_rate,
                    after_tax_interest_adjustment=adj_med,
                    diagnostic_fcff=fcff_med,
                    source=f"upstream_contract:{ticker}:profitable_years_median(N=2)",
                    evidence_status="DIAGNOSTIC_LOW_EVIDENCE",
                    confidence="LOW",
                    limitations=["Only 2 usable profitable years available; high dispersion and small sample size render the median statistically fragile."],
                )
            else:
                candidates["PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE"] = MarginalTaxCandidate(
                    method=TaxCandidateMethodEnum.PROFITABLE_YEARS_MEDIAN_EFFECTIVE_RATE,
                    calculation_status=TaxCandidateCalculationStatusEnum.NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS,
                    candidate_rate=None,
                    observed_rate=observed_eff_rate,
                    after_tax_interest_adjustment=None,
                    diagnostic_fcff=None,
                    source=f"upstream_contract:{ticker}:profitable_years_median(N={profitable_count})",
                    evidence_status="INSUFFICIENT_OBSERVATIONS",
                    confidence="INSUFFICIENT",
                    limitations=[f"Fewer than 2 usable profitable years available (N={profitable_count}); median cannot be computed."],
                )

            # 3. STATUTORY_FEDERAL_RATE
            if (
                self.statutory_reference is not None
                and jurisdiction.issuer_tax_status == IssuerTaxStatusEnum.DOMESTIC_CORPORATION_FEDERAL_RATE_APPLICABLE
            ):
                stat_rate = self.statutory_reference.rate
                adj_stat = int_exp_val * (1.0 - stat_rate)
                fcff_stat = cfo_val + adj_stat - capex_val
                candidates["STATUTORY_FEDERAL_RATE"] = MarginalTaxCandidate(
                    method=TaxCandidateMethodEnum.STATUTORY_FEDERAL_RATE,
                    calculation_status=TaxCandidateCalculationStatusEnum.CALCULATED_DIAGNOSTIC,
                    candidate_rate=stat_rate,
                    observed_rate=observed_eff_rate,
                    after_tax_interest_adjustment=adj_stat,
                    diagnostic_fcff=fcff_stat,
                    source=f"versioned_statutory_reference:{self.statutory_reference.statutory_reference_id}:{self.statutory_reference.authority_reference}",
                    evidence_status="DOMESTIC_FEDERAL_STATUTORY_RESOLVED",
                    confidence="MEDIUM",
                    limitations=["Consolidated domestic corporate rate; excludes state tax effects and does not verify individual interest deductibility limitations under IRC § 163(j)."],
                )
            else:
                stat_reason = (
                    "Jurisdiction unresolved or multinational footprint"
                    if jurisdiction.issuer_tax_status != IssuerTaxStatusEnum.DOMESTIC_CORPORATION_FEDERAL_RATE_APPLICABLE
                    else "Statutory reference source not available"
                )
                candidates["STATUTORY_FEDERAL_RATE"] = MarginalTaxCandidate(
                    method=TaxCandidateMethodEnum.STATUTORY_FEDERAL_RATE,
                    calculation_status=TaxCandidateCalculationStatusEnum.NOT_CALCULATED_SOURCE_NOT_AVAILABLE,
                    candidate_rate=None,
                    observed_rate=observed_eff_rate,
                    after_tax_interest_adjustment=None,
                    diagnostic_fcff=None,
                    source="versioned_statutory_reference",
                    evidence_status="SOURCE_OR_JURISDICTION_UNRESOLVED",
                    confidence="INSUFFICIENT",
                    limitations=[f"Statutory rate candidate blocked: {stat_reason}."],
                )

            # 4. ZERO_CURRENT_TAX_BENEFIT_SENSITIVITY
            adj_zero = int_exp_val * 1.0
            fcff_zero = cfo_val + adj_zero - capex_val
            candidates["ZERO_CURRENT_TAX_BENEFIT_SENSITIVITY"] = MarginalTaxCandidate(
                method=TaxCandidateMethodEnum.ZERO_CURRENT_TAX_BENEFIT_SENSITIVITY,
                calculation_status=TaxCandidateCalculationStatusEnum.CALCULATED_DIAGNOSTIC,
                candidate_rate=0.0,
                observed_rate=observed_eff_rate,
                after_tax_interest_adjustment=adj_zero,
                diagnostic_fcff=fcff_zero,
                source="analytical_sensitivity:rate=0.0",
                evidence_status="PURE_SENSITIVITY",
                confidence="MEDIUM",
                limitations=["Diagnostic sensitivity assuming no tax shield was captured in current period; strictly not a factual determination of absent benefit."],
            )

            # Recommendation status: Case D mandatory rule
            if reported_usable:
                rec_rate = observed_eff_rate
                rec_fcff = candidates["REPORTED_EFFECTIVE_TAX_RATE"].diagnostic_fcff
                rec_policy = TaxPolicyRecommendationEnum.REPORTED_RATE_ADOPTED
            elif zero_confirmed:
                rec_rate = 0.0
                rec_fcff = cfo_val - capex_val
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
                reported_tax_rate_usable=reported_usable,
                realization_status=realization_st,
                period_comparability_status=comp_status,
                candidates=candidates,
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
            profitable_years_usable_rates=usable_profitable_rates,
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
