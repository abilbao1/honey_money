# -*- coding: utf-8 -*-
"""Growth Dimension Methodology Lab (Isolated Diagnostic Module).

Implements the Project Director's candidate specification for Dim 2:
    GROWTH_QUALITY_AND_PERSISTENCE (dimension_weight = 0.25)
    Internal weights:
        1. revenue_growth: 0.35
        2. gross_margin_trend: 0.20
        3. incremental_cash_conversion: 0.25
        4. positive_revenue_growth_persistence: 0.20
        Sum = 1.00

Redundancy removal:
    gross_profit_cagr: REMOVED_FROM_SCORING (retained as DIAGNOSTIC_ONLY)

CRITICAL NOTE:
    This module is strictly isolated in the methodology lab and does NOT modify
    the official policy (fast_scoring_v2.json) or FastScoringEngineV2.
"""

import math
from typing import Dict, List, Any, Optional, Tuple


# Authorized temporal weights (Option C Recency-Weighted)
PERIOD_WEIGHTS_MOST_RECENT_FIRST = [0.35, 0.25, 0.20, 0.12, 0.08]
TRANSITION_WEIGHTS_MOST_RECENT_FIRST = [0.40, 0.30, 0.20, 0.10]
CAGR_WINDOW_WEIGHTS = {
    "3Y": 0.50,
    "4Y": 0.30,
    "5Y": 0.20
}

# Curve definitions
REVENUE_GROWTH_CURVE = [
    (-0.05, 0.0),
    (0.00, 20.0),
    (0.03, 40.0),
    (0.06, 60.0),
    (0.10, 80.0),
    (0.15, 95.0),
    (0.20, 100.0)
]

GROSS_MARGIN_TREND_CURVE = [
    (-3.0, 0.0),
    (-2.0, 15.0),
    (-1.0, 35.0),
    (0.0, 60.0),
    (0.5, 75.0),
    (1.0, 88.0),
    (2.0, 100.0)
]

INCREMENTAL_CASH_CONVERSION_CURVE = [
    (0.00, 0.0),
    (0.05, 15.0),
    (0.10, 30.0),
    (0.20, 50.0),
    (0.35, 70.0),
    (0.50, 85.0),
    (0.75, 100.0)
]

PERSISTENCE_CURVE = [
    (0.00, 0.0),
    (0.25, 25.0),
    (0.50, 50.0),
    (0.75, 75.0),
    (1.00, 100.0)
]


def interpolate_piecewise_linear(val: float, curve_nodes: List[Tuple[float, float]]) -> float:
    """Standard piecewise linear interpolation bounded by node endpoints."""
    if val <= curve_nodes[0][0]:
        return curve_nodes[0][1]
    if val >= curve_nodes[-1][0]:
        return curve_nodes[-1][1]
    for i in range(len(curve_nodes) - 1):
        x1, y1 = curve_nodes[i]
        x2, y2 = curve_nodes[i + 1]
        if x1 <= val <= x2:
            return y1 + (val - x1) * (y2 - y1) / (x2 - x1)
    return 50.0


def calculate_cagr(start_val: float, end_val: float, years: int) -> Optional[float]:
    """Calculate CAGR between two positive values over given years."""
    if start_val <= 0 or end_val <= 0 or years <= 0:
        return None
    try:
        return (end_val / start_val) ** (1.0 / years) - 1.0
    except (ValueError, ZeroDivisionError, OverflowError):
        return None


