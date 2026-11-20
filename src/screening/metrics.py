import logging
from functools import lru_cache
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime

from src.screening.providers.macro_provider import screening_wacc

logger = logging.getLogger(__name__)

from src.screening.models import MetricsTTM
from src.screening.foreign_issuer_support import (
    resolve_homogeneous_standard_and_currency,
    resolve_canonical_monetary_unit,
    filter_concept_to_canonical_unit,
    derive_foreign_interim_and_ttm_series,
)

@lru_cache(maxsize=None)
def parse_date(d_str: str) -> datetime:
    # Filing dates repeat millions of times; datetime is immutable, so caching is safe.
    return datetime.strptime(d_str, "%Y-%m-%d")

def days_between(start: str, end: str) -> int:
    return (parse_date(end) - parse_date(start)).days

def get_latest_balance_sheet_val(facts: List[dict], offset_years: int = 0) -> Optional[float]:
    """Balance sheet items are point in time. Just get the latest 'end' date val.
    If multiple facts share the exact same 'end' date, sum them ONLY if they have different source_tags.
    Same source_tag on same date = duplicate (take first).
    """
    if not facts: return None
    
    facts_sorted = sorted(facts, key=lambda x: parse_date(x['end']), reverse=True)
    
    if offset_years > 0:
        latest_end_date = parse_date(facts_sorted[0]['end'])
        target_days_shift = offset_years * 365
        
        filtered = []
        for f in facts_sorted:
            d = parse_date(f['end'])
            if (latest_end_date - d).days >= target_days_shift - 15: # 15 days tolerance
                filtered.append(f)
        facts_sorted = filtered
        
    if not facts_sorted: return None
    
    target_date_str = facts_sorted[0]['end']
    
    seen_tags = set()
    total_val = 0.0
    for f in facts_sorted:
        if f['end'] == target_date_str:
            tag = f.get('source_tag', '').lower()
            if tag not in seen_tags:
                total_val += f['val']
                seen_tags.add(tag)
        else:
            break
            
    return total_val


# Results of build_discrete_quarters keyed by the content of the facts that feed it.
# calculate_edgar_metrics asks for the same series many times per company; the cache is
# cleared at the start of every company so it never grows beyond one company.
_QUARTERS_CACHE: Dict[Tuple, List[dict]] = {}


def _facts_key(facts: List[dict], is_average: bool) -> Tuple:
    return (is_average, tuple(
        (f.get('start'), f.get('end'), f.get('shares_adjusted', f.get('val')), f.get('unit'), f.get('fy'),
         f.get('source_tag'), f.get('filed', ''), f.get('form', ''))
        for f in facts
    ))


def build_discrete_quarters(facts: List[dict], is_average: bool = False) -> List[dict]:
    if not facts: return []
    key = _facts_key(facts, is_average)
    cached = _QUARTERS_CACHE.get(key)
    if cached is None:
        cached = _build_discrete_quarters(facts, is_average)
        if len(_QUARTERS_CACHE) > 2000:
            _QUARTERS_CACHE.clear()
        _QUARTERS_CACHE[key] = cached
    return list(cached)


def _build_discrete_quarters(facts: List[dict], is_average: bool = False) -> List[dict]:
    """
    Reconstructs a sequence of discrete ~3-month quarters (80-105 days).
    Uses explicitly reported 3-month periods where available.
    Infers missing 3-month periods by subtracting YTDs if possible.
    Returns a list of dicts sorted by 'end' descending.
    """
    if not facts: return []
    
    # Deduplicate facts for identical (start, end) periods by selecting the latest filed observation (with /A preference)
    by_period: Dict[Tuple[Any, Any], List[dict]] = {}
    for f in facts:
        if not f.get('start') or not f.get('end'): continue
        start = parse_date(f['start'])
        end = parse_date(f['end'])
        days = (end - start).days
        if days <= 0: continue
        val = f.get('shares_adjusted', f['val'])
        pkey = (start, end)
        cand_dict = {
            'start': start,
            'end': end,
            'days': days,
            'val': val,
            'unit': f.get('unit'),
            'fy': f.get('fy'),
            'source_tag': f.get('source_tag'),
            'filed': f.get('filed', ''),
            'form': f.get('form', ''),
        }
        by_period.setdefault(pkey, []).append(cand_dict)

    clean_facts = []
    for pkey, cand_list in by_period.items():
        cand_list.sort(key=lambda x: (str(x.get('filed') or ''), 1 if '/A' in str(x.get('form') or '').upper() else 0), reverse=True)
        clean_facts.append(cand_list[0])
        
    by_end = {}
    for f in clean_facts:
        if f['end'] not in by_end:
            by_end[f['end']] = []
        by_end[f['end']].append(f)
        
    end_dates = sorted(list(by_end.keys()), reverse=True)
    quarters = []
    
    for end in end_dates:
        periods = by_end[end]
        
        explicit_q = None
        for p in periods:
            if 80 <= p['days'] <= 105:
                if explicit_q is None or p['days'] > explicit_q['days'] or (p['days'] == explicit_q['days'] and p.get('filed', '') > explicit_q.get('filed', '')):
                    explicit_q = p
        
        if explicit_q:
            quarters.append(explicit_q)
            continue
            
        ytd_current = None
        for p in periods:
            if p['days'] > 105:
                if ytd_current is None or p['days'] < ytd_current['days'] or (p['days'] == ytd_current['days'] and p.get('filed', '') > ytd_current.get('filed', '')):
                    ytd_current = p
                    
        if not ytd_current:
            continue
            
        prior_ytd = None
        for cand_end in end_dates:
            if cand_end >= ytd_current['end']: continue
            
            # Look for a period that shares the same start date
            candidates_for_prior = [
                p for p in by_end[cand_end]
                if abs((p['start'] - ytd_current['start']).days) <= 5 and 80 <= (ytd_current['days'] - p['days']) <= 105
            ]
            if candidates_for_prior:
                candidates_for_prior.sort(key=lambda x: (str(x.get('filed') or ''), 1 if '/A' in str(x.get('form') or '').upper() else 0), reverse=True)
                prior_ytd = candidates_for_prior[0]
                break
                
        if prior_ytd:
            days_diff = ytd_current['days'] - prior_ytd['days']
            if 80 <= days_diff <= 105:
                if is_average:
                    val_diff = (ytd_current['val'] * ytd_current['days'] - prior_ytd['val'] * prior_ytd['days']) / max(1, days_diff)
                else:
                    val_diff = ytd_current['val'] - prior_ytd['val']
                    
                quarters.append({
                    'start': prior_ytd['end'],
                    'end': ytd_current['end'],
                    'days': days_diff,
                    'val': val_diff,
                    'inferred': True
                })
                
    quarters.sort(key=lambda x: x['end'], reverse=True)
    
    final_quarters = []
    for q in quarters:
        overlap = False
        for fq in final_quarters:
            if abs((q['end'] - fq['end']).days) < 45:
                overlap = True
                break
        if not overlap:
            final_quarters.append(q)
            
    return final_quarters


