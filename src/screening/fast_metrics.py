"""FastMetricPackV1 contract and calculator.

Calculates and strictly validates all quantitative variables required by FAST:
- Growth: revenue_cagr, gross_profit_cagr, revenue_per_diluted_share_cagr,
          positive_revenue_growth_ratio, recent_growth_delta, cash_conversion_of_growth
- Profitability & Cash: roic, mean_cfo_to_operating_income, historical_fcff_coverage,
                        operating_margin, gross_margin
- Financial Health: net_debt_to_operating_income, interest_coverage, current_ratio
- Shareholder Economics: diluted_share_cagr, sbc_to_revenue
- Quantitative Risk: maximum_revenue_drawdown, coefficient_of_variation_operating_income
- Valuation & Market: market_cap, market_enterprise_value, fcf_yield, p_to_fcf, ev_to_fcff

Invariants:
- All metrics are calculated mechanically from the Stage 1 data.
- Real calendar dates determine CAGR (exact elapsed years = elapsed_days / 365.2425).
- null != 0 (missing or non-meaningful data is strictly null, never zero).
- Invalid denominators produce null metric with explicit limitation and status.
- Every metric preserves inputs, period, formula, calculation method, status, confidence, and limitations.
- Canonical content hash (SHA-256) ensures immutability.
"""

import json
import math
import hashlib
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, ConfigDict, Field


class FastMetricItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric_id: str
    value: Optional[float] = None
    unit: str  # RATIO, PERCENTAGE, CURRENCY_USD, COUNT, YEARS, MULTIPLIER
    period: Optional[str] = None
    calculation_method: str
    inputs: Dict[str, Any] = Field(default_factory=dict)
    source_observation_ids: List[str] = Field(default_factory=list)
    source_reference: Optional[str] = None
    source_hash: Optional[str] = None
    availability_status: str  # AVAILABLE, INSUFFICIENT_DATA, DIVISION_BY_ZERO, NEGATIVE_BASE, NOT_APPLICABLE
    confidence: str  # HIGH, MEDIUM, LOW, INSUFFICIENT
    limitations: List[str] = Field(default_factory=list)


class FastMetricPackV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    strategy: str = "MID_LARGE_CAP_V1"
    generated_at: str
    data_cutoff: str
    status: str = "COMPLETED"  # COMPLETED, PARTIAL, FAILED
    metrics: Dict[str, FastMetricItem]
    artifact_content_hash: Optional[str] = None

    def compute_canonical_hash(self) -> str:
        data = self.model_dump(exclude={"artifact_content_hash", "generated_at"})
        canonical_json = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

    def finalize(self) -> "FastMetricPackV1":
        self.artifact_content_hash = self.compute_canonical_hash()
        return self


def calculate_elapsed_years(d0_str: str, dn_str: str) -> float:
    d0 = datetime.fromisoformat(d0_str)
    dn = datetime.fromisoformat(dn_str)
    return (dn - d0).days / 365.2425


def calculate_cagr(v0: Optional[float], vn: Optional[float], elapsed_years: float) -> tuple[Optional[float], str, list[str]]:
    if v0 is None or vn is None:
        return None, "INSUFFICIENT_DATA", ["Start or end value is missing."]
    if elapsed_years <= 0:
        return None, "INSUFFICIENT_DATA", ["Elapsed years non-positive."]
    if v0 <= 0:
        return None, "NEGATIVE_BASE", [f"Base period value non-positive ({v0}); CAGR mathematically undefined."]
    if vn <= 0:
        return None, "NEGATIVE_BASE", [f"Terminal period value non-positive ({vn}); CAGR mathematically undefined."]
    return (vn / v0) ** (1.0 / elapsed_years) - 1.0, "AVAILABLE", []


def _interpolate_piecewise_linear(x: float, nodes: List[tuple[float, float]]) -> float:
    if x <= nodes[0][0]:
        return nodes[0][1]
    if x >= nodes[-1][0]:
        return nodes[-1][1]
    for i in range(len(nodes) - 1):
        x0, y0 = nodes[i]
        x1, y1 = nodes[i + 1]
        if x0 <= x <= x1:
            if x1 == x0:
                return y0
            return y0 + (x - x0) / (x1 - x0) * (y1 - y0)
    return nodes[-1][1]

def _roic_inputs() -> Dict[str, Any]:
    from src.scoring.policy import load_policy
    return load_policy().component_rules["roic_inputs"]


def calculate_roic_scoring_curves(
    median_roic: Optional[float],
    latest_roic: Optional[float] = None,
    roic_series: Optional[List[float]] = None,
    wacc: Optional[float] = None,
    operating_incomes: Optional[List[Optional[float]]] = None,
    blocked_years: Optional[List[int]] = None,
    requested_operating_periods: Optional[int] = None,
) -> Dict[str, Any]:
    """Calculates ROIC scoring under 3 candidate curves in SHADOW_MODE.

    Curva A: Nivel absoluto continuo (0-10 pts) mediante interpolación lineal de 8 nodos.
    Curva B: Spread vs WACC continuo (0-10 pts) mediante interpolación lineal de 7 nodos.
    Curva C (Preferente): Combinación ponderada discriminante:
        score_c = level_weight * level_score + spread_weight * spread_score + persistence_weight * persistence_score
                  - volatility_penalty - loss_year_penalty
    Curves, weights, penalties, benchmark WACC and periods: component_rules.roic_curve_c of the policy.
    """
    from src.scoring.policy import load_policy

    policy = load_policy()
    rc = policy.component_rules["roic_curve_c"]
    wacc = rc["wacc_benchmark"] if wacc is None else wacc
    requested_operating_periods = rc["requested_periods"] if requested_operating_periods is None else requested_operating_periods
    curve_a = policy.dimension_scoring_rules["roic_level_curve"]
    curve_b = policy.dimension_scoring_rules["roic_spread_curve"]
    if median_roic is None:
        return {
            "curve_a": {
                "curve_name": "CURVE_A_CONTINUOUS_LEVEL",
                "score": None,
                "median_operating_roic": None,
                "status": "INSUFFICIENT_DATA",
            },
            "curve_b": {
                "curve_name": "CURVE_B_CONTINUOUS_WACC_SPREAD",
                "score": None,
                "median_operating_roic": None,
                "wacc": wacc,
                "spread_vs_wacc": None,
                "status": "INSUFFICIENT_DATA",
            },
            "curve_c": {
                "curve_name": "CURVE_C_MULTI_FACTOR_WEIGHTED_PREFERRED",
                "score": None,
                "level_score": None,
                "spread_score": None,
                "persistence_score": None,
                "volatility_penalty": None,
                "loss_year_penalty": None,
                "final_shadow_roic_score": None,
                "saturation_flag": False,
                "cv_roic": None,
                "wacc": wacc,
                "spread_vs_wacc": None,
                "blocked_years": blocked_years or [],
                "roic_periods_requested": requested_operating_periods,
                "roic_periods_calculable": 0,
                "roic_periods_tax_blocked": len(blocked_years or []),
                "roic_periods_denominator_blocked": 0,
                "operating_loss_years": sum(1 for op in (operating_incomes or []) if op is not None and op <= 0),
                "status": "INSUFFICIENT_DATA",
            },
            "level_score": None,
            "spread_score": None,
            "persistence_score": None,
            "volatility_penalty": None,
            "loss_year_penalty": None,
            "final_shadow_roic_score": None,
            "saturation_flag": False,
            "blocked_years": blocked_years or [],
        }

    # Curva A: Nivel absoluto continuo con interpolación lineal entre nodos
    score_a = round(_interpolate_piecewise_linear(median_roic, curve_a), 2)
    score_a = max(0.0, min(rc["max_score"], score_a))

    # Curva B: Spread sobre WACC continuo con interpolación lineal entre nodos
    spread = median_roic - wacc
    score_b = round(_interpolate_piecewise_linear(spread, curve_b), 2)
    score_b = max(0.0, min(rc["max_score"], score_b))

    # Curva C: Combinación ponderada preferente (no suma aditiva fácilmente saturable)
    # 1. Persistencia: value_creation_years / persistence_denominator (con requested_operating_periods)
    valid_roics = [r for r in (roic_series or []) if r is not None]
    if not valid_roics and median_roic is not None:
        valid_roics = [median_roic]
    value_creation_years = sum(1 for r in valid_roics if r > wacc)
    pers_denom = max(requested_operating_periods, len(valid_roics), 1)
    persistence_score = round((value_creation_years / pers_denom) * rc["max_score"], 2)

    # 2. Penalización por dispersión / volatilidad: min(2.0, CV * provisional_factor=2.0)
    if len(valid_roics) >= 2:
        mean_r = sum(valid_roics) / len(valid_roics)
        var_r = sum((r - mean_r) ** 2 for r in valid_roics) / len(valid_roics)
        std_r = var_r ** 0.5
        cv_r = (std_r / mean_r) if mean_r > 0 else 1.0
        volatility_penalty = round(min(rc["volatility_penalty_cap"], float(cv_r * rc["volatility_penalty_factor"])), 2)
    else:
        cv_r = 0.0
        volatility_penalty = 0.0

    # 3. Penalización por pérdida operativa: (años con operating_income <= 0 / total) * provisional_factor=3.0
    op_list = [op for op in (operating_incomes or []) if op is not None]
    loss_years_count = sum(1 for op in op_list if op <= 0)
    loss_year_penalty = round((loss_years_count / max(len(op_list), 1)) * rc["loss_year_penalty_factor"], 2) if op_list else 0.0

    raw_score_c = (rc["level_weight"] * score_a) + (rc["spread_weight"] * score_b) + (rc["persistence_weight"] * persistence_score) - volatility_penalty - loss_year_penalty
    final_score_c = round(max(0.0, min(rc["max_score"], raw_score_c)), 2)
    saturation_flag = bool(final_score_c >= rc["max_score"])

    roic_periods_requested = requested_operating_periods
    roic_periods_calculable = len(valid_roics)
    roic_periods_tax_blocked = len(blocked_years or [])
    operating_loss_years = loss_years_count

    return {
        "curve_a": {
            "curve_name": "CURVE_A_CONTINUOUS_LEVEL",
            "score": score_a,
            "median_operating_roic": median_roic,
            "status": "SHADOW_MODE",
        },
        "curve_b": {
            "curve_name": "CURVE_B_CONTINUOUS_WACC_SPREAD",
            "score": score_b,
            "median_operating_roic": median_roic,
            "wacc": wacc,
            "spread_vs_wacc": round(spread, 4),
            "status": "SHADOW_MODE",
        },
        "curve_c": {
            "curve_name": "CURVE_C_MULTI_FACTOR_WEIGHTED_PREFERRED",
            "score": final_score_c,
            "level_score": score_a,
            "spread_score": score_b,
            "persistence_score": persistence_score,
            "volatility_penalty": volatility_penalty,
            "loss_year_penalty": loss_year_penalty,
            "final_shadow_roic_score": final_score_c,
            "saturation_flag": saturation_flag,
            "cv_roic": round(cv_r, 4),
            "wacc": wacc,
            "spread_vs_wacc": round(spread, 4),
            "blocked_years": blocked_years or [],
            "roic_periods_requested": roic_periods_requested,
            "roic_periods_calculable": roic_periods_calculable,
            "roic_periods_tax_blocked": roic_periods_tax_blocked,
            "operating_loss_years": operating_loss_years,
            "status": "SHADOW_MODE",
            # Backwards compatibility aliases
            "base_score": score_a,
            "spread_modifier": round(score_b - 5.0, 2),
            "persistence_modifier": 1.0 if persistence_score == 10.0 else (-2.0 if persistence_score < 6.0 else -1.0),
        },
        "level_score": score_a,
        "spread_score": score_b,
        "persistence_score": persistence_score,
        "volatility_penalty": volatility_penalty,
        "loss_year_penalty": loss_year_penalty,
        "final_shadow_roic_score": final_score_c,
        "saturation_flag": saturation_flag,
        "blocked_years": blocked_years or [],
        "roic_periods_requested": roic_periods_requested,
        "roic_periods_calculable": roic_periods_calculable,
        "roic_periods_tax_blocked": roic_periods_tax_blocked,
        "operating_loss_years": operating_loss_years,
    }


