import math
import statistics
from typing import List, Tuple, Optional
from datetime import datetime, timezone

from src.engine.contracts.enums import (
    EconomicBehaviorClassEnum,
    ConfidenceEnum,
)
from src.engine.contracts.historical import (
    HistoricalFinancialSeries,
    HistoricalAnnualPeriod,
)
from src.engine.contracts.economic_behavior import EconomicBehaviorSignals

CYCLICAL_SIC_PREFIXES = ("10", "12", "13", "14", "28", "29", "33", "35", "3674", "37", "44", "49")

class EconomicBehaviorAnalyzer:
    def analyze(
        self,
        series: HistoricalFinancialSeries,
        sic: Optional[str] = None,
        run_id: str = "economic_behavior_run",
    ) -> EconomicBehaviorSignals:
        # Determine SIC prior
        sic_clean = str(sic or "").strip()
        is_sic_cyclical = any(sic_clean.startswith(p) for p in CYCLICAL_SIC_PREFIXES)
        cyclicality_prior = "CYCLICAL_PRIOR" if is_sic_cyclical else "DEFENSIVE_PRIOR"

        valid_periods: List[HistoricalAnnualPeriod] = [
            p for p in series.periods
            if p.operating_margin is not None and p.fcf_current_formula is not None and p.revenue is not None
        ]

        temporal_coverage = len(valid_periods)
        signals = EconomicBehaviorSignals(
            ticker=series.ticker,
            cik=series.cik,
            run_id=run_id,
            data_cutoff=series.data_cutoff,
            cyclicality_prior_sic=cyclicality_prior,
            temporal_coverage_years=temporal_coverage,
        )

        if temporal_coverage < 3:
            signals.behavior_class = EconomicBehaviorClassEnum.INSUFFICIENT_EVIDENCE
            signals.confidence = ConfidenceEnum.LOW
            signals.signals_summary.append(
                f"Historial insuficiente: solo {temporal_coverage} periodos válidos (< 3 mínimos requeridos)."
            )
            return signals

        # Extract series values
        revenues = [p.revenue.value for p in valid_periods]
        margins = [p.operating_margin for p in valid_periods]
        fcfs = [p.fcf_current_formula for p in valid_periods]
        years = [p.fiscal_year for p in valid_periods]

        # 1. Margin distribution
        margin_peak = max(margins)
        margin_trough = min(margins)
        margin_range = margin_peak - margin_trough
        margin_mean = statistics.mean(margins)
        margin_median = statistics.median(margins)
        margin_std = statistics.stdev(margins) if len(margins) > 1 else 0.0
        # Safe CV: avoid division by near-zero mean
        margin_cv = (margin_std / abs(margin_mean)) if abs(margin_mean) > 0.01 else (margin_std / 0.01)
        margin_abs_dev = statistics.mean(abs(m - margin_mean) for m in margins)

        signals.margin_peak = margin_peak
        signals.margin_trough = margin_trough
        signals.margin_peak_trough_range = margin_range
        signals.margin_mean = margin_mean
        signals.margin_median = margin_median
        signals.margin_std = margin_std
        signals.margin_cv = margin_cv
        signals.margin_abs_deviation = margin_abs_dev

        # 2. FCF dynamics & Sign Changes
        signals.fcf_min = min(fcfs)
        signals.fcf_max = max(fcfs)
        sign_changes = 0
        for i in range(1, len(fcfs)):
            if (fcfs[i] < 0 and fcfs[i-1] >= 0) or (fcfs[i] >= 0 and fcfs[i-1] < 0):
                sign_changes += 1
        signals.fcf_sign_changes = sign_changes

        # 3. Correlations
        signals.rev_margin_corr = self._safe_corr(revenues, margins)
        signals.rev_fcf_corr = self._safe_corr(revenues, fcfs)
        signals.margin_fcf_corr = self._safe_corr(margins, fcfs)

        # 4. Trend & Structural shifts
        slope, r2 = self._linear_regression(years, margins)
        signals.structural_trend_slope = slope
        signals.structural_trend_r2 = r2

        # 5. Mean reversion score (autocorrelation of margin changes)
        if len(margins) >= 4:
            margin_diffs = [margins[i] - margins[i-1] for i in range(1, len(margins))]
            prior_spreads = [margins[i-1] - margin_mean for i in range(1, len(margins))]
            reversion_slope, _ = self._linear_regression(prior_spreads, margin_diffs)
            signals.mean_reversion_score = reversion_slope # negative indicates mean reversion

        # 6. Check for structural shifts (transformational M&A or level jump)
        structural_shifts = []
        for i in range(1, len(valid_periods)):
            p_prev = valid_periods[i-1]
            p_curr = valid_periods[i]
            rev_change = (p_curr.revenue.value - p_prev.revenue.value) / p_prev.revenue.value
            if rev_change > 0.80:
                structural_shifts.append(
                    f"FY{p_curr.fiscal_year}: Revenue salto +{rev_change*100:.1f}% (Posible M&A transformacional)"
                )
            if p_curr.acquisitions_cash and p_prev.cfo and p_prev.cfo.value > 0:
                acq_ratio = abs(p_curr.acquisitions_cash.value) / p_prev.cfo.value
                if acq_ratio > 1.5:
                    structural_shifts.append(
                        f"FY{p_curr.fiscal_year}: Gasto en adquisiciones ({acq_ratio:.1f}x CFO) indica expansion inorganica masiva"
                    )
        signals.structural_shifts = structural_shifts

        # 7. Non-binary Classification Synthesis (Common across strategies)
        summary = []
        if structural_shifts and len(structural_shifts) >= 2:
            signals.behavior_class = EconomicBehaviorClassEnum.STRUCTURAL_CHANGE
            summary.append("Comportamiento dominado por cambios estructurales / fusiones transformacionales.")
        elif sign_changes >= 2 or (margin_range > 0.35 and is_sic_cyclical) or (margin_trough < -0.10 and margin_peak > 0.15):
            signals.behavior_class = EconomicBehaviorClassEnum.CYCLICAL
            summary.append(
                f"Comportamiento ciclico evidente: oscilacion de margen de {margin_range*100:.1f}% "
                f"y {sign_changes} cambios de signo en FCF."
            )
        elif all(f > 0 for f in fcfs) and margin_range < 0.15 and margin_mean > 0.15:
            signals.behavior_class = EconomicBehaviorClassEnum.STABLE
            summary.append("Comportamiento de alta estabilidad: margenes predecibles y generacion positiva continua de FCF.")
        elif margin_mean < 0 and margin_peak < 0.05:
            signals.behavior_class = EconomicBehaviorClassEnum.TURNAROUND
            summary.append("Comportamiento de reestructuracion / pre-rentabilidad (margenes promedio negativos).")
        else:
            signals.behavior_class = EconomicBehaviorClassEnum.VOLATILE_NON_CYCLICAL
            summary.append(
                f"Comportamiento volatil no ciclico: margen medio {margin_mean*100:.1f}%, dispersion {margin_std*100:.1f}%."
            )

        signals.signals_summary = summary
        signals.confidence = ConfidenceEnum.HIGH if temporal_coverage >= 5 else ConfidenceEnum.MEDIUM
        return signals

    def _safe_corr(self, x: List[float], y: List[float]) -> Optional[float]:
        if len(x) < 2 or len(y) < 2:
            return None
        sx = statistics.stdev(x)
        sy = statistics.stdev(y)
        if sx == 0 or sy == 0:
            return 0.0
        mx = statistics.mean(x)
        my = statistics.mean(y)
        cov = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y)) / (len(x) - 1)
        return cov / (sx * sy)

    def _linear_regression(self, x: List[float], y: List[float]) -> Tuple[float, float]:
        n = len(x)
        if n < 2:
            return 0.0, 0.0
        mx = statistics.mean(x)
        my = statistics.mean(y)
        denom = sum((xi - mx) ** 2 for xi in x)
        if denom == 0:
            return 0.0, 0.0
        slope = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y)) / denom
        inter = my - slope * mx
        y_pred = [slope * xi + inter for xi in x]
        ss_tot = sum((yi - my) ** 2 for yi in y)
        if ss_tot == 0:
            return slope, 1.0
        ss_res = sum((yi - yp) ** 2 for yi, yp in zip(y, y_pred))
        r2 = max(0.0, 1.0 - (ss_res / ss_tot))
        return slope, r2