def calculate_multiyear_avg_flow(facts: List[dict], years: int) -> Optional[float]:
    qs = build_discrete_quarters(facts, is_average=False)
    if not qs or len(qs) < 12: # Require at least 3 years
        return None
    
    # Cap at years * 4 quarters
    qs_to_use = qs[:years * 4]
    total_val = sum(q['val'] for q in qs_to_use)
    years_available = len(qs_to_use) / 4.0
    return total_val / years_available

def calculate_ttm_flow(facts: List[dict], offset_years: int = 0) -> Optional[float]:
    """TTM flow calculation: requires at least 4 discrete quarters. Returns None if insufficient history."""
    qs = build_discrete_quarters(facts, is_average=False)
    if not qs: return None
    
    if offset_years > 0:
        latest_end = qs[0]['end']
        target_shift = offset_years * 365
        qs = [q for q in qs if (latest_end - q['end']).days >= target_shift - 15]
        
    if len(qs) >= 4:
        return sum(q['val'] for q in qs[:4])
    return None

def resolve_ttm_and_annual_flow(
    quarterly_facts: List[dict],
    annual_facts: List[dict],
    data_cutoff: str = "",
) -> Dict[str, Any]:
    """Resolves point-in-time TTM flow and latest reported annual metrics with explicit status.

    Returns:
        Dict with keys:
            - ttm_value: Optional[float]
            - ttm_status: str in STAGE1_FLOW_METRIC_STATUSES
            - latest_annual_value: Optional[float]
            - latest_annual_status: str in STAGE1_FLOW_METRIC_STATUSES
    """
    q_facts = quarterly_facts or []
    a_facts = annual_facts or []

    # 1. Point-in-Time filter
    if data_cutoff:
        norm_cutoff = data_cutoff[:10]
        q_facts = [f for f in q_facts if not (f.get("filed") and str(f.get("filed"))[:10] > norm_cutoff)]
        a_facts = [f for f in a_facts if not (f.get("filed") and str(f.get("filed"))[:10] > norm_cutoff)]

    # Filter to canonical monetary standard & currency (generalized for domestic & FPI)
    unit_res = filter_concept_to_canonical_unit(q_facts, a_facts, data_cutoff=data_cutoff)
    prim_curr = unit_res.get("primary_currency")
    prim_std = unit_res.get("primary_standard")
    q_facts = unit_res["filtered_quarterly"]
    a_facts = unit_res["filtered_annual"]

    # 2. Unit conflict check
    annual_units = {str(f.get("unit")).upper() for f in a_facts if f.get("unit")}
    qtr_units = {str(f.get("unit")).upper() for f in q_facts if f.get("unit")}

    annual_val: Optional[float] = None
    annual_status: Optional[str] = None
    ttm_val: Optional[float] = None
    ttm_status: Optional[str] = None

    if len(annual_units) > 1:
        annual_val = None
        annual_status = "UNIT_CONFLICT"

    if len(qtr_units) > 1 or (len(qtr_units) == 1 and len(annual_units) == 1 and qtr_units != annual_units):
        ttm_val = None
        ttm_status = "UNIT_CONFLICT"

    # 3. Resolve latest_annual (if not UNIT_CONFLICT)
    if annual_status is None:
        if not a_facts:
            annual_val = None
            annual_status = "INSUFFICIENT_DATA"
        else:
            facts_with_val = [f for f in a_facts if f.get("val") is not None and f.get("end")]
            if not facts_with_val:
                annual_val = None
                annual_status = "INSUFFICIENT_DATA"
            else:
                valid_annual_facts = []
                for f in facts_with_val:
                    if f.get("start") and f.get("end"):
                        d = days_between(str(f["start"])[:10], str(f["end"])[:10])
                        if 330 <= d <= 400:
                            valid_annual_facts.append(f)
                    else:
                        form = str(f.get("form") or "").upper()
                        if form in ("10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A", "6-K", "6-K/A"):
                            valid_annual_facts.append(f)

                if not valid_annual_facts:
                    annual_val = None
                    annual_status = "PERIOD_AMBIGUOUS"
                else:
                    valid_annual_facts.sort(
                        key=lambda x: (str(x.get("end") or ""), str(x.get("filed") or "")),
                        reverse=True,
                    )
                    top = valid_annual_facts[0]
                    top_end = str(top.get("end") or "")
                    top_filed = str(top.get("filed") or "")
                    top_tag = top.get("source_tag")

                    top_matches = [
                        f for f in valid_annual_facts
                        if str(f.get("end") or "") == top_end
                        and str(f.get("filed") or "") == top_filed
                        and f.get("source_tag") == top_tag
                    ]
                    distinct_vals = {f.get("val") for f in top_matches if f.get("val") is not None}
                    if len(distinct_vals) > 1:
                        annual_val = None
                        annual_status = "PERIOD_AMBIGUOUS"
                    else:
                        annual_val = float(top["val"])
                        annual_status = "VALID_DERIVED" if (top.get("derived") or top.get("inferred")) else "VALID_REPORTED"

    # 4. Resolve TTM (if not UNIT_CONFLICT)
    if ttm_status is None:
        if not q_facts:
            ttm_val = None
            ttm_status = "ANNUAL_FALLBACK_AVAILABLE" if annual_val is not None else "INSUFFICIENT_DATA"
        else:
            qs = build_discrete_quarters(q_facts, is_average=False)
            if len(qs) >= 4:
                top4 = qs[:4]
                sum_days = sum(q.get("days", 0) for q in top4)

                def _to_dt(d):
                    if isinstance(d, datetime):
                        return d
                    return parse_date(str(d)[:10])

                span_days = (_to_dt(top4[0]["end"]) - _to_dt(top4[3]["start"])).days
                if sum_days < 330 or sum_days > 385 or span_days < 330 or span_days > 385:
                    ttm_val = None
                    ttm_status = "PERIOD_AMBIGUOUS"
                else:
                    ttm_val = float(sum(q["val"] for q in top4))
                    ttm_status = "VALID_DERIVED" if any(q.get("inferred", False) for q in top4) else "VALID_REPORTED"
            else:
                # Attempt foreign multi-periodicity interim engine (e.g. semiannual derived TTM)
                foreign_res = derive_foreign_interim_and_ttm_series(
                    interim_facts=q_facts,
                    annual_facts=a_facts,
                    data_cutoff=data_cutoff,
                    primary_currency=prim_curr,
                    primary_taxonomy=prim_std,
                )
                if foreign_res.get("ttm_value") is not None and foreign_res.get("ttm_status") in ("VALID_REPORTED", "VALID_DERIVED"):
                    ttm_val = foreign_res["ttm_value"]
                    ttm_status = foreign_res["ttm_status"]
                else:
                    if annual_val is not None:
                        ttm_val = None
                        ttm_status = "ANNUAL_FALLBACK_AVAILABLE"
                    elif 0 < len(qs) < 4:
                        ttm_val = None
                        ttm_status = "INSUFFICIENT_HISTORY"
                    elif not q_facts:
                        ttm_val = None
                        ttm_status = "INSUFFICIENT_DATA"
                    else:
                        ttm_val = None
                        ttm_status = "PERIOD_AMBIGUOUS"

    return {
        "ttm_value": ttm_val,
        "ttm_status": ttm_status,
        "latest_annual_value": annual_val,
        "latest_annual_status": annual_status,
    }

