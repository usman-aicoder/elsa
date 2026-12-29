"""Dates in the configured timezone. The Pi is the authority on time."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

WEEK_STARTS = {"mon": 0, "sun": 6}


def now_local(tz: str) -> datetime:
    return datetime.now(ZoneInfo(tz))


def week_bounds(day: date, week_start: str = "mon") -> tuple[date, date]:
    """First and last day (inclusive) of the week containing `day`."""
    offset = (day.weekday() - WEEK_STARTS[week_start]) % 7
    start = day - timedelta(days=offset)
    return start, start + timedelta(days=6)


def month_bounds(day: date) -> tuple[date, date]:
    start = day.replace(day=1)
    next_month = (start + timedelta(days=32)).replace(day=1)
    return start, next_month - timedelta(days=1)
