
import math
import json
from functools import lru_cache
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Tuple
from src.screening.models import ScreeningResult
from src.screening.metrics import calculate_strict_ttm, resolve_ttm_and_annual_flow
from src.screening.historical_exporter import HistoricalExporter
from src.screening.fast_metrics import calculate_fast_metrics

@dataclass
class EnrichedCandidate:
    # --- Identificators ---
    ticker: str
    company_name: str
    cik: str

    # --- Lineage (propagated from Phase 1 run) ---
    strategy_id: str = ""
    strategy_version: str = ""
    data_cutoff: str = ""   # ISO-8601 date. For real-time runs = analysis_date. For backtests = explicit cutoff passed via CLI.

    # --- Strategy / Core ---
    sector: str = ""
    industry: str = ""
    exchange: str = ""
    quality_score: float = 0.0
    valuation_score: float = 0.0
    reasons_failed: str = ""
    data_warnings: str = ""

    
    sic: Optional[str] = None
    sic_description: Optional[str] = None
    primary_exchange: Optional[str] = None
    entity_type: Optional[str] = None

    # --- Mandatory Flow Financial Fields ---
    revenue_ttm: Optional[float] = None
    revenue_ttm_status: str = "INSUFFICIENT_DATA"
    revenue_latest_annual: Optional[float] = None
    revenue_latest_annual_status: str = "INSUFFICIENT_DATA"
    operating_income_ttm: Optional[float] = None
    operating_income_ttm_status: str = "INSUFFICIENT_DATA"
    operating_income_latest_annual: Optional[float] = None
    operating_income_latest_annual_status: str = "INSUFFICIENT_DATA"
    revenue_growth_yoy: Optional[float] = None
    
    # --- Quantitative Ranking Columns (Flat) ---
    current_price: Optional[float] = None
    market_cap: Optional[float] = None
    market_cap_internal: Optional[float] = None
    enterprise_value_internal: Optional[float] = None
    market_cap_reconciliation_status: str = "NOT_POINT_IN_TIME_VERIFIED"
    issuer_total_shares: Optional[float] = None
    issuer_market_cap: Optional[float] = None
    classes_included: str = "[]"
    
    revenue_cagr_3y: Optional[float] = None
    revenue_per_share_cagr_3y: Optional[float] = None
    fcf_per_share_cagr_3y: Optional[float] = None
    diluted_shares_cagr_3y: Optional[float] = None
    
    gross_margin: Optional[float] = None
    operating_margin: Optional[float] = None
    fcf_margin: Optional[float] = None
    roic: Optional[float] = None
    
    net_debt_to_fcf: Optional[float] = None
    cash_runway_months_average_negative_quarters: Optional[float] = None
    sbc_as_pct_revenue: Optional[float] = None
    
    trailing_pe_sec: Optional[float] = None
    yf_forward_pe: Optional[float] = None
    price_to_fcf_sec: Optional[float] = None
    fcf_yield_sec: Optional[float] = None
    ev_to_sales_sec: Optional[float] = None
    ev_to_ebitda_sec: Optional[float] = None
    
    consensus_revenue_growth_next_year: Optional[float] = None
    consensus_eps_growth_next_year: Optional[float] = None
    analyst_target_median_return: Optional[float] = None
    analyst_target_median_return_status: str = "MISSING"
    analyst_target_dispersion: Optional[float] = None
    analyst_target_dispersion_status: str = "MISSING"
    
    financial_flag_count: int = 0
    accounting_flag_count: int = 0
    valuation_data_coverage: float = 0.0
    
    # --- Deep Quantitative Nested Audit ---
    quantitative_baseline: Dict[str, Any] = field(default_factory=dict)
    
    # --- Validation ---
    validation_issues: list = field(default_factory=list)
    validation_error_count: int = 0
    validation_warning_count: int = 0
    is_valid_for_analysis: bool = True
    enrichment_status: Optional[str] = None
    stage1_enrichment_status: str = "SUCCESS"


def safe_div(a, b):
    if a is None or not b or b == 0: return None
    return a / b

def cagr(start_val, end_val, years):
    if not start_val or not end_val or start_val <= 0 or end_val <= 0 or years <= 0: return None
    return (end_val / start_val) ** (1/years) - 1.0

def yf_status(val):
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return {"value": None, "status": "MISSING", "source": "YAHOO_FINANCE"}
    return {"value": val, "status": "MARKET_SOURCE", "source": "YAHOO_FINANCE"}

@lru_cache(maxsize=1)
def _enrichment_config() -> dict:
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "config" / "enrichment.json"
    return json.loads(path.read_text(encoding="utf-8"))


def calc_trend_stability(values: list):
    # values ordered chronologically T-4, T-3, T-2, T-1, T0
    valid = [v for v in values if v is not None]
    if len(valid) < 3:
        return {"current_level": values[-1] if values else None, "status": "INSUFFICIENT_HISTORY"}
    
    curr = valid[-1]
    avg3 = sum(valid[-3:]) / 3
    avg5 = sum(valid) / len(valid) if len(valid) >= 5 else None
    
    chg3 = curr - valid[-3] if len(valid) >= 3 else None
    
    # simple OLS
    n = len(valid)
    x = list(range(n))
    x_mean = sum(x) / n
    y_mean = sum(valid) / n
    numerator = sum((xi - x_mean) * (yi - y_mean) for xi, yi in zip(x, valid))
    denominator = sum((xi - x_mean)**2 for xi in x)
    slope = numerator / denominator if denominator != 0 else 0
    
    # volatility
    vol = math.sqrt(sum((y - y_mean)**2 for y in valid) / (n - 1)) if n > 1 else 0
    vol3 = math.sqrt(sum((y - sum(valid[-3:])/3)**2 for y in valid[-3:]) / 2) if len(valid) >= 3 else 0
    
    tr = _enrichment_config()["trend"]
    status = "STABLE"
    if slope > tr["improving_min_slope"]: status = "IMPROVING"
    if slope < tr["declining_max_slope"]: status = "DECLINING"
    if vol3 > abs(y_mean) * tr["volatile_min_relative_volatility"]: status = "VOLATILE"
    
    return {
        "current_level": curr,
        "average_3y": avg3,
        "average_5y": avg5,
        "change_3y": chg3,
        "trend_slope": slope,
        "volatility_3y": vol3,
        "volatility_5y": vol if len(valid) >= 5 else None,
        "trend_status": status
    }