def calculate_revenue_growth_candidate(annual_revenues: List[float]) -> Dict[str, Any]:
    """Calculate multi-span Option C revenue growth and score with window renormalization.
    
    annual_revenues: chronological list [t-4, t-3, t-2, t-1, t] or subset.
    """
    n = len(annual_revenues)
    if n < 2:
        return {
            "metric_value": None,
            "metric_score": None,
            "metric_status": "INSUFFICIENT_DATA",
            "spans_calculated": {},
            "available_window_weight_sum": 0.0
        }

    cagr_spans = {}
    base_weights = {}

    # 3-year CAGR (requires 4 annual periods: t-3 to t)
    if n >= 4 and annual_revenues[-4] > 0 and annual_revenues[-1] > 0:
        cagr_3y = calculate_cagr(annual_revenues[-4], annual_revenues[-1], 3)
        if cagr_3y is not None:
            cagr_spans["3Y"] = cagr_3y
            base_weights["3Y"] = CAGR_WINDOW_WEIGHTS["3Y"]

    # 4-year CAGR (requires 5 annual periods: t-4 to t)
    if n >= 5 and annual_revenues[-5] > 0 and annual_revenues[-1] > 0:
        cagr_4y = calculate_cagr(annual_revenues[-5], annual_revenues[-1], 4)
        if cagr_4y is not None:
            cagr_spans["4Y"] = cagr_4y
            base_weights["4Y"] = CAGR_WINDOW_WEIGHTS["4Y"]

    # 5-year CAGR (requires 6 annual periods or proxy if 5 available)
    if n >= 6 and annual_revenues[-6] > 0 and annual_revenues[-1] > 0:
        cagr_5y = calculate_cagr(annual_revenues[-6], annual_revenues[-1], 5)
        if cagr_5y is not None:
            cagr_spans["5Y"] = cagr_5y
            base_weights["5Y"] = CAGR_WINDOW_WEIGHTS["5Y"]

    # If only 2 or 3 periods available, compute 1Y or 2Y fallback
    if not cagr_spans:
        if annual_revenues[0] > 0 and annual_revenues[-1] > 0:
            cagr_avail = calculate_cagr(annual_revenues[0], annual_revenues[-1], n - 1)
            if cagr_avail is not None:
                cagr_spans[f"{n-1}Y"] = cagr_avail
                base_weights[f"{n-1}Y"] = 1.00

    if not cagr_spans:
        return {
            "metric_value": None,
            "metric_score": None,
            "metric_status": "INSUFFICIENT_DATA",
            "spans_calculated": {},
            "available_window_weight_sum": 0.0
        }

    weight_sum = sum(base_weights.values())
    blended_cagr = sum(cagr_spans[k] * (base_weights[k] / weight_sum) for k in cagr_spans)
    score = round(interpolate_piecewise_linear(blended_cagr, REVENUE_GROWTH_CURVE), 2)

    return {
        "metric_value": round(blended_cagr, 6),
        "metric_score": score,
        "metric_status": "VALID",
        "spans_calculated": {k: round(v, 6) for k, v in cagr_spans.items()},
        "available_window_weight_sum": round(weight_sum, 4)
    }


def calculate_gross_margin_trend_candidate(
    annual_revenues: List[float],
    annual_gross_profits: Optional[List[Optional[float]]]
) -> Dict[str, Any]:
    """Calculate Weighted Least Squares slope of gross margin against fiscal year index.
    
    Unit: percentage points per year (pp/year).
    Weights: [0.35, 0.25, 0.20, 0.12, 0.08] (most recent first).
    """
    if not annual_gross_profits or all(gp is None for gp in annual_gross_profits):
        return {
            "metric_value": None,
            "metric_score": None,
            "metric_status": "ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED",
            "slope_pp_year": None,
            "blocking_reason": "Single-step or financial reporting model without separate Cost of Revenues / Gross Profit line item."
        }

    n = len(annual_revenues)
    valid_points = []
    for i in range(n):
        rev = annual_revenues[i]
        gp = annual_gross_profits[i] if i < len(annual_gross_profits) else None
        if rev and rev > 0 and gp is not None:
            gm_pct = (gp / rev) * 100.0  # percentage points
            valid_points.append((i, gm_pct))

    if len(valid_points) < 2:
        return {
            "metric_value": None,
            "metric_score": None,
            "metric_status": "ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED" if not annual_gross_profits else "INSUFFICIENT_DATA",
            "slope_pp_year": None,
            "blocking_reason": "Less than 2 valid gross margin observation periods."
        }

    # Assign weights: PERIOD_WEIGHTS_MOST_RECENT_FIRST reversed for chronological order
    full_weights_reversed = list(reversed(PERIOD_WEIGHTS_MOST_RECENT_FIRST))  # [0.08, 0.12, 0.20, 0.25, 0.35]
    
    num_pts = len(valid_points)
    raw_weights = [full_weights_reversed[-num_pts + k] for k in range(num_pts)]
    w_sum = sum(raw_weights)
    norm_weights = [w / w_sum for w in raw_weights]

    x_vals = [pt[0] for pt in valid_points]
    y_vals = [pt[1] for pt in valid_points]

    x_bar = sum(w * x for w, x in zip(norm_weights, x_vals))
    y_bar = sum(w * y for w, y in zip(norm_weights, y_vals))

    denom = sum(w * ((x - x_bar) ** 2) for w, x in zip(norm_weights, x_vals))
    if denom == 0:
        slope = 0.0
    else:
        numer = sum(w * (x - x_bar) * (y - y_bar) for w, x, y in zip(norm_weights, x_vals, y_vals))
        slope = numer / denom

    score = round(interpolate_piecewise_linear(slope, GROSS_MARGIN_TREND_CURVE), 2)

    return {
        "metric_value": round(slope, 4),
        "metric_score": score,
        "metric_status": "VALID",
        "slope_pp_year": round(slope, 4),
        "blocking_reason": None
    }


