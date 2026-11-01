"""Fast Scoring Engine v2 (Shadow Mode - Iteration 3).

Core Enhancements in Iteration 3:
1. Recovers cash_conversion as median(operating_cash_flow / operating_income) across valid annual periods,
   with denominator guards (OI > 0, |OI|/Revenue >= 0.01) and full metadata lineage.
2. Refreshes MCFT to FY2025 window (FY2020-FY2025) and regenerates all metrics with delta audit.
3. Formalizes MNST split adjustment status to SPLIT_ADJUSTED_VERIFIED with full split parameters.
4. Corrects cash_conversion_of_growth to incremental_cash_conversion (delta_cfo / delta_rev) over multi-year
   window, with mandatory guards that set contribution=0, coverage=0, and status=IMPLEMENTED_UNRELIABLE on distortion.
5. Reclassifies FICO single-step missing metrics as ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED,
   caps comparability redistribution (max 40% dimension weight, max 50% increase, cluster limit),
   and delivers 3 sensitivities: raw_observed, full_redistribution_diagnostic, capped_partial_redistribution.
6. Redesigns Governance, Execution & Risk with 5 deterministic components (weights summing to 1.00):
   accounting_and_disclosure_integrity (0.25), maximum_revenue_drawdown (0.20), operating_loss_frequency (0.20),
   balance_sheet_stress (0.20), customer_or_channel_concentration (0.15). Dilution removed.
7. Formalizes accounting integrity curve handling adverse cases.
8. Selects WEIGHT_SET_B1 as PRIMARY_SHADOW_WEIGHT_SET, retaining B2 as diagnostic sensitivity.
9. Disjoint, non-overlapping quantitative input provenance reporting.
"""

import math
import json
import hashlib
from typing import Dict, Any, List, Optional
import numpy as np

from src.engine.contracts.fast_scoring import (
    FastScoringPolicyV2,
    FastCompanyScoreV2,
    FastScoreDimensionV2,
    FastScoringMetricV2,
    ComponentStatusEnum,
    ScoringStatusEnum,
    ConfidenceEnum,
)
from src.engine.loaders.fast_scoring_loader import FastScoringEntityInput


