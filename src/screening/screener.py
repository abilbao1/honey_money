import logging
from typing import List, Optional, Tuple
from src.screening.models import ScreeningResult, StrategyType

logger = logging.getLogger(__name__)

class ValuationScreener:
    def __init__(self):
        pass

    def evaluate(self, result: ScreeningResult, market_data: dict, strategy: StrategyType) -> ScreeningResult:
        # Legacy hook, not used anymore
        return result
        
    def score_candidates(self, results: List[ScreeningResult], market_data_dict: dict, ranking: dict) -> List[ScreeningResult]:
        """Harmonized Valuation Score (HVS); weights and thresholds: valuation_ranking of the strategy."""
        wa, wb = ranking["cohort_a_weights"], ranking["cohort_b_weights"]
        w_base, w_fwd = ranking["base_weight_with_forward_yield"], ranking["forward_yield_weight"]
        # 1. Prerequisito: EV with clamp
        for r in results:
            m = r.metrics
            
            # Reinsert into general pool: Replace TTM with Normalized if Cyclical
            if getattr(r.candidate, 'is_cyclical', False):
                if m.normalized_ebitda is not None:
                    m.ebitda_ttm = m.normalized_ebitda
                if m.normalized_fcf is not None:
                    m.ttm_fcf = m.normalized_fcf
            ticker = r.candidate.ticker
            md = market_data_dict.get(ticker, {})
            
            # Forward PE from market data if available
            r.forward_pe = md.get('forwardPE')
            
            net_debt = m.net_debt if m.net_debt is not None else 0.0
            m_cap = float(m.market_cap) if (m.market_cap is not None and m.market_cap > 0) else 0.0
            raw_ev = m_cap + net_debt
            min_ev = m_cap * ranking["min_ev_to_market_cap"]
            
            if raw_ev < min_ev:
                r.enterprise_value = min_ev
                r.ev_clamped = True
            else:
                r.enterprise_value = raw_ev
                r.ev_clamped = False
                
            ev = r.enterprise_value
            if ev <= 0: ev = 1.0 # fallback
            
            # 2. Segmentación en cohortes
            if m.ebitda_ttm is not None and m.ebitda_ttm > 0:
                r.cohort = "A"
            else:
                r.cohort = "B"
                
            # Cohort borderline
            rev_ttm = m.revenue_ttm if m.revenue_ttm else 0.0
            if rev_ttm > 0 and m.ebitda_ttm is not None:
                if abs(m.ebitda_ttm) / rev_ttm < ranking["borderline_ebitda_margin"]:
                    r.cohort_borderline = True
                    
            # 3. Métricas por cohorte (Yields)
            fcf_ttm = m.ttm_fcf if m.ttm_fcf else 0.0
            r.fcf_yield = max(0.0, fcf_ttm / ev)
            
            ebitda_ttm = m.ebitda_ttm if m.ebitda_ttm else 0.0
            r.ebitda_yield = ebitda_ttm / ev
            
            if m.gross_profit_ttm is not None:
                r.gp_yield = m.gross_profit_ttm / ev
            else:
                r.gp_yield = None
            
            rev_growth = m.revenue_growth_ttm_yoy if m.revenue_growth_ttm_yoy else 0.0
            r.growth_adj_sales_yield = (rev_ttm * (1 + rev_growth)) / ev
            
            if r.forward_pe and r.forward_pe > 0:
                r.forward_yield = 1.0 / r.forward_pe
            else:
                r.forward_yield = None
                
        # 4. Percentiles
        cohort_A = [r for r in results if r.cohort == "A"]
        cohort_B = [r for r in results if r.cohort == "B"]
        
        def assign_percentiles(group, metric_attr, dest_attr):
            N = len(group)
            if N == 0: return
            if N == 1:
                setattr(group[0], dest_attr, 100.0)
                return
            
            # Sort ascending so highest yield gets highest rank
            sorted_group = sorted(group, key=lambda x: getattr(x, metric_attr) if getattr(x, metric_attr) is not None else -999999)
            
            for i, item in enumerate(sorted_group):
                if getattr(item, metric_attr) is None:
                    setattr(item, dest_attr, 0.0) # None gets 0
                else:
                    P = (i) / (N - 1) * 100.0
                    setattr(item, dest_attr, P)
                    
        def assign_subset_percentiles(group, metric_attr, dest_attr):
            valid_group = [x for x in group if getattr(x, metric_attr) is not None]
            N = len(valid_group)
            if N == 0:
                for x in group: setattr(x, dest_attr, None)
                return
            if N == 1:
                setattr(valid_group[0], dest_attr, 100.0)
                for x in group:
                    if getattr(x, metric_attr) is None: setattr(x, dest_attr, None)
                return
                
            sorted_group = sorted(valid_group, key=lambda x: getattr(x, metric_attr))
            for i, item in enumerate(sorted_group):
                P = (i) / (N - 1) * 100.0
                setattr(item, dest_attr, P)
                
            for x in group:
                if getattr(x, metric_attr) is None: setattr(x, dest_attr, None)

        # Temp attrs for percentiles
        assign_percentiles(cohort_A, 'fcf_yield', '_p_fcf_yield')
        assign_percentiles(cohort_A, 'ebitda_yield', '_p_ebitda_yield')
        assign_subset_percentiles(cohort_A, 'gp_yield', '_p_gp_yield')
        assign_subset_percentiles(cohort_A, 'forward_yield', '_p_forward_yield')
        
        assign_subset_percentiles(cohort_B, 'gp_yield', '_p_gp_yield')
        assign_percentiles(cohort_B, 'growth_adj_sales_yield', '_p_growth_adj_sales_yield')
        assign_subset_percentiles(cohort_B, 'forward_yield', '_p_forward_yield')
        
        # 5 & 6. Base Score & Forward Yield Modulator
        for r in cohort_A:
            if r._p_gp_yield is not None:
                vs_base = wa["fcf_yield"] * r._p_fcf_yield + wa["ebitda_yield"] * r._p_ebitda_yield + wa["gp_yield"] * r._p_gp_yield
            else:
                # Without gross profit its weight goes to FCF and EBITDA in proportion
                fcf_w = wa["fcf_yield"] / (wa["fcf_yield"] + wa["ebitda_yield"])
                ebitda_w = wa["ebitda_yield"] / (wa["fcf_yield"] + wa["ebitda_yield"])
                vs_base = fcf_w * r._p_fcf_yield + ebitda_w * r._p_ebitda_yield
                
            if r._p_forward_yield is not None:
                r.hvs_score = w_base * vs_base + w_fwd * r._p_forward_yield
            else:
                r.hvs_score = vs_base
            r.valuation_score = r.hvs_score
                
        for r in cohort_B:
            if r._p_gp_yield is not None:
                vs_base = wb["gp_yield"] * r._p_gp_yield + wb["growth_adj_sales_yield"] * r._p_growth_adj_sales_yield
            else:
                # Redistribute 60% weight entirely to growth adj sales yield
                vs_base = 1.0 * r._p_growth_adj_sales_yield
                
            if r._p_forward_yield is not None:
                r.hvs_score = w_base * vs_base + w_fwd * r._p_forward_yield
            else:
                r.hvs_score = vs_base
            r.valuation_score = r.hvs_score
            
        # Clean temp attrs
        for r in results:
            for attr in ['_p_fcf_yield', '_p_ebitda_yield', '_p_gp_yield', '_p_growth_adj_sales_yield', '_p_forward_yield']:
                if hasattr(r, attr):
                    delattr(r, attr)
                    
        # 7. Sort by HVS descending
        results.sort(key=lambda x: x.hvs_score, reverse=True)
        
        for i, r in enumerate(results):
            r.valuation_rank = i + 1
            r.selected_top_50 = True
            r.candidate_selection_status = 'SELECTED'
                
        return results

    def select_top_candidates(
        self,
        results: List[ScreeningResult],
        max_candidates: Optional[int] = None,
    ) -> Tuple[List[ScreeningResult], List[ScreeningResult]]:
        return select_top_candidates(results, max_candidates=max_candidates)