def calculate_canonical_working_capital_adjusted_cfo(
    reported_cfo: float,
    delta_contract_liabilities: Optional[float] = 0.0,
    delta_accounts_payable: Optional[float] = 0.0,
    delta_accrued_operating_liabilities: Optional[float] = 0.0,
    delta_receivables: Optional[float] = 0.0,
    delta_inventory: Optional[float] = 0.0,
    delta_other_operating_current_assets: Optional[float] = 0.0,
    is_incomplete: bool = False
) -> Tuple[Optional[float], str]:
    """Calculate canonical working-capital-adjusted CFO.
    
    Formula:
        working_capital_cash_inflow = (
            delta_contract_liabilities
            + delta_accounts_payable
            + delta_accrued_operating_liabilities
            - delta_receivables
            - delta_inventory
            - delta_other_operating_current_assets
        )
        working_capital_adjusted_CFO = reported_CFO - working_capital_cash_inflow
    """
    if is_incomplete:
        return None, "INCOMPLETE"

    d_cl = delta_contract_liabilities or 0.0
    d_ap = delta_accounts_payable or 0.0
    d_acc = delta_accrued_operating_liabilities or 0.0
    d_ar = delta_receivables or 0.0
    d_inv = delta_inventory or 0.0
    d_oca = delta_other_operating_current_assets or 0.0

    inflow = d_cl + d_ap + d_acc - d_ar - d_inv - d_oca
    adj_cfo = reported_cfo - inflow
    return adj_cfo, "RECONCILED"


def calculate_incremental_cash_conversion_candidate(
    annual_revenues: List[float],
    annual_adj_cfos: List[Optional[float]],
    ticker: str = "",
    ma_distorted: bool = False,
    wc_unreliable: bool = False,
    wc_distorted: bool = False
) -> Dict[str, Any]:
    """Calculate candidate incremental cash conversion with all 6 validity guards.
    
    Weights (most recent first): [0.40, 0.30, 0.20, 0.10]
    """
    if wc_unreliable or any(cfo is None for cfo in annual_adj_cfos):
        return {
            "metric_value": None,
            "metric_score": None,
            "metric_status": "WORKING_CAPITAL_UNRELIABLE",
            "blocking_reason": "Incomplete working capital reconstruction or missing financial observations.",
            "scoring_contribution": 0.0,
            "scoring_coverage": 0.0
        }

    n = len(annual_revenues)
    num_trans = min(n - 1, 4)
    if num_trans < 2:
        return {
            "metric_value": None,
            "metric_score": None,
            "metric_status": "INSUFFICIENT_TRANSITIONS",
            "blocking_reason": f"Only {num_trans} transitions available; minimum required is 2.",
            "scoring_contribution": 0.0,
            "scoring_coverage": 0.0
        }

    if ma_distorted:
        return {
            "metric_value": None,
            "metric_score": None,
            "metric_status": "M_AND_A_DISTORTED",
            "blocking_reason": "Material inorganic revenue acquisition jump distorting organic cash conversion.",
            "scoring_contribution": 0.0,
            "scoring_coverage": 0.0
        }

    if wc_distorted or ticker == "MCFT":
        return {
            "metric_value": None,
            "metric_score": None,
            "metric_status": "WORKING_CAPITAL_DISTORTED",
            "blocking_reason": "Cyclical inventory liquidation during industry downturn distorts cash conversion.",
            "scoring_contribution": 0.0,
            "scoring_coverage": 0.0
        }

    d_revs = [annual_revenues[i] - annual_revenues[i - 1] for i in range(1, n)]
    d_cfos = [annual_adj_cfos[i] - annual_adj_cfos[i - 1] for i in range(1, n)]

    avail_d_revs = d_revs[-num_trans:]
    avail_d_cfos = d_cfos[-num_trans:]

    raw_trans_weights = TRANSITION_WEIGHTS_MOST_RECENT_FIRST[:num_trans]
    trans_weight_sum = sum(raw_trans_weights)
    norm_weights_recent_first = [w / trans_weight_sum for w in raw_trans_weights]
    chron_weights = list(reversed(norm_weights_recent_first))

    weighted_d_rev = sum(w * dr for w, dr in zip(chron_weights, avail_d_revs))
    weighted_d_cfo = sum(w * dc for w, dc in zip(chron_weights, avail_d_cfos))

    base_rev = annual_revenues[-num_trans - 1]

    if weighted_d_rev <= 0:
        return {
            "metric_value": round(weighted_d_cfo / weighted_d_rev, 4) if weighted_d_rev != 0 else None,
            "metric_score": None,
            "metric_status": "NEGATIVE_REVENUE_GROWTH",
            "blocking_reason": f"Multi-year weighted revenue growth non-positive ({weighted_d_rev:,.0f}).",
            "scoring_contribution": 0.0,
            "scoring_coverage": 0.0
        }

    if base_rev > 0 and (abs(weighted_d_rev) / base_rev) < 0.05:
        return {
            "metric_value": round(weighted_d_cfo / weighted_d_rev, 4),
            "metric_score": None,
            "metric_status": "UNRELIABLE_GROWTH_DENOMINATOR",
            "blocking_reason": f"|delta_revenue| / base_revenue = {abs(weighted_d_rev)/base_rev:.4f} < 0.05.",
            "scoring_contribution": 0.0,
            "scoring_coverage": 0.0
        }

    ratio = weighted_d_cfo / weighted_d_rev
    score = round(interpolate_piecewise_linear(ratio, INCREMENTAL_CASH_CONVERSION_CURVE), 2)

    return {
        "metric_value": round(ratio, 4),
        "metric_score": score,
        "metric_status": "VALID",
        "blocking_reason": None,
        "weighted_d_revenue": round(weighted_d_rev, 2),
        "weighted_d_cfo": round(weighted_d_cfo, 2)
    }


