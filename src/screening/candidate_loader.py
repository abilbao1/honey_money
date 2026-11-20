import csv
import os
import json
import logging
import dataclasses
from typing import List, Dict, Any, Optional
import pyarrow as pa
import pyarrow.parquet as pq
from src.screening.models import ScreeningResult, StrategyType

logger = logging.getLogger(__name__)

ENRICHED_CANDIDATE_SCHEMA = pa.schema([
    ("ticker", pa.string()),
    ("company_name", pa.string()),
    ("cik", pa.string()),
    ("strategy_id", pa.string()),
    ("strategy_version", pa.string()),
    ("data_cutoff", pa.string()),
    ("sector", pa.string()),
    ("industry", pa.string()),
    ("exchange", pa.string()),
    ("quality_score", pa.float64()),
    ("valuation_score", pa.float64()),
    ("reasons_failed", pa.string()),
    ("data_warnings", pa.string()),
    ("sic", pa.string()),
    ("sic_description", pa.string()),
    ("primary_exchange", pa.string()),
    ("entity_type", pa.string()),
    ("current_price", pa.float64()),
    ("market_cap", pa.float64()),
    ("market_cap_internal", pa.float64()),
    ("enterprise_value_internal", pa.float64()),
    ("market_cap_reconciliation_status", pa.string()),
    ("issuer_total_shares", pa.float64()),
    ("issuer_market_cap", pa.float64()),
    ("classes_included", pa.string()),
    ("revenue_ttm", pa.float64()),
    ("revenue_ttm_status", pa.string()),
    ("revenue_latest_annual", pa.float64()),
    ("revenue_latest_annual_status", pa.string()),
    ("operating_income_ttm", pa.float64()),
    ("operating_income_ttm_status", pa.string()),
    ("operating_income_latest_annual", pa.float64()),
    ("operating_income_latest_annual_status", pa.string()),
    ("revenue_growth_yoy", pa.float64()),
    ("revenue_cagr_3y", pa.float64()),
    ("revenue_per_share_cagr_3y", pa.float64()),
    ("fcf_per_share_cagr_3y", pa.float64()),
    ("diluted_shares_cagr_3y", pa.float64()),
    ("gross_margin", pa.float64()),
    ("operating_margin", pa.float64()),
    ("fcf_margin", pa.float64()),
    ("roic", pa.float64()),
    ("net_debt_to_fcf", pa.float64()),
    ("cash_runway_months_average_negative_quarters", pa.float64()),
    ("sbc_as_pct_revenue", pa.float64()),
    ("trailing_pe_sec", pa.float64()),
    ("yf_forward_pe", pa.float64()),
    ("price_to_fcf_sec", pa.float64()),
    ("fcf_yield_sec", pa.float64()),
    ("ev_to_sales_sec", pa.float64()),
    ("ev_to_ebitda_sec", pa.float64()),
    ("consensus_revenue_growth_next_year", pa.float64()),
    ("consensus_eps_growth_next_year", pa.float64()),
    ("analyst_target_median_return", pa.float64()),
    ("analyst_target_median_return_status", pa.string()),
    ("analyst_target_dispersion", pa.float64()),
    ("analyst_target_dispersion_status", pa.string()),
    ("financial_flag_count", pa.int64()),
    ("accounting_flag_count", pa.int64()),
    ("valuation_data_coverage", pa.float64()),
    ("quantitative_baseline", pa.string()),
    ("validation_issues", pa.string()),
    ("validation_error_count", pa.int64()),
    ("validation_warning_count", pa.int64()),
    ("is_valid_for_analysis", pa.bool_()),
    ("enrichment_status", pa.string()),
    ("stage1_enrichment_status", pa.string()),
])


