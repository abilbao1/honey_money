import logging
from typing import List, Tuple
from src.stage1.models import MetricsTTM, ScreeningResult, StrategyType, Candidate, GateStatus

logger = logging.getLogger(__name__)

class QualityScreener:
    def __init__(self):
        pass

    def evaluate(self, candidate: Candidate, metrics: MetricsTTM, strategy: StrategyType) -> ScreeningResult:
        from src.stage1.config.settings import settings
        res = ScreeningResult(
            candidate=candidate,
            metrics=metrics,
            passed_quality=True,
            passed_valuation=False
        )

        sic = candidate.sic_code if candidate.sic_code else ""
        is_bank = sic.startswith('60') or sic.startswith('61')
        is_insurance = sic.startswith('63') or sic.startswith('64')
        is_biotech = sic in ['2834', '2835', '2836'] and (metrics.revenue_ttm is None or metrics.revenue_ttm < 10_000_000)
        is_cyclical = sic.startswith('10') or sic.startswith('12') or sic.startswith('13') or sic.startswith('14') or sic.startswith('29') or sic.startswith('49')
        if is_cyclical:
            candidate.is_cyclical = True

        res.passed_fundamental_filter = True
        
        # 1. Market Cap Gate
        if metrics.market_cap is None or metrics.market_cap == 0.0:
            res.passed_fundamental_filter = False
            res.failure_type = "DATA_QUALITY"
            res.failure_reasons.append("Market Cap missing")
        else:
            if strategy == StrategyType.SMALL_CAP:
                if metrics.market_cap < 300_000_000:
                    res.passed_fundamental_filter = False
                    res.failure_type = "ECONOMIC"
                    res.failure_reasons.append(f"Market Cap < $300M")
                elif metrics.market_cap > 4_400_000_000:
                    res.passed_fundamental_filter = False
                    res.failure_type = "ECONOMIC"
                    res.failure_reasons.append(f"Market Cap > $4.4B")
                
                if 3_600_000_000 <= metrics.market_cap <= 4_400_000_000:
                    candidate.dual_zone_eligible = True
            elif strategy == StrategyType.MID_LARGE_CAP:
                if metrics.market_cap < settings.CAP_MID_LARGE_THRESHOLD:
                    res.passed_fundamental_filter = False
                    res.failure_type = "ECONOMIC"
                    res.failure_reasons.append(f"Market Cap < ${settings.CAP_MID_LARGE_THRESHOLD/1e9:.1f}B")

        # 2. Growth Gate
        if is_bank or is_insurance:
            if metrics.tbv_per_share_growth_yoy is None:
                res.passed_fundamental_filter = False
                res.failure_type = "DATA_QUALITY"
                res.failure_reasons.append("TBV Growth missing")
            elif metrics.tbv_per_share_growth_yoy <= 0.15:
                res.passed_fundamental_filter = False
                res.failure_type = "ECONOMIC"
                res.failure_reasons.append(f"TBV Growth <= 15% ({metrics.tbv_per_share_growth_yoy:.2%})")
        elif is_biotech:
            if metrics.rnd_growth_ttm_yoy is None:
                res.passed_fundamental_filter = False
                res.failure_type = "DATA_QUALITY"
                res.failure_reasons.append("R&D Growth missing (Biotech)")
            elif metrics.rnd_growth_ttm_yoy <= 0.0:
                res.passed_fundamental_filter = False
                res.failure_type = "ECONOMIC"
                res.failure_reasons.append("R&D Spend decreasing (Biotech)")
        elif is_cyclical:
            if metrics.normalized_ebitda is None or metrics.normalized_revenue is None or metrics.normalized_fcf is None:
                res.passed_fundamental_filter = False
                res.failure_type = "DATA_QUALITY"
                res.failure_reasons.append("Missing normalized multi-year metrics (Cyclical)")
            else:
                norm_rev = metrics.normalized_revenue
                if norm_rev <= 0:
                    res.passed_fundamental_filter = False
                    res.failure_type = "ECONOMIC"
                    res.failure_reasons.append("Normalized Revenue <= 0")
                else:
                    ebitda_margin = metrics.normalized_ebitda / norm_rev
                    fcf_margin = metrics.normalized_fcf / norm_rev
                    if ebitda_margin < 0.20 or fcf_margin < 0.05:
                        res.passed_fundamental_filter = False
                        res.failure_type = "ECONOMIC"
                        res.failure_reasons.append(f"Normalized margins too low: EBITDA {ebitda_margin:.1%}, FCF {fcf_margin:.1%}")
        else: # Standard
            if strategy == StrategyType.SMALL_CAP:
                if metrics.revenue_gate_status != GateStatus.PASS:
                    res.passed_fundamental_filter = False
                    if metrics.revenue_gate_status == GateStatus.FAIL_VALUE:
                        res.failure_type = "ECONOMIC"
                        res.failure_reasons.append("Revenue Growth TTM YoY <= 15%")
                    else:
                        res.failure_type = "DATA_QUALITY"
                        res.failure_reasons.append(f"Revenue Gate: {metrics.revenue_gate_status.name}")
            else:
                if metrics.revenue_growth_yoy is None or metrics.revenue_growth_yoy < settings.MID_LARGE_MIN_REV_GROWTH:
                    res.passed_fundamental_filter = False
                    res.failure_type = "ECONOMIC"
                    res.failure_reasons.append(f"Rev Growth < {settings.MID_LARGE_MIN_REV_GROWTH*100}%")
                if metrics.revenue_cagr_3y is None or metrics.revenue_cagr_3y < settings.MID_LARGE_MIN_REV_CAGR_3Y:
                    res.passed_fundamental_filter = False
                    res.failure_type = "ECONOMIC"
                    res.failure_reasons.append(f"Rev CAGR 3y < {settings.MID_LARGE_MIN_REV_CAGR_3Y*100}%")
                
        # 3. Dilution Gate
        if is_biotech:
            implied_price = metrics.market_cap / metrics.shares_outstanding_point_in_time if metrics.shares_outstanding_point_in_time else 0
            if metrics.financing_cash_per_new_share is None:
                res.passed_fundamental_filter = False
                res.failure_type = "DATA_QUALITY"
                res.failure_reasons.append("Financing cash / new shares missing (Biotech)")
            elif metrics.financing_cash_per_new_share < (implied_price * 0.25):
                res.passed_fundamental_filter = False
                res.failure_type = "ECONOMIC"
                res.failure_reasons.append("Highly destructive dilution (Biotech)")
        elif is_cyclical:
            pass 
        else:
            if strategy == StrategyType.SMALL_CAP:
                if metrics.dilution_gate_status != GateStatus.PASS:
                    res.passed_fundamental_filter = False
                    if metrics.dilution_gate_status == GateStatus.FAIL_VALUE:
                        res.failure_type = "ECONOMIC"
                        res.failure_reasons.append("Dilution TTM YoY >= 6%")
                    else:
                        res.failure_type = "DATA_QUALITY"
                        res.failure_reasons.append(f"Dilution Gate: {metrics.dilution_gate_status.name}")
            else:
                if metrics.diluted_shares_growth_yoy is None or metrics.diluted_shares_growth_yoy > settings.MID_LARGE_MAX_DILUTION:
                    res.passed_fundamental_filter = False
                    res.failure_type = "ECONOMIC"
                    res.failure_reasons.append(f"Dilution > {settings.MID_LARGE_MAX_DILUTION*100}%")
                
        # 4. Solvency / Quality Gate
        if is_bank:
            if metrics.efficiency_ratio_ttm is None:
                res.passed_fundamental_filter = False
                res.failure_type = "DATA_QUALITY"
                res.failure_reasons.append("Efficiency Ratio missing (Bank)")
            elif metrics.efficiency_ratio_ttm > 0.65:
                res.passed_fundamental_filter = False
                res.failure_type = "ECONOMIC"
                res.failure_reasons.append(f"Efficiency Ratio > 65% ({metrics.efficiency_ratio_ttm:.2%})")
                
            if metrics.provision_to_loans is None:
                res.passed_fundamental_filter = False
                res.failure_type = "DATA_QUALITY"
                res.failure_reasons.append("Provision/Loans missing (Bank)")
            elif metrics.provision_to_loans > 0.03: 
                res.passed_fundamental_filter = False
                res.failure_type = "ECONOMIC"
                res.failure_reasons.append("Provision / Loans > 3%")
        elif is_insurance:
            if metrics.combined_ratio_ttm is None:
                res.passed_fundamental_filter = False
                res.failure_type = "DATA_QUALITY"
                res.failure_reasons.append("Combined Ratio missing (Insurance)")
            elif metrics.combined_ratio_ttm >= 1.0:
                res.passed_fundamental_filter = False
                res.failure_type = "ECONOMIC"
                res.failure_reasons.append(f"Combined Ratio >= 100% ({metrics.combined_ratio_ttm:.2%})")
        elif is_cyclical:
            pass 
        else:
            if strategy == StrategyType.SMALL_CAP:
                if metrics.solvency_gate_status != GateStatus.PASS:
                    res.passed_fundamental_filter = False
                    if metrics.solvency_gate_status == GateStatus.FAIL_VALUE:
                        res.failure_type = "ECONOMIC"
                        if getattr(metrics, 'solvency_branch', '') == "EBITDA_POSITIVE":
                            res.failure_reasons.append("Net Debt / EBITDA >= 3.0x")
                        else:
                            res.failure_reasons.append("Cash Runway < 18 months")
                    else:
                        res.failure_type = "DATA_QUALITY"
                        res.failure_reasons.append(f"Solvency Gate: {metrics.solvency_gate_status.name}")
            else:
                if metrics.fcf_margin is None or metrics.fcf_margin < settings.MID_LARGE_MIN_FCF_MARGIN:
                    res.passed_fundamental_filter = False
                    res.failure_type = "ECONOMIC"
                    res.failure_reasons.append(f"FCF Margin < {settings.MID_LARGE_MIN_FCF_MARGIN*100}%")
                if metrics.roic_wacc_spread is None or metrics.roic_wacc_spread < settings.MID_LARGE_MIN_ROIC_WACC_SPREAD:
                    res.passed_fundamental_filter = False
                    res.failure_type = "ECONOMIC"
                    res.failure_reasons.append(f"ROIC-WACC Spread < {settings.MID_LARGE_MIN_ROIC_WACC_SPREAD*100}%")

        res.passed_quality = res.passed_fundamental_filter
        return res