def solve_reverse_dcf(ev, rev_t0, fcf_margin, wacc, terminal_growth, years):
    if ev is None or ev <= 0 or rev_t0 is None or rev_t0 <= 0 or fcf_margin is None or fcf_margin <= 0 or wacc is None or wacc <= terminal_growth:
        return None
    
    low, high = -0.5, 1.5
    for _ in range(50):
        mid = (low + high) / 2.0
        pv_fcf = 0
        current_rev = rev_t0
        for y in range(1, years + 1):
            current_rev *= (1 + mid)
            fcf = current_rev * fcf_margin
            pv_fcf += fcf / ((1 + wacc) ** y)
        
        tv = (current_rev * fcf_margin * (1 + terminal_growth)) / (wacc - terminal_growth)
        pv_tv = tv / ((1 + wacc) ** years)
        
        if (pv_fcf + pv_tv) > ev:
            high = mid
        else:
            low = mid
            
    return (low + high) / 2.0

def calculate_downside_shock(implied_cagr, rev_t0, fcf_margin, wacc, ev, net_debt, shares_out, terminal_growth, years, growth_shock):
    if implied_cagr is None or not ev or ev <= 0 or wacc is None or wacc <= terminal_growth: return None
    shocked_cagr = implied_cagr - growth_shock
    
    pv_fcf = 0
    current_rev = rev_t0
    for y in range(1, years + 1):
        current_rev *= (1 + shocked_cagr)
        fcf = current_rev * fcf_margin
        pv_fcf += fcf / ((1 + wacc) ** y)
        
    tv = (current_rev * fcf_margin * (1 + terminal_growth)) / (wacc - terminal_growth)
    pv_tv = tv / ((1 + wacc) ** years)
    
    shocked_ev = pv_fcf + pv_tv
    
    if shares_out and shares_out > 0:
        current_price = (ev - net_debt) / shares_out
        shocked_price = (shocked_ev - net_debt) / shares_out
        return (shocked_price / current_price) - 1.0 if current_price > 0 else None
    else:
        return (shocked_ev / ev) - 1.0