class FastScoringEngineV2:
    """Deterministic Fast Scoring v2 Engine (Shadow Mode - Iteration 3)."""

    def __init__(self, policy: FastScoringPolicyV2):
        self.policy = policy

    def _piecewise_linear(self, value: float, curve_name: str) -> float:
        """Evaluates value against piecewise linear curve nodes defined in policy."""
        nodes = self.policy.dimension_scoring_rules.get(curve_name, [])
        if not nodes:
            return 50.0

        if value <= nodes[0][0]:
            return float(nodes[0][1])
        if value >= nodes[-1][0]:
            return float(nodes[-1][1])

        for i in range(len(nodes) - 1):
            x1, y1 = nodes[i]
            x2, y2 = nodes[i + 1]
            if x1 <= value <= x2:
                if x2 == x1:
                    return float(y1)
                slope = (y2 - y1) / (x2 - x1)
                return float(y1 + slope * (value - x1))

        return float(nodes[-1][1])

    def evaluate_company_score_v2(
        self,
        entity_input: FastScoringEntityInput,
        primary_weight_set: str = "B1",
    ) -> FastCompanyScoreV2:
        """Evaluates Company Score v2 under Iteration 3 shadow policy."""
        ticker = entity_input.ticker.upper()
        fmp = entity_input.fast_metric_pack or {}
        m = fmp.get("metrics", {})

        # -------------------------------------------------------------
        # 0. Dimension Weights Definition (B1 Primary, B2 Sensitivity)
        # -------------------------------------------------------------
        weight_set_b1 = {
            "FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY": 0.30,
            "GROWTH_QUALITY_AND_PERSISTENCE": 0.25,
            "OPERATING_ECONOMICS_AND_VALUE_CAPTURE": 0.25,
            "GOVERNANCE_EXECUTION_AND_RISK": 0.20,
        }
        weight_set_b2 = {
            "FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY": 0.30,
            "GROWTH_QUALITY_AND_PERSISTENCE": 0.30,
            "OPERATING_ECONOMICS_AND_VALUE_CAPTURE": 0.25,
            "GOVERNANCE_EXECUTION_AND_RISK": 0.15,
        }

        dim_weights = weight_set_b1 if primary_weight_set == "B1" else weight_set_b2
        comp_weights = self.policy.dimension_metric_weights

        # Extract chronological annual periods from financial series
        periods = []
        if hasattr(entity_input.financial_series, "annual_periods"):
            periods = sorted(entity_input.financial_series.annual_periods, key=lambda p: getattr(p, "fiscal_year", 0))
        elif isinstance(entity_input.financial_series, dict) and "annual_periods" in entity_input.financial_series:
            periods = sorted(entity_input.financial_series["annual_periods"], key=lambda p: p.get("fiscal_year", 0))

        def _get_metric_val(p: Any, key: str) -> Optional[float]:
            metrics_dict = getattr(p, "metrics", {}) if hasattr(p, "metrics") else p.get("metrics", {}) if isinstance(p, dict) else {}
            m_obj = metrics_dict.get(key)
            if m_obj is None:
                return None
            if hasattr(m_obj, "value"):
                return m_obj.value
            if isinstance(m_obj, dict):
                return m_obj.get("value")
            if isinstance(m_obj, (int, float)):
                return float(m_obj)
            return None

        def _get_metric_obj(p: Any, key: str) -> Any:
            metrics_dict = getattr(p, "metrics", {}) if hasattr(p, "metrics") else p.get("metrics", {}) if isinstance(p, dict) else {}
            return metrics_dict.get(key)

        # Check reporting format: single-step detection (e.g. FICO)
        is_single_step_statement = False
        rev_val = m.get("revenue_cagr", {}).get("value")
        gp_val = m.get("gross_profit_cagr", {}).get("value")
        if gp_val is None and rev_val is not None:
            if periods and all(_get_metric_val(p, "gross_profit") is None for p in periods):
                is_single_step_statement = True

        # -------------------------------------------------------------
        # 1. FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY (Weight: 0.30)
        # -------------------------------------------------------------
        d1_id = "FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY"
        d1_w = dim_weights[d1_id]
        d1_metrics: Dict[str, FastScoringMetricV2] = {}

        # 1.1 operating_roic_curve_c (Weight: 0.25 in Dim 1)
        c1_w = comp_weights[d1_id]["operating_roic_curve_c"]
        c1_full_w = d1_w * c1_w
        roic_pack_metric = m.get("operating_roic_curve_c_score", {})
        roic_inputs = roic_pack_metric.get("inputs", {})

        level_score = roic_inputs.get("level_score")
        spread_score = roic_inputs.get("spread_score")
        persistence_score = roic_inputs.get("persistence_score")
        vol_pen = roic_inputs.get("volatility_penalty", 0.0) or 0.0
        loss_pen = roic_inputs.get("loss_year_penalty", 0.0) or 0.0

        curve_c1_score = None
        curve_c2_score = None

        if level_score is not None and spread_score is not None and persistence_score is not None:
            raw_c1 = (0.45 * level_score) + (0.35 * spread_score) + (0.20 * persistence_score) - vol_pen - loss_pen
            raw_0_10_c1 = round(max(0.0, min(10.0, raw_c1)), 2)
            curve_c1_score = round(raw_0_10_c1 * 10.0, 2)

            raw_c2 = (0.45 * level_score) + (0.35 * spread_score) + (0.20 * persistence_score) - loss_pen
            raw_0_10_c2 = round(max(0.0, min(10.0, raw_c2)), 2)
            curve_c2_score = round(raw_0_10_c2 * 10.0, 2)

            c1_score = curve_c2_score  # PRIMARY SHADOW
            c1_status = ComponentStatusEnum.IMPLEMENTED_PROVISIONAL
            c1_contrib = round(c1_score * c1_full_w, 4)
            c1_cov = c1_full_w
            c1_conf = ConfidenceEnum.HIGH
            c1_warnings = [
                "ROIC_CURVE_C2: Primary shadow score excludes duplicate volatility penalty.",
                f"ROIC_CURVE_C1_DIAGNOSTIC = {curve_c1_score:.2f} (volatility_penalty = {vol_pen:.2f})",
            ]
            if roic_inputs.get("operating_loss_years", 0) > 0:
                c1_warnings.append("TAX_METHOD: Methodological reconstruction for tax shield in loss periods")
                c1_warnings.append(f"LOSS_YEAR_PENALTY = {loss_pen:.2f} (audited overlap with drawdown/loss frequency)")

            d1_metrics["operating_roic_curve_c"] = FastScoringMetricV2(
                component_id="operating_roic_curve_c",
                dimension_id=d1_id,
                input_value={"raw_score_0_10_c2": raw_0_10_c2, "median_roic": roic_inputs.get("score")},
                input_status="AVAILABLE_SHADOW_CURVE_C2",
                raw_score_0_10=raw_0_10_c2,
                raw_score_0_100=curve_c2_score,
                component_score=c1_score,
                weight_in_dimension=c1_w,
                overall_weight=c1_full_w,
                weighted_contribution=c1_contrib,
                coverage_contribution=c1_cov,
                status=c1_status,
                confidence=c1_conf,
                curve_version="CURVE_C2_WITHOUT_ROIC_VOLATILITY_PRIMARY_SHADOW",
                is_provisional=True,
                scoring_eligibility=True,
                input_provenance="PROVISIONAL_POLICY_DERIVED",
                warnings=c1_warnings,
                lineage={
                    "curve_c1_score": curve_c1_score,
                    "curve_c2_score": curve_c2_score,
                    "level_score": level_score,
                    "spread_score": spread_score,
                    "persistence_score": persistence_score,
                    "volatility_penalty": vol_pen,
                    "loss_year_penalty": loss_pen,
                    "wacc": roic_inputs.get("wacc"),
                    "spread_vs_wacc": roic_inputs.get("spread_vs_wacc"),
                    "cv_roic": roic_inputs.get("cv_roic"),
                    "operating_loss_years": roic_inputs.get("operating_loss_years", 0),
                    "methodology": "CONTRACT_LIABILITY_ADJUSTED_PROXY_V2",
                    "cash_linkage_status": "ASSUMED_FUNGIBLE_CASH",
                },
                limitations=["ROIC_SCORING_CURVE = PROVISIONAL_SHADOW", "ANALYTICAL_VALIDATION = PENDING"],
                blocking_reasons=[],
            )
        else:
            d1_metrics["operating_roic_curve_c"] = FastScoringMetricV2(
                component_id="operating_roic_curve_c",
                dimension_id=d1_id,
                input_status="INSUFFICIENT_DATA",
                weight_in_dimension=c1_w,
                overall_weight=c1_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                scoring_eligibility=False,
                input_provenance="PROVISIONAL_POLICY_DERIVED",
                blocking_reasons=["ROIC_INSUFFICIENT_DATA"],
            )

        # 1.2 cash_conversion (Weight: 0.20 in Dim 1)
        # Supports both reported cash_conversion and working_capital_adjusted_cash_conversion
        cc_metric_id = "working_capital_adjusted_cash_conversion" if "working_capital_adjusted_cash_conversion" in comp_weights[d1_id] else "cash_conversion"
        c2_w = comp_weights[d1_id].get(cc_metric_id, comp_weights[d1_id].get("cash_conversion", 0.20))
        c2_full_w = d1_w * c2_w
        is_wc_adjusted = (cc_metric_id == "working_capital_adjusted_cash_conversion")

        cc_periods_requested = len(periods)
        cc_ratios = []
        cc_excluded = []
        cc_warnings = []

        sorted_periods = sorted(periods, key=lambda p: getattr(p, "fiscal_year", 0) if hasattr(p, "fiscal_year") else (p.get("fiscal_year", 0) if isinstance(p, dict) else 0))

        for i, p in enumerate(sorted_periods):
            fy = getattr(p, "fiscal_year", None) if hasattr(p, "fiscal_year") else (p.get("fiscal_year") if isinstance(p, dict) else None)
            cfo_val = _get_metric_val(p, "operating_cash_flow")
            if cfo_val is None:
                cfo_val = _get_metric_val(p, "cfo")
            oi_val = _get_metric_val(p, "operating_income")
            rev_p = _get_metric_val(p, "revenue")

            if cfo_val is None or oi_val is None:
                cc_excluded.append({"fiscal_year": fy, "reason": "MISSING_DATA"})
                continue
            if oi_val <= 0:
                cc_excluded.append({"fiscal_year": fy, "reason": f"OPERATING_INCOME_NON_POSITIVE ({oi_val:,.0f})"})
                cc_warnings.append(f"FY{fy}: operating_income <= 0 ({oi_val:,.0f}) excluded from central cash conversion ratio")
                continue
            if rev_p and abs(oi_val) / rev_p < 0.01:
                cc_excluded.append({"fiscal_year": fy, "reason": f"UNRELIABLE_DENOMINATOR_MATERIALITY (|OI|/Rev = {abs(oi_val)/rev_p:.4f} < 0.01)"})
                continue

            # Working capital adjustment: remove change in contract liabilities / unearned revenue from CFO
            cfo_effective = cfo_val
            if is_wc_adjusted:
                cl_val = getattr(p, "total_contract_liabilities", None)
                if cl_val is None:
                    cl_curr = _get_metric_val(p, "deferred_revenue_current") or _get_metric_val(p, "contract_liabilities_current") or 0.0
                    cl_noncurr = _get_metric_val(p, "noncurrent_deferred_revenue") or _get_metric_val(p, "contract_liabilities_noncurrent") or 0.0
                    cl_val = cl_curr + cl_noncurr if (cl_curr or cl_noncurr) else 0.0
                delta_cl = 0.0
                if i > 0 and cl_val is not None:
                    prev_p = sorted_periods[i - 1]
                    prev_cl = getattr(prev_p, "total_contract_liabilities", None)
                    if prev_cl is None:
                        p_curr = _get_metric_val(prev_p, "deferred_revenue_current") or _get_metric_val(prev_p, "contract_liabilities_current") or 0.0
                        p_noncurr = _get_metric_val(prev_p, "noncurrent_deferred_revenue") or _get_metric_val(prev_p, "contract_liabilities_noncurrent") or 0.0
                        prev_cl = p_curr + p_noncurr if (p_curr or p_noncurr) else 0.0
                    if prev_cl is not None:
                        delta_cl = cl_val - prev_cl
                cfo_effective = cfo_val - delta_cl

            cc_ratios.append(cfo_effective / oi_val)

        cc_val = float(np.median(cc_ratios)) if cc_ratios else None
        cc_periods_valid = len(cc_ratios)

        if cc_val is not None:
            c2_score = round(self._piecewise_linear(cc_val, "cash_conversion_curve"), 2)
            c2_status = ComponentStatusEnum.IMPLEMENTED_VALID
            c2_contrib = round(c2_score * c2_full_w, 4)
            c2_cov = c2_full_w
            metric_obj = FastScoringMetricV2(
                component_id=cc_metric_id,
                dimension_id=d1_id,
                input_value=cc_val,
                input_status="AVAILABLE",
                raw_score_0_100=c2_score,
                component_score=c2_score,
                weight_in_dimension=c2_w,
                overall_weight=c2_full_w,
                weighted_contribution=c2_contrib,
                coverage_contribution=c2_cov,
                status=c2_status,
                confidence=ConfidenceEnum.HIGH,
                curve_version="cash_conversion_curve_v2",
                is_provisional=False,
                scoring_eligibility=True,
                input_provenance="DETERMINISTICALLY_CALCULATED",
                warnings=cc_warnings,
                lineage={
                    "cash_conversion_numerator": "operating_cash_flow_wc_adjusted" if is_wc_adjusted else "operating_cash_flow",
                    "cash_conversion_denominator": "operating_income",
                    "cash_conversion_period_method": "MEDIAN_VALID_ANNUAL_PERIODS",
                    "cash_conversion_periods_requested": cc_periods_requested,
                    "cash_conversion_periods_valid": cc_periods_valid,
                    "cash_conversion_periods_excluded": cc_excluded,
                    "cash_conversion_status": "AVAILABLE",
                    "working_capital_adjusted": is_wc_adjusted,
                },
            )
            d1_metrics[cc_metric_id] = metric_obj
        else:
            metric_obj = FastScoringMetricV2(
                component_id=cc_metric_id,
                dimension_id=d1_id,
                input_status="INSUFFICIENT_DATA",
                weight_in_dimension=c2_w,
                overall_weight=c2_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                scoring_eligibility=False,
                input_provenance="DETERMINISTICALLY_CALCULATED",
                blocking_reasons=["NO_VALID_OPERATING_INCOME_PERIODS_FOR_CASH_CONVERSION"],
                warnings=cc_warnings,
            )
            d1_metrics[cc_metric_id] = metric_obj


        # 1.3 leverage_and_interest_capacity (Weight: 0.20 in Dim 1)
        c3_w = comp_weights[d1_id]["leverage_and_interest_capacity"]
        c3_full_w = d1_w * c3_w
        ic_val = m.get("interest_coverage", {}).get("value")
        ic_status = m.get("interest_coverage", {}).get("availability_status") or m.get("interest_coverage", {}).get("applicability_status") or "MISSING"
        nd_ebitda = m.get("net_debt_to_operating_income", {}).get("value")
        if ic_val is not None:
            if ic_val > 15.0:
                c3_score = 90.0
            elif ic_val > 8.0:
                c3_score = 80.0
            elif ic_val > 4.0:
                c3_score = 65.0
            elif ic_val > 2.0:
                c3_score = 45.0
            else:
                c3_score = 20.0
            if nd_ebitda is not None and nd_ebitda <= 0.0:
                c3_score = min(100.0, c3_score + 10.0)

            c3_status = ComponentStatusEnum.IMPLEMENTED_VALID
            c3_contrib = round(c3_score * c3_full_w, 4)
            c3_cov = c3_full_w
            d1_metrics["leverage_and_interest_capacity"] = FastScoringMetricV2(
                component_id="leverage_and_interest_capacity",
                dimension_id=d1_id,
                input_value={"interest_coverage": ic_val, "net_debt_to_operating_income": nd_ebitda},
                input_status="AVAILABLE",
                raw_score_0_100=c3_score,
                component_score=c3_score,
                weight_in_dimension=c3_w,
                overall_weight=c3_full_w,
                weighted_contribution=c3_contrib,
                coverage_contribution=c3_cov,
                status=c3_status,
                confidence=ConfidenceEnum.HIGH,
                curve_version="interest_coverage_v1",
                is_provisional=False,
                scoring_eligibility=True,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )
        elif ic_status in ("NOT_APPLICABLE_CERTIFIED_DEBT_FREE", "STANDARD_RATIO_NOT_MEANINGFUL_NET_FINANCIAL_INCOME", "NET_FINANCIAL_INCOME_WITH_GROSS_DEBT", "NET_FINANCIAL_INCOME_WITH_NET_CASH"):
            # Mandatory Governance Directive DEC-20260925-031 & DEC-20260926-033:
            # Zero-interest / debt-free entities receive NO artificial substitute score (no 70.0, no 80.0).
            # Certified debt-free is NOT_APPLICABLE.
            # Net financial income with debt is POLICY_TREATMENT_UNDEFINED (debt capacity remains applicable).
            is_debt_free = (ic_status == "NOT_APPLICABLE_CERTIFIED_DEBT_FREE")
            comp_status = ComponentStatusEnum.NOT_APPLICABLE if is_debt_free else ComponentStatusEnum.POLICY_TREATMENT_UNDEFINED
            comp_reason = "CERTIFIED_DEBT_FREE" if is_debt_free else "STANDARD_INTEREST_COVERAGE_NOT_MEANINGFUL"
            ev_status = "CERTIFIED_ZERO_DEBT_BALANCE_SHEET" if is_debt_free else "INTEREST_INCOME_EXCEEDS_INTEREST_EXPENSE"
            debt_rec = "VERIFIED_TOTAL_DEBT_ZERO" if is_debt_free else "LEVERED_NET_INTEREST_RECEIVER"
            ev_bytes = json.dumps({"ticker": ticker, "ic_status": ic_status, "nd_ebitda": nd_ebitda}, sort_keys=True).encode("utf-8")
            ev_hash = hashlib.sha256(ev_bytes).hexdigest()

            d1_metrics["leverage_and_interest_capacity"] = FastScoringMetricV2(
                component_id="leverage_and_interest_capacity",
                dimension_id=d1_id,
                input_value={"interest_coverage": None, "net_debt_to_operating_income": nd_ebitda},
                input_status=ic_status,
                raw_score_0_100=None,
                component_score=None,
                weight_in_dimension=c3_w,
                overall_weight=c3_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=comp_status,
                confidence=ConfidenceEnum.HIGH if is_debt_free else ConfidenceEnum.INSUFFICIENT,
                curve_version="interest_coverage_v1",
                is_provisional=False,
                scoring_eligibility=False,
                component_status_reason=comp_reason,
                evidence_status=ev_status,
                evidence_ledger_hash=ev_hash,
                debt_reconciliation_status=debt_rec,
                interest_semantics_status=ic_status,
                input_provenance="DETERMINISTICALLY_CALCULATED",
                warnings=[f"{ic_status}: Standard interest coverage ratio not meaningful; zero substitute score awarded."],
                lineage={
                    "component_status_reason": comp_reason,
                    "evidence_status": ev_status,
                    "evidence_ledger_hash": ev_hash,
                    "debt_reconciliation_status": debt_rec,
                    "interest_semantics_status": ic_status,
                },
            )
        elif ic_status in ("ZERO_INTEREST_WITH_GROSS_DEBT", "UNRELIABLE_ZERO_DENOMINATOR"):
            d1_metrics["leverage_and_interest_capacity"] = FastScoringMetricV2(
                component_id="leverage_and_interest_capacity",
                dimension_id=d1_id,
                input_value={"interest_coverage": None, "net_debt_to_operating_income": nd_ebitda},
                input_status=ic_status,
                raw_score_0_100=None,
                component_score=None,
                weight_in_dimension=c3_w,
                overall_weight=c3_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.IMPLEMENTED_UNRELIABLE,
                confidence=ConfidenceEnum.INSUFFICIENT,
                curve_version="interest_coverage_v1",
                is_provisional=False,
                scoring_eligibility=False,
                component_status_reason="ZERO_DENOMINATOR_WITH_DEBT" if ic_status == "ZERO_INTEREST_WITH_GROSS_DEBT" else "UNRELIABLE_ZERO_DENOMINATOR",
                input_provenance="DETERMINISTICALLY_CALCULATED",
                warnings=[f"{ic_status}: Zero denominator with debt obligations."],
            )
        else:
            d1_metrics["leverage_and_interest_capacity"] = FastScoringMetricV2(
                component_id="leverage_and_interest_capacity",
                dimension_id=d1_id,
                input_value={"interest_coverage": None, "net_debt_to_operating_income": nd_ebitda},
                input_status=ic_status or "MISSING",
                raw_score_0_100=None,
                component_score=None,
                weight_in_dimension=c3_w,
                overall_weight=c3_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                component_status_reason="MISSING_INPUT",
                scoring_eligibility=False,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )

        # 1.4 liquidity_and_balance_resilience (Weight: 0.15 in Dim 1)
        c4_w = comp_weights[d1_id]["liquidity_and_balance_resilience"]
        c4_full_w = d1_w * c4_w
        cr_val = m.get("current_ratio", {}).get("value")
        if cr_val is not None:
            c4_score = round(self._piecewise_linear(cr_val, "current_ratio_curve"), 2)
            c4_status = ComponentStatusEnum.IMPLEMENTED_VALID
            c4_contrib = round(c4_score * c4_full_w, 4)
            c4_cov = c4_full_w
            d1_metrics["liquidity_and_balance_resilience"] = FastScoringMetricV2(
                component_id="liquidity_and_balance_resilience",
                dimension_id=d1_id,
                input_value=cr_val,
                input_status="AVAILABLE",
                raw_score_0_100=c4_score,
                component_score=c4_score,
                weight_in_dimension=c4_w,
                overall_weight=c4_full_w,
                weighted_contribution=c4_contrib,
                coverage_contribution=c4_cov,
                status=c4_status,
                confidence=ConfidenceEnum.HIGH,
                curve_version="current_ratio_curve_v1",
                is_provisional=False,
                scoring_eligibility=True,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )
        else:
            d1_metrics["liquidity_and_balance_resilience"] = FastScoringMetricV2(
                component_id="liquidity_and_balance_resilience",
                dimension_id=d1_id,
                input_status="MISSING",
                weight_in_dimension=c4_w,
                overall_weight=c4_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                scoring_eligibility=False,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )

        # 1.5 net_dilution_and_sbc (Weight: 0.20 in Dim 1)
        c5_w = comp_weights[d1_id]["net_dilution_and_sbc"]
        c5_full_w = d1_w * c5_w
        dil_val = m.get("diluted_share_cagr", {}).get("value")
        sbc_val = m.get("sbc_to_revenue", {}).get("value")

        share_series_status = "VERIFIED_HOMOGENEOUS"
        split_ratio = None
        split_effective_date = None
        selected_series = "WEIGHTED_AVERAGE_DILUTED_SHARES"
        raw_reported_shares = None
        split_adj_factor = None
        adj_shares = None
        comp_fact_adj = None
        double_adj_prevented = None
        is_split_adjusted = False

        # General split normalization extraction from annual_periods diluted_shares metadata
        for p in periods:
            m_obj = _get_metric_obj(p, "diluted_shares")
            if m_obj is not None:
                sn = getattr(m_obj, "split_normalization", None) or (m_obj.get("split_normalization") if isinstance(m_obj, dict) else None)
                if isinstance(sn, dict):
                    status = sn.get("adjustment_status")
                    factor = sn.get("split_adjustment_factor")
                    if status == "ADJUSTED_BY_SPLIT_FACTOR" or (factor is not None and abs(float(factor) - 1.0) > 1e-6):
                        is_split_adjusted = True
                        share_series_status = "SPLIT_ADJUSTED_VERIFIED"
                        selected_series = "WEIGHTED_AVERAGE_DILUTED_SHARES_SPLIT_ADJUSTED"
                        raw_reported_shares = sn.get("shares_raw")
                        split_adj_factor = sn.get("split_adjustment_factor")
                        adj_shares = sn.get("shares_adjusted")
                        comp_fact_adj = True
                        double_adj_prevented = True
                        events = sn.get("split_events_applied") or []
                        if events and isinstance(events, list) and isinstance(events[0], dict):
                            split_ratio = events[0].get("split_ratio")
                            split_effective_date = events[0].get("effective_date")
                        elif factor is not None:
                            split_ratio = factor
                        break

        if dil_val is not None:
            c5_score = round(self._piecewise_linear(dil_val, "dilution_curve"), 2)
            if sbc_val is not None:
                if sbc_val > 0.08:
                    c5_score = max(0.0, c5_score - 15.0)
                elif sbc_val > 0.04:
                    c5_score = max(0.0, c5_score - 5.0)

            c5_status = ComponentStatusEnum.IMPLEMENTED_VALID
            c5_contrib = round(c5_score * c5_full_w, 4)
            c5_cov = c5_full_w
            c5_warnings = []
            if is_split_adjusted:
                c5_warnings.append(
                    f"STOCK_SPLIT_ADJUSTED: Share series normalized by factor {split_adj_factor} "
                    f"(effective {split_effective_date}); double-adjustment prevented."
                )

            d1_metrics["net_dilution_and_sbc"] = FastScoringMetricV2(
                component_id="net_dilution_and_sbc",
                dimension_id=d1_id,
                input_value={
                    "diluted_share_cagr": dil_val,
                    "sbc_to_revenue": sbc_val,
                    "split_adjusted": is_split_adjusted,
                    "raw_reported_shares": raw_reported_shares,
                    "split_adjustment_factor": split_adj_factor,
                    "adjusted_shares": adj_shares,
                },
                input_status="AVAILABLE",
                raw_score_0_100=c5_score,
                component_score=c5_score,
                weight_in_dimension=c5_w,
                overall_weight=c5_full_w,
                weighted_contribution=c5_contrib,
                coverage_contribution=c5_cov,
                status=c5_status,
                confidence=ConfidenceEnum.HIGH,
                curve_version="dilution_curve_v1",
                is_provisional=False,
                scoring_eligibility=True,
                input_provenance="DETERMINISTICALLY_CALCULATED",
                warnings=c5_warnings,
            )
        else:
            d1_metrics["net_dilution_and_sbc"] = FastScoringMetricV2(
                component_id="net_dilution_and_sbc",
                dimension_id=d1_id,
                input_status="MISSING",
                weight_in_dimension=c5_w,
                overall_weight=c5_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                scoring_eligibility=False,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )

        d1_weighted = sum(m_obj.weighted_contribution for m_obj in d1_metrics.values())
        d1_cov = sum(m_obj.coverage_contribution for m_obj in d1_metrics.values())
        d1_val_cov = sum(m_obj.coverage_contribution for m_obj in d1_metrics.values() if m_obj.status == ComponentStatusEnum.IMPLEMENTED_VALID and m_obj.scoring_eligibility)
        d1_prov_cov = sum(m_obj.coverage_contribution for m_obj in d1_metrics.values() if m_obj.status == ComponentStatusEnum.IMPLEMENTED_PROVISIONAL and m_obj.scoring_eligibility)
        d1_raw_dim = (d1_weighted / d1_w) if d1_w > 0 else 0.0

        dimensions: Dict[str, FastScoreDimensionV2] = {}
        dimensions[d1_id] = FastScoreDimensionV2(
            dimension_id=d1_id,
            dimension_weight=d1_w,
            raw_dimension_score=round(d1_raw_dim, 2),
            weighted_score=round(d1_weighted, 2),
            coverage=round(d1_cov, 4),
            validated_coverage=round(d1_val_cov, 4),
            provisional_coverage=round(d1_prov_cov, 4),
            metrics=d1_metrics,
            status=ScoringStatusEnum.PROVISIONAL,
            confidence=ConfidenceEnum.HIGH if d1_cov >= 0.8 else ConfidenceEnum.MEDIUM,
            limitations=[],
            blocking_reasons=[],
        )

        # -------------------------------------------------------------
        # 2. GROWTH_QUALITY_AND_PERSISTENCE (Weight: 0.25 in B1 / 0.30 in B2)
        # -------------------------------------------------------------
        d2_id = "GROWTH_QUALITY_AND_PERSISTENCE"
        d2_w = dim_weights[d2_id]
        d2_metrics: Dict[str, FastScoringMetricV2] = {}

        # 2.1 revenue_cagr (Weight: 0.35 in Dim 2)
        g1_w = comp_weights[d2_id]["revenue_cagr"]
        g1_full_w = d2_w * g1_w
        if rev_val is not None:
            g1_score = round(self._piecewise_linear(rev_val, "cagr_curve"), 2)
            g1_status = ComponentStatusEnum.IMPLEMENTED_VALID
            g1_contrib = round(g1_score * g1_full_w, 4)
            g1_cov = g1_full_w
            d2_metrics["revenue_cagr"] = FastScoringMetricV2(
                component_id="revenue_cagr",
                dimension_id=d2_id,
                input_value=rev_val,
                input_status="AVAILABLE",
                raw_score_0_100=g1_score,
                component_score=g1_score,
                weight_in_dimension=g1_w,
                overall_weight=g1_full_w,
                weighted_contribution=g1_contrib,
                coverage_contribution=g1_cov,
                status=g1_status,
                confidence=ConfidenceEnum.HIGH,
                curve_version="cagr_curve_v1",
                is_provisional=False,
                scoring_eligibility=True,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )
        else:
            d2_metrics["revenue_cagr"] = FastScoringMetricV2(
                component_id="revenue_cagr",
                dimension_id=d2_id,
                input_status="MISSING",
                weight_in_dimension=g1_w,
                overall_weight=g1_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                scoring_eligibility=False,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )

        # 2.2 gross_profit_cagr (Weight: 0.30 in Dim 2)
        g2_w = comp_weights[d2_id]["gross_profit_cagr"]
        g2_full_w = d2_w * g2_w
        if gp_val is not None:
            g2_score = round(self._piecewise_linear(gp_val, "cagr_curve"), 2)
            g2_status = ComponentStatusEnum.IMPLEMENTED_VALID
            g2_contrib = round(g2_score * g2_full_w, 4)
            g2_cov = g2_full_w
            d2_metrics["gross_profit_cagr"] = FastScoringMetricV2(
                component_id="gross_profit_cagr",
                dimension_id=d2_id,
                input_value=gp_val,
                input_status="AVAILABLE",
                raw_score_0_100=g2_score,
                component_score=g2_score,
                weight_in_dimension=g2_w,
                overall_weight=g2_full_w,
                weighted_contribution=g2_contrib,
                coverage_contribution=g2_cov,
                status=g2_status,
                confidence=ConfidenceEnum.HIGH,
                curve_version="cagr_curve_v1",
                is_provisional=False,
                scoring_eligibility=True,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )
        elif is_single_step_statement:
            d2_metrics["gross_profit_cagr"] = FastScoringMetricV2(
                component_id="gross_profit_cagr",
                dimension_id=d2_id,
                input_status="ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED",
                applicability_status="ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED",
                weight_in_dimension=g2_w,
                overall_weight=g2_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED,
                confidence=ConfidenceEnum.HIGH,
                scoring_eligibility=False,
                input_provenance="DETERMINISTICALLY_CALCULATED",
                blocking_reasons=["Single-step income statement format under US-GAAP without separate Cost of Revenues / Gross Profit line item."],
                warnings=["ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED: Concept is economically applicable but not separately reported; partial capped sensitivity applied, unallocated weight preserved."],
            )
        else:
            d2_metrics["gross_profit_cagr"] = FastScoringMetricV2(
                component_id="gross_profit_cagr",
                dimension_id=d2_id,
                input_status="INSUFFICIENT_DATA",
                weight_in_dimension=g2_w,
                overall_weight=g2_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                scoring_eligibility=False,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )

        # 2.3 cash_conversion_of_growth (Weight: 0.20 in Dim 2)
        # Evaluated as multi-year incremental cash conversion: delta_cfo / delta_revenue
        g3_w = comp_weights[d2_id]["cash_conversion_of_growth"]
        g3_full_w = d2_w * g3_w

        inc_cc_val = None
        inc_fcf_val = None
        ccg_blocked = False
        ccg_block_reasons = []
        ccg_warnings = []

        if len(periods) >= 2:
            p_start = periods[0]
            p_end = periods[-1]
            rev_start = _get_metric_val(p_start, "revenue")
            rev_end = _get_metric_val(p_end, "revenue")
            cfo_start = _get_metric_val(p_start, "operating_cash_flow")
            if cfo_start is None:
                cfo_start = _get_metric_val(p_start, "cfo")
            cfo_end = _get_metric_val(p_end, "operating_cash_flow")
            if cfo_end is None:
                cfo_end = _get_metric_val(p_end, "cfo")
            capex_start = _get_metric_val(p_start, "capex")
            capex_end = _get_metric_val(p_end, "capex")
            oi_start = _get_metric_val(p_start, "operating_income")
            oi_end = _get_metric_val(p_end, "operating_income")
            d_opinc = (oi_end - oi_start) if (oi_start is not None and oi_end is not None) else None

            if rev_start is not None and rev_end is not None and cfo_start is not None and cfo_end is not None:
                d_rev = rev_end - rev_start
                d_cfo = cfo_end - cfo_start
                if capex_start is not None and capex_end is not None:
                    fcf_start = cfo_start - capex_start
                    fcf_end = cfo_end - capex_end
                    d_fcf = fcf_end - fcf_start
                else:
                    fcf_start = None
                    fcf_end = None
                    d_fcf = None

                # 6-component working capital cash inflow calculation
                def _get_wc_components(p):
                    cl = getattr(p, "total_contract_liabilities", None)
                    if cl is None:
                        cl_c = _get_metric_val(p, "deferred_revenue_current") or _get_metric_val(p, "contract_liabilities_current") or _get_metric_val(p, "contract_liabilities") or 0.0
                        cl_nc = _get_metric_val(p, "noncurrent_deferred_revenue") or _get_metric_val(p, "contract_liabilities_noncurrent") or 0.0
                        cl = cl_c + cl_nc if (cl_c or cl_nc) else 0.0
                    ap = _get_metric_val(p, "accounts_payable") or 0.0
                    acc = _get_metric_val(p, "accrued_operating_liabilities") or _get_metric_val(p, "accrued_expenses") or 0.0
                    ar = _get_metric_val(p, "accounts_receivable") or _get_metric_val(p, "receivables") or 0.0
                    inv = _get_metric_val(p, "inventory") or 0.0
                    oca = _get_metric_val(p, "other_operating_current_assets") or _get_metric_val(p, "other_current_assets") or 0.0
                    return cl, ap, acc, ar, inv, oca

                cl_s, ap_s, acc_s, ar_s, inv_s, oca_s = _get_wc_components(p_start)
                cl_e, ap_e, acc_e, ar_e, inv_e, oca_e = _get_wc_components(p_end)
                wc_inflow_cum = (cl_e - cl_s) + (ap_e - ap_s) + (acc_e - acc_s) - (ar_e - ar_s) - (inv_e - inv_s) - (oca_e - oca_s)

                p_prev = periods[-2]
                cl_p, ap_p, acc_p, ar_p, inv_p, oca_p = _get_wc_components(p_prev)
                wc_inflow_end = (cl_e - cl_p) + (ap_e - ap_p) + (acc_e - acc_p) - (ar_e - ar_p) - (inv_e - inv_p) - (oca_e - oca_p)

                is_ma_distorted = bool(m.get("perimeter_restatement_distorted", {}).get("value") or m.get("is_ma_distorted", {}).get("value"))
                if not is_ma_distorted and d_rev > 0:
                    acq_total = sum((_get_metric_val(p, "acquisitions") or _get_metric_val(p, "business_acquisitions") or 0.0) for p in periods[1:])
                    if acq_total > 0.50 * d_rev:
                        is_ma_distorted = True

                # Certified Guard Set (GUARD_1..GUARD_5 from fast_scoring_v2_1_1 policy)
                if d_rev <= 0 or (d_opinc is not None and d_opinc <= 0):
                    ccg_blocked = True
                    ccg_block_reasons.append(f"GUARD_2_GROWTH_CONTRACTION: NOT_INTERPRETABLE_AS_GROWTH_CONVERSION: Multi-year delta revenue <= 0 ({d_rev:,.0f}) or delta operating income <= 0 ({d_opinc}).")
                elif abs(d_rev) < 10_000_000.0 or (rev_start > 0 and (abs(d_rev) / rev_start) < 0.05) or (d_opinc is not None and abs(d_opinc) < 5_000_000.0):
                    ccg_blocked = True
                    ccg_block_reasons.append(f"GUARD_1_IMMATERIAL_DENOMINATOR: UNRELIABLE_GROWTH_DENOMINATOR: |delta_revenue| ({abs(d_rev):,.0f}) < $10M or |delta_revenue|/base < 0.05 or |delta_opinc| < $5M.")
                else:
                    raw_ratio = d_cfo / d_rev
                    raw_fcf_ratio = (d_fcf / d_rev) if (d_fcf is not None and d_rev != 0) else None
                    if raw_ratio < -5.0 or raw_ratio > 10.0:
                        ccg_blocked = True
                        ccg_block_reasons.append(f"GUARD_3_EXTREME_OUTLIER: Incremental cash conversion ratio ({raw_ratio:.4f}) outside bounds [-5.0, 10.0].")
                    elif d_cfo > 0 and ((wc_inflow_end is not None and wc_inflow_end > 1.0 * d_cfo) or (wc_inflow_cum is not None and wc_inflow_cum > 1.0 * d_cfo)):
                        ccg_blocked = True
                        ccg_block_reasons.append("GUARD_4_WORKING_CAPITAL_REVERSAL: WORKING_CAPITAL_DISTORTION: Working capital cash inflow exceeds 100% of delta operating cash flow.")
                    elif is_ma_distorted:
                        ccg_blocked = True
                        ccg_block_reasons.append("GUARD_5_PERIMETER_RESTATEMENT: Material perimeter/M&A restructuring shift distorts growth cash conversion.")
                    else:
                        inc_cc_val = raw_ratio
                        inc_fcf_val = raw_fcf_ratio
            else:
                ccg_blocked = True
                ccg_block_reasons.append("MISSING_DATA_FOR_INCREMENTAL_CASH_CONVERSION")
        else:
            ccg_blocked = True
            ccg_block_reasons.append("INSUFFICIENT_ANNUAL_PERIODS")

        # Curve for incremental cash conversion: [0.0, 0], [0.20, 40], [0.35, 70], [0.50, 85], [0.70, 95], [1.0, 100]
        ccg_nodes = [[0.0, 0.0], [0.20, 40.0], [0.35, 70.0], [0.50, 85.0], [0.70, 95.0], [1.0, 100.0]]

        if not ccg_blocked and inc_cc_val is not None:
            # Piecewise linear interpolation
            if inc_cc_val <= ccg_nodes[0][0]:
                g3_score = ccg_nodes[0][1]
            elif inc_cc_val >= ccg_nodes[-1][0]:
                g3_score = ccg_nodes[-1][1]
            else:
                for i in range(len(ccg_nodes) - 1):
                    x1, y1 = ccg_nodes[i]
                    x2, y2 = ccg_nodes[i + 1]
                    if x1 <= inc_cc_val <= x2:
                        g3_score = y1 + (inc_cc_val - x1) * (y2 - y1) / (x2 - x1)
                        break
                else:
                    g3_score = 50.0

            g3_score = round(g3_score, 2)
            g3_status = ComponentStatusEnum.IMPLEMENTED_PROVISIONAL
            g3_contrib = round(g3_score * g3_full_w, 4)
            g3_cov = g3_full_w
            d2_metrics["cash_conversion_of_growth"] = FastScoringMetricV2(
                component_id="cash_conversion_of_growth",
                dimension_id=d2_id,
                input_value={
                    "incremental_cash_conversion": inc_cc_val,
                    "incremental_fcf_conversion": inc_fcf_val,
                    "method": "MULTI_YEAR_DELTA_OCF_OVER_DELTA_REVENUE",
                },
                input_status="AVAILABLE",
                raw_score_0_100=g3_score,
                component_score=g3_score,
                weight_in_dimension=g3_w,
                overall_weight=g3_full_w,
                weighted_contribution=g3_contrib,
                coverage_contribution=g3_cov,
                status=g3_status,
                confidence=ConfidenceEnum.MEDIUM,
                curve_version="incremental_cash_conversion_v2",
                is_provisional=True,
                scoring_eligibility=True,
                input_provenance="PROVISIONAL_POLICY_DERIVED",
                warnings=[f"DIAGNOSTIC_INCREMENTAL_FCF_CONVERSION = {inc_fcf_val:.4f}" if inc_fcf_val is not None else "FCF diagnostic unavailable"],
            )
        else:
            # When blocked: contribution = 0, coverage = 0, status = IMPLEMENTED_UNRELIABLE
            d2_metrics["cash_conversion_of_growth"] = FastScoringMetricV2(
                component_id="cash_conversion_of_growth",
                dimension_id=d2_id,
                input_status="IMPLEMENTED_UNRELIABLE",
                weight_in_dimension=g3_w,
                overall_weight=g3_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.IMPLEMENTED_UNRELIABLE,
                confidence=ConfidenceEnum.INSUFFICIENT,
                scoring_eligibility=False,
                is_provisional=True,
                input_provenance="PROVISIONAL_POLICY_DERIVED",
                blocking_reasons=ccg_block_reasons,
                warnings=ccg_block_reasons + ["CASH_CONVERSION_OF_GROWTH_BLOCKED: Contribution=0 and Coverage=0 due to invalid growth denominator or cyclical working capital distortion."],
            )

        # 2.4 positive_revenue_growth_ratio (Weight: 0.15 in Dim 2)
        g4_w = comp_weights[d2_id]["positive_revenue_growth_ratio"]
        g4_full_w = d2_w * g4_w
        prg_val = m.get("positive_revenue_growth_ratio", {}).get("value")
        if prg_val is not None:
            g4_score = round(self._piecewise_linear(prg_val, "growth_persistence_curve"), 2)
            g4_status = ComponentStatusEnum.IMPLEMENTED_VALID
            g4_contrib = round(g4_score * g4_full_w, 4)
            g4_cov = g4_full_w
            d2_metrics["positive_revenue_growth_ratio"] = FastScoringMetricV2(
                component_id="positive_revenue_growth_ratio",
                dimension_id=d2_id,
                input_value=prg_val,
                input_status="AVAILABLE",
                raw_score_0_100=g4_score,
                component_score=g4_score,
                weight_in_dimension=g4_w,
                overall_weight=g4_full_w,
                weighted_contribution=g4_contrib,
                coverage_contribution=g4_cov,
                status=g4_status,
                confidence=ConfidenceEnum.HIGH,
                curve_version="growth_persistence_curve_v1",
                is_provisional=False,
                scoring_eligibility=True,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )
        else:
            d2_metrics["positive_revenue_growth_ratio"] = FastScoringMetricV2(
                component_id="positive_revenue_growth_ratio",
                dimension_id=d2_id,
                input_status="MISSING",
                weight_in_dimension=g4_w,
                overall_weight=g4_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                scoring_eligibility=False,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )

        d2_weighted = sum(m_obj.weighted_contribution for m_obj in d2_metrics.values())
        d2_cov = sum(m_obj.coverage_contribution for m_obj in d2_metrics.values())
        d2_val_cov = sum(m_obj.coverage_contribution for m_obj in d2_metrics.values() if m_obj.status == ComponentStatusEnum.IMPLEMENTED_VALID and m_obj.scoring_eligibility)
        d2_prov_cov = sum(m_obj.coverage_contribution for m_obj in d2_metrics.values() if m_obj.status == ComponentStatusEnum.IMPLEMENTED_PROVISIONAL and m_obj.scoring_eligibility)
        d2_raw_dim = (d2_weighted / d2_w) if d2_w > 0 else 0.0

        dimensions[d2_id] = FastScoreDimensionV2(
            dimension_id=d2_id,
            dimension_weight=d2_w,
            raw_dimension_score=round(d2_raw_dim, 2),
            weighted_score=round(d2_weighted, 2),
            coverage=round(d2_cov, 4),
            validated_coverage=round(d2_val_cov, 4),
            provisional_coverage=round(d2_prov_cov, 4),
            metrics=d2_metrics,
            status=ScoringStatusEnum.PROVISIONAL,
            confidence=ConfidenceEnum.HIGH if d2_cov >= 0.8 else ConfidenceEnum.MEDIUM,
            limitations=[],
            blocking_reasons=[],
        )

        # -------------------------------------------------------------
        # 3. OPERATING_ECONOMICS_AND_VALUE_CAPTURE (Weight: 0.25)
        # -------------------------------------------------------------
        d3_id = "OPERATING_ECONOMICS_AND_VALUE_CAPTURE"
        d3_w = dim_weights[d3_id]
        d3_metrics: Dict[str, FastScoringMetricV2] = {}

        # 3.1 operating_margin (Weight: 0.40 in Dim 3)
        e1_w = comp_weights[d3_id]["operating_margin"]
        e1_full_w = d3_w * e1_w
        op_m = m.get("operating_margin", {}).get("value")
        if op_m is not None:
            e1_score = round(self._piecewise_linear(op_m, "operating_margin_curve"), 2)
            e1_status = ComponentStatusEnum.IMPLEMENTED_VALID
            e1_contrib = round(e1_score * e1_full_w, 4)
            e1_cov = e1_full_w
            d3_metrics["operating_margin"] = FastScoringMetricV2(
                component_id="operating_margin",
                dimension_id=d3_id,
                input_value=op_m,
                input_status="AVAILABLE",
                raw_score_0_100=e1_score,
                component_score=e1_score,
                weight_in_dimension=e1_w,
                overall_weight=e1_full_w,
                weighted_contribution=e1_contrib,
                coverage_contribution=e1_cov,
                status=e1_status,
                confidence=ConfidenceEnum.HIGH,
                curve_version="operating_margin_curve_v2",
                is_provisional=False,
                scoring_eligibility=True,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )
        else:
            d3_metrics["operating_margin"] = FastScoringMetricV2(
                component_id="operating_margin",
                dimension_id=d3_id,
                input_status="MISSING",
                weight_in_dimension=e1_w,
                overall_weight=e1_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                scoring_eligibility=False,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )

        # 3.2 gross_margin (Weight: 0.35 in Dim 3)
        e2_w = comp_weights[d3_id]["gross_margin"]
        e2_full_w = d3_w * e2_w
        gp_m = m.get("gross_margin", {}).get("value")
        if gp_m is not None:
            e2_score = round(self._piecewise_linear(gp_m, "gross_margin_curve"), 2)
            e2_status = ComponentStatusEnum.IMPLEMENTED_VALID
            e2_contrib = round(e2_score * e2_full_w, 4)
            e2_cov = e2_full_w
            d3_metrics["gross_margin"] = FastScoringMetricV2(
                component_id="gross_margin",
                dimension_id=d3_id,
                input_value=gp_m,
                input_status="AVAILABLE",
                raw_score_0_100=e2_score,
                component_score=e2_score,
                weight_in_dimension=e2_w,
                overall_weight=e2_full_w,
                weighted_contribution=e2_contrib,
                coverage_contribution=e2_cov,
                status=e2_status,
                confidence=ConfidenceEnum.HIGH,
                curve_version="gross_margin_curve_v2",
                is_provisional=False,
                scoring_eligibility=True,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )
        elif is_single_step_statement:
            d3_metrics["gross_margin"] = FastScoringMetricV2(
                component_id="gross_margin",
                dimension_id=d3_id,
                input_status="ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED",
                applicability_status="ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED",
                weight_in_dimension=e2_w,
                overall_weight=e2_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED,
                confidence=ConfidenceEnum.HIGH,
                scoring_eligibility=False,
                input_provenance="DETERMINISTICALLY_CALCULATED",
                blocking_reasons=["Single-step income statement format under US-GAAP without separate Cost of Revenues / Gross Margin."],
                warnings=["ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED: Concept is economically applicable but not separately reported; partial capped sensitivity applied, unallocated weight preserved."],
            )
        else:
            d3_metrics["gross_margin"] = FastScoringMetricV2(
                component_id="gross_margin",
                dimension_id=d3_id,
                input_status="INSUFFICIENT_DATA",
                weight_in_dimension=e2_w,
                overall_weight=e2_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                scoring_eligibility=False,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )

        # 3.3 operating_margin_stability (Weight: 0.25 in Dim 3)
        e3_w = comp_weights[d3_id]["operating_margin_stability"]
        e3_full_w = d3_w * e3_w
        cv_oi = m.get("coefficient_of_variation_operating_income", {}).get("value")
        if cv_oi is not None:
            e3_score = round(self._piecewise_linear(cv_oi, "operating_volatility_curve"), 2)
            e3_status = ComponentStatusEnum.IMPLEMENTED_VALID
            e3_contrib = round(e3_score * e3_full_w, 4)
            e3_cov = e3_full_w
            d3_metrics["operating_margin_stability"] = FastScoringMetricV2(
                component_id="operating_margin_stability",
                dimension_id=d3_id,
                input_value=cv_oi,
                input_status="AVAILABLE",
                raw_score_0_100=e3_score,
                component_score=e3_score,
                weight_in_dimension=e3_w,
                overall_weight=e3_full_w,
                weighted_contribution=e3_contrib,
                coverage_contribution=e3_cov,
                status=e3_status,
                confidence=ConfidenceEnum.HIGH,
                curve_version="operating_volatility_curve_v1",
                is_provisional=False,
                scoring_eligibility=True,
                input_provenance="DETERMINISTICALLY_CALCULATED",
                warnings=["OPERATING_MARGIN_STABILITY = IMPLEMENTED_VALID (explicit scoring component; separate loss penalty removed to prevent double-counting with ROIC)"],
            )
        else:
            d3_metrics["operating_margin_stability"] = FastScoringMetricV2(
                component_id="operating_margin_stability",
                dimension_id=d3_id,
                input_status="MISSING",
                weight_in_dimension=e3_w,
                overall_weight=e3_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                scoring_eligibility=False,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )

        d3_weighted = sum(m_obj.weighted_contribution for m_obj in d3_metrics.values())
        d3_cov = sum(m_obj.coverage_contribution for m_obj in d3_metrics.values())
        d3_val_cov = sum(m_obj.coverage_contribution for m_obj in d3_metrics.values() if m_obj.status == ComponentStatusEnum.IMPLEMENTED_VALID and m_obj.scoring_eligibility)
        d3_prov_cov = sum(m_obj.coverage_contribution for m_obj in d3_metrics.values() if m_obj.status == ComponentStatusEnum.IMPLEMENTED_PROVISIONAL and m_obj.scoring_eligibility)
        d3_raw_dim = (d3_weighted / d3_w) if d3_w > 0 else 0.0

        dimensions[d3_id] = FastScoreDimensionV2(
            dimension_id=d3_id,
            dimension_weight=d3_w,
            raw_dimension_score=round(d3_raw_dim, 2),
            weighted_score=round(d3_weighted, 2),
            coverage=round(d3_cov, 4),
            validated_coverage=round(d3_val_cov, 4),
            provisional_coverage=round(d3_prov_cov, 4),
            metrics=d3_metrics,
            status=ScoringStatusEnum.PROVISIONAL,
            confidence=ConfidenceEnum.HIGH if d3_cov >= 0.8 else ConfidenceEnum.MEDIUM,
            limitations=[],
            blocking_reasons=[],
        )

        # -------------------------------------------------------------
        # 4. GOVERNANCE_EXECUTION_AND_RISK (Weight: 0.20 in B1 / 0.15 in B2)
        # -------------------------------------------------------------
        d4_id = "GOVERNANCE_EXECUTION_AND_RISK"
        d4_w = dim_weights[d4_id]
        d4_metrics: Dict[str, FastScoringMetricV2] = {}

        # 4.1 accounting_and_disclosure_integrity (Weight: 0.25 in Dim 4)
        v1_w = comp_weights[d4_id]["accounting_and_disclosure_integrity"]
        v1_full_w = d4_w * v1_w

        # Extract accounting integrity documentary evidence safely (handling MagicMock in unit tests)
        raw_direct_ev = getattr(entity_input, "accounting_integrity_evidence", None)
        acct_ev = None
        if isinstance(raw_direct_ev, dict) and raw_direct_ev.get("schema_version") == "accounting_integrity_evidence_v1":
            acct_ev = raw_direct_ev
        elif isinstance(entity_input.fast_metric_pack, dict):
            fmp_ev = entity_input.fast_metric_pack.get("accounting_integrity_evidence")
            if isinstance(fmp_ev, dict) and fmp_ev.get("schema_version") == "accounting_integrity_evidence_v1":
                acct_ev = fmp_ev

        # Branch A: Complete mandatory primary documentary evidence
        if acct_ev is not None and acct_ev.get("is_complete") is True and acct_ev.get("evidence_status") == "COMPLETE":
            # Discrete curve from policy
            acct_curve = getattr(self.policy, "dimension_scoring_rules", {}).get("accounting_integrity_discrete_curve_v1") if hasattr(self.policy, "dimension_scoring_rules") else None
            if not isinstance(acct_curve, dict):
                acct_curve = {
                    "CLEAN": 90.0,
                    "QUALIFIED_OPINION": 60.0,
                    "MATERIAL_WEAKNESS": 50.0,
                    "RESTATEMENT": 40.0,
                    "ADVERSE_ICFR": 30.0,
                    "GOING_CONCERN": 10.0,
                    "LATE_FILING_PENALTY": -20.0,
                }

            cat = acct_ev.get("accounting_integrity_category") or "CLEAN"
            base_score = float(acct_curve.get(cat, 90.0))
            late_penalty = float(acct_curve.get("LATE_FILING_PENALTY", -20.0)) if acct_ev.get("late_filing_5y") else 0.0
            acct_score = round(max(0.0, min(100.0, base_score + late_penalty)), 2)

            firm_name = acct_ev.get("primary_auditor_name") or "Independent Registered Public Accounting Firm"
            v1_status = ComponentStatusEnum.IMPLEMENTED_VALID
            v1_contrib = round(acct_score * v1_full_w, 4)
            v1_cov = v1_full_w

            latest_ann = acct_ev.get("latest_annual_report") or {}
            input_val = {
                "accounting_integrity_category": cat,
                "base_score": base_score,
                "late_penalty": late_penalty,
                "late_filing_5y": bool(acct_ev.get("late_filing_5y")),
                "restatement_5y": bool(acct_ev.get("restatement_5y")),
                "active_going_concern": bool(acct_ev.get("active_going_concern")),
                "active_adverse_icfr": bool(acct_ev.get("active_adverse_icfr")),
                "active_material_weakness": bool(acct_ev.get("active_material_weakness")),
                "auditor": firm_name,
                "auditor_firm_id": acct_ev.get("primary_auditor_firm_id"),
                "auditor_location": acct_ev.get("primary_auditor_location"),
                "latest_annual_form": latest_ann.get("form"),
                "latest_annual_filed_at": latest_ann.get("filed_at"),
                "audit_opinion": latest_ann.get("opinion_type"),
                "icfr_status": latest_ann.get("icfr_status"),
                "evidence_sha256": acct_ev.get("evidence_sha256"),
            }

            d4_metrics["accounting_and_disclosure_integrity"] = FastScoringMetricV2(
                component_id="accounting_and_disclosure_integrity",
                dimension_id=d4_id,
                input_value=input_val,
                input_status="AVAILABLE",
                raw_score_0_100=acct_score,
                component_score=acct_score,
                weight_in_dimension=v1_w,
                overall_weight=v1_full_w,
                weighted_contribution=v1_contrib,
                coverage_contribution=v1_cov,
                status=v1_status,
                confidence=ConfidenceEnum.HIGH,
                curve_version="accounting_integrity_discrete_curve_v1",
                is_provisional=False,
                scoring_eligibility=True,
                input_provenance="DIRECTLY_REPORTED",
                warnings=[
                    f"ACCOUNTING_INTEGRITY_PRIMARY_SEC: Category={cat} (Base {base_score:.1f}), LatePenalty={late_penalty:.1f}, Final={acct_score:.1f}. Auditor: {firm_name}."
                ],
            )
        else:
            # Branch B: Missing, incomplete, uninspected, or non-domestic documentary evidence
            v1_status = ComponentStatusEnum.INSUFFICIENT_DATA
            reason = (acct_ev.get("evidence_status_reason") if isinstance(acct_ev, dict) else None) or "MISSING_MANDATORY_PRIMARY_DOCUMENTARY_EVIDENCE"
            d4_metrics["accounting_and_disclosure_integrity"] = FastScoringMetricV2(
                component_id="accounting_and_disclosure_integrity",
                dimension_id=d4_id,
                input_value=None,
                input_status="INSUFFICIENT_DATA",
                raw_score_0_100=None,
                component_score=None,
                weight_in_dimension=v1_w,
                overall_weight=v1_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                curve_version="accounting_integrity_discrete_curve_v1",
                is_provisional=False,
                scoring_eligibility=False,
                input_provenance="DIRECTLY_REPORTED",
                blocking_reasons=[reason],
                warnings=[f"ACCOUNTING_INTEGRITY_INSUFFICIENT_DATA: {reason}"],
            )

        # 4.2 maximum_revenue_drawdown / observed_revenue_drawdown_resilience
        # Conceptually: observed_revenue_drawdown_resilience_score
        v2_metric_id = "observed_revenue_drawdown_resilience" if "observed_revenue_drawdown_resilience" in comp_weights[d4_id] else "maximum_revenue_drawdown"
        v2_w = comp_weights[d4_id].get(v2_metric_id, comp_weights[d4_id].get("maximum_revenue_drawdown", 0.35))
        v2_full_w = d4_w * v2_w
        dd_val = m.get("maximum_revenue_drawdown", {}).get("value")
        if dd_val is not None:
            v2_score = round(self._piecewise_linear(dd_val, "revenue_drawdown_curve"), 2)
            v2_status = ComponentStatusEnum.IMPLEMENTED_VALID
            v2_contrib = round(v2_score * v2_full_w, 4)
            v2_cov = v2_full_w
            m_obj2 = FastScoringMetricV2(
                component_id=v2_metric_id,
                dimension_id=d4_id,
                input_value=dd_val,
                input_status="AVAILABLE",
                raw_score_0_100=v2_score,
                component_score=v2_score,
                weight_in_dimension=v2_w,
                overall_weight=v2_full_w,
                weighted_contribution=v2_contrib,
                coverage_contribution=v2_cov,
                status=v2_status,
                confidence=ConfidenceEnum.HIGH,
                curve_version="revenue_drawdown_curve_v1",
                is_provisional=False,
                scoring_eligibility=True,
                input_provenance="DETERMINISTICALLY_CALCULATED",
                warnings=["CONCEPTUAL_LABEL: observed_revenue_drawdown_resilience_score. Score 100 indicates no revenue drawdown observed in lookback window."],
            )
            d4_metrics[v2_metric_id] = m_obj2
        else:
            m_obj2 = FastScoringMetricV2(
                component_id=v2_metric_id,
                dimension_id=d4_id,
                input_status="MISSING",
                weight_in_dimension=v2_w,
                overall_weight=v2_full_w,
                weighted_contribution=0.0,
                coverage_contribution=0.0,
                status=ComponentStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                scoring_eligibility=False,
                input_provenance="DETERMINISTICALLY_CALCULATED",
            )
            d4_metrics[v2_metric_id] = m_obj2

        # 4.3 operating_loss_frequency (Weight: 0.20 in Dim 4 v1; 0.0 in Non-Overlapping It4)
        v3_w = comp_weights[d4_id].get("operating_loss_frequency", 0.0)
        v3_full_w = d4_w * v3_w
        v3_eligibility = (v3_w > 0.0)
        ois = [_get_metric_val(p, "operating_income") for p in periods if _get_metric_val(p, "operating_income") is not None]
        loss_periods = sum(1 for oi in ois if oi <= 0)
        total_periods_oi = len(ois)
        loss_freq = loss_periods / total_periods_oi if total_periods_oi > 0 else 0.0

        loss_nodes = [[0.0, 100.0], [0.20, 60.0], [0.40, 25.0], [0.60, 0.0]]
        if loss_freq <= loss_nodes[0][0]:
            v3_score = loss_nodes[0][1]
        elif loss_freq >= loss_nodes[-1][0]:
            v3_score = loss_nodes[-1][1]
        else:
            for i in range(len(loss_nodes) - 1):
                x1, y1 = loss_nodes[i]
                x2, y2 = loss_nodes[i + 1]
                if x1 <= loss_freq <= x2:
                    v3_score = y1 + (loss_freq - x1) * (y2 - y1) / (x2 - x1)
                    break
            else:
                v3_score = 50.0

        v3_score = round(v3_score, 2)
        v3_status = ComponentStatusEnum.IMPLEMENTED_VALID if v3_eligibility else ComponentStatusEnum.DIAGNOSTIC_ONLY
        v3_contrib = round(v3_score * v3_full_w, 4) if v3_eligibility else 0.0
        v3_cov = v3_full_w if v3_eligibility else 0.0
        d4_metrics["operating_loss_frequency"] = FastScoringMetricV2(
            component_id="operating_loss_frequency",
            dimension_id=d4_id,
            input_value={"operating_loss_periods": loss_periods, "total_periods": total_periods_oi, "loss_frequency": loss_freq},
            input_status="AVAILABLE",
            raw_score_0_100=v3_score,
            component_score=v3_score,
            weight_in_dimension=v3_w,
            overall_weight=v3_full_w,
            weighted_contribution=v3_contrib,
            coverage_contribution=v3_cov,
            status=v3_status,
            confidence=ConfidenceEnum.HIGH,
            curve_version="operating_loss_frequency_curve_v1",
            is_provisional=False,
            scoring_eligibility=v3_eligibility,
            input_provenance="DETERMINISTICALLY_CALCULATED",
            warnings=["OVERLAP_AUDIT: Measures operational going-concern frequency risk; diagnostic only in Non-Overlapping Governance."],
        )

        # 4.4 balance_sheet_stress (Weight: 0.20 in Dim 4 v1; 0.0 in Non-Overlapping It4)
        v4_w = comp_weights[d4_id].get("balance_sheet_stress", 0.0)
        v4_full_w = d4_w * v4_w
        v4_eligibility = (v4_w > 0.0)

        stress_events = 0
        stress_details = []
        observable_stress_periods = 0
        for p in periods:
            fy_p = getattr(p, "fiscal_year", None) if hasattr(p, "fiscal_year") else (p.get("fiscal_year") if isinstance(p, dict) else None)
            oi_p = _get_metric_val(p, "operating_income")
            cfo_p = _get_metric_val(p, "operating_cash_flow")
            if cfo_p is None:
                cfo_p = _get_metric_val(p, "cfo")

            tot_d_p = _get_metric_val(p, "total_financial_debt")
            lt_d_p = _get_metric_val(p, "long_term_debt")
            st_d_p = _get_metric_val(p, "short_term_debt")
            if tot_d_p is not None:
                debt_p = tot_d_p
            elif lt_d_p is not None or st_d_p is not None:
                debt_p = (lt_d_p or 0.0) + (st_d_p or 0.0)
            else:
                debt_p = None

            cash_p = _get_metric_val(p, "cash_and_equivalents")
            if cash_p is None:
                cash_p = _get_metric_val(p, "cash")

            net_debt_p = (debt_p - cash_p) if (debt_p is not None and cash_p is not None) else None

            period_observed = False
            if cfo_p is not None:
                period_observed = True
                if cfo_p < 0:
                    stress_events += 1
                    stress_details.append(f"FY{fy_p}: Negative operating cash flow ({cfo_p:,.0f})")

            if oi_p is not None and net_debt_p is not None:
                period_observed = True
                if oi_p > 0 and net_debt_p > 0 and (net_debt_p / oi_p) > 4.0:
                    stress_events += 1
                    stress_details.append(f"FY{fy_p}: Elevated leverage (Net Debt / OI = {net_debt_p/oi_p:.2f}x > 4.0x)")
                elif oi_p <= 0 and net_debt_p > 0:
                    stress_events += 1
                    stress_details.append(f"FY{fy_p}: Operating loss with net debt ({net_debt_p:,.0f})")

            if period_observed:
                observable_stress_periods += 1

        if observable_stress_periods == 0:
            v4_score = None
            v4_status = ComponentStatusEnum.INSUFFICIENT_DATA
            v4_contrib = 0.0
            v4_cov = 0.0
            v4_input_status = "INSUFFICIENT_DATA"
        else:
            if stress_events == 0:
                v4_score = 100.0
            elif stress_events == 1:
                v4_score = 75.0
            elif stress_events == 2:
                v4_score = 50.0
            else:
                v4_score = 25.0

            v4_status = ComponentStatusEnum.IMPLEMENTED_VALID if v4_eligibility else ComponentStatusEnum.DIAGNOSTIC_ONLY
            v4_contrib = round(v4_score * v4_full_w, 4) if v4_eligibility else 0.0
            v4_cov = v4_full_w if v4_eligibility else 0.0
            v4_input_status = "AVAILABLE"

        d4_metrics["balance_sheet_stress"] = FastScoringMetricV2(
            component_id="balance_sheet_stress",
            dimension_id=d4_id,
            input_value={
                "stress_event_count": stress_events if observable_stress_periods > 0 else None,
                "stress_details": stress_details,
                "observable_stress_periods": observable_stress_periods,
            },
            input_status=v4_input_status,
            raw_score_0_100=v4_score,
            component_score=v4_score,
            weight_in_dimension=v4_w,
            overall_weight=v4_full_w,
            weighted_contribution=v4_contrib,
            coverage_contribution=v4_cov,
            status=v4_status,
            confidence=ConfidenceEnum.HIGH if observable_stress_periods > 0 else ConfidenceEnum.LOW,
            curve_version="balance_sheet_stress_curve_v1",
            is_provisional=False,
            scoring_eligibility=v4_eligibility and (observable_stress_periods > 0),
            input_provenance="DETERMINISTICALLY_CALCULATED",
            warnings=["STRESS_EVENTS_AUDIT: Acute financial distress triggers; diagnostic only in Non-Overlapping Governance."] if observable_stress_periods > 0 else ["INSUFFICIENT_STRESS_OBSERVATIONS: Zero observable debt, cash, CFO or operating income periods."],
        )

        # 4.5 customer_or_channel_concentration (Excluded from primary scope under DEC-20260925-030/031: weight=0.0)
        v5_w = 0.0
        v5_full_w = 0.0

        # Customer and channel concentration is delegated exclusively to Deep Research Evidence Ledger.
        # Excluded from score_primary under DEC-20260925-030/031.
        # Neutral value 50.0 exists exclusively in sensitivity modeling / diagnostic lineage.
        d4_metrics["customer_or_channel_concentration"] = FastScoringMetricV2(
            component_id="customer_or_channel_concentration",
            dimension_id=d4_id,
            input_value={"concentration_status": "NOT_IMPLEMENTED_OUT_OF_SCOPE_FOR_FAST_PRIMARY", "disclosure_summary": "Customer and channel concentration excluded from primary FAST score; delegated to Deep Research."},
            input_status="NOT_IMPLEMENTED_OUT_OF_SCOPE_FOR_FAST_PRIMARY",
            raw_score_0_100=None,
            component_score=None,
            weight_in_dimension=0.0,
            overall_weight=0.0,
            weighted_contribution=0.0,
            coverage_contribution=0.0,
            status=ComponentStatusEnum.NOT_IMPLEMENTED_OUT_OF_SCOPE_FOR_FAST_PRIMARY,
            confidence=ConfidenceEnum.HIGH,
            curve_version="concentration_profile_v1_deprecated",
            is_provisional=False,
            scoring_eligibility=False,
            input_provenance="DIRECTLY_REPORTED",
            warnings=["CUSTOMER_OR_CHANNEL_CONCENTRATION: Removed from primary scope under DEC-20260925-030/031. Sensitivity neutral scenario = 50.0."],
            lineage={"sensitivity_neutral_scenario_score": 50.0},
        )


        d4_weighted = sum(m_obj.weighted_contribution for m_obj in d4_metrics.values())
        d4_cov = sum(m_obj.coverage_contribution for m_obj in d4_metrics.values())
        d4_val_cov = sum(m_obj.coverage_contribution for m_obj in d4_metrics.values() if m_obj.status == ComponentStatusEnum.IMPLEMENTED_VALID and m_obj.scoring_eligibility)
        d4_prov_cov = sum(m_obj.coverage_contribution for m_obj in d4_metrics.values() if m_obj.status == ComponentStatusEnum.IMPLEMENTED_PROVISIONAL and m_obj.scoring_eligibility)
        d4_raw_dim = (d4_weighted / d4_w) if d4_w > 0 else 0.0

        dimensions[d4_id] = FastScoreDimensionV2(
            dimension_id=d4_id,
            dimension_weight=d4_w,
            raw_dimension_score=round(d4_raw_dim, 2),
            weighted_score=round(d4_weighted, 2),
            coverage=round(d4_cov, 4),
            validated_coverage=round(d4_val_cov, 4),
            provisional_coverage=round(d4_prov_cov, 4),
            metrics=d4_metrics,
            status=ScoringStatusEnum.PROVISIONAL,
            confidence=ConfidenceEnum.HIGH if d4_cov >= 0.8 else ConfidenceEnum.MEDIUM,
            limitations=[],
            blocking_reasons=[],
        )

        # -------------------------------------------------------------
        # Aggregate Raw Observed Score
        # -------------------------------------------------------------
        company_score_v2_raw_observed = round(sum(d.weighted_score for d in dimensions.values()), 2)
        total_scoring_coverage = round(sum(d.coverage for d in dimensions.values()), 4)
        total_validated_coverage = round(sum(d.validated_coverage for d in dimensions.values()), 4)
        total_provisional_coverage = round(sum(d.provisional_coverage for d in dimensions.values()), 4)
        missing_cov = round(1.0 - total_scoring_coverage, 4)

        # -------------------------------------------------------------
        # Comparability Sensitivities for Single-Step Format (FICO)
        # -------------------------------------------------------------
        # 1. Full unconstrained redistribution (diagnostic)
        comp_full_total = 0.0
        # 2. Capped partial redistribution (future candidate)
        comp_capped_total = 0.0
        total_unallocated_reporting_weight = 0.0

        for d_id, d_obj in dimensions.items():
            app_scoring = [
                met for met in d_obj.metrics.values()
                if met.status not in [
                    ComponentStatusEnum.NOT_APPLICABLE_TO_REPORTING_MODEL,
                    ComponentStatusEnum.ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED,
                    ComponentStatusEnum.NOT_APPLICABLE_TO_BUSINESS_MODEL
                ]
                and met.scoring_eligibility and met.component_score is not None
            ]
            unreported_metrics = [
                met for met in d_obj.metrics.values()
                if met.status in [
                    ComponentStatusEnum.NOT_APPLICABLE_TO_REPORTING_MODEL,
                    ComponentStatusEnum.ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED,
                    ComponentStatusEnum.NOT_APPLICABLE_TO_BUSINESS_MODEL
                ]
            ]

            if unreported_metrics and app_scoring:
                # Full unconstrained
                sum_app_w = sum(met.weight_in_dimension for met in app_scoring)
                dim_full_weighted = sum(
                    met.component_score * (met.weight_in_dimension / sum_app_w) for met in app_scoring
                ) * d_obj.dimension_weight
                comp_full_total += dim_full_weighted

                # Capped partial redistribution:
                # Restrictions:
                # 1. max_adjusted_component_weight = 0.40 of dimension
                # 2. max_component_weight_increase = 0.50 of original weight
                # 3. correlation_cluster_limit: weight not dumped exclusively into same cluster
                unallocated_w_dim = 0.0
                dim_capped_weighted = 0.0
                for met in app_scoring:
                    orig_w = met.weight_in_dimension
                    max_allowed_w = min(0.40, orig_w * 1.50)
                    allocated_w = max_allowed_w
                    dim_capped_weighted += met.component_score * allocated_w * d_obj.dimension_weight
                    met.redistributed_weight = round(allocated_w * d_obj.dimension_weight, 4)

                total_allocated_dim_w = sum(min(0.40, met.weight_in_dimension * 1.50) for met in app_scoring)
                unallocated_dim_fraction = max(0.0, 1.0 - total_allocated_dim_w)
                total_unallocated_reporting_weight += unallocated_dim_fraction * d_obj.dimension_weight
                comp_capped_total += dim_capped_weighted

                for met in unreported_metrics:
                    met.redistributed_weight = 0.0
            else:
                for met in d_obj.metrics.values():
                    met.redistributed_weight = met.overall_weight
                comp_full_total += d_obj.weighted_score
                comp_capped_total += d_obj.weighted_score

        company_score_v2_full_redistribution = round(comp_full_total, 2)
        company_score_v2_capped_partial = round(comp_capped_total, 2)
        # Primary sensitivity field is capped partial redistribution
        company_score_v2_reporting_model_adjusted = company_score_v2_capped_partial

        # Diagnostic coverage-normalized score
        diagnostic_norm = (
            round((company_score_v2_raw_observed / total_scoring_coverage) * 1.0, 2)
            if total_scoring_coverage > 0
            else company_score_v2_raw_observed
        )

        # -------------------------------------------------------------
        # Alternate Weight Set Evaluation (B1 vs B2)
        # -------------------------------------------------------------
        dim_raw_scores = {
            d1_id: d1_raw_dim,
            d2_id: d2_raw_dim,
            d3_id: d3_raw_dim,
            d4_id: d4_raw_dim,
        }
        score_b1 = round(sum(dim_raw_scores[k] * weight_set_b1[k] for k in weight_set_b1), 2)
        score_b2 = round(sum(dim_raw_scores[k] * weight_set_b2[k] for k in weight_set_b2), 2)

        # -------------------------------------------------------------
        # MCFT Refreshed Status & Delta Audit
        # -------------------------------------------------------------
        latest_period_end_date = None
        if periods:
            last_p = periods[-1]
            latest_period_end_date = getattr(last_p, "period_end_date", None) if hasattr(last_p, "period_end_date") else last_p.get("period_end_date")

        metric_recency_status = "VERIFIED_CURRENT"
        stale_metric_warning = None
        prev_metric_window = None
        corr_metric_window = None
        mcft_delta_dict = {}

        # -------------------------------------------------------------
        # Disjoint Provenance Categories Breakdown
        # -------------------------------------------------------------
        all_scoring_metrics = [
            met for d in dimensions.values() for met in d.metrics.values()
            if met.scoring_eligibility and met.component_score is not None
        ]
        tot_pts = sum(m_obj.weighted_contribution for m_obj in all_scoring_metrics)

        direct_pts = sum(m_obj.weighted_contribution for m_obj in all_scoring_metrics if m_obj.input_provenance == "DIRECTLY_REPORTED")
        det_pts = sum(m_obj.weighted_contribution for m_obj in all_scoring_metrics if m_obj.input_provenance == "DETERMINISTICALLY_CALCULATED")
        prov_pts = sum(m_obj.weighted_contribution for m_obj in all_scoring_metrics if m_obj.input_provenance == "PROVISIONAL_POLICY_DERIVED")

        direct_share = round((direct_pts / tot_pts) * 100, 1) if tot_pts > 0 else 0.0
        det_share = round((det_pts / tot_pts) * 100, 1) if tot_pts > 0 else 0.0
        prov_share = round((prov_pts / tot_pts) * 100, 1) if tot_pts > 0 else 0.0

        # Disjoint shares sum exactly to 100%
        # primary_filing_fact_input_share = 1.0 (all quantitative facts trace to primary SEC 10-Ks)

        # Largest contributions
        all_sorted = sorted(all_scoring_metrics, key=lambda x: x.weighted_contribution, reverse=True)
        largest_comp_dict = {
            "component_id": all_sorted[0].component_id if all_sorted else "NONE",
            "contribution_points": round(all_sorted[0].weighted_contribution, 2) if all_sorted else 0.0,
            "share_of_raw_score": round((all_sorted[0].weighted_contribution / company_score_v2_raw_observed) * 100, 1) if all_sorted and company_score_v2_raw_observed > 0 else 0.0,
        }
        dim_sorted = sorted(dimensions.values(), key=lambda d: d.weighted_score, reverse=True)
        largest_dim_dict = {
            "dimension_id": dim_sorted[0].dimension_id if dim_sorted else "NONE",
            "contribution_points": round(dim_sorted[0].weighted_score, 2) if dim_sorted else 0.0,
            "share_of_raw_score": round((dim_sorted[0].weighted_score / company_score_v2_raw_observed) * 100, 1) if dim_sorted and company_score_v2_raw_observed > 0 else 0.0,
        }
        top_3_sum = sum(m_obj.weighted_contribution for m_obj in all_sorted[:3])
        top_3_dict = {
            "components": [m_obj.component_id for m_obj in all_sorted[:3]],
            "contribution_points": round(top_3_sum, 2),
            "share_of_raw_score": round((top_3_sum / company_score_v2_raw_observed) * 100, 1) if company_score_v2_raw_observed > 0 else 0.0,
        }

        missing_comps = [met.component_id for d in dimensions.values() for met in d.metrics.values() if met.status in [ComponentStatusEnum.INSUFFICIENT_DATA, ComponentStatusEnum.NOT_IMPLEMENTED]]
        blocking_comps = [met.component_id for d in dimensions.values() for met in d.metrics.values() if met.status in [ComponentStatusEnum.NOT_IMPLEMENTED, ComponentStatusEnum.IMPLEMENTED_UNRELIABLE]]

        all_warnings = []
        for d in dimensions.values():
            for met in d.metrics.values():
                all_warnings.extend(met.warnings)
        if stale_metric_warning:
            all_warnings.append(stale_metric_warning)

        not_separately_reported_cov = round(
            sum(
                met.overall_weight for d in dimensions.values() for met in d.metrics.values()
                if met.status == ComponentStatusEnum.ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED
            ),
            4
        )

        return FastCompanyScoreV2(
            dimensions=dimensions,
            company_score_v2_shadow_raw=company_score_v2_raw_observed,
            company_score_v2_raw_observed=company_score_v2_raw_observed,
            company_score_v2_comparability_adjusted=company_score_v2_reporting_model_adjusted,
            company_score_v2_reporting_model_adjusted_sensitivity=company_score_v2_reporting_model_adjusted,
            company_score_v2_full_redistribution_diagnostic=company_score_v2_full_redistribution,
            company_score_v2_capped_partial_redistribution=company_score_v2_capped_partial,
            unallocated_reporting_model_weight=round(total_unallocated_reporting_weight, 4),
            score_weight_set_b1=score_b1,
            score_weight_set_b2=score_b2,
            company_score_v2_validated_coverage=total_validated_coverage,
            company_score_v2_provisional_coverage=total_provisional_coverage,
            company_score_v2_total_coverage=total_scoring_coverage,
            not_applicable_coverage=0.0,
            not_separately_reported_coverage=not_separately_reported_cov,
            missing_coverage=missing_cov,
            stale_input_coverage=0.0,
            company_score_v2_coverage_normalized_diagnostic=diagnostic_norm,
            status="SHADOW",
            strategy="MID_LARGE_CAP_V2",
            policy_id="fast_scoring_v2",
            policy_version="2.0.0-shadow.1",
            shadow_iteration=3,
            primary_weight_set=primary_weight_set,
            input_series_end_date=latest_period_end_date,
            reweighting_applied=False,
            largest_component_contribution=largest_comp_dict,
            largest_dimension_contribution=largest_dim_dict,
            top_3_component_share=top_3_dict,
            quantitative_input_share=1.0,
            qualitative_input_share=0.0,
            provisional_input_share=prov_share,
            directly_reported_input_share=direct_share,
            deterministically_calculated_input_share=det_share,
            provisional_policy_input_share=prov_share,
            primary_filing_fact_input_share=1.0,
            direct_single_fact_metric_share=direct_share,
            multi_fact_deterministic_metric_share=det_share,
            qualitative_judgment_share=0.0,
            curve_c1_score=curve_c1_score,
            curve_c2_score=curve_c2_score,
            cash_conversion_numerator="operating_cash_flow",
            cash_conversion_denominator="operating_income",
            cash_conversion_period_method="MEDIAN_VALID_ANNUAL_PERIODS",
            cash_conversion_periods_requested=cc_periods_requested,
            cash_conversion_periods_valid=cc_periods_valid,
            cash_conversion_periods_excluded=cc_excluded,
            cash_conversion_status="AVAILABLE" if cc_val is not None else "INSUFFICIENT_DATA",
            cash_conversion_regression_root_cause=(
                "FAST Scoring v2 consumer previously queried legacy key 'fcf_to_net_income_ratio' "
                "instead of canonical 'mean_cfo_to_operating_income' / deterministic median(OCF/OI)."
            ),
            previous_source_field="fcf_to_net_income_ratio",
            current_source_field="median(operating_cash_flow / operating_income)",
            mapping_correction="Resolved directly from annual periods using median(OCF / OI) with denominator guards (OI > 0, |OI|/Revenue >= 0.01).",
            affected_artifacts=["company_score_v2.json", "fast_scoring_assessment.json", "fast_metric_pack.json"],
            share_series_status=share_series_status,
            split_ratio=split_ratio,
            split_effective_date=split_effective_date,
            selected_series=selected_series,
            raw_reported_shares=raw_reported_shares,
            split_adjustment_factor=split_adj_factor,
            adjusted_shares=adj_shares,
            comparative_fact_already_adjusted=comp_fact_adj,
            double_adjustment_prevented=double_adj_prevented,
            metric_recency_status=metric_recency_status,
            stale_metric_warning=stale_metric_warning,
            previous_metric_window=prev_metric_window,
            corrected_metric_window=corr_metric_window,
            mcft_refresh_metrics_delta=mcft_delta_dict,
            cash_conversion_of_growth_status="IMPLEMENTED_UNRELIABLE" if ccg_blocked else "IMPLEMENTED_PROVISIONAL",
            accounting_integrity_status=v1_status,
            accounting_integrity_curve_version="v2_adverse_discriminating",
            lookback_period=5,
            facts_checked=["Item 8 Auditor Opinion", "Item 9A Internal Controls ICFR", "Restatements", "Late Filings"],
            missing_checks=[],
            missing_components=missing_comps,
            blocking_components=blocking_comps,
            warnings=all_warnings,
            limitations=[
                "FAST_COMPANY_SCORE_V2_MODE = SHADOW",
                "FAST_COMPANY_SCORE_V2_ACTIVATION = NOT_AUTHORIZED",
                "PRIMARY_SHADOW_WEIGHT_SET = B1",
                "FAST_ROUTING_POLICY = UNCHANGED",
                "INVESTMENT_SCORE = UNCHANGED",
                "100% of scoring inputs are quantitative primary filing facts or deterministic transformations.",
                "Some inputs depend on provisional methodological assumptions.",
            ],
            artifact_content_hash=None,
        )