def calculate_strict_ttm(facts: List[dict], is_average: bool = False, offset_years: int = 0, offset_quarters: int = 0):
    """
    Returns (ttm_value, quarter_count, status).
    Requires exactly 4 discrete quarters in the requested window.
    """
    from src.screening.models import GateStatus
    
    qs = build_discrete_quarters(facts, is_average=is_average)
    if not qs:
        return None, 0, GateStatus.FAIL_MISSING_DATA
        
    if offset_years > 0:
        latest_end = qs[0]['end']
        target_shift = offset_years * 365
        qs = [q for q in qs if (latest_end - q['end']).days >= target_shift - 15]
    elif offset_quarters > 0:
        if len(qs) > offset_quarters:
            qs = qs[offset_quarters:]
        else:
            return None, 0, GateStatus.FAIL_INSUFFICIENT_HISTORY
        
    if len(qs) < 4:
        return None, len(qs), GateStatus.FAIL_INSUFFICIENT_HISTORY
        
    val = sum(q['val'] for q in qs[:4])
    if is_average:
        # Re-weight by days, since we summed the values? 
        # Wait, build_discrete_quarters already returns (val * days - val * days) / days for averages.
        # So we can't just sum them!
        # TTM Average = sum(val * days) / sum(days)
        total_days = sum(q['days'] for q in qs[:4])
        if total_days > 0:
            val = sum(q['val'] * q['days'] for q in qs[:4]) / total_days
        else:
            val = 0.0
            
    return val, 4, GateStatus.PASS

def calculate_historical_annual_roic(ann: Dict[str, List[dict]]) -> Tuple[List[Tuple[str, float]], Optional[bool]]:
    wacc_cfg = screening_wacc()

    def get_latest_fact_on_date(facts, date_str):
        matches = [f for f in facts if f.get('end') == date_str]
        if not matches: return None
        matches.sort(key=lambda x: (x.get('days') or 0), reverse=True)
        return matches[0]['val']

    op_facts = ann.get('operating_income', [])
    if not op_facts:
        return [], None

    dates = sorted(list(set(f['end'] for f in op_facts if f.get('end'))), reverse=True)[:3]
    obs = []
    for d in dates:
        op_inc = get_latest_fact_on_date(op_facts, d)
        tax = get_latest_fact_on_date(ann.get('income_tax_expense', []), d) or 0.0
        pre_tax = get_latest_fact_on_date(ann.get('income_before_tax', []), d) or op_inc
        tax_rate = max(0.0, min(1.0, tax / pre_tax)) if (pre_tax and pre_tax > 0) else wacc_cfg["default_tax_rate"]
        nopat = op_inc * (1.0 - tax_rate) if op_inc is not None else 0.0
        
        assets = get_latest_fact_on_date(ann.get('total_assets', []), d)
        cash = get_latest_fact_on_date(ann.get('cash_and_equivalents', []), d) or 0.0
        curr_liab = get_latest_fact_on_date(ann.get('total_current_liabilities', []), d) or 0.0
        st_debt = get_latest_fact_on_date(ann.get('short_term_debt', []), d) or 0.0
        
        if assets is not None:
            ic = assets - cash - (curr_liab - st_debt)
            if ic > 0:
                roic_val = nopat / ic
                obs.append((d, roic_val))
    
    stability = None
    if len(obs) >= 2:
        stability = all(r >= wacc_cfg["roic_stability_min"] for _, r in obs)
    return obs, stability