def enrich_candidate(
    res: ScreeningResult,
    sec_data: dict,
    yf_data: dict,
    macro: Optional[dict] = None,
    sub_data: Optional[dict] = None,
    strategy_id: str = "",
    strategy_version: str = "",
    data_cutoff: str = "",
    macro_data: Optional[dict] = None,
) -> EnrichedCandidate:

    if macro is None and macro_data is not None:
        macro = macro_data
    if macro is None:
        macro = {}
    if sub_data is None:
        sub_data = {}

    m = res.metrics
    annual = sec_data.get('annual', {})
    quarterly = sec_data.get('quarterly', {})
    
    from src.screening.foreign_issuer_support import filter_concept_to_canonical_unit
    _unit_cache: Dict[str, Tuple[List[dict], List[dict], bool]] = {}

    def _get_filtered_pair(concept: str) -> Tuple[List[dict], List[dict], bool]:
        if concept in _unit_cache:
            return _unit_cache[concept]
        raw_q = quarterly.get(concept, [])
        raw_a = annual.get(concept, [])
        if concept.startswith("shares_") or concept == "stock_split_ratio":
            res_pair = (raw_q, raw_a, False)
        elif raw_q or raw_a:
            fc = filter_concept_to_canonical_unit(raw_q, raw_a, data_cutoff=data_cutoff)
            res_pair = (fc["filtered_quarterly"], fc["filtered_annual"], bool(fc["unit_conflict"]))
        else:
            res_pair = (raw_q, raw_a, False)
        _unit_cache[concept] = res_pair
        return res_pair

    def get_q(concept):
        fq, _, conflict = _get_filtered_pair(concept)
        return [] if conflict else fq

    def get_a(concept):
        _, fa, conflict = _get_filtered_pair(concept)
        return [] if conflict else fa

    def ttm_offset(concept, years, is_average=False):
        val, q_cnt, _ = calculate_strict_ttm(get_q(concept), is_average=is_average, offset_years=years)
        return val if q_cnt == 4 else None

    e = EnrichedCandidate(
        ticker=res.candidate.ticker,
        company_name=res.candidate.company_name,
        cik=res.candidate.cik,
        sector=res.candidate.sector if hasattr(res.candidate, 'sector') else sub_data.get('sic_description', ''),
        industry=res.candidate.industry if hasattr(res.candidate, 'industry') else '',
        exchange=res.candidate.exchange if hasattr(res.candidate, 'exchange') else sub_data.get('primary_exchange', ''),
        quality_score=res.quality_score,
        valuation_score=res.valuation_score,
        reasons_failed="|".join(getattr(r, "name", str(r)) for r in res.reasons_failed),
        data_warnings="|".join(res.data_warnings)
    )

    # Lineage
    e.strategy_id = strategy_id
    e.strategy_version = strategy_version
    e.data_cutoff = data_cutoff

    # Identificators
    e.sic = sub_data.get('sic')
    e.sic_description = sub_data.get('sic_description')
    e.primary_exchange = sub_data.get('primary_exchange')
    e.entity_type = sub_data.get('entity_type')

    # Detect sector_type for sector_classification (used later in baseline)
    sic_str = str(e.sic or "")
    from src.screening.strategy_loader import sector_profiles
    _prof = sector_profiles()
    _is_bank = sic_str.startswith(tuple(_prof["BANK"]["sic_prefixes"]))
    _is_insurance = sic_str.startswith(tuple(_prof["INSURANCE"]["sic_prefixes"]))
    _is_cyclical = sic_str.startswith(tuple(_prof["CYCLICAL"]["sic_prefixes"]))
    _is_biotech = sic_str in _prof["BIOTECH"]["sic_codes"] and bool(m.revenue_ttm and m.revenue_ttm < _prof["BIOTECH"]["max_revenue_ttm_usd"])
    if _is_bank:
        _sector_type = "BANK"
    elif _is_insurance:
        _sector_type = "INSURANCE"
    elif _is_cyclical:
        _sector_type = "CYCLICAL"
    elif _is_biotech:
        _sector_type = "BIOTECH"
    else:
        _sector_type = "STANDARD"

    # Resolve flow metrics (TTM and latest annual) using raw facts so unresolved conflicts stay explicit
    rev_flow = resolve_ttm_and_annual_flow(quarterly.get('revenue', []), annual.get('revenue', []), data_cutoff=data_cutoff)
    op_flow = resolve_ttm_and_annual_flow(quarterly.get('operating_income', []), annual.get('operating_income', []), data_cutoff=data_cutoff)

    ttm_flow_inputs = {
        "revenue_ttm": rev_flow["ttm_value"],
        "revenue_ttm_status": rev_flow["ttm_status"],
        "revenue_latest_annual": rev_flow["latest_annual_value"],
        "revenue_latest_annual_status": rev_flow["latest_annual_status"],
        "operating_income_ttm": op_flow["ttm_value"],
        "operating_income_ttm_status": op_flow["ttm_status"],
        "operating_income_latest_annual": op_flow["latest_annual_value"],
        "operating_income_latest_annual_status": op_flow["latest_annual_status"],
    }

    # If sec_data is empty (not annual and not quarterly) but m has values (e.g. synthetic MetricsTTM passed in a unit test)
    if not annual and not quarterly:
        if getattr(m, "revenue_ttm", None) is not None:
            ttm_flow_inputs["revenue_ttm"] = m.revenue_ttm
            ttm_flow_inputs["revenue_ttm_status"] = getattr(m, "revenue_ttm_status", "VALID_REPORTED")
        if getattr(m, "revenue_latest_annual", None) is not None:
            ttm_flow_inputs["revenue_latest_annual"] = m.revenue_latest_annual
            ttm_flow_inputs["revenue_latest_annual_status"] = getattr(m, "revenue_latest_annual_status", "VALID_REPORTED")
        if getattr(m, "operating_income_ttm", None) is not None:
            ttm_flow_inputs["operating_income_ttm"] = m.operating_income_ttm
            ttm_flow_inputs["operating_income_ttm_status"] = getattr(m, "operating_income_ttm_status", "VALID_REPORTED")
        if getattr(m, "operating_income_latest_annual", None) is not None:
            ttm_flow_inputs["operating_income_latest_annual"] = m.operating_income_latest_annual
            ttm_flow_inputs["operating_income_latest_annual_status"] = getattr(m, "operating_income_latest_annual_status", "VALID_REPORTED")

    # Canonical flow: HistoricalFinancialSeriesContract -> FastMetricPack -> EnrichedCandidate
    if annual:
        exporter = HistoricalExporter()
        contract, _, _ = exporter.export_series(
            ticker=res.candidate.ticker,
            cik=res.candidate.cik,
            sec_raw_facts=sec_data,
            upstream_run_id=getattr(res.candidate, "run_id", "stage1") or "stage1",
            data_cutoff=data_cutoff or "2026-09-04T00:00:00Z",
            persist_to_disk=False,
        )
        metric_pack = calculate_fast_metrics(
            ticker=res.candidate.ticker,
            cik=res.candidate.cik,
            legal_name=res.candidate.company_name,
            financial_series=contract,
            data_cutoff=data_cutoff or "2026-09-04T00:00:00Z",
            strategy=strategy_id or "MID_LARGE_CAP_V1",
            ttm_flow_inputs=ttm_flow_inputs,
        )
    else:
        metric_pack = calculate_fast_metrics(
            ticker=res.candidate.ticker,
            cik=res.candidate.cik,
            legal_name=res.candidate.company_name,
            financial_series={"annual_periods": []},
            data_cutoff=data_cutoff or "2026-09-04T00:00:00Z",
            strategy=strategy_id or "MID_LARGE_CAP_V1",
            ttm_flow_inputs=ttm_flow_inputs,
        )

    e.revenue_ttm = metric_pack.metrics["revenue_ttm"].value
    e.revenue_ttm_status = metric_pack.metrics["revenue_ttm"].availability_status
    e.revenue_latest_annual = metric_pack.metrics["revenue_latest_annual"].value
    e.revenue_latest_annual_status = metric_pack.metrics["revenue_latest_annual"].availability_status
    e.operating_income_ttm = metric_pack.metrics["operating_income_ttm"].value
    e.operating_income_ttm_status = metric_pack.metrics["operating_income_ttm"].availability_status
    e.operating_income_latest_annual = metric_pack.metrics["operating_income_latest_annual"].value
    e.operating_income_latest_annual_status = metric_pack.metrics["operating_income_latest_annual"].availability_status

    # Core SEC Metrics
    rev_T0 = e.revenue_ttm
    rev_T1 = ttm_offset('revenue', 1)
    rev_T3 = ttm_offset('revenue', 3)
    rev_T5 = ttm_offset('revenue', 5)

    if rev_T0 is not None and rev_T1 is not None and rev_T1 > 0:
        e.revenue_growth_yoy = (rev_T0 / rev_T1) - 1.0
    elif getattr(m, "revenue_growth_ttm_yoy", None) is not None:
        e.revenue_growth_yoy = m.revenue_growth_ttm_yoy
    else:
        e.revenue_growth_yoy = None
    
    fcf_T0 = m.ttm_fcf

    def fcf_offset(years):
        cfo = ttm_offset('operating_cash_flow', years)
        capex = ttm_offset('capex', years)
        if cfo is None or capex is None: return None
        return cfo - abs(capex)

    fcf_T1 = fcf_offset(1)
    fcf_T3 = fcf_offset(3)

    
    cfo_T0 = ttm_offset('operating_cash_flow', 0)
    cfo_T1 = ttm_offset('operating_cash_flow', 1)
    cfo_T3 = ttm_offset('operating_cash_flow', 3)
    
    ebit_T0 = ttm_offset('operating_income', 0)
    ebit_T3 = ttm_offset('operating_income', 3)
    
    shares_T0 = m.diluted_shares_ttm
    shares_T1 = ttm_offset('shares_diluted_weighted_avg', 1, is_average=True)
    shares_T3 = ttm_offset('shares_diluted_weighted_avg', 3, is_average=True)
    
    # Computations
    e.revenue_cagr_3y = cagr(rev_T3, rev_T0, 3)
    
    rev_ps_T0 = safe_div(rev_T0, shares_T0)
    rev_ps_T3 = safe_div(rev_T3, shares_T3)
    e.revenue_per_share_cagr_3y = cagr(rev_ps_T3, rev_ps_T0, 3)
    
    fcf_ps_T0 = safe_div(fcf_T0, shares_T0)
    fcf_ps_T3 = safe_div(fcf_T3, shares_T3)
    e.fcf_per_share_cagr_3y = cagr(fcf_ps_T3, fcf_ps_T0, 3)
    
    e.diluted_shares_cagr_3y = cagr(shares_T3, shares_T0, 3)
    
    e.gross_margin = safe_div(m.gross_profit_ttm, rev_T0) if hasattr(m, 'gross_profit_ttm') else None
    e.operating_margin = safe_div(ebit_T0, rev_T0)
    e.fcf_margin = m.fcf_margin
    e.roic = m.roic
    
    cash = getattr(m, 'cash_and_equivalents', None)
    debt_assumed_zero = getattr(m, 'debt_assumed_zero', False)
    raw_debt = getattr(m, 'total_financial_debt', None)
    if debt_assumed_zero:
        debt = None
    else:
        debt = raw_debt

    net_debt = (debt - cash) if (debt is not None and cash is not None) else None
    e.net_debt_to_fcf = safe_div(net_debt, fcf_T0) if (net_debt is not None and net_debt > 0 and fcf_T0 is not None and fcf_T0 > 0) else None
    
    # Rename runway
    
    fcf_runway_cfo, _, _ = calculate_strict_ttm(get_q('operating_cash_flow'), is_average=True)
    fcf_runway_capex, _, _ = calculate_strict_ttm(get_q('capex'), is_average=True)
    fcf_runway = (fcf_runway_cfo - abs(fcf_runway_capex)) if (fcf_runway_cfo is not None and fcf_runway_capex is not None) else None

    if fcf_runway is not None and fcf_runway < 0:
        monthly_burn = abs(fcf_runway) / 12.0
        e.cash_runway_months_average_negative_quarters = (cash / monthly_burn) if (cash is not None and monthly_burn > 0) else None
    else:
        e.cash_runway_months_average_negative_quarters = None
        
    # Missing SBC stays missing (None); only an explicitly reported zero yields 0.0.
    sbc = calculate_strict_ttm(get_q('stock_based_compensation'))[0]
    e.sbc_as_pct_revenue = safe_div(sbc, rev_T0)
    
    # Valuation Trailing
    fast_info = yf_data.get('fast_info', {})
    info = yf_data.get('info', {})
    
    # Prefer point-in-time price and market cap from screening metrics
    m_price = getattr(m, 'price', None)
    fi_price = fast_info.get('lastPrice')
    in_price = info.get('currentPrice')
    e.current_price = m_price if (m_price is not None and m_price > 0) else (fi_price if (fi_price is not None and fi_price > 0) else in_price)
    pit_sh = getattr(m, 'shares_outstanding_point_in_time', None)
    shares_out = pit_sh if (pit_sh is not None and pit_sh > 0) else (shares_T0 if (shares_T0 is not None and shares_T0 > 0) else None)
    e.market_cap = getattr(m, 'market_cap', None) or getattr(res.candidate, 'market_cap', None)

    # Determine capitalization and multi-class structure
    from src.screening.multiclass_capitalization import resolve_issuer_capitalization

    if annual or quarterly:
        cap_res = resolve_issuer_capitalization(
            canonical_issuer_key=sec_data.get("canonical_issuer_key", "") or res.candidate.cik,
            canonical_security_key=res.candidate.ticker,
            classes_included=yf_data.get("classes_included") or sec_data.get("classes_included") or getattr(m, "classes_included", None) or [res.candidate.ticker],
            class_shares=yf_data.get("class_shares") or sec_data.get("class_shares") or getattr(m, "class_shares", None),
            class_prices=yf_data.get("class_prices") or getattr(m, "class_prices", None),
            unlisted_convertible_classes=yf_data.get("unlisted_convertible_classes"),
            point_in_time_share_facts=get_q('shares_outstanding_point_in_time') + get_q('shares_outstanding') + get_a('shares_outstanding_point_in_time') + get_a('shares_outstanding'),
            basic_weighted_avg_share_facts=get_q('shares_basic_weighted_avg') + get_a('shares_basic_weighted_avg'),
            diluted_weighted_avg_share_facts=get_q('shares_diluted_weighted_avg') + get_a('shares_diluted_weighted_avg'),
            primary_price=e.current_price,
            primary_price_effective_at=getattr(m, 'price_effective_at', '') or getattr(res.candidate, 'price_effective_at', ''),
            primary_price_source=getattr(m, 'price_source', 'MARKET_DATA'),
            data_cutoff=data_cutoff,
        )
    else:
        m_status = getattr(m, "market_cap_reconciliation_status", "NOT_POINT_IN_TIME_VERIFIED")
        m_classes = getattr(m, "classes_included", None) or yf_data.get("classes_included") or [res.candidate.ticker]
        m_shares = getattr(m, "class_shares", None) or yf_data.get("class_shares") or {}
        m_prices = getattr(m, "class_prices", None) or yf_data.get("class_prices") or {}
        m_total_shares = getattr(m, "issuer_total_shares", None) or (shares_out if (shares_out is not None and shares_out > 0) else None)
        m_issuer_cap = getattr(m, "issuer_market_cap", None)

        if m_status == "NOT_POINT_IN_TIME_VERIFIED" and e.current_price is not None and e.current_price > 0 and shares_out is not None and shares_out > 0:
            m_status = "RECONCILED_SINGLE_CLASS"
            m_issuer_cap = float(e.current_price) * float(shares_out)

        cap_res = {
            "canonical_issuer_key": getattr(m, "canonical_issuer_key", "") or res.candidate.cik,
            "canonical_security_key": getattr(m, "canonical_security_key", "") or res.candidate.ticker,
            "classes_included": m_classes,
            "is_multi_class": len(m_classes) > 1 or m_status in ("RECONCILED_MULTI_CLASS_SUM", "INSUFFICIENT_MULTI_CLASS_DATA"),
            "class_shares": m_shares,
            "class_prices": m_prices,
            "issuer_total_shares": m_total_shares,
            "issuer_market_cap": m_issuer_cap,
            "market_cap_reconciliation_status": m_status,
        }

    e.market_cap_reconciliation_status = cap_res["market_cap_reconciliation_status"]
    e.issuer_total_shares = cap_res["issuer_total_shares"]
    e.issuer_market_cap = cap_res["issuer_market_cap"]
    e.classes_included = json.dumps(cap_res["classes_included"])

    if e.market_cap_reconciliation_status in ("INSUFFICIENT_MULTI_CLASS_DATA", "STALE_OR_MISSING_POINT_IN_TIME_SHARES"):
        e.market_cap = None
        e.market_cap_internal = None
        e.enterprise_value_internal = None
    elif e.market_cap_reconciliation_status == "RECONCILED_MULTI_CLASS_SUM":
        e.market_cap_internal = e.issuer_market_cap
        e.enterprise_value_internal = (e.market_cap_internal + net_debt) if (e.market_cap_internal is not None and net_debt is not None) else None
        if e.market_cap_internal is not None and e.market_cap_internal > 0:
            e.trailing_pe_sec = safe_div(e.market_cap_internal, m.ttm_net_income)
            e.price_to_fcf_sec = safe_div(e.market_cap_internal, fcf_T0)
            e.fcf_yield_sec = safe_div(fcf_T0, e.market_cap_internal)
            e.ev_to_sales_sec = safe_div(e.enterprise_value_internal, rev_T0) if e.enterprise_value_internal is not None else None
            e.ev_to_ebitda_sec = safe_div(e.enterprise_value_internal, m.ebitda_ttm) if e.enterprise_value_internal is not None else None
    else:
        if e.current_price is not None and e.current_price > 0 and shares_out is not None and shares_out > 0:
            e.market_cap_internal = e.issuer_market_cap if e.issuer_market_cap is not None else (e.current_price * shares_out)
            e.enterprise_value_internal = (e.market_cap_internal + net_debt) if (e.market_cap_internal is not None and net_debt is not None) else None
            e.trailing_pe_sec = safe_div(e.market_cap_internal, m.ttm_net_income)
            e.price_to_fcf_sec = safe_div(e.market_cap_internal, fcf_T0)
            e.fcf_yield_sec = safe_div(fcf_T0, e.market_cap_internal)
            e.ev_to_sales_sec = safe_div(e.enterprise_value_internal, rev_T0) if e.enterprise_value_internal is not None else None
            e.ev_to_ebitda_sec = safe_div(e.enterprise_value_internal, m.ebitda_ttm) if e.enterprise_value_internal is not None else None
        
    # Cross-currency valuation guard:
    # When reporting_currency != price_currency, omit unconverted mixed valuation metrics
    rep_curr = getattr(m, 'reporting_currency', None)
    if not rep_curr:
        all_rep_facts = get_a('revenue') + get_q('revenue') + get_a('operating_income') + get_q('operating_income')
        if all_rep_facts:
            from src.screening.foreign_issuer_support import resolve_homogeneous_standard_and_currency
            rep_curr = resolve_homogeneous_standard_and_currency(all_rep_facts, data_cutoff=data_cutoff).get("primary_currency")

    price_curr = getattr(m, 'price_currency', None) or yf_data.get('price_currency') or yf_data.get('financialCurrency') or 'USD'
    price_curr_clean = str(price_curr).upper().strip()
    rep_curr_clean = str(rep_curr).upper().strip() if rep_curr else ""

    if rep_curr_clean and price_curr_clean and rep_curr_clean != price_curr_clean:
        e.enterprise_value_internal = None
        e.ev_to_sales_sec = None
        e.ev_to_ebitda_sec = None
        e.price_to_fcf_sec = None
        e.fcf_yield_sec = None
        e.trailing_pe_sec = None
        cross_curr_warn = "CROSS_CURRENCY_UNCONVERTED_VALUATION_OMITTED"
        if cross_curr_warn not in e.data_warnings:
            e.data_warnings = f"{e.data_warnings}|{cross_curr_warn}" if e.data_warnings else cross_curr_warn
        if hasattr(res, "data_warnings") and cross_curr_warn not in res.data_warnings:
            res.data_warnings.append(cross_curr_warn)

    e.yf_forward_pe = info.get('forwardPE')
    
    # Consensus
    rev_est = yf_data.get('rev_est') or {}
    earn_est = yf_data.get('earn_est') or {}
    
    try:
        e.consensus_revenue_growth_next_year = rev_est.get('+1y', {}).get('growth')
    except: pass
    try:
        e.consensus_eps_growth_next_year = earn_est.get('+1y', {}).get('growth')
    except: pass
    
    targets = yf_data.get('targets', {})
    if targets and e.current_price and e.current_price > 0:
        t_med = targets.get('median')
        t_high = targets.get('high')
        t_low = targets.get('low')
        e.analyst_target_median_return = (t_med / e.current_price - 1.0) if t_med is not None else None
        e.analyst_target_median_return_status = "VALID" if e.analyst_target_median_return is not None else "MISSING"
        e.analyst_target_dispersion = ((t_high - t_low) / e.current_price) if (t_high is not None and t_low is not None) else None
        e.analyst_target_dispersion_status = "VALID" if e.analyst_target_dispersion is not None else "MISSING"
    else:
        e.analyst_target_median_return = None
        e.analyst_target_median_return_status = "MISSING"
        e.analyst_target_dispersion = None
        e.analyst_target_dispersion_status = "MISSING"
        
    # --- Deep JSON Audit Payload ---
    # Margins 
    m_gm = []
    m_om = []
    m_fm = []
    for i in [4,3,2,1,0]:
        r = ttm_offset('revenue', i)
        gp = ttm_offset('gross_profit', i)
        oi = ttm_offset('operating_income', i)
        fc = fcf_offset(i)
        if r is not None and r > 0:
            m_gm.append(gp / r if gp is not None else None)
            m_om.append(oi / r if oi is not None else None)
            m_fm.append(fc / r if fc is not None else None)
            
    # Capital allocation
    raw_divs = calculate_strict_ttm(get_q('dividends_paid'))[0]
    divs = abs(raw_divs) if raw_divs is not None else None

    raw_buybacks = calculate_strict_ttm(get_q('share_repurchases'))[0]
    buybacks = abs(raw_buybacks) if raw_buybacks is not None else None

    raw_acq = calculate_strict_ttm(get_q('acquisitions_net_of_cash'))[0]
    acq = abs(raw_acq) if raw_acq is not None else None
    
    # Trajectory
    def get_traj(v0, v3):
        if v0 is None or v3 is None: return "ZERO_OR_UNDETERMINED"
        if v3 < 0 and v0 < 0: return "NEGATIVE_TO_NEGATIVE"
        if v3 < 0 and v0 > 0: return "NEGATIVE_TO_POSITIVE"
        if v3 > 0 and v0 < 0: return "POSITIVE_TO_NEGATIVE"
        if v3 > 0 and v0 > 0: return "POSITIVE_TO_POSITIVE"
        return "ZERO_OR_UNDETERMINED"
        

    # Reverse DCF logic
    implied_cagr = None
    shock = None
    if e.enterprise_value_internal and rev_T0 and m.fcf_margin and m.fcf_margin > 0 and m.wacc:
        rd = _enrichment_config()["reverse_dcf"]
        implied_cagr = solve_reverse_dcf(e.enterprise_value_internal, rev_T0, m.fcf_margin, m.wacc, rd["terminal_growth"], rd["years"])
        if net_debt is not None and shares_out is not None and shares_out > 0:
            shock = calculate_downside_shock(implied_cagr, rev_T0, m.fcf_margin, m.wacc, e.enterprise_value_internal, net_debt, shares_out,
                                             rd["terminal_growth"], rd["years"], rd["downside_growth_shock"])
        
    implied_status = "CALCULATED" if implied_cagr is not None else "UNKNOWN"

    import datetime
    
    # Determine economic archetype
    arch_cfg = _enrichment_config()["archetypes"]
    arch = "MATURE_COMPOUNDER"
    if e.revenue_cagr_3y and e.revenue_cagr_3y > arch_cfg["high_growth_min_revenue_cagr_3y"]: arch = "HIGH_GROWTH"
    if e.sector == "Financial Services": arch = "BANK" if "Bank" in e.industry else "INSURER" if "Insurance" in e.industry else "FINANCIAL"
    if e.sector == "Real Estate": arch = "REIT"
    if e.sector in ["Energy", "Basic Materials"]: arch = "CYCLICAL"
    if fcf_T0 is not None and fcf_T0 < 0: arch = "UNPROFITABLE_GROWTH" if e.revenue_cagr_3y and e.revenue_cagr_3y > arch_cfg["unprofitable_growth_min_revenue_cagr_3y"] else "TURNAROUND"
    
    qb = {
        "metadata": {
            "strategy_id": strategy_id,
            "strategy_version": strategy_version,
            "data_cutoff": data_cutoff,
            "economic_archetype": arch,
            "market_data_retrieval_datetime": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        },
        "sector_classification": {
            "sic": e.sic,
            "sic_description": e.sic_description,
            "sector": e.sector,
            "sector_type": _sector_type,
            "is_cyclical": _is_cyclical,
            "is_bank": _is_bank,
            "is_insurance": _is_insurance,
            "is_biotech": _is_biotech,
            "screening_mode": _sector_type,
            "metric_normalization": {
                "ebitda": "NORMALIZED_MULTI_YEAR" if _is_cyclical else "TTM",
                "fcf": "NORMALIZED_MULTI_YEAR" if _is_cyclical else "TTM",
                "revenue_growth": "NORMALIZED_MULTI_YEAR" if _is_cyclical else "TTM_YOY",
            }
        },

        "business_metrics": {
            "revenue": rev_T0,
            "revenue_ttm": e.revenue_ttm,
            "revenue_ttm_status": e.revenue_ttm_status,
            "revenue_latest_annual": e.revenue_latest_annual,
            "revenue_latest_annual_status": e.revenue_latest_annual_status,
            "revenue_cagr_3y": e.revenue_cagr_3y,
            "fcf": fcf_T0,
            "cfo": cfo_T0,
            "ebitda": m.ebitda_ttm,
            "net_income": m.ttm_net_income,
            "nopat": getattr(m, 'nopat', None),
            "invested_capital": getattr(m, 'invested_capital', None),
            "gross_profit": getattr(m, 'gross_profit_ttm', None),
            "operating_income": ebit_T0,
            "operating_income_ttm": e.operating_income_ttm,
            "operating_income_ttm_status": e.operating_income_ttm_status,
            "operating_income_latest_annual": e.operating_income_latest_annual,
            "operating_income_latest_annual_status": e.operating_income_latest_annual_status,
            "sbc": getattr(m, 'stock_based_compensation_ttm', None)
        },
        "growth_and_per_share": {
            "diluted_shares_cagr_3y": e.diluted_shares_cagr_3y,
            "revenue_per_share_cagr_3y": e.revenue_per_share_cagr_3y,
            "fcf_per_share_cagr_3y": e.fcf_per_share_cagr_3y,
            "per_share_growth_status": "OUTPERFORMING" if (e.revenue_per_share_cagr_3y and e.revenue_cagr_3y and e.revenue_per_share_cagr_3y > e.revenue_cagr_3y) else ("DILUTED" if (e.revenue_per_share_cagr_3y and e.revenue_cagr_3y and e.revenue_per_share_cagr_3y < e.revenue_cagr_3y) else "UNCLEAR")
        },
        "cash_generation_quality": {
            "fcf_trajectory": get_traj(fcf_T0, fcf_T3),
            "ebit_trajectory": get_traj(ebit_T0, ebit_T3),
            "cfo_to_net_income": safe_div(cfo_T0, m.ttm_net_income)
        },
        "profitability_and_stability": {
            "gross_margin": {
                "current": calc_trend_stability(m_gm).get("current_level") if calc_trend_stability(m_gm).get("current_level") is not None else e.gross_margin,
                "trend": "IMPROVING" if calc_trend_stability(m_gm).get("trend_slope", 0) > 0 else "DETERIORATING",
                "stability": calc_trend_stability(m_gm).get("trend_status", "UNKNOWN")
            },
            "operating_margin": {
                "current": calc_trend_stability(m_om).get("current_level") if calc_trend_stability(m_om).get("current_level") is not None else e.operating_margin,
                "trend": "IMPROVING" if calc_trend_stability(m_om).get("trend_slope", 0) > 0 else "DETERIORATING",
                "stability": calc_trend_stability(m_om).get("trend_status", "UNKNOWN")
            },
            "fcf_margin": {
                "current": calc_trend_stability(m_fm).get("current_level") if calc_trend_stability(m_fm).get("current_level") is not None else e.fcf_margin,
                "trend": "IMPROVING" if calc_trend_stability(m_fm).get("trend_slope", 0) > 0 else "DETERIORATING",
                "stability": calc_trend_stability(m_fm).get("trend_status", "UNKNOWN")
            }
        },
        "financial_resilience": {
            "cash_and_equivalents": cash,
            "total_financial_debt": debt,
            "debt_status": "REPORTED" if debt is not None else ("ASSUMED_ZERO_UNVERIFIED" if debt_assumed_zero else "MISSING"),
            "net_debt": net_debt,
            "cash_to_debt": (
                safe_div(cash, debt) if (debt is not None and debt > 0)
                else ("CERTIFIED_DEBT_FREE" if (debt is not None and debt == 0.0) else None)
            ),
            "cash_runway_months": e.cash_runway_months_average_negative_quarters
        },
        "capital_allocation": {
            "dividends_paid": divs,
            "dividends_status": "REPORTED" if divs is not None else "MISSING",
            "dividends_to_fcf": safe_div(divs, fcf_T0) if (divs is not None and fcf_T0 is not None and fcf_T0 > 0) else None,
            "share_repurchases": buybacks,
            "buybacks_status": "REPORTED" if buybacks is not None else "MISSING",
            "buybacks_to_fcf": safe_div(buybacks, fcf_T0) if (buybacks is not None and fcf_T0 is not None and fcf_T0 > 0) else None,
            "acquisitions_net_of_cash": acq,
            "acquisitions_status": "REPORTED" if acq is not None else "MISSING",
            "acquisition_intensity": safe_div(acq, fcf_T0) if (acq is not None and fcf_T0 is not None and fcf_T0 > 0) else None,
        },
        "market_reconciliation": {
            "yf_market_cap": yf_status(fast_info.get('marketCap')),
            "yf_shares": yf_status(fast_info.get('shares')),
            "market_cap_gap": safe_div(fast_info.get('marketCap'), e.market_cap_internal) - 1 if (fast_info.get('marketCap') and e.market_cap_internal) else None,
            "market_cap_reconciliation_status": e.market_cap_reconciliation_status,
            "classes_included": cap_res["classes_included"],
            "class_shares": cap_res["class_shares"],
            "class_prices": cap_res["class_prices"],
            "issuer_total_shares": e.issuer_total_shares,
            "issuer_market_cap": e.issuer_market_cap,
        },
        "consensus_estimates": {
            "eps_0y": yf_status(earn_est.get('0y', {}).get('avg') if earn_est else None),
            "eps_1y": yf_status(earn_est.get('+1y', {}).get('avg') if earn_est else None),
            "rev_0y": yf_status(rev_est.get('0y', {}).get('avg') if rev_est else None),
            "rev_1y": yf_status(rev_est.get('+1y', {}).get('avg') if rev_est else None),
            "growth_estimate": yf_status(info.get('earningsGrowth'))
        },
        "analyst_targets": {
            "target_mean": yf_status(targets.get('mean')),
            "target_median": yf_status(targets.get('median')),
            "target_high": yf_status(targets.get('high')),
            "target_low": yf_status(targets.get('low')),
            "number_of_analysts": yf_status(info.get('numberOfAnalystOpinions'))
        },
        "valuation_metrics": {
            "fcf_yield": e.fcf_yield_sec,
            "implied_expectations": {
                "required_revenue_cagr_10y": implied_cagr,
                "required_fcf_margin": m.fcf_margin,
                "status": implied_status
            },
            "fragility": {
                "downside_growth_shock_2pct": shock
            }
        }
    }
    
    e.quantitative_baseline = qb
    
    # Run validation
    from src.screening.validator import validate_record
    import dataclasses
    
    # Pre-calculate valuation coverage
    import math
    def _is_fin(val): return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)
    val_fields = [e.trailing_pe_sec, e.yf_forward_pe, e.price_to_fcf_sec, e.fcf_yield_sec, e.ev_to_sales_sec, e.ev_to_ebitda_sec]
    e.valuation_data_coverage = sum(1 for v in val_fields if _is_fin(v)) / len(val_fields)
    
    record_dict = dataclasses.asdict(e)
    issues = validate_record(record_dict)
    
    e.validation_issues = issues
    e.validation_error_count = sum(1 for iss in issues if iss["severity"] == "ERROR")
    e.validation_warning_count = sum(1 for iss in issues if iss["severity"] == "WARNING")
    e.is_valid_for_analysis = (e.validation_error_count == 0)
    e.stage1_enrichment_status = "SUCCESS" if e.is_valid_for_analysis else "FAILED"
    e.enrichment_status = "VALID" if e.is_valid_for_analysis else "FAILED"
    if isinstance(e.quantitative_baseline, dict) and "metadata" in e.quantitative_baseline:
        e.quantitative_baseline["metadata"]["stage1_enrichment_status"] = e.stage1_enrichment_status
        e.quantitative_baseline["metadata"]["enrichment_status"] = e.enrichment_status
    
    warning_msgs = " | ".join(f"{iss['rule_id']}: {iss['message']}" for iss in issues if iss["severity"] in ("WARNING", "ERROR"))
    if warning_msgs:
        e.data_warnings = f"{e.data_warnings} | {warning_msgs}" if e.data_warnings else warning_msgs
        
    return e


