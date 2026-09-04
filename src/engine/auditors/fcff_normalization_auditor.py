import os
import math
import numpy as np
from datetime import datetime, timezone
from typing import List, Dict, Optional, Tuple, Any

from src.engine.contracts.enums import AvailabilityStatusEnum
from src.engine.contracts.historical_consumption import (
    HistoricalFinancialSeriesInput,
    HistoricalYearInput,
)
from src.engine.contracts.historical_fcff import (
    HistoricalFcffSeries,
    HistoricalFcffYear,
    ProductionFcffStatusEnum,
    ValuationEligibilityEnum,
)
from src.engine.security_master import SecurityMaster
from src.engine.contracts.fcff_normalization_assessment import (
    EconomicBehaviorClassificationEnum,
    BehaviorConfidenceEnum,
    NormalizationMethodEnum,
    NormalizationCalculationStatusEnum,
    StructuralBreakStatusEnum,
    OutlierDetectionMethodEnum,
    ObservationScopeEnum,
    RecommendationConfidenceEnum,
    FcffNormalizationRecommendationEnum,
    CyclePhaseEnum,
    AcquisitionReportingStatusEnum,
    SensitivityLevelEnum,
    FcffNormalizationDiagnosticPolicy,
    CyclePhaseAssessment,
    BehaviorClassificationEvidence,
    OutlierAssessment,
    StructuralBreakAssessment,
    RevenueReference,
    RevenueReferenceTypeEnum,
    NormalizationCandidate,
    CandidateSensitivityAssessment,
    FcffBehaviorSignals,
    HistoricalFcffBehaviorAssessment,
    FcffNormalizationMethodAssessment,
    AlignmentStatusEnum,
    TickerNormalizationAssessmentStatusEnum,
    TemporalPeriodReconciliation,
    SourceSeriesReconciliation,
    SourceSeriesReconciliationSummary,
    SourceReconciliationStatusEnum,
    MethodologicalValidityStatusEnum,
    BehaviorAssessmentStatusEnum,
    SelectionBiasStatusEnum,
    ExtremeObservationClassificationEnum,
    MissingnessPatternEnum,
    ExcludedYearsMaterialityEnum,
    CyclePhaseCoverageEnum,
    NormalizationStatusEnum,
    NormalizationCandidateStatusEnum,
    ExtremeObservation,
)