def select_top_candidates(
    results: List[ScreeningResult],
    max_candidates: Optional[int] = None,
) -> Tuple[List[ScreeningResult], List[ScreeningResult]]:
    """
    Selects top candidates passing fundamental filter.
    Canonical sorting rule mandated by Project Governance :
      1. Must pass fundamental filter (passed_fundamental_filter == True)
      2. Primary sort: market_cap DESCENDING
      3. Final tie-breaker: CIK ASCENDING (deterministic, invariant to input order)
      4. Selection count: min(len(passing), max_candidates) if max_candidates is not None else len(passing)
    
    Returns (selected_candidates, unselected_candidates).
    Candidates selected have selected_top_50 = True and candidate_selection_status = 'SELECTED'.
    Passing candidates beyond max_candidates have selected_top_50 = False and candidate_selection_status = 'EXCLUDED_RANK_LIMIT'.
    Excluded candidates have selected_top_50 = False and retain EXCLUDED_INSUFFICIENT_DATA / EXCLUDED_ECONOMIC.
    """
    passing = [r for r in results if r.passed_fundamental_filter]
    excluded = [r for r in results if not r.passed_fundamental_filter]

    # Deterministic canonical sort: market_cap DESCENDING, CIK ASCENDING
    def _sort_key(r: ScreeningResult):
        mcap = r.metrics.market_cap if (r.metrics and r.metrics.market_cap is not None) else 0.0
        cik_str = str(r.candidate.cik if (r.candidate and r.candidate.cik) else "").zfill(10)
        return (-mcap, cik_str)

    passing_sorted = sorted(passing, key=_sort_key)
    
    if max_candidates is None:
        selected = list(passing_sorted)
        leftover_passing = []
    else:
        selected_count = min(len(passing_sorted), max_candidates)
        selected = passing_sorted[:selected_count]
        leftover_passing = passing_sorted[selected_count:]

    for idx, r in enumerate(selected):
        r.selected_top_50 = True
        r.candidate_selection_status = "SELECTED"
        r.valuation_rank = idx + 1

    for r in leftover_passing:
        r.selected_top_50 = False
        r.candidate_selection_status = "EXCLUDED_RANK_LIMIT"

    for r in excluded:
        r.selected_top_50 = False
        if not r.candidate_selection_status:
            r.candidate_selection_status = (
                "EXCLUDED_INSUFFICIENT_DATA" if r.failure_type == "DATA_QUALITY" else "EXCLUDED_ECONOMIC"
            )

    unselected = leftover_passing + excluded
    return selected, unselected
