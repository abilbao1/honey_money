import os
import uuid
from datetime import datetime, date, timezone
from typing import List, Optional, Dict, Any

from src.engine.contracts.enums import AvailabilityStatusEnum
from src.engine.contracts.historical_consumption import (
    HistoricalFinancialSeriesInput,
    HistoricalYearInput,
)
from src.engine.contracts.fcff_assessment import (
    HistoricalFcffMethodologyAssessment,
    TaxRateClassificationEnum,
    DebtAndInterestStatusEnum,
    InterestExpenseSemanticsEnum,
    CapitalizedInterestRiskEnum,
)
from src.engine.contracts.historical_fcff import (
    HistoricalFcffPolicy,
    HistoricalFcffYear,
    HistoricalFcffSeries,
    FcffComponentLineage,
    FcffMethodEnum,
    ProductionFcffStatusEnum,
    ProductionTaxRateSourceEnum,
    FcffConfidenceEnum,
    SeriesStatusEnum,
    SeriesConfidenceEnum,
    ValuationEligibilityEnum,
)

class HistoricalFcffBuilder:
    """
    Builder responsible for constructing productive, audited HistoricalFcffSeries
    strictly from validated historical contracts and Phase 2B.1 methodology assessments.
    """

    def __init__(self, policy: Optional[HistoricalFcffPolicy] = None):
        self.policy = policy or HistoricalFcffPolicy()
        self.policy_hash = self.policy.compute_policy_hash()

    def build_series(
        self,
        contract: HistoricalFinancialSeriesInput,
        assessment: HistoricalFcffMethodologyAssessment,
        upstream_artifact_reference: str = "",
    ) -> HistoricalFcffSeries:
        blocking_issues: List[str] = []

        # 1. Validate contract, assessment, and policy integrity
        ticker = contract.lineage.ticker
        cik = contract.lineage.cik
        upstream_run_id = contract.lineage.upstream_run_id
        contract_hash = contract.artifact_content_hash

        if assessment.ticker != ticker:
            blocking_issues.append(f"Ticker mismatch: contract '{ticker}' vs assessment '{assessment.ticker}'.")
        if assessment.cik != cik:
            blocking_issues.append(f"CIK mismatch: contract '{cik}' vs assessment '{assessment.cik}'.")
        if assessment.upstream_run_id != upstream_run_id:
            blocking_issues.append(f"Run ID mismatch: contract '{upstream_run_id}' vs assessment '{assessment.upstream_run_id}'.")
        if assessment.artifact_content_hash != contract_hash:
            blocking_issues.append(f"Artifact hash mismatch: contract '{contract_hash}' vs assessment '{assessment.artifact_content_hash}'.")

        # Assessment status and version
        assessment_status_val = getattr(assessment, "assessment_status", None)
        # Check if assessment status is COMPLETED
        if assessment_status_val and str(assessment_status_val).upper() not in ("COMPLETED", "ASSESSMENTSTATUSENUM.COMPLETED"):
            blocking_issues.append(f"Assessment status is '{assessment_status_val}', expected COMPLETED.")

        # Identity status
        identity_status_val = getattr(assessment, "identity_status", "IDENTITY_VERIFIED")
        if str(identity_status_val).upper() not in ("IDENTITY_VERIFIED", "IDENTITYVERIFICATIONSTATUSENUM.IDENTITY_VERIFIED"):
            blocking_issues.append(f"Identity status is '{identity_status_val}', expected IDENTITY_VERIFIED.")

        # Assessment version
        if assessment.assessment_version != "1.0.0":
            blocking_issues.append(f"Assessment version '{assessment.assessment_version}' does not match expected '1.0.0'.")

        if blocking_issues:
            return HistoricalFcffSeries(
                ticker=ticker,
                cik=cik,
                upstream_run_id=upstream_run_id,
                upstream_artifact_reference=upstream_artifact_reference,
                upstream_artifact_hash=contract_hash or "",
                methodology_version=self.policy.methodology_version,
                policy_version=self.policy.policy_version,
                policy_hash=self.policy_hash,
                years=[],
                calculated_years=[],
                non_calculated_years=[],
                non_comparable_years=[],
                series_status=SeriesStatusEnum.INVALID,
                series_confidence=SeriesConfidenceEnum.INSUFFICIENT,
                valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
                blocking_issues=blocking_issues,
                generated_at=datetime.now(timezone.utc).isoformat(),
            )

        # 2. Index assessment components by fiscal year
        interest_by_year: Dict[int, Any] = {}
        for iy in assessment.interest_component_assessment:
            interest_by_year[iy.fiscal_year] = iy

        tax_by_year: Dict[int, Any] = {}
        for ty in assessment.tax_component_assessment:
            tax_by_year[ty.fiscal_year] = ty

        # 3. Build each year
        built_years: List[HistoricalFcffYear] = []

        for y_input in contract.annual_periods:
            built_year = self._build_year(
                y_input=y_input,
                interest_assessment=interest_by_year.get(y_input.fiscal_year),
                tax_assessment=tax_by_year.get(y_input.fiscal_year),
                upstream_artifact_hash=contract_hash or "",
            )
            built_years.append(built_year)

        # Sort years by fiscal_year
        built_years.sort(key=lambda y: y.fiscal_year)

        # 4. Partition years
        calculated_years = [y.fiscal_year for y in built_years if y.production_status == ProductionFcffStatusEnum.CALCULATED]
        non_comparable_years = [y.fiscal_year for y in built_years if y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_NON_COMPARABLE_PERIOD]
        non_calculated_years = [
            y.fiscal_year for y in built_years 
            if y.production_status != ProductionFcffStatusEnum.CALCULATED 
            and y.production_status != ProductionFcffStatusEnum.NOT_CALCULATED_NON_COMPARABLE_PERIOD
        ]

        # 5. Evaluate series status and confidence
        if len(calculated_years) >= self.policy.minimum_calculated_years:
            if len(non_calculated_years) == 0:
                series_status = SeriesStatusEnum.AVAILABLE
            else:
                series_status = SeriesStatusEnum.PARTIAL
        else:
            series_status = SeriesStatusEnum.INSUFFICIENT_DATA

        if len(calculated_years) >= self.policy.minimum_calculated_years:
            calculated_confidences = [y.confidence for y in built_years if y.production_status == ProductionFcffStatusEnum.CALCULATED]
            if all(c == FcffConfidenceEnum.HIGH for c in calculated_confidences):
                series_confidence = SeriesConfidenceEnum.HIGH
            else:
                series_confidence = SeriesConfidenceEnum.MEDIUM
        else:
            series_confidence = SeriesConfidenceEnum.INSUFFICIENT

        series = HistoricalFcffSeries(
            ticker=ticker,
            cik=cik,
            upstream_run_id=upstream_run_id,
            upstream_artifact_reference=upstream_artifact_reference,
            upstream_artifact_hash=contract_hash or "",
            methodology_version=self.policy.methodology_version,
            policy_version=self.policy.policy_version,
            policy_hash=self.policy_hash,
            years=built_years,
            calculated_years=calculated_years,
            non_calculated_years=non_calculated_years,
            non_comparable_years=non_comparable_years,
            series_status=series_status,
            series_confidence=series_confidence,
            valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
            blocking_issues=[],
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

        # Set canonical content hash
        series.artifact_content_hash = series.compute_canonical_content_hash()
        return series

    def _build_year(
        self,
        y_input: HistoricalYearInput,
        interest_assessment: Optional[Any],
        tax_assessment: Optional[Any],
        upstream_artifact_hash: str,
    ) -> HistoricalFcffYear:
        fy = y_input.fiscal_year
        blocking_reasons: List[str] = []
        quality_flags: List[str] = list(y_input.quality_flags or [])
        confidence_reasons: List[str] = []

        # Parse period dates
        period_start: Optional[date] = None
        period_end: Optional[date] = None
        if y_input.period_start_date:
            try:
                period_start = date.fromisoformat(y_input.period_start_date[:10])
            except ValueError:
                period_start = None
        if y_input.period_end_date:
            try:
                period_end = date.fromisoformat(y_input.period_end_date[:10])
            except ValueError:
                period_end = None

        # Check comparability
        if y_input.comparability_status != "COMPARABLE" or y_input.structural_break_flags:
            blocking_reasons.append(f"Period is non-comparable (status: {y_input.comparability_status}, break flags: {y_input.structural_break_flags}).")
            return HistoricalFcffYear(
                fiscal_year=fy,
                period_start=period_start,
                period_end=period_end,
                fcff_method=None,
                production_status=ProductionFcffStatusEnum.NOT_CALCULATED_NON_COMPARABLE_PERIOD,
                operating_cash_flow=None,
                eligible_interest_expense=None,
                interest_adjustment=None,
                applied_tax_rate=None,
                tax_rate_source=None,
                capex=None,
                historical_fcff=None,
                confidence=None,
                confidence_reasons=[],
                interest_semantics_status=InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS,
                debt_and_interest_status=DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED,
                capitalized_interest_risk=CapitalizedInterestRiskEnum.UNRESOLVED,
                component_lineage=FcffComponentLineage(),
                upstream_artifact_hash=upstream_artifact_hash,
                methodology_version=self.policy.methodology_version,
                quality_flags=quality_flags,
                blocking_reasons=blocking_reasons,
            )

        # Extract CFO & CapEx
        cfo_obs = y_input.metrics.get("cfo")
        capex_obs = y_input.metrics.get("capex")

        cfo_val: Optional[float] = None
        if cfo_obs and cfo_obs.availability_status in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO):
            cfo_val = cfo_obs.value

        capex_val: Optional[float] = None
        if capex_obs and capex_obs.availability_status in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO):
            capex_val = capex_obs.value

        if cfo_val is None:
            blocking_reasons.append("Operating cash flow (CFO) is missing or unconsumable.")
        if capex_val is None:
            blocking_reasons.append("Capital expenditures (CapEx) is missing or unconsumable.")

        # CapEx unresolved check
        if capex_obs and capex_obs.availability_status == AvailabilityStatusEnum.UNRESOLVED:
            return HistoricalFcffYear(
                fiscal_year=fy,
                period_start=period_start,
                period_end=period_end,
                fcff_method=None,
                production_status=ProductionFcffStatusEnum.NOT_CALCULATED_UNRESOLVED_CAPEX,
                operating_cash_flow=None,
                eligible_interest_expense=None,
                interest_adjustment=None,
                applied_tax_rate=None,
                tax_rate_source=None,
                capex=None,
                historical_fcff=None,
                confidence=None,
                confidence_reasons=[],
                interest_semantics_status=InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS,
                debt_and_interest_status=DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED,
                capitalized_interest_risk=CapitalizedInterestRiskEnum.UNRESOLVED,
                component_lineage=FcffComponentLineage(),
                upstream_artifact_hash=upstream_artifact_hash,
                methodology_version=self.policy.methodology_version,
                quality_flags=quality_flags,
                blocking_reasons=["CapEx observation is marked UNRESOLVED in upstream contract."],
            )

        # Semantics & Debt Assessment
        interest_semantics = InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS
        debt_status = DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED
        cap_risk = CapitalizedInterestRiskEnum.UNRESOLVED
        gross_delta_pct: Optional[float] = None

        if interest_assessment:
            interest_semantics = interest_assessment.interest_semantics_status
            debt_status = interest_assessment.debt_status
            if interest_assessment.capitalized_interest_risk:
                cap_risk = interest_assessment.capitalized_interest_risk.risk_level
            gross_delta_pct = interest_assessment.gross_interest_delta_pct

        # Check interest blocking semantics
        is_interest_blocked = False
        interest_block_reason = ""

        if debt_status == DebtAndInterestStatusEnum.NO_DEBT_CONFIRMED:
            fcff_method = FcffMethodEnum.NO_DEBT_UNADJUSTED_CFO
            eligible_interest = 0.0
            interest_adj = 0.0
        elif interest_semantics == InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED:
            fcff_method = FcffMethodEnum.ACCRUAL_INTEREST_ADJUSTED
            eligible_interest = interest_assessment.interest_expense if interest_assessment else None
            if eligible_interest is None:
                is_interest_blocked = True
                interest_block_reason = "Interest expense is NOT_REPORTED."
        elif interest_semantics in (
            InterestExpenseSemanticsEnum.INTEREST_EXPENSE_INCOMPLETE,
            InterestExpenseSemanticsEnum.INTEREST_EXPENSE_WRONG_CONCEPT,
            InterestExpenseSemanticsEnum.UNRESOLVED_INTEREST_SEMANTICS,
        ):
            is_interest_blocked = True
            interest_block_reason = f"Interest expense semantics blocked: {interest_semantics.value}."
        elif debt_status in (DebtAndInterestStatusEnum.DEBT_STATUS_UNRESOLVED, DebtAndInterestStatusEnum.DEBT_PRESENT_INTEREST_MISSING):
            is_interest_blocked = True
            interest_block_reason = f"Debt status blocked: {debt_status.value} (debt unresolved or interest missing)."
        else:
            is_interest_blocked = True
            interest_block_reason = f"Unresolved interest semantics ({interest_semantics.value})."

        # Build Lineage
        pretax_obs = y_input.metrics.get("pretax_income")
        tax_exp_obs = y_input.metrics.get("income_tax_expense")
        int_exp_obs = y_input.metrics.get("interest_expense")

        cfo_obs_id = f"cfo:{cfo_obs.accession_number}" if (cfo_obs and cfo_obs.accession_number) else None
        capex_obs_id = f"capex:{capex_obs.accession_number}" if (capex_obs and capex_obs.accession_number) else None
        int_obs_id = f"interest_expense:{int_exp_obs.accession_number}" if (int_exp_obs and int_exp_obs.accession_number) else None
        pretax_obs_id = f"pretax_income:{pretax_obs.accession_number}" if (pretax_obs and pretax_obs.accession_number) else None
        tax_obs_id = f"income_tax_expense:{tax_exp_obs.accession_number}" if (tax_exp_obs and tax_exp_obs.accession_number) else None

        zero_debt_refs: List[str] = []
        if debt_status == DebtAndInterestStatusEnum.NO_DEBT_CONFIRMED:
            debt_obs = y_input.metrics.get("total_debt")
            if debt_obs and debt_obs.accession_number:
                zero_debt_refs.append(f"total_debt:{debt_obs.accession_number}")
            else:
                zero_debt_refs.append(f"no_debt_confirmed:fy_{fy}")

        lineage = FcffComponentLineage(
            operating_cash_flow_observation_id=cfo_obs_id,
            capex_observation_id=capex_obs_id,
            interest_expense_observation_id=int_obs_id,
            pretax_income_observation_id=pretax_obs_id,
            income_tax_expense_observation_id=tax_obs_id,
            zero_debt_confirmation_refs=zero_debt_refs,
        )

        # Check if interest is blocked
        if is_interest_blocked:
            blocking_reasons.append(interest_block_reason)
            return HistoricalFcffYear(
                fiscal_year=fy,
                period_start=period_start,
                period_end=period_end,
                fcff_method=None,
                production_status=ProductionFcffStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST,
                operating_cash_flow=None,
                eligible_interest_expense=None,
                interest_adjustment=None,
                applied_tax_rate=None,
                tax_rate_source=None,
                capex=None,
                historical_fcff=None,
                confidence=None,
                confidence_reasons=[],
                interest_semantics_status=interest_semantics,
                debt_and_interest_status=debt_status,
                capitalized_interest_risk=cap_risk,
                component_lineage=lineage,
                upstream_artifact_hash=upstream_artifact_hash,
                methodology_version=self.policy.methodology_version,
                quality_flags=quality_flags,
                blocking_reasons=blocking_reasons,
            )

        # If missing basic CFO or CapEx
        if cfo_val is None or capex_val is None:
            return HistoricalFcffYear(
                fiscal_year=fy,
                period_start=period_start,
                period_end=period_end,
                fcff_method=None,
                production_status=ProductionFcffStatusEnum.NOT_CALCULATED_MISSING_COMPONENT,
                operating_cash_flow=None,
                eligible_interest_expense=None,
                interest_adjustment=None,
                applied_tax_rate=None,
                tax_rate_source=None,
                capex=None,
                historical_fcff=None,
                confidence=None,
                confidence_reasons=[],
                interest_semantics_status=interest_semantics,
                debt_and_interest_status=debt_status,
                capitalized_interest_risk=cap_risk,
                component_lineage=lineage,
                upstream_artifact_hash=upstream_artifact_hash,
                methodology_version=self.policy.methodology_version,
                quality_flags=quality_flags,
                blocking_reasons=blocking_reasons,
            )

        # Route Method: NO_DEBT_UNADJUSTED_CFO vs ACCRUAL_INTEREST_ADJUSTED
        if debt_status == DebtAndInterestStatusEnum.NO_DEBT_CONFIRMED:
            fcff_method = FcffMethodEnum.NO_DEBT_UNADJUSTED_CFO
            eligible_interest = 0.0
            interest_adj = 0.0
            applied_tax_rate = None
            tax_rate_source = None
            fcff_val = cfo_val - abs(capex_val)

            # Confidence for NO_DEBT
            if cap_risk == CapitalizedInterestRiskEnum.LOW_RISK:
                confidence = FcffConfidenceEnum.HIGH
                confidence_reasons.append("Confirmed no-debt and low capitalized interest risk.")
            else:
                confidence = FcffConfidenceEnum.MEDIUM
                confidence_reasons.append(f"Confirmed no-debt with capitalized interest risk: {cap_risk.value}.")

            return HistoricalFcffYear(
                fiscal_year=fy,
                period_start=period_start,
                period_end=period_end,
                fcff_method=fcff_method,
                production_status=ProductionFcffStatusEnum.CALCULATED,
                operating_cash_flow=cfo_val,
                eligible_interest_expense=eligible_interest,
                interest_adjustment=interest_adj,
                applied_tax_rate=applied_tax_rate,
                tax_rate_source=tax_rate_source,
                capex=capex_val,
                historical_fcff=fcff_val,
                confidence=confidence,
                confidence_reasons=confidence_reasons,
                interest_semantics_status=interest_semantics,
                debt_and_interest_status=debt_status,
                capitalized_interest_risk=cap_risk,
                component_lineage=lineage,
                upstream_artifact_hash=upstream_artifact_hash,
                methodology_version=self.policy.methodology_version,
                quality_flags=quality_flags,
                blocking_reasons=[],
            )

        # Method: ACCRUAL_INTEREST_ADJUSTED
        fcff_method = FcffMethodEnum.ACCRUAL_INTEREST_ADJUSTED
        eligible_interest = interest_assessment.interest_expense if interest_assessment else None
        if eligible_interest is None:
            return HistoricalFcffYear(
                fiscal_year=fy,
                period_start=period_start,
                period_end=period_end,
                fcff_method=None,
                production_status=ProductionFcffStatusEnum.NOT_CALCULATED_MISSING_COMPONENT,
                operating_cash_flow=None,
                eligible_interest_expense=None,
                interest_adjustment=None,
                applied_tax_rate=None,
                tax_rate_source=None,
                capex=None,
                historical_fcff=None,
                confidence=None,
                confidence_reasons=[],
                interest_semantics_status=interest_semantics,
                debt_and_interest_status=debt_status,
                capitalized_interest_risk=cap_risk,
                component_lineage=lineage,
                upstream_artifact_hash=upstream_artifact_hash,
                methodology_version=self.policy.methodology_version,
                quality_flags=quality_flags,
                blocking_reasons=["Eligible interest expense is missing."],
            )

        # Validate Tax Rate
        tax_classification = getattr(tax_assessment, "reported_tax_rate_status", None) if tax_assessment else None
        rep_rate = getattr(tax_assessment, "reported_effective_tax_rate", None) if tax_assessment else None

        # Check usability rules from policy
        is_tax_usable = (
            tax_classification == TaxRateClassificationEnum.USABLE
            and rep_rate is not None
            and 0.0 <= rep_rate <= self.policy.maximum_usable_tax_rate
        )

        if not is_tax_usable:
            reason = f"Unusable reported tax rate ({tax_classification.value if tax_classification else 'MISSING_TAX_ASSESSMENT'})."
            return HistoricalFcffYear(
                fiscal_year=fy,
                period_start=period_start,
                period_end=period_end,
                fcff_method=None,
                production_status=ProductionFcffStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE,
                operating_cash_flow=None,
                eligible_interest_expense=None,
                interest_adjustment=None,
                applied_tax_rate=None,
                tax_rate_source=None,
                capex=None,
                historical_fcff=None,
                confidence=None,
                confidence_reasons=[],
                interest_semantics_status=interest_semantics,
                debt_and_interest_status=debt_status,
                capitalized_interest_risk=cap_risk,
                component_lineage=lineage,
                upstream_artifact_hash=upstream_artifact_hash,
                methodology_version=self.policy.methodology_version,
                quality_flags=quality_flags,
                blocking_reasons=[reason],
            )

        applied_tax_rate = rep_rate
        tax_rate_source = ProductionTaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE
        interest_adj = eligible_interest * (1.0 - applied_tax_rate)
        fcff_val = cfo_val + interest_adj - abs(capex_val)

        # Evaluate Confidence
        is_material_divergence = (
            gross_delta_pct is not None
            and abs(gross_delta_pct) >= (self.policy.material_interest_divergence_threshold * 100)
        )

        if cap_risk == CapitalizedInterestRiskEnum.LOW_RISK and not is_material_divergence:
            confidence = FcffConfidenceEnum.HIGH
            confidence_reasons.append("Complete components, reconciled interest, usable tax rate, low cap interest risk, non-material delta.")
        else:
            confidence = FcffConfidenceEnum.MEDIUM
            if cap_risk != CapitalizedInterestRiskEnum.LOW_RISK:
                confidence_reasons.append(f"Capitalized interest risk: {cap_risk.value}.")
            if is_material_divergence:
                confidence_reasons.append(f"Material gross vs paid interest divergence ({gross_delta_pct:.2f}% >= {self.policy.material_interest_divergence_threshold*100:.1f}%).")

        return HistoricalFcffYear(
            fiscal_year=fy,
            period_start=period_start,
            period_end=period_end,
            fcff_method=fcff_method,
            production_status=ProductionFcffStatusEnum.CALCULATED,
            operating_cash_flow=cfo_val,
            eligible_interest_expense=eligible_interest,
            interest_adjustment=interest_adj,
            applied_tax_rate=applied_tax_rate,
            tax_rate_source=tax_rate_source,
            capex=capex_val,
            historical_fcff=fcff_val,
            confidence=confidence,
            confidence_reasons=confidence_reasons,
            interest_semantics_status=interest_semantics,
            debt_and_interest_status=debt_status,
            capitalized_interest_risk=cap_risk,
            component_lineage=lineage,
            upstream_artifact_hash=upstream_artifact_hash,
            methodology_version=self.policy.methodology_version,
            quality_flags=quality_flags,
            blocking_reasons=[],
        )

    def save_series(self, series: HistoricalFcffSeries, output_dir: str) -> str:
        """
        Atomically saves HistoricalFcffSeries to output_dir/historical_fcff_series.json
        """
        # Ensure canonical content hash is set
        canonical_hash = series.compute_canonical_content_hash()
        series.artifact_content_hash = canonical_hash

        os.makedirs(output_dir, exist_ok=True)
        target_file = os.path.join(output_dir, "historical_fcff_series.json")
        temp_file = os.path.join(output_dir, f"historical_fcff_series.tmp.{uuid.uuid4().hex}.json")

        json_str = series.model_dump_json(indent=2)
        with open(temp_file, "w", encoding="utf-8") as f:
            f.write(json_str)

        os.replace(temp_file, target_file)
        return target_file