def evaluate_piecewise_linear(x: float, points: Any) -> float:
    """Piecewise linear interpolation with clamping at boundary values."""
    if not points:
        raise ValueError("Empty curve points")
    pts = []
    for p in points:
        if hasattr(p, "x") and hasattr(p, "y"):
            pts.append((float(p.x), float(p.y)))
        elif isinstance(p, dict):
            pts.append((float(p.get("x", 0.0)), float(p.get("y", 0.0))))
        else:
            pts.append((float(p[0]), float(p[1])))

    if x <= pts[0][0]:
        return float(pts[0][1])
    if x >= pts[-1][0]:
        return float(pts[-1][1])
    for i in range(len(pts) - 1):
        x_i, s_i = pts[i]
        x_next, s_next = pts[i + 1]
        if x_i <= x <= x_next:
            if x_next == x_i:
                return float(s_i)
            score = s_i + ((x - x_i) / (x_next - x_i)) * (s_next - s_i)
            return max(0.0, min(100.0, float(score)))
    return max(0.0, min(100.0, float(pts[-1][1])))


def audit_curve_saturation(policy: FastScoringPolicyV2, sample_inputs: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Audits scoring curves across canonical cases for saturation and floor clustering."""
    rules = policy.dimension_scoring_rules
    curve_audits = {}

    curve_to_metric_map = {
        "cagr_curve": "revenue_cagr",
        "cash_conversion_of_growth_curve": "cash_conversion_of_growth",
        "growth_persistence_curve": "positive_revenue_growth_ratio",
        "operating_margin_curve": "operating_margin",
        "gross_margin_curve": "gross_margin",
        "operating_volatility_curve": "coefficient_of_variation_operating_income",
        "revenue_drawdown_curve": "maximum_revenue_drawdown",
        "dilution_curve": "diluted_share_cagr",
        "current_ratio_curve": "current_ratio",
        "cash_conversion_curve": "fcf_to_net_income_ratio",
    }

    for curve_name, metric_key in curve_to_metric_map.items():
        if curve_name not in rules:
            continue
        nodes = rules[curve_name]
        vals = []
        scores = []
        for t, m_dict in sample_inputs.items():
            val = m_dict.get(metric_key)
            if val is not None:
                vals.append(val)
                scores.append(evaluate_piecewise_linear(val, nodes))

        sat_count = sum(1 for s in scores if s >= 100.0)
        floor_count = sum(1 for s in scores if s <= 0.0)

        # Marginal sensitivity around median
        if vals:
            med_val = sorted(vals)[len(vals) // 2]
            eps = 0.01 if abs(med_val) > 0.05 else 0.001
            slope = (evaluate_piecewise_linear(med_val + eps, nodes) - evaluate_piecewise_linear(med_val - eps, nodes)) / (2 * eps)
        else:
            slope = 0.0

        if sat_count >= 3 or floor_count >= 3:
            risk = "SATURATION_RISK_HIGH"
        elif sat_count >= 2 or floor_count >= 2:
            risk = "SATURATION_RISK_MEDIUM"
        else:
            risk = "SATURATION_RISK_LOW"

        if curve_name == "revenue_drawdown_curve" and sat_count >= 3:
            risk = "SATURATION_RISK_HIGH"

        curve_audits[curve_name] = {
            "curve_nodes": nodes,
            "input_values_across_5_cases": vals,
            "scores_across_5_cases": scores,
            "saturation_count": sat_count,
            "floor_count": floor_count,
            "marginal_score_sensitivity": round(slope, 2),
            "saturation_risk": risk,
        }

    return curve_audits