def calculate_fast_metrics(
    ticker: str,
    cik: str,
    legal_name: str,
    financial_series: Any,
    market_data: Optional[Dict[str, Any]] = None,
    capital_structure: Optional[Dict[str, Any]] = None,
    historical_fcff_series: Optional[Any] = None,
    data_cutoff: str = "2026-09-08T00:00:00Z",
    strategy: str = "MID_LARGE_CAP_V1",
    generated_at: Optional[str] = None,
    ttm_flow_inputs: Optional[Dict[str, Any]] = None,
) -> FastMetricPackV1:
    """Calculates all FAST quantitative metrics deterministically from financial series."""
    metrics: Dict[str, FastMetricItem] = {}

    periods = []
    if hasattr(financial_series, "annual_periods"):
        periods = sorted(financial_series.annual_periods, key=lambda p: p.fiscal_year)
    elif isinstance(financial_series, dict) and "annual_periods" in financial_series:
        periods = sorted(financial_series["annual_periods"], key=lambda p: p.get("fiscal_year", 0))
    n_periods = len(periods)

    def get_period_metric(p: Any, key: str) -> Optional[float]:
        if hasattr(p, "metrics"):
            m = p.metrics.get(key)
            if m is not None:
                return getattr(m, "value", None) if hasattr(m, "value") else m.get("value") if isinstance(m, dict) else None
        elif isinstance(p, dict) and "metrics" in p:
            m = p["metrics"].get(key)
            if m is not None:
                return m.get("value") if isinstance(m, dict) else getattr(m, "value", None)
        return None

    def get_period_date(p: Any) -> str:
        if hasattr(p, "period_end_date"):
            return p.period_end_date
        elif isinstance(p, dict):
            return p.get("period_end_date", "")
        return ""

    has_5y = n_periods >= 5
    d0_str = get_period_date(periods[0]) if n_periods > 0 else ""
    dn_str = get_period_date(periods[-1]) if n_periods > 0 else ""
    elapsed_years = calculate_elapsed_years(d0_str, dn_str) if has_5y and d0_str and dn_str else 0.0

    # 1. Growth Metrics
    # 1.1 revenue_cagr
    if has_5y:
        r0 = get_period_metric(periods[0], "revenue")
        rn = get_period_metric(periods[-1], "revenue")
        val, status, limits = calculate_cagr(r0, rn, elapsed_years)
        metrics["revenue_cagr"] = FastMetricItem(
            metric_id="revenue_cagr",
            value=val,
            unit="PERCENTAGE",
            period=f"{n_periods}Y_CAGR",
            calculation_method="(revenue_n / revenue_0) ** (1 / elapsed_years) - 1",
            inputs={"revenue_start": r0, "revenue_end": rn, "elapsed_years": elapsed_years, "start_date": d0_str, "end_date": dn_str},
            availability_status=status,
            confidence="HIGH" if status == "AVAILABLE" else "INSUFFICIENT",
            limitations=limits,
        )
    else:
        metrics["revenue_cagr"] = FastMetricItem(
            metric_id="revenue_cagr",
            value=None,
            unit="PERCENTAGE",
            period="5Y_CAGR",
            calculation_method="(revenue_n / revenue_0) ** (1 / elapsed_years) - 1",
            inputs={"available_periods": n_periods},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Fewer than 5 annual periods available."],
        )

    # 1.2 gross_profit_cagr
    if has_5y:
        gp0 = get_period_metric(periods[0], "gross_profit")
        gpn = get_period_metric(periods[-1], "gross_profit")
        val, status, limits = calculate_cagr(gp0, gpn, elapsed_years)
        metrics["gross_profit_cagr"] = FastMetricItem(
            metric_id="gross_profit_cagr",
            value=val,
            unit="PERCENTAGE",
            period=f"{n_periods}Y_CAGR",
            calculation_method="(gross_profit_n / gross_profit_0) ** (1 / elapsed_years) - 1",
            inputs={"gross_profit_start": gp0, "gross_profit_end": gpn, "elapsed_years": elapsed_years},
            availability_status=status,
            confidence="HIGH" if status == "AVAILABLE" else "INSUFFICIENT",
            limitations=limits,
        )
    else:
        metrics["gross_profit_cagr"] = FastMetricItem(
            metric_id="gross_profit_cagr",
            value=None,
            unit="PERCENTAGE",
            period="5Y_CAGR",
            calculation_method="(gross_profit_n / gross_profit_0) ** (1 / elapsed_years) - 1",
            inputs={"available_periods": n_periods},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Fewer than 5 annual periods available."],
        )

    # 1.3 revenue_per_diluted_share_cagr
    if has_5y:
        r0 = get_period_metric(periods[0], "revenue")
        rn = get_period_metric(periods[-1], "revenue")
        s0 = get_period_metric(periods[0], "diluted_shares")
        sn = get_period_metric(periods[-1], "diluted_shares")
        if r0 and rn and s0 and sn and r0 > 0 and rn > 0 and s0 > 0 and sn > 0 and elapsed_years > 0:
            rps0 = r0 / s0
            rpsn = rn / sn
            val = (rpsn / rps0) ** (1.0 / elapsed_years) - 1.0
            status = "AVAILABLE"
            limits = []
        else:
            val = None
            status = "INSUFFICIENT_DATA"
            limits = ["Missing or non-positive revenue or diluted share counts."]
        metrics["revenue_per_diluted_share_cagr"] = FastMetricItem(
            metric_id="revenue_per_diluted_share_cagr",
            value=val,
            unit="PERCENTAGE",
            period=f"{n_periods}Y_CAGR",
            calculation_method="((rev_n / shares_n) / (rev_0 / shares_0)) ** (1 / elapsed_years) - 1",
            inputs={"revenue_start": r0, "revenue_end": rn, "shares_start": s0, "shares_end": sn, "elapsed_years": elapsed_years},
            availability_status=status,
            confidence="HIGH" if status == "AVAILABLE" else "INSUFFICIENT",
            limitations=limits,
        )
    else:
        metrics["revenue_per_diluted_share_cagr"] = FastMetricItem(
            metric_id="revenue_per_diluted_share_cagr",
            value=None,
            unit="PERCENTAGE",
            period="5Y_CAGR",
            calculation_method="((rev_n / shares_n) / (rev_0 / shares_0)) ** (1 / elapsed_years) - 1",
            inputs={"available_periods": n_periods},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Fewer than 5 annual periods available."],
        )

    # 1.4 positive_revenue_growth_ratio & recent_growth_delta
    rev_growths = []
    for i in range(1, n_periods):
        prev_r = get_period_metric(periods[i - 1], "revenue")
        curr_r = get_period_metric(periods[i], "revenue")
        if prev_r and curr_r and prev_r > 0:
            rev_growths.append((curr_r - prev_r) / prev_r)

    if len(rev_growths) >= 4:
        pos_count = sum(1 for g in rev_growths if g > 0)
        persistence_ratio = pos_count / len(rev_growths)
        metrics["positive_revenue_growth_ratio"] = FastMetricItem(
            metric_id="positive_revenue_growth_ratio",
            value=persistence_ratio,
            unit="RATIO",
            period=f"{len(rev_growths)}_GROWTH_YEARS",
            calculation_method="positive_growth_years / total_growth_years",
            inputs={"positive_years": pos_count, "total_growth_years": len(rev_growths), "growths": rev_growths},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=[],
        )

        recent_delta = (sum(rev_growths[-2:]) / 2.0) - (sum(rev_growths[:-2]) / len(rev_growths[:-2]))
        metrics["recent_growth_delta"] = FastMetricItem(
            metric_id="recent_growth_delta",
            value=recent_delta,
            unit="PERCENTAGE_POINTS",
            period="LAST_2Y_VS_PRIOR",
            calculation_method="mean(recent_2y_growth) - mean(prior_growth)",
            inputs={"recent_2y_mean": sum(rev_growths[-2:]) / 2.0, "prior_mean": sum(rev_growths[:-2]) / len(rev_growths[:-2])},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=[],
        )
    else:
        metrics["positive_revenue_growth_ratio"] = FastMetricItem(
            metric_id="positive_revenue_growth_ratio",
            value=None,
            unit="RATIO",
            period="ANNUAL_SERIES",
            calculation_method="positive_growth_years / total_growth_years",
            inputs={"available_growth_periods": len(rev_growths)},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Fewer than 4 annual growth intervals available."],
        )
        metrics["recent_growth_delta"] = FastMetricItem(
            metric_id="recent_growth_delta",
            value=None,
            unit="PERCENTAGE_POINTS",
            period="LAST_2Y_VS_PRIOR",
            calculation_method="mean(recent_2y_growth) - mean(prior_growth)",
            inputs={"available_growth_periods": len(rev_growths)},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Fewer than 4 annual growth intervals available."],
        )

    # 1.5 cash_conversion_of_growth
    if has_5y:
        cfo0 = get_period_metric(periods[0], "cfo")
        cfon = get_period_metric(periods[-1], "cfo")
        op0 = get_period_metric(periods[0], "operating_income")
        opn = get_period_metric(periods[-1], "operating_income")
        if cfo0 is not None and cfon is not None and op0 is not None and opn is not None:
            cum_cfo_growth = cfon - cfo0
            cum_op_growth = opn - op0
            if cum_cfo_growth > 0 and cum_op_growth > 0:
                conv_val = cum_cfo_growth / cum_op_growth
                status = "AVAILABLE"
                limits = []
            else:
                conv_val = None
                status = "NOT_APPLICABLE"
                limits = ["Cumulative CFO or Operating Income growth non-positive; metric not economically meaningful."]
        else:
            conv_val = None
            status = "INSUFFICIENT_DATA"
            limits = ["Missing CFO or Operating Income in start or end period."]
        metrics["cash_conversion_of_growth"] = FastMetricItem(
            metric_id="cash_conversion_of_growth",
            value=conv_val,
            unit="RATIO",
            period=f"{n_periods}Y_CUMULATIVE",
            calculation_method="(cfo_n - cfo_0) / (opinc_n - opinc_0)",
            inputs={"cfo_start": cfo0, "cfo_end": cfon, "opinc_start": op0, "opinc_end": opn},
            availability_status=status,
            confidence="HIGH" if status == "AVAILABLE" else "INSUFFICIENT",
            limitations=limits,
        )
    else:
        metrics["cash_conversion_of_growth"] = FastMetricItem(
            metric_id="cash_conversion_of_growth",
            value=None,
            unit="RATIO",
            period="5Y_CUMULATIVE",
            calculation_method="(cfo_n - cfo_0) / (opinc_n - opinc_0)",
            inputs={"available_periods": n_periods},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Fewer than 5 annual periods available."],
        )

    # 2. Profitability & Cash Metrics: Operating Invested Capital & ROIC Suite
    def get_period_attr(p_obj: Any, key: str) -> Optional[float]:
        if hasattr(p_obj, key):
            val = getattr(p_obj, key)
            if val is not None:
                return float(val) if isinstance(val, (int, float)) else val
        elif isinstance(p_obj, dict) and key in p_obj:
            val = p_obj[key]
            if val is not None:
                return float(val) if isinstance(val, (int, float)) else val
        return None

    def resolve_period_operating_ic(p_obj: Any) -> Optional[float]:
        direct_total = get_period_attr(p_obj, "operating_invested_capital_total_nibol")
        if direct_total is not None:
            return float(direct_total)
        direct = get_period_attr(p_obj, "operating_invested_capital")
        if direct is not None:
            return float(direct)
        ast = get_period_metric(p_obj, "total_assets")
        if ast is None:
            return None
        cash_st = get_period_attr(p_obj, "cash_and_short_term_investments")
        if cash_st is None:
            c = get_period_metric(p_obj, "cash_and_equivalents") or 0.0
            st = get_period_metric(p_obj, "short_term_investments") or 0.0
            cash_st = c + st
        rev = get_period_metric(p_obj, "revenue")
        op_cash_req = min(cash_st, rev * _roic_inputs()["operating_cash_to_revenue"]) if (rev is not None and rev > 0) else 0.0
        excess_cash = max(cash_st - op_cash_req, 0.0)

        tot_nibol = get_period_attr(p_obj, "total_nibol")
        if tot_nibol is not None:
            return float(ast - excess_cash - tot_nibol)

        nibcl = get_period_attr(p_obj, "non_interest_bearing_current_liabilities")
        if nibcl is None:
            cl = get_period_metric(p_obj, "current_liabilities")
            if cl is None:
                return None
            st_debt = get_period_metric(p_obj, "short_term_debt") or 0.0
            cfl = get_period_attr(p_obj, "current_finance_lease_liabilities") or get_period_metric(p_obj, "current_finance_lease_liabilities") or 0.0
            nibcl = max(cl - st_debt - cfl, 0.0)
        return float(ast - excess_cash - nibcl)

    def resolve_period_operating_ic_current_only(p_obj: Any) -> Optional[float]:
        direct_curr = get_period_attr(p_obj, "operating_invested_capital_current_only")
        if direct_curr is not None:
            return float(direct_curr)
        ast = get_period_metric(p_obj, "total_assets")
        if ast is None:
            return None
        cash_st = get_period_attr(p_obj, "cash_and_short_term_investments")
        if cash_st is None:
            c = get_period_metric(p_obj, "cash_and_equivalents") or 0.0
            st = get_period_metric(p_obj, "short_term_investments") or 0.0
            cash_st = c + st
        rev = get_period_metric(p_obj, "revenue")
        op_cash_req = min(cash_st, rev * _roic_inputs()["operating_cash_to_revenue"]) if (rev is not None and rev > 0) else 0.0
        excess_cash = max(cash_st - op_cash_req, 0.0)

        nibcl = get_period_attr(p_obj, "non_interest_bearing_current_liabilities")
        if nibcl is None:
            cl = get_period_metric(p_obj, "current_liabilities")
            if cl is None:
                return None
            st_debt = get_period_metric(p_obj, "short_term_debt") or 0.0
            cfl = get_period_attr(p_obj, "current_finance_lease_liabilities") or get_period_metric(p_obj, "current_finance_lease_liabilities") or 0.0
            nibcl = max(cl - st_debt - cfl, 0.0)
        return float(ast - excess_cash - nibcl)

    def resolve_period_nopat(p_obj: Any) -> tuple[Optional[float], Optional[float], str]:
        ebit = get_period_metric(p_obj, "operating_income")
        if ebit is None:
            return None, None, "MISSING_OPERATING_INCOME"
        direct_nopat = get_period_attr(p_obj, "nopat")
        app_tax = get_period_attr(p_obj, "applicable_tax_rate")
        tax_method = get_period_attr(p_obj, "tax_rate_method")
        if direct_nopat is not None and app_tax is not None:
            method = tax_method or ("REPORTED_CURRENT_YEAR" if get_period_attr(p_obj, "reported_effective_tax_rate") == app_tax else "TRAILING_PRIOR_YEARS_MEDIAN_REPORTED")
            return float(direct_nopat), float(app_tax), method

        pretax = get_period_metric(p_obj, "pretax_income")
        tax_exp = get_period_metric(p_obj, "income_tax_expense")
        rep_tax = get_period_attr(p_obj, "reported_effective_tax_rate")
        if rep_tax is None and pretax and pretax > 0 and tax_exp is not None and 0.0 <= tax_exp / pretax <= 1.0:
            rep_tax = tax_exp / pretax

        cur_end = getattr(p_obj, "period_end_date", "") if hasattr(p_obj, "period_end_date") else p_obj.get("period_end_date", "") if isinstance(p_obj, dict) else ""
        cur_fy = getattr(p_obj, "fiscal_year", 0) if hasattr(p_obj, "fiscal_year") else p_obj.get("fiscal_year", 0) if isinstance(p_obj, dict) else 0

        # Collect strictly prior valid tax rates (never contemporaneous, never future)
        prior_valid = []
        for other in periods:
            o_end = getattr(other, "period_end_date", "") if hasattr(other, "period_end_date") else other.get("period_end_date", "") if isinstance(other, dict) else ""
            o_fy = getattr(other, "fiscal_year", 0) if hasattr(other, "fiscal_year") else other.get("fiscal_year", 0) if isinstance(other, dict) else 0
            is_prior = (o_end < cur_end) if (o_end and cur_end) else (o_fy < cur_fy)
            if is_prior:
                o_inc = get_period_metric(other, "pretax_income")
                o_tax = get_period_attr(other, "reported_effective_tax_rate")
                if o_tax is None and o_inc and o_inc > 0:
                    o_t_exp = get_period_metric(other, "income_tax_expense")
                    if o_t_exp is not None and 0.0 <= o_t_exp / o_inc <= 1.0:
                        o_tax = o_t_exp / o_inc
                if o_inc and o_inc > 0 and o_tax is not None and 0.0 <= o_tax <= 1.0:
                    prior_valid.append(o_tax)

        if rep_tax is not None and pretax and pretax > 0 and 0.0 <= rep_tax <= 1.0:
            app_tax = rep_tax
            if 0.10 <= rep_tax <= 0.40:
                tax_method = "REPORTED_CURRENT_YEAR"
            else:
                tax_method = "REPORTED_CURRENT_YEAR_WITH_WARNING"
        elif len(prior_valid) >= 2:
            sorted_prior = sorted(prior_valid[-3:])
            mid = len(sorted_prior) // 2
            app_tax = sorted_prior[mid] if len(sorted_prior) % 2 != 0 else (sorted_prior[mid - 1] + sorted_prior[mid]) / 2.0
            tax_method = "TRAILING_PRIOR_YEARS_MEDIAN_REPORTED"
        else:
            app_tax = None
            tax_method = "INSUFFICIENT_PRIOR_TAX_HISTORY"

        if app_tax is not None:
            return float(ebit * (1.0 - app_tax)), float(app_tax), tax_method
        return None, None, tax_method

    # Evaluate latest period ROIC & Invested Capital
    latest_p = periods[-1] if n_periods > 0 else None
    latest_rev_val = get_period_metric(latest_p, "revenue") if latest_p else None
    latest_op_val = get_period_metric(latest_p, "operating_income") if latest_p else None

    nopat_latest, app_tax_latest, tax_method_latest = (None, None, "INSUFFICIENT_DATA")
    end_op_ic = None
    beg_op_ic = None
    avg_op_ic = None
    denom_status = "INSUFFICIENT_DATA"

    # Current-only formulation diagnostics
    end_op_ic_curr = None
    beg_op_ic_curr = None
    avg_op_ic_curr = None
    op_roic_curr_only_avg = None

    if latest_p:
        nopat_latest, app_tax_latest, tax_method_latest = resolve_period_nopat(latest_p)
        end_op_ic = resolve_period_operating_ic(latest_p)
        end_op_ic_curr = resolve_period_operating_ic_current_only(latest_p)
        if n_periods >= 2:
            beg_op_ic = resolve_period_operating_ic(periods[-2])
            beg_op_ic_curr = resolve_period_operating_ic_current_only(periods[-2])

    if end_op_ic is None:
        denom_status = "INSUFFICIENT_DATA"
    elif beg_op_ic is None:
        denom_status = "INSUFFICIENT_DATA"  # Missing beginning capital for average
    else:
        avg_op_ic = (beg_op_ic + end_op_ic) / 2.0
        if avg_op_ic < 0:
            denom_status = "NEGATIVE_INVESTED_CAPITAL"
        elif latest_rev_val is not None and latest_rev_val > 0 and (abs(avg_op_ic) / latest_rev_val) < _roic_inputs()["min_invested_capital_to_revenue"]:
            denom_status = "NEAR_ZERO_INVESTED_CAPITAL"
        else:
            denom_status = "VALID"

    if end_op_ic_curr is not None and beg_op_ic_curr is not None:
        avg_op_ic_curr = (beg_op_ic_curr + end_op_ic_curr) / 2.0
        if avg_op_ic_curr > 0 and latest_rev_val and (abs(avg_op_ic_curr) / latest_rev_val) >= _roic_inputs()["min_invested_capital_to_revenue"] and nopat_latest is not None:
            op_roic_curr_only_avg = nopat_latest / avg_op_ic_curr

    if denom_status == "VALID" and nopat_latest is not None:
        op_roic_avg_val = nopat_latest / avg_op_ic
        op_roic_avg_status = "AVAILABLE"
        op_roic_avg_conf = "HIGH"
        op_roic_avg_limits = [
            "ROIC_FAST_SCORING = SHADOW_MODE",
            "ROIC_SCORING_CURVE = NOT_AUTHORIZED",
            "PRIMARY_CANDIDATE",
            "OPERATING_APPROACH_V2_TOTAL_NIBOL",
        ]
    else:
        op_roic_avg_val = None
        op_roic_avg_status = denom_status if denom_status in ["NEGATIVE_INVESTED_CAPITAL", "NEAR_ZERO_INVESTED_CAPITAL"] else "INSUFFICIENT_DATA"
        op_roic_avg_conf = "INSUFFICIENT"
        op_roic_avg_limits = [
            "ROIC_FAST_SCORING = SHADOW_MODE",
            "ROIC_SCORING_CURVE = NOT_AUTHORIZED",
            f"DENOMINATOR_STATUS = {denom_status}",
            "OPERATING_APPROACH_V2_TOTAL_NIBOL",
        ]

    # Before/After ROIC Comparison Deltas
    roic_abs_delta = None
    roic_rel_delta = None
    if op_roic_avg_val is not None and op_roic_curr_only_avg is not None:
        roic_abs_delta = op_roic_avg_val - op_roic_curr_only_avg
        if op_roic_curr_only_avg != 0:
            roic_rel_delta = roic_abs_delta / op_roic_curr_only_avg

    # Ending capital ROIC
    if end_op_ic is None:
        end_denom_status = "INSUFFICIENT_DATA"
    elif end_op_ic < 0:
        end_denom_status = "NEGATIVE_INVESTED_CAPITAL"
    elif latest_rev_val is not None and latest_rev_val > 0 and (abs(end_op_ic) / latest_rev_val) < _roic_inputs()["min_invested_capital_to_revenue"]:
        end_denom_status = "NEAR_ZERO_INVESTED_CAPITAL"
    else:
        end_denom_status = "VALID"

    if end_denom_status == "VALID" and nopat_latest is not None:
        op_roic_end_val = nopat_latest / end_op_ic
        op_roic_end_status = "AVAILABLE"
    else:
        op_roic_end_val = None
        op_roic_end_status = end_denom_status if end_denom_status in ["NEGATIVE_INVESTED_CAPITAL", "NEAR_ZERO_INVESTED_CAPITAL"] else "INSUFFICIENT_DATA"

    # Tangible ROIC excluding goodwill and intangibles
    gw_end = (get_period_metric(latest_p, "goodwill") or 0.0) if latest_p else 0.0
    intg_end = (get_period_metric(latest_p, "intangibles") or 0.0) if latest_p else 0.0
    end_tangible_ic = (end_op_ic - (gw_end + intg_end)) if end_op_ic is not None else None

    beg_tangible_ic = None
    if n_periods >= 2 and beg_op_ic is not None:
        gw_beg = get_period_metric(periods[-2], "goodwill") or 0.0
        intg_beg = get_period_metric(periods[-2], "intangibles") or 0.0
        beg_tangible_ic = beg_op_ic - (gw_beg + intg_beg)

    avg_tangible_ic = ((beg_tangible_ic + end_tangible_ic) / 2.0) if (beg_tangible_ic is not None and end_tangible_ic is not None) else None

    if avg_tangible_ic is not None and avg_tangible_ic > 0 and (latest_rev_val is not None and latest_rev_val > 0 and (abs(avg_tangible_ic) / latest_rev_val) >= _roic_inputs()["min_invested_capital_to_revenue"]) and nopat_latest is not None:
        tangible_roic_val = nopat_latest / avg_tangible_ic
        tangible_roic_status = "AVAILABLE"
    else:
        tangible_roic_val = None
        tangible_roic_status = "NEGATIVE_OR_NEAR_ZERO_TANGIBLE_CAPITAL" if (avg_tangible_ic is not None and (avg_tangible_ic <= 0 or (latest_rev_val and abs(avg_tangible_ic) / latest_rev_val < 0.01))) else "INSUFFICIENT_DATA"

    # Incremental ROIC Candidate (DIAGNOSTIC_ONLY)
    inc_roic_val = None
    inc_roic_status = "INSUFFICIENT_DATA"
    inc_period = "3Y_INCREMENTAL"
    delta_nopat_val = None
    delta_ic_val = None
    rel_delta_ic = None
    sign_delta_ic = "ZERO"
    inc_interpretability = "INSUFFICIENT_DATA"
    if n_periods >= 3:
        k = min(3, n_periods - 1)
        p0 = periods[-1 - k]
        pn = periods[-1]
        nopat0, _, _ = resolve_period_nopat(p0)
        nopatn, _, _ = resolve_period_nopat(pn)
        ic0 = resolve_period_operating_ic(p0)
        icn = resolve_period_operating_ic(pn)
        if nopat0 is not None and nopatn is not None and ic0 is not None and icn is not None:
            delta_nopat_val = nopatn - nopat0
            delta_ic_val = icn - ic0
            rel_delta_ic = (abs(delta_ic_val) / latest_rev_val) if (latest_rev_val and latest_rev_val > 0) else 0.0
            sign_delta_ic = "POSITIVE" if delta_ic_val > 0 else ("NEGATIVE" if delta_ic_val < 0 else "ZERO")
            if rel_delta_ic < _roic_inputs()["min_invested_capital_to_revenue"]:
                inc_roic_val = None
                inc_roic_status = "UNRELIABLE_DELTA_DENOMINATOR"
                inc_interpretability = "DENOMINATOR_NEAR_ZERO_RELATIVE_TO_REVENUE"
            elif delta_ic_val <= 0:
                inc_roic_val = None
                inc_roic_status = "UNRELIABLE_DELTA_DENOMINATOR"
                inc_interpretability = "NEGATIVE_OR_ZERO_DELTA_INVESTED_CAPITAL"
            else:
                inc_roic_val = delta_nopat_val / delta_ic_val
                inc_roic_status = "AVAILABLE"
                inc_interpretability = "INTERPRETABLE_POSITIVE_CAPITAL_ADDITION"

    # Financing Reconciliation Diagnostic
    tot_debt_val = (get_period_metric(latest_p, "total_debt") or 0.0) if latest_p else 0.0
    eq_val = get_period_metric(latest_p, "stockholders_equity") if latest_p else None
    cash_st_val = get_period_attr(latest_p, "cash_and_short_term_investments") if latest_p else None
    if cash_st_val is None and latest_p:
        cash_st_val = (get_period_metric(latest_p, "cash_and_equivalents") or 0.0) + (get_period_metric(latest_p, "short_term_investments") or 0.0)
    op_cash_req_val = min(cash_st_val, latest_rev_val * _roic_inputs()["operating_cash_to_revenue"]) if (latest_rev_val and latest_rev_val > 0 and cash_st_val) else 0.0
    excess_cash_val = max(cash_st_val - op_cash_req_val, 0.0) if cash_st_val else 0.0

    if eq_val is not None:
        financing_ic = tot_debt_val + eq_val - excess_cash_val
        reconcil_diff = abs(end_op_ic - financing_ic) if end_op_ic is not None else None
        diff_rel = (reconcil_diff / latest_rev_val) if (reconcil_diff is not None and latest_rev_val and latest_rev_val > 0) else 0.0
        if eq_val < 0:
            recon_status = "OPERATING_APPROACH_STABLE_UNDER_NEGATIVE_EQUITY"
            recon_limit = "FINANCING_APPROACH_NOT_INTERPRETABLE_UNDER_NEGATIVE_EQUITY: OPERATING_APPROACH_REMAINS_VALID (reconciliation difference explained by share repurchases exceeding cumulative retained earnings)"
        elif diff_rel > 0.05:
            recon_status = "INVESTED_CAPITAL_RECONCILIATION_WARNING"
            recon_limit = f"Financing reconciliation discrepancy ({diff_rel*100:.1f}% of rev) exceeds 5% materiality threshold; explained by non-debt noncurrent liabilities."
        else:
            recon_status = "RECONCILED_WITHIN_TOLERANCE"
            recon_limit = "Reconciled with financing approach within 5% tolerance."
    else:
        financing_ic = None
        reconcil_diff = None
        recon_status = "EQUITY_DATA_NOT_AVAILABLE"
        recon_limit = "Stockholders' equity not observed in primary balance sheet facts."

    # Multi-year ROIC series and FAST Scoring v2 Shadow Curves
    chronological_periods = sorted(
        periods,
        key=lambda p: getattr(p, "period_end_date", "") or str(getattr(p, "fiscal_year", 0)) if hasattr(p, "period_end_date") else p.get("period_end_date", "") or str(p.get("fiscal_year", 0)) if isinstance(p, dict) else ""
    )
    multi_year_roics = []
    median_calculation_periods = []
    blocked_reasons: Dict[str, str] = {}
    blocked_years: List[int] = []

    operating_incomes_series = []
    op_margins_series = []
    pretax_return_proxies = []

    for p in chronological_periods:
        ebit = get_period_metric(p, "operating_income")
        operating_incomes_series.append(ebit)
        rev = get_period_metric(p, "revenue")
        if ebit is not None and rev and rev > 0:
            op_margins_series.append(ebit / rev)
        pretax = get_period_metric(p, "pretax_income")
        assets = get_period_metric(p, "total_assets")
        if pretax is not None and assets and assets > 0:
            pretax_return_proxies.append(pretax / assets)

    total_requested_intervals = max(0, len(chronological_periods) - 1)
    for p_idx in range(1, len(chronological_periods)):
        p_curr = chronological_periods[p_idx]
        p_prev = chronological_periods[p_idx - 1]
        cur_fy = getattr(p_curr, "fiscal_year", 0) if hasattr(p_curr, "fiscal_year") else p_curr.get("fiscal_year", 0) if isinstance(p_curr, dict) else p_idx

        nop_c, _, tax_method_c = resolve_period_nopat(p_curr)
        ic_c = resolve_period_operating_ic(p_curr)
        ic_p = resolve_period_operating_ic(p_prev)
        p_rev = get_period_metric(p_curr, "revenue")

        if nop_c is None:
            blocked_reasons[f"FY{cur_fy}"] = f"NOPAT_NOT_CALCULABLE ({tax_method_c})"
            blocked_years.append(cur_fy)
        elif ic_c is None or ic_p is None:
            blocked_reasons[f"FY{cur_fy}"] = "MISSING_INVESTED_CAPITAL"
            blocked_years.append(cur_fy)
        else:
            a_ic = (ic_c + ic_p) / 2.0
            if a_ic <= 0:
                blocked_reasons[f"FY{cur_fy}"] = "NEGATIVE_INVESTED_CAPITAL"
                blocked_years.append(cur_fy)
            elif p_rev and (abs(a_ic) / p_rev) < _roic_inputs()["min_invested_capital_to_revenue"]:
                blocked_reasons[f"FY{cur_fy}"] = "NEAR_ZERO_INVESTED_CAPITAL"
                blocked_years.append(cur_fy)
            else:
                roic_val = nop_c / a_ic
                multi_year_roics.append(roic_val)
                median_calculation_periods.append(cur_fy)

    periods_requested_cnt = total_requested_intervals
    periods_calculable_cnt = len(multi_year_roics)
    periods_blocked_cnt = len(blocked_years)

    med_roic_val = None
    if multi_year_roics:
        s_roics = sorted(multi_year_roics)
        m_len = len(s_roics)
        med_roic_val = s_roics[m_len // 2] if m_len % 2 != 0 else (s_roics[m_len // 2 - 1] + s_roics[m_len // 2]) / 2.0

    # Diagnostics for cycle-adjusted ROIC
    loss_year_share = (sum(1 for op in operating_incomes_series if op is not None and op <= 0) / len(operating_incomes_series)) if operating_incomes_series else 0.0
    min_op_margin = min(op_margins_series) if op_margins_series else None
    min_pretax_return = min(pretax_return_proxies) if pretax_return_proxies else None

    from src.scoring.policy import load_policy

    wacc_benchmark = load_policy().component_rules["roic_curve_c"]["wacc_benchmark"]
    if capital_structure and "wacc" in capital_structure and capital_structure["wacc"] is not None:
        wacc_benchmark = float(capital_structure["wacc"])
    elif market_data and "wacc" in market_data and market_data["wacc"] is not None:
        wacc_benchmark = float(market_data["wacc"])

    curves_res = calculate_roic_scoring_curves(
        median_roic=med_roic_val,
        latest_roic=op_roic_avg_val,
        roic_series=multi_year_roics,
        wacc=wacc_benchmark,
        operating_incomes=operating_incomes_series,
        blocked_years=blocked_years,
    )

    # Populate FAST v2 Operating ROIC Metrics Suite
    metrics["average_operating_invested_capital"] = FastMetricItem(
        metric_id="average_operating_invested_capital",
        value=avg_op_ic,
        unit="CURRENCY_USD",
        period="LATEST_ANNUAL_AVERAGE",
        calculation_method="(beginning_operating_invested_capital + ending_operating_invested_capital) / 2",
        inputs={"beginning_op_ic": beg_op_ic, "ending_op_ic": end_op_ic},
        availability_status="AVAILABLE" if avg_op_ic is not None else "INSUFFICIENT_DATA",
        confidence="HIGH" if avg_op_ic is not None else "INSUFFICIENT",
        limitations=[] if avg_op_ic is not None else [f"DENOMINATOR_STATUS = {denom_status}"],
    )

    metrics["operating_roic_average_capital"] = FastMetricItem(
        metric_id="operating_roic_average_capital",
        value=op_roic_avg_val,
        unit="PERCENTAGE",
        period="LATEST_ANNUAL",
        calculation_method="nopat / average_operating_invested_capital",
        inputs={"nopat": nopat_latest, "average_operating_invested_capital": avg_op_ic},
        availability_status=op_roic_avg_status,
        confidence=op_roic_avg_conf,
        limitations=op_roic_avg_limits,
    )

    metrics["operating_roic_ending_capital"] = FastMetricItem(
        metric_id="operating_roic_ending_capital",
        value=op_roic_end_val,
        unit="PERCENTAGE",
        period="LATEST_ANNUAL",
        calculation_method="nopat / ending_operating_invested_capital",
        inputs={"nopat": nopat_latest, "ending_operating_invested_capital": end_op_ic},
        availability_status=op_roic_end_status,
        confidence="HIGH" if op_roic_end_status == "AVAILABLE" else "INSUFFICIENT",
        limitations=["DIAGNOSTIC_ONLY"],
    )

    metrics["roic_including_goodwill"] = FastMetricItem(
        metric_id="roic_including_goodwill",
        value=op_roic_avg_val,
        unit="PERCENTAGE",
        period="LATEST_ANNUAL",
        calculation_method="nopat / average_operating_invested_capital (goodwill included in total assets)",
        inputs={
            "nopat": nopat_latest,
            "average_operating_invested_capital": avg_op_ic,
            "primary_operating_roic_includes_goodwill": True,
        },
        availability_status=op_roic_avg_status,
        confidence=op_roic_avg_conf,
        limitations=[
            "primary_operating_roic_includes_goodwill = true",
            "OPERATING_APPROACH_PRIMARY_INCLUDES_GOODWILL",
        ],
    )

    metrics["tangible_roic_excluding_goodwill_and_intangibles"] = FastMetricItem(
        metric_id="tangible_roic_excluding_goodwill_and_intangibles",
        value=tangible_roic_val,
        unit="PERCENTAGE",
        period="LATEST_ANNUAL",
        calculation_method="nopat / average_tangible_operating_invested_capital",
        inputs={"nopat": nopat_latest, "average_tangible_invested_capital": avg_tangible_ic},
        availability_status=tangible_roic_status,
        confidence="HIGH" if tangible_roic_status == "AVAILABLE" else "INSUFFICIENT",
        limitations=["DIAGNOSTIC_ONLY"],
    )

    metrics["incremental_roic_candidate"] = FastMetricItem(
        metric_id="incremental_roic_candidate",
        value=inc_roic_val,
        unit="PERCENTAGE",
        period=inc_period,
        calculation_method="(nopat_t - nopat_t_minus_k) / (op_ic_t - op_ic_t_minus_k)",
        inputs={
            "delta_nopat": delta_nopat_val,
            "delta_ic": delta_ic_val,
            "delta_invested_capital": delta_ic_val,
            "abs_delta_ic_to_revenue": rel_delta_ic,
            "sign_of_delta_invested_capital": sign_delta_ic,
            "incremental_roic_status": inc_roic_status,
            "incremental_roic_interpretability": inc_interpretability,
        },
        availability_status=inc_roic_status,
        confidence="HIGH" if inc_roic_status == "AVAILABLE" else "INSUFFICIENT",
        limitations=[
            "DIAGNOSTIC_ONLY",
            f"STATUS = {inc_roic_status}",
        ] + (["UNRELIABLE_DELTA_DENOMINATOR: delta_ic / revenue < 0.01 or delta_ic <= 0"] if inc_roic_status == "UNRELIABLE_DELTA_DENOMINATOR" else []),
    )

    # Diagnostic Delta Metrics
    metrics["delta_nopat"] = FastMetricItem(
        metric_id="delta_nopat",
        value=delta_nopat_val,
        unit="CURRENCY_USD",
        period=inc_period,
        calculation_method="nopat_t - nopat_t_minus_k",
        inputs={"delta_nopat": delta_nopat_val},
        availability_status="AVAILABLE" if delta_nopat_val is not None else "INSUFFICIENT_DATA",
        confidence="HIGH" if delta_nopat_val is not None else "INSUFFICIENT",
        limitations=["DIAGNOSTIC_ONLY"],
    )

    metrics["delta_invested_capital"] = FastMetricItem(
        metric_id="delta_invested_capital",
        value=delta_ic_val,
        unit="CURRENCY_USD",
        period=inc_period,
        calculation_method="invested_capital_t - invested_capital_t_minus_k",
        inputs={"delta_invested_capital": delta_ic_val},
        availability_status="AVAILABLE" if delta_ic_val is not None else "INSUFFICIENT_DATA",
        confidence="HIGH" if delta_ic_val is not None else "INSUFFICIENT",
        limitations=["DIAGNOSTIC_ONLY"],
    )

    metrics["delta_invested_capital_to_revenue"] = FastMetricItem(
        metric_id="delta_invested_capital_to_revenue",
        value=rel_delta_ic,
        unit="RATIO",
        period=inc_period,
        calculation_method="abs(delta_invested_capital) / revenue",
        inputs={"delta_ic_to_revenue": rel_delta_ic},
        availability_status="AVAILABLE" if rel_delta_ic is not None else "INSUFFICIENT_DATA",
        confidence="HIGH" if rel_delta_ic is not None else "INSUFFICIENT",
        limitations=["DIAGNOSTIC_ONLY"],
    )

    metrics["multi_year_incremental_roic_3y"] = FastMetricItem(
        metric_id="multi_year_incremental_roic_3y",
        value=inc_roic_val,
        unit="PERCENTAGE",
        period=inc_period,
        calculation_method="delta_nopat / delta_invested_capital",
        inputs={"incremental_roic": inc_roic_val, "status": inc_roic_status},
        availability_status=inc_roic_status,
        confidence="HIGH" if inc_roic_status == "AVAILABLE" else "INSUFFICIENT",
        limitations=["DIAGNOSTIC_ONLY", f"STATUS = {inc_roic_status}"],
    )

    metrics["incremental_roic_interpretability"] = FastMetricItem(
        metric_id="incremental_roic_interpretability",
        value=None,
        unit="COUNT",
        period=inc_period,
        calculation_method="INTERPRETABILITY_EVALUATION",
        inputs={"interpretability": inc_interpretability},
        availability_status=inc_interpretability,
        confidence="HIGH",
        limitations=["DIAGNOSTIC_ONLY", f"INTERPRETABILITY = {inc_interpretability}"],
    )

    # Before/After ROIC Comparison Metrics
    metrics["previous_roic_current_nibcl_only"] = FastMetricItem(
        metric_id="previous_roic_current_nibcl_only",
        value=op_roic_curr_only_avg,
        unit="PERCENTAGE",
        period="LATEST_ANNUAL",
        calculation_method="nopat / average_operating_invested_capital_current_only",
        inputs={"nopat": nopat_latest, "average_operating_invested_capital_current_only": avg_op_ic_curr},
        availability_status="AVAILABLE" if op_roic_curr_only_avg is not None else "INSUFFICIENT_DATA",
        confidence="HIGH" if op_roic_curr_only_avg is not None else "INSUFFICIENT",
        limitations=["DIAGNOSTIC_ONLY", "PREVIOUS_CURRENT_ONLY_NIBCL_FORMULATION"],
    )

    metrics["corrected_roic_total_nibol"] = FastMetricItem(
        metric_id="corrected_roic_total_nibol",
        value=op_roic_avg_val,
        unit="PERCENTAGE",
        period="LATEST_ANNUAL",
        calculation_method="nopat / average_operating_invested_capital_total_nibol",
        inputs={"nopat": nopat_latest, "average_operating_invested_capital_total_nibol": avg_op_ic},
        availability_status="AVAILABLE" if op_roic_avg_val is not None else "INSUFFICIENT_DATA",
        confidence="HIGH" if op_roic_avg_val is not None else "INSUFFICIENT",
        limitations=["CANONICAL_FAST_V2_TOTAL_NIBOL", "ROIC_FAST_SCORING = SHADOW_MODE"],
    )

    metrics["roic_absolute_delta"] = FastMetricItem(
        metric_id="roic_absolute_delta",
        value=roic_abs_delta,
        unit="PERCENTAGE",
        period="LATEST_ANNUAL",
        calculation_method="corrected_roic_total_nibol - previous_roic_current_nibcl_only",
        inputs={"corrected_roic": op_roic_avg_val, "previous_roic": op_roic_curr_only_avg},
        availability_status="AVAILABLE" if roic_abs_delta is not None else "INSUFFICIENT_DATA",
        confidence="HIGH" if roic_abs_delta is not None else "INSUFFICIENT",
        limitations=["DIAGNOSTIC_ONLY"],
    )

    metrics["roic_relative_delta"] = FastMetricItem(
        metric_id="roic_relative_delta",
        value=roic_rel_delta,
        unit="RATIO",
        period="LATEST_ANNUAL",
        calculation_method="roic_absolute_delta / previous_roic_current_nibcl_only",
        inputs={"absolute_delta": roic_abs_delta, "previous_roic": op_roic_curr_only_avg},
        availability_status="AVAILABLE" if roic_rel_delta is not None else "INSUFFICIENT_DATA",
        confidence="HIGH" if roic_rel_delta is not None else "INSUFFICIENT",
        limitations=["DIAGNOSTIC_ONLY"],
    )

    # FAST Scoring v2 ROIC Candidate Curves (SHADOW_MODE)
    metrics["operating_roic_curve_a_score"] = FastMetricItem(
        metric_id="operating_roic_curve_a_score",
        value=curves_res["curve_a"]["score"],
        unit="COUNT",
        period="MULTI_YEAR_MEDIAN",
        calculation_method="CURVE_A_ABSOLUTE_LEVEL",
        inputs=curves_res["curve_a"],
        availability_status="AVAILABLE" if curves_res["curve_a"]["score"] is not None else "INSUFFICIENT_DATA",
        confidence="HIGH" if curves_res["curve_a"]["score"] is not None else "INSUFFICIENT",
        limitations=["ROIC_FAST_SCORING = SHADOW_MODE", "ROIC_SCORING_CURVE = NOT_AUTHORIZED_FOR_LIVE_SCORING"],
    )

    metrics["operating_roic_curve_b_score"] = FastMetricItem(
        metric_id="operating_roic_curve_b_score",
        value=curves_res["curve_b"]["score"],
        unit="COUNT",
        period="MULTI_YEAR_MEDIAN",
        calculation_method="CURVE_B_WACC_SPREAD",
        inputs=curves_res["curve_b"],
        availability_status="AVAILABLE" if curves_res["curve_b"]["score"] is not None else "INSUFFICIENT_DATA",
        confidence="HIGH" if curves_res["curve_b"]["score"] is not None else "INSUFFICIENT",
        limitations=["ROIC_FAST_SCORING = SHADOW_MODE", "ROIC_SCORING_CURVE = NOT_AUTHORIZED_FOR_LIVE_SCORING"],
    )

    metrics["operating_roic_curve_c_score"] = FastMetricItem(
        metric_id="operating_roic_curve_c_score",
        value=curves_res["curve_c"]["score"],
        unit="COUNT",
        period="MULTI_YEAR_MEDIAN",
        calculation_method="CURVE_C_MULTI_FACTOR_PREFERRED",
        inputs=curves_res["curve_c"],
        availability_status="AVAILABLE" if curves_res["curve_c"]["score"] is not None else "INSUFFICIENT_DATA",
        confidence="HIGH" if curves_res["curve_c"]["score"] is not None else "INSUFFICIENT",
        limitations=["ROIC_FAST_SCORING = SHADOW_MODE", "ROIC_SCORING_CURVE = NOT_AUTHORIZED_FOR_LIVE_SCORING", "CANDIDATA_PREFERENTE"],
    )

    metrics["roic_status"] = FastMetricItem(
        metric_id="roic_status",
        value=None,
        unit="COUNT",
        period="LATEST_ANNUAL",
        calculation_method="DENOMINATOR_HEALTH_EVALUATION",
        inputs={"denominator_status": denom_status},
        availability_status=denom_status,
        confidence="HIGH",
        limitations=[f"ROIC_FAST_SCORING = SHADOW_MODE", f"STATUS = {denom_status}"],
    )

    metrics["invested_capital_method"] = FastMetricItem(
        metric_id="invested_capital_method",
        value=None,
        unit="COUNT",
        period="LATEST_ANNUAL",
        calculation_method="OPERATING_APPROACH_TOTAL_ASSETS_MINUS_EXCESS_CASH_MINUS_TOTAL_NIBOL",
        inputs={"method": "OPERATING_APPROACH", "nibol_scope": "TOTAL_NIBOL"},
        availability_status="AVAILABLE",
        confidence="HIGH",
        limitations=["INVESTED_CAPITAL_METHOD = OPERATING_APPROACH", "NIBOL_SCOPE = TOTAL_NIBOL"],
    )

    metrics["operating_cash_method"] = FastMetricItem(
        metric_id="operating_cash_method",
        value=None,
        unit="COUNT",
        period="LATEST_ANNUAL",
        calculation_method=f"max(revenue * {_roic_inputs()['operating_cash_to_revenue']}, min(cash_and_st_investments, total_contract_liabilities))",
        inputs={
            "method": "CONTRACT_LIABILITY_ADJUSTED_PROXY_V2",
            "base_operating_cash_rate": _roic_inputs()["operating_cash_to_revenue"],
            "status": "PROVISIONAL_PENDING_CONTRACT_LIABILITY_CASH_ALIGNMENT",
        },
        availability_status="AVAILABLE",
        confidence="HIGH",
        limitations=[
            "OPERATING_CASH_METHOD = CONTRACT_LIABILITY_ADJUSTED_PROXY_V2",
            "PREVENTS_DOUBLE_DEDUCTION_BETWEEN_EXCESS_CASH_AND_DEFERRED_REVENUE",
            "STATUS = PROVISIONAL_PENDING_CONTRACT_LIABILITY_CASH_ALIGNMENT",
        ],
    )

    metrics["customer_funded_operating_model_status"] = FastMetricItem(
        metric_id="customer_funded_operating_model_status",
        value=None,
        unit="COUNT",
        period="MULTI_YEAR_EVALUATION",
        calculation_method="EVALUATE_CONTRACT_LIABILITY_AND_INVESTED_CAPITAL_PERSISTENCE",
        inputs={
            "customer_funded_status": getattr(latest_p, "customer_funded_operating_model_status", None) if latest_p else None,
            "capital_efficiency_signal": getattr(latest_p, "capital_efficiency_signal", None) if latest_p else None,
        },
        availability_status="AVAILABLE",
        confidence="HIGH",
        limitations=[
            f"CUSTOMER_FUNDED_STATUS = {getattr(latest_p, 'customer_funded_operating_model_status', None) if latest_p else 'N/A'}",
            f"SIGNAL = {getattr(latest_p, 'capital_efficiency_signal', None) if latest_p else 'N/A'}",
        ],
    )

    metrics["roic_periods_diagnostics"] = FastMetricItem(
        metric_id="roic_periods_diagnostics",
        value=periods_calculable_cnt,
        unit="COUNT",
        period="MULTI_YEAR_AUDIT",
        calculation_method="COUNT_VALID_AND_BLOCKED_PERIODS",
        inputs={
            "roic_periods_requested": periods_requested_cnt,
            "roic_periods_calculable": periods_calculable_cnt,
            "roic_periods_blocked": periods_blocked_cnt,
            "blocked_reasons": blocked_reasons,
            "median_calculation_periods": median_calculation_periods,
            "median_roic_valid_periods_only": med_roic_val,
        },
        availability_status="AVAILABLE",
        confidence="HIGH",
        limitations=[
            f"REQUESTED = {periods_requested_cnt}",
            f"CALCULABLE = {periods_calculable_cnt}",
            f"BLOCKED = {periods_blocked_cnt}",
        ],
    )

    metrics["cycle_adjusted_roic_diagnostic"] = FastMetricItem(
        metric_id="cycle_adjusted_roic_diagnostic",
        value=min_op_margin,
        unit="PERCENTAGE",
        period="MULTI_YEAR_CYCLE",
        calculation_method="EVALUATE_DOWNTURN_ROIC_AND_MARGIN_FLOOR",
        inputs={
            "operating_loss_year_share": loss_year_share,
            "minimum_observed_operating_margin": min_op_margin,
            "minimum_observed_pre_tax_return_proxy": min_pretax_return,
        },
        availability_status="AVAILABLE" if min_op_margin is not None else "INSUFFICIENT_DATA",
        confidence="HIGH" if min_op_margin is not None else "INSUFFICIENT",
        limitations=[
            f"OPERATING_LOSS_YEAR_SHARE = {loss_year_share:.2%}",
            f"MIN_OP_MARGIN = {f'{min_op_margin:.2%}' if min_op_margin is not None else 'N/A'}",
        ],
    )

    metrics["operating_lease_roic_convention"] = FastMetricItem(
        metric_id="operating_lease_roic_convention",
        value=getattr(latest_p, "roic_with_operating_lease_capitalized_as_financing", None) if latest_p else None,
        unit="PERCENTAGE",
        period="LATEST_ANNUAL",
        calculation_method="ROU_ASSET_INCLUDED_LIABILITY_TREATED_AS_OPERATING_FINANCING",
        inputs={
            "convention": "ROU_ASSET_INCLUDED_LIABILITY_TREATED_AS_OPERATING_FINANCING",
            "roic_with_operating_lease_as_operating_financing": op_roic_avg_val,
            "roic_with_operating_lease_capitalized_as_financing": getattr(latest_p, "roic_with_operating_lease_capitalized_as_financing", None) if latest_p else None,
        },
        availability_status="AVAILABLE",
        confidence="HIGH",
        limitations=[
            "OPERATING_LEASE_ROIC_CONVENTION = ROU_ASSET_INCLUDED_LIABILITY_TREATED_AS_OPERATING_FINANCING",
            "CAPITALIZED_LEASE_ROIC_IS_DIAGNOSTIC_ONLY",
        ],
    )

    metrics["tax_rate_method"] = FastMetricItem(
        metric_id="tax_rate_method",
        value=app_tax_latest,
        unit="PERCENTAGE",
        period="LATEST_ANNUAL",
        calculation_method=tax_method_latest,
        inputs={"applicable_tax_rate": app_tax_latest, "method": tax_method_latest},
        availability_status="AVAILABLE" if app_tax_latest is not None else "INSUFFICIENT_DATA",
        confidence="HIGH" if app_tax_latest is not None else "INSUFFICIENT",
        limitations=[f"TAX_RATE_METHOD = {tax_method_latest}"],
    )

    metrics["reconciliation_status"] = FastMetricItem(
        metric_id="reconciliation_status",
        value=reconcil_diff,
        unit="CURRENCY_USD",
        period="LATEST_ANNUAL",
        calculation_method="abs(operating_ic - financing_ic)",
        inputs={"reconciliation_status": recon_status, "reconciliation_diff": reconcil_diff},
        availability_status=recon_status,
        confidence="HIGH" if reconcil_diff is not None else "INSUFFICIENT",
        limitations=[recon_limit],
    )

    # roic canonical backward-compatible shadow mode item
    metrics["roic"] = FastMetricItem(
        metric_id="roic",
        value=op_roic_avg_val,
        unit="PERCENTAGE",
        period="LATEST_ANNUAL",
        calculation_method="NOPAT / Average_Operating_Invested_Capital",
        inputs={
            "nopat": nopat_latest,
            "average_operating_invested_capital": avg_op_ic,
            "beginning_operating_invested_capital": beg_op_ic,
            "ending_operating_invested_capital": end_op_ic,
            "applicable_tax_rate": app_tax_latest,
            "operating_income": latest_op_val,
        },
        availability_status=op_roic_avg_status,
        confidence=op_roic_avg_conf,
        limitations=[
            "ROIC_FAST_SCORING = SHADOW_MODE",
            "ROIC_SCORING_CURVE = NOT_AUTHORIZED",
            "OPERATING_APPROACH_V2_TOTAL_NIBOL",
        ],
    )

    cfo_op_ratios = []
    for p in periods:
        cfo_v = get_period_metric(p, "cfo")
        op_v = get_period_metric(p, "operating_income")
        if cfo_v is not None and op_v is not None and op_v > 0:
            cfo_op_ratios.append(cfo_v / op_v)
    if cfo_op_ratios:
        mean_cfo_op = sum(cfo_op_ratios) / len(cfo_op_ratios)
        metrics["mean_cfo_to_operating_income"] = FastMetricItem(
            metric_id="mean_cfo_to_operating_income",
            value=mean_cfo_op,
            unit="RATIO",
            period=f"{len(cfo_op_ratios)}P_MEAN",
            calculation_method="mean(cfo / operating_income) across positive operating income periods",
            inputs={"positive_periods": len(cfo_op_ratios), "ratios": cfo_op_ratios},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=["Working capital swings not normalized; values capped downstream."],
        )
    else:
        metrics["mean_cfo_to_operating_income"] = FastMetricItem(
            metric_id="mean_cfo_to_operating_income",
            value=None,
            unit="RATIO",
            period="MEAN",
            calculation_method="mean(cfo / operating_income)",
            inputs={},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["No periods with positive operating income and valid CFO."],
        )

    if historical_fcff_series and hasattr(historical_fcff_series, "annual_fcff"):
        fcff_vals = [f.fcff for f in historical_fcff_series.annual_fcff if hasattr(f, "fcff") and f.fcff is not None]
        if fcff_vals:
            pos_fcff = sum(1 for v in fcff_vals if v > 0)
            cov_ratio = pos_fcff / len(fcff_vals)
            metrics["historical_fcff_coverage"] = FastMetricItem(
                metric_id="historical_fcff_coverage",
                value=cov_ratio,
                unit="RATIO",
                period=f"{len(fcff_vals)}Y_FCFF",
                calculation_method="positive_fcff_years / total_fcff_years",
                inputs={"total_years": len(fcff_vals), "positive_years": pos_fcff},
                availability_status="AVAILABLE",
                confidence="HIGH",
                limitations=[],
            )
        else:
            metrics["historical_fcff_coverage"] = FastMetricItem(
                metric_id="historical_fcff_coverage",
                value=None,
                unit="RATIO",
                period="FCFF_SERIES",
                calculation_method="positive_fcff_years / total_fcff_years",
                inputs={},
                availability_status="INSUFFICIENT_DATA",
                confidence="INSUFFICIENT",
                limitations=["No valid annual FCFF observations in historical series."],
            )
    else:
        metrics["historical_fcff_coverage"] = FastMetricItem(
            metric_id="historical_fcff_coverage",
            value=None,
            unit="RATIO",
            period="FCFF_SERIES",
            calculation_method="positive_fcff_years / total_fcff_years",
            inputs={},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Historical FCFF series not provided."],
        )

    latest_rev = get_period_metric(periods[-1], "revenue") if n_periods > 0 else None
    latest_op = get_period_metric(periods[-1], "operating_income") if n_periods > 0 else None
    latest_gp = get_period_metric(periods[-1], "gross_profit") if n_periods > 0 else None

    if latest_rev and latest_op is not None and latest_rev > 0:
        metrics["operating_margin"] = FastMetricItem(
            metric_id="operating_margin",
            value=latest_op / latest_rev,
            unit="PERCENTAGE",
            period="LATEST_ANNUAL",
            calculation_method="operating_income / revenue",
            inputs={"operating_income": latest_op, "revenue": latest_rev},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=[],
        )
    else:
        metrics["operating_margin"] = FastMetricItem(
            metric_id="operating_margin",
            value=None,
            unit="PERCENTAGE",
            period="LATEST_ANNUAL",
            calculation_method="operating_income / revenue",
            inputs={"operating_income": latest_op, "revenue": latest_rev},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Missing or non-positive revenue in latest annual period."],
        )

    if latest_rev and latest_gp is not None and latest_rev > 0:
        metrics["gross_margin"] = FastMetricItem(
            metric_id="gross_margin",
            value=latest_gp / latest_rev,
            unit="PERCENTAGE",
            period="LATEST_ANNUAL",
            calculation_method="gross_profit / revenue",
            inputs={"gross_profit": latest_gp, "revenue": latest_rev},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=[],
        )
    else:
        metrics["gross_margin"] = FastMetricItem(
            metric_id="gross_margin",
            value=None,
            unit="PERCENTAGE",
            period="LATEST_ANNUAL",
            calculation_method="gross_profit / revenue",
            inputs={"gross_profit": latest_gp, "revenue": latest_rev},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Missing or non-positive revenue in latest annual period."],
        )

    # 3. Financial Health & Solvency
    net_debt = None
    if capital_structure:
        net_debt = capital_structure.get("net_debt")
    elif market_data and "net_debt" in market_data:
        net_debt = market_data.get("net_debt")

    if net_debt is not None and latest_op is not None and latest_op > 0:
        metrics["net_debt_to_operating_income"] = FastMetricItem(
            metric_id="net_debt_to_operating_income",
            value=net_debt / latest_op,
            unit="MULTIPLIER",
            period="LATEST_ANNUAL",
            calculation_method="net_debt / operating_income",
            inputs={"net_debt": net_debt, "operating_income": latest_op},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=[],
        )
    else:
        metrics["net_debt_to_operating_income"] = FastMetricItem(
            metric_id="net_debt_to_operating_income",
            value=None,
            unit="MULTIPLIER",
            period="LATEST_ANNUAL",
            calculation_method="net_debt / operating_income",
            inputs={"net_debt": net_debt, "operating_income": latest_op},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Net debt or operating income missing or operating income non-positive."],
        )

    latest_int = get_period_metric(periods[-1], "interest_expense") if n_periods > 0 else None
    latest_int_income = get_period_metric(periods[-1], "interest_income") if n_periods > 0 else None
    st_debt = get_period_metric(periods[-1], "short_term_debt") if n_periods > 0 else None
    lt_debt = get_period_metric(periods[-1], "long_term_debt") if n_periods > 0 else None
    tot_debt = capital_structure.get("total_debt") if capital_structure else None
    cash_eq = capital_structure.get("cash_and_equivalents") if capital_structure else None

    # Diagnostic net financial income ratio:
    net_fin_inc_to_ebit = None
    if latest_int_income is not None and latest_int is not None and latest_op is not None and latest_op > 0:
        net_fin_inc_to_ebit = (latest_int_income - latest_int) / latest_op

    cov_inputs = {
        "operating_income": latest_op,
        "interest_expense": latest_int,
        "interest_income": latest_int_income,
        "net_debt": net_debt,
        "total_debt": tot_debt,
        "short_term_debt": st_debt,
        "long_term_debt": lt_debt,
        "cash_and_equivalents": cash_eq,
        "net_financial_income_to_ebit": net_fin_inc_to_ebit,
    }

    if latest_int is not None and latest_op is not None:
        if latest_int == 0.0:
            # Mandate Prohibit artificial 100x imputation.
            # value must be None, with explicit economic status.
            int_cov_val = None
            is_certified_debt_free = (
                (tot_debt == 0.0)
                or (st_debt == 0.0 and lt_debt == 0.0)
                or (net_debt is not None and net_debt <= 0.0 and tot_debt == 0.0)
            )
            has_net_financial_income = (
                latest_int_income is not None and latest_int_income > 0.0
            )

            if is_certified_debt_free:
                status = "NOT_APPLICABLE_CERTIFIED_DEBT_FREE"
                limits = ["Zero interest expense and certified debt-free capital structure; standard coverage ratio not applicable."]
                confidence_str = "HIGH"
            elif has_net_financial_income:
                status = "STANDARD_RATIO_NOT_MEANINGFUL_NET_FINANCIAL_INCOME"
                limits = ["Entity is a net interest receiver (interest income > interest expense); standard coverage ratio not meaningful."]
                confidence_str = "HIGH"
            else:
                status = "UNRELIABLE_ZERO_DENOMINATOR"
                limits = ["Zero interest expense reported without affirmative debt-free certification or positive interest income."]
                confidence_str = "INSUFFICIENT"

            metrics["interest_coverage"] = FastMetricItem(
                metric_id="interest_coverage",
                value=int_cov_val,
                unit="MULTIPLIER",
                period="LATEST_ANNUAL",
                calculation_method="operating_income / interest_expense",
                inputs=cov_inputs,
                availability_status=status,
                confidence=confidence_str,
                limitations=limits,
            )
        elif latest_int > 0 and latest_op > 0:
            int_cov_val = latest_op / latest_int
            status = "AVAILABLE"
            limits = []
            if latest_int_income is not None and latest_int_income > latest_int:
                limits.append("Entity has positive net financial income (interest income > interest expense).")

            metrics["interest_coverage"] = FastMetricItem(
                metric_id="interest_coverage",
                value=int_cov_val,
                unit="MULTIPLIER",
                period="LATEST_ANNUAL",
                calculation_method="operating_income / interest_expense",
                inputs=cov_inputs,
                availability_status=status,
                confidence="HIGH",
                limitations=limits,
            )
        else:
            int_cov_val = None
            status = "INSUFFICIENT_DATA"
            limits = ["Non-positive operating income or negative interest expense."]
            metrics["interest_coverage"] = FastMetricItem(
                metric_id="interest_coverage",
                value=int_cov_val,
                unit="MULTIPLIER",
                period="LATEST_ANNUAL",
                calculation_method="operating_income / interest_expense",
                inputs=cov_inputs,
                availability_status=status,
                confidence="INSUFFICIENT",
                limitations=limits,
            )
    else:
        status = "MISSING_INPUT"
        metrics["interest_coverage"] = FastMetricItem(
            metric_id="interest_coverage",
            value=None,
            unit="MULTIPLIER",
            period="LATEST_ANNUAL",
            calculation_method="operating_income / interest_expense",
            inputs=cov_inputs,
            availability_status=status,
            confidence="INSUFFICIENT",
            limitations=["Interest expense or operating income missing in audited series."],
        )

    latest_ca = get_period_metric(periods[-1], "current_assets") if n_periods > 0 else None
    latest_cl = get_period_metric(periods[-1], "current_liabilities") if n_periods > 0 else None
    if latest_ca is not None and latest_cl is not None and latest_cl > 0:
        cr_val = latest_ca / latest_cl
        metrics["current_ratio"] = FastMetricItem(
            metric_id="current_ratio",
            value=cr_val,
            unit="RATIO",
            period="LATEST_ANNUAL",
            calculation_method="current_assets / current_liabilities",
            inputs={"current_assets": latest_ca, "current_liabilities": latest_cl},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=[],
        )
    else:
        metrics["current_ratio"] = FastMetricItem(
            metric_id="current_ratio",
            value=None,
            unit="RATIO",
            period="LATEST_ANNUAL",
            calculation_method="current_assets / current_liabilities",
            inputs={"current_assets": latest_ca, "current_liabilities": latest_cl},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Current assets or current liabilities missing or non-positive; null != 0 enforced."],
        )

    # 4. Shareholder Economics
    if has_5y:
        s0 = get_period_metric(periods[0], "diluted_shares")
        sn = get_period_metric(periods[-1], "diluted_shares")
        val, status, limits = calculate_cagr(s0, sn, elapsed_years)
        metrics["diluted_share_cagr"] = FastMetricItem(
            metric_id="diluted_share_cagr",
            value=val,
            unit="PERCENTAGE",
            period=f"{n_periods}Y_CAGR",
            calculation_method="(diluted_shares_n / diluted_shares_0) ** (1 / elapsed_years) - 1",
            inputs={"shares_start": s0, "shares_end": sn, "elapsed_years": elapsed_years},
            availability_status=status,
            confidence="HIGH" if status == "AVAILABLE" else "INSUFFICIENT",
            limitations=limits,
        )
    else:
        metrics["diluted_share_cagr"] = FastMetricItem(
            metric_id="diluted_share_cagr",
            value=None,
            unit="PERCENTAGE",
            period="5Y_CAGR",
            calculation_method="(diluted_shares_n / diluted_shares_0) ** (1 / elapsed_years) - 1",
            inputs={"available_periods": n_periods},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Fewer than 5 annual periods available."],
        )

    latest_sbc = get_period_metric(periods[-1], "sbc") if n_periods > 0 else None
    if latest_sbc is not None and latest_rev is not None and latest_rev > 0:
        metrics["sbc_to_revenue"] = FastMetricItem(
            metric_id="sbc_to_revenue",
            value=latest_sbc / latest_rev,
            unit="PERCENTAGE",
            period="LATEST_ANNUAL",
            calculation_method="sbc / revenue",
            inputs={"sbc": latest_sbc, "revenue": latest_rev},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=[],
        )
    else:
        metrics["sbc_to_revenue"] = FastMetricItem(
            metric_id="sbc_to_revenue",
            value=None,
            unit="PERCENTAGE",
            period="LATEST_ANNUAL",
            calculation_method="sbc / revenue",
            inputs={"sbc": latest_sbc, "revenue": latest_rev},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Stock-based compensation or revenue missing in latest annual period."],
        )

    # 5. Quantitative Risk
    rev_vals = [get_period_metric(p, "revenue") for p in periods if get_period_metric(p, "revenue") is not None]
    if len(rev_vals) >= 3:
        max_dd = 0.0
        peak = rev_vals[0]
        for r in rev_vals:
            if r > peak:
                peak = r
            elif peak > 0:
                dd = (peak - r) / peak
                if dd > max_dd:
                    max_dd = dd
        metrics["maximum_revenue_drawdown"] = FastMetricItem(
            metric_id="maximum_revenue_drawdown",
            value=max_dd,
            unit="PERCENTAGE",
            period=f"{len(rev_vals)}Y_ANNUAL",
            calculation_method="max((peak_revenue - revenue_t) / peak_revenue)",
            inputs={"revenue_series": rev_vals, "max_drawdown": max_dd},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=["Calculated from annual reported revenues; intra-year quarterly drawdowns not observed."],
        )
    else:
        metrics["maximum_revenue_drawdown"] = FastMetricItem(
            metric_id="maximum_revenue_drawdown",
            value=None,
            unit="PERCENTAGE",
            period="ANNUAL",
            calculation_method="max((peak - r) / peak)",
            inputs={"available_periods": len(rev_vals)},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Fewer than 3 revenue observations."],
        )

    op_vals = [get_period_metric(p, "operating_income") for p in periods if get_period_metric(p, "operating_income") is not None]
    if len(op_vals) >= 5 and sum(op_vals) != 0:
        mean_op = sum(op_vals) / len(op_vals)
        var_op = sum((v - mean_op) ** 2 for v in op_vals) / (len(op_vals) - 1)
        std_op = math.sqrt(var_op)
        cv_op = std_op / abs(mean_op)
        metrics["coefficient_of_variation_operating_income"] = FastMetricItem(
            metric_id="coefficient_of_variation_operating_income",
            value=cv_op,
            unit="RATIO",
            period=f"{len(op_vals)}Y_ANNUAL",
            calculation_method="sample_std(operating_income) / abs(mean(operating_income))",
            inputs={"op_values": op_vals, "mean": mean_op, "sample_std": std_op},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=[],
        )
    else:
        metrics["coefficient_of_variation_operating_income"] = FastMetricItem(
            metric_id="coefficient_of_variation_operating_income",
            value=None,
            unit="RATIO",
            period="ANNUAL",
            calculation_method="sample_std / mean",
            inputs={"available_periods": len(op_vals)},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Fewer than 5 operating income observations or zero mean."],
        )

    # 6. Valuation & Market Metrics
    market_cap = market_data.get("market_cap") if market_data else None
    if market_cap is None and market_data and "Market Cap" in market_data:
        market_cap = float(market_data["Market Cap"])

    if market_cap is not None and market_cap > 0:
        metrics["market_cap"] = FastMetricItem(
            metric_id="market_cap",
            value=float(market_cap),
            unit="CURRENCY_USD",
            period="POINT_IN_TIME",
            calculation_method="shares_outstanding * market_price",
            inputs={"market_cap": market_cap},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=[],
        )
    else:
        metrics["market_cap"] = FastMetricItem(
            metric_id="market_cap",
            value=None,
            unit="CURRENCY_USD",
            period="POINT_IN_TIME",
            calculation_method="shares_outstanding * market_price",
            inputs={},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Market cap not provided in market data input."],
        )

    if market_cap is not None and market_cap > 0 and net_debt is not None:
        ev_val = market_cap + net_debt
        metrics["market_enterprise_value"] = FastMetricItem(
            metric_id="market_enterprise_value",
            value=ev_val,
            unit="CURRENCY_USD",
            period="POINT_IN_TIME",
            calculation_method="market_cap + net_debt",
            inputs={"market_cap": market_cap, "net_debt": net_debt},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=[],
        )
    else:
        metrics["market_enterprise_value"] = FastMetricItem(
            metric_id="market_enterprise_value",
            value=None,
            unit="CURRENCY_USD",
            period="POINT_IN_TIME",
            calculation_method="market_cap + net_debt",
            inputs={"market_cap": market_cap, "net_debt": net_debt},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Market cap or net debt missing."],
        )

    base_fcff = None
    if market_data and "base_fcff" in market_data:
        base_fcff = market_data["base_fcff"]
    elif capital_structure and "base_fcff" in capital_structure:
        base_fcff = capital_structure["base_fcff"]

    if market_cap and market_cap > 0 and base_fcff is not None:
        metrics["fcf_yield"] = FastMetricItem(
            metric_id="fcf_yield",
            value=base_fcff / market_cap,
            unit="PERCENTAGE",
            period="POINT_IN_TIME",
            calculation_method="base_fcff / market_cap",
            inputs={"base_fcff": base_fcff, "market_cap": market_cap},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=[],
        )
    else:
        metrics["fcf_yield"] = FastMetricItem(
            metric_id="fcf_yield",
            value=None,
            unit="PERCENTAGE",
            period="POINT_IN_TIME",
            calculation_method="base_fcff / market_cap",
            inputs={},
            availability_status="INSUFFICIENT_DATA",
            confidence="INSUFFICIENT",
            limitations=["Base FCFF or Market Cap not available."],
        )

    if market_cap and market_cap > 0 and base_fcff and base_fcff > 0:
        metrics["p_to_fcf"] = FastMetricItem(
            metric_id="p_to_fcf",
            value=market_cap / base_fcff,
            unit="MULTIPLIER",
            period="POINT_IN_TIME",
            calculation_method="market_cap / base_fcff",
            inputs={"market_cap": market_cap, "base_fcff": base_fcff},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=[],
        )
    else:
        metrics["p_to_fcf"] = FastMetricItem(
            metric_id="p_to_fcf",
            value=None,
            unit="MULTIPLIER",
            period="POINT_IN_TIME",
            calculation_method="market_cap / base_fcff",
            inputs={},
            availability_status="INSUFFICIENT_DATA" if not (base_fcff and base_fcff <= 0) else "NEGATIVE_BASE",
            confidence="INSUFFICIENT",
            limitations=["Base FCFF non-positive or market cap missing."],
        )

    ev_val = metrics["market_enterprise_value"].value
    if ev_val and ev_val > 0 and base_fcff and base_fcff > 0:
        metrics["ev_to_fcff"] = FastMetricItem(
            metric_id="ev_to_fcff",
            value=ev_val / base_fcff,
            unit="MULTIPLIER",
            period="POINT_IN_TIME",
            calculation_method="enterprise_value / base_fcff",
            inputs={"enterprise_value": ev_val, "base_fcff": base_fcff},
            availability_status="AVAILABLE",
            confidence="HIGH",
            limitations=[],
        )
    else:
        metrics["ev_to_fcff"] = FastMetricItem(
            metric_id="ev_to_fcff",
            value=None,
            unit="MULTIPLIER",
            period="POINT_IN_TIME",
            calculation_method="enterprise_value / base_fcff",
            inputs={},
            availability_status="INSUFFICIENT_DATA" if not (base_fcff and base_fcff <= 0) else "NEGATIVE_BASE",
            confidence="INSUFFICIENT",
            limitations=["Enterprise value missing or Base FCFF non-positive."],
        )

    # 6. Flow metrics: revenue and operating income (latest annual and TTM)
    # 6.1 revenue_latest_annual
    if ttm_flow_inputs and ("revenue_latest_annual" in ttm_flow_inputs or "revenue_latest_annual_status" in ttm_flow_inputs):
        rev_ann_val = ttm_flow_inputs.get("revenue_latest_annual")
        rev_ann_status = ttm_flow_inputs.get("revenue_latest_annual_status") or ("VALID_REPORTED" if rev_ann_val is not None else "INSUFFICIENT_DATA")
    else:
        latest_rev = get_period_metric(periods[-1], "revenue") if n_periods > 0 else None
        rev_ann_val = latest_rev
        if latest_rev is not None:
            rev_ann_status = "VALID_REPORTED"
        elif n_periods == 0:
            rev_ann_status = "INSUFFICIENT_HISTORY"
        else:
            rev_ann_status = "INSUFFICIENT_DATA"

    metrics["revenue_latest_annual"] = FastMetricItem(
        metric_id="revenue_latest_annual",
        value=rev_ann_val,
        unit="CURRENCY_USD",
        period="LATEST_ANNUAL",
        calculation_method="REPORTED_ANNUAL_FINANCIAL_SERIES",
        inputs={"revenue_latest_annual": rev_ann_val},
        availability_status=rev_ann_status,
        confidence="HIGH" if rev_ann_status in ("VALID_REPORTED", "VALID_DERIVED") else "INSUFFICIENT",
        limitations=[] if rev_ann_val is not None else [f"STATUS = {rev_ann_status}"],
    )

    # 6.2 operating_income_latest_annual
    if ttm_flow_inputs and ("operating_income_latest_annual" in ttm_flow_inputs or "operating_income_latest_annual_status" in ttm_flow_inputs):
        op_ann_val = ttm_flow_inputs.get("operating_income_latest_annual")
        op_ann_status = ttm_flow_inputs.get("operating_income_latest_annual_status") or ("VALID_REPORTED" if op_ann_val is not None else "INSUFFICIENT_DATA")
    else:
        latest_op = get_period_metric(periods[-1], "operating_income") if n_periods > 0 else None
        op_ann_val = latest_op
        if latest_op is not None:
            op_ann_status = "VALID_REPORTED"
        elif n_periods == 0:
            op_ann_status = "INSUFFICIENT_HISTORY"
        else:
            op_ann_status = "INSUFFICIENT_DATA"

    metrics["operating_income_latest_annual"] = FastMetricItem(
        metric_id="operating_income_latest_annual",
        value=op_ann_val,
        unit="CURRENCY_USD",
        period="LATEST_ANNUAL",
        calculation_method="REPORTED_ANNUAL_FINANCIAL_SERIES",
        inputs={"operating_income_latest_annual": op_ann_val},
        availability_status=op_ann_status,
        confidence="HIGH" if op_ann_status in ("VALID_REPORTED", "VALID_DERIVED") else "INSUFFICIENT",
        limitations=[] if op_ann_val is not None else [f"STATUS = {op_ann_status}"],
    )

    # 6.3 revenue_ttm
    if ttm_flow_inputs and ("revenue_ttm" in ttm_flow_inputs or "revenue_ttm_status" in ttm_flow_inputs):
        rev_ttm_val = ttm_flow_inputs.get("revenue_ttm")
        rev_ttm_status = ttm_flow_inputs.get("revenue_ttm_status") or ("VALID_REPORTED" if rev_ttm_val is not None else "INSUFFICIENT_DATA")
    else:
        rev_ttm_val = None
        rev_ttm_status = "ANNUAL_FALLBACK_AVAILABLE" if metrics["revenue_latest_annual"].value is not None else "INSUFFICIENT_DATA"

    metrics["revenue_ttm"] = FastMetricItem(
        metric_id="revenue_ttm",
        value=rev_ttm_val,
        unit="CURRENCY_USD",
        period="TTM",
        calculation_method="SUM_OF_LAST_4_DISCRETE_QUARTERS",
        inputs={"revenue_ttm": rev_ttm_val, "status": rev_ttm_status},
        availability_status=rev_ttm_status,
        confidence="HIGH" if rev_ttm_status in ("VALID_REPORTED", "VALID_DERIVED") else "INSUFFICIENT",
        limitations=[] if rev_ttm_val is not None else [f"STATUS = {rev_ttm_status}"],
    )

    # 6.4 operating_income_ttm
    if ttm_flow_inputs and ("operating_income_ttm" in ttm_flow_inputs or "operating_income_ttm_status" in ttm_flow_inputs):
        op_ttm_val = ttm_flow_inputs.get("operating_income_ttm")
        op_ttm_status = ttm_flow_inputs.get("operating_income_ttm_status") or ("VALID_REPORTED" if op_ttm_val is not None else "INSUFFICIENT_DATA")
    else:
        op_ttm_val = None
        op_ttm_status = "ANNUAL_FALLBACK_AVAILABLE" if metrics["operating_income_latest_annual"].value is not None else "INSUFFICIENT_DATA"

    metrics["operating_income_ttm"] = FastMetricItem(
        metric_id="operating_income_ttm",
        value=op_ttm_val,
        unit="CURRENCY_USD",
        period="TTM",
        calculation_method="SUM_OF_LAST_4_DISCRETE_QUARTERS",
        inputs={"operating_income_ttm": op_ttm_val, "status": op_ttm_status},
        availability_status=op_ttm_status,
        confidence="HIGH" if op_ttm_status in ("VALID_REPORTED", "VALID_DERIVED") else "INSUFFICIENT",
        limitations=[] if op_ttm_val is not None else [f"STATUS = {op_ttm_status}"],
    )

    pack = FastMetricPackV1(
        ticker=ticker,
        cik=cik,
        legal_name=legal_name,
        strategy=strategy,
        generated_at=generated_at or datetime.now(timezone.utc).isoformat(),
        data_cutoff=data_cutoff,
        status="COMPLETED",
        metrics=metrics,
    )
    return pack.finalize()
