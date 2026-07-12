"""NSE (India) regular-session market-hours helpers.

Does not account for exchange holidays — NSE publishes an annual holiday
calendar; add a date-exclusion list here if you need the watcher to also
skip those days automatically.
"""

from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)


def now_ist() -> datetime:
    return datetime.now(IST)


def is_market_open(dt: datetime | None = None) -> bool:
    """NSE regular session: Mon-Fri, 09:15-15:30 IST."""
    dt = dt or now_ist()
    if dt.weekday() >= 5:
        return False
    return MARKET_OPEN <= dt.time() <= MARKET_CLOSE


def is_opening_range(dt: datetime | None = None, minutes: int = 15) -> bool:
    """True during the first `minutes` of the session — many experienced
    intraday traders deliberately sit out this window because early prints
    are dominated by overnight/panic orders rather than a settled trend."""
    dt = dt or now_ist()
    if not is_market_open(dt):
        return False
    open_dt = dt.replace(hour=MARKET_OPEN.hour, minute=MARKET_OPEN.minute, second=0, microsecond=0)
    return (dt - open_dt).total_seconds() <= minutes * 60
