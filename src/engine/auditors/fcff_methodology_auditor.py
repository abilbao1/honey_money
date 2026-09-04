import os
import math
import statistics
from typing import List, Dict, Optional, Tuple, Union

from src.engine.adapters.historical_series_adapter import HistoricalFinancialSeriesAdapter
from src.engine.security_master import SecurityMaster, IdentityValidationStatusEnum
from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.contracts.enums import AvailabilityStatusEnum
from src.engine.contracts.fcff_assessment import (
    FcffCandidateMethodEnum,
    TaxRateSourceEnum,
    TaxRateClassificationEnum,
    InterestClassificationEnum,
    CapitalizedInterestTreatmentEnum,
    InterestExpenseSemanticsEnum,
    DebtAndInterestStatusEnum,
    CapitalizedInterestRiskEnum,
    DivergenceDirectionEnum,
    DebtAndInterestAssessment,
    CapitalizedInterestRiskAssessment,
    FcffCalculationStatusEnum,
    ConfidenceEnum,
    FcffRecommendationStatusEnum,
    TaxAssessmentYear,
    InterestAssessmentYear,
    WorkingCapitalAssessment,
    ProvisionalFcffCandidateYear,
    MethodCoverageAssessment,
    VariantComparisonYear,
    HistoricalFcffMethodologyAssessment,
    TickerCoverageSummary,
    HistoricalFcffCoverageReport,
)

