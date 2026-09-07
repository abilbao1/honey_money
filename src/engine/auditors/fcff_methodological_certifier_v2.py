import json
import hashlib
from datetime import datetime, timezone, date
from typing import List, Dict, Any, Optional

from src.engine.contracts.fcff_methodological_certification_v2 import (
    FcffMethodologicalCertificationV2,
    FcffMethodologicalCertificationPolicyV2,
    MethodologicalCertificationStatusEnum,
    ProductiveMethodologyReviewEligibilityEnum,
    ValuationEligibilityEnum,
    CycleCoverageStatusEnum,
    PeriodComparabilityStatusEnum,
    BoundaryGapClassificationEnum,
    StructuralBreakStatusV2Enum,
    SelectionBiasStatusV2Enum,
    TaxReconstructionStatusEnum,
    CertificationEvidenceReference,
    CycleCoverageAssessment,
    PeriodBoundaryGap,
    PeriodComparabilityAssessment,
    StructuralBreakCertificationAssessment,
    SelectionBiasCertificationAssessment,
    TaxReconstructionAssessment,
)
from src.engine.loaders.methodological_certification_input_loader_v2 import (
    MethodologicalCertificationValidatedInputV2,
)


class FcffMethodologicalCertifierV2:
    def __init__(self, policy: Optional[FcffMethodologicalCertificationPolicyV2] = None):
        self.policy = policy

    def certify(
        self,
        validated_input: MethodologicalCertificationValidatedInputV2,
        policy: Optional[FcffMethodologicalCertificationPolicyV2] = None,
    ) -> FcffMethodologicalCertificationV2:
        """
        Evaluates structured evidence from Phase 2C and Phase 3A v1 against
        the versioned methodological certification policy v2.
        Operates strictly on validated inputs and policy rules (zero ticker-specific logic).
        """
        pol = policy or validated_input.policy or self.policy
        if pol is None:
            raise ValueError("ERR_POLICY_MISSING: Certification policy must be provided.")

        p2c = validated_input.p2c_series
        p3a = validated_input.p3a_assessment

        blocking_reasons: List[str] = []
        evidence_references: List[CertificationEvidenceReference] = []

        # 1. Source integrity and reconciliation check
        source_recon = validated_input.source_reconciliation_status
        if source_recon != "EXACT_MATCH":
            blocking_reasons.append(
                f"BLOCKED_SOURCE_RECONCILIATION: Source reconciliation is {source_recon}, expected EXACT_MATCH."
            )

        evidence_references.append(
            CertificationEvidenceReference(
                source_artifact_reference=validated_input.p2c_artifact_reference,
                source_artifact_filesystem_sha256=validated_input.p2c_artifact_physical_hash,
                source_artifact_canonical_hash=validated_input.p2c_canonical_hash,
                source_contract_version=getattr(p2c, "policy_version", "1.0.0"),
                source_field_path="upstream_artifact_hash",
                observed_value=p2c.upstream_artifact_hash,
                evidence_role="PHASE2C_UPSTREAM_HASH",
            )
        )
        evidence_references.append(
            CertificationEvidenceReference(
                source_artifact_reference=validated_input.p3a_assessment_reference,
                source_artifact_filesystem_sha256=validated_input.p3a_assessment_physical_hash,
                source_artifact_canonical_hash=validated_input.p3a_canonical_hash,
                source_contract_version=getattr(p3a, "policy_version", "1.0.0"),
                source_field_path="source_historical_contract_hash",
                observed_value=p3a.source_historical_contract_hash,
                evidence_role="PHASE3A_UPSTREAM_HASH",
            )
        )

        # 2. Economic classification extraction
        prelim = p3a.preliminary_behavior_assessment
        econ_class = (
            prelim.computed_classification.value
            if (prelim and hasattr(prelim.computed_classification, "value"))
            else (str(prelim.computed_classification) if prelim else "INSUFFICIENT_EVIDENCE")
        )
        evidence_references.append(
            CertificationEvidenceReference(
                source_artifact_reference=validated_input.p3a_assessment_reference,
                source_artifact_filesystem_sha256=validated_input.p3a_assessment_physical_hash,
                source_artifact_canonical_hash=validated_input.p3a_canonical_hash,
                source_contract_version=getattr(p3a, "policy_version", "1.0.0"),
                source_field_path="preliminary_behavior_assessment.computed_classification",
                observed_value=econ_class,
                evidence_role="ECONOMIC_CLASSIFICATION",
            )
        )

        # 3. Period counts
        periods_present_count = len(p2c.years)
        productive_periods_count = sum(
            1
            for y in p2c.years
            if (
                y.production_status.value
                if hasattr(y.production_status, "value")
                else str(y.production_status)
            )
            == "CALCULATED"
        )
        non_productive_periods_count = periods_present_count - productive_periods_count

        # 4. Period Comparability Assessment
        sorted_years = sorted(p2c.years, key=lambda y: y.fiscal_year)
        periods_evaluated = [y.fiscal_year for y in sorted_years]
        period_lengths_days: Dict[str, int] = {}
        boundary_gaps: List[PeriodBoundaryGap] = []
        internal_gaps = 0
        overlaps = 0
        fiscal_calendar_changes: List[str] = []
        transition_periods: List[str] = []
        non_comparable_years: List[int] = []
        comparability_blocking: List[str] = []

        for i, y in enumerate(sorted_years):
            d_start = y.period_start if isinstance(y.period_start, date) else date.fromisoformat(str(y.period_start))
            d_end = y.period_end if isinstance(y.period_end, date) else date.fromisoformat(str(y.period_end))
            l_days = (d_end - d_start).days + 1
            period_lengths_days[f"FY{y.fiscal_year}"] = l_days

            evidence_references.append(
                CertificationEvidenceReference(
                    source_artifact_reference=validated_input.p2c_artifact_reference,
                    source_artifact_filesystem_sha256=validated_input.p2c_artifact_physical_hash,
                    source_artifact_canonical_hash=validated_input.p2c_canonical_hash,
                    source_contract_version=getattr(p2c, "policy_version", "1.0.0"),
                    source_field_path=f"years[{i}].(period_start,period_end,production_status)",
                    observed_value={
                        "fiscal_year": y.fiscal_year,
                        "period_start": str(d_start),
                        "period_end": str(d_end),
                        "production_status": y.production_status.value if hasattr(y.production_status, "value") else str(y.production_status),
                    },
                    evidence_role="PERIOD_CHRONOLOGY",
                )
            )

            if l_days < pol.annual_period_length_min_days or l_days > pol.annual_period_length_max_days:
                comparability_blocking.append(
                    f"FY{y.fiscal_year} length {l_days} days outside [{pol.annual_period_length_min_days}, {pol.annual_period_length_max_days}]."
                )
                non_comparable_years.append(y.fiscal_year)

            prod_st = y.production_status.value if hasattr(y.production_status, "value") else str(y.production_status)
            if prod_st == "NOT_CALCULATED_NON_COMPARABLE_PERIOD":
                non_comparable_years.append(y.fiscal_year)
                comparability_blocking.append(f"FY{y.fiscal_year} source marked NOT_CALCULATED_NON_COMPARABLE_PERIOD.")

            if i > 0:
                prev_y = sorted_years[i - 1]
                prev_end = prev_y.period_end if isinstance(prev_y.period_end, date) else date.fromisoformat(str(prev_y.period_end))
                gap_days = (d_start - prev_end).days - 1

                if gap_days < 0:
                    bg_class = BoundaryGapClassificationEnum.OVERLAP
                    overlaps += 1
                    comparability_blocking.append(
                        f"Overlap detected between FY{prev_y.fiscal_year} and FY{y.fiscal_year} ({gap_days} days)."
                    )
                elif gap_days == 0:
                    bg_class = BoundaryGapClassificationEnum.CONTIGUOUS
                elif gap_days <= pol.allowed_period_boundary_gap_days:
                    bg_class = BoundaryGapClassificationEnum.TOLERATED_GAP
                else:
                    bg_class = BoundaryGapClassificationEnum.MATERIAL_GAP
                    internal_gaps += 1
                    comparability_blocking.append(
                        f"Material boundary gap of {gap_days} days between FY{prev_y.fiscal_year} and FY{y.fiscal_year} exceeds allowed {pol.allowed_period_boundary_gap_days} days."
                    )
                    fiscal_calendar_changes.append(f"CALENDAR_CHANGE_FY{prev_y.fiscal_year}_FY{y.fiscal_year}_{gap_days}_DAYS")

                boundary_gaps.append(
                    PeriodBoundaryGap(
                        previous_fiscal_year=prev_y.fiscal_year,
                        next_fiscal_year=y.fiscal_year,
                        previous_period_end=prev_end,
                        next_period_start=d_start,
                        boundary_gap_days=gap_days,
                        classification=bg_class,
                    )
                )

        if internal_gaps == 0 and overlaps == 0 and len(transition_periods) == 0 and len(non_comparable_years) == 0 and len(comparability_blocking) == 0:
            period_comp_status = PeriodComparabilityStatusEnum.COMPARABLE
            comp_confidence = "HIGH"
        elif internal_gaps > 0 or overlaps > 0 or len(non_comparable_years) > 0:
            period_comp_status = PeriodComparabilityStatusEnum.NON_COMPARABLE
            comp_confidence = "HIGH"
        else:
            period_comp_status = PeriodComparabilityStatusEnum.MIXED_COMPARABILITY
            comp_confidence = "MEDIUM"

        period_comparability_assessment = PeriodComparabilityAssessment(
            period_comparability_status=period_comp_status,
            periods_evaluated=periods_evaluated,
            period_lengths_days=period_lengths_days,
            boundary_gaps=boundary_gaps,
            internal_gaps=internal_gaps,
            overlaps=overlaps,
            fiscal_calendar_changes=fiscal_calendar_changes,
            transition_periods=transition_periods,
            non_comparable_years=non_comparable_years,
            comparability_rule_id="PCR-01",
            comparability_rule_version="2.0.0",
            evidence_source_fields=["years.period_start", "years.period_end", "years.production_status"],
            confidence=comp_confidence,
            blocking_reasons=comparability_blocking,
        )

        # 5. Cycle Coverage Assessment
        cycle_blocking: List[str] = []
        if econ_class != "CYCLICAL":
            cycle_cov_status = CycleCoverageStatusEnum.NOT_APPLICABLE
            cycle_assessment = CycleCoverageAssessment(
                cycle_coverage_status=cycle_cov_status,
                reversal_detected=False,
                cycle_phase_observation_count=0,
                distinct_cycle_phase_count=0,
                cycle_sequence_valid=False,
                minimum_cycle_evidence_satisfied=False,
                cycle_phases=[],
                periods_evaluated=periods_evaluated,
                evidence_source_fields=["preliminary_behavior_assessment.computed_classification"],
                assessment_rule_id="CCR-NA",
                assessment_rule_version="2.0.0",
                confidence="HIGH",
                blocking_reasons=[],
            )
        else:
            ev = getattr(prelim, "classification_evidence", None) if prelim else None
            rev_det = getattr(ev, "reversal_detected", False) if ev else False
            seq_val = getattr(ev, "cycle_sequence_valid", False) if ev else False
            min_ev = getattr(ev, "minimum_cycle_evidence_satisfied", False) if ev else False

            raw_phases = []
            if ev and hasattr(ev, "cycle_phases") and ev.cycle_phases:
                for p in ev.cycle_phases:
                    ph = getattr(p, "phase", None) or getattr(p, "value", None) or str(p)
                    raw_phases.append(str(ph.value if hasattr(ph, "value") else ph))

            distinct_phases = list(dict.fromkeys(raw_phases))
            cycle_phase_obs_count = len(raw_phases)
            distinct_cycle_phase_count = len(distinct_phases)

            evidence_references.append(
                CertificationEvidenceReference(
                    source_artifact_reference=validated_input.p3a_assessment_reference,
                    source_artifact_filesystem_sha256=validated_input.p3a_assessment_physical_hash,
                    source_artifact_canonical_hash=validated_input.p3a_canonical_hash,
                    source_contract_version=getattr(p3a, "policy_version", "1.0.0"),
                    source_field_path="preliminary_behavior_assessment.classification_evidence",
                    observed_value={
                        "reversal_detected": rev_det,
                        "cycle_sequence_valid": seq_val,
                        "minimum_cycle_evidence_satisfied": min_ev,
                        "cycle_phases": raw_phases,
                    },
                    evidence_role="CYCLICAL_BEHAVIOR_EVIDENCE",
                )
            )

            # Sequence verification: compress consecutive duplicates
            compressed_phases = []
            for ph in raw_phases:
                if not compressed_phases or compressed_phases[-1] != ph:
                    compressed_phases.append(ph)

            seq_matches = compressed_phases == pol.required_full_cycle_sequence
            has_required_phases = all(req in distinct_phases for req in pol.required_full_cycle_phases)
            meets_min_phases = distinct_cycle_phase_count >= pol.minimum_required_cycle_phases

            if not rev_det and pol.require_reversal:
                cycle_blocking.append("Cycle reversal not detected in empirical series.")
            if not seq_val and pol.require_valid_sequence:
                cycle_blocking.append("Cycle sequence valid status is false in source evidence.")
            if not min_ev and pol.require_minimum_cycle_evidence:
                cycle_blocking.append("Minimum cycle evidence not satisfied.")
            if not has_required_phases:
                missing = [p for p in pol.required_full_cycle_phases if p not in distinct_phases]
                cycle_blocking.append(f"Missing required cycle phases: {missing}.")
            if not seq_matches:
                cycle_blocking.append(
                    f"Compressed cycle phases {compressed_phases} do not match required sequence {pol.required_full_cycle_sequence}."
                )
            if not meets_min_phases:
                cycle_blocking.append(
                    f"Distinct cycle phase count ({distinct_cycle_phase_count}) < minimum required ({pol.minimum_required_cycle_phases})."
                )

            if not cycle_blocking:
                cycle_cov_status = CycleCoverageStatusEnum.FULL_CYCLE
                cycle_conf = "HIGH"
            elif distinct_cycle_phase_count > 0 or rev_det:
                cycle_cov_status = CycleCoverageStatusEnum.PARTIAL_CYCLE
                cycle_conf = "MEDIUM"
            else:
                cycle_cov_status = CycleCoverageStatusEnum.NO_CYCLE_DETECTED
                cycle_conf = "LOW"

            cycle_assessment = CycleCoverageAssessment(
                cycle_coverage_status=cycle_cov_status,
                reversal_detected=rev_det,
                cycle_phase_observation_count=cycle_phase_obs_count,
                distinct_cycle_phase_count=distinct_cycle_phase_count,
                cycle_sequence_valid=seq_val,
                minimum_cycle_evidence_satisfied=min_ev,
                cycle_phases=raw_phases,
                periods_evaluated=periods_evaluated,
                evidence_source_fields=[
                    "classification_evidence.reversal_detected",
                    "classification_evidence.cycle_sequence_valid",
                    "classification_evidence.minimum_cycle_evidence_satisfied",
                    "classification_evidence.cycle_phases",
                ],
                assessment_rule_id="CCR-01",
                assessment_rule_version="2.0.0",
                confidence=cycle_conf,
                blocking_reasons=cycle_blocking,
            )

        # 6. Structural Break Assessment
        sb_status_val = "UNRESOLVED"
        if prelim and hasattr(prelim, "structural_break") and prelim.structural_break:
            raw_sb = prelim.structural_break.status
            sb_status_val = raw_sb.value if hasattr(raw_sb, "value") else str(raw_sb)

        evidence_references.append(
            CertificationEvidenceReference(
                source_artifact_reference=validated_input.p3a_assessment_reference,
                source_artifact_filesystem_sha256=validated_input.p3a_assessment_physical_hash,
                source_artifact_canonical_hash=validated_input.p3a_canonical_hash,
                source_contract_version=getattr(p3a, "policy_version", "1.0.0"),
                source_field_path="preliminary_behavior_assessment.structural_break.status",
                observed_value=sb_status_val,
                evidence_role="STRUCTURAL_BREAK_SOURCE",
            )
        )

        matched_sb_rule = None
        for r in pol.structural_break_mapping_rules:
            if r.source_status == sb_status_val:
                matched_sb_rule = r
                break

        sb_blocking: List[str] = []
        if matched_sb_rule:
            target_sb_status = matched_sb_rule.target_status
            sb_rule_id = matched_sb_rule.rule_id
            sb_rule_ver = matched_sb_rule.rule_version
        else:
            target_sb_status = StructuralBreakStatusV2Enum.NOT_EVALUATED
            sb_rule_id = "SBR-UNMAPPED"
            sb_rule_ver = "1.0.0"
            sb_blocking.append(f"Unmapped structural break source status: {sb_status_val}")

        if target_sb_status != StructuralBreakStatusV2Enum.NOT_DETECTED:
            sb_blocking.append(f"Structural break status is {target_sb_status.value} (source: {sb_status_val}).")

        structural_break_assessment = StructuralBreakCertificationAssessment(
            structural_break_status=target_sb_status,
            source_status=sb_status_val,
            source_field="preliminary_behavior_assessment.structural_break.status",
            source_value=sb_status_val,
            mapping_rule_id=sb_rule_id,
            mapping_rule_version=sb_rule_ver,
            assessment_rule_id="SBA-01",
            source_evidence=prelim.structural_break.evidence_items if (prelim and prelim.structural_break) else [],
            confidence="HIGH" if target_sb_status == StructuralBreakStatusV2Enum.NOT_DETECTED else "MEDIUM",
            blocking_reasons=sb_blocking,
        )

        # 7. Selection Bias Assessment
        raw_sel = p3a.selection_bias_status
        sel_str = raw_sel.value if hasattr(raw_sel, "value") else str(raw_sel)

        evidence_references.append(
            CertificationEvidenceReference(
                source_artifact_reference=validated_input.p3a_assessment_reference,
                source_artifact_filesystem_sha256=validated_input.p3a_assessment_physical_hash,
                source_artifact_canonical_hash=validated_input.p3a_canonical_hash,
                source_contract_version=getattr(p3a, "policy_version", "1.0.0"),
                source_field_path="selection_bias_status",
                observed_value=sel_str,
                evidence_role="SELECTION_BIAS_SOURCE",
            )
        )

        matched_sel_rule = None
        for r in pol.selection_bias_mapping_rules:
            if r.source_status == sel_str:
                matched_sel_rule = r
                break

        sel_blocking: List[str] = []
        if matched_sel_rule:
            target_sel_status = matched_sel_rule.target_status
            sel_rule_id = matched_sel_rule.rule_id
            sel_rule_ver = matched_sel_rule.rule_version
            sel_mapping_status = "MAPPED_BY_POLICY"
        else:
            target_sel_status = SelectionBiasStatusV2Enum.NOT_EVALUATED
            sel_rule_id = "SBM-UNMAPPED"
            sel_rule_ver = "1.0.0"
            sel_mapping_status = "UNMAPPED_SOURCE"
            sel_blocking.append(f"Unmapped selection bias source status: {sel_str}")

        if target_sel_status != SelectionBiasStatusV2Enum.RANDOM_OR_IMMATERIAL:
            sel_blocking.append(f"Selection bias status is {target_sel_status.value} (source: {sel_str}).")

        selection_bias_assessment = SelectionBiasCertificationAssessment(
            selection_bias_status=target_sel_status,
            source_field="selection_bias_status",
            source_value=sel_str,
            mapping_status=sel_mapping_status,
            mapping_rule_id=sel_rule_id,
            mapping_rule_version=sel_rule_ver,
            blocking_reasons=sel_blocking,
        )

        # 8. Tax Reconstruction Assessment
        tax_excluded_years: List[int] = []
        non_tax_excluded_years: List[int] = []
        tax_blocking: List[str] = []

        for y in p2c.years:
            pst = y.production_status.value if hasattr(y.production_status, "value") else str(y.production_status)
            if pst in pol.tax_exclusion_statuses:
                tax_excluded_years.append(y.fiscal_year)
            elif pst != "CALCULATED":
                non_tax_excluded_years.append(y.fiscal_year)

        if not tax_excluded_years:
            tax_recon_status = TaxReconstructionStatusEnum.NOT_REQUIRED
        else:
            # Check if an approved productive reconstruction exists
            has_approved_recon = False  # Currently Phase 3B is diagnostic only; no productive policy selected
            if has_approved_recon:
                tax_recon_status = TaxReconstructionStatusEnum.COMPLETED
            else:
                tax_recon_status = TaxReconstructionStatusEnum.REQUIRED_NOT_COMPLETED
                tax_blocking.append(
                    f"Tax reconstruction required for fiscal years {tax_excluded_years} but no approved productive reconstruction exists."
                )

        tax_reconstruction_assessment = TaxReconstructionAssessment(
            tax_reconstruction_status=tax_recon_status,
            tax_excluded_years=tax_excluded_years,
            non_tax_excluded_years=non_tax_excluded_years,
            reconstruction_artifact_references=[],
            reconstruction_policy_id=None,
            reconstruction_policy_version=None,
            evidence_source_fields=["years.production_status"],
            blocking_reasons=tax_blocking,
        )

        # 9. Aggregate all gate blocking reasons
        for r in comparability_blocking:
            if r not in blocking_reasons:
                blocking_reasons.append(f"BLOCKED_PERIOD_COMPARABILITY: {r}")
        for r in cycle_blocking:
            if r not in blocking_reasons:
                blocking_reasons.append(f"BLOCKED_CYCLE_COVERAGE: {r}")
        for r in sb_blocking:
            if r not in blocking_reasons:
                blocking_reasons.append(f"BLOCKED_STRUCTURAL_BREAK: {r}")
        for r in sel_blocking:
            if r not in blocking_reasons:
                blocking_reasons.append(f"BLOCKED_SELECTION_BIAS: {r}")
        for r in tax_blocking:
            if r not in blocking_reasons:
                blocking_reasons.append(f"BLOCKED_TAX_RECONSTRUCTION: {r}")

        if productive_periods_count < 5:
            blocking_reasons.append(
                f"BLOCKED_INSUFFICIENT_PRODUCTIVE_PERIODS: Productive periods count ({productive_periods_count}) < 5."
            )

        # 10. Global Certification Matrix
        gate_pass = (
            source_recon == "EXACT_MATCH"
            and period_comp_status == PeriodComparabilityStatusEnum.COMPARABLE
            and target_sb_status == StructuralBreakStatusV2Enum.NOT_DETECTED
            and target_sel_status == SelectionBiasStatusV2Enum.RANDOM_OR_IMMATERIAL
            and tax_recon_status in (TaxReconstructionStatusEnum.NOT_REQUIRED, TaxReconstructionStatusEnum.COMPLETED)
            and productive_periods_count >= 5
            and (
                (econ_class == "CYCLICAL" and cycle_cov_status == CycleCoverageStatusEnum.FULL_CYCLE)
                or (econ_class != "CYCLICAL" and cycle_cov_status == CycleCoverageStatusEnum.NOT_APPLICABLE)
            )
        )

        if gate_pass:
            cert_status = MethodologicalCertificationStatusEnum.CERTIFIED
            review_elig = ProductiveMethodologyReviewEligibilityEnum.ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW
            # Invariant: CERTIFIED cannot contain blocking reasons
            blocking_reasons = []
        else:
            if source_recon != "EXACT_MATCH":
                cert_status = MethodologicalCertificationStatusEnum.INVALID_SOURCE
            else:
                cert_status = MethodologicalCertificationStatusEnum.NOT_CERTIFIED
            review_elig = ProductiveMethodologyReviewEligibilityEnum.NOT_ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW

        cert = FcffMethodologicalCertificationV2(
            ticker=validated_input.ticker,
            cik=validated_input.cik,
            legal_name=validated_input.legal_name,
            source_phase2c_run_id=validated_input.source_phase2c_run_id,
            source_phase2c_artifact_reference=validated_input.p2c_artifact_reference,
            source_phase2c_filesystem_sha256=validated_input.p2c_artifact_physical_hash,
            source_phase2c_canonical_hash=validated_input.p2c_canonical_hash,
            source_phase3a_v1_run_id=validated_input.source_phase3a_v1_run_id,
            source_phase3a_v1_artifact_reference=validated_input.p3a_assessment_reference,
            source_phase3a_v1_filesystem_sha256=validated_input.p3a_assessment_physical_hash,
            source_phase3a_v1_canonical_hash=validated_input.p3a_canonical_hash,
            certification_contract_version="2.0.0",
            economic_classification=econ_class,
            periods_present_count=periods_present_count,
            productive_periods_count=productive_periods_count,
            non_productive_periods_count=non_productive_periods_count,
            cycle_coverage_assessment=cycle_assessment,
            period_comparability_assessment=period_comparability_assessment,
            structural_break_assessment=structural_break_assessment,
            selection_bias_assessment=selection_bias_assessment,
            tax_reconstruction_assessment=tax_reconstruction_assessment,
            methodological_certification_status=cert_status,
            productive_methodology_review_eligibility=review_elig,
            valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
            blocking_reasons=blocking_reasons,
            evidence_references=evidence_references,
            artifact_content_hash=None,
        )
        cert.artifact_content_hash = cert.compute_canonical_content_hash()
        return cert