def build_failed_missing_full_sec_candidate(
    res: ScreeningResult,
    sub_data: Optional[Dict[str, Any]] = None,
    strategy_id: str = "",
    strategy_version: str = "",
    data_cutoff: str = "",
) -> EnrichedCandidate:
    """Constructs an explicitly failed EnrichedCandidate when full SEC Edgar payload is missing.

    Preserves candidate row so downstream PreliminaryParquetToFastInputAdapter maps it to
    BLOCKED_INPUT_FAILED with 100% population conservation and zero silent restricted-payload fallback.
    """
    sub_data = sub_data or {}
    cand = res.candidate
    e = EnrichedCandidate(
        ticker=cand.ticker,
        company_name=cand.company_name,
        cik=cand.cik,
        strategy_id=strategy_id,
        strategy_version=strategy_version,
        data_cutoff=data_cutoff,
        sector=getattr(cand, "sector", "") or sub_data.get("sic_description", ""),
        industry=getattr(cand, "industry", ""),
        exchange=getattr(cand, "exchange", "") or sub_data.get("primary_exchange", ""),
        quality_score=getattr(res, "quality_score", 0.0),
        valuation_score=getattr(res, "valuation_score", 0.0),
        reasons_failed="FAILED_MISSING_FULL_SEC_PAYLOAD",
        data_warnings="FAILED_MISSING_FULL_SEC_PAYLOAD: Full SEC facts payload missing or empty for survivor; restricted payload fallback prohibited b.",
        sic=getattr(cand, "sic_code", None) or getattr(cand, "sic", None) or sub_data.get("sic"),
        sic_description=getattr(cand, "sic_description", None) or sub_data.get("sic_description"),
        primary_exchange=getattr(cand, "primary_exchange", None) or getattr(cand, "exchange", None) or sub_data.get("primary_exchange"),
        entity_type=getattr(cand, "entity_type", None) or sub_data.get("entity_type"),
        current_price=getattr(cand, "price", None),
        market_cap=getattr(cand, "market_cap", None),
        market_cap_internal=None,
        enterprise_value_internal=None,
        market_cap_reconciliation_status="MISSING_FULL_SEC_DATA",
        revenue_ttm=None,
        revenue_ttm_status="INSUFFICIENT_DATA",
        revenue_latest_annual=None,
        revenue_latest_annual_status="INSUFFICIENT_DATA",
        operating_income_ttm=None,
        operating_income_ttm_status="INSUFFICIENT_DATA",
        operating_income_latest_annual=None,
        operating_income_latest_annual_status="INSUFFICIENT_DATA",
        revenue_growth_yoy=None,
        validation_error_count=1,
        validation_warning_count=0,
        is_valid_for_analysis=False,
        stage1_enrichment_status="FAILED_MISSING_FULL_SEC_PAYLOAD",
        enrichment_status="FAILED_MISSING_FULL_SEC_PAYLOAD",
        validation_issues=[{
            "rule_id": "RULE_SEC_FULL_PAYLOAD",
            "severity": "ERROR",
            "message": "Full SEC Edgar facts missing or empty for survivor candidate; restricted fallback prohibited."
        }],
        quantitative_baseline={
            "metadata": {
                "stage1_enrichment_status": "FAILED_MISSING_FULL_SEC_PAYLOAD",
                "enrichment_status": "FAILED_MISSING_FULL_SEC_PAYLOAD",
                "data_cutoff": data_cutoff,
                "reasons_failed": "FAILED_MISSING_FULL_SEC_PAYLOAD"
            }
        }
    )
    return e


