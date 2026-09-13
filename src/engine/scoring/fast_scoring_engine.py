"""Fast Scoring Engine v1 (Mid/Large Cap).

Pure in-memory deterministic engine executing:
- Company Score (5 dimensions) exclusively measuring intrinsic operational quality.
- Investment Score (4 dimensions) measuring valuation attractiveness, implied expectations,
  expectation gap, and relative valuation.
- Piecewise linear interpolation for all quantitative curves.
- Strict qualitative mapping v1.
- Reverse DCF bisection solver for constant FCF growth equivalent.
- Fatal flaw observation contract without decision consequences.
- Strict non-authorization of investment decisions.
- Zero ticker-specific logic.
"""

import math
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple, Any

from src.engine.contracts.fast_scoring import (
    FastScoringPolicyV1,
    FastScoringAssessment,
    FastCompanyScore,
    FastInvestmentScore,
    FastScoreDimension,
    FastScoringMetric,
    FastReverseDcfAssessment,
    FastFatalFlawAssessment,
    ScoringStatusEnum,
    QualitativeValueEnum,
    ConfidenceEnum,
    FatalFlawStatusEnum,
    FatalFlawConsequenceEnum,
    InvestmentDecisionAuthorizationEnum,
    ScoringStrategyStatusEnum,
)
from src.engine.loaders.fast_scoring_loader import FastScoringEntityInput


def evaluate_piecewise_linear(x: float, points: Any) -> float:
    """Piecewise linear interpolation with boundary clamping."""
    if not points:
        raise ValueError("Empty curve points")
    pts = []
    for p in points:
        if hasattr(p, "x") and hasattr(p, "y"):
            pts.append((float(p.x), float(p.y)))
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


def compute_cagr_from_series(series: List[Dict[str, Any]]) -> float:
    """Calculates CAGR from period series using exact elapsed years."""
    d0 = datetime.fromisoformat(series[0]["period_end_date"])
    dn = datetime.fromisoformat(series[-1]["period_end_date"])
    elapsed_years = (dn - d0).days / 365.25
    if elapsed_years <= 0:
        return 0.0
    v0 = series[0]["value"]
    vn = series[-1]["value"]
    if v0 <= 0 or vn <= 0:
        return 0.0
    return (vn / v0) ** (1.0 / elapsed_years) - 1.0


def compute_sample_cv(values: List[float]) -> float:
    """Calculates sample coefficient of variation."""
    n = len(values)
    if n < 2:
        return 0.0
    mean = sum(values) / n
    if mean == 0.0:
        return 0.0
    sample_var = sum((x - mean) ** 2 for x in values) / (n - 1)
    sample_std = math.sqrt(sample_var)
    return sample_std / mean


def solve_reverse_dcf_growth(
    base_fcff: float,
    wacc: float,
    target_ev: float,
    tol: float = 1.0,
    max_iter: int = 200,
    interval: Tuple[float, float] = (-0.50, 1.00),
    g_term: float = 0.025,
) -> Tuple[Optional[float], float, int]:
    """Solves for constant annual FCFF growth rate g via bisection search."""
    if target_ev is None or base_fcff is None or base_fcff <= 0 or wacc is None or g_term >= wacc:
        return None, 0.0, 0

    low, high = interval

    def _calc_ev(g: float) -> float:
        pv_exp = 0.0
        fcff_t = base_fcff
        for t in range(1, 6):
            fcff_t = base_fcff * ((1.0 + g) ** t)
            df = 1.0 / ((1.0 + wacc) ** t)
            pv_exp += fcff_t * df
        terminal_fcff = fcff_t * (1.0 + g_term)
        tv = terminal_fcff / (wacc - g_term)
        pv_tv = tv / ((1.0 + wacc) ** 5)
        return pv_exp + pv_tv

    ev_low = _calc_ev(low)
    ev_high = _calc_ev(high)

    if ev_low > target_ev or ev_high < target_ev:
        return None, 0.0, 0

    iters = 0
    diff = 0.0
    root = (low + high) / 2.0

    for i in range(max_iter):
        iters += 1
        mid = (low + high) / 2.0
        ev_mid = _calc_ev(mid)
        diff = ev_mid - target_ev
        if abs(diff) <= tol:
            root = mid
            break
        if diff < 0:
            low = mid
        else:
            high = mid
    else:
        root = (low + high) / 2.0

    return root, diff, iters


