"""Temporal Policy Engine for Investment OS & Federales.

Enforces strict point-in-time temporal validation avoiding lookahead bias:
- T+1 Trading Calendar (NYSE/NASDAQ using pandas USFederalHolidayCalendar).
- SEC Acceptance timestamp vs Market Price timestamp validation.
- Flags LOOKAHEAD_VIOLATION if price precedes SEC acceptance or allowable trading window.
"""

from datetime import datetime, date, time
from typing import Optional, Dict, Any, Union
import zoneinfo
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from pandas.tseries.offsets import CustomBusinessDay
from pydantic import BaseModel, ConfigDict, Field


class TemporalValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str  # "VALID", "BORDERLINE", "LOOKAHEAD_VIOLATION", "INSUFFICIENT_TIMESTAMPS"
    ticker: str
    sec_acceptance_datetime: Optional[str] = None
    market_price_datetime: Optional[str] = None
    first_valid_trading_date: Optional[str] = None
    policy_applied: str = "T_PLUS_1_TRADING_DAY"
    is_valid: bool
    violations: list[str] = Field(default_factory=list)
    details: Dict[str, Any] = Field(default_factory=dict)


class TemporalPolicyEngine:
    def __init__(self):
        self.ny_tz = zoneinfo.ZoneInfo("America/New_York")
        self.utc_tz = zoneinfo.ZoneInfo("UTC")
        self.us_bday = CustomBusinessDay(calendar=USFederalHolidayCalendar())

    def get_next_trading_day(self, dt: Union[datetime, date, str]) -> date:
        """Returns the next valid NYSE trading day after the given date."""
        if isinstance(dt, str):
            ts = pd.Timestamp(dt[:10])
        elif isinstance(dt, datetime):
            ts = pd.Timestamp(dt.date())
        else:
            ts = pd.Timestamp(dt)

        next_bday = ts + self.us_bday
        return next_bday.date()

    def get_first_valid_trading_date_t1(
        self,
        sec_acceptance: Union[datetime, str],
    ) -> date:
        """
        Determines the first eligible market pricing date under T+1 policy.
        If filing is accepted after market close (16:00 ET) or on a non-trading day,
        it counts as having occurred after the session, so the next trading day is T,
        and T+1 is the following trading day.
        If filing is accepted before 16:00 ET on a trading day, T is that day,
        and the first allowable pricing date under conservative T+1 is the next trading day.
        """
        if isinstance(sec_acceptance, str):
            # Parse ISO string
            try:
                dt = datetime.fromisoformat(sec_acceptance.replace("Z", "+00:00"))
            except Exception:
                dt = pd.Timestamp(sec_acceptance).to_pydatetime()
        else:
            dt = sec_acceptance

        # Convert to NY time
        if dt.tzinfo is None:
            dt_ny = dt.replace(tzinfo=self.utc_tz).astimezone(self.ny_tz)
        else:
            dt_ny = dt.astimezone(self.ny_tz)

        filing_date = dt_ny.date()
        filing_time = dt_ny.time()

        # Check if filing_date is a trading day
        is_trading_day = bool(len(pd.date_range(filing_date, filing_date, freq=self.us_bday)) > 0)

        # Market close is 16:00 ET
        market_close = time(16, 0, 0)
        after_hours = filing_time >= market_close

        if is_trading_day and not after_hours:
            # Filed during or before market hours on trading day T
            # T+1 trading day is the immediately following trading day
            first_valid = self.get_next_trading_day(filing_date)
        else:
            # Filed after market close or on holiday/weekend.
            # Next trading session is session T; conservative T+1 is session T+1
            session_t = self.get_next_trading_day(filing_date) if not is_trading_day else self.get_next_trading_day(filing_date)
            # Under strict T+1 after the information becomes publicly tradable:
            first_valid = self.get_next_trading_day(session_t)

        return first_valid

    def validate_price_timestamp(
        self,
        ticker: str,
        sec_acceptance: Optional[Union[datetime, str]],
        price_timestamp: Optional[Union[datetime, str]],
        allow_same_day_if_verified: bool = False,
    ) -> TemporalValidationResult:
        """
        Validates whether market price timestamp satisfies the temporal policy.
        """
        if not sec_acceptance or not price_timestamp:
            return TemporalValidationResult(
                status="INSUFFICIENT_TIMESTAMPS",
                ticker=ticker,
                sec_acceptance_datetime=str(sec_acceptance) if sec_acceptance else None,
                market_price_datetime=str(price_timestamp) if price_timestamp else None,
                is_valid=False,
                violations=["Missing sec_acceptance or price_timestamp."],
            )

        # Parse price timestamp
        if isinstance(price_timestamp, str):
            try:
                p_dt = datetime.fromisoformat(price_timestamp.replace("Z", "+00:00"))
            except Exception:
                p_dt = pd.Timestamp(price_timestamp).to_pydatetime()
        else:
            p_dt = price_timestamp

        if p_dt.tzinfo is None:
            p_dt_ny = p_dt.replace(tzinfo=self.utc_tz).astimezone(self.ny_tz)
        else:
            p_dt_ny = p_dt.astimezone(self.ny_tz)

        price_date = p_dt_ny.date()

        first_valid_date = self.get_first_valid_trading_date_t1(sec_acceptance)

        sec_str = str(sec_acceptance)
        price_str = str(price_timestamp)
        first_valid_str = first_valid_date.isoformat()

        if price_date >= first_valid_date:
            return TemporalValidationResult(
                status="VALID",
                ticker=ticker,
                sec_acceptance_datetime=sec_str,
                market_price_datetime=price_str,
                first_valid_trading_date=first_valid_str,
                is_valid=True,
                violations=[],
                details={
                    "price_date": price_date.isoformat(),
                    "first_valid_date": first_valid_str,
                    "delta_days": (price_date - first_valid_date).days,
                },
            )
        elif price_date == first_valid_date - pd.Timedelta(days=1) and allow_same_day_if_verified:
            return TemporalValidationResult(
                status="BORDERLINE",
                ticker=ticker,
                sec_acceptance_datetime=sec_str,
                market_price_datetime=price_str,
                first_valid_trading_date=first_valid_str,
                is_valid=True,
                violations=["Price date is preceding T+1 but accepted under same-day waiver."],
                details={
                    "price_date": price_date.isoformat(),
                    "first_valid_date": first_valid_str,
                },
            )
        else:
            return TemporalValidationResult(
                status="LOOKAHEAD_VIOLATION",
                ticker=ticker,
                sec_acceptance_datetime=sec_str,
                market_price_datetime=price_str,
                first_valid_trading_date=first_valid_str,
                is_valid=False,
                violations=[
                    f"LOOKAHEAD_BIAS: Price date ({price_date}) precedes first allowable trading date ({first_valid_date}) under T+1 policy."
                ],
                details={
                    "price_date": price_date.isoformat(),
                    "first_valid_date": first_valid_str,
                },
            )