def calculate_edgar_metrics(
    ticker: str,
    sec_data: Dict[str, Any],
    market_data: Dict[str, Any],
    wacc_override: Optional[float] = None,
    data_cutoff: str = "",
    *,
    gates: Dict[str, Any],
) -> MetricsTTM:
    """Stage 1 metrics of one company. gates: the strategy's metric_gates (config/strategies)."""
    from src.screening.models import MetricsTTM, GateStatus, ConfidenceLevel, EvaluationStatus
    _QUARTERS_CACHE.clear()
    annual = sec_data.get('annual', {})
    quarterly = sec_data.get('quarterly', {})
    
    # Discover split events and normalize share series
    from src.screening.split_normalizer import discover_split_events, normalize_share_facts
    split_facts = sec_data.get('split_facts', [])
    if not split_facts:
        split_facts = annual.get('stock_split_ratio', []) + quarterly.get('stock_split_ratio', [])
    
    all_shares_for_split_discovery = []
    for share_concept in (
        'shares_diluted_weighted_avg',
        'shares_basic_weighted_avg',
        'shares_outstanding_point_in_time',
        'shares_outstanding',
    ):
        all_shares_for_split_discovery.extend(quarterly.get(share_concept, []))
        all_shares_for_split_discovery.extend(annual.get(share_concept, []))

    split_events = sec_data.get('split_events')
    if split_events is None:
        split_events = discover_split_events(
            split_facts,
            share_facts=all_shares_for_split_discovery,
            data_cutoff=data_cutoff or "",
        )

    # Normalize share facts (idempotently)
    for c_name in ('shares_diluted_weighted_avg', 'shares_basic_weighted_avg'):
        if c_name in quarterly:
            normalize_share_facts(quarterly[c_name], split_events, share_basis='DILUTED_WEIGHTED_AVG' if 'diluted' in c_name else 'BASIC_WEIGHTED_AVG', data_cutoff=data_cutoff or "")
        if c_name in annual:
            normalize_share_facts(annual[c_name], split_events, share_basis='DILUTED_WEIGHTED_AVG' if 'diluted' in c_name else 'BASIC_WEIGHTED_AVG', data_cutoff=data_cutoff or "")

    for c_name in ('shares_outstanding_point_in_time', 'shares_outstanding'):
        if c_name in quarterly:
            normalize_share_facts(quarterly[c_name], split_events, share_basis='POINT_IN_TIME_OUTSTANDING', data_cutoff=data_cutoff or "")
        if c_name in annual:
            normalize_share_facts(annual[c_name], split_events, share_basis='POINT_IN_TIME_OUTSTANDING', data_cutoff=data_cutoff or "")

    unit_cache: Dict[str, Tuple[List[dict], List[dict], bool]] = {}

    def _get_filtered_pair(concept: str) -> Tuple[List[dict], List[dict], bool]:
        if concept in unit_cache:
            return unit_cache[concept]
        raw_q = quarterly.get(concept, [])
        raw_a = annual.get(concept, [])
        if concept.startswith("shares_") or concept == "stock_split_ratio":
            res_pair = (raw_q, raw_a, False)
        elif raw_q or raw_a:
            fc = filter_concept_to_canonical_unit(raw_q, raw_a, data_cutoff=data_cutoff)
            res_pair = (fc["filtered_quarterly"], fc["filtered_annual"], bool(fc["unit_conflict"]))
        else:
            res_pair = (raw_q, raw_a, False)
        unit_cache[concept] = res_pair
        return res_pair

    def get_q(concept):
        fq, _, conflict = _get_filtered_pair(concept)
        return [] if conflict else fq

    def get_a(concept):
        _, fa, conflict = _get_filtered_pair(concept)
        return [] if conflict else fa
    
    m = MetricsTTM(ticker=ticker)

    # Determine reporting currency and accounting standard
    all_facts_pool = get_a('revenue') + get_q('revenue') + get_a('operating_income') + get_q('operating_income')
    if all_facts_pool:
        canon_curr_res = resolve_canonical_monetary_unit(all_facts_pool, data_cutoff=data_cutoff or "")
        m.reporting_currency = canon_curr_res.get("primary_currency") or resolve_homogeneous_standard_and_currency(all_facts_pool, data_cutoff=data_cutoff or "")["primary_currency"]
        m.accounting_standard = canon_curr_res.get("primary_standard") or resolve_homogeneous_standard_and_currency(all_facts_pool, data_cutoff=data_cutoff or "")["primary_standard"]
    else:
        m.reporting_currency = "USD"
        m.accounting_standard = "US_GAAP"

    m.price_currency = str(market_data.get('price_currency') or 'USD').upper().strip()
    if m.reporting_currency and m.price_currency and m.reporting_currency != m.price_currency:
        if "CROSS_CURRENCY_UNCONVERTED_VALUATION_OMITTED" not in m.calculation_warnings:
            m.calculation_warnings.append("CROSS_CURRENCY_UNCONVERTED_VALUATION_OMITTED")

    # Resolve flow metrics (TTM and latest annual) using raw facts so UNIT_CONFLICT is detected when unresolved
    rev_res = resolve_ttm_and_annual_flow(quarterly.get('revenue', []), annual.get('revenue', []), data_cutoff=data_cutoff)
    m.revenue_ttm = rev_res["ttm_value"]
    m.revenue_ttm_status = rev_res["ttm_status"]
    m.revenue_latest_annual = rev_res["latest_annual_value"]
    m.revenue_latest_annual_status = rev_res["latest_annual_status"]

    op_res = resolve_ttm_and_annual_flow(quarterly.get('operating_income', []), annual.get('operating_income', []), data_cutoff=data_cutoff)
    m.operating_income_ttm = op_res["ttm_value"]
    m.operating_income_ttm_status = op_res["ttm_status"]
    m.operating_income_latest_annual = op_res["latest_annual_value"]
    m.operating_income_latest_annual_status = op_res["latest_annual_status"]
    
    # 1. Capitalization (Market Cap & Multi-Class Reconciliation)
    from src.screening.multiclass_capitalization import resolve_issuer_capitalization

    cap_res = resolve_issuer_capitalization(
        canonical_issuer_key=sec_data.get("canonical_issuer_key", "") or sec_data.get("cik", ""),
        canonical_security_key=ticker,
        classes_included=market_data.get("classes_included") or sec_data.get("classes_included") or [ticker],
        class_shares=market_data.get("class_shares") or sec_data.get("class_shares"),
        class_prices=market_data.get("class_prices"),
        unlisted_convertible_classes=market_data.get("unlisted_convertible_classes"),
        point_in_time_share_facts=get_q('shares_outstanding_point_in_time') + get_q('shares_outstanding') + get_a('shares_outstanding_point_in_time') + get_a('shares_outstanding'),
        basic_weighted_avg_share_facts=get_q('shares_basic_weighted_avg') + get_a('shares_basic_weighted_avg'),
        diluted_weighted_avg_share_facts=get_q('shares_diluted_weighted_avg') + get_a('shares_diluted_weighted_avg'),
        primary_price=market_data.get('price', 0.0) or 0.0,
        primary_price_effective_at=market_data.get('price_effective_at', ''),
        primary_price_source=market_data.get('price_source', 'MARKET_DATA'),
        data_cutoff=data_cutoff,
    )

    m.canonical_issuer_key = cap_res["canonical_issuer_key"]
    m.canonical_security_key = cap_res["canonical_security_key"]
    m.classes_included = cap_res["classes_included"]
    m.class_shares = cap_res["class_shares"]
    m.class_prices = cap_res["class_prices"]
    m.issuer_total_shares = cap_res["issuer_total_shares"]
    m.issuer_market_cap = cap_res["issuer_market_cap"]
    m.market_cap_reconciliation_status = cap_res["market_cap_reconciliation_status"]
    m.shares_scope_classification = cap_res["shares_scope_classification"]

    m.shares_outstanding_point_in_time = float(cap_res["issuer_total_shares"]) if cap_res["issuer_total_shares"] is not None else 0.0
    m.shares_outstanding_source_tag = cap_res["raw_point_in_time_shares_tag"] or ""
    m.shares_outstanding_date = cap_res["raw_point_in_time_shares_date"] or ""

    m.price = market_data.get('price', 0.0) or 0.0
    m.price_effective_at = market_data.get('price_effective_at', '')
    m.price_source = market_data.get('price_source', 'MARKET_DATA')

    if cap_res["issuer_market_cap"] is not None and cap_res["issuer_market_cap"] > 0:
        m.market_cap = float(cap_res["issuer_market_cap"])
        m.market_cap_effective_at = m.price_effective_at
        m.market_cap_source = f"{cap_res['calculation_source']} ({m.price_source} * {m.shares_outstanding_source_tag or 'SEC_SHARES'})"
        m.market_cap_status = "POINT_IN_TIME_CALCULATED"
    else:
        m.market_cap = 0.0
        m.market_cap_status = cap_res["market_cap_reconciliation_status"]
        
    # 2. Growth (Revenue TTM YoY)
    rev_ttm, rev_q_curr, _ = calculate_strict_ttm(get_q('revenue'), offset_years=0)
    rev_ttm_prior, rev_q_prior, _ = calculate_strict_ttm(get_q('revenue'), offset_years=1)
    
    m.revenue_quarters_current_count = rev_q_curr
    m.revenue_quarters_prior_count = rev_q_prior
    
    if rev_q_curr == 4 and rev_q_prior == 4 and m.revenue_ttm is not None and rev_ttm_prior is not None:
        m.revenue_ttm_prior = rev_ttm_prior
        if rev_ttm_prior > 0:
            m.revenue_growth_ttm_yoy = (m.revenue_ttm / rev_ttm_prior) - 1.0
            
            if m.revenue_growth_ttm_yoy > gates["min_revenue_growth_ttm_yoy"]:
                m.revenue_gate_status = GateStatus.PASS
            else:
                m.revenue_gate_status = GateStatus.FAIL_VALUE
        else:
            m.revenue_gate_status = GateStatus.FAIL_INCONSISTENT_DATA
        m.revenue_data_confidence = ConfidenceLevel.HIGH
    else:
        m.revenue_gate_status = GateStatus.FAIL_INSUFFICIENT_HISTORY
        m.revenue_data_confidence = ConfidenceLevel.LOW
        m.insufficient_history_fields.append("revenue")

    rev_ttm_prev_w, rev_q_prev_w, _ = calculate_strict_ttm(get_q('revenue'), offset_quarters=1)
    rev_ttm_prev_prior, rev_q_prev_prior, _ = calculate_strict_ttm(get_q('revenue'), offset_quarters=5)
    if rev_q_prev_w == 4 and rev_q_prev_prior == 4 and rev_ttm_prev_w is not None and rev_ttm_prev_prior is not None and rev_ttm_prev_prior > 0:
        m.revenue_growth_ttm_yoy_previous_quarter_window = (rev_ttm_prev_w / rev_ttm_prev_prior) - 1.0
    else:
        m.revenue_growth_ttm_yoy_previous_quarter_window = None

    # 3. Dilution (TTM YoY)
    dil_facts = get_q('shares_diluted_weighted_avg')
    if not dil_facts: dil_facts = get_q('shares_basic_weighted_avg')
    if not dil_facts: dil_facts = get_a('shares_diluted_weighted_avg')
    if not dil_facts: dil_facts = get_a('shares_basic_weighted_avg')
    
    dil_ttm, dil_q_curr, _ = calculate_strict_ttm(dil_facts, is_average=True, offset_years=0)
    dil_ttm_prior, dil_q_prior, _ = calculate_strict_ttm(dil_facts, is_average=True, offset_years=1)
    
    m.dilution_quarters_current_count = dil_q_curr
    m.dilution_quarters_prior_count = dil_q_prior
    
    if dil_q_curr == 4 and dil_q_prior == 4 and dil_ttm is not None and dil_ttm_prior is not None and dil_ttm_prior > 0:
        m.diluted_shares_ttm = dil_ttm
        m.diluted_shares_ttm_prior = dil_ttm_prior
        m.dilution_ttm_yoy = (dil_ttm / dil_ttm_prior) - 1.0
        m.dilution_data_confidence = ConfidenceLevel.HIGH
        
        if m.dilution_ttm_yoy <= gates["max_dilution_ttm_yoy"]:
            m.dilution_gate_status = GateStatus.PASS
        else:
            m.dilution_gate_status = GateStatus.FAIL_VALUE
    else:
        m.dilution_gate_status = GateStatus.FAIL_INSUFFICIENT_HISTORY
        m.dilution_data_confidence = ConfidenceLevel.LOW
        m.insufficient_history_fields.append("dilution")

    # 4. Solvency - Debt & Runway
    op_inc_flow = m.operating_income_ttm
    da_flow = calculate_ttm_flow(get_q('depreciation_and_amortization'))
    if op_inc_flow is not None and da_flow is not None:
        m.ebitda_ttm = op_inc_flow + da_flow
    else:
        m.ebitda_ttm = op_inc_flow
    
    cfo_flow = calculate_ttm_flow(get_q('operating_cash_flow'))
    cpx_flow = calculate_ttm_flow(get_q('capex'))
    if cfo_flow is not None and cpx_flow is not None:
        m.ttm_fcf = cfo_flow - abs(cpx_flow)
    else:
        m.ttm_fcf = None
    
    m.cash_and_equivalents = get_latest_balance_sheet_val(get_q('cash_and_equivalents'))
    m.short_term_investments = get_latest_balance_sheet_val(get_q('short_term_investments'))
    total_liquid = (m.cash_and_equivalents or 0.0) + (m.short_term_investments or 0.0)
    
    # Calculate Total Financial Debt with strict precedence (Requisito 12)
    st_debt_facts = get_q('short_term_debt')
    lt_debt_facts = get_q('long_term_debt')
    lease_facts = get_q('finance_lease_liability')
    
    # FOR MVP: If no tags for debt exist, assume 0.
    debt_tags_present = len(st_debt_facts) > 0 or len(lt_debt_facts) > 0 or len(lease_facts) > 0
    if not debt_tags_present:
        m.total_financial_debt = 0.0
        m.debt_assumed_zero = True
        m.debt_assumption_reason = "No financial debt tags reported"
        m.debt_data_confidence = ConfidenceLevel.MEDIUM
    else:
        st_val = get_latest_balance_sheet_val(st_debt_facts) or 0.0
        lt_val = get_latest_balance_sheet_val(lt_debt_facts) or 0.0
        lease_val = get_latest_balance_sheet_val(lease_facts) or 0.0
        
        lt_source_tag = ""
        if lt_debt_facts:
            sorted_lt = sorted(lt_debt_facts, key=lambda x: parse_date(x['end']), reverse=True)
            if sorted_lt:
                lt_source_tag = sorted_lt[0].get('source_tag', '').lower()
                
        # Deduplication: if long term debt is explicitly a combined tag, do not add lease_val
        combined_tags = ['longtermdebtandcapitalleaseobligations']
        if lt_source_tag in combined_tags:
            m.total_financial_debt = st_val + lt_val
        else:
            m.total_financial_debt = st_val + lt_val + lease_val
            
        m.debt_data_confidence = ConfidenceLevel.HIGH

    m.net_debt = m.total_financial_debt - total_liquid
    
    # Calculate Runway (FCF = CFO - Capex)
    cfo_qs = build_discrete_quarters(get_q('operating_cash_flow'))
    capex_qs = build_discrete_quarters(get_q('capex'))
    
    burn_quarters = []
    # Match CFO and Capex by end date
    cfo_map = {q['end']: q for q in cfo_qs[:4]}
    capex_map = {q['end']: q for q in capex_qs[:4]}
    
    valid_q_count = 0
    for end_date in list(cfo_map.keys()):
        if end_date in capex_map:
            valid_q_count += 1
            cfo_val = cfo_map[end_date]['val']
            capex_val = abs(capex_map[end_date]['val']) # always positive outflow
            fcf = cfo_val - capex_val
            if fcf < 0:
                burn_quarters.append(abs(fcf))
                
    m.valid_burn_quarters = valid_q_count
    m.recent_negative_fcf_quarters = len(burn_quarters)
    m.negative_fcf_quarters = len(burn_quarters)
    
    if valid_q_count >= 3 and m.ttm_fcf is not None:
        m.cash_burning = (m.ttm_fcf < 0)
        if m.ttm_fcf < 0:
            if len(burn_quarters) > 0:
                m.average_quarterly_burn = sum(burn_quarters) / len(burn_quarters)
            else:
                m.average_quarterly_burn = abs(m.ttm_fcf) / 4.0
                
            if m.average_quarterly_burn > 0:
                m.cash_runway_months = (total_liquid / m.average_quarterly_burn) * 3.0
                m.cash_runway_status = EvaluationStatus.PASS if m.cash_runway_months >= gates["min_cash_runway_months"] else EvaluationStatus.FAIL
            else:
                m.cash_runway_months = None
                m.cash_runway_status = EvaluationStatus.INSUFFICIENT_DATA
            m.runway_data_confidence = ConfidenceLevel.HIGH
        else:
            m.cash_runway_months = None
            m.cash_runway_status = EvaluationStatus.NOT_APPLICABLE
            m.average_quarterly_burn = 0.0
            m.runway_data_confidence = ConfidenceLevel.HIGH
    else:
        m.cash_burning = None
        m.cash_runway_months = None
        m.cash_runway_status = EvaluationStatus.INSUFFICIENT_DATA
        m.runway_data_confidence = ConfidenceLevel.LOW
        m.insufficient_history_fields.append("cash_runway")

    if m.ebitda_ttm is not None and m.ebitda_ttm > 0:
        m.solvency_branch = "EBITDA_POSITIVE"
        if m.net_debt <= 0:
            m.net_debt_to_ebitda = 0.0
            m.solvency_gate_status = GateStatus.PASS
        else:
            m.net_debt_to_ebitda = m.net_debt / m.ebitda_ttm
            if m.net_debt_to_ebitda <= gates["max_net_debt_to_ebitda"]:
                m.solvency_gate_status = GateStatus.PASS
            else:
                m.solvency_gate_status = GateStatus.FAIL_VALUE
    else:
        if m.cash_burning is True:
            m.solvency_branch = "EBITDA_NEGATIVE_BURNING"
            if m.cash_runway_months is not None:
                if m.cash_runway_months >= gates["min_cash_runway_months"]:
                    m.solvency_gate_status = GateStatus.PASS
                else:
                    m.solvency_gate_status = GateStatus.FAIL_VALUE
            else:
                m.solvency_gate_status = GateStatus.FAIL_INSUFFICIENT_HISTORY
        elif m.cash_burning is False:
            m.solvency_branch = "EBITDA_NEGATIVE_NON_BURNING"
            if m.net_debt is not None:
                if m.net_debt <= 0:
                    m.solvency_gate_status = GateStatus.PASS
                else:
                    m.solvency_gate_status = GateStatus.FAIL_VALUE
            else:
                m.solvency_gate_status = GateStatus.FAIL_MISSING_DATA
        else:
            m.solvency_branch = "EBITDA_NEGATIVE_UNKNOWN"
            m.solvency_gate_status = GateStatus.FAIL_INSUFFICIENT_HISTORY

    # Adv
    m.adv_20d = market_data.get('adv20d')
    if m.adv_20d is None:
        m.liquidity_alert = "Unknown"
    elif m.adv_20d < gates["low_liquidity_adv_20d_usd"]:
        m.liquidity_alert = "True"
    else:
        m.liquidity_alert = "False"
        
    # Legacy fields for completeness
    m.ttm_net_income = calculate_ttm_flow(get_q('net_income'))
    gp_val, _, _ = calculate_strict_ttm(get_q('gross_profit'))
    m.gross_profit_ttm = gp_val
    sbc_val, _, _ = calculate_strict_ttm(get_q('stock_based_compensation'))
    m.stock_based_compensation_ttm = sbc_val
    m.revenue_growth_yoy = m.revenue_growth_ttm_yoy
    m.diluted_shares_growth_yoy = m.dilution_ttm_yoy
    m.fcf_margin = (m.ttm_fcf / m.revenue_ttm) if (m.revenue_ttm and m.revenue_ttm > 0 and m.ttm_fcf is not None) else None
    
    ttm_revenue_3y_ago = calculate_ttm_flow(get_q('revenue'), offset_years=3)
    if ttm_revenue_3y_ago is not None and ttm_revenue_3y_ago > 0 and m.revenue_ttm and m.revenue_ttm > 0:
        m.revenue_cagr_3y = (m.revenue_ttm / ttm_revenue_3y_ago) ** (1/3) - 1.0
    else:
        m.revenue_cagr_3y = None
        
    ttm_op_income = op_inc_flow
    ttm_tax = calculate_ttm_flow(get_q('income_tax_expense')) or 0.0
    ttm_pre_tax = calculate_ttm_flow(get_q('income_before_tax'))
    wacc_cfg = screening_wacc()
    effective_tax_rate = wacc_cfg["default_tax_rate"]
    if ttm_pre_tax is not None and ttm_pre_tax > 0:
        effective_tax_rate = max(0.0, min(1.0, ttm_tax / ttm_pre_tax))
    nopat = (ttm_op_income * (1.0 - effective_tax_rate)) if ttm_op_income is not None else None
    
    total_assets = get_latest_balance_sheet_val(get_q('total_assets'))
    cash = m.cash_and_equivalents if m.cash_and_equivalents is not None else 0.0
    curr_liab = get_latest_balance_sheet_val(get_q('total_current_liabilities'))
    st_debt = get_latest_balance_sheet_val(get_q('short_term_debt')) or 0.0
    if total_assets is not None and curr_liab is not None and nopat is not None:
        invested_capital = total_assets - cash - (curr_liab - st_debt)
        if invested_capital > 0:
            m.roic = nopat / invested_capital
        else:
            m.roic = None
    else:
        m.roic = None
        
    m.wacc = wacc_override if wacc_override else wacc_cfg["default_wacc"]
    beta = market_data.get('beta')
    if beta and beta > 0 and m.market_cap > 0:
        cost_of_equity = wacc_cfg["risk_free_rate"] + beta * wacc_cfg["equity_risk_premium"]
        int_flow = calculate_ttm_flow(get_q('interest_expense'))
        interest_exp = abs(int_flow) if int_flow is not None else 0.0
        cost_of_debt = wacc_cfg["default_cost_of_debt"]
        total_debt = m.total_financial_debt if m.total_financial_debt else 0.0
        if total_debt > 0 and interest_exp > 0:
            implied_cost_of_debt = interest_exp / total_debt
            cost_of_debt = max(wacc_cfg["cost_of_debt_bounds"][0], min(wacc_cfg["cost_of_debt_bounds"][1], implied_cost_of_debt))
            
        weight_equity = m.market_cap / (m.market_cap + total_debt)
        weight_debt = total_debt / (m.market_cap + total_debt)
        m.wacc = (weight_equity * cost_of_equity) + (weight_debt * cost_of_debt * (1.0 - effective_tax_rate))
        
    if m.roic is not None:
        m.roic_wacc_spread = m.roic - m.wacc
        
    ttm_ocf_3y = calculate_ttm_flow(get_q('operating_cash_flow'), offset_years=3)
    cpx_3y = calculate_ttm_flow(get_q('capex'), offset_years=3)
    ttm_capex_3y = abs(cpx_3y) if cpx_3y is not None else None
    ttm_fcf_3y = (ttm_ocf_3y - ttm_capex_3y) if (ttm_ocf_3y is not None and ttm_capex_3y is not None) else None
    
    # get 3y ago shares
    shares_facts = get_q('shares_diluted_weighted_avg')
    if not shares_facts: shares_facts = get_q('shares_basic_weighted_avg')
    if not shares_facts: shares_facts = get_a('shares_diluted_weighted_avg')
    if not shares_facts: shares_facts = get_a('shares_basic_weighted_avg')
    
    shares_now = 0.0
    shares_3y = 0.0
    if shares_facts:
        qs_now = build_discrete_quarters(shares_facts, is_average=True)
        if len(qs_now) >= 4:
            days = sum(q['days'] for q in qs_now[:4])
            if days > 0: shares_now = sum(q['val'] * q['days'] for q in qs_now[:4]) / days
            
        latest_end = qs_now[0]['end'] if qs_now else None
        if latest_end:
            target_shift = 3 * 365
            qs_3y = [q for q in qs_now if (latest_end - q['end']).days >= target_shift - 15]
            if len(qs_3y) >= 4:
                days = sum(q['days'] for q in qs_3y[:4])
                if days > 0: shares_3y = sum(q['val'] * q['days'] for q in qs_3y[:4]) / days
                
    if shares_3y > 0 and shares_now > 0:
        ratio_3y = shares_now / shares_3y
        if ratio_3y >= 2.0 or ratio_3y <= 0.5:
            m.calculation_warnings.append("SHARE_SERIES_DISCONTINUITY")
            m.insufficient_history_fields.append("SHARE_SERIES_DISCONTINUITY")
            m.revenue_per_share_cagr_3y = None
            m.fcf_share_cagr_3y = None
        else:
            if m.ttm_fcf is not None and ttm_fcf_3y is not None:
                fcf_share_now = m.ttm_fcf / shares_now
                fcf_share_3y = ttm_fcf_3y / shares_3y
                if fcf_share_3y > 0 and fcf_share_now > 0:
                    m.fcf_share_cagr_3y = (fcf_share_now / fcf_share_3y) ** (1/3) - 1.0
                elif fcf_share_3y <= 0 and fcf_share_now > 0:
                    m.is_turnaround = True
            else:
                m.fcf_share_cagr_3y = None

            if m.revenue_ttm and ttm_revenue_3y_ago and m.revenue_ttm > 0 and ttm_revenue_3y_ago > 0:
                rps_now = m.revenue_ttm / shares_now
                rps_3y = ttm_revenue_3y_ago / shares_3y
                if rps_now > 0 and rps_3y > 0:
                    m.revenue_per_share_cagr_3y = (rps_now / rps_3y) ** (1/3) - 1.0

    ttm_gp_3y = calculate_ttm_flow(get_q('gross_profit'), offset_years=3)
    if ttm_gp_3y is not None and ttm_gp_3y > 0 and m.gross_profit_ttm and m.gross_profit_ttm > 0:
        m.gross_profit_cagr_3y = (m.gross_profit_ttm / ttm_gp_3y) ** (1/3) - 1.0
    else:
        m.gross_profit_cagr_3y = None

    filtered_annual_for_roic = {k: get_a(k) for k in annual}
    obs, stability = calculate_historical_annual_roic(filtered_annual_for_roic)
    m.roic_historical_observations = obs
    m.roic_historical_stability = stability

    # Overall Confidence
    confidences = [m.revenue_data_confidence, m.dilution_data_confidence]
    if m.solvency_branch == "EBITDA_POSITIVE":
        confidences.append(m.debt_data_confidence)
    else:
        confidences.append(m.runway_data_confidence)
        
    if ConfidenceLevel.LOW in confidences:
        m.data_confidence = ConfidenceLevel.LOW
    elif ConfidenceLevel.MEDIUM in confidences:
        m.data_confidence = ConfidenceLevel.MEDIUM
    elif all(c == ConfidenceLevel.HIGH for c in confidences):
        m.data_confidence = ConfidenceLevel.HIGH
    else:
        m.data_confidence = ConfidenceLevel.UNKNOWN


    # --- Sector-Specific Metrics ---
    
    # Banks
    m.provision_for_credit_losses_ttm, _, _ = calculate_strict_ttm(get_q('provision_for_credit_losses'))
    m.loans_and_leases = get_latest_balance_sheet_val(get_q('loans_and_leases'))
    m.noninterest_expense_ttm, _, _ = calculate_strict_ttm(get_q('noninterest_expense'))
    m.noninterest_income_ttm, _, _ = calculate_strict_ttm(get_q('noninterest_income'))
    m.interest_income_ttm, _, _ = calculate_strict_ttm(get_q('interest_and_dividend_income'))
    
    # Tangible Book Value Growth
    def get_tbv(offset_years=0):
        equity = get_latest_balance_sheet_val(get_q('stockholders_equity'), offset_years=offset_years)
        if not equity: return None
        goodwill = get_latest_balance_sheet_val(get_q('goodwill'), offset_years=offset_years) or 0.0
        intangibles = get_latest_balance_sheet_val(get_q('intangible_assets'), offset_years=offset_years) or 0.0
        return equity - goodwill - intangibles

    tbv_0 = get_tbv(0)
    tbv_1 = get_tbv(1)
    
    m.tbv_per_share_growth_yoy = None
    if tbv_0 and tbv_1 and tbv_1 > 0 and m.diluted_shares_ttm and m.diluted_shares_ttm_prior:
        tbv_ps_0 = tbv_0 / m.diluted_shares_ttm
        tbv_ps_1 = tbv_1 / m.diluted_shares_ttm_prior
        if tbv_ps_1 > 0:
            m.tbv_per_share_growth_yoy = (tbv_ps_0 / tbv_ps_1) - 1.0

    m.efficiency_ratio_ttm = None
    if m.noninterest_expense_ttm is not None and m.noninterest_income_ttm is not None and m.interest_income_ttm is not None:
        total_rev_bank = m.noninterest_income_ttm + m.interest_income_ttm
        if total_rev_bank > 0:
            m.efficiency_ratio_ttm = m.noninterest_expense_ttm / total_rev_bank
            
    m.provision_to_loans = None
    if m.provision_for_credit_losses_ttm is not None and m.loans_and_leases and m.loans_and_leases > 0:
        m.provision_to_loans = m.provision_for_credit_losses_ttm / m.loans_and_leases

    # Insurance
    m.incurred_claims_ttm, _, _ = calculate_strict_ttm(get_q('incurred_claims'))
    m.premiums_earned_ttm, _, _ = calculate_strict_ttm(get_q('premiums_earned'))
    
    m.combined_ratio_ttm = None
    if m.incurred_claims_ttm is not None and m.noninterest_expense_ttm is not None and m.premiums_earned_ttm and m.premiums_earned_ttm > 0:
        m.combined_ratio_ttm = (m.incurred_claims_ttm + m.noninterest_expense_ttm) / m.premiums_earned_ttm


    # Cyclical Normalization (Mining/Energy/Utilities)
    from src.screening.strategy_loader import sector_profiles
    norm_years = sector_profiles()["CYCLICAL"]["normalization_years"]
    op_inc_norm = calculate_multiyear_avg_flow(get_q('operating_income'), norm_years)
    da_norm = calculate_multiyear_avg_flow(get_q('depreciation_and_amortization'), norm_years)
    if op_inc_norm is not None and da_norm is not None:
        m.normalized_ebitda = op_inc_norm + da_norm
        
    m.normalized_revenue = calculate_multiyear_avg_flow(get_q('revenues'), norm_years)
    
    cfo_norm = calculate_multiyear_avg_flow(get_q('operating_cash_flow'), norm_years)
    capex_norm = calculate_multiyear_avg_flow(get_q('capex'), norm_years)
    if cfo_norm is not None and capex_norm is not None:
        m.normalized_fcf = cfo_norm - capex_norm

    # Biotech
    m.rnd_ttm, _, _ = calculate_strict_ttm(get_q('research_and_development'))
    m.rnd_ttm_prior, _, _ = calculate_strict_ttm(get_q('research_and_development'), offset_years=1)
    m.rnd_growth_ttm_yoy = None
    if m.rnd_ttm and m.rnd_ttm_prior and m.rnd_ttm_prior > 0:
        m.rnd_growth_ttm_yoy = (m.rnd_ttm / m.rnd_ttm_prior) - 1.0
        
    m.cash_from_financing_ttm, _, _ = calculate_strict_ttm(get_q('cash_from_financing'))
    m.financing_cash_per_new_share = None
    if m.cash_from_financing_ttm and m.cash_from_financing_ttm > 0:
        if m.diluted_shares_ttm and m.diluted_shares_ttm_prior:
            new_shares = m.diluted_shares_ttm - m.diluted_shares_ttm_prior
            if new_shares > 0:
                m.financing_cash_per_new_share = m.cash_from_financing_ttm / new_shares

    return m