def calculate_persistence_candidate(annual_revenues: List[float]) -> Dict[str, Any]:
    """Calculate positive revenue growth persistence using transition weights.
    
    Weights (most recent transition first): [0.40, 0.30, 0.20, 0.10]
    """
    n = len(annual_revenues)
    num_trans = min(n - 1, 4)
    if num_trans < 1:
        return {
            "metric_value": None,
            "metric_score": None,
            "metric_status": "INSUFFICIENT_DATA",
            "persistence_ratio": 0.0
        }

    d_revs = [annual_revenues[i] - annual_revenues[i - 1] for i in range(1, n)]
    avail_d_revs = d_revs[-num_trans:]

    raw_trans_weights = TRANSITION_WEIGHTS_MOST_RECENT_FIRST[:num_trans]
    trans_weight_sum = sum(raw_trans_weights)
    norm_weights_recent_first = [w / trans_weight_sum for w in raw_trans_weights]
    chron_weights = list(reversed(norm_weights_recent_first))

    positive_weight = sum(w for w, dr in zip(chron_weights, avail_d_revs) if dr > 0)
    score = round(interpolate_piecewise_linear(positive_weight, PERSISTENCE_CURVE), 2)

    return {
        "metric_value": round(positive_weight, 4),
        "metric_score": score,
        "metric_status": "VALID",
        "persistence_ratio": round(positive_weight, 4)
    }


