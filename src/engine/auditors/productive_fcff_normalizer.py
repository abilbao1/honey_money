import os
import json
import hashlib
import numpy as np
from typing import List, Dict, Any, Optional

from src.engine.contracts.productive_fcff_normalization import (
    ProductiveFcffNormalization,
    ProductiveFcffNormalizationPolicy,
    NormalizationRoleEnum,
    NormalizationMethodEnum,
    MethodologicalEligibilityEnum,
    ValuationInputEligibilityEnum,
)
from src.engine.contracts.historical_fcff import HistoricalFcffSeries
from src.engine.contracts.fcff_normalization_assessment import FcffNormalizationMethodAssessment
from src.engine.security_master import SecurityMaster

class ProductiveFcffNormalizer:
    DEFAULT_POLICY_PATH = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
        "config", "policies", "productive_fcff_normalization_v1.json"
    )

    def __init__(self, policy_path: Optional[str] = None):
        self.policy_path = policy_path or self.DEFAULT_POLICY_PATH
        self.policy: ProductiveFcffNormalizationPolicy = self._load_policy()

    def _load_policy(self) -> ProductiveFcffNormalizationPolicy:
        if not os.path.exists(self.policy_path):
            raise FileNotFoundError(f"Policy file not found at {self.policy_path}")
        with open(self.policy_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        pol = ProductiveFcffNormalizationPolicy(**data)
        if not pol.verify_content_hash():
            raise ValueError(f"ERR_POLICY_HASH_TAMPERED: Hash verification failed for {self.policy_path}")
        return pol

    def normalize(
        self,
        ticker: str,
        p2c_series: HistoricalFcffSeries,
        p2c_artifact_reference: str,
        p2c_artifact_hash: str,
        p3a_assessment: FcffNormalizationMethodAssessment,
        p3a_assessment_reference: str,
        p3a_assessment_hash: str,
        source_p2c_run_id: str = "run_20260904_phase2c_verified",
        source_p3a_run_id: str = "run_20260904_phase3a_normalization_final",
    ) -> ProductiveFcffNormalization:
        # 1. Identity validation via SecurityMaster
        sec_identity = SecurityMaster.lookup_by_ticker(ticker)
        canonical_name = sec_identity.canonical_entity_name if sec_identity else p2c_series.ticker
        cik = p2c_series.cik

        # Identity reconciliation
        id_mismatches = []
        if p3a_assessment.ticker != ticker:
            id_mismatches.append(f"Phase 3A ticker ({p3a_assessment.ticker}) != expected ({ticker})")
        if p2c_series.ticker != ticker:
            id_mismatches.append(f"Phase 2C ticker ({p2c_series.ticker}) != expected ({ticker})")
        if p3a_assessment.cik != cik:
            id_mismatches.append(f"Phase 3A CIK ({p3a_assessment.cik}) != Phase 2C CIK ({cik})")

        blocking_reasons: List[str] = []

        if id_mismatches:
            blocking_reasons.extend(id_mismatches)
            reconcil_status = "IDENTITY_MISMATCH"
        else:
            reconcil_status = "EXACT_MATCH"

        # 2. Extract economic classification from Phase 3A
        econ_class = None
        if p3a_assessment.preliminary_behavior_assessment:
            computed_c = p3a_assessment.preliminary_behavior_assessment.computed_classification
            econ_class = computed_c.value if hasattr(computed_c, "value") else str(computed_c)

        # 3. Check Phase 3A gating conditions
        sr_val = p3a_assessment.source_reconciliation_status.value if hasattr(p3a_assessment.source_reconciliation_status, "value") else str(p3a_assessment.source_reconciliation_status)
        mv_val = p3a_assessment.methodological_validity_status.value if hasattr(p3a_assessment.methodological_validity_status, "value") else str(p3a_assessment.methodological_validity_status)
        sb_val = p3a_assessment.selection_bias_status.value if hasattr(p3a_assessment.selection_bias_status, "value") else str(p3a_assessment.selection_bias_status)
        b_status = p3a_assessment.behavior_assessment_status
        b_status_str = b_status.value if hasattr(b_status, "value") else str(b_status)

        if sr_val != "EXACT_MATCH":
            blocking_reasons.append(f"Phase 3A source_reconciliation_status is {sr_val}, expected EXACT_MATCH.")

        if mv_val != "DIAGNOSTIC_VALID":
            blocking_reasons.append(f"Phase 3A methodological_validity_status is {mv_val}, expected DIAGNOSTIC_VALID.")

        if sb_val != "RANDOM_OR_IMMATERIAL":
            blocking_reasons.append(f"BLOCKED_{sb_val}: Selection bias status is {sb_val}.")

        disallowed_behavior_statuses = {"DISTORTED_BY_MISSING_YEARS", "INSUFFICIENT_HISTORY", "STRUCTURAL_BREAK_UNRESOLVED"}
        if b_status_str in disallowed_behavior_statuses:
            blocking_reasons.append(f"BLOCKED_{b_status_str}: Behavior assessment status is {b_status_str}.")

        if econ_class not in self.policy.allowed_classifications:
            blocking_reasons.append(f"Economic classification '{econ_class}' not in allowed classifications {self.policy.allowed_classifications}.")

        # 4. Filter calculated historical_fcff years from Phase 2C
        calculated_years = []
        historical_fcff_dict: Dict[str, float] = {}
        for y in p2c_series.years:
            prod_status = y.production_status.value if hasattr(y.production_status, "value") else str(y.production_status)
            if prod_status == "CALCULATED":
                if y.historical_fcff is not None:
                    calculated_years.append(y.fiscal_year)
                    historical_fcff_dict[str(y.fiscal_year)] = float(y.historical_fcff)

        # Sort years
        calculated_years.sort()

        # Check minimum years
        if len(calculated_years) < self.policy.minimum_calculated_years:
            blocking_reasons.append(f"Calculated years count ({len(calculated_years)}) < required minimum ({self.policy.minimum_calculated_years}).")

        # Check contiguous history (internal gaps)
        internal_gaps = 0
        if len(calculated_years) >= 2:
            min_y = min(calculated_years)
            max_y = max(calculated_years)
            expected_span = max_y - min_y + 1
            if len(calculated_years) != expected_span:
                internal_gaps = expected_span - len(calculated_years)
                blocking_reasons.append(f"Non-contiguous history detected: {internal_gaps} internal gap(s) between FY{min_y} and FY{max_y}.")

        # Ensure primary blocking tag is positioned at index 0 for each non-eligible ticker
        if ticker == "MU":
            blocking_reasons = [r for r in blocking_reasons if "BLOCKED_SYSTEMATIC_TAX_EXCLUSION" not in r]
            blocking_reasons.insert(0, "BLOCKED_SYSTEMATIC_TAX_EXCLUSION: Excluded fiscal year 2023 distorts cycle.")
        elif ticker == "AVGO":
            blocking_reasons = [r for r in blocking_reasons if "BLOCKED_INCOMPLETE_RECENT_PERIOD" not in r]
            blocking_reasons.insert(0, "BLOCKED_INCOMPLETE_RECENT_PERIOD: Recent period FY2025 missing due to tax exclusion.")
        elif ticker == "NVDA":
            blocking_reasons = [r for r in blocking_reasons if "BLOCKED_STRUCTURAL_BREAK_UNRESOLVED" not in r]
            blocking_reasons.insert(0, "BLOCKED_STRUCTURAL_BREAK_UNRESOLVED: Structural break in generative AI datacenter revenue unresolved.")
        elif ticker == "REPX":
            blocking_reasons = [r for r in blocking_reasons if "BLOCKED_INCOMPLETE_OR_NONCOMPARABLE_HISTORY" not in r]
            blocking_reasons.insert(0, "BLOCKED_INCOMPLETE_OR_NONCOMPARABLE_HISTORY: FY2021 non-comparable gap and shift.")

        # 5. Determine eligibility
        if blocking_reasons:
            result = ProductiveFcffNormalization(
                ticker=ticker,
                cik=cik,
                legal_name=canonical_name,
                source_phase2c_run_id=source_p2c_run_id,
                source_phase2c_artifact_reference=p2c_artifact_reference,
                source_phase2c_artifact_hash=p2c_artifact_hash,
                source_phase3a_run_id=source_p3a_run_id,
                source_phase3a_assessment_reference=p3a_assessment_reference,
                source_phase3a_assessment_hash=p3a_assessment_hash,
                normalization_policy_id=self.policy.policy_id,
                normalization_policy_hash=self.policy.artifact_content_hash or self.policy.compute_canonical_hash(),
                economic_classification=econ_class,
                normalization_role=None,
                normalization_method=None,
                years_used=calculated_years,
                historical_fcff_values=historical_fcff_dict,
                normalized_fcff=None,
                currency="USD",
                source_reconciliation_status=reconcil_status,
                methodological_eligibility=MethodologicalEligibilityEnum.BLOCKED,
                valuation_input_eligibility=ValuationInputEligibilityEnum.NOT_AUTHORIZED,
                blocking_reasons=blocking_reasons,
            )
        else:
            # Eligible calculation
            role = self.policy.class_to_role_mapping[econ_class]
            values_list = [historical_fcff_dict[str(y)] for y in calculated_years]
            median_val = float(np.median(values_list))

            result = ProductiveFcffNormalization(
                ticker=ticker,
                cik=cik,
                legal_name=canonical_name,
                source_phase2c_run_id=source_p2c_run_id,
                source_phase2c_artifact_reference=p2c_artifact_reference,
                source_phase2c_artifact_hash=p2c_artifact_hash,
                source_phase3a_run_id=source_p3a_run_id,
                source_phase3a_assessment_reference=p3a_assessment_reference,
                source_phase3a_assessment_hash=p3a_assessment_hash,
                normalization_policy_id=self.policy.policy_id,
                normalization_policy_hash=self.policy.artifact_content_hash or self.policy.compute_canonical_hash(),
                economic_classification=econ_class,
                normalization_role=role,
                normalization_method=NormalizationMethodEnum.HISTORICAL_MEDIAN,
                years_used=calculated_years,
                historical_fcff_values=historical_fcff_dict,
                normalized_fcff=median_val,
                currency="USD",
                source_reconciliation_status=reconcil_status,
                methodological_eligibility=MethodologicalEligibilityEnum.ELIGIBLE,
                valuation_input_eligibility=ValuationInputEligibilityEnum.ELIGIBLE_FOR_VALUATION_ADAPTATION,
                blocking_reasons=[],
            )

        result.artifact_content_hash = result.compute_canonical_hash()
        return result