class FcffNormalizationMethodologyAuditor:
    """
    Auditor responsible for:
    1. Auditing historical FCFF behavior and cyclicality/stability/structural breaks.
    2. Computing diagnostic candidate normalized FCFF values across 5 authorized methods.
    3. Evaluating sensitivity and issuing a methodological recommendation.
    """

    def __init__(self, policy: Optional[FcffNormalizationDiagnosticPolicy] = None):
        self.policy = policy or FcffNormalizationDiagnosticPolicy()
        self.policy_hash = self.policy.compute_policy_hash()

    def audit_ticker(
        self,
        series: HistoricalFcffSeries,
        contract: HistoricalFinancialSeriesInput,
        prior_hypothesis: str = "UNSPECIFIED",
        expected_legal_name: Optional[str] = None,
    ) -> FcffNormalizationMethodAssessment:
        limitations: List[str] = []

        # 0. Legal identity verification via SecurityMaster
        canonical_ident = SecurityMaster.lookup_by_ticker(series.ticker)
        if not canonical_ident:
            raise ValueError(f"ERR_NORMALIZATION_ENTITY_IDENTITY_MISMATCH: Ticker '{series.ticker}' not found in SecurityMaster.")
        if canonical_ident.canonical_cik != series.cik:
            raise ValueError(
                f"ERR_NORMALIZATION_ENTITY_IDENTITY_MISMATCH: CIK mismatch for {series.ticker}: "
                f"SecurityMaster '{canonical_ident.canonical_cik}' vs series '{series.cik}'."
            )
        if expected_legal_name and canonical_ident.canonical_entity_name != expected_legal_name:
            raise ValueError(
                f"ERR_NORMALIZATION_ENTITY_IDENTITY_MISMATCH: Legal name mismatch for {series.ticker}: "
                f"SecurityMaster '{canonical_ident.canonical_entity_name}' vs expected '{expected_legal_name}'."
            )
        legal_name = canonical_ident.canonical_entity_name

        # 1. Integrity validations
        if series.ticker != contract.lineage.ticker:
            raise ValueError(f"Ticker mismatch: series '{series.ticker}' vs contract '{contract.lineage.ticker}'.")
        if series.cik != contract.lineage.cik:
            raise ValueError(f"CIK mismatch: series '{series.cik}' vs contract '{contract.lineage.cik}'.")
        if series.upstream_artifact_hash != contract.artifact_content_hash:
            raise ValueError(f"Artifact hash mismatch: series '{series.upstream_artifact_hash}' vs contract '{contract.artifact_content_hash}'.")
        if series.valuation_eligibility != ValuationEligibilityEnum.NOT_AUTHORIZED:
            raise ValueError(f"Violation: series.valuation_eligibility must be NOT_AUTHORIZED, got {series.valuation_eligibility}.")

        # Check minimum observations
        calculated_years_list = sorted(list(series.calculated_years))
        if len(calculated_years_list) < self.policy.minimum_observations:
            raise ValueError(
                f"Ticker {series.ticker} has {len(calculated_years_list)} calculated years, minimum required is {self.policy.minimum_observations}."
            )

        # 2. Match series years with contract annual periods using CANONICAL TEMPORAL KEY:
        # (fiscal_year, period_start, period_end). Check duplicate temporal keys and multiple periods.
        contract_periods_by_temporal_key: Dict[Tuple[int, str, str], HistoricalYearInput] = {}
        contract_periods_by_fy: Dict[int, List[HistoricalYearInput]] = {}

        for p in contract.annual_periods:
            p_start = str(p.period_start_date) if p.period_start_date else ""
            p_end = str(p.period_end_date) if p.period_end_date else ""
            t_key = (p.fiscal_year, p_start, p_end)
            if t_key in contract_periods_by_temporal_key:
                raise ValueError(f"DUPLICATE_TEMPORAL_KEY: Upstream contract contains duplicate period with key {t_key}.")
            contract_periods_by_temporal_key[t_key] = p
            contract_periods_by_fy.setdefault(p.fiscal_year, []).append(p)

        for fy, p_list in contract_periods_by_fy.items():
            if len(p_list) > 1:
                limitations.append(f"MULTIPLE_PERIODS_FOR_FISCAL_YEAR: Contract has {len(p_list)} periods for FY{fy}.")

        # Check duplicate temporal keys and multiple periods in series
        series_keys_seen = set()
        series_by_fy: Dict[int, List[HistoricalFcffYear]] = {}
        for y in series.years:
            p_start_s = str(y.period_start) if y.period_start else ""
            p_end_s = str(y.period_end) if y.period_end else ""
            s_key = (y.fiscal_year, p_start_s, p_end_s)
            if s_key in series_keys_seen:
                raise ValueError(f"DUPLICATE_TEMPORAL_KEY: Series contains duplicate period with key {s_key}.")
            series_keys_seen.add(s_key)
            series_by_fy.setdefault(y.fiscal_year, []).append(y)

        for fy, s_list in series_by_fy.items():
            if len(s_list) > 1:
                limitations.append(f"MULTIPLE_PERIODS_FOR_FISCAL_YEAR: Series has {len(s_list)} periods for FY{fy}.")

        reconciliation_table: List[SourceSeriesReconciliation] = []
        overall_alignment_status = AlignmentStatusEnum.EXACT_MATCH
        observations_data: List[Dict[str, Any]] = []

        for y in sorted(series.years, key=lambda yr: (yr.fiscal_year, str(yr.period_start), str(yr.period_end))):
            fy = y.fiscal_year
            p_start_series = str(y.period_start) if y.period_start else ""
            p_end_series = str(y.period_end) if y.period_end else ""
            temporal_key = (fy, p_start_series, p_end_series)

            fy_candidates = contract_periods_by_fy.get(fy, [])
            blocking_reasons_row: List[str] = []

            if len(fy_candidates) > 1:
                align_status = AlignmentStatusEnum.MULTIPLE_PERIODS_FOR_FISCAL_YEAR
                overall_alignment_status = align_status
                blocking_reasons_row.append(f"Multiple contract periods for FY{fy}.")
                limitations.append(f"MULTIPLE_PERIODS_FOR_FISCAL_YEAR: Contract has {len(fy_candidates)} periods for FY{fy}.")
                c_start = str(fy_candidates[0].period_start_date or "")
                c_end = str(fy_candidates[0].period_end_date or "")
                period = None
            elif temporal_key not in contract_periods_by_temporal_key:
                if not fy_candidates:
                    align_status = AlignmentStatusEnum.MISSING_IN_HISTORICAL_CONTRACT
                    blocking_reasons_row.append(f"FY{fy} missing from upstream contract.")
                else:
                    align_status = AlignmentStatusEnum.PERIOD_MISMATCH
                    c_p = fy_candidates[0]
                    c_start = str(c_p.period_start_date or "")
                    c_end = str(c_p.period_end_date or "")
                    blocking_reasons_row.append(f"Period dates mismatch: series ({p_start_series} to {p_end_series}) vs contract ({c_start} to {c_end}).")
                overall_alignment_status = align_status
                period = None
                c_start = str(fy_candidates[0].period_start_date or "") if fy_candidates else ""
                c_end = str(fy_candidates[0].period_end_date or "") if fy_candidates else ""
            else:
                period = contract_periods_by_temporal_key[temporal_key]
                c_start = str(period.period_start_date or "")
                c_end = str(period.period_end_date or "")
                align_status = AlignmentStatusEnum.EXACT_MATCH

            # Revenue extraction
            rev_val = None
            rev_obs_id = None
            acq_val = None
            acq_status = AvailabilityStatusEnum.NOT_REPORTED
            if period:
                rev_obs = period.metrics.get("revenue")
                if rev_obs and rev_obs.availability_status in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO):
                    rev_val = rev_obs.value
                    rev_obs_id = f"revenue:{rev_obs.accession_number}" if rev_obs.accession_number else f"revenue:fy_{fy}"
                acq_obs = period.metrics.get("acquisitions_cash_paid")
                if acq_obs and acq_obs.availability_status in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO):
                    acq_val = acq_obs.value
                if acq_obs:
                    acq_status = acq_obs.availability_status

            if y.production_status == ProductionFcffStatusEnum.CALCULATED:
                fcff_val = y.historical_fcff
                if fcff_val is None:
                    align_status = AlignmentStatusEnum.VALUE_MISMATCH
                    overall_alignment_status = align_status
                    blocking_reasons_row.append(f"FY{fy} marked CALCULATED but historical_fcff is None.")
                elif period is not None and (rev_val is None or rev_val <= 0):
                    align_status = AlignmentStatusEnum.VALUE_MISMATCH
                    overall_alignment_status = align_status
                    blocking_reasons_row.append(f"FY{fy} marked CALCULATED but revenue is missing or non-positive.")
                elif y.upstream_artifact_hash != contract.artifact_content_hash:
                    align_status = AlignmentStatusEnum.HASH_MISMATCH
                    overall_alignment_status = align_status
                    blocking_reasons_row.append(f"FY{fy} upstream_artifact_hash mismatch: '{y.upstream_artifact_hash}' != '{contract.artifact_content_hash}'.")

                if align_status == AlignmentStatusEnum.EXACT_MATCH:
                    margin = (fcff_val / rev_val) if (rev_val and rev_val > 0) else 0.0
                    observations_data.append({
                        "fiscal_year": fy,
                        "fcff": fcff_val,
                        "revenue": rev_val,
                        "margin": margin,
                        "confidence": y.confidence,
                        "revenue_obs_id": rev_obs_id,
                        "acquisitions_cash_paid": acq_val,
                        "acquisitions_status": acq_status,
                    })
                    phase3a_fcff = fcff_val
                else:
                    phase3a_fcff = None
            else:
                phase3a_fcff = None

            reconciliation_table.append(
                SourceSeriesReconciliation(
                    ticker=series.ticker,
                    cik=series.cik,
                    legal_name=legal_name,
                    fiscal_year=fy,
                    fcff_period_start=p_start_series,
                    fcff_period_end=p_end_series,
                    contract_period_start=c_start,
                    contract_period_end=c_end,
                    fcff_production_status=y.production_status.value,
                    phase2c_historical_fcff=y.historical_fcff,
                    phase3a_input_fcff=phase3a_fcff,
                    revenue=rev_val,
                    revenue_observation_id=rev_obs_id,
                    fcff_artifact_hash=series.artifact_content_hash or "",
                    historical_contract_hash=contract.artifact_content_hash,
                    alignment_status=align_status,
                    blocking_reasons=blocking_reasons_row,
                )
            )

        # Also verify if any period in contract is missing from series
        for t_k, p_c in contract_periods_by_temporal_key.items():
            if t_k not in series_keys_seen:
                fy_c, s_c, e_c = t_k
                align_status = AlignmentStatusEnum.MISSING_IN_FCFF_SERIES
                overall_alignment_status = align_status
                rev_c = p_c.metrics.get("revenue")
                rev_val_c = rev_c.value if (rev_c and rev_c.availability_status in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO)) else None
                rev_id_c = f"revenue:{rev_c.accession_number}" if (rev_c and rev_c.accession_number) else f"revenue:fy_{fy_c}"
                reconciliation_table.append(
                    SourceSeriesReconciliation(
                        ticker=series.ticker,
                        cik=series.cik,
                        legal_name=legal_name,
                        fiscal_year=fy_c,
                        fcff_period_start="",
                        fcff_period_end="",
                        contract_period_start=s_c,
                        contract_period_end=e_c,
                        fcff_production_status="MISSING_IN_SERIES",
                        phase2c_historical_fcff=None,
                        phase3a_input_fcff=None,
                        revenue=rev_val_c,
                        revenue_observation_id=rev_id_c,
                        fcff_artifact_hash=series.artifact_content_hash or "",
                        historical_contract_hash=contract.artifact_content_hash,
                        alignment_status=align_status,
                        blocking_reasons=[f"FY{fy_c} present in contract but missing from FCFF series."],
                    )
                )

        has_mismatch = any(r.alignment_status != AlignmentStatusEnum.EXACT_MATCH for r in reconciliation_table)
        if has_mismatch:
            mismatch_row = next(r for r in reconciliation_table if r.alignment_status != AlignmentStatusEnum.EXACT_MATCH)
            limitations.append(f"SOURCE_SERIES_LINEAGE_MISMATCH: Reconciliation status is {mismatch_row.alignment_status.value} for FY{mismatch_row.fiscal_year}.")
            if mismatch_row.blocking_reasons:
                limitations.extend(mismatch_row.blocking_reasons)

            empty_signals = FcffBehaviorSignals(
                calculated_years_count=0,
                calendar_span_years=0,
                missing_comparable_years=[],
                coverage_ratio=0.0,
                internal_gap_count=0,
                min_fcff=0.0,
                max_fcff=0.0,
                mean_fcff=0.0,
                median_fcff=0.0,
                std_fcff=0.0,
                mad_fcff=0.0,
                iqr_fcff=0.0,
                sign_flip_count=0,
                mean_fcff_margin=0.0,
                median_fcff_margin=0.0,
                margin_std=0.0,
            )
            empty_behavior = HistoricalFcffBehaviorAssessment(
                ticker=series.ticker,
                cik=series.cik,
                prior_hypothesis=prior_hypothesis,
                computed_classification=EconomicBehaviorClassificationEnum.INSUFFICIENT_EVIDENCE,
                classification_confidence=BehaviorConfidenceEnum.UNRESOLVED,
                classification_evidence=BehaviorClassificationEvidence(),
                signals=empty_signals,
                outliers=[],
                structural_break=StructuralBreakAssessment(
                    status=StructuralBreakStatusEnum.UNRESOLVED,
                    acquisition_status=AcquisitionReportingStatusEnum.ACQUISITION_DATA_UNRESOLVED,
                ),
            )
            blocked_sens = CandidateSensitivityAssessment(
                sensitivity_level=SensitivityLevelEnum.NOT_CALCULABLE,
                notes=["Reconciliation mismatch blocks candidate calculation."],
            )
            assessment_res = FcffNormalizationMethodAssessment(
                ticker=series.ticker,
                cik=series.cik,
                legal_name=legal_name,
                upstream_run_id=series.upstream_run_id,
                source_historical_contract_hash=contract.artifact_content_hash,
                source_historical_fcff_series_hash=series.artifact_content_hash or "",
                source_fcff_artifact_hash=series.artifact_content_hash or "",
                policy_version=self.policy.policy_version,
                policy_hash=self.policy_hash,
                normalization_policy_hash=self.policy_hash,
                assessment_status=TickerNormalizationAssessmentStatusEnum.INVALID,
                source_series_reconciliation_status=mismatch_row.alignment_status,
                source_reconciliation_status=SourceReconciliationStatusEnum.MISMATCH,
                methodological_validity_status=MethodologicalValidityStatusEnum.NOT_RELIABLE,
                normalization_status=NormalizationStatusEnum.BLOCKED_SOURCE_RECONCILIATION,
                valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
                selection_bias_status=SelectionBiasStatusEnum.INSUFFICIENT_EVIDENCE,
                reconciliation_table=reconciliation_table,
                preliminary_behavior_assessment=empty_behavior,
                behavior_assessment_status=BehaviorAssessmentStatusEnum.INSUFFICIENT_HISTORY,
                extreme_observations=[],
                candidates_all_observations=[],
                candidates_excluding_outliers=[],
                sensitivity_analysis=blocked_sens,
                recommended_method=None,
                recommended_value=None,
                recommendation=FcffNormalizationRecommendationEnum.INSUFFICIENT_EVIDENCE,
                recommendation_confidence=RecommendationConfidenceEnum.NOT_ASSESSED,
                limitations=limitations,
                assessed_at=datetime.now(timezone.utc).isoformat(),
            )
            assessment_res.artifact_content_hash = assessment_res.compute_canonical_content_hash()
            return assessment_res

        # Sort observations chronologically
        observations_data.sort(key=lambda d: d["fiscal_year"])

        # 3. Temporal Coverage & Internal Gaps
        min_fy = observations_data[0]["fiscal_year"]
        max_fy = observations_data[-1]["fiscal_year"]
        calendar_span = max_fy - min_fy + 1
        missing_years = [y for y in range(min_fy, max_fy + 1) if y not in calculated_years_list]
        internal_gap_count = len(missing_years)
        coverage_ratio = len(calculated_years_list) / calendar_span if calendar_span > 0 else 1.0

        # 4. Statistical Signals
        fcff_vals = [d["fcff"] for d in observations_data]
        rev_vals = [d["revenue"] for d in observations_data]
        margin_vals = [d["margin"] for d in observations_data]

        min_fcff = min(fcff_vals)
        max_fcff = max(fcff_vals)
        mean_fcff = float(np.mean(fcff_vals))
        median_fcff = float(np.median(fcff_vals))
        std_fcff = float(np.std(fcff_vals, ddof=1)) if len(fcff_vals) > 1 else 0.0

        # MAD
        mad_fcff = float(np.median([abs(x - median_fcff) for x in fcff_vals]))

        # IQR
        q75, q25 = np.percentile(fcff_vals, [75, 25])
        iqr_fcff = float(q75 - q25)

        # CV
        cv_fcff: Optional[float] = None
        if mean_fcff > self.policy.near_zero_mean_threshold:
            cv_fcff = std_fcff / mean_fcff

        # Relative MAD with robust economic denominator
        median_rev = float(np.median(rev_vals))
        median_margin = abs(median_fcff) / median_rev if median_rev > 0 else 0.0

        relative_mad: Optional[float] = None
        relative_mad_status = "CALCULATED"
        if median_margin <= self.policy.near_zero_median_margin_threshold or median_fcff <= 0:
            relative_mad = None
            relative_mad_status = "NOT_CALCULABLE_NEAR_ZERO_MEDIAN"
        else:
            relative_mad = mad_fcff / abs(median_fcff)

        # Sign flips
        sign_flip_count = 0
        for i in range(len(fcff_vals) - 1):
            if (fcff_vals[i] < 0 and fcff_vals[i+1] > 0) or (fcff_vals[i] > 0 and fcff_vals[i+1] < 0):
                sign_flip_count += 1

        # Margin statistics
        fcff_margin_by_year = {str(d["fiscal_year"]): d["margin"] for d in observations_data}
        mean_margin = float(np.mean(margin_vals))
        median_fcff_margin_val = float(np.median(margin_vals))
        margin_std = float(np.std(margin_vals, ddof=1)) if len(margin_vals) > 1 else 0.0

        # Revenue CAGR & Correlations
        rev_cagr: Optional[float] = None
        if observations_data[0]["revenue"] > 0 and (max_fy - min_fy) > 0:
            rev_cagr = (float((observations_data[-1]["revenue"] / observations_data[0]["revenue"]) ** (1.0 / (max_fy - min_fy))) - 1.0) * 100.0

        corr_rev_fcff: Optional[float] = None
        corr_rev_margin: Optional[float] = None
        if len(fcff_vals) >= 3 and std_fcff > 0 and float(np.std(rev_vals)) > 0:
            corr_rev_fcff = float(np.corrcoef(rev_vals, fcff_vals)[0, 1])
        if len(margin_vals) >= 3 and margin_std > 0 and float(np.std(rev_vals)) > 0:
            corr_rev_margin = float(np.corrcoef(rev_vals, margin_vals)[0, 1])

        # Distance of latest FCFF
        latest_fcff = fcff_vals[-1]
        dist_mean_pct: Optional[float] = None
        dist_median_pct: Optional[float] = None
        if abs(mean_fcff) > self.policy.near_zero_mean_threshold:
            dist_mean_pct = float((latest_fcff - mean_fcff) / abs(mean_fcff) * 100.0)
        if abs(median_fcff) > self.policy.near_zero_mean_threshold:
            dist_median_pct = float((latest_fcff - median_fcff) / abs(median_fcff) * 100.0)

        # High confidence ratio
        high_conf_count = sum(1 for d in observations_data if str(d["confidence"]).upper() in ("HIGH", "FCFFCONFIDENCEENUM.HIGH"))
        high_conf_ratio = high_conf_count / len(observations_data)

        # 5. Outlier Detection
        outliers: List[OutlierAssessment] = []
        n_obs = len(fcff_vals)

        iqr_outliers_set = set()
        if n_obs >= self.policy.minimum_observations_iqr and iqr_fcff > 0:
            iqr_lower = q25 - self.policy.outlier_iqr_multiplier * iqr_fcff
            iqr_upper = q75 + self.policy.outlier_iqr_multiplier * iqr_fcff
            for d in observations_data:
                v = d["fcff"]
                if v < iqr_lower or v > iqr_upper:
                    iqr_outliers_set.add(d["fiscal_year"])

        mad_outliers_set = set()
        if n_obs >= self.policy.minimum_observations_mad and mad_fcff > 0:
            for d in observations_data:
                v = d["fcff"]
                dev = abs(v - median_fcff)
                if dev > self.policy.outlier_mad_threshold * mad_fcff:
                    mad_outliers_set.add(d["fiscal_year"])

        all_outlier_years = sorted(list(iqr_outliers_set.union(mad_outliers_set)))
        extreme_observations: List[ExtremeObservation] = []
        for fy in all_outlier_years:
            d = next(item for item in observations_data if item["fiscal_year"] == fy)
            v = d["fcff"]
            in_iqr = fy in iqr_outliers_set
            in_mad = fy in mad_outliers_set

            if in_iqr and in_mad:
                det_method = OutlierDetectionMethodEnum.BOTH
            elif in_iqr:
                det_method = OutlierDetectionMethodEnum.IQR
            else:
                det_method = OutlierDetectionMethodEnum.MAD

            detection_conf = "LOW" if n_obs < 5 else "MEDIUM"

            # Effects
            vals_without = [x for x in fcff_vals if x != v]
            eff_mean = ((np.mean(vals_without) - mean_fcff) / abs(mean_fcff) * 100.0) if abs(mean_fcff) > 0 else None
            eff_median = ((np.median(vals_without) - median_fcff) / abs(median_fcff) * 100.0) if abs(median_fcff) > 0 else None

            outliers.append(
                OutlierAssessment(
                    fiscal_year=fy,
                    fcff_value=v,
                    detection_method=det_method,
                    threshold_applied=self.policy.outlier_iqr_multiplier if in_iqr else self.policy.outlier_mad_threshold,
                    deviation_metric=abs(v - median_fcff),
                    detection_confidence=detection_conf,
                    effect_on_mean_pct=float(eff_mean) if eff_mean is not None else None,
                    effect_on_median_pct=float(eff_median) if eff_median is not None else None,
                    exercise_confidence=str(d["confidence"]),
                    potential_cause="Historical volatility or cyclical inflection" if v < 0 else "Peak cyclical cash flow or expansion",
                )
            )

            # Rule: IQR or MAD only allow initially assigning STATISTICAL_OUTLIER or UNCLASSIFIED_EXTREME.
            # Never automatically CYCLICAL_EXTREME without cycle phase evidence.
            extreme_observations.append(
                ExtremeObservation(
                    fiscal_year=fy,
                    fcff_value=v,
                    classification=ExtremeObservationClassificationEnum.STATISTICAL_OUTLIER,
                    detection_method=det_method,
                    score=abs(v - median_fcff),
                    classification_reason=f"Statistical outlier detected via {det_method.value} (deviation: {abs(v - median_fcff):.2f})",
                    observation_scope=ObservationScopeEnum.ALL_CALCULATED_OBSERVATIONS,
                )
            )

        # 6. Structural Break Assessment
        step_changes_rev = []
        step_changes_margin = []
        for i in range(len(observations_data) - 1):
            r1 = observations_data[i]["revenue"]
            r2 = observations_data[i+1]["revenue"]
            m1 = observations_data[i]["margin"]
            m2 = observations_data[i+1]["margin"]
            if r1 > 0:
                step_changes_rev.append(abs(r2 - r1) / r1)
            step_changes_margin.append(abs(m2 - m1))

        max_rev_step = max(step_changes_rev) if step_changes_rev else 0.0
        max_margin_step = max(step_changes_margin) if step_changes_margin else 0.0

        # Acquisition audit across all contract periods
        acq_reported_list = []
        acq_status_set = set()
        for p in contract.annual_periods:
            obs = p.metrics.get("acquisitions_cash_paid")
            if obs:
                acq_status_set.add(obs.availability_status)
                if obs.availability_status in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO) and obs.value:
                    rev_p = p.metrics.get("revenue")
                    if rev_p and rev_p.value and rev_p.value > 0:
                        acq_reported_list.append((p.fiscal_year, abs(obs.value) / rev_p.value))

        max_acq_ratio = max([ratio for _, ratio in acq_reported_list]) if acq_reported_list else None

        acq_status = AcquisitionReportingStatusEnum.NO_MATERIAL_ACQUISITION_DETECTED
        if max_acq_ratio is not None and max_acq_ratio >= self.policy.material_acquisition_ratio_threshold:
            acq_status = AcquisitionReportingStatusEnum.MATERIAL_ACQUISITION_REPORTED
        elif AvailabilityStatusEnum.NOT_REPORTED in acq_status_set and not acq_reported_list:
            acq_status = AcquisitionReportingStatusEnum.ACQUISITION_DATA_NOT_REPORTED
        elif AvailabilityStatusEnum.UNRESOLVED in acq_status_set:
            acq_status = AcquisitionReportingStatusEnum.ACQUISITION_DATA_UNRESOLVED

        break_evidence: List[str] = []
        break_status = StructuralBreakStatusEnum.NO_BREAK_DETECTED
        break_year: Optional[int] = None

        if acq_status == AcquisitionReportingStatusEnum.MATERIAL_ACQUISITION_REPORTED:
            break_status = StructuralBreakStatusEnum.CONFIRMED_BY_TYPED_EVIDENCE
            break_evidence.append(f"Material acquisition cash paid detected ({max_acq_ratio*100:.1f}% of revenue).")
        elif max_rev_step >= self.policy.structural_change_revenue_threshold:
            if acq_status == AcquisitionReportingStatusEnum.ACQUISITION_DATA_NOT_REPORTED:
                break_status = StructuralBreakStatusEnum.POSSIBLE_STRUCTURAL_BREAK
                break_evidence.append(f"Revenue step-change of {max_rev_step*100:.1f}% without reported acquisition data.")
            else:
                break_status = StructuralBreakStatusEnum.POSSIBLE_STRUCTURAL_BREAK
                break_evidence.append(f"Persistent revenue scale change of {max_rev_step*100:.1f}%.")

        structural_break_assessment = StructuralBreakAssessment(
            status=break_status,
            acquisition_status=acq_status,
            max_revenue_step_change_pct=float(max_rev_step * 100.0) if max_rev_step else None,
            max_margin_step_change=float(max_margin_step) if max_margin_step else None,
            max_acquisition_to_revenue_ratio=float(max_acq_ratio) if max_acq_ratio is not None else None,
            break_year_candidate=break_year,
            evidence_items=break_evidence,
            notes=[],
        )

        # 7. Cycle Phase Assessment
        cycle_phases: List[CyclePhaseAssessment] = []
        for i in range(len(observations_data) - 1):
            fy1 = observations_data[i]["fiscal_year"]
            fy2 = observations_data[i+1]["fiscal_year"]
            fcff1 = observations_data[i]["fcff"]
            fcff2 = observations_data[i+1]["fcff"]
            delta = fcff2 - fcff1
            delta_pct = (delta / abs(fcff1) * 100.0) if abs(fcff1) > 0 else None

            if delta < -0.15 * abs(fcff1):
                ph = CyclePhaseEnum.CONTRACTION
            elif delta > 0.15 * abs(fcff1):
                if fcff1 < 0 or (i > 0 and observations_data[i-1]["fcff"] > fcff1):
                    ph = CyclePhaseEnum.RECOVERY
                else:
                    ph = CyclePhaseEnum.EXPANSION
            else:
                ph = CyclePhaseEnum.UNKNOWN

            cycle_phases.append(
                CyclePhaseAssessment(
                    phase=ph,
                    start_year=fy1,
                    end_year=fy2,
                    years_count=1,
                    start_fcff=fcff1,
                    end_fcff=fcff2,
                    magnitude_change=delta,
                    magnitude_change_pct=float(delta_pct) if delta_pct is not None else None,
                )
            )

        # Reversal detection: sequence of CONTRACTION followed by RECOVERY/EXPANSION or vice versa
        phase_types = [p.phase for p in cycle_phases if p.phase != CyclePhaseEnum.UNKNOWN]
        distinct_phases_count = len(set(phase_types))
        reversal_detected = False
        if internal_gap_count == 0:
            for i in range(len(phase_types) - 1):
                if phase_types[i] == CyclePhaseEnum.CONTRACTION and phase_types[i+1] in (CyclePhaseEnum.RECOVERY, CyclePhaseEnum.EXPANSION):
                    reversal_detected = True
                    break
                if phase_types[i] in (CyclePhaseEnum.RECOVERY, CyclePhaseEnum.EXPANSION) and phase_types[i+1] == CyclePhaseEnum.CONTRACTION:
                    reversal_detected = True
                    break

        min_cycle_satisfied = (
            reversal_detected
            and distinct_phases_count >= self.policy.minimum_cycle_phase_count
            and internal_gap_count == 0
            and structural_break_assessment.status == StructuralBreakStatusEnum.NO_BREAK_DETECTED
        )

        # Positive ratio
        positive_count = sum(1 for v in fcff_vals if v > 0)
        positive_ratio = positive_count / len(fcff_vals)

        # Stable joint conditions
        stable_conditions_met = (
            structural_break_assessment.status == StructuralBreakStatusEnum.NO_BREAK_DETECTED
            and positive_ratio >= self.policy.minimum_positive_observation_ratio
            and (cv_fcff is not None and cv_fcff <= self.policy.stable_max_cv)
            and (relative_mad is None or relative_mad <= self.policy.stable_max_relative_mad)
            and margin_std <= self.policy.stable_max_margin_std
            and sign_flip_count <= 1
            and len(fcff_vals) >= self.policy.minimum_observations
        )

        # 8. Economic Classification
        supporting_signals: List[str] = []
        contrary_signals: List[str] = []
        computed_classification: EconomicBehaviorClassificationEnum
        classification_confidence: BehaviorConfidenceEnum

        if structural_break_assessment.status == StructuralBreakStatusEnum.CONFIRMED_BY_TYPED_EVIDENCE:
            computed_classification = EconomicBehaviorClassificationEnum.STRUCTURAL_CHANGE
            supporting_signals.extend(break_evidence)
            classification_confidence = BehaviorConfidenceEnum.LOW if n_obs < 4 else BehaviorConfidenceEnum.MEDIUM
        elif structural_break_assessment.status == StructuralBreakStatusEnum.POSSIBLE_STRUCTURAL_BREAK:
            if max_rev_step >= 1.0: # 100%+ scale transformation
                computed_classification = EconomicBehaviorClassificationEnum.STRUCTURAL_CHANGE
                supporting_signals.append(f"Massive structural scale shift (+{max_rev_step*100:.1f}% revenue).")
                classification_confidence = BehaviorConfidenceEnum.LOW if n_obs < 4 else BehaviorConfidenceEnum.MEDIUM
            else:
                computed_classification = EconomicBehaviorClassificationEnum.VOLATILE_NON_CYCLICAL
                supporting_signals.append("Rapid growth or elevated volatility without confirmed M&A break.")
                classification_confidence = BehaviorConfidenceEnum.LOW if n_obs < 4 else BehaviorConfidenceEnum.MEDIUM
        elif min_cycle_satisfied:
            computed_classification = EconomicBehaviorClassificationEnum.CYCLICAL
            supporting_signals.append("Observable economic reversal sequence (contraction & recovery) without internal gaps.")
            classification_confidence = BehaviorConfidenceEnum.LOW if n_obs < 4 else BehaviorConfidenceEnum.MEDIUM
            if n_obs >= 5 and internal_gap_count == 0:
                classification_confidence = BehaviorConfidenceEnum.HIGH
        elif stable_conditions_met:
            computed_classification = EconomicBehaviorClassificationEnum.STABLE
            supporting_signals.append("Positive cash flows, low relative dispersion, stable margins, no structural break.")
            classification_confidence = BehaviorConfidenceEnum.LOW if n_obs < 4 else (BehaviorConfidenceEnum.HIGH if n_obs >= 5 and internal_gap_count == 0 else BehaviorConfidenceEnum.MEDIUM)
        elif len(fcff_vals) < 4:
            computed_classification = EconomicBehaviorClassificationEnum.INSUFFICIENT_EVIDENCE
            supporting_signals.append("Short time-series with incomplete cycle coverage.")
            classification_confidence = BehaviorConfidenceEnum.LOW
        else:
            computed_classification = EconomicBehaviorClassificationEnum.VOLATILE_NON_CYCLICAL
            supporting_signals.append("Elevated volatility without structural break or full cyclical reversal evidence.")
            classification_confidence = BehaviorConfidenceEnum.LOW if n_obs < 4 else BehaviorConfidenceEnum.MEDIUM

        # Rule: With 3 observations, classification confidence CANNOT be HIGH
        if n_obs == 3 and classification_confidence == BehaviorConfidenceEnum.HIGH:
            classification_confidence = BehaviorConfidenceEnum.MEDIUM

        # Rule: If internal gaps exist, confidence cannot be HIGH
        if internal_gap_count > self.policy.maximum_internal_gaps_for_high_confidence and classification_confidence == BehaviorConfidenceEnum.HIGH:
            classification_confidence = BehaviorConfidenceEnum.MEDIUM

        evidence = BehaviorClassificationEvidence(
            reversal_detected=reversal_detected,
            cycle_phase_count=distinct_phases_count,
            cycle_phases=cycle_phases,
            cycle_sequence_valid=reversal_detected,
            minimum_cycle_evidence_satisfied=min_cycle_satisfied,
            stable_joint_conditions_met=stable_conditions_met,
            positive_observations_ratio=positive_ratio,
            cv_fcff=cv_fcff,
            relative_mad=relative_mad,
            relative_mad_status=relative_mad_status,
            margin_std=margin_std,
            structural_break_evidence=break_evidence,
            supporting_signals=supporting_signals,
            contrary_signals=contrary_signals,
        )

        signals = FcffBehaviorSignals(
            calculated_years_count=len(calculated_years_list),
            calendar_span_years=calendar_span,
            missing_comparable_years=missing_years,
            coverage_ratio=coverage_ratio,
            internal_gap_count=internal_gap_count,
            min_fcff=min_fcff,
            max_fcff=max_fcff,
            mean_fcff=mean_fcff,
            median_fcff=median_fcff,
            std_fcff=std_fcff,
            mad_fcff=mad_fcff,
            iqr_fcff=iqr_fcff,
            cv_fcff=cv_fcff,
            sign_flip_count=sign_flip_count,
            fcff_margin_by_year=fcff_margin_by_year,
            mean_fcff_margin=mean_margin,
            median_fcff_margin=median_fcff_margin_val,
            margin_std=margin_std,
            revenue_cagr_pct=rev_cagr,
            revenue_trend_direction="UPWARD" if rev_cagr and rev_cagr > 5 else ("DOWNWARD" if rev_cagr and rev_cagr < -5 else "STABLE"),
            fcff_margin_trend_direction="EXPANDING" if margin_vals[-1] > margin_vals[0] + 0.05 else ("CONTRACTING" if margin_vals[-1] < margin_vals[0] - 0.05 else "STABLE"),
            corr_revenue_fcff=corr_rev_fcff,
            corr_revenue_margin=corr_rev_margin,
            latest_fcff_distance_to_mean_pct=dist_mean_pct,
            latest_fcff_distance_to_median_pct=dist_median_pct,
            outliers_detected_count=len(outliers),
            structural_break_signals_count=len(break_evidence),
            high_confidence_years_ratio=high_conf_ratio,
        )

        behavior_assessment = HistoricalFcffBehaviorAssessment(
            ticker=series.ticker,
            cik=series.cik,
            prior_hypothesis=prior_hypothesis,
            computed_classification=computed_classification,
            classification_confidence=classification_confidence,
            classification_evidence=evidence,
            signals=signals,
            outliers=outliers,
            structural_break=structural_break_assessment,
        )

        # 9. Reference Revenue Selection
        # 9.1 LATEST_COMPARABLE_REVENUE: latest comparable period in contract with reported revenue > 0
        latest_comp_rev_ref: Optional[RevenueReference] = None
        comparable_periods_sorted = sorted([p for p in contract.annual_periods if p.comparability_status == "COMPARABLE"], key=lambda p: p.fiscal_year)
        for p in reversed(comparable_periods_sorted):
            rev_o = p.metrics.get("revenue")
            if rev_o and rev_o.value and rev_o.value > 0 and rev_o.availability_status in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO):
                obs_id = f"revenue:{rev_o.accession_number}" if rev_o.accession_number else f"revenue:fy_{p.fiscal_year}"
                is_aligned = p.fiscal_year in calculated_years_list
                latest_comp_rev_ref = RevenueReference(
                    reference_type=RevenueReferenceTypeEnum.LATEST_COMPARABLE_REVENUE,
                    reference_revenue_year=p.fiscal_year,
                    reference_revenue_value=rev_o.value,
                    reference_revenue_observation_id=obs_id,
                    reference_revenue_selection_reason="Latest comparable annual period with reported positive revenue in contract.",
                    is_fcff_aligned=is_aligned,
                )
                if not is_aligned:
                    limitations.append(
                        f"UNALIGNED_REVENUE_REFERENCE: LATEST_COMPARABLE_REVENUE for FY{p.fiscal_year} is not aligned with a calculated productive FCFF."
                    )
                break

        # 9.2 LATEST_FCFF_ALIGNED_REVENUE: latest comparable period with revenue > 0 and calculated FCFF
        latest_fcff_aligned_rev_ref: Optional[RevenueReference] = None
        for p in reversed(comparable_periods_sorted):
            if p.fiscal_year in calculated_years_list:
                rev_o = p.metrics.get("revenue")
                if rev_o and rev_o.value and rev_o.value > 0 and rev_o.availability_status in (AvailabilityStatusEnum.REPORTED_VALUE, AvailabilityStatusEnum.EXPLICIT_ZERO):
                    obs_id = f"revenue:{rev_o.accession_number}" if rev_o.accession_number else f"revenue:fy_{p.fiscal_year}"
                    latest_fcff_aligned_rev_ref = RevenueReference(
                        reference_type=RevenueReferenceTypeEnum.LATEST_FCFF_ALIGNED_REVENUE,
                        reference_revenue_year=p.fiscal_year,
                        reference_revenue_value=rev_o.value,
                        reference_revenue_observation_id=obs_id,
                        reference_revenue_selection_reason="Latest comparable annual period with reported positive revenue aligned with calculated productive FCFF.",
                        is_fcff_aligned=True,
                    )
                    break

        # 9.3 MEDIAN_HISTORICAL_REVENUE: median of calculated years
        hist_rev_ref: Optional[RevenueReference] = None
        if rev_vals:
            hist_rev_ref = RevenueReference(
                reference_type=RevenueReferenceTypeEnum.MEDIAN_HISTORICAL_REVENUE,
                reference_revenue_year=0,
                reference_revenue_value=median_rev,
                reference_revenue_observation_id=",".join([d["revenue_obs_id"] for d in observations_data]),
                reference_revenue_selection_reason="Median of reported revenues across calculated FCFF fiscal years.",
                is_fcff_aligned=True,
            )

        current_rev_ref = latest_comp_rev_ref

        # Missingness and Selection Bias determination
        missingness_pattern = MissingnessPatternEnum.NO_MISSING_PERIODS
        excluded_materiality = ExcludedYearsMaterialityEnum.NO_EXCLUSIONS
        cycle_coverage = CyclePhaseCoverageEnum.FULL_CYCLE_OBSERVED
        selection_bias = SelectionBiasStatusEnum.RANDOM_OR_IMMATERIAL
        behavior_assessment_status = BehaviorAssessmentStatusEnum.PRELIMINARY
        methodological_validity_status = MethodologicalValidityStatusEnum.DIAGNOSTIC_VALID
        normalization_status = NormalizationStatusEnum.DIAGNOSTIC_COMPLETED
        all_candidates_status = NormalizationCandidateStatusEnum.CALCULATED_DIAGNOSTIC

        # 1. Systematic tax gap at cycle trough
        has_systematic_tax_trough = (
            internal_gap_count > 0 and any(
                y.fiscal_year in missing_years and y.production_status == ProductionFcffStatusEnum.NOT_CALCULATED_UNRELIABLE_TAX_RATE
                for y in series.years
            )
        )
        if has_systematic_tax_trough:
            missingness_pattern = MissingnessPatternEnum.SYSTEMATIC_TAX_GAP
            excluded_materiality = ExcludedYearsMaterialityEnum.UNKNOWN_MATERIALITY
            cycle_coverage = CyclePhaseCoverageEnum.INCOMPLETE_CYCLE_MISSING_TROUGH
            selection_bias = SelectionBiasStatusEnum.SYSTEMATIC_TAX_EXCLUSION
            behavior_assessment_status = BehaviorAssessmentStatusEnum.DISTORTED_BY_MISSING_YEARS
            normalization_status = NormalizationStatusEnum.BLOCKED_SYSTEMATIC_TAX_EXCLUSION
            methodological_validity_status = MethodologicalValidityStatusEnum.DIAGNOSTIC_LIMITED
            all_candidates_status = NormalizationCandidateStatusEnum.NOT_RELIABLE
            limitations.append(
                "SYSTEMATIC_TAX_EXCLUSION: Exclusion of cyclical trough period due to unreliable tax rate induces severe selection bias. "
                "Normalization blocked pending Phase 3B normalized tax policy."
            )

        # 2. Structural break or scale expansion covering only post-break regime
        elif structural_break_assessment.status in (StructuralBreakStatusEnum.CONFIRMED_BY_TYPED_EVIDENCE, StructuralBreakStatusEnum.POSSIBLE_STRUCTURAL_BREAK):
            min_contract_year = min(p.fiscal_year for p in contract.annual_periods)
            if min_fy > min_contract_year:
                missingness_pattern = MissingnessPatternEnum.EARLY_PERIOD_MISSING
            else:
                missingness_pattern = MissingnessPatternEnum.NO_MISSING_PERIODS
            excluded_materiality = ExcludedYearsMaterialityEnum.UNKNOWN_MATERIALITY
            cycle_coverage = CyclePhaseCoverageEnum.EXPANSION_ONLY
            selection_bias = SelectionBiasStatusEnum.MISSING_STRUCTURAL_BREAK_PERIOD
            behavior_assessment_status = BehaviorAssessmentStatusEnum.STRUCTURAL_BREAK_UNRESOLVED
            normalization_status = NormalizationStatusEnum.DIAGNOSTIC_COMPLETED
            methodological_validity_status = MethodologicalValidityStatusEnum.DIAGNOSTIC_LIMITED
            limitations.append("STRUCTURAL_BREAK: Time series covers only post-transformation expansion regime.")

        # 3. Unaligned recent revenue (latest comparable revenue is not FCFF-aligned)
        elif latest_comp_rev_ref and not latest_comp_rev_ref.is_fcff_aligned:
            missingness_pattern = MissingnessPatternEnum.RECENT_PERIOD_MISSING
            excluded_materiality = ExcludedYearsMaterialityEnum.MATERIAL_SCALE_EXPANSION
            cycle_coverage = CyclePhaseCoverageEnum.FULL_CYCLE_OBSERVED
            selection_bias = SelectionBiasStatusEnum.SYSTEMATIC_TAX_EXCLUSION
            behavior_assessment_status = BehaviorAssessmentStatusEnum.PRELIMINARY
            normalization_status = NormalizationStatusEnum.DIAGNOSTIC_COMPLETED
            methodological_validity_status = MethodologicalValidityStatusEnum.DIAGNOSTIC_LIMITED
            limitations.append("UNALIGNED_REVENUE_REFERENCE: LATEST_COMPARABLE_REVENUE is unaligned with calculated FCFF.")

        # 4. Early uncalculated year without material cycle distortion
        elif min_fy > min(p.fiscal_year for p in contract.annual_periods):
            missingness_pattern = MissingnessPatternEnum.EARLY_PERIOD_MISSING
            excluded_materiality = ExcludedYearsMaterialityEnum.IMMATERIAL
            cycle_coverage = CyclePhaseCoverageEnum.FULL_CYCLE_OBSERVED
            selection_bias = SelectionBiasStatusEnum.RANDOM_OR_IMMATERIAL
            behavior_assessment_status = BehaviorAssessmentStatusEnum.PRELIMINARY
            normalization_status = NormalizationStatusEnum.DIAGNOSTIC_COMPLETED
            methodological_validity_status = MethodologicalValidityStatusEnum.DIAGNOSTIC_VALID

        # 10. Candidate Generation
        candidates_all: List[NormalizationCandidate] = []
        candidates_no_outliers: List[NormalizationCandidate] = []

        # Confidence for candidates
        cand_conf = RecommendationConfidenceEnum.LOW if n_obs < 4 else (RecommendationConfidenceEnum.MEDIUM if n_obs < 5 else RecommendationConfidenceEnum.HIGH)
        if internal_gap_count > 0 and cand_conf == RecommendationConfidenceEnum.HIGH:
            cand_conf = RecommendationConfidenceEnum.MEDIUM

        lineage_dict = {
            "fcff_observation_years": calculated_years_list,
            "revenue_observation_ids": [d["revenue_obs_id"] for d in observations_data],
        }

        # Helper to compute a candidate set
        def _compute_candidates_for_subset(obs_subset: List[Dict[str, Any]], scope: ObservationScopeEnum, excluded_years: List[int]) -> List[NormalizationCandidate]:
            sub_candidates = []
            sub_n = len(obs_subset)
            sub_years = [d["fiscal_year"] for d in obs_subset]
            sub_fcffs = [d["fcff"] for d in obs_subset]
            sub_margins = [d["margin"] for d in obs_subset]
            sub_revs = [d["revenue"] for d in obs_subset]

            # 1. HISTORICAL_MEDIAN
            sub_candidates.append(
                NormalizationCandidate(
                    method=NormalizationMethodEnum.HISTORICAL_MEDIAN,
                    observation_scope=scope,
                    value=float(np.median(sub_fcffs)),
                    observations_used=sub_years,
                    observations_flagged=[o.fiscal_year for o in outliers],
                    observations_excluded=excluded_years,
                    exclusion_reason="Flagged as robust outlier" if excluded_years else None,
                    calculation_status=NormalizationCalculationStatusEnum.CALCULATED_DIAGNOSTIC,
                    candidate_status=all_candidates_status,
                    missingness_pattern=missingness_pattern,
                    excluded_years_materiality=excluded_materiality,
                    cycle_phase_coverage=cycle_coverage,
                    selection_bias_status=selection_bias,
                    confidence=cand_conf,
                    policy_hash=self.policy_hash,
                    source_fcff_artifact_hash=series.artifact_content_hash or "",
                    component_lineage=lineage_dict,
                    valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
                )
            )

            # 2. HISTORICAL_MEAN
            sub_candidates.append(
                NormalizationCandidate(
                    method=NormalizationMethodEnum.HISTORICAL_MEAN,
                    observation_scope=scope,
                    value=float(np.mean(sub_fcffs)),
                    observations_used=sub_years,
                    observations_flagged=[o.fiscal_year for o in outliers],
                    observations_excluded=excluded_years,
                    exclusion_reason="Flagged as robust outlier" if excluded_years else None,
                    calculation_status=NormalizationCalculationStatusEnum.CALCULATED_DIAGNOSTIC,
                    candidate_status=all_candidates_status,
                    missingness_pattern=missingness_pattern,
                    excluded_years_materiality=excluded_materiality,
                    cycle_phase_coverage=cycle_coverage,
                    selection_bias_status=selection_bias,
                    confidence=cand_conf,
                    policy_hash=self.policy_hash,
                    source_fcff_artifact_hash=series.artifact_content_hash or "",
                    component_lineage=lineage_dict,
                    valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
                )
            )

            # 3. RECENCY_WEIGHTED_MEAN by FISCAL_YEAR_AGE
            latest_y = sub_years[-1]
            raw_weights: Dict[int, float] = {}
            for y in sub_years:
                age = latest_y - y
                w = self.policy.recency_weights_by_age.get(age, 0.0)
                raw_weights[y] = w

            sum_w = sum(raw_weights.values())
            if sum_w > 0:
                norm_weights = {y: w / sum_w for y, w in raw_weights.items()}
                rec_val = sum(norm_weights[y] * fcff for y, fcff in zip(sub_years, sub_fcffs))
                sub_candidates.append(
                    NormalizationCandidate(
                        method=NormalizationMethodEnum.RECENCY_WEIGHTED_MEAN,
                        observation_scope=scope,
                        value=float(rec_val),
                        observations_used=sub_years,
                        observations_flagged=[o.fiscal_year for o in outliers],
                        observations_excluded=excluded_years,
                        exclusion_reason="Flagged as robust outlier" if excluded_years else None,
                        calculation_status=NormalizationCalculationStatusEnum.CALCULATED_DIAGNOSTIC,
                        candidate_status=all_candidates_status,
                        missingness_pattern=missingness_pattern,
                        excluded_years_materiality=excluded_materiality,
                        cycle_phase_coverage=cycle_coverage,
                        selection_bias_status=selection_bias,
                        confidence=cand_conf,
                        policy_hash=self.policy_hash,
                        source_fcff_artifact_hash=series.artifact_content_hash or "",
                        weights_applied={str(k): float(v) for k, v in norm_weights.items()},
                        weights_original={str(k): float(v) for k, v in raw_weights.items()},
                        component_lineage=lineage_dict,
                        valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
                    )
                )
            else:
                sub_candidates.append(
                    NormalizationCandidate(
                        method=NormalizationMethodEnum.RECENCY_WEIGHTED_MEAN,
                        observation_scope=scope,
                        value=None,
                        observations_used=sub_years,
                        observations_flagged=[o.fiscal_year for o in outliers],
                        observations_excluded=excluded_years,
                        calculation_status=NormalizationCalculationStatusEnum.NOT_CALCULATED_INCOMPATIBLE_PERIODS,
                        candidate_status=NormalizationCandidateStatusEnum.NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS,
                        missingness_pattern=missingness_pattern,
                        excluded_years_materiality=excluded_materiality,
                        cycle_phase_coverage=cycle_coverage,
                        selection_bias_status=selection_bias,
                        confidence=RecommendationConfidenceEnum.NOT_ASSESSED,
                        policy_hash=self.policy_hash,
                        source_fcff_artifact_hash=series.artifact_content_hash or "",
                        limitations=["Recency weights sum to zero for available fiscal ages."],
                        valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
                    )
                )

            # 4. MEDIAN_FCFF_MARGIN_CURRENT_REV
            med_margin = float(np.median(sub_margins))
            c_margin_status = all_candidates_status
            if current_rev_ref and not current_rev_ref.is_fcff_aligned:
                c_margin_status = NormalizationCandidateStatusEnum.NOT_RELIABLE_UNALIGNED_REVENUE

            if current_rev_ref:
                cand_limitations = ["UNALIGNED_REVENUE_REFERENCE"] if not current_rev_ref.is_fcff_aligned else []
                sub_candidates.append(
                    NormalizationCandidate(
                        method=NormalizationMethodEnum.MEDIAN_FCFF_MARGIN_CURRENT_REV,
                        observation_scope=scope,
                        value=float(current_rev_ref.reference_revenue_value * med_margin),
                        observations_used=sub_years,
                        observations_flagged=[o.fiscal_year for o in outliers],
                        observations_excluded=excluded_years,
                        exclusion_reason="Flagged as robust outlier" if excluded_years else None,
                        reference_revenue=current_rev_ref,
                        calculation_status=NormalizationCalculationStatusEnum.CALCULATED_DIAGNOSTIC,
                        candidate_status=c_margin_status,
                        missingness_pattern=missingness_pattern,
                        excluded_years_materiality=excluded_materiality,
                        cycle_phase_coverage=cycle_coverage,
                        selection_bias_status=selection_bias,
                        confidence=cand_conf,
                        policy_hash=self.policy_hash,
                        source_fcff_artifact_hash=series.artifact_content_hash or "",
                        component_lineage=lineage_dict,
                        limitations=cand_limitations,
                        valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
                    )
                )
            else:
                sub_candidates.append(
                    NormalizationCandidate(
                        method=NormalizationMethodEnum.MEDIAN_FCFF_MARGIN_CURRENT_REV,
                        observation_scope=scope,
                        value=None,
                        observations_used=sub_years,
                        calculation_status=NormalizationCalculationStatusEnum.NOT_CALCULATED_MISSING_REVENUE,
                        candidate_status=NormalizationCandidateStatusEnum.NOT_CALCULATED_MISSING_REVENUE,
                        missingness_pattern=missingness_pattern,
                        excluded_years_materiality=excluded_materiality,
                        cycle_phase_coverage=cycle_coverage,
                        selection_bias_status=selection_bias,
                        confidence=RecommendationConfidenceEnum.NOT_ASSESSED,
                        policy_hash=self.policy_hash,
                        source_fcff_artifact_hash=series.artifact_content_hash or "",
                        limitations=["Current reference revenue missing or invalid."],
                        valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
                    )
                )

            # 5. MEDIAN_FCFF_MARGIN_HISTORICAL_MEDIAN_REV
            if hist_rev_ref:
                sub_candidates.append(
                    NormalizationCandidate(
                        method=NormalizationMethodEnum.MEDIAN_FCFF_MARGIN_HISTORICAL_MEDIAN_REV,
                        observation_scope=scope,
                        value=float(float(np.median(sub_revs)) * med_margin),
                        observations_used=sub_years,
                        observations_flagged=[o.fiscal_year for o in outliers],
                        observations_excluded=excluded_years,
                        exclusion_reason="Flagged as robust outlier" if excluded_years else None,
                        reference_revenue=hist_rev_ref,
                        calculation_status=NormalizationCalculationStatusEnum.CALCULATED_DIAGNOSTIC,
                        candidate_status=all_candidates_status,
                        missingness_pattern=missingness_pattern,
                        excluded_years_materiality=excluded_materiality,
                        cycle_phase_coverage=cycle_coverage,
                        selection_bias_status=selection_bias,
                        confidence=cand_conf,
                        policy_hash=self.policy_hash,
                        source_fcff_artifact_hash=series.artifact_content_hash or "",
                        component_lineage=lineage_dict,
                        valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
                    )
                )

            # 6. TRIMMED_MEAN (only available if observations >= policy.trimmed_mean_minimum_observations)
            if sub_n >= self.policy.trimmed_mean_minimum_observations:
                trim_count = math.floor(sub_n * self.policy.trim_fraction)
                if trim_count >= 1 and (sub_n - 2 * trim_count) >= self.policy.minimum_remaining_observations_after_exclusion:
                    sorted_pairs = sorted(zip(sub_fcffs, sub_years), key=lambda p: p[0])
                    trimmed_lowest = sorted_pairs[:trim_count]
                    trimmed_highest = sorted_pairs[sub_n - trim_count:]
                    remaining_pairs = sorted_pairs[trim_count:sub_n - trim_count]
                    trimmed_years = [y for _, y in trimmed_lowest + trimmed_highest]
                    trimmed_val = float(np.mean([fcff for fcff, _ in remaining_pairs]))

                    sub_candidates.append(
                        NormalizationCandidate(
                            method=NormalizationMethodEnum.TRIMMED_MEAN,
                            observation_scope=scope,
                            value=trimmed_val,
                            observations_used=[y for _, y in remaining_pairs],
                            observations_flagged=[o.fiscal_year for o in outliers],
                            observations_excluded=trimmed_years,
                            exclusion_reason=f"Trimmed {trim_count} observations from each tail ({self.policy.trim_fraction*100:.0f}% trim fraction)",
                            calculation_status=NormalizationCalculationStatusEnum.CALCULATED_DIAGNOSTIC,
                            candidate_status=all_candidates_status,
                            missingness_pattern=missingness_pattern,
                            excluded_years_materiality=excluded_materiality,
                            cycle_phase_coverage=cycle_coverage,
                            selection_bias_status=selection_bias,
                            confidence=cand_conf,
                            policy_hash=self.policy_hash,
                            source_fcff_artifact_hash=series.artifact_content_hash or "",
                            trimmed_years=trimmed_years,
                            component_lineage=lineage_dict,
                            valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
                        )
                    )
                else:
                    sub_candidates.append(
                        NormalizationCandidate(
                            method=NormalizationMethodEnum.TRIMMED_MEAN,
                            observation_scope=scope,
                            value=None,
                            observations_used=sub_years,
                            calculation_status=NormalizationCalculationStatusEnum.NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS,
                            candidate_status=NormalizationCandidateStatusEnum.NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS,
                            missingness_pattern=missingness_pattern,
                            excluded_years_materiality=excluded_materiality,
                            cycle_phase_coverage=cycle_coverage,
                            selection_bias_status=selection_bias,
                            confidence=RecommendationConfidenceEnum.NOT_ASSESSED,
                            policy_hash=self.policy_hash,
                            source_fcff_artifact_hash=series.artifact_content_hash or "",
                            limitations=[f"Trimming leaves fewer than {self.policy.minimum_remaining_observations_after_exclusion} observations."],
                            valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
                        )
                    )
            else:
                sub_candidates.append(
                    NormalizationCandidate(
                        method=NormalizationMethodEnum.TRIMMED_MEAN,
                        observation_scope=scope,
                        value=None,
                        observations_used=sub_years,
                        calculation_status=NormalizationCalculationStatusEnum.NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS,
                        candidate_status=NormalizationCandidateStatusEnum.NOT_CALCULATED_INSUFFICIENT_OBSERVATIONS,
                        missingness_pattern=missingness_pattern,
                        excluded_years_materiality=excluded_materiality,
                        cycle_phase_coverage=cycle_coverage,
                        selection_bias_status=selection_bias,
                        confidence=RecommendationConfidenceEnum.NOT_ASSESSED,
                        policy_hash=self.policy_hash,
                        source_fcff_artifact_hash=series.artifact_content_hash or "",
                        component_lineage=lineage_dict,
                        limitations=[f"Requires at least {self.policy.trimmed_mean_minimum_observations} observations, available: {sub_n}."],
                        valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
                    )
                )

            return sub_candidates

        # Compute candidates on all observations
        candidates_all = _compute_candidates_for_subset(observations_data, ObservationScopeEnum.ALL_CALCULATED_OBSERVATIONS, [])

        # Compute candidates excluding outliers if any and if >= minimum_remaining_observations
        if outliers:
            outlier_fys = {o.fiscal_year for o in outliers}
            non_outlier_obs = [d for d in observations_data if d["fiscal_year"] not in outlier_fys]
            if len(non_outlier_obs) >= self.policy.minimum_remaining_observations_after_exclusion:
                candidates_no_outliers = _compute_candidates_for_subset(non_outlier_obs, ObservationScopeEnum.EXCLUDING_FLAGGED_OUTLIERS_DIAGNOSTIC, sorted(list(outlier_fys)))
            else:
                limitations.append(f"Excluding outliers leaves {len(non_outlier_obs)} observations (< {self.policy.minimum_remaining_observations_after_exclusion}); variant without outliers not calculable.")

        # 11. Sensitivity Assessment
        valid_candidates = [c.value for c in candidates_all if c.calculation_status == NormalizationCalculationStatusEnum.CALCULATED_DIAGNOSTIC and c.value is not None]
        sens_assessment: CandidateSensitivityAssessment
        if valid_candidates:
            c_min = min(valid_candidates)
            c_max = max(valid_candidates)
            c_range = c_max - c_min
            med_c = float(np.median(valid_candidates))
            range_pct = (c_range / abs(med_c) * 100.0) if abs(med_c) > self.policy.near_zero_mean_threshold else None
            max_dev_pct = (max(abs(v - med_c) for v in valid_candidates) / abs(med_c) * 100.0) if abs(med_c) > self.policy.near_zero_mean_threshold else None

            if range_pct is None:
                sens_level = SensitivityLevelEnum.NOT_CALCULABLE
            elif range_pct <= (self.policy.low_sensitivity_threshold * 100.0):
                sens_level = SensitivityLevelEnum.LOW
            elif range_pct <= (self.policy.high_sensitivity_threshold * 100.0):
                sens_level = SensitivityLevelEnum.MODERATE
            else:
                sens_level = SensitivityLevelEnum.HIGH

            sens_assessment = CandidateSensitivityAssessment(
                candidate_min=c_min,
                candidate_max=c_max,
                candidate_range=c_range,
                candidate_range_pct=range_pct,
                median_candidate=med_c,
                max_deviation_from_median_pct=max_dev_pct,
                sensitivity_level=sens_level,
                notes=[],
            )
        else:
            sens_assessment = CandidateSensitivityAssessment(
                candidate_min=None,
                candidate_max=None,
                candidate_range=None,
                candidate_range_pct=None,
                median_candidate=None,
                max_deviation_from_median_pct=None,
                sensitivity_level=SensitivityLevelEnum.NOT_CALCULABLE,
                notes=["No calculated diagnostic candidates."],
            )

        # 12. Methodological Recommendation & Confidence
        rec_conf: RecommendationConfidenceEnum
        if n_obs <= 3:
            rec_conf = RecommendationConfidenceEnum.LOW
        elif n_obs == 4:
            rec_conf = RecommendationConfidenceEnum.MEDIUM
        else: # 5 observations
            if (
                structural_break_assessment.status == StructuralBreakStatusEnum.NO_BREAK_DETECTED
                and internal_gap_count == 0
                and sens_assessment.sensitivity_level in (SensitivityLevelEnum.LOW, SensitivityLevelEnum.MODERATE)
            ):
                rec_conf = RecommendationConfidenceEnum.HIGH
            else:
                rec_conf = RecommendationConfidenceEnum.MEDIUM

        recommendation: FcffNormalizationRecommendationEnum
        recommended_method: Optional[NormalizationMethodEnum] = None
        recommended_value: Optional[float] = None

        if normalization_status == NormalizationStatusEnum.BLOCKED_SYSTEMATIC_TAX_EXCLUSION:
            recommendation = FcffNormalizationRecommendationEnum.INSUFFICIENT_EVIDENCE
            recommended_method = None
            recommended_value = None
            rec_conf = RecommendationConfidenceEnum.NOT_ASSESSED
        elif structural_break_assessment.status in (StructuralBreakStatusEnum.CONFIRMED_BY_TYPED_EVIDENCE, StructuralBreakStatusEnum.POSSIBLE_STRUCTURAL_BREAK):
            recommendation = FcffNormalizationRecommendationEnum.STRUCTURAL_BREAK_REQUIRES_REVIEW
            recommended_method = None
            recommended_value = None
            limitations.append("Structural break or scale shift requires corporate review before selecting a normalized baseline.")
        elif computed_classification == EconomicBehaviorClassificationEnum.CYCLICAL:
            if not min_cycle_satisfied:
                recommendation = FcffNormalizationRecommendationEnum.INSUFFICIENT_EVIDENCE
                recommended_method = None
                recommended_value = None
                limitations.append("Cyclicality present but full multi-phase cycle not demonstrated in available time span.")
            else:
                if sens_assessment.sensitivity_level == SensitivityLevelEnum.HIGH:
                    recommendation = FcffNormalizationRecommendationEnum.MULTIPLE_METHODS_PLAUSIBLE
                    recommended_method = None
                    recommended_value = None
                else:
                    recommendation = FcffNormalizationRecommendationEnum.MEDIAN_RECOMMENDED
                    recommended_method = NormalizationMethodEnum.HISTORICAL_MEDIAN
                    recommended_value = median_fcff
        elif computed_classification == EconomicBehaviorClassificationEnum.STABLE:
            if sens_assessment.sensitivity_level == SensitivityLevelEnum.LOW:
                recommendation = FcffNormalizationRecommendationEnum.MEDIAN_RECOMMENDED
                recommended_method = NormalizationMethodEnum.HISTORICAL_MEDIAN
                recommended_value = median_fcff
            else:
                recommendation = FcffNormalizationRecommendationEnum.MULTIPLE_METHODS_PLAUSIBLE
                recommended_method = None
                recommended_value = None
        elif sens_assessment.sensitivity_level == SensitivityLevelEnum.HIGH:
            recommendation = FcffNormalizationRecommendationEnum.MULTIPLE_METHODS_PLAUSIBLE
            recommended_method = None
            recommended_value = None
            limitations.append(f"High sensitivity across candidates ({sens_assessment.candidate_range_pct:.1f}% range) precludes single method recommendation.")
        elif n_obs == 3:
            recommendation = FcffNormalizationRecommendationEnum.MULTIPLE_METHODS_PLAUSIBLE
            recommended_method = None
            recommended_value = None
            limitations.append("Three observations provide weak evidence; multiple methods remain plausible.")
        else:
            recommendation = FcffNormalizationRecommendationEnum.MEDIAN_RECOMMENDED
            recommended_method = NormalizationMethodEnum.HISTORICAL_MEDIAN
            recommended_value = median_fcff

        assessment_res = FcffNormalizationMethodAssessment(
            ticker=series.ticker,
            cik=series.cik,
            legal_name=legal_name,
            upstream_run_id=series.upstream_run_id,
            source_historical_contract_hash=contract.artifact_content_hash,
            source_historical_fcff_series_hash=series.artifact_content_hash or "",
            source_fcff_artifact_hash=series.artifact_content_hash or "",
            policy_version=self.policy.policy_version,
            policy_hash=self.policy_hash,
            normalization_policy_hash=self.policy_hash,
            assessment_status=TickerNormalizationAssessmentStatusEnum.VALID,
            source_series_reconciliation_status=overall_alignment_status,
            source_reconciliation_status=SourceReconciliationStatusEnum.EXACT_MATCH,
            methodological_validity_status=methodological_validity_status,
            normalization_status=normalization_status,
            valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
            selection_bias_status=selection_bias,
            reconciliation_table=reconciliation_table,
            preliminary_behavior_assessment=behavior_assessment,
            behavior_assessment_status=behavior_assessment_status,
            extreme_observations=extreme_observations,
            candidates_all_observations=candidates_all,
            candidates_excluding_outliers=candidates_no_outliers,
            sensitivity_analysis=sens_assessment,
            recommended_method=recommended_method,
            recommended_value=recommended_value,
            recommendation=recommendation,
            recommendation_confidence=rec_conf,
            limitations=limitations,
            assessed_at=datetime.now(timezone.utc).isoformat(),
        )
        assessment_res.artifact_content_hash = assessment_res.compute_canonical_content_hash()
        return assessment_res

    def save_assessment(self, assessment: FcffNormalizationMethodAssessment, output_dir: str) -> str:
        """
        Atomically saves FcffNormalizationMethodAssessment to output_dir/fcff_normalization_methodology_assessment.json
        """
        os.makedirs(output_dir, exist_ok=True)
        target_file = os.path.join(output_dir, "fcff_normalization_methodology_assessment.json")
        temp_file = os.path.join(output_dir, f"fcff_normalization_methodology_assessment.tmp.{os.getpid()}.json")

        json_str = assessment.model_dump_json(indent=2)
        with open(temp_file, "w", encoding="utf-8") as f:
            f.write(json_str)

        os.replace(temp_file, target_file)
        return target_file
