import os
import json
import hashlib
import statistics
from typing import List, Dict, Any, Optional

from src.engine.contracts.productive_fcff_normalization import (
    ProductiveFcffNormalization,
    ProductiveFcffNormalizationPolicy,
    ProductiveNormalizationValidatedInput,
    NormalizationRoleEnum,
    NormalizationMethodEnum,
    MethodologicalEligibilityEnum,
    RoleAssignmentStatusEnum,
    HistoricalFcffProductionStatusEnum,
    ConfidenceEnum,
    QualityFlagEnum,
    ObservationExclusionReasonEnum,
    HistoricalFcffObservationUsed,
    HistoricalFcffObservationExcluded,
    NormalizationRoleAssessment,
)
from src.engine.contracts.historical_fcff import HistoricalFcffYear


def compute_year_canonical_hash(year: HistoricalFcffYear) -> str:
    dump = year.model_dump(mode="json")
    canonical_bytes = json.dumps(dump, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical_bytes).hexdigest()


class ProductiveFcffNormalizer:
    def __init__(self, policy: Optional[ProductiveFcffNormalizationPolicy] = None):
        self.policy = policy

    def normalize(
        self,
        validated_input: ProductiveNormalizationValidatedInput,
    ) -> ProductiveFcffNormalization:
        """
        Executes generic evidence-based productive normalization audit.
        Zero ticker-specific conditions: decisions are purely based on
        contractual states, historical coverage, contiguity, and policy requirements.
        When methodological certification v2 is available, upstream decisions
        (cycle, comparability, break, bias, tax) are consumed directly without reinterpretation.
        """
        policy = validated_input.policy or self.policy
        if policy is None:
            raise ValueError("ERR_POLICY_MISSING: Normalization policy must be provided.")

        p2c_series = validated_input.p2c_series
        p3a_assessment = validated_input.p3a_assessment
        cert_v2 = validated_input.methodological_certification_v2

        blocking_reasons: List[str] = []

        # 1. Source reconciliation gate
        if policy.require_exact_phase2c_reconciliation:
            if validated_input.source_reconciliation_status != "EXACT_MATCH":
                blocking_reasons.append(
                    f"BLOCKED_SOURCE_RECONCILIATION: Source reconciliation is {validated_input.source_reconciliation_status}, expected EXACT_MATCH."
                )

        # 2. Partition observations into used and excluded
        observations_used: List[HistoricalFcffObservationUsed] = []
        observations_excluded: List[HistoricalFcffObservationExcluded] = []

        tax_pol_ver = getattr(p2c_series, "policy_version", "1.0.0")
        int_pol_ver = getattr(p2c_series, "methodology_version", "1.0.0")

        for y in p2c_series.years:
            prod_status_val = (
                y.production_status.value
                if hasattr(y.production_status, "value")
                else str(y.production_status)
            )
            year_hash = compute_year_canonical_hash(y)

            # Map quality flags
            mapped_q_flags: List[QualityFlagEnum] = []
            if y.quality_flags:
                for qf in y.quality_flags:
                    try:
                        mapped_q_flags.append(QualityFlagEnum(qf))
                    except ValueError:
                        mapped_q_flags.append(QualityFlagEnum.NONE)

            if prod_status_val == "CALCULATED":
                conf_val = y.confidence.value if hasattr(y.confidence, "value") else str(y.confidence or "HIGH")
                try:
                    conf_enum = ConfidenceEnum(conf_val)
                except ValueError:
                    conf_enum = ConfidenceEnum.MEDIUM

                obs_used = HistoricalFcffObservationUsed(
                    fiscal_year=y.fiscal_year,
                    source_period_start=y.period_start,
                    source_period_end=y.period_end,
                    historical_fcff=float(y.historical_fcff),
                    currency=validated_input.currency,
                    production_status=HistoricalFcffProductionStatusEnum.CALCULATED,
                    confidence=conf_enum,
                    source_phase2c_year_hash=year_hash,
                    component_observation_ids=y.component_observation_ids,
                    tax_policy_version=tax_pol_ver,
                    interest_policy_version=int_pol_ver,
                    quality_flags=mapped_q_flags,
                )
                observations_used.append(obs_used)
            else:
                obs_excl = HistoricalFcffObservationExcluded(
                    fiscal_year=y.fiscal_year,
                    source_period_start=y.period_start,
                    source_period_end=y.period_end,
                    source_phase2c_year_hash=year_hash,
                    exclusion_reason=ObservationExclusionReasonEnum.NON_CALCULATED_PHASE2C,
                    source_status=prod_status_val,
                    component_observation_ids=y.component_observation_ids,
                    quality_flags=mapped_q_flags,
                    notes=y.blocking_reasons,
                )
                observations_excluded.append(obs_excl)

        observations_used.sort(key=lambda o: o.fiscal_year)
        observations_excluded.sort(key=lambda o: o.fiscal_year)

        # 3. Check minimum observations and missing recent period
        if len(observations_used) < policy.minimum_calculated_years:
            blocking_reasons.append(
                f"BLOCKED_INSUFFICIENT_CALCULATED_YEARS: Calculated observations count ({len(observations_used)}) < required minimum ({policy.minimum_calculated_years})."
            )
            all_series_years = sorted([y.fiscal_year for y in p2c_series.years])
            used_years = [obs.fiscal_year for obs in observations_used]
            if all_series_years and all_series_years[-1] not in used_years:
                blocking_reasons.append(
                    f"BLOCKED_INCOMPLETE_RECENT_PERIOD: Most recent fiscal period FY{all_series_years[-1]} is not calculated."
                )

        # 4. Check contiguous history
        if policy.require_contiguous_history and len(observations_used) >= 2:
            used_years = [obs.fiscal_year for obs in observations_used]
            min_y = min(used_years)
            max_y = max(used_years)
            expected_span = max_y - min_y + 1
            if len(used_years) != expected_span:
                internal_gaps = expected_span - len(used_years)
                blocking_reasons.append(
                    f"BLOCKED_NONCONTIGUOUS_HISTORY: Non-contiguous history detected: {internal_gaps} internal gap(s) between FY{min_y} and FY{max_y}."
                )

        # 5. Methodological Evaluation (Certification v2 vs Legacy Fallback)
        if cert_v2 is not None:
            # Certification v2 consumption mode
            cert_st = (
                cert_v2.methodological_certification_status.value
                if hasattr(cert_v2.methodological_certification_status, "value")
                else str(cert_v2.methodological_certification_status)
            )
            review_elig = (
                cert_v2.productive_methodology_review_eligibility.value
                if hasattr(cert_v2.productive_methodology_review_eligibility, "value")
                else str(cert_v2.productive_methodology_review_eligibility)
            )

            if cert_st != "CERTIFIED" or review_elig != "ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW":
                blocking_reasons.append(
                    f"BLOCKED_METHODOLOGICAL_CERTIFICATION: Status is {cert_st}, review eligibility is {review_elig}."
                )
                for r in cert_v2.blocking_reasons:
                    if r not in blocking_reasons:
                        blocking_reasons.append(r)

            econ_class = cert_v2.economic_classification
            if econ_class not in policy.allowed_classifications:
                blocking_reasons.append(
                    f"BLOCKED_ECONOMIC_CLASSIFICATION: Economic classification '{econ_class}' not in allowed classifications {policy.allowed_classifications}."
                )

            cycle_cov_val = (
                cert_v2.cycle_coverage_assessment.cycle_coverage_status.value
                if hasattr(cert_v2.cycle_coverage_assessment.cycle_coverage_status, "value")
                else str(cert_v2.cycle_coverage_assessment.cycle_coverage_status)
            )
            period_comp_val = (
                cert_v2.period_comparability_assessment.period_comparability_status.value
                if hasattr(cert_v2.period_comparability_assessment.period_comparability_status, "value")
                else str(cert_v2.period_comparability_assessment.period_comparability_status)
            )
            sb_val = (
                cert_v2.structural_break_assessment.structural_break_status.value
                if hasattr(cert_v2.structural_break_assessment.structural_break_status, "value")
                else str(cert_v2.structural_break_assessment.structural_break_status)
            )
            sel_bias_val = (
                cert_v2.selection_bias_assessment.selection_bias_status.value
                if hasattr(cert_v2.selection_bias_assessment.selection_bias_status, "value")
                else str(cert_v2.selection_bias_assessment.selection_bias_status)
            )

            role_assessment = NormalizationRoleAssessment.evaluate(
                economic_classification=econ_class,
                behavior_assessment_status="PRELIMINARY",
                cycle_coverage_status=cycle_cov_val,
                structural_break_status=sb_val,
                selection_bias_status=sel_bias_val,
            )
            if role_assessment.role_assignment_status == RoleAssignmentStatusEnum.BLOCKED:
                for reason in role_assessment.blocking_reasons:
                    if reason not in blocking_reasons:
                        blocking_reasons.append(reason)
        else:
            # Legacy fallback mode (v1 logic)
            mv_val = (
                p3a_assessment.methodological_validity_status.value
                if hasattr(p3a_assessment.methodological_validity_status, "value")
                else str(p3a_assessment.methodological_validity_status)
            )
            allowed_mv = {"DIAGNOSTIC_VALID"}
            if hasattr(policy, "allow_diagnostic_limited") and getattr(policy, "allow_diagnostic_limited"):
                allowed_mv.add("DIAGNOSTIC_LIMITED_ALLOWED_BY_POLICY")

            if policy.require_phase3a_methodological_validity and mv_val not in allowed_mv:
                blocking_reasons.append(
                    f"BLOCKED_PHASE3A_METHODOLOGICAL_VALIDITY: Phase 3A methodological validity status is {mv_val}."
                )

            if policy.require_comparable_periods:
                raw_comp = getattr(p3a_assessment, "period_comparability_status", None)
                comp_status = (
                    raw_comp.value
                    if hasattr(raw_comp, "value")
                    else (str(raw_comp) if raw_comp is not None else None)
                )
                if not comp_status or comp_status in ("NOT_AVAILABLE", "NOT_EVALUATED", "None"):
                    blocking_reasons.append(
                        "BLOCKED_INCOMPLETE_OR_NONCOMPARABLE_HISTORY: period_comparability_status is NOT_AVAILABLE in Phase 3A contract (mandatory upstream gate not evaluated)."
                    )
                    blocking_reasons.append(
                        "BLOCKED_POLICY_REQUIREMENTS_NOT_MET: Required policy gate period_comparability_status is NOT_AVAILABLE."
                    )
                elif comp_status != "COMPARABLE":
                    blocking_reasons.append(
                        f"BLOCKED_INCOMPLETE_OR_NONCOMPARABLE_HISTORY: period_comparability_status is {comp_status}, expected COMPARABLE."
                    )
                    blocking_reasons.append(
                        f"BLOCKED_POLICY_REQUIREMENTS_NOT_MET: Required policy gate period_comparability_status is {comp_status}."
                    )

            prelim = p3a_assessment.preliminary_behavior_assessment
            econ_class = (
                prelim.computed_classification.value
                if (prelim and hasattr(prelim.computed_classification, "value"))
                else (str(prelim.computed_classification) if prelim else None)
            )
            if econ_class not in policy.allowed_classifications:
                blocking_reasons.append(
                    f"BLOCKED_ECONOMIC_CLASSIFICATION: Economic classification '{econ_class}' not in allowed classifications {policy.allowed_classifications}."
                )

            sb_val = (
                p3a_assessment.selection_bias_status.value
                if hasattr(p3a_assessment.selection_bias_status, "value")
                else str(p3a_assessment.selection_bias_status)
            )
            if policy.require_no_systematic_selection_bias and sb_val != "RANDOM_OR_IMMATERIAL":
                if sb_val == "SYSTEMATIC_TAX_EXCLUSION":
                    blocking_reasons.append("BLOCKED_SYSTEMATIC_TAX_EXCLUSION: Systematic tax exclusion detected.")
                else:
                    blocking_reasons.append(f"BLOCKED_SYSTEMATIC_SELECTION_BIAS: Selection bias status is {sb_val}.")

            b_status = (
                p3a_assessment.behavior_assessment_status.value
                if hasattr(p3a_assessment.behavior_assessment_status, "value")
                else str(p3a_assessment.behavior_assessment_status)
            )
            st_val = "NO_BREAK_DETECTED"
            if prelim and hasattr(prelim, "structural_break") and prelim.structural_break:
                st_raw = prelim.structural_break.status
                st_val = st_raw.value if hasattr(st_raw, "value") else str(st_raw)

            if b_status == "STRUCTURAL_BREAK_UNRESOLVED":
                blocking_reasons.append(
                    "BLOCKED_STRUCTURAL_BREAK_UNRESOLVED: Structural break unresolved in preliminary behavior assessment."
                )
            elif policy.require_no_structural_break and st_val != "NO_BREAK_DETECTED":
                blocking_reasons.append(f"BLOCKED_STRUCTURAL_BREAK: Structural break status is {st_val}.")

            if b_status == "DISTORTED_BY_MISSING_YEARS":
                blocking_reasons.append(
                    "BLOCKED_DISTORTED_BY_MISSING_YEARS: Series distorted by missing historical years."
                )
            elif b_status in {"INSUFFICIENT_HISTORY", "DISALLOWED"}:
                blocking_reasons.append(f"BLOCKED_{b_status}: Behavior assessment status is {b_status}.")

            cycle_coverage_status = "NOT_APPLICABLE"
            if econ_class == "CYCLICAL":
                raw_cycle = getattr(p3a_assessment, "cycle_coverage_status", None)
                cycle_coverage_status = (
                    raw_cycle.value
                    if hasattr(raw_cycle, "value")
                    else (str(raw_cycle) if raw_cycle is not None else "NOT_AVAILABLE")
                )
                if not raw_cycle or cycle_coverage_status in ("NOT_AVAILABLE", "NOT_EVALUATED", "None"):
                    cycle_coverage_status = "NOT_AVAILABLE"
                    blocking_reasons.append(
                        "BLOCKED_CYCLE_COVERAGE: cycle_coverage_status is NOT_AVAILABLE in Phase 3A contract (mandatory upstream gate not evaluated)."
                    )
                    blocking_reasons.append(
                        "BLOCKED_POLICY_REQUIREMENTS_NOT_MET: Required policy gate cycle_coverage_status is NOT_AVAILABLE."
                    )
                elif cycle_coverage_status != "FULL_CYCLE":
                    blocking_reasons.append(
                        f"BLOCKED_CYCLE_COVERAGE: CYCLICAL classification requires explicit FULL_CYCLE, got '{cycle_coverage_status}'."
                    )
                    blocking_reasons.append(
                        f"BLOCKED_POLICY_REQUIREMENTS_NOT_MET: Required policy gate cycle_coverage_status is {cycle_coverage_status}."
                    )

            structural_break_status = (
                "NOT_DETECTED"
                if (st_val == "NO_BREAK_DETECTED" and b_status != "STRUCTURAL_BREAK_UNRESOLVED")
                else "DETECTED"
            )
            role_assessment = NormalizationRoleAssessment.evaluate(
                economic_classification=econ_class,
                behavior_assessment_status=b_status,
                cycle_coverage_status=cycle_coverage_status,
                structural_break_status=structural_break_status,
                selection_bias_status=sb_val,
            )
            if role_assessment.role_assignment_status == RoleAssignmentStatusEnum.BLOCKED:
                for reason in role_assessment.blocking_reasons:
                    if reason not in blocking_reasons:
                        blocking_reasons.append(reason)

        # 6. Final eligibility and median calculation
        if blocking_reasons:
            eligibility = MethodologicalEligibilityEnum.BLOCKED
            normalized_fcff_value = None
            assigned_method = None
        else:
            eligibility = MethodologicalEligibilityEnum.ELIGIBLE
            assigned_method = NormalizationMethodEnum.HISTORICAL_MEDIAN
            fcff_vals = [obs.historical_fcff for obs in observations_used]
            normalized_fcff_value = float(statistics.median(fcff_vals))

        result = ProductiveFcffNormalization(
            ticker=validated_input.ticker,
            cik=validated_input.cik,
            legal_name=validated_input.legal_name,
            policy_id=policy.policy_id,
            policy_version=policy.version,
            policy_hash=policy.artifact_content_hash or policy.compute_canonical_hash(),
            normalization_method=assigned_method,
            normalization_role_assessment=role_assessment,
            methodological_eligibility=eligibility,
            productive_normalized_fcff=normalized_fcff_value,
            currency=validated_input.currency,
            observations_used=observations_used,
            observations_excluded=observations_excluded,
            source_phase2c_artifact_reference=validated_input.p2c_artifact_reference,
            source_phase2c_artifact_hash=validated_input.p2c_artifact_physical_hash,
            source_phase2c_canonical_hash=validated_input.p2c_canonical_hash,
            source_phase3a_assessment_reference=validated_input.p3a_assessment_reference,
            source_phase3a_assessment_hash=validated_input.p3a_assessment_physical_hash,
            source_phase3a_canonical_hash=validated_input.p3a_canonical_hash,
            source_reconciliation_status=validated_input.source_reconciliation_status,
            source_certification_v2_reference=validated_input.certification_reference,
            source_certification_v2_hash=validated_input.certification_filesystem_sha256,
            source_certification_v2_canonical_hash=validated_input.certification_canonical_hash,
            certification_status=cert_v2.methodological_certification_status.value if cert_v2 else None,
            valuation_eligibility="NOT_AUTHORIZED",
            dcf_connection="NOT_IMPLEMENTED",
            blocking_reasons=blocking_reasons,
            artifact_content_hash=None,
        )
        result.artifact_content_hash = result.compute_canonical_hash()
        return result