STAGE1_CANDIDATES_SCHEMA = pa.schema([
    ("ticker", pa.string()),
    ("company_name", pa.string()),
    ("cik", pa.string()),
    ("strategy_id", pa.string()),
    ("strategy_version", pa.string()),
    ("data_cutoff", pa.string()),
    ("run_id", pa.string()),
    ("passed_fundamental_filter", pa.bool_()),
    ("quality_score", pa.float64()),
    ("valuation_score", pa.float64()),
    ("reasons_failed", pa.string()),
    ("data_warnings", pa.string()),
    ("failure_type", pa.string()),
    ("failure_reasons", pa.string()),
    ("borderline_flags", pa.string()),
    ("selected_top_50", pa.bool_()),
    ("candidate_selection_status", pa.string()),
    ("market_cap", pa.float64()),
    ("current_price", pa.float64()),
    ("sector", pa.string()),
    ("industry", pa.string()),
    ("exchange", pa.string()),
    ("sic", pa.string()),
    ("sic_description", pa.string()),
    ("enterprise_value", pa.float64()),
    ("forward_pe", pa.float64()),
    ("peg_ratio", pa.float64()),
    ("revenue_growth_yoy", pa.float64()),
    ("revenue_cagr_3y", pa.float64()),
    ("roic", pa.float64()),
    ("wacc", pa.float64()),
    ("roic_wacc_spread", pa.float64()),
    ("fcf_margin", pa.float64()),
    ("fcf_share_cagr_3y", pa.float64()),
    ("diluted_shares_growth_yoy", pa.float64()),
    ("cash_runway_months", pa.float64()),
    ("adv_20d", pa.float64()),
    ("cohort", pa.string()),
    ("hvs_score", pa.float64()),
])

STAGE1_CANDIDATE_SCHEMA = STAGE1_CANDIDATES_SCHEMA

PRELIMINARY_METRICS_SCHEMA = pa.schema([
    ("cik", pa.string()),
    ("ticker", pa.string()),
    ("strategy_id", pa.string()),
    ("strategy_version", pa.string()),
    ("data_cutoff", pa.string()),
    ("metric_id", pa.string()),
    ("metric_value", pa.float64()),
    ("metric_status", pa.string()),
    ("source", pa.string()),
])

