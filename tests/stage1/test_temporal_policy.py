import pytest
from datetime import datetime, date
from src.stage1.temporal.temporal_policy import TemporalPolicyEngine


def test_temporal_policy_weekday():
    engine = TemporalPolicyEngine()
    # Wednesday 2024-07-24 at 10:00 AM ET (regular trading hours)
    # T = 2024-07-24 (Wednesday)
    # First valid T+1 trading day = 2024-07-25 (Thursday)
    filing = "2024-07-24T10:00:00-04:00"
    first_valid = engine.get_first_valid_trading_date_t1(filing)
    assert first_valid == date(2024, 7, 25)

    # Valid price on Thursday 2024-07-25
    res = engine.validate_price_timestamp("MSFT", filing, "2024-07-25T16:00:00-04:00")
    assert res.status == "VALID"
    assert res.is_valid is True

    # Lookahead violation on Wednesday 2024-07-24
    res_bad = engine.validate_price_timestamp("MSFT", filing, "2024-07-24T16:00:00-04:00")
    assert res_bad.status == "LOOKAHEAD_VIOLATION"
    assert res_bad.is_valid is False


def test_temporal_policy_after_hours_and_weekend():
    engine = TemporalPolicyEngine()
    # Friday after hours: 2024-07-26 at 17:30 ET
    # Session T = Monday 2024-07-29
    # First valid T+1 = Tuesday 2024-07-30
    filing = "2024-07-26T17:30:00-04:00"
    first_valid = engine.get_first_valid_trading_date_t1(filing)
    assert first_valid == date(2024, 7, 30)

    # Price on Monday is rejected
    res_mon = engine.validate_price_timestamp("TEST", filing, "2024-07-29T16:00:00-04:00")
    assert res_mon.status == "LOOKAHEAD_VIOLATION"

    # Price on Tuesday is valid
    res_tue = engine.validate_price_timestamp("TEST", filing, "2024-07-30T16:00:00-04:00")
    assert res_tue.status == "VALID"


def test_temporal_policy_holiday_labor_day():
    engine = TemporalPolicyEngine()
    # Labor Day 2024 was Monday Sept 2, 2024.
    # Filing on Friday Aug 30, 2024 at 18:00 ET (after hours)
    # Next session T = Tuesday Sept 3, 2024 (skipping weekend and Labor Day Monday)
    # T+1 = Wednesday Sept 4, 2024
    filing = "2024-08-30T18:00:00-04:00"
    first_valid = engine.get_first_valid_trading_date_t1(filing)
    assert first_valid == date(2024, 9, 4)