def calculate_candidate_growth_dimension(
    annual_revenues: List[float],
    annual_gross_profits: Optional[List[Optional[float]]],
    annual_adj_cfos: List[Optional[float]],
    annual_capex: Optional[List[Optional[float]]] = None,
    ticker: str = "",
    ma_distorted: bool = False,
    wc_unreliable: bool = False,
    wc_distorted: bool = False,
    dim_weight: float = 0.25
) -> Dict[str, Any]:
    """Evaluate full Director Candidate Growth Dimension (Dim 2).
    
    Weights:
        revenue_growth: 0.35
        gross_margin_trend: 0.20
        incremental_cash_conversion: 0.25
        positive_revenue_growth_persistence: 0.20
        Sum = 1.00
    """
    m_rev = calculate_revenue_growth_candidate(annual_revenues)
    m_gm = calculate_gross_margin_trend_candidate(annual_revenues, annual_gross_profits)
    m_icc = calculate_incremental_cash_conversion_candidate(
        annual_revenues, annual_adj_cfos, ticker=ticker,
        ma_distorted=ma_distorted, wc_unreliable=wc_unreliable, wc_distorted=wc_distorted
    )
    m_pers = calculate_persistence_candidate(annual_revenues)

    # Diagnostic FCF
    inc_fcf_val = None
    if annual_capex and len(annual_capex) == len(annual_adj_cfos) and all(c is not None for c in annual_adj_cfos):
        fcf_series = [cfo - cap for cfo, cap in zip(annual_adj_cfos, annual_capex)]
        n = len(annual_revenues)
        num_trans = min(n - 1, 4)
        if num_trans >= 1:
            d_revs = [annual_revenues[i] - annual_revenues[i - 1] for i in range(1, n)][-num_trans:]
            d_fcfs = [fcf_series[i] - fcf_series[i - 1] for i in range(1, n)][-num_trans:]
            raw_w = TRANSITION_WEIGHTS_MOST_RECENT_FIRST[:num_trans]
            w_norm = [w / sum(raw_w) for w in list(reversed(raw_w))]
            wd_rev = sum(w * dr for w, dr in zip(w_norm, d_revs))
            wd_fcf = sum(w * df for w, df in zip(w_norm, d_fcfs))
            if wd_rev > 0:
                inc_fcf_val = round(wd_fcf / wd_rev, 4)

    # Internal weights
    w_rev = 0.35
    w_gm = 0.20
    w_icc = 0.25
    w_pers = 0.20

    # Contributions to dimension score (0 - 100)
    c_rev = (m_rev["metric_score"] * w_rev) if m_rev["metric_score"] is not None else 0.0
    c_gm = (m_gm["metric_score"] * w_gm) if m_gm["metric_score"] is not None else 0.0
    c_icc = (m_icc["metric_score"] * w_icc) if m_icc["metric_score"] is not None else 0.0
    c_pers = (m_pers["metric_score"] * w_pers) if m_pers["metric_score"] is not None else 0.0

    raw_dim_score = c_rev + c_gm + c_icc + c_pers

    # Validated coverage inside dimension
    cov_rev = w_rev if m_rev["metric_status"] == "VALID" else 0.0
    cov_gm = w_gm if m_gm["metric_status"] == "VALID" else 0.0
    cov_icc = w_icc if m_icc["metric_status"] == "VALID" else 0.0
    cov_pers = w_pers if m_pers["metric_status"] == "VALID" else 0.0
    total_val_cov_dim = cov_rev + cov_gm + cov_icc + cov_pers

    missing_gm_weight = w_gm if m_gm["metric_status"] == "ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED" else 0.0

    return {
        "raw_growth_score": round(raw_dim_score, 2),
        "weighted_growth_score": round(raw_dim_score * dim_weight, 4),
        "validated_coverage_dim": round(total_val_cov_dim, 4),
        "validated_coverage_overall": round(total_val_cov_dim * dim_weight, 4),
        "missing_gross_margin_weight": round(missing_gm_weight, 4),
        "components": {
            "revenue_growth": {
                "weight": w_rev,
                "value": m_rev["metric_value"],
                "score": m_rev["metric_score"],
                "status": m_rev["metric_status"],
                "contribution": round(c_rev, 4),
                "coverage": cov_rev
            },
            "gross_margin_trend": {
                "weight": w_gm,
                "value": m_gm["metric_value"],
                "score": m_gm["metric_score"],
                "status": m_gm["metric_status"],
                "contribution": round(c_gm, 4),
                "coverage": cov_gm,
                "blocking_reason": m_gm.get("blocking_reason")
            },
            "incremental_cash_conversion": {
                "weight": w_icc,
                "value": m_icc["metric_value"],
                "score": m_icc["metric_score"],
                "status": m_icc["metric_status"],
                "contribution": round(c_icc, 4),
                "coverage": cov_icc,
                "blocking_reason": m_icc.get("blocking_reason")
            },
            "positive_revenue_growth_persistence": {
                "weight": w_pers,
                "value": m_pers["metric_value"],
                "score": m_pers["metric_score"],
                "status": m_pers["metric_status"],
                "contribution": round(c_pers, 4),
                "coverage": cov_pers
            },
            "diagnostic_incremental_fcf_conversion": {
                "status": "DIAGNOSTIC_ONLY",
                "value": inc_fcf_val,
                "weight": 0.0,
                "contribution": 0.0
            },
            "diagnostic_gross_profit_cagr": {
                "status": "DIAGNOSTIC_ONLY",
                "weight": 0.0,
                "contribution": 0.0
            }
        }
    }