class FcffMethodologyAuditor:
    """
    Auditor engine in federales to analyze empirical availability, semantic precision,
    and joint coverage of FCFF components from canonical historical contracts.
    Does NOT connect candidates to DCF.
    """

    def __init__(self, near_zero_pretax_margin_threshold: float = 0.01):
        self.near_zero_pretax_margin_threshold = near_zero_pretax_margin_threshold
        self.adapter = HistoricalFinancialSeriesAdapter()

    def audit_contract(
        self,
        contract: HistoricalFinancialSeriesInput,
        valuation_data_cutoff: Optional[str] = None,
    ) -> HistoricalFcffMethodologyAssessment:
        ticker = contract.lineage.ticker
        cik = contract.lineage.cik
        upstream_run_id = contract.lineage.upstream_run_id
        artifact_hash = contract.artifact_content_hash or ""

        years_assessed: List[int] = []
        comparable_years: List[int] = []
        non_comparable_years: List[int] = []

        tax_assessments: List[TaxAssessmentYear] = []
        interest_assessments: List[InterestAssessmentYear] = []
        provisional_candidates: List[ProvisionalFcffCandidateYear] = []
        variant_comparisons: List[VariantComparisonYear] = []
        data_quality_issues: List[str] = []
        blocking_reasons: List[str] = []

        # Check working capital across all periods
        wc_available_years: List[int] = []
        wc_missing_years: List[int] = []
        wc_upstream_refs: List[str] = []

        for p in contract.annual_periods:
            fy = p.fiscal_year
            years_assessed.append(fy)

            if p.comparability_status != "COMPARABLE":
                non_comparable_years.append(fy)
                data_quality_issues.append(
                    f"Fiscal year {fy} excluded from FCFF evaluation: comparability_status={p.comparability_status}."
                )
                continue

            comparable_years.append(fy)

            # 1. Audit Working Capital
            wc_obs = p.metrics.get("working_capital_change")
            if wc_obs and wc_obs.value is not None:
                wc_available_years.append(fy)
                if wc_obs.accession_number:
                    wc_upstream_refs.append(f"{fy}:{wc_obs.accession_number}")
            else:
                wc_missing_years.append(fy)

            # 2. Audit Tax Rates
            tax_year = self._audit_taxes_for_year(p)
            tax_assessments.append(tax_year)

            # 3. Audit Interests
            interest_year = self._audit_interests_for_year(p)
            interest_assessments.append(interest_year)

            # 4. Generate Provisional FCFF Candidates for comparable year
            candidates_for_year = self._generate_candidates_for_year(p, tax_year, interest_year)
            provisional_candidates.extend(candidates_for_year)

            # 5. Compare variants for year if both calculated
            self._compare_variants_for_year(p, candidates_for_year, variant_comparisons, interest_year)

        # Working Capital Assessment model
        wc_assessment = WorkingCapitalAssessment(
            component_available=len(wc_available_years) > 0,
            availability_state=AvailabilityStatusEnum.REPORTED_VALUE if len(wc_available_years) > 0 else AvailabilityStatusEnum.NOT_REPORTED,
            supported_years=wc_available_years,
            missing_years=wc_missing_years,
            method_status="UNSUPPORTED_MISSING_WORKING_CAPITAL",
            blocking_reasons=[
                "Canonical working capital change / investment is not provided upstream by investment_os.",
                "NOPAT method cannot be implemented without reliable working capital.",
            ],
            upstream_references=wc_upstream_refs,
        )

        # Method Coverage Assessment
        # Count calculable years with confidence HIGH or MEDIUM (LOW does NOT count!)
        accrual_calc_years: List[int] = []
        cash_calc_years: List[int] = []

        for c in provisional_candidates:
            if c.calculation_status == FcffCalculationStatusEnum.CALCULATED_DIAGNOSTIC and c.confidence in [ConfidenceEnum.HIGH, ConfidenceEnum.MEDIUM]:
                if c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED and c.tax_rate_source == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE:
                    if c.fiscal_year not in accrual_calc_years:
                        accrual_calc_years.append(c.fiscal_year)
                elif c.method == FcffCandidateMethodEnum.CASH_INTEREST_ADJUSTED and c.tax_rate_source == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE:
                    if c.fiscal_year not in cash_calc_years:
                        cash_calc_years.append(c.fiscal_year)

        joint_calc_years = sorted(list(set(accrual_calc_years).intersection(set(cash_calc_years))))

        # Check if interest semantics are unresolved or incomplete
        has_incomplete_interest = any(
            iy.interest_semantics_status in [
                InterestExpenseSemanticsEnum.INTEREST_EXPENSE_INCOMPLETE,
                InterestExpenseSemanticsEnum.INTEREST_EXPENSE_WRONG_CONCEPT,
            ]
            for iy in interest_assessments
        )

        accrual_supported = len(accrual_calc_years) >= 3 and not has_incomplete_interest
        cash_supported = len(cash_calc_years) >= 3

        coverage_notes: List[str] = [
            f"Accrual interest variant calculable in {len(accrual_calc_years)} comparable years with qualifying confidence (HIGH/MEDIUM).",
            f"Cash interest variant calculable in {len(cash_calc_years)} comparable years with qualifying confidence (HIGH/MEDIUM).",
            "NOPAT architecture unsupported: canonical working capital missing.",
        ]

        method_coverage = MethodCoverageAssessment(
            accrual_variant_calculable_years=sorted(accrual_calc_years),
            cash_variant_calculable_years=sorted(cash_calc_years),
            joint_variants_calculable_years=joint_calc_years,
            accrual_variant_supported_for_company=accrual_supported,
            cash_variant_supported_for_company=cash_supported,
            nopat_method_supported_for_company=False,
            nopat_method_status="UNSUPPORTED_MISSING_WORKING_CAPITAL",
            coverage_notes=coverage_notes,
        )

        # Determine Recommendation & Status
        if len(comparable_years) < 3:
            rec_status = FcffRecommendationStatusEnum.INSUFFICIENT_COMPONENT_COVERAGE
            rec_method = None
            blocking_reasons.append(
                f"Company has only {len(comparable_years)} comparable years (minimum 3 required)."
            )
        elif has_incomplete_interest:
            rec_status = FcffRecommendationStatusEnum.UNRESOLVED_INTEREST_SEMANTICS
            rec_method = None
            blocking_reasons.append(
                "Interest expense concept is incomplete, net, or unresolved across evaluated years "
                "(e.g. debt issuance fees footnote picked instead of total borrowing costs)."
            )
        elif accrual_supported and cash_supported:
            rec_status = FcffRecommendationStatusEnum.BOTH_INTEREST_VARIANTS_SUPPORTED
            rec_method = None  # Do NOT pick automatically when both supported
        elif accrual_supported:
            rec_status = FcffRecommendationStatusEnum.ACCRUAL_INTEREST_VARIANT_SUPPORTED
            rec_method = FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED
        elif cash_supported:
            rec_status = FcffRecommendationStatusEnum.CASH_INTEREST_VARIANT_SUPPORTED
            rec_method = FcffCandidateMethodEnum.CASH_INTEREST_ADJUSTED
        else:
            # Check if tax data was the primary failure
            unreliable_taxes = any(
                t.reported_tax_rate_status != TaxRateClassificationEnum.USABLE
                for t in tax_assessments
            )
            if unreliable_taxes:
                rec_status = FcffRecommendationStatusEnum.UNRELIABLE_TAX_DATA
                blocking_reasons.append("Reported tax rates are negative, above 100%, or pretax income is negative/near-zero.")
            else:
                rec_status = FcffRecommendationStatusEnum.INSUFFICIENT_COMPONENT_COVERAGE
                blocking_reasons.append("Insufficient joint availability of cash flow, interest, and tax components.")
            rec_method = None

        return HistoricalFcffMethodologyAssessment(
            ticker=ticker,
            cik=cik,
            upstream_run_id=upstream_run_id,
            artifact_content_hash=artifact_hash,
            years_assessed=years_assessed,
            comparable_years=comparable_years,
            non_comparable_years=non_comparable_years,
            method_coverage=method_coverage,
            interest_component_assessment=interest_assessments,
            tax_component_assessment=tax_assessments,
            working_capital_assessment=wc_assessment,
            provisional_candidates=provisional_candidates,
            variant_comparisons=variant_comparisons,
            data_quality_issues=data_quality_issues,
            recommended_method=rec_method,
            recommendation_status=rec_status,
            blocking_reasons=blocking_reasons,
        )

    def _audit_taxes_for_year(self, period) -> TaxAssessmentYear:
        fy = period.fiscal_year
        m = period.metrics
        obs_ids: List[str] = []
        notes: List[str] = []

        rev_obs = m.get("revenue")
        rev_val = rev_obs.value if rev_obs else None
        if rev_obs and rev_obs.accession_number:
            obs_ids.append(f"revenue:{rev_obs.accession_number}")

        pretax_obs = m.get("pretax_income")
        pretax_val = pretax_obs.value if pretax_obs else None
        if pretax_obs and pretax_obs.accession_number:
            obs_ids.append(f"pretax_income:{pretax_obs.accession_number}")

        tax_exp_obs = m.get("income_tax_expense")
        tax_exp_val = tax_exp_obs.value if tax_exp_obs else None
        if tax_exp_obs and tax_exp_obs.accession_number:
            obs_ids.append(f"income_tax_expense:{tax_exp_obs.accession_number}")

        cash_tax_obs = m.get("cash_taxes_paid")
        cash_tax_val = cash_tax_obs.value if cash_tax_obs else None
        if cash_tax_obs and cash_tax_obs.accession_number:
            obs_ids.append(f"cash_taxes_paid:{cash_tax_obs.accession_number}")

        pretax_margin = (pretax_val / rev_val) if (pretax_val is not None and rev_val and rev_val > 0) else None

        # Effective Tax Rate
        rep_rate, rep_status = self._classify_tax_rate(pretax_val, rev_val, tax_exp_val, notes, "reported")

        # Cash Tax Rate
        cash_rate, cash_status = self._classify_tax_rate(pretax_val, rev_val, cash_tax_val, notes, "cash")

        return TaxAssessmentYear(
            fiscal_year=fy,
            pretax_income=pretax_val,
            revenue=rev_val,
            pretax_margin=pretax_margin,
            income_tax_expense=tax_exp_val,
            cash_taxes_paid=cash_tax_val,
            reported_effective_tax_rate=rep_rate,
            reported_tax_rate_status=rep_status,
            cash_tax_rate=cash_rate,
            cash_tax_rate_status=cash_status,
            near_zero_pretax_margin_threshold=self.near_zero_pretax_margin_threshold,
            observation_ids=obs_ids,
            notes=notes,
        )

    def _classify_tax_rate(
        self,
        pretax_val: Optional[float],
        rev_val: Optional[float],
        tax_num_val: Optional[float],
        notes: List[str],
        label: str,
    ) -> Tuple[Optional[float], TaxRateClassificationEnum]:
        if pretax_val is None:
            return None, TaxRateClassificationEnum.MISSING_COMPONENT

        if pretax_val <= 0:
            notes.append(f"{label} tax rate cannot be calculated: pretax_income <= 0 ({pretax_val}).")
            return None, TaxRateClassificationEnum.NEGATIVE_PRETAX_INCOME

        if rev_val and rev_val > 0:
            margin = abs(pretax_val) / abs(rev_val)
            if margin < self.near_zero_pretax_margin_threshold:
                notes.append(
                    f"{label} tax rate denominator near zero: pretax margin ({margin*100:.2f}%) < threshold ({self.near_zero_pretax_margin_threshold*100:.1f}%)."
                )
                return None, TaxRateClassificationEnum.NEAR_ZERO_DENOMINATOR

        if tax_num_val is None:
            return None, TaxRateClassificationEnum.MISSING_COMPONENT

        rate = tax_num_val / pretax_val
        if rate < 0:
            notes.append(f"{label} tax rate is negative ({rate*100:.1f}%): tax benefit / valuation allowance release.")
            return rate, TaxRateClassificationEnum.NEGATIVE_RATE
        elif rate > 1.0:
            notes.append(f"{label} tax rate exceeds 100% ({rate*100:.1f}%): abnormal non-deductible items / tax audit charge.")
            return rate, TaxRateClassificationEnum.RATE_ABOVE_ONE
        else:
            return rate, TaxRateClassificationEnum.USABLE

    def _audit_interests_for_year(self, period) -> InterestAssessmentYear:
        fy = period.fiscal_year
        m = period.metrics
        obs_ids: List[str] = []
        notes: List[str] = []

        int_exp_obs = m.get("interest_expense")
        int_exp_val = int_exp_obs.value if int_exp_obs else None
        int_exp_tag = (int_exp_obs.source_tag or int_exp_obs.source_concept) if int_exp_obs else None
        if int_exp_obs and int_exp_obs.accession_number:
            obs_ids.append(f"interest_expense:{int_exp_obs.accession_number}")

        int_paid_obs = m.get("interest_paid")
        int_paid_val = int_paid_obs.value if int_paid_obs else None
        if int_paid_obs and int_paid_obs.accession_number:
            obs_ids.append(f"interest_paid:{int_paid_obs.accession_number}")

        cap_int_obs = m.get("capitalized_interest")
        cap_int_val = cap_int_obs.value if cap_int_obs else None
        if cap_int_obs and cap_int_obs.accession_number:
            obs_ids.append(f"capitalized_interest:{cap_int_obs.accession_number}")

        # Debt metrics
        tot_debt_obs = m.get("total_debt")
        tot_debt_val = tot_debt_obs.value if tot_debt_obs else None
        short_debt_obs = m.get("short_term_debt")
        short_debt_val = short_debt_obs.value if short_debt_obs else None
        long_debt_obs = m.get("long_term_debt")
        long_debt_val = long_debt_obs.value if long_debt_obs else None
        lease_obs = m.get("finance_lease_liability")
        lease_val = lease_obs.value if lease_obs else None

        has_explicit_zero_debt = (tot_debt_obs and tot_debt_obs.selection_reason == "EXPLICIT_ZERO") or tot_debt_val == 0.0
        debt_notes = []
        if has_explicit_zero_debt:
            debt_status = DebtAndInterestStatusEnum.NO_DEBT_CONFIRMED
            interest_adj_allowed = True
            debt_notes.append("Confirmed zero debt (explicit zero reported).")
        elif tot_debt_val is not None and tot_debt_val > 0:
            if int_exp_val is not None or int_paid_val is not None:
                debt_status = DebtAndInterestStatusEnum.DEBT_PRESENT_INTEREST_REPORTED
                interest_adj_allowed = True
                debt_notes.append(f"Debt present (${tot_debt_val:,.0f}) and interest reported.")
            else:
                debt_status = DebtAndInterestStatusEnum.DEBT_PRESENT_INTEREST_MISSING
                interest_adj_allowed = False
                debt_notes.append(f"Debt present (${tot_debt_val:,.0f}) but interest missing.")
        else:
            debt_status = DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED
            interest_adj_allowed = False
            debt_notes.append("Debt is missing or unresolved (missing debt != zero debt).")

        debt_assessment = DebtAndInterestAssessment(
            status=debt_status,
            total_debt=tot_debt_val,
            short_term_debt=short_debt_val,
            long_term_debt=long_debt_val,
            finance_leases=lease_val,
            has_explicit_zero_debt=has_explicit_zero_debt,
            interest_adjustment_allowed=interest_adj_allowed,
            notes=debt_notes,
        )

        # Classify interest_expense
        is_net = False
        tag_str = (int_exp_tag or "").lower()
        if int_exp_val is None:
            exp_type = InterestClassificationEnum.NOT_REPORTED
        elif int_exp_val == 0.0:
            exp_type = InterestClassificationEnum.EXPLICIT_ZERO
        else:
            if "net" in tag_str:
                exp_type = InterestClassificationEnum.NET_INTEREST_EXPENSE
                is_net = True
                notes.append(f"interest_expense tag '{int_exp_tag}' indicates Net interest income/expense; offsets gross obligations.")
            elif "nonoperating" in tag_str:
                exp_type = InterestClassificationEnum.NONOPERATING_INTEREST_EXPENSE
            else:
                exp_type = InterestClassificationEnum.GROSS_INTEREST_EXPENSE

        # Classify interest_paid
        if int_paid_val is None:
            paid_type = InterestClassificationEnum.NOT_REPORTED
        elif int_paid_val == 0.0:
            paid_type = InterestClassificationEnum.EXPLICIT_ZERO
        else:
            paid_type = InterestClassificationEnum.INTEREST_PAID

        # Classify capitalized_interest
        if cap_int_val is None:
            cap_status = CapitalizedInterestTreatmentEnum.NOT_REPORTED
            notes.append("capitalized_interest is NOT_REPORTED in primary statements.")
        elif cap_int_val == 0.0:
            cap_status = CapitalizedInterestTreatmentEnum.EXPLICIT_ZERO
        else:
            cap_status = CapitalizedInterestTreatmentEnum.REPORTED

        # Capitalized Interest Risk Assessment
        rev_obs = m.get("revenue")
        rev_val = rev_obs.value if rev_obs else None
        capex_obs = m.get("capex")
        capex_val = capex_obs.value if capex_obs else None
        capex_intensity = (abs(capex_val) / rev_val) if (capex_val is not None and rev_val and rev_val > 0) else None

        cap_risk_notes = []
        if cap_int_val is not None and cap_int_val > 0:
            cap_risk = CapitalizedInterestRiskEnum.MATERIAL_REPORTED
            cap_impact = "CAPITALIZED_INTEREST_REPORTED"
            cap_risk_notes.append(f"Capitalized interest of ${cap_int_val:,.0f} explicitly reported.")
        elif capex_intensity is not None and capex_intensity > 0.15:
            cap_risk = CapitalizedInterestRiskEnum.POTENTIALLY_MATERIAL
            cap_impact = "CONFIDENCE_CAPPED_AT_MEDIUM"
            cap_risk_notes.append(f"CapEx intensity ({capex_intensity*100:.1f}%) > 15%; potential capitalized interest distortion.")
        else:
            cap_risk = CapitalizedInterestRiskEnum.LOW_RISK
            cap_impact = "NO_DEGRADATION"
            cap_risk_notes.append(f"CapEx intensity ({f'{capex_intensity*100:.1f}%' if capex_intensity is not None else 'N/A'}) <= 15%; low capitalized interest risk.")

        cap_assessment = CapitalizedInterestRiskAssessment(
            risk_level=cap_risk,
            capex_intensity_ratio=capex_intensity,
            capex_intensity_threshold=0.15,
            reported_capitalized_interest=cap_int_val,
            confidence_impact=cap_impact,
            notes=cap_risk_notes,
        )

        # Semantics status
        if is_net:
            semantics_status = InterestExpenseSemanticsEnum.INTEREST_EXPENSE_WRONG_CONCEPT
            notes.append(f"Net interest tag '{int_exp_tag}' is wrong concept for gross borrowing costs.")
        elif tag_str == "interestexpensedebt" and int_paid_val is not None and int_paid_val > 5_000_000 and (int_exp_val is None or int_exp_val < int_paid_val * 0.20):
            semantics_status = InterestExpenseSemanticsEnum.INTEREST_EXPENSE_INCOMPLETE
            notes.append(f"Tag 'interestexpensedebt' (${int_exp_val:,.0f}) is incomplete footnote disclosure (debt issuance cost amortization); cash interest paid is ${int_paid_val:,.0f}.")
        elif int_exp_val is not None and int_paid_val is not None:
            semantics_status = InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED
        elif int_exp_val is not None:
            semantics_status = InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED
        elif debt_status == DebtAndInterestStatusEnum.NO_DEBT_CONFIRMED:
            semantics_status = InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED
        else:
            semantics_status = InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS

        # Deltas
        delta = None
        delta_pct = None
        if int_exp_val is not None and int_paid_val is not None:
            delta = int_exp_val - int_paid_val
            if int_exp_val != 0:
                delta_pct = (delta / abs(int_exp_val)) * 100.0

        return InterestAssessmentYear(
            fiscal_year=fy,
            interest_expense=int_exp_val,
            interest_expense_tag=int_exp_tag,
            interest_expense_type=exp_type,
            interest_paid=int_paid_val,
            interest_paid_type=paid_type,
            capitalized_interest=cap_int_val,
            capitalized_interest_status=cap_status,
            capitalized_interest_treatment="NOT_ASSESSED",
            expense_vs_paid_delta=delta,
            expense_vs_paid_delta_pct=delta_pct,
            gross_interest_delta=delta,
            gross_interest_delta_pct=delta_pct,
            candidate_delta_after_tax=None,
            candidate_delta_after_tax_pct=None,
            debt_status=debt_status,
            interest_semantics_status=semantics_status,
            debt_assessment=debt_assessment,
            capitalized_interest_risk=cap_assessment,
            is_net_interest=is_net,
            observation_ids=obs_ids,
            notes=notes,
        )

    def _generate_candidates_for_year(
        self,
        period,
        tax_year: TaxAssessmentYear,
        interest_year: InterestAssessmentYear,
    ) -> List[ProvisionalFcffCandidateYear]:
        fy = period.fiscal_year
        m = period.metrics
        candidates: List[ProvisionalFcffCandidateYear] = []

        cfo_obs = m.get("cfo")
        cfo_val = cfo_obs.value if cfo_obs else None
        capex_obs = m.get("capex")
        capex_val = capex_obs.value if capex_obs else None

        base_obs_ids: List[str] = []
        if cfo_obs and cfo_obs.accession_number:
            base_obs_ids.append(f"cfo:{cfo_obs.accession_number}")
        if capex_obs and capex_obs.accession_number:
            base_obs_ids.append(f"capex:{capex_obs.accession_number}")

        # Evaluate combinations of (Method, TaxRateSource)
        methods = [
            FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED,
            FcffCandidateMethodEnum.CASH_INTEREST_ADJUSTED,
        ]

        tax_sources = [
            (TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE, tax_year.reported_effective_tax_rate, tax_year.reported_tax_rate_status),
            (TaxRateSourceEnum.CASH_TAX_RATE, tax_year.cash_tax_rate, tax_year.cash_tax_rate_status),
        ]

        for method in methods:
            for t_src, t_rate, t_status in tax_sources:
                blocking: List[str] = []
                q_flags: List[str] = []
                calc_status = FcffCalculationStatusEnum.CALCULATED_DIAGNOSTIC

                # Check CFO and CapEx
                if cfo_val is None:
                    blocking.append("Missing operating_cash_flow.")
                    calc_status = FcffCalculationStatusEnum.NOT_CALCULATED_MISSING_COMPONENT
                if capex_val is None:
                    blocking.append("Missing capex.")
                    calc_status = FcffCalculationStatusEnum.NOT_CALCULATED_MISSING_COMPONENT

                # Check Tax Rate
                if t_status != TaxRateClassificationEnum.USABLE or t_rate is None:
                    blocking.append(f"Tax rate ({t_src.value}) is not usable: status={t_status.value}.")
                    calc_status = FcffCalculationStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE

                # Check Interest Component according to method
                int_val = None
                int_type = InterestClassificationEnum.NOT_REPORTED
                int_tag = None

                if method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED:
                    if interest_year.interest_semantics_status == InterestExpenseSemanticsEnum.INTEREST_EXPENSE_INCOMPLETE:
                        blocking.append(f"Incomplete interest concept '{interest_year.interest_expense_tag}' (issuance cost amortization); accrual candidate blocked.")
                        calc_status = FcffCalculationStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST
                    elif interest_year.interest_expense_type == InterestClassificationEnum.NET_INTEREST_EXPENSE:
                        blocking.append(f"NET_INTEREST_EXPENSE ({interest_year.interest_expense_tag}) cannot be consumed automatically.")
                        calc_status = FcffCalculationStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST
                    elif interest_year.debt_status == DebtAndInterestStatusEnum.NO_DEBT_CONFIRMED:
                        int_val = 0.0
                        int_type = InterestClassificationEnum.EXPLICIT_ZERO
                        int_tag = "NO_DEBT_CONFIRMED"
                    elif interest_year.interest_expense is not None:
                        int_val = interest_year.interest_expense
                        int_type = interest_year.interest_expense_type
                        int_tag = interest_year.interest_expense_tag
                    else:
                        blocking.append("interest_expense is NOT_REPORTED.")
                        calc_status = FcffCalculationStatusEnum.NOT_CALCULATED_MISSING_COMPONENT

                elif method == FcffCandidateMethodEnum.CASH_INTEREST_ADJUSTED:
                    if interest_year.debt_status == DebtAndInterestStatusEnum.NO_DEBT_CONFIRMED:
                        int_val = 0.0
                        int_type = InterestClassificationEnum.EXPLICIT_ZERO
                        int_tag = "NO_DEBT_CONFIRMED"
                    elif interest_year.interest_paid is not None:
                        int_val = interest_year.interest_paid
                        int_type = interest_year.interest_paid_type
                        int_tag = "interest_paid"
                    else:
                        blocking.append("interest_paid is NOT_REPORTED.")
                        calc_status = FcffCalculationStatusEnum.NOT_CALCULATED_MISSING_COMPONENT

                # Confidence assignment
                if calc_status == FcffCalculationStatusEnum.CALCULATED_DIAGNOSTIC:
                    conf = ConfidenceEnum.HIGH
                    # Check capitalized interest risk
                    if interest_year.capitalized_interest_risk and interest_year.capitalized_interest_risk.risk_level == CapitalizedInterestRiskEnum.POTENTIALLY_MATERIAL:
                        conf = ConfidenceEnum.MEDIUM
                        q_flags.append("CapEx intensity exceeds 15%; potential capitalized interest distortion limits confidence to MEDIUM.")
                    elif interest_year.capitalized_interest_risk and interest_year.capitalized_interest_risk.risk_level == CapitalizedInterestRiskEnum.MATERIAL_REPORTED:
                        conf = ConfidenceEnum.MEDIUM
                        q_flags.append("Capitalized interest reported in period; confidence limited to MEDIUM.")

                    # Check material interest delta (> 25% difference)
                    if interest_year.gross_interest_delta_pct is not None and abs(interest_year.gross_interest_delta_pct) > 25.0:
                        conf = ConfidenceEnum.MEDIUM
                        q_flags.append(f"Material divergence between accrual and cash interest ({interest_year.gross_interest_delta_pct:.1f}%); confidence set to MEDIUM.")
                else:
                    conf = ConfidenceEnum.NOT_ASSESSED

                # Calculate if all valid
                candidate_fcff = None
                if calc_status == FcffCalculationStatusEnum.CALCULATED_DIAGNOSTIC:
                    assert cfo_val is not None and capex_val is not None and int_val is not None and t_rate is not None
                    candidate_fcff = cfo_val + (int_val * (1.0 - t_rate)) - abs(capex_val)

                combined_obs_ids = list(base_obs_ids)
                if int_val is not None:
                    combined_obs_ids.extend(interest_year.observation_ids)
                if t_rate is not None:
                    combined_obs_ids.extend(tax_year.observation_ids)

                candidates.append(ProvisionalFcffCandidateYear(
                    fiscal_year=fy,
                    method=method,
                    operating_cash_flow=cfo_val,
                    interest_component=int_val,
                    interest_component_type=int_type,
                    interest_source_tag=int_tag,
                    tax_rate=t_rate,
                    tax_rate_source=t_src,
                    tax_rate_status=t_status,
                    capex=capex_val,
                    provisional_fcff_candidate=candidate_fcff,
                    calculation_status=calc_status,
                    confidence=conf,
                    component_observation_ids=sorted(list(set(combined_obs_ids))),
                    blocking_reasons=blocking,
                    quality_flags=q_flags,
                ))

        return candidates

    def _compare_variants_for_year(
        self,
        period,
        candidates_for_year: List[ProvisionalFcffCandidateYear],
        comparisons: List[VariantComparisonYear],
        interest_year: InterestAssessmentYear,
    ) -> None:
        fy = period.fiscal_year

        # Compare for each tax source
        for t_src in [TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE, TaxRateSourceEnum.CASH_TAX_RATE]:
            accrual_cand = next((c for c in candidates_for_year if c.method == FcffCandidateMethodEnum.ACCRUAL_INTEREST_ADJUSTED and c.tax_rate_source == t_src), None)
            cash_cand = next((c for c in candidates_for_year if c.method == FcffCandidateMethodEnum.CASH_INTEREST_ADJUSTED and c.tax_rate_source == t_src), None)

            if accrual_cand and cash_cand:
                a_val = accrual_cand.provisional_fcff_candidate
                c_val = cash_cand.provisional_fcff_candidate

                abs_diff = None
                pct_diff = None
                gross_int_delta = interest_year.gross_interest_delta
                gross_int_delta_pct = interest_year.gross_interest_delta_pct
                after_tax_delta = None
                after_tax_delta_pct = None
                explanation = ""

                if a_val is not None and c_val is not None:
                    abs_diff = abs(a_val - c_val)
                    after_tax_delta = a_val - c_val
                    if abs(a_val) > 1e-6:
                        pct_diff = (abs_diff / abs(a_val)) * 100.0
                        after_tax_delta_pct = (after_tax_delta / abs(a_val)) * 100.0
                    gross_str = f"${gross_int_delta:,.0f}" if gross_int_delta is not None else "N/A"
                    gross_pct_str = f"{gross_int_delta_pct:.2f}%" if gross_int_delta_pct is not None else "N/A"
                    after_tax_str = f"${after_tax_delta:,.0f}" if after_tax_delta is not None else "N/A"
                    after_tax_pct_str = f"{pct_diff:.2f}%" if pct_diff is not None else "N/A"
                    acc_int_str = f"${accrual_cand.interest_component:,.0f}" if accrual_cand.interest_component is not None else "N/A"
                    cash_int_str = f"${cash_cand.interest_component:,.0f}" if cash_cand.interest_component is not None else "N/A"
                    tax_str = f"{accrual_cand.tax_rate*100:.2f}%" if accrual_cand.tax_rate is not None else "N/A"

                    explanation = (
                        f"Gross interest delta: {gross_str} ({gross_pct_str}). "
                        f"After-tax candidate delta: {after_tax_str} ({after_tax_pct_str} of accrual FCFF), driven by "
                        f"interest expense ({acc_int_str} tag {accrual_cand.interest_source_tag}) vs "
                        f"cash interest paid ({cash_int_str}) with tax rate {tax_str}."
                    )
                    if t_src == TaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE:
                        interest_year.candidate_delta_after_tax = after_tax_delta
                        interest_year.candidate_delta_after_tax_pct = after_tax_delta_pct
                else:
                    explanation = "One or both candidate variants could not be calculated."

                comparisons.append(VariantComparisonYear(
                    fiscal_year=fy,
                    tax_rate_source=t_src,
                    accrual_candidate_fcff=a_val,
                    cash_candidate_fcff=c_val,
                    absolute_difference=abs_diff,
                    percentage_difference=pct_diff,
                    gross_interest_delta=gross_int_delta,
                    gross_interest_delta_pct=gross_int_delta_pct,
                    candidate_delta_after_tax=after_tax_delta,
                    candidate_delta_after_tax_pct=after_tax_delta_pct,
                    difference_explanation=explanation,
                ))

    def audit_universe(
        self,
        base_dir: str,
        upstream_run_id: Union[str, Dict[str, str]],
        tickers: List[str],
    ) -> Tuple[Dict[str, HistoricalFcffMethodologyAssessment], HistoricalFcffCoverageReport]:
        assessments: Dict[str, HistoricalFcffMethodologyAssessment] = {}
        summaries: List[TickerCoverageSummary] = []

        accrual_supp: List[str] = []
        cash_supp: List[str] = []
        both_supp: List[str] = []
        insufficient_supp: List[str] = []

        evaluable_count = 0
        non_evaluable_count = 0
        invalid_identity_tickers: List[str] = []
        missing_artifact_tickers: List[str] = []

        is_multi_run = isinstance(upstream_run_id, dict)
        if is_multi_run:
            runs_used = sorted(list(set(upstream_run_id.values())))
            aggregate_input_mode = "MULTI_UPSTREAM_RUN" if len(runs_used) > 1 else "SINGLE_UPSTREAM_RUN"
            report_upstream_run_id = f"MULTI_RUN: {', '.join(runs_used)}" if len(runs_used) > 1 else runs_used[0]
        else:
            runs_used = [str(upstream_run_id)]
            aggregate_input_mode = "SINGLE_UPSTREAM_RUN"
            report_upstream_run_id = str(upstream_run_id)

        for ticker in tickers:
            ticker_run_id = upstream_run_id[ticker] if is_multi_run else str(upstream_run_id)
            series_path = os.path.join(base_dir, ticker_run_id, ticker, "historical_financial_series.json")
            if not os.path.exists(series_path):
                non_evaluable_count += 1
                missing_artifact_tickers.append(ticker)
                summaries.append(TickerCoverageSummary(
                    ticker=ticker,
                    cik="UNKNOWN",
                    evaluable=False,
                    upstream_run_id=ticker_run_id,
                    artifact_reference=series_path,
                    artifact_content_hash=None,
                    source_dataset_hash=None,
                    identity_status="MISSING_ARTIFACT",
                    assessment_status="NOT_ASSESSED_MISSING_ARTIFACT",
                    ineligibility_cause=f"File not found at {series_path}.",
                    invalid_reason="FILE_NOT_FOUND",
                    declared_ticker=None,
                    actual_entity_ticker=None,
                    declared_or_used_cik=None,
                    recommendation_status=FcffRecommendationStatusEnum.INSUFFICIENT_COMPONENT_COVERAGE,
                    notes=["Artifact does not exist upstream."],
                ))
                continue

            contract, audit = self.adapter.load_and_validate(series_path, expected_ticker=ticker)
            if audit.has_blocking or contract is None:
                non_evaluable_count += 1
                # Check identity validity
                id_res = SecurityMaster.validate_triple_identity(
                    requested_ticker=ticker,
                    contract_ticker=audit.ticker if audit.ticker != "UNKNOWN" else ticker,
                    contract_cik=audit.cik,
                )
                if not id_res.is_valid:
                    invalid_identity_tickers.append(ticker)
                    summaries.append(TickerCoverageSummary(
                        ticker=ticker,
                        cik=audit.cik,
                        evaluable=False,
                        upstream_run_id=ticker_run_id,
                        artifact_reference=series_path,
                        artifact_content_hash=audit.artifact_content_hash or None,
                        source_dataset_hash=audit.source_dataset_hash or None,
                        identity_status=id_res.status.value,
                        assessment_status="NOT_ASSESSED_INVALID_IDENTITY",
                        ineligibility_cause=f"Entity identity mismatch: {id_res.diagnostic_message}",
                        invalid_reason="ENTITY_IDENTITY_MISMATCH",
                        declared_ticker=id_res.contract_ticker,
                        actual_entity_ticker=id_res.contract_owner_ticker,
                        declared_or_used_cik=id_res.contract_cik,
                        recommendation_status=FcffRecommendationStatusEnum.INSUFFICIENT_COMPONENT_COVERAGE,
                        notes=audit.blocking_issues,
                    ))
                else:
                    summaries.append(TickerCoverageSummary(
                        ticker=ticker,
                        cik=audit.cik,
                        evaluable=False,
                        upstream_run_id=ticker_run_id,
                        artifact_reference=series_path,
                        artifact_content_hash=audit.artifact_content_hash or None,
                        source_dataset_hash=audit.source_dataset_hash or None,
                        identity_status=IdentityValidationStatusEnum.IDENTITY_VERIFIED.value if audit.ticker_cik_verified else "IDENTITY_UNVERIFIED",
                        assessment_status="NOT_ASSESSED_CONTRACT_VALIDATION_FAILED",
                        ineligibility_cause=f"Contract validation failed: {audit.blocking_issues}",
                        invalid_reason="CONTRACT_VALIDATION_FAILED",
                        declared_ticker=audit.ticker,
                        actual_entity_ticker=ticker,
                        declared_or_used_cik=audit.cik,
                        recommendation_status=FcffRecommendationStatusEnum.INSUFFICIENT_COMPONENT_COVERAGE,
                        notes=audit.blocking_issues,
                    ))
                continue

            evaluable_count += 1
            assessment = self.audit_contract(contract)
            assessments[ticker] = assessment

            acc_years = len(assessment.method_coverage.accrual_variant_calculable_years)
            cash_years = len(assessment.method_coverage.cash_variant_calculable_years)

            st = assessment.recommendation_status
            if st == FcffRecommendationStatusEnum.BOTH_INTEREST_VARIANTS_SUPPORTED:
                both_supp.append(ticker)
                accrual_supp.append(ticker)
                cash_supp.append(ticker)
            elif st == FcffRecommendationStatusEnum.ACCRUAL_INTEREST_VARIANT_SUPPORTED:
                accrual_supp.append(ticker)
            elif st == FcffRecommendationStatusEnum.CASH_INTEREST_VARIANT_SUPPORTED:
                cash_supp.append(ticker)
            else:
                insufficient_supp.append(ticker)

            # Divergence metrics for ticker
            gross_deltas_pct = [
                iy.gross_interest_delta_pct for iy in assessment.interest_component_assessment
                if iy.gross_interest_delta_pct is not None
            ]
            median_delta_pct = float(statistics.median(gross_deltas_pct)) if gross_deltas_pct else None
            abs_deltas = [
                abs(iy.gross_interest_delta) for iy in assessment.interest_component_assessment
                if iy.gross_interest_delta is not None
            ]
            max_abs_delta = max(abs_deltas) if abs_deltas else None
            material_count = sum(
                1 for iy in assessment.interest_component_assessment
                if iy.gross_interest_delta_pct is not None and abs(iy.gross_interest_delta_pct) >= 10.0
            )

            # Persistent direction
            material_deltas = [
                iy.gross_interest_delta for iy in assessment.interest_component_assessment
                if iy.gross_interest_delta_pct is not None and abs(iy.gross_interest_delta_pct) >= 10.0
            ]
            if not material_deltas:
                dir_enum = DivergenceDirectionEnum.NO_DATA
            elif all(d > 0 for d in material_deltas):
                dir_enum = DivergenceDirectionEnum.EXPENSE_EXCEEDS_PAID
            elif all(d < 0 for d in material_deltas):
                dir_enum = DivergenceDirectionEnum.PAID_EXCEEDS_EXPENSE
            else:
                dir_enum = DivergenceDirectionEnum.MIXED

            # Capitalized interest overall risk
            if any(iy.capitalized_interest_risk and iy.capitalized_interest_risk.risk_level == CapitalizedInterestRiskEnum.MATERIAL_REPORTED for iy in assessment.interest_component_assessment):
                overall_cap_risk = CapitalizedInterestRiskEnum.MATERIAL_REPORTED
            elif any(iy.capitalized_interest_risk and iy.capitalized_interest_risk.risk_level == CapitalizedInterestRiskEnum.POTENTIALLY_MATERIAL for iy in assessment.interest_component_assessment):
                overall_cap_risk = CapitalizedInterestRiskEnum.POTENTIALLY_MATERIAL
            else:
                overall_cap_risk = CapitalizedInterestRiskEnum.LOW_RISK

            # Debt overall status (latest comparable year)
            latest_debt_st = assessment.interest_component_assessment[0].debt_status if assessment.interest_component_assessment else DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED

            # Interest semantics status
            if any(iy.interest_semantics_status == InterestExpenseSemanticsEnum.INTEREST_EXPENSE_INCOMPLETE for iy in assessment.interest_component_assessment):
                overall_semantics_st = InterestExpenseSemanticsEnum.INTEREST_EXPENSE_INCOMPLETE
            elif any(iy.interest_semantics_status == InterestExpenseSemanticsEnum.INTEREST_EXPENSE_WRONG_CONCEPT for iy in assessment.interest_component_assessment):
                overall_semantics_st = InterestExpenseSemanticsEnum.INTEREST_EXPENSE_WRONG_CONCEPT
            elif any(iy.interest_semantics_status == InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS for iy in assessment.interest_component_assessment):
                overall_semantics_st = InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS
            else:
                overall_semantics_st = InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED

            summaries.append(TickerCoverageSummary(
                ticker=ticker,
                cik=contract.lineage.cik,
                evaluable=True,
                upstream_run_id=ticker_run_id,
                artifact_reference=series_path,
                artifact_content_hash=contract.artifact_content_hash,
                source_dataset_hash=contract.lineage.source_dataset_hash,
                identity_status=IdentityValidationStatusEnum.IDENTITY_VERIFIED.value,
                assessment_status="ASSESSED",
                ineligibility_cause=None,
                invalid_reason=None,
                declared_ticker=contract.lineage.ticker,
                actual_entity_ticker=ticker,
                declared_or_used_cik=contract.lineage.cik,
                comparable_years_count=len(assessment.comparable_years),
                accrual_calculable_years_count=acc_years,
                cash_calculable_years_count=cash_years,
                median_expense_vs_paid_delta_pct=median_delta_pct,
                max_absolute_expense_vs_paid_delta=max_abs_delta,
                material_divergence_years_count=material_count,
                persistent_direction=dir_enum,
                material_divergence_threshold_pct=10.0,
                capitalized_interest_overall_risk=overall_cap_risk,
                debt_overall_status=latest_debt_st,
                interest_semantics_status=overall_semantics_st,
                recommendation_status=assessment.recommendation_status,
                recommended_method=assessment.recommended_method.value if assessment.recommended_method else None,
                notes=assessment.blocking_reasons,
            ))

        # Compute aggregate universe statistics
        universe_medians = [s.median_expense_vs_paid_delta_pct for s in summaries if s.median_expense_vs_paid_delta_pct is not None]
        median_univ_div = float(statistics.median(universe_medians)) if universe_medians else None
        cos_with_material_div = [s.ticker for s in summaries if s.material_divergence_years_count > 0]
        cos_with_cap_risk = [s.ticker for s in summaries if s.capitalized_interest_overall_risk != CapitalizedInterestRiskEnum.LOW_RISK]

        report = HistoricalFcffCoverageReport(
            report_version="1.0.0",
            upstream_run_id=report_upstream_run_id,
            aggregate_input_mode=aggregate_input_mode,
            upstream_runs_used=runs_used,
            total_tickers_requested=len(tickers),
            evaluable_tickers_count=evaluable_count,
            non_evaluable_tickers_count=non_evaluable_count,
            invalid_identity_tickers_count=len(invalid_identity_tickers),
            invalid_identity_tickers=invalid_identity_tickers,
            missing_artifact_tickers_count=len(missing_artifact_tickers),
            missing_artifact_tickers=missing_artifact_tickers,
            accrual_supported_tickers=accrual_supp,
            cash_supported_tickers=cash_supp,
            both_supported_tickers=both_supp,
            insufficient_coverage_tickers=insufficient_supp,
            median_universe_interest_divergence_pct=median_univ_div,
            companies_with_material_interest_divergence=cos_with_material_div,
            companies_with_capitalized_interest_risk=cos_with_cap_risk,
            nopat_method_status="UNSUPPORTED_MISSING_WORKING_CAPITAL",
            ticker_summaries=summaries,
            overall_methodological_conclusion=(
                f"Audited {evaluable_count}/{len(tickers)} tickers. "
                f"Mode: {aggregate_input_mode} ({', '.join(runs_used)}). "
                f"Valid and evaluated: {evaluable_count}. Invalid identity: {len(invalid_identity_tickers)} ({', '.join(invalid_identity_tickers)}). "
                f"Missing artifacts: {len(missing_artifact_tickers)}. "
                f"Both interest variants supported for {len(both_supp)} tickers; "
                f"Accrual supported for {len(accrual_supp)}; Cash supported for {len(cash_supp)}; "
                f"Insufficient coverage, unreliable tax data, or unresolved interest for {len(insufficient_supp)}. "
                f"Universe median interest divergence: {f'{median_univ_div:.2f}%' if median_univ_div is not None else 'N/A'}. "
                f"Companies with material interest divergence (>=10%): {len(cos_with_material_div)} ({', '.join(cos_with_material_div)}). "
                f"Companies with potential capitalized interest risk: {len(cos_with_cap_risk)} ({', '.join(cos_with_cap_risk)}). "
                "NOPAT method is uniformly UNSUPPORTED due to missing canonical working capital."
            ),
        )

        return assessments, report