class FastScoringEngine:
    def __init__(self, policy: Optional[FastScoringPolicyV1] = None):
        self.policy = policy

    def _piecewise_linear(self, x: float, curve_name: str) -> float:
        if not self.policy:
            raise ValueError("Engine policy not initialized")
        points = self.policy.dimension_scoring_rules[curve_name]
        return evaluate_piecewise_linear(x, points)

    def _solve_reverse_dcf(
        self,
        market_ev: float,
        base_fcff: float,
        wacc: float,
        g_term: float,
    ) -> Tuple[Optional[float], int, Optional[float], str]:
        if not self.policy:
            raise ValueError("Engine policy not initialized")
        if market_ev is None or base_fcff is None or base_fcff <= 0 or wacc is None or g_term >= wacc:
            return None, 0, None, "INVALID_INPUTS"

        low, high = self.policy.reverse_dcf_rules["search_interval"]
        tol = self.policy.reverse_dcf_rules["absolute_ev_tolerance"]
        max_iter = self.policy.reverse_dcf_rules["maximum_iterations"]

        root, diff, iters = solve_reverse_dcf_growth(
            base_fcff=base_fcff,
            wacc=wacc,
            target_ev=market_ev,
            tol=tol,
            max_iter=max_iter,
            interval=(low, high),
            g_term=g_term,
        )
        if root is None:
            return None, iters, None, "OUTSIDE_SOLVABLE_RANGE"
        return root, iters, diff, "CONVERGED"

    def _aggregate_dimension(
        self,
        dimension_name: str,
        metrics: Dict[str, FastScoringMetric],
        min_coverage: float,
        is_critical: bool,
    ) -> FastScoreDimension:
        scored_w = sum(m.weight for m in metrics.values() if m.raw_score is not None)
        tot_w = sum(m.weight for m in metrics.values())
        cov = scored_w / tot_w if tot_w > 0 else 0.0
        orig_w = tot_w

        if cov >= min_coverage:
            raw_dim = sum(m.weighted_score for m in metrics.values() if m.weighted_score is not None) / cov
            dim_status = ScoringStatusEnum.PROVISIONAL
            diag_partial = None
        else:
            raw_dim = None
            dim_status = ScoringStatusEnum.INSUFFICIENT_DATA
            diag_partial = (
                sum(m.weighted_score for m in metrics.values() if m.weighted_score is not None) / cov
                if cov > 0
                else None
            )

        return FastScoreDimension(
            dimension=dimension_name,
            metrics=metrics,
            raw_score=raw_dim,
            original_weight=orig_w,
            effective_weight=orig_w,
            weighted_score=raw_dim * orig_w if raw_dim is not None else None,
            coverage=cov,
            diagnostic_partial_score=diag_partial,
            status=dim_status,
            confidence=ConfidenceEnum.HIGH if cov >= 0.8 else (ConfidenceEnum.MEDIUM if cov >= min_coverage else ConfidenceEnum.INSUFFICIENT),
            limitations=[],
            blocking_reasons=[] if dim_status != ScoringStatusEnum.INSUFFICIENT_DATA else ["COVERAGE_BELOW_MINIMUM"],
        )

    def _aggregate_total_score(
        self,
        dimensions: Dict[str, FastScoreDimension],
        min_total_coverage: float,
        critical_dimension_names: List[str],
    ) -> Tuple[Optional[float], float, ScoringStatusEnum]:
        crit_satisfied = all(
            dimensions.get(d) is not None and dimensions[d].status != ScoringStatusEnum.INSUFFICIENT_DATA
            for d in critical_dimension_names
        )
        tot_w = sum(d.original_weight for d in dimensions.values())
        overall_cov = sum(d.original_weight * d.coverage for d in dimensions.values()) / tot_w if tot_w > 0 else 0.0

        if not crit_satisfied:
            return None, overall_cov, ScoringStatusEnum.INSUFFICIENT_DATA
        if overall_cov < min_total_coverage:
            return None, overall_cov, ScoringStatusEnum.INSUFFICIENT_DATA

        calc_dims = [d for d in dimensions.values() if d.raw_score is not None]
        calc_w = sum(d.original_weight for d in calc_dims)
        if calc_w <= 0:
            return None, overall_cov, ScoringStatusEnum.INSUFFICIENT_DATA

        total_score = sum(d.raw_score * (d.original_weight / calc_w) for d in calc_dims)
        return total_score, overall_cov, ScoringStatusEnum.PROVISIONAL

    def evaluate(self, entity_input: FastScoringEntityInput) -> FastScoringAssessment:
        limitations: List[str] = []
        blocking_reasons: List[str] = []

        # 1. Strategy check (independent of ticker)
        if entity_input.strategy_classification != self.policy.strategy:
            return FastScoringAssessment(
                ticker=entity_input.ticker,
                cik=entity_input.cik,
                legal_name=entity_input.legal_name,
                strategy_classification=entity_input.strategy_classification,
                scoring_strategy_status=ScoringStrategyStatusEnum.NOT_EVALUATED,
                company_score=None,
                investment_score=None,
                fatal_flaws=[],
                investment_decision_authorization=InvestmentDecisionAuthorizationEnum.NOT_AUTHORIZED,
                recommendation_created=False,
                source_integrity_status="STRATEGY_NOT_EVALUATED",
                limitations=["Entity strategy does not match policy MID_LARGE_CAP_V1."],
                blocking_reasons=[f"STRATEGY_MISMATCH: {entity_input.strategy_classification}"],
                artifact_content_hash=None,
            )

        # Extract historical periods ordered chronologically
        fin = entity_input.financial_series
        periods = sorted(fin.annual_periods, key=lambda p: p.fiscal_year)
        n_periods = len(periods)

        # --- COMPANY SCORE EVALUATION ---
        c_dims: Dict[str, FastScoreDimension] = {}

        # A. GROWTH_QUALITY (0.20)
        gq_metrics: Dict[str, FastScoringMetric] = {}
        gq_weights = self.policy.dimension_metric_weights["GROWTH_QUALITY"]

        if n_periods >= 5:
            d0 = datetime.fromisoformat(periods[0].period_end_date)
            dn = datetime.fromisoformat(periods[-1].period_end_date)
            elapsed_years = (dn - d0).days / 365.2425

            # 1. revenue_cagr
            r0 = periods[0].metrics.get("revenue", {}).value if periods[0].metrics.get("revenue") else None
            rn = periods[-1].metrics.get("revenue", {}).value if periods[-1].metrics.get("revenue") else None
            if r0 and rn and r0 > 0 and rn > 0 and elapsed_years > 0:
                rev_cagr = (rn / r0) ** (1.0 / elapsed_years) - 1.0
                gq_metrics["revenue_cagr"] = FastScoringMetric(
                    metric_id="revenue_cagr",
                    value=rev_cagr,
                    raw_score=self._piecewise_linear(rev_cagr, "cagr_curve"),
                    weight=gq_weights["revenue_cagr"],
                    weighted_score=self._piecewise_linear(rev_cagr, "cagr_curve") * gq_weights["revenue_cagr"],
                    status=ScoringStatusEnum.PROVISIONAL,
                    confidence=ConfidenceEnum.HIGH,
                )
            else:
                gq_metrics["revenue_cagr"] = FastScoringMetric(
                    metric_id="revenue_cagr",
                    weight=gq_weights["revenue_cagr"],
                    status=ScoringStatusEnum.INSUFFICIENT_DATA,
                    confidence=ConfidenceEnum.INSUFFICIENT,
                    blocking_reasons=["MISSING_REVENUE_FOR_CAGR"],
                )

            # 2. gross_profit_cagr
            gp0 = periods[0].metrics.get("gross_profit", {}).value if periods[0].metrics.get("gross_profit") else None
            gpn = periods[-1].metrics.get("gross_profit", {}).value if periods[-1].metrics.get("gross_profit") else None
            if gp0 and gpn and gp0 > 0 and gpn > 0 and elapsed_years > 0:
                gp_cagr = (gpn / gp0) ** (1.0 / elapsed_years) - 1.0
                gq_metrics["gross_profit_cagr"] = FastScoringMetric(
                    metric_id="gross_profit_cagr",
                    value=gp_cagr,
                    raw_score=self._piecewise_linear(gp_cagr, "cagr_curve"),
                    weight=gq_weights["gross_profit_cagr"],
                    weighted_score=self._piecewise_linear(gp_cagr, "cagr_curve") * gq_weights["gross_profit_cagr"],
                    status=ScoringStatusEnum.PROVISIONAL,
                    confidence=ConfidenceEnum.HIGH,
                )
            else:
                gq_metrics["gross_profit_cagr"] = FastScoringMetric(
                    metric_id="gross_profit_cagr",
                    weight=gq_weights["gross_profit_cagr"],
                    status=ScoringStatusEnum.INSUFFICIENT_DATA,
                    confidence=ConfidenceEnum.INSUFFICIENT,
                    blocking_reasons=["MISSING_GROSS_PROFIT_FOR_CAGR"],
                )

            # 3. revenue_per_diluted_share_cagr
            s0 = periods[0].metrics.get("diluted_shares", {}).value if periods[0].metrics.get("diluted_shares") else None
            sn = periods[-1].metrics.get("diluted_shares", {}).value if periods[-1].metrics.get("diluted_shares") else None
            if r0 and rn and s0 and sn and r0 > 0 and rn > 0 and s0 > 0 and sn > 0 and elapsed_years > 0:
                rps0 = r0 / s0
                rpsn = rn / sn
                rps_cagr = (rpsn / rps0) ** (1.0 / elapsed_years) - 1.0
                gq_metrics["revenue_per_diluted_share_cagr"] = FastScoringMetric(
                    metric_id="revenue_per_diluted_share_cagr",
                    value=rps_cagr,
                    raw_score=self._piecewise_linear(rps_cagr, "cagr_curve"),
                    weight=gq_weights["revenue_per_diluted_share_cagr"],
                    weighted_score=self._piecewise_linear(rps_cagr, "cagr_curve") * gq_weights["revenue_per_diluted_share_cagr"],
                    status=ScoringStatusEnum.PROVISIONAL,
                    confidence=ConfidenceEnum.HIGH,
                )
            else:
                gq_metrics["revenue_per_diluted_share_cagr"] = FastScoringMetric(
                    metric_id="revenue_per_diluted_share_cagr",
                    weight=gq_weights["revenue_per_diluted_share_cagr"],
                    status=ScoringStatusEnum.INSUFFICIENT_DATA,
                    confidence=ConfidenceEnum.INSUFFICIENT,
                    blocking_reasons=["MISSING_SHARES_FOR_RPS_CAGR"],
                )

            # 4. cash_conversion_of_growth
            cfo0 = periods[0].metrics.get("cfo", {}).value if periods[0].metrics.get("cfo") else None
            cfon = periods[-1].metrics.get("cfo", {}).value if periods[-1].metrics.get("cfo") else None
            op0 = periods[0].metrics.get("operating_income", {}).value if periods[0].metrics.get("operating_income") else None
            opn = periods[-1].metrics.get("operating_income", {}).value if periods[-1].metrics.get("operating_income") else None

            if cfo0 is not None and cfon is not None and op0 is not None and opn is not None:
                cum_cfo_growth = cfon - cfo0
                cum_op_growth = opn - op0
                if cum_cfo_growth > 0 and cum_op_growth > 0:
                    conv_ratio = cum_cfo_growth / cum_op_growth
                    gq_metrics["cash_conversion_of_growth"] = FastScoringMetric(
                        metric_id="cash_conversion_of_growth",
                        value=conv_ratio,
                        raw_score=self._piecewise_linear(conv_ratio, "cash_conversion_of_growth_curve"),
                        weight=gq_weights["cash_conversion_of_growth"],
                        weighted_score=self._piecewise_linear(conv_ratio, "cash_conversion_of_growth_curve") * gq_weights["cash_conversion_of_growth"],
                        status=ScoringStatusEnum.PROVISIONAL,
                        confidence=ConfidenceEnum.HIGH,
                    )
                else:
                    gq_metrics["cash_conversion_of_growth"] = FastScoringMetric(
                        metric_id="cash_conversion_of_growth",
                        weight=gq_weights["cash_conversion_of_growth"],
                        status=ScoringStatusEnum.NOT_APPLICABLE,
                        confidence=ConfidenceEnum.HIGH,
                        limitations=["Cumulative growth non-positive; metric not meaningful."],
                    )
            else:
                gq_metrics["cash_conversion_of_growth"] = FastScoringMetric(
                    metric_id="cash_conversion_of_growth",
                    weight=gq_weights["cash_conversion_of_growth"],
                    status=ScoringStatusEnum.INSUFFICIENT_DATA,
                    confidence=ConfidenceEnum.INSUFFICIENT,
                )

            # 5. organic_growth_quality (qualitative)
            org_qual = entity_input.qualitative_assessments.get("organic_growth_quality")
            if org_qual and org_qual.to_score() is not None:
                gq_metrics["organic_growth_quality"] = FastScoringMetric(
                    metric_id="organic_growth_quality",
                    raw_score=org_qual.to_score(),
                    weight=gq_weights["organic_growth_quality"],
                    weighted_score=org_qual.to_score() * gq_weights["organic_growth_quality"],
                    status=ScoringStatusEnum.PROVISIONAL,
                    confidence=org_qual.confidence,
                )
            else:
                gq_metrics["organic_growth_quality"] = FastScoringMetric(
                    metric_id="organic_growth_quality",
                    weight=gq_weights["organic_growth_quality"],
                    status=ScoringStatusEnum.INSUFFICIENT_DATA,
                    confidence=ConfidenceEnum.INSUFFICIENT,
                    blocking_reasons=["MISSING_ORGANIC_GROWTH_QUALITATIVE_ASSESSMENT"],
                )

        # Compute GROWTH_QUALITY dimension score
        scored_w = sum(m.weight for m in gq_metrics.values() if m.raw_score is not None)
        tot_w = sum(gq_weights.values())
        cov = scored_w / tot_w if tot_w > 0 else 0.0

        min_cov = self.policy.coverage_rules["company_dimension_minimum_coverage"]
        if cov >= min_cov:
            raw_dim = sum(m.weighted_score for m in gq_metrics.values() if m.weighted_score is not None) / cov
            dim_status = ScoringStatusEnum.PROVISIONAL
            diag_partial = None
        else:
            raw_dim = None
            dim_status = ScoringStatusEnum.INSUFFICIENT_DATA
            diag_partial = (
                sum(m.weighted_score for m in gq_metrics.values() if m.weighted_score is not None) / cov
                if cov > 0
                else None
            )

        orig_w = self.policy.company_score_weights["GROWTH_QUALITY"]
        c_dims["GROWTH_QUALITY"] = FastScoreDimension(
            dimension="GROWTH_QUALITY",
            metrics=gq_metrics,
            raw_score=raw_dim,
            original_weight=orig_w,
            effective_weight=orig_w,
            weighted_score=raw_dim * orig_w if raw_dim is not None else None,
            coverage=cov,
            diagnostic_partial_score=diag_partial,
            status=dim_status,
            confidence=ConfidenceEnum.HIGH if cov >= 0.8 else ConfidenceEnum.MEDIUM,
            limitations=[] if cov >= 1.0 else ["Partial metrics coverage in growth quality."],
            blocking_reasons=[] if dim_status != ScoringStatusEnum.INSUFFICIENT_DATA else ["COVERAGE_BELOW_MINIMUM"],
        )

        # B. GROWTH_DURATION (0.15)
        gd_metrics: Dict[str, FastScoringMetric] = {}
        gd_weights = self.policy.dimension_metric_weights["GROWTH_DURATION"]

        rev_growths = []
        for i in range(1, len(periods)):
            prev_r = periods[i - 1].metrics.get("revenue", {}).value if periods[i - 1].metrics.get("revenue") else None
            curr_r = periods[i].metrics.get("revenue", {}).value if periods[i].metrics.get("revenue") else None
            if prev_r and curr_r and prev_r > 0:
                rev_growths.append((curr_r - prev_r) / prev_r)

        if len(rev_growths) >= 4:
            # historical_growth_persistence
            pos_count = sum(1 for g in rev_growths if g > 0)
            persistence_ratio = pos_count / len(rev_growths)
            gd_metrics["historical_growth_persistence"] = FastScoringMetric(
                metric_id="historical_growth_persistence",
                value=persistence_ratio,
                raw_score=self._piecewise_linear(persistence_ratio, "historical_growth_persistence_curve"),
                weight=gd_weights["historical_growth_persistence"],
                weighted_score=self._piecewise_linear(persistence_ratio, "historical_growth_persistence_curve") * gd_weights["historical_growth_persistence"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )

            # recent_growth_trend
            recent_delta = (sum(rev_growths[-2:]) / 2.0) - (sum(rev_growths[:-2]) / len(rev_growths[:-2]))
            gd_metrics["recent_growth_trend"] = FastScoringMetric(
                metric_id="recent_growth_trend",
                value=recent_delta,
                raw_score=self._piecewise_linear(recent_delta, "recent_growth_trend_curve"),
                weight=gd_weights["recent_growth_trend"],
                weighted_score=self._piecewise_linear(recent_delta, "recent_growth_trend_curve") * gd_weights["recent_growth_trend"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )
        else:
            gd_metrics["historical_growth_persistence"] = FastScoringMetric(
                metric_id="historical_growth_persistence",
                weight=gd_weights["historical_growth_persistence"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )
            gd_metrics["recent_growth_trend"] = FastScoringMetric(
                metric_id="recent_growth_trend",
                weight=gd_weights["recent_growth_trend"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )

        # Qualitative growth duration components
        for q_key, is_risk in [
            ("addressable_market_runway", False),
            ("competitive_growth_runway", False),
            ("deceleration_risk", True),
            ("cyclical_or_structural_character", False),
        ]:
            q_val = entity_input.qualitative_assessments.get(q_key)
            if q_val and q_val.to_score(is_risk=is_risk) is not None:
                gd_metrics[q_key] = FastScoringMetric(
                    metric_id=q_key,
                    raw_score=q_val.to_score(is_risk=is_risk),
                    weight=gd_weights[q_key],
                    weighted_score=q_val.to_score(is_risk=is_risk) * gd_weights[q_key],
                    status=ScoringStatusEnum.PROVISIONAL,
                    confidence=q_val.confidence,
                )
            else:
                gd_metrics[q_key] = FastScoringMetric(
                    metric_id=q_key,
                    weight=gd_weights[q_key],
                    status=ScoringStatusEnum.INSUFFICIENT_DATA,
                    confidence=ConfidenceEnum.INSUFFICIENT,
                )

        scored_w = sum(m.weight for m in gd_metrics.values() if m.raw_score is not None)
        tot_w = sum(gd_weights.values())
        cov = scored_w / tot_w if tot_w > 0 else 0.0

        if cov >= min_cov:
            raw_dim = sum(m.weighted_score for m in gd_metrics.values() if m.weighted_score is not None) / cov
            dim_status = ScoringStatusEnum.PROVISIONAL
            diag_partial = None
        else:
            raw_dim = None
            dim_status = ScoringStatusEnum.INSUFFICIENT_DATA
            diag_partial = (
                sum(m.weighted_score for m in gd_metrics.values() if m.weighted_score is not None) / cov
                if cov > 0
                else None
            )

        orig_w = self.policy.company_score_weights["GROWTH_DURATION"]
        c_dims["GROWTH_DURATION"] = FastScoreDimension(
            dimension="GROWTH_DURATION",
            metrics=gd_metrics,
            raw_score=raw_dim,
            original_weight=orig_w,
            effective_weight=orig_w,
            weighted_score=raw_dim * orig_w if raw_dim is not None else None,
            coverage=cov,
            diagnostic_partial_score=diag_partial,
            status=dim_status,
            confidence=ConfidenceEnum.HIGH if cov >= 0.8 else ConfidenceEnum.MEDIUM,
            limitations=[] if cov >= 1.0 else ["Partial metrics coverage in growth duration."],
            blocking_reasons=[] if dim_status != ScoringStatusEnum.INSUFFICIENT_DATA else ["COVERAGE_BELOW_MINIMUM"],
        )

        # C. FINANCIAL_HEALTH_AND_SHAREHOLDER_ECONOMICS (0.25)
        fh_metrics: Dict[str, FastScoringMetric] = {}
        fh_weights = self.policy.dimension_metric_weights["FINANCIAL_HEALTH_AND_SHAREHOLDER_ECONOMICS"]

        # ROIC: strictly null unless structured invested capital reconciled
        fh_metrics["return_on_invested_capital"] = FastScoringMetric(
            metric_id="return_on_invested_capital",
            weight=fh_weights["return_on_invested_capital"],
            status=ScoringStatusEnum.INSUFFICIENT_DATA,
            confidence=ConfidenceEnum.INSUFFICIENT,
            blocking_reasons=["RECONCILED_INVESTED_CAPITAL_NOT_AVAILABLE"],
        )

        # ROIC-WACC Spread: strictly null
        fh_metrics["roic_minus_wacc_spread"] = FastScoringMetric(
            metric_id="roic_minus_wacc_spread",
            weight=fh_weights["roic_minus_wacc_spread"],
            status=ScoringStatusEnum.INSUFFICIENT_DATA,
            confidence=ConfidenceEnum.INSUFFICIENT,
            blocking_reasons=["ROIC_NOT_AVAILABLE"],
        )

        # Cash conversion (mean CFO / OpInc in positive years)
        cfo_op_ratios = []
        for p in periods:
            cfo_val = p.metrics.get("cfo", {}).value if p.metrics.get("cfo") else None
            op_val = p.metrics.get("operating_income", {}).value if p.metrics.get("operating_income") else None
            if cfo_val is not None and op_val is not None and op_val > 0:
                cfo_op_ratios.append(cfo_val / op_val)
        if cfo_op_ratios:
            mean_cfo_op = sum(cfo_op_ratios) / len(cfo_op_ratios)
            fh_metrics["cash_conversion"] = FastScoringMetric(
                metric_id="cash_conversion",
                value=mean_cfo_op,
                raw_score=self._piecewise_linear(mean_cfo_op, "cash_conversion_curve"),
                weight=fh_weights["cash_conversion"],
                weighted_score=self._piecewise_linear(mean_cfo_op, "cash_conversion_curve") * fh_weights["cash_conversion"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
                limitations=["Values > 1.0 capped at 100; non-recurring working capital not separated."],
            )
        else:
            fh_metrics["cash_conversion"] = FastScoringMetric(
                metric_id="cash_conversion",
                weight=fh_weights["cash_conversion"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )

        # Leverage and interest burden (0.50 net debt / opinc, 0.50 interest coverage)
        net_debt = entity_input.fast_valuation_assessment.base.net_debt
        latest_op = periods[-1].metrics.get("operating_income", {}).value if periods[-1].metrics.get("operating_income") else None
        latest_int = periods[-1].metrics.get("interest_expense", {}).value if periods[-1].metrics.get("interest_expense") else None

        lev_scores = []
        if net_debt is not None and latest_op is not None and latest_op > 0:
            nd_ratio = net_debt / latest_op
            lev_scores.append(self._piecewise_linear(nd_ratio, "net_debt_to_opinc_curve"))

        if latest_int is not None:
            if latest_int == 0.0:
                lev_scores.append(100.0)
            elif latest_int > 0 and latest_op is not None and latest_op > 0:
                int_cov = latest_op / latest_int
                lev_scores.append(self._piecewise_linear(int_cov, "interest_coverage_curve"))

        if lev_scores:
            avg_lev = sum(lev_scores) / len(lev_scores)
            fh_metrics["leverage_and_interest_burden"] = FastScoringMetric(
                metric_id="leverage_and_interest_burden",
                raw_score=avg_lev,
                weight=fh_weights["leverage_and_interest_burden"],
                weighted_score=avg_lev * fh_weights["leverage_and_interest_burden"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )
        else:
            fh_metrics["leverage_and_interest_burden"] = FastScoringMetric(
                metric_id="leverage_and_interest_burden",
                weight=fh_weights["leverage_and_interest_burden"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                blocking_reasons=["MISSING_DEBT_AND_INTEREST_METRICS"],
            )

        # Liquidity: current_ratio evaluated via authorized current_ratio_curve
        latest_cr = None
        if hasattr(periods[-1], "derived_metrics") and periods[-1].derived_metrics:
            cr_obj = periods[-1].derived_metrics.get("current_ratio")
            if cr_obj:
                latest_cr = getattr(cr_obj, "value", None) if hasattr(cr_obj, "value") else (cr_obj.get("value") if isinstance(cr_obj, dict) else None)
        if latest_cr is None:
            ca_obj = periods[-1].metrics.get("current_assets")
            cl_obj = periods[-1].metrics.get("current_liabilities")
            ca_val = getattr(ca_obj, "value", None) if ca_obj else (ca_obj.get("value") if isinstance(ca_obj, dict) else None)
            cl_val = getattr(cl_obj, "value", None) if cl_obj else (cl_obj.get("value") if isinstance(cl_obj, dict) else None)
            if ca_val is not None and cl_val is not None and cl_val > 0:
                latest_cr = ca_val / cl_val

        if latest_cr is not None and latest_cr > 0:
            cr_score = self._piecewise_linear(latest_cr, "current_ratio_curve")
            fh_metrics["liquidity"] = FastScoringMetric(
                metric_id="liquidity",
                value=latest_cr,
                raw_score=cr_score,
                weight=fh_weights["liquidity"],
                weighted_score=cr_score * fh_weights["liquidity"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )
        else:
            fh_metrics["liquidity"] = FastScoringMetric(
                metric_id="liquidity",
                weight=fh_weights["liquidity"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                blocking_reasons=["CURRENT_RATIO_NOT_REPORTED_IN_AUDITED_SERIES"],
            )

        # Dilution (diluted_share_cagr)
        if s0 and sn and s0 > 0 and sn > 0 and elapsed_years > 0:
            share_cagr = (sn / s0) ** (1.0 / elapsed_years) - 1.0
            fh_metrics["dilution"] = FastScoringMetric(
                metric_id="dilution",
                value=share_cagr,
                raw_score=self._piecewise_linear(share_cagr, "dilution_curve"),
                weight=fh_weights["dilution"],
                weighted_score=self._piecewise_linear(share_cagr, "dilution_curve") * fh_weights["dilution"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )
        else:
            fh_metrics["dilution"] = FastScoringMetric(
                metric_id="dilution",
                weight=fh_weights["dilution"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )

        # Stock-based compensation (sbc_to_revenue)
        latest_sbc = periods[-1].metrics.get("sbc", {}).value if periods[-1].metrics.get("sbc") else None
        latest_rev = periods[-1].metrics.get("revenue", {}).value if periods[-1].metrics.get("revenue") else None
        if latest_sbc is not None and latest_rev is not None and latest_rev > 0:
            sbc_ratio = latest_sbc / latest_rev
            fh_metrics["stock_based_compensation"] = FastScoringMetric(
                metric_id="stock_based_compensation",
                value=sbc_ratio,
                raw_score=self._piecewise_linear(sbc_ratio, "sbc_to_revenue_curve"),
                weight=fh_weights["stock_based_compensation"],
                weighted_score=self._piecewise_linear(sbc_ratio, "sbc_to_revenue_curve") * fh_weights["stock_based_compensation"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )
        else:
            fh_metrics["stock_based_compensation"] = FastScoringMetric(
                metric_id="stock_based_compensation",
                weight=fh_weights["stock_based_compensation"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )

        # Capital allocation (qualitative)
        cap_alloc = entity_input.qualitative_assessments.get("capital_allocation")
        if cap_alloc and cap_alloc.to_score() is not None:
            fh_metrics["capital_allocation"] = FastScoringMetric(
                metric_id="capital_allocation",
                raw_score=cap_alloc.to_score(),
                weight=fh_weights["capital_allocation"],
                weighted_score=cap_alloc.to_score() * fh_weights["capital_allocation"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=cap_alloc.confidence,
            )
        else:
            fh_metrics["capital_allocation"] = FastScoringMetric(
                metric_id="capital_allocation",
                weight=fh_weights["capital_allocation"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )

        scored_w = sum(m.weight for m in fh_metrics.values() if m.raw_score is not None)
        tot_w = sum(fh_weights.values())
        cov = scored_w / tot_w if tot_w > 0 else 0.0

        if cov >= min_cov:
            raw_dim = sum(m.weighted_score for m in fh_metrics.values() if m.weighted_score is not None) / cov
            dim_status = ScoringStatusEnum.PROVISIONAL
            diag_partial = None
        else:
            raw_dim = None
            dim_status = ScoringStatusEnum.INSUFFICIENT_DATA
            diag_partial = (
                sum(m.weighted_score for m in fh_metrics.values() if m.weighted_score is not None) / cov
                if cov > 0
                else None
            )

        orig_w = self.policy.company_score_weights["FINANCIAL_HEALTH_AND_SHAREHOLDER_ECONOMICS"]
        c_dims["FINANCIAL_HEALTH_AND_SHAREHOLDER_ECONOMICS"] = FastScoreDimension(
            dimension="FINANCIAL_HEALTH_AND_SHAREHOLDER_ECONOMICS",
            metrics=fh_metrics,
            raw_score=raw_dim,
            original_weight=orig_w,
            effective_weight=orig_w,
            weighted_score=raw_dim * orig_w if raw_dim is not None else None,
            coverage=cov,
            diagnostic_partial_score=diag_partial,
            status=dim_status,
            confidence=ConfidenceEnum.HIGH if cov >= 0.8 else ConfidenceEnum.MEDIUM,
            limitations=["Invested capital not reconciled; ROIC and spread excluded."],
            blocking_reasons=[] if dim_status != ScoringStatusEnum.INSUFFICIENT_DATA else ["COVERAGE_BELOW_MINIMUM"],
        )

        # D. COMPETITIVE_STRENGTH (0.30) [Qualitative Structured]
        cs_metrics: Dict[str, FastScoringMetric] = {}
        cs_weights = self.policy.dimension_metric_weights["COMPETITIVE_STRENGTH"]

        mandatory_cs = ["moat", "economic_value_capture", "competitive_trajectory"]
        for cs_key in cs_weights:
            cs_eval = entity_input.qualitative_assessments.get(cs_key)
            if cs_eval and cs_eval.to_score() is not None:
                cs_metrics[cs_key] = FastScoringMetric(
                    metric_id=cs_key,
                    raw_score=cs_eval.to_score(),
                    weight=cs_weights[cs_key],
                    weighted_score=cs_eval.to_score() * cs_weights[cs_key],
                    status=ScoringStatusEnum.PROVISIONAL,
                    confidence=cs_eval.confidence,
                )
            else:
                cs_metrics[cs_key] = FastScoringMetric(
                    metric_id=cs_key,
                    weight=cs_weights[cs_key],
                    status=ScoringStatusEnum.INSUFFICIENT_DATA,
                    confidence=ConfidenceEnum.INSUFFICIENT,
                    blocking_reasons=["STRUCTURED_QUALITATIVE_ASSESSMENT_NOT_FOUND"],
                )

        has_mandatories = all(cs_metrics[k].raw_score is not None for k in mandatory_cs)
        scored_w = sum(m.weight for m in cs_metrics.values() if m.raw_score is not None)
        tot_w = sum(cs_weights.values())
        cov = scored_w / tot_w if tot_w > 0 else 0.0

        cs_min_cov = self.policy.coverage_rules["competitive_strength_minimum_coverage"]
        if cov >= cs_min_cov and has_mandatories:
            raw_dim = sum(m.weighted_score for m in cs_metrics.values() if m.weighted_score is not None) / cov
            dim_status = ScoringStatusEnum.PROVISIONAL
            diag_partial = None
        else:
            raw_dim = None
            dim_status = ScoringStatusEnum.INSUFFICIENT_DATA
            diag_partial = (
                sum(m.weighted_score for m in cs_metrics.values() if m.weighted_score is not None) / cov
                if cov > 0
                else None
            )

        orig_w = self.policy.company_score_weights["COMPETITIVE_STRENGTH"]
        c_dims["COMPETITIVE_STRENGTH"] = FastScoreDimension(
            dimension="COMPETITIVE_STRENGTH",
            metrics=cs_metrics,
            raw_score=raw_dim,
            original_weight=orig_w,
            effective_weight=orig_w,
            weighted_score=raw_dim * orig_w if raw_dim is not None else None,
            coverage=cov,
            diagnostic_partial_score=diag_partial,
            status=dim_status,
            confidence=ConfidenceEnum.HIGH if cov >= 0.8 else ConfidenceEnum.MEDIUM,
            limitations=["Qualitative structured assessments required; not substitutable by gross margin."],
            blocking_reasons=[] if dim_status != ScoringStatusEnum.INSUFFICIENT_DATA else [
                "MISSING_MANDATORY_QUALITATIVE_COMPONENTS_OR_LOW_COVERAGE"
            ],
        )

        # E. EXECUTION_AND_RISK (0.10)
        er_metrics: Dict[str, FastScoringMetric] = {}
        er_weights = self.policy.dimension_metric_weights["EXECUTION_AND_RISK"]

        # operating_volatility (quantitative)
        op_vals = [p.metrics.get("operating_income", {}).value for p in periods if p.metrics.get("operating_income") and p.metrics.get("operating_income").value is not None]
        if len(op_vals) >= 5 and sum(op_vals) != 0:
            mean_op = sum(op_vals) / len(op_vals)
            var_op = sum((v - mean_op) ** 2 for v in op_vals) / (len(op_vals) - 1)
            std_op = math.sqrt(var_op)
            cv_op = std_op / abs(mean_op)
            er_metrics["operating_volatility"] = FastScoringMetric(
                metric_id="operating_volatility",
                value=cv_op,
                raw_score=self._piecewise_linear(cv_op, "operating_volatility_curve"),
                weight=er_weights["operating_volatility"],
                weighted_score=self._piecewise_linear(cv_op, "operating_volatility_curve") * er_weights["operating_volatility"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )
        else:
            er_metrics["operating_volatility"] = FastScoringMetric(
                metric_id="operating_volatility",
                weight=er_weights["operating_volatility"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )

        # Qualitative risk metrics
        for er_key in [
            "operational_execution",
            "capital_allocation_execution",
            "accounting_risk",
            "customer_or_product_concentration",
            "management_dependency",
            "structural_risk",
            "unresolved_uncertainties",
        ]:
            is_risk = er_key in ["accounting_risk", "customer_or_product_concentration", "management_dependency", "structural_risk", "unresolved_uncertainties"]
            er_eval = entity_input.qualitative_assessments.get(er_key)
            if er_eval and er_eval.to_score(is_risk=is_risk) is not None:
                er_metrics[er_key] = FastScoringMetric(
                    metric_id=er_key,
                    raw_score=er_eval.to_score(is_risk=is_risk),
                    weight=er_weights[er_key],
                    weighted_score=er_eval.to_score(is_risk=is_risk) * er_weights[er_key],
                    status=ScoringStatusEnum.PROVISIONAL,
                    confidence=er_eval.confidence,
                )
            else:
                er_metrics[er_key] = FastScoringMetric(
                    metric_id=er_key,
                    weight=er_weights[er_key],
                    status=ScoringStatusEnum.INSUFFICIENT_DATA,
                    confidence=ConfidenceEnum.INSUFFICIENT,
                )

        scored_w = sum(m.weight for m in er_metrics.values() if m.raw_score is not None)
        tot_w = sum(er_weights.values())
        cov = scored_w / tot_w if tot_w > 0 else 0.0

        if cov >= min_cov:
            raw_dim = sum(m.weighted_score for m in er_metrics.values() if m.weighted_score is not None) / cov
            dim_status = ScoringStatusEnum.PROVISIONAL
            diag_partial = None
        else:
            raw_dim = None
            dim_status = ScoringStatusEnum.INSUFFICIENT_DATA
            diag_partial = (
                sum(m.weighted_score for m in er_metrics.values() if m.weighted_score is not None) / cov
                if cov > 0
                else None
            )

        orig_w = self.policy.company_score_weights["EXECUTION_AND_RISK"]
        c_dims["EXECUTION_AND_RISK"] = FastScoreDimension(
            dimension="EXECUTION_AND_RISK",
            metrics=er_metrics,
            raw_score=raw_dim,
            original_weight=orig_w,
            effective_weight=orig_w,
            weighted_score=raw_dim * orig_w if raw_dim is not None else None,
            coverage=cov,
            diagnostic_partial_score=diag_partial,
            status=dim_status,
            confidence=ConfidenceEnum.HIGH if cov >= 0.8 else ConfidenceEnum.MEDIUM,
            limitations=[] if cov >= 1.0 else ["Partial metrics coverage in execution and risk."],
            blocking_reasons=[] if dim_status != ScoringStatusEnum.INSUFFICIENT_DATA else ["COVERAGE_BELOW_MINIMUM"],
        )

        # Aggregate Company Score
        c_crit = self.policy.company_score_critical_dimensions
        c_crit_satisfied = all(c_dims[d].status != ScoringStatusEnum.INSUFFICIENT_DATA for d in c_crit)
        c_overall_cov = sum(self.policy.company_score_weights[d] * c_dims[d].coverage for d in c_dims)

        c_min_tot_cov = self.policy.coverage_rules["company_score_minimum_coverage"]
        c_blocking: List[str] = []

        if not c_crit_satisfied:
            for d in c_crit:
                if c_dims[d].status == ScoringStatusEnum.INSUFFICIENT_DATA:
                    c_blocking.append(f"CRITICAL_DIMENSION_BLOCKED_{d}")
        if c_overall_cov < c_min_tot_cov:
            c_blocking.append("COMPANY_SCORE_COVERAGE_BELOW_MINIMUM")

        if not c_crit_satisfied or c_overall_cov < c_min_tot_cov:
            c_score_val = None
            c_status = ScoringStatusEnum.INSUFFICIENT_DATA
            c_reweight = False
        else:
            # Check if all dimensions calculable or reweighting needed
            calc_dims = [d for d in c_dims if c_dims[d].raw_score is not None]
            calc_w = sum(self.policy.company_score_weights[d] for d in calc_dims)

            if calc_w < 1.0:
                c_reweight = True
                for d in calc_dims:
                    c_dims[d].effective_weight = self.policy.company_score_weights[d] / calc_w
                    c_dims[d].weighted_score = c_dims[d].raw_score * c_dims[d].effective_weight
                c_score_val = sum(c_dims[d].weighted_score for d in calc_dims)
                c_status = ScoringStatusEnum.PROVISIONAL
            else:
                c_reweight = False
                c_score_val = sum(c_dims[d].weighted_score for d in calc_dims)
                c_status = ScoringStatusEnum.PROVISIONAL

        company_score = FastCompanyScore(
            dimensions=c_dims,
            pre_constraint_score=c_score_val,
            coverage=c_overall_cov,
            applicable_weight=sum(self.policy.company_score_weights[d] for d in c_dims if c_dims[d].raw_score is not None),
            missing_inputs=[d for d in c_dims if c_dims[d].raw_score is None],
            reweighting_applied=c_reweight,
            fatal_flaw_consequences_applied=False,
            total_score=c_score_val,
            status=c_status,
            confidence=ConfidenceEnum.MEDIUM if c_status == ScoringStatusEnum.PROVISIONAL else ConfidenceEnum.INSUFFICIENT,
            critical_dimensions_satisfied=c_crit_satisfied,
            limitations=["Company score measures operational quality exclusively, independent of share price."] if c_score_val else [],
            blocking_reasons=c_blocking,
        )

        # --- INVESTMENT SCORE EVALUATION ---
        inv_dims: Dict[str, FastScoreDimension] = {}
        val_assess = entity_input.fast_valuation_assessment
        m_price = val_assess.market_comparison.market_price
        shares_out = val_assess.base.diluted_shares_outstanding

        # 1. INTRINSIC_VALUE_AND_MARGIN_OF_SAFETY (0.40)
        iv_metrics: Dict[str, FastScoringMetric] = {}
        iv_weights = self.policy.dimension_metric_weights["INTRINSIC_VALUE_AND_MARGIN_OF_SAFETY"]

        base_val = val_assess.base.equity_value_per_share
        bear_val = val_assess.bear.equity_value_per_share
        bull_val = val_assess.bull.equity_value_per_share

        if base_val is not None and m_price is not None and base_val > 0 and m_price > 0:
            # margin of safety: (intrinsic - price) / intrinsic
            mos = (base_val - m_price) / base_val
            iv_metrics["base_margin_of_safety"] = FastScoringMetric(
                metric_id="base_margin_of_safety",
                value=mos,
                raw_score=self._piecewise_linear(mos, "margin_of_safety_curve"),
                weight=iv_weights["base_margin_of_safety"],
                weighted_score=self._piecewise_linear(mos, "margin_of_safety_curve") * iv_weights["base_margin_of_safety"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )

            # base expected upside: (intrinsic - price) / price
            base_up = (base_val - m_price) / m_price
            iv_metrics["base_expected_upside"] = FastScoringMetric(
                metric_id="base_expected_upside",
                value=base_up,
                raw_score=self._piecewise_linear(base_up, "expected_upside_curve"),
                weight=iv_weights["base_expected_upside"],
                weighted_score=self._piecewise_linear(base_up, "expected_upside_curve") * iv_weights["base_expected_upside"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )
        else:
            iv_metrics["base_margin_of_safety"] = FastScoringMetric(
                metric_id="base_margin_of_safety",
                weight=iv_weights["base_margin_of_safety"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )
            iv_metrics["base_expected_upside"] = FastScoringMetric(
                metric_id="base_expected_upside",
                weight=iv_weights["base_expected_upside"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )

        if bear_val is not None and m_price is not None and m_price > 0:
            bear_up = (bear_val - m_price) / m_price
            iv_metrics["bear_expected_upside"] = FastScoringMetric(
                metric_id="bear_expected_upside",
                value=bear_up,
                raw_score=self._piecewise_linear(bear_up, "expected_upside_curve"),
                weight=iv_weights["bear_expected_upside"],
                weighted_score=self._piecewise_linear(bear_up, "expected_upside_curve") * iv_weights["bear_expected_upside"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )
        else:
            iv_metrics["bear_expected_upside"] = FastScoringMetric(
                metric_id="bear_expected_upside",
                weight=iv_weights["bear_expected_upside"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )

        if bull_val is not None and m_price is not None and m_price > 0:
            bull_up = (bull_val - m_price) / m_price
            iv_metrics["bull_expected_upside"] = FastScoringMetric(
                metric_id="bull_expected_upside",
                value=bull_up,
                raw_score=self._piecewise_linear(bull_up, "expected_upside_curve"),
                weight=iv_weights["bull_expected_upside"],
                weighted_score=self._piecewise_linear(bull_up, "expected_upside_curve") * iv_weights["bull_expected_upside"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )
        else:
            iv_metrics["bull_expected_upside"] = FastScoringMetric(
                metric_id="bull_expected_upside",
                weight=iv_weights["bull_expected_upside"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )

        # Sensitivity floor ratio
        proj_sens = entity_input.fast_projection_assessment.sensitivity_grid
        if proj_sens and proj_sens.cells and base_val is not None and net_debt is not None and shares_out is not None:
            valid_cell_evs = [c.enterprise_value for c in proj_sens.cells if c.enterprise_value is not None]
            if valid_cell_evs:
                min_cell_ev = min(valid_cell_evs)
                min_cell_per_share = (min_cell_ev - net_debt) / shares_out
                sens_floor_ratio = min_cell_per_share / base_val
                iv_metrics["valuation_sensitivity_resilience"] = FastScoringMetric(
                    metric_id="valuation_sensitivity_resilience",
                    value=sens_floor_ratio,
                    raw_score=self._piecewise_linear(sens_floor_ratio, "sensitivity_floor_curve"),
                    weight=iv_weights["valuation_sensitivity_resilience"],
                    weighted_score=self._piecewise_linear(sens_floor_ratio, "sensitivity_floor_curve") * iv_weights["valuation_sensitivity_resilience"],
                    status=ScoringStatusEnum.PROVISIONAL,
                    confidence=ConfidenceEnum.HIGH,
                )
            else:
                iv_metrics["valuation_sensitivity_resilience"] = FastScoringMetric(
                    metric_id="valuation_sensitivity_resilience",
                    weight=iv_weights["valuation_sensitivity_resilience"],
                    status=ScoringStatusEnum.INSUFFICIENT_DATA,
                    confidence=ConfidenceEnum.INSUFFICIENT,
                )
        else:
            iv_metrics["valuation_sensitivity_resilience"] = FastScoringMetric(
                metric_id="valuation_sensitivity_resilience",
                weight=iv_weights["valuation_sensitivity_resilience"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )

        scored_w = sum(m.weight for m in iv_metrics.values() if m.raw_score is not None)
        tot_w = sum(iv_weights.values())
        cov = scored_w / tot_w if tot_w > 0 else 0.0

        iv_min_cov = self.policy.coverage_rules["intrinsic_value_minimum_coverage"]
        if cov >= iv_min_cov:
            raw_dim = sum(m.weighted_score for m in iv_metrics.values() if m.weighted_score is not None) / cov
            dim_status = ScoringStatusEnum.PROVISIONAL
            diag_partial = None
        else:
            raw_dim = None
            dim_status = ScoringStatusEnum.INSUFFICIENT_DATA
            diag_partial = (
                sum(m.weighted_score for m in iv_metrics.values() if m.weighted_score is not None) / cov
                if cov > 0
                else None
            )

        orig_w = self.policy.investment_score_weights["INTRINSIC_VALUE_AND_MARGIN_OF_SAFETY"]
        inv_dims["INTRINSIC_VALUE_AND_MARGIN_OF_SAFETY"] = FastScoreDimension(
            dimension="INTRINSIC_VALUE_AND_MARGIN_OF_SAFETY",
            metrics=iv_metrics,
            raw_score=raw_dim,
            original_weight=orig_w,
            effective_weight=orig_w,
            weighted_score=raw_dim * orig_w if raw_dim is not None else None,
            coverage=cov,
            diagnostic_partial_score=diag_partial,
            status=dim_status,
            confidence=ConfidenceEnum.HIGH if cov >= 0.8 else ConfidenceEnum.MEDIUM,
            limitations=[] if cov >= 1.0 else ["Partial metrics in intrinsic value dimension."],
            blocking_reasons=[] if dim_status != ScoringStatusEnum.INSUFFICIENT_DATA else ["VALUATION_METRICS_MISSING"],
        )

        # 2. IMPLIED_EXPECTATIONS (0.25) [Reverse DCF]
        # Read base fcff from fast_projection_assessment explicit projection
        opening_fcff = entity_input.fast_projection_assessment.explicit_projection.base_fcff
        wacc_val = entity_input.fast_projection_assessment.terminal_value.wacc_used
        g_term_val = entity_input.fast_projection_assessment.terminal_value.terminal_growth_rate

        market_cap = (m_price * shares_out) if (m_price and shares_out) else None
        market_ev = (market_cap + net_debt) if (market_cap is not None and net_debt is not None) else None

        implied_g, dcf_iters, dcf_res, dcf_stat = self._solve_reverse_dcf(
            market_ev=market_ev,
            base_fcff=opening_fcff,
            wacc=wacc_val,
            g_term=g_term_val,
        )

        ie_metrics: Dict[str, FastScoringMetric] = {}
        ie_weights = self.policy.dimension_metric_weights["IMPLIED_EXPECTATIONS"]

        if dcf_stat == "CONVERGED" and implied_g is not None:
            ie_score = self._piecewise_linear(implied_g, "implied_growth_curve")
            ie_metrics["constant_fcf_growth_equivalent"] = FastScoringMetric(
                metric_id="constant_fcf_growth_equivalent",
                value=implied_g,
                raw_score=ie_score,
                weight=ie_weights["constant_fcf_growth_equivalent"],
                weighted_score=ie_score * ie_weights["constant_fcf_growth_equivalent"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
                limitations=["Reverse DCF simplified constant growth equivalent; does not capture all market dynamics."],
            )
            reverse_dcf_assessment = FastReverseDcfAssessment(
                target_market_enterprise_value=market_ev,
                base_fcff=opening_fcff,
                wacc=wacc_val,
                terminal_growth_rate=g_term_val,
                implied_growth=implied_g,
                solver_method="BISECTION",
                solver_interval=[-0.50, 1.00],
                iterations=dcf_iters,
                residual=dcf_res,
                implied_expectations_status="CONVERGED",
                score=ie_score,
                status=ScoringStatusEnum.PROVISIONAL,
                limitations=["Constant growth proxy; does not reflect operational revisions."],
            )
            raw_dim = ie_score
            dim_status = ScoringStatusEnum.PROVISIONAL
            cov = 1.0
        else:
            ie_metrics["constant_fcf_growth_equivalent"] = FastScoringMetric(
                metric_id="constant_fcf_growth_equivalent",
                weight=ie_weights["constant_fcf_growth_equivalent"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                blocking_reasons=[f"REVERSE_DCF_FAILED: {dcf_stat}"],
            )
            reverse_dcf_assessment = FastReverseDcfAssessment(
                target_market_enterprise_value=market_ev,
                base_fcff=opening_fcff,
                wacc=wacc_val,
                terminal_growth_rate=g_term_val,
                implied_expectations_status=dcf_stat,
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                limitations=["Reverse DCF could not solve for root."],
            )
            raw_dim = None
            dim_status = ScoringStatusEnum.INSUFFICIENT_DATA
            cov = 0.0

        orig_w = self.policy.investment_score_weights["IMPLIED_EXPECTATIONS"]
        inv_dims["IMPLIED_EXPECTATIONS"] = FastScoreDimension(
            dimension="IMPLIED_EXPECTATIONS",
            metrics=ie_metrics,
            raw_score=raw_dim,
            original_weight=orig_w,
            effective_weight=orig_w,
            weighted_score=raw_dim * orig_w if raw_dim is not None else None,
            coverage=cov,
            status=dim_status,
            confidence=ConfidenceEnum.HIGH if cov == 1.0 else ConfidenceEnum.INSUFFICIENT,
            limitations=[] if cov == 1.0 else ["Implied expectations could not be calculated."],
            blocking_reasons=[] if dim_status != ScoringStatusEnum.INSUFFICIENT_DATA else [f"IMPLIED_EXPECTATIONS_{dcf_stat}"],
        )

        # 3. EXPECTATION_GAP (0.25)
        eg_metrics: Dict[str, FastScoringMetric] = {}
        eg_weights = self.policy.dimension_metric_weights["EXPECTATION_GAP"]

        # Supported growth priority: declared provisional growth path from Block 3
        proj_years = entity_input.fast_projection_assessment.explicit_projection.annual_projections
        if proj_years and implied_g is not None:
            growth_rates = [y.growth_rate for y in proj_years if y.growth_rate is not None]
            if len(growth_rates) >= 5:
                # geometric mean: (product(1 + g_t))^(1/n) - 1
                prod = 1.0
                for g in growth_rates:
                    prod *= (1.0 + g)
                supported_g = (prod ** (1.0 / len(growth_rates))) - 1.0
                exp_gap = supported_g - implied_g
                eg_score = self._piecewise_linear(exp_gap, "expectation_gap_curve")
                eg_metrics["expectation_gap"] = FastScoringMetric(
                    metric_id="expectation_gap",
                    value=exp_gap,
                    raw_score=eg_score,
                    weight=eg_weights["expectation_gap"],
                    weighted_score=eg_score * eg_weights["expectation_gap"],
                    status=ScoringStatusEnum.PROVISIONAL,
                    confidence=ConfidenceEnum.HIGH,
                    limitations=["Supported growth derived from declared provisional projection path."],
                )
                raw_dim = eg_score
                dim_status = ScoringStatusEnum.PROVISIONAL
                cov = 1.0
            else:
                eg_metrics["expectation_gap"] = FastScoringMetric(
                    metric_id="expectation_gap",
                    weight=eg_weights["expectation_gap"],
                    status=ScoringStatusEnum.INSUFFICIENT_DATA,
                    confidence=ConfidenceEnum.INSUFFICIENT,
                )
                raw_dim = None
                dim_status = ScoringStatusEnum.INSUFFICIENT_DATA
                cov = 0.0
        else:
            eg_metrics["expectation_gap"] = FastScoringMetric(
                metric_id="expectation_gap",
                weight=eg_weights["expectation_gap"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
                blocking_reasons=["MISSING_SUPPORTED_OR_IMPLIED_GROWTH"],
            )
            raw_dim = None
            dim_status = ScoringStatusEnum.INSUFFICIENT_DATA
            cov = 0.0

        orig_w = self.policy.investment_score_weights["EXPECTATION_GAP"]
        inv_dims["EXPECTATION_GAP"] = FastScoreDimension(
            dimension="EXPECTATION_GAP",
            metrics=eg_metrics,
            raw_score=raw_dim,
            original_weight=orig_w,
            effective_weight=orig_w,
            weighted_score=raw_dim * orig_w if raw_dim is not None else None,
            coverage=cov,
            status=dim_status,
            confidence=ConfidenceEnum.HIGH if cov == 1.0 else ConfidenceEnum.INSUFFICIENT,
            limitations=[] if cov == 1.0 else ["Expectation gap could not be evaluated."],
            blocking_reasons=[] if dim_status != ScoringStatusEnum.INSUFFICIENT_DATA else ["EXPECTATION_GAP_INPUTS_MISSING"],
        )

        # 4. RELATIVE_VALUATION (0.10)
        rv_metrics: Dict[str, FastScoringMetric] = {}
        rv_weights = self.policy.dimension_metric_weights["RELATIVE_VALUATION"]

        norm_fcff = opening_fcff
        if norm_fcff and market_cap and norm_fcff > 0 and market_cap > 0:
            # fcf_yield
            fcf_y = norm_fcff / market_cap
            rv_metrics["fcf_yield"] = FastScoringMetric(
                metric_id="fcf_yield",
                value=fcf_y,
                raw_score=self._piecewise_linear(fcf_y, "fcf_yield_curve"),
                weight=rv_weights["fcf_yield"],
                weighted_score=self._piecewise_linear(fcf_y, "fcf_yield_curve") * rv_weights["fcf_yield"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )

            # p_to_fcf
            p_fcf = market_cap / norm_fcff
            rv_metrics["p_to_fcf"] = FastScoringMetric(
                metric_id="p_to_fcf",
                value=p_fcf,
                raw_score=self._piecewise_linear(p_fcf, "p_to_fcf_curve"),
                weight=rv_weights["p_to_fcf"],
                weighted_score=self._piecewise_linear(p_fcf, "p_to_fcf_curve") * rv_weights["p_to_fcf"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )
        else:
            rv_metrics["fcf_yield"] = FastScoringMetric(
                metric_id="fcf_yield",
                weight=rv_weights["fcf_yield"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )
            rv_metrics["p_to_fcf"] = FastScoringMetric(
                metric_id="p_to_fcf",
                weight=rv_weights["p_to_fcf"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )

        if norm_fcff and market_ev and norm_fcff > 0 and market_ev > 0:
            # ev_to_fcff
            ev_fcff = market_ev / norm_fcff
            rv_metrics["ev_to_fcff"] = FastScoringMetric(
                metric_id="ev_to_fcff",
                value=ev_fcff,
                raw_score=self._piecewise_linear(ev_fcff, "ev_to_fcff_curve"),
                weight=rv_weights["ev_to_fcff"],
                weighted_score=self._piecewise_linear(ev_fcff, "ev_to_fcff_curve") * rv_weights["ev_to_fcff"],
                status=ScoringStatusEnum.PROVISIONAL,
                confidence=ConfidenceEnum.HIGH,
            )
        else:
            rv_metrics["ev_to_fcff"] = FastScoringMetric(
                metric_id="ev_to_fcff",
                weight=rv_weights["ev_to_fcff"],
                status=ScoringStatusEnum.INSUFFICIENT_DATA,
                confidence=ConfidenceEnum.INSUFFICIENT,
            )

        # own history and peer percentiles: not structured in v1
        rv_metrics["own_history_percentile"] = FastScoringMetric(
            metric_id="own_history_percentile",
            weight=rv_weights["own_history_percentile"],
            status=ScoringStatusEnum.INSUFFICIENT_DATA,
            confidence=ConfidenceEnum.INSUFFICIENT,
        )
        rv_metrics["valid_peer_percentile"] = FastScoringMetric(
            metric_id="valid_peer_percentile",
            weight=rv_weights["valid_peer_percentile"],
            status=ScoringStatusEnum.INSUFFICIENT_DATA,
            confidence=ConfidenceEnum.INSUFFICIENT,
        )

        scored_w = sum(m.weight for m in rv_metrics.values() if m.raw_score is not None)
        tot_w = sum(rv_weights.values())
        cov = scored_w / tot_w if tot_w > 0 else 0.0

        rv_min_cov = self.policy.coverage_rules["relative_valuation_minimum_coverage"]
        if cov >= rv_min_cov:
            raw_dim = sum(m.weighted_score for m in rv_metrics.values() if m.weighted_score is not None) / cov
            dim_status = ScoringStatusEnum.PROVISIONAL
            diag_partial = None
        else:
            raw_dim = None
            dim_status = ScoringStatusEnum.INSUFFICIENT_DATA
            diag_partial = (
                sum(m.weighted_score for m in rv_metrics.values() if m.weighted_score is not None) / cov
                if cov > 0
                else None
            )

        orig_w = self.policy.investment_score_weights["RELATIVE_VALUATION"]
        inv_dims["RELATIVE_VALUATION"] = FastScoreDimension(
            dimension="RELATIVE_VALUATION",
            metrics=rv_metrics,
            raw_score=raw_dim,
            original_weight=orig_w,
            effective_weight=orig_w,
            weighted_score=raw_dim * orig_w if raw_dim is not None else None,
            coverage=cov,
            diagnostic_partial_score=diag_partial,
            status=dim_status,
            confidence=ConfidenceEnum.HIGH if cov >= 0.8 else ConfidenceEnum.MEDIUM,
            limitations=[
                "Related valuation ratios are retained with limited combined weight and are not represented as a separate multiples component."
            ],
            blocking_reasons=[] if dim_status != ScoringStatusEnum.INSUFFICIENT_DATA else ["RELATIVE_VALUATION_COVERAGE_LOW"],
        )

        # Aggregate Investment Score
        inv_crit = self.policy.investment_score_critical_dimensions
        inv_crit_satisfied = all(inv_dims[d].status != ScoringStatusEnum.INSUFFICIENT_DATA for d in inv_crit)
        inv_overall_cov = sum(self.policy.investment_score_weights[d] * inv_dims[d].coverage for d in inv_dims)

        inv_min_tot_cov = self.policy.coverage_rules["investment_score_minimum_coverage"]
        inv_blocking: List[str] = []

        if val_assess.base.equity_value_per_share is None:
            inv_blocking.append("MISSING_VALUATION")

        if not inv_crit_satisfied:
            for d in inv_crit:
                if inv_dims[d].status == ScoringStatusEnum.INSUFFICIENT_DATA:
                    inv_blocking.append(f"CRITICAL_DIMENSION_BLOCKED_{d}")
        if inv_overall_cov < inv_min_tot_cov:
            inv_blocking.append("INVESTMENT_SCORE_COVERAGE_BELOW_MINIMUM")

        if not inv_crit_satisfied or inv_overall_cov < inv_min_tot_cov:
            inv_score_val = None
            inv_status = ScoringStatusEnum.INSUFFICIENT_DATA
            inv_reweight = False
        else:
            calc_dims = [d for d in inv_dims if inv_dims[d].raw_score is not None]
            calc_w = sum(self.policy.investment_score_weights[d] for d in calc_dims)

            if calc_w < 1.0:
                inv_reweight = True
                for d in calc_dims:
                    inv_dims[d].effective_weight = self.policy.investment_score_weights[d] / calc_w
                    inv_dims[d].weighted_score = inv_dims[d].raw_score * inv_dims[d].effective_weight
                inv_score_val = sum(inv_dims[d].weighted_score for d in calc_dims)
                inv_status = ScoringStatusEnum.PROVISIONAL
            else:
                inv_reweight = False
                inv_score_val = sum(inv_dims[d].weighted_score for d in calc_dims)
                inv_status = ScoringStatusEnum.PROVISIONAL

        investment_score = FastInvestmentScore(
            company_score_reference=None,
            valuation_reference=entity_input.source_references.get("fast_valuation_assessment"),
            dimensions=inv_dims,
            reverse_dcf=reverse_dcf_assessment,
            pre_constraint_score=inv_score_val,
            coverage=inv_overall_cov,
            applicable_weight=sum(self.policy.investment_score_weights[d] for d in inv_dims if inv_dims[d].raw_score is not None),
            missing_inputs=[d for d in inv_dims if inv_dims[d].raw_score is None],
            reweighting_applied=inv_reweight,
            fatal_flaw_consequences_applied=False,
            total_score=inv_score_val,
            status=inv_status,
            confidence=ConfidenceEnum.MEDIUM if inv_status == ScoringStatusEnum.PROVISIONAL else ConfidenceEnum.INSUFFICIENT,
            critical_dimensions_satisfied=inv_crit_satisfied,
            limitations=["Investment score is provisional and does not constitute a buy/sell trade recommendation."] if inv_score_val else [],
            blocking_reasons=inv_blocking,
        )

        # Fatal Flaws observation contract
        fatal_flaws = [
            FastFatalFlawAssessment(
                score_family="COMPANY_SCORE",
                category="persistent_operational_deterioration",
                status=FatalFlawStatusEnum.NOT_ASSESSED,
                confidence=ConfidenceEnum.INSUFFICIENT,
                evidence_ids=[],
                justification="No approved automated assessment rule in Fast Scoring v1 baseline.",
                declared_consequence=FatalFlawConsequenceEnum.COMPONENT_PENALTY,
            ),
            FastFatalFlawAssessment(
                score_family="COMPANY_SCORE",
                category="aggregate_growth_without_per_share_growth",
                status=FatalFlawStatusEnum.NOT_ASSESSED,
                confidence=ConfidenceEnum.INSUFFICIENT,
                evidence_ids=[],
                justification="No approved automated assessment rule in Fast Scoring v1 baseline.",
                declared_consequence=FatalFlawConsequenceEnum.COMPONENT_PENALTY,
            ),
            FastFatalFlawAssessment(
                score_family="INVESTMENT_SCORE",
                category="valuation_requiring_perfect_execution",
                status=FatalFlawStatusEnum.NOT_ASSESSED,
                confidence=ConfidenceEnum.INSUFFICIENT,
                evidence_ids=["REVERSE_DCF_G_IMPLIED"] if implied_g is not None else [],
                justification=(
                    f"Implied growth {implied_g*100:.2f}% observed via Reverse DCF, but fatal flaw classification rule not approved."
                    if implied_g is not None
                    else "Valuation unavailable."
                ),
                declared_consequence=FatalFlawConsequenceEnum.SCORE_CAP,
            ),
            FastFatalFlawAssessment(
                score_family="INVESTMENT_SCORE",
                category="return_driven_mostly_by_multiple_expansion",
                status=FatalFlawStatusEnum.NOT_ASSESSED,
                confidence=ConfidenceEnum.INSUFFICIENT,
                evidence_ids=[],
                justification="No approved automated assessment rule in Fast Scoring v1 baseline.",
                declared_consequence=FatalFlawConsequenceEnum.SCORE_CAP,
            ),
            FastFatalFlawAssessment(
                score_family="INVESTMENT_SCORE",
                category="unresolved_debt_burden",
                status=FatalFlawStatusEnum.NOT_ASSESSED,
                confidence=ConfidenceEnum.INSUFFICIENT,
                evidence_ids=[],
                justification="No approved automated assessment rule in Fast Scoring v1 baseline.",
                declared_consequence=FatalFlawConsequenceEnum.REVIEW_REQUIRED,
            ),
        ]

        assessment = FastScoringAssessment(
            ticker=entity_input.ticker,
            cik=entity_input.cik,
            legal_name=entity_input.legal_name,
            strategy_classification=entity_input.strategy_classification,
            scoring_strategy_status=ScoringStrategyStatusEnum.EVALUATED,
            company_score=company_score,
            investment_score=investment_score,
            fatal_flaws=fatal_flaws,
            investment_decision_authorization=InvestmentDecisionAuthorizationEnum.NOT_AUTHORIZED,
            recommendation_created=False,
            source_integrity_status="VERIFIED",
            limitations=limitations,
            blocking_reasons=blocking_reasons,
            artifact_content_hash=None,
        )

        assessment.artifact_content_hash = assessment.compute_canonical_content_hash()
        return assessment
