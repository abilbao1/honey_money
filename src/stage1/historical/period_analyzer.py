from datetime import datetime
from typing import Optional, Tuple
from src.stage1.historical.models import PeriodQuality

def parse_date(d_str: str) -> Optional[datetime]:
    if not d_str:
        return None
    try:
        return datetime.strptime(d_str, "%Y-%m-%d")
    except Exception:
        return None

def compute_period_length_days(start_str: Optional[str], end_str: Optional[str]) -> Optional[int]:
    if not start_str or not end_str:
        return None
    start = parse_date(start_str)
    end = parse_date(end_str)
    if not start or not end:
        return None
    return (end - start).days

def classify_period_quality(
    days: Optional[int],
    form: str,
    fp: str,
    entity_uses_53_weeks: bool = False
) -> Tuple[PeriodQuality, bool]:
    """
    Classifies the quality and comparability of an annual financial reporting period.
    Returns (PeriodQuality, is_comparable: bool).
    """
    form_clean = form.upper() if form else ""
    
    # 1. Check for explicit Transition Reports
    if "10-KT" in form_clean or "10-K/T" in form_clean:
        if days and days < 350:
            return PeriodQuality.SHORT_TRANSITION_PERIOD, False
        elif days and days > 378:
            return PeriodQuality.LONG_TRANSITION_PERIOD, False
        else:
            return PeriodQuality.FISCAL_YEAR_CHANGE, False

    # If duration is missing (e.g. instant point in time), standard fiscal year assumption
    if days is None:
        return PeriodQuality.NORMAL_FISCAL_YEAR, True

    # 2. Check duration ranges
    if 368 <= days <= 378 and (entity_uses_53_weeks or days == 371):
        return PeriodQuality.FIFTY_THREE_WEEK_YEAR, True

    if 350 <= days <= 375:
        return PeriodQuality.NORMAL_FISCAL_YEAR, True

    if days < 350:
        if days <= 120:
            return PeriodQuality.PARTIAL_PERIOD, False
        return PeriodQuality.SHORT_TRANSITION_PERIOD, False

    if days > 378:
        return PeriodQuality.LONG_TRANSITION_PERIOD, False

    return PeriodQuality.NON_COMPARABLE_PERIOD, False
