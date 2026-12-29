from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.timeutil import month_bounds, week_bounds

STOCKHOLM = ZoneInfo("Europe/Stockholm")


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 10, 30), (date(2026, 10, 26), date(2026, 11, 1))),  # week crosses month end
        (date(2026, 10, 26), (date(2026, 10, 26), date(2026, 11, 1))),  # Monday
        (date(2026, 11, 1), (date(2026, 10, 26), date(2026, 11, 1))),  # Sunday
        (date(2026, 12, 31), (date(2026, 12, 28), date(2027, 1, 3))),  # crosses year end
    ],
)
def test_week_bounds_monday_start(day, expected):
    assert week_bounds(day) == expected


def test_week_bounds_sunday_start():
    assert week_bounds(date(2026, 10, 30), "sun") == (date(2026, 10, 25), date(2026, 10, 31))


def test_daylight_saving_week():
    # Clocks went back on Sunday 2026-10-25 at 03:00. The 25-hour Sunday belongs to its week.
    assert week_bounds(date(2026, 10, 25)) == (date(2026, 10, 19), date(2026, 10, 25))
    # 23:30 UTC on the 25th is already 00:30 on the 26th in Stockholm (UTC+1 after the change).
    local = datetime(2026, 10, 25, 23, 30, tzinfo=UTC).astimezone(STOCKHOLM)
    assert local.date() == date(2026, 10, 26)
    assert week_bounds(local.date())[0] == date(2026, 10, 26)
    # Before the change Stockholm is UTC+2: 22:30 UTC on the 24th is 00:30 on the 25th.
    local = datetime(2026, 10, 24, 22, 30, tzinfo=UTC).astimezone(STOCKHOLM)
    assert local.date() == date(2026, 10, 25)


def test_spring_daylight_saving_week():
    # Clocks go forward on Sunday 2026-03-29; that 23-hour day still ends its week.
    assert week_bounds(date(2026, 3, 29)) == (date(2026, 3, 23), date(2026, 3, 29))


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 10, 30), (date(2026, 10, 1), date(2026, 10, 31))),
        (date(2026, 11, 30), (date(2026, 11, 1), date(2026, 11, 30))),
        (date(2026, 12, 15), (date(2026, 12, 1), date(2026, 12, 31))),
        (date(2028, 2, 10), (date(2028, 2, 1), date(2028, 2, 29))),  # leap year
        (date(2026, 2, 28), (date(2026, 2, 1), date(2026, 2, 28))),
    ],
)
def test_month_bounds(day, expected):
    assert month_bounds(day) == expected