class CandidateLoader:
    def __init__(self, output_dir: str = "outputs"):
        self.output_dir = output_dir or "outputs"
        os.makedirs(self.output_dir, exist_ok=True)
        
    def _get_fieldnames(self, strategy: StrategyType) -> List[str]:
        if strategy == StrategyType.SMALL_CAP:
            return [
                # Identificación
                "ticker", "company_name", "cik", "sic_code", "sic_description", "strategy",
                "strategy_id", "strategy_version", "run_id",
                # Capitalización
                "price", "shares_outstanding_point_in_time", "shares_outstanding_source_tag", "shares_outstanding_date", "market_cap", "dual_zone_eligible",
                # Crecimiento
                "revenue_ttm", "revenue_ttm_prior", "revenue_growth_ttm_yoy", "revenue_quarters_current_count", "revenue_quarters_prior_count", "revenue_gate_status", "revenue_data_confidence",
                # Dilución
                "diluted_shares_ttm", "diluted_shares_ttm_prior", "dilution_ttm_yoy", "dilution_quarters_current_count", "dilution_quarters_prior_count", "dilution_gate_status", "dilution_data_confidence",
                # Solvencia
                "ebitda_ttm", "total_financial_debt", "debt_assumed_zero", "debt_assumption_reason", "cash_and_equivalents", "short_term_investments", "net_debt", "net_debt_to_ebitda", "average_quarterly_burn", "valid_burn_quarters", "cash_runway_months", "solvency_branch", "solvency_gate_status", "debt_data_confidence", "runway_data_confidence",
                # Liquidez
                "adv_20d", "liquidity_alert",
                # Calidad de datos
                "data_confidence", "missing_fields", "insufficient_history_fields", "inconsistent_fields", "calculation_warnings", "source_tags",
                # Valoración
                "enterprise_value", "ev_clamped", "cohort", "cohort_borderline", "hvs_score", "ev_sales", "ev_ebitda", "ev_fcf", "ev_gross_profit", "forward_pe", "peg", "primary_valuation_metric", "primary_valuation_value", "valuation_metrics_available", "valuation_score", "valuation_confidence", "valuation_rank",
                # Resultado
                "passed_fundamental_filter", "failure_type", "failure_reasons", "borderline_flags", "selected_top_50"
            ]
        else:
            return [
                "ticker", "company_name", "market_cap", "dual_zone_eligible", "strategy_id", "strategy_version", "run_id",
                "sector", "industry", "exchange",
                "quality_score", "valuation_score",
                "revenue_growth_yoy", "revenue_cagr_3y", "roic", "wacc", "roic_wacc_spread", 
                "fcf_margin", "fcf_share_cagr_3y", "is_turnaround", "diluted_shares_growth_yoy",
                "cash_runway_months", "adv_20d", "forward_pe", "peg_ratio", "p_fcf", "p_s", "trailing_pe",
                "reasons_failed", "data_warnings"
            ]
            
    def _format_row(self, r: ScreeningResult, strategy: StrategyType) -> dict:
        m = r.metrics
        c = r.candidate
        
        if strategy == StrategyType.SMALL_CAP:
            return {
                "ticker": c.ticker,
                "company_name": c.company_name,
                "cik": c.cik,
                "sic_code": c.sic_code,
                "sic_description": c.sic_description,
                "strategy": strategy.value,
                "strategy_id": r.strategy_id or c.strategy_id,
                "strategy_version": r.strategy_version or c.strategy_version,
                "run_id": r.run_id or c.run_id,
                
                "price": m.price,
                "shares_outstanding_point_in_time": m.shares_outstanding_point_in_time,
                "shares_outstanding_source_tag": m.shares_outstanding_source_tag,
                "shares_outstanding_date": m.shares_outstanding_date,
                "market_cap": (
                    None
                    if getattr(m, "market_cap_reconciliation_status", "") == "INSUFFICIENT_MULTI_CLASS_DATA"
                    else m.market_cap
                ),
                "dual_zone_eligible": c.dual_zone_eligible,
                
                "revenue_ttm": m.revenue_ttm,
                "revenue_ttm_prior": m.revenue_ttm_prior,
                "revenue_growth_ttm_yoy": m.revenue_growth_ttm_yoy,
                "revenue_quarters_current_count": m.revenue_quarters_current_count,
                "revenue_quarters_prior_count": m.revenue_quarters_prior_count,
                "revenue_gate_status": m.revenue_gate_status.name,
                "revenue_data_confidence": m.revenue_data_confidence.name,
                
                "diluted_shares_ttm": m.diluted_shares_ttm,
                "diluted_shares_ttm_prior": m.diluted_shares_ttm_prior,
                "dilution_ttm_yoy": m.dilution_ttm_yoy,
                "dilution_quarters_current_count": m.dilution_quarters_current_count,
                "dilution_quarters_prior_count": m.dilution_quarters_prior_count,
                "dilution_gate_status": m.dilution_gate_status.name,
                "dilution_data_confidence": m.dilution_data_confidence.name,
                
                "ebitda_ttm": m.ebitda_ttm,
                "total_financial_debt": m.total_financial_debt,
                "debt_assumed_zero": m.debt_assumed_zero,
                "debt_assumption_reason": m.debt_assumption_reason,
                "cash_and_equivalents": m.cash_and_equivalents,
                "short_term_investments": m.short_term_investments,
                "net_debt": m.net_debt,
                "net_debt_to_ebitda": m.net_debt_to_ebitda,
                "average_quarterly_burn": m.average_quarterly_burn,
                "valid_burn_quarters": m.valid_burn_quarters,
                "cash_runway_months": m.cash_runway_months,
                "solvency_branch": m.solvency_branch,
                "solvency_gate_status": m.solvency_gate_status.name,
                "debt_data_confidence": m.debt_data_confidence.name,
                "runway_data_confidence": m.runway_data_confidence.name,
                
                "adv_20d": m.adv_20d,
                "liquidity_alert": m.liquidity_alert,
                
                "data_confidence": m.data_confidence.name,
                "missing_fields": " | ".join(m.missing_fields),
                "insufficient_history_fields": " | ".join(m.insufficient_history_fields),
                "inconsistent_fields": " | ".join(m.inconsistent_fields),
                "calculation_warnings": " | ".join(m.calculation_warnings),
                "source_tags": " | ".join(m.source_tags),
                
                "enterprise_value": r.enterprise_value,
                "ev_clamped": r.ev_clamped,
                "cohort": r.cohort,
                "cohort_borderline": r.cohort_borderline,
                "hvs_score": r.hvs_score,
                "ev_sales": r.ev_sales,
                "ev_ebitda": r.ev_ebitda,
                "ev_fcf": r.ev_fcf,
                "ev_gross_profit": r.ev_gross_profit,
                "forward_pe": r.forward_pe,
                "peg": r.peg_ratio,
                "primary_valuation_metric": r.primary_valuation_metric,
                "primary_valuation_value": r.primary_valuation_value,
                "valuation_metrics_available": " | ".join(r.valuation_metrics_available),
                "valuation_score": r.valuation_score,
                "valuation_confidence": r.valuation_confidence.name,
                "valuation_rank": r.valuation_rank,
                
                "passed_fundamental_filter": r.passed_fundamental_filter,
                "failure_type": r.failure_type,
                "failure_reasons": " | ".join(r.failure_reasons),
                "borderline_flags": " | ".join(r.borderline_flags),
                "selected_top_50": r.selected_top_50
            }
        else:
            return {
                "ticker": c.ticker, "company_name": c.company_name, "cik": c.cik,
                "price": m.price,
                "price_effective_at": getattr(c, 'price_effective_at', '') or getattr(m, 'price_effective_at', ''),
                "market_cap": (
                    None
                    if getattr(m, "market_cap_reconciliation_status", "") == "INSUFFICIENT_MULTI_CLASS_DATA"
                    else m.market_cap
                ),
                "market_cap_effective_at": getattr(c, 'market_cap_effective_at', '') or getattr(m, 'market_cap_effective_at', ''),
                "strategy_id": r.strategy_id or c.strategy_id,
                "strategy_version": r.strategy_version or c.strategy_version,
                "run_id": r.run_id or c.run_id,
                "dual_zone_eligible": c.dual_zone_eligible,
                "sector": c.sector, "industry": c.industry, "exchange": c.exchange,
                "quality_score": round(r.quality_score, 2), "valuation_score": round(r.valuation_score, 2),
                "revenue_growth_yoy": m.revenue_growth_yoy, "revenue_cagr_3y": m.revenue_cagr_3y,
                "roic": m.roic, "wacc": m.wacc, "roic_wacc_spread": m.roic_wacc_spread,
                "fcf_margin": m.fcf_margin, "fcf_share_cagr_3y": m.fcf_share_cagr_3y,
                "is_turnaround": m.is_turnaround, "diluted_shares_growth_yoy": m.diluted_shares_growth_yoy,
                "cash_runway_months": m.cash_runway_months, "adv_20d": m.adv_20d,
                "forward_pe": r.forward_pe, "peg_ratio": r.peg_ratio, "p_fcf": r.p_fcf,
                "p_s": r.p_s, "trailing_pe": r.trailing_pe,
                "reasons_failed": " | ".join(r.reasons_failed),
                "data_warnings": " | ".join(r.data_warnings)
            }

    def _resolve_strat_type(self, strategy: str) -> StrategyType:
        strat_lower = strategy.lower()
        if any(k in strat_lower for k in ('mid-large', 'mid_large', 'compounder', 'dividend')):
            return StrategyType.MID_LARGE_CAP
        return StrategyType.SMALL_CAP

    def save_stage1_candidates(
        self,
        results: List[ScreeningResult],
        strategy: str,
        data_cutoff: str = "",
        output_dir: Optional[str] = None,
    ) -> str:
        """Saves all Stage 1 screened candidates to candidates_stage1.parquet and
        candidates_stage1_{strategy}.parquet using explicit STAGE1_CANDIDATES_SCHEMA.
        """
        target_dir = output_dir or self.output_dir
        os.makedirs(target_dir, exist_ok=True)
        canonical_path = os.path.join(target_dir, "candidates_stage1.parquet")
        strategy_path = os.path.join(target_dir, f"candidates_stage1_{strategy}.parquet")

        rows = []
        for r in results:
            c = r.candidate
            m = r.metrics

            def _to_json_str(val):
                if val is None:
                    return "[]"
                if isinstance(val, (list, tuple, set)):
                    return json.dumps(list(val))
                return str(val)

            reasons_failed_str = _to_json_str(r.reasons_failed if r.reasons_failed else r.failure_reasons)
            data_warnings_str = _to_json_str(r.data_warnings if r.data_warnings else m.calculation_warnings)
            failure_reasons_str = _to_json_str(r.failure_reasons)
            borderline_flags_str = _to_json_str(r.borderline_flags)

            row = {
                "ticker": str(c.ticker) if c.ticker else "",
                "company_name": str(c.company_name) if c.company_name else "",
                "cik": str(c.cik).zfill(10) if c.cik else "",
                "strategy_id": str(r.strategy_id or c.strategy_id or strategy),
                "strategy_version": str(r.strategy_version or c.strategy_version or "1.0.0"),
                "data_cutoff": str(data_cutoff or getattr(c, "data_cutoff", "") or ""),
                "run_id": str(r.run_id or c.run_id or ""),
                "passed_fundamental_filter": bool(r.passed_fundamental_filter),
                "quality_score": float(r.quality_score) if r.quality_score is not None else 0.0,
                "valuation_score": float(r.valuation_score) if r.valuation_score is not None else 0.0,
                "reasons_failed": reasons_failed_str,
                "data_warnings": data_warnings_str,
                "failure_type": str(r.failure_type or ""),
                "failure_reasons": failure_reasons_str,
                "borderline_flags": borderline_flags_str,
                "selected_top_50": bool(r.selected_top_50),
                "candidate_selection_status": str(r.candidate_selection_status or ""),
                "market_cap": (
                    None
                    if getattr(m, "market_cap_reconciliation_status", "") == "INSUFFICIENT_MULTI_CLASS_DATA"
                    else (float(c.market_cap) if c.market_cap is not None else (float(m.market_cap) if m.market_cap is not None else None))
                ),
                "current_price": float(m.price) if m.price is not None else None,
                "sector": str(c.sector or ""),
                "industry": str(c.industry or ""),
                "exchange": str(c.exchange or ""),
                "sic": str(c.sic_code or "") if c.sic_code else None,
                "sic_description": str(c.sic_description or "") if c.sic_description else None,
                "enterprise_value": float(r.enterprise_value) if r.enterprise_value is not None else None,
                "forward_pe": float(r.forward_pe) if r.forward_pe is not None else None,
                "peg_ratio": float(r.peg_ratio) if r.peg_ratio is not None else None,
                "revenue_growth_yoy": float(m.revenue_growth_yoy) if m.revenue_growth_yoy is not None else (float(m.revenue_growth_ttm_yoy) if m.revenue_growth_ttm_yoy is not None else None),
                "revenue_cagr_3y": float(m.revenue_cagr_3y) if m.revenue_cagr_3y is not None else None,
                "roic": float(m.roic) if m.roic is not None else None,
                "wacc": float(m.wacc) if m.wacc is not None else None,
                "roic_wacc_spread": float(m.roic_wacc_spread) if m.roic_wacc_spread is not None else None,
                "fcf_margin": float(m.fcf_margin) if m.fcf_margin is not None else None,
                "fcf_share_cagr_3y": float(m.fcf_share_cagr_3y) if m.fcf_share_cagr_3y is not None else None,
                "diluted_shares_growth_yoy": float(m.diluted_shares_growth_yoy) if m.diluted_shares_growth_yoy is not None else (float(m.dilution_ttm_yoy) if m.dilution_ttm_yoy is not None else None),
                "cash_runway_months": float(m.cash_runway_months) if m.cash_runway_months is not None else None,
                "adv_20d": float(m.adv_20d) if m.adv_20d is not None else None,
                "cohort": str(r.cohort or ""),
                "hvs_score": float(r.hvs_score) if r.hvs_score is not None else 0.0,
            }
            rows.append(row)

        table = pa.Table.from_pylist(rows, schema=STAGE1_CANDIDATES_SCHEMA)
        pq.write_table(table, canonical_path, compression="SNAPPY")
        pq.write_table(table, strategy_path, compression="SNAPPY")
        logger.info(f"Saved {len(rows)} Stage 1 candidates to {canonical_path} and {strategy_path}")
        return canonical_path

    def save_candidates(self, results: List[ScreeningResult], strategy: str, data_cutoff: str = "", output_dir: Optional[str] = None):
        self.save_stage1_candidates(results, strategy, data_cutoff=data_cutoff, output_dir=output_dir)
        target_dir = output_dir or self.output_dir
        filename = f"candidates_{strategy}.parquet"
        path = os.path.join(target_dir, filename)
        
        strat = self._resolve_strat_type(strategy)
        
        rows = []
        for r in results:
            if strat == StrategyType.SMALL_CAP and not r.selected_top_50:
                continue
            rows.append(self._format_row(r, strat))
            
        if rows:
            import pandas as pd
            df = pd.DataFrame(rows)
            df.to_parquet(path, index=False)
        logger.info(f"Saved selected candidates to {path}")
        
    def save_borderline(self, results: List[ScreeningResult], strategy: str):
        filename = f"borderline_{strategy}.parquet"
        path = os.path.join(self.output_dir, filename)
        
        strat = self._resolve_strat_type(strategy)
        
        rows = []
        for r in results:
            rows.append(self._format_row(r, strat))
            
        if rows:
            import pandas as pd
            df = pd.DataFrame(rows)
            df.to_parquet(path, index=False)
        logger.info(f"Saved borderline candidates to {path}")

    def save_enriched_candidates(self, enriched: list, strategy: str, data_cutoff: str = ""):
        if not enriched: return
        
        filename = f"candidates_enriched_{strategy}.parquet"
        path = os.path.join(self.output_dir, filename)
        
        rows = []
        for r in enriched:
            d = dataclasses.asdict(r)
            if 'quantitative_baseline' in d and isinstance(d['quantitative_baseline'], (dict, list)):
                d['quantitative_baseline'] = json.dumps(d['quantitative_baseline'])
            if 'validation_issues' in d and isinstance(d['validation_issues'], list):
                d['validation_issues'] = json.dumps(d['validation_issues'])
            if not d.get('enrichment_status'):
                d['enrichment_status'] = "VALID" if d.get('is_valid_for_analysis', True) else "FAILED"
            raw_s1 = getattr(r, "stage1_enrichment_status", None) or d.get("stage1_enrichment_status")
            if raw_s1 in ("DEGRADED", "FAILED"):
                s1_status = raw_s1
            else:
                is_val = getattr(r, "is_valid_for_analysis", None)
                if is_val is None:
                    is_val = d.get("is_valid_for_analysis", True)
                s1_status = "SUCCESS" if bool(is_val) else "FAILED"
            d["stage1_enrichment_status"] = s1_status
            if data_cutoff and not d.get('data_cutoff'):
                d['data_cutoff'] = data_cutoff
            if 'market_cap' not in d or d['market_cap'] is None:
                d['market_cap'] = d.get('market_cap_internal')

            # Ensure all schema keys present and typed properly
            row_dict = {}
            for field in ENRICHED_CANDIDATE_SCHEMA:
                val = d.get(field.name)
                if val is not None:
                    if pa.types.is_floating(field.type):
                        try:
                            val = float(val)
                        except (ValueError, TypeError):
                            val = None
                    elif pa.types.is_integer(field.type):
                        try:
                            val = int(val)
                        except (ValueError, TypeError):
                            val = None
                    elif pa.types.is_boolean(field.type):
                        val = bool(val)
                    elif pa.types.is_string(field.type):
                        val = str(val)
                row_dict[field.name] = val
            rows.append(row_dict)
                
        table = pa.Table.from_pylist(rows, schema=ENRICHED_CANDIDATE_SCHEMA)
        pq.write_table(table, path, compression="SNAPPY")
        logger.info(f"Saved enriched candidates to {path} using explicit PyArrow schema (0 null types)")
        
        # Save secondary normalized table: candidate_preliminary_metrics.parquet
        self.save_candidate_preliminary_metrics(enriched, strategy, data_cutoff=data_cutoff)

    def save_candidate_preliminary_metrics(self, enriched: list, strategy: str, data_cutoff: str = ""):
        if not enriched: return
        filename = "candidate_preliminary_metrics.parquet"
        path = os.path.join(self.output_dir, filename)
        
        metric_fields = [
            ("market_cap", "SEC_EDGAR_MARKET_CAP"),
            ("revenue_ttm", "SEC_EDGAR_TTM_CALCULATED"),
            ("revenue_latest_annual", "SEC_EDGAR_ANNUAL_REPORTED"),
            ("operating_income_ttm", "SEC_EDGAR_TTM_CALCULATED"),
            ("operating_income_latest_annual", "SEC_EDGAR_ANNUAL_REPORTED"),
            ("revenue_cagr_3y", "SEC_EDGAR_TTM_CALCULATED"),
            ("fcf_margin", "SEC_EDGAR_TTM_CALCULATED"),
            ("roic", "SEC_EDGAR_TTM_CALCULATED"),
            ("revenue_growth_yoy", "SEC_EDGAR_TTM_CALCULATED"),
            ("net_debt_to_fcf", "SEC_EDGAR_TTM_CALCULATED"),
            ("cash_runway_months_average_negative_quarters", "SEC_EDGAR_TTM_CALCULATED"),
            ("analyst_target_median_return", "YAHOO_FINANCE"),
            ("analyst_target_dispersion", "YAHOO_FINANCE"),
            ("trailing_pe_sec", "YAHOO_FINANCE"),
            ("yf_forward_pe", "YAHOO_FINANCE"),
        ]
        
        metric_rows = []
        for r in enriched:
            cik = str(getattr(r, 'cik', '')).zfill(10)
            ticker = getattr(r, 'ticker', '')
            strat_id = getattr(r, 'strategy_id', strategy)
            strat_ver = getattr(r, 'strategy_version', '1.0.0')
            cutoff = data_cutoff or getattr(r, 'data_cutoff', '')
            
            for m_id, m_src in metric_fields:
                val = getattr(r, m_id, None)
                explicit_status = getattr(r, f"{m_id}_status", None)
                if explicit_status and isinstance(explicit_status, str) and explicit_status.strip():
                    m_status = explicit_status.strip()
                elif val is None:
                    m_status = "MISSING"
                else:
                    m_status = "CALCULATED" if "CALCULATED" in m_src else "REPORTED"
                
                try:
                    f_val = float(val) if val is not None else None
                except (ValueError, TypeError):
                    f_val = None
                    
                metric_rows.append({
                    "cik": cik,
                    "ticker": ticker,
                    "strategy_id": strat_id,
                    "strategy_version": strat_ver,
                    "data_cutoff": cutoff,
                    "metric_id": m_id,
                    "metric_value": f_val,
                    "metric_status": m_status,
                    "source": m_src
                })
                
        table = pa.Table.from_pylist(metric_rows, schema=PRELIMINARY_METRICS_SCHEMA)
        pq.write_table(table, path, compression="SNAPPY")
        logger.info(f"Saved candidate preliminary metrics ({len(metric_rows)} rows) to {path}")
