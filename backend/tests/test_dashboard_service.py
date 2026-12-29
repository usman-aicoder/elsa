from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from app.services.dashboard import money, reminders_for, reminders_next, upcoming, week_days
from app.storage.parsers import parse_calendar, parse_expenses, parse_reminders

SAMPLE = Path(__file__).resolve().parents[2] / "data-sample"
TODAY = date(2026, 10, 30)  # a Friday


def load(name, parse):
    result = parse((SAMPLE / name).read_text(encoding="utf-8"))
    assert result.warnings == [], f"data-sample/{name} must parse cleanly"
    return result.items


@pytest.fixture
def reminders():
    return load("reminders.md", parse_reminders)


def test_reminders_today(reminders):
    today = reminders_for(TODAY, reminders, "mon")
    assert [(r.id, r.overdue, r.done) for r in today] == [
        ("r-9e01", True, False),  # one-off from yesterday, still open
        ("r-56ef", False, False),  # weekly Friday 07:30
        ("r-12ab", False, False),  # daily, last done yesterday -> open again today
    ]


def test_daily_reminder_done_today():
    rs = parse_reminders("- r-12ab | daily 08:00 | done 2026-10-30 | Water the plants\n").items
    assert reminders_for(TODAY, rs, "mon")[0].done is True


def test_weekly_reminder_done_this_week_vs_last_week():
    this_week = parse_reminders("- r-56ef | weekly fri 07:30 | done 2026-10-30 | Bins\n").items
    last_week = parse_reminders("- r-56ef | weekly fri 07:30 | done 2026-10-23 | Bins\n").items
    assert reminders_for(TODAY, this_week, "mon")[0].done is True
    assert reminders_for(TODAY, last_week, "mon")[0].done is False
    assert reminders_for(date(2026, 10, 29), this_week, "mon") == []  # not a Friday


def test_done_one_off_shows_only_on_its_day():
    rs = parse_reminders("- r-0001 | 2026-10-30 | done 2026-10-30 | Done thing\n").items
    assert reminders_for(TODAY, rs, "mon")[0].done is True
    assert reminders_for(date(2026, 10, 31), rs, "mon") == []


def test_reminders_next_24_hours(reminders):
    at = datetime(2026, 10, 30, 19, 0)  # Friday evening
    rows = [(r.id, str(r.day), r.can_tick) for r in reminders_next(at, reminders, "mon")]
    assert rows == [
        ("r-9e01", "2026-10-29", True),  # overdue one-off first
        ("r-56ef", "2026-10-30", True),  # today 07:30, passed but still open
        ("r-12ab", "2026-10-30", True),  # today 08:00, still open
        ("r-12ab", "2026-10-31", False),  # tomorrow 08:00: within 24 h; tick it tomorrow
        ("r-34cd", "2026-10-31", True),  # one-off tomorrow 18:00
    ]


def test_reminders_next_keeps_today_and_adds_tomorrow_within_24_hours():
    rs = parse_reminders(
        "- r-12ab | daily 08:00 | done 2026-10-30 | Water the plants\n"
        "- r-0003 | 2026-10-31 20:00 | open | Later than 24 hours\n"
        "- r-0004 | 2026-10-31 | open | All day tomorrow\n"
    ).items
    at = datetime(2026, 10, 30, 12, 0)
    rows = [(r.id, str(r.day), r.done) for r in reminders_next(at, rs, "mon")]
    assert rows == [
        ("r-12ab", "2026-10-30", True),  # ticked today: stays, crossed out
        ("r-0004", "2026-10-31", False),
        ("r-12ab", "2026-10-31", False),
    ]


def test_week_strip():
    events = load("calendar.md", parse_calendar)
    week = week_days(TODAY, events, "mon")
    assert [d.date for d in week][0] == date(2026, 10, 26)
    assert [d.date for d in week][-1] == date(2026, 11, 1)
    friday = week[4]
    assert [e.title for e in friday.events] == ["Dentist", "Padel with Ali"]
    assert [e.title for e in week[5].events] == ["Halloween"]
    assert week[0].events == []


def test_all_day_events_come_first():
    events = parse_calendar(
        "- e-0001 | 2026-10-30 | 09:00 | Morning |\n- e-0002 | 2026-10-30 | all-day | Holiday |\n"
    ).items
    assert [e.title for e in week_days(TODAY, events, "mon")[4].events] == ["Holiday", "Morning"]


def test_upcoming_is_after_this_week():
    events = load("calendar.md", parse_calendar)
    assert [e.id for e in upcoming(TODAY, events, "mon")] == [
        "e-91bc",
        "e-3b8f",
        "e-c0de",
        "e-44f1",
    ]
    assert len(upcoming(TODAY, events, "mon", limit=2)) == 2


def test_money_matches_hand_calculation():
    expenses = load("expenses.md", parse_expenses)
    m = money(TODAY, expenses, "SEK", "mon")
    # Week 26 Oct - 1 Nov: groceries 240 + 89.50, transport 49 + 49, eating out 135
    assert m.week.total == Decimal("562.50")
    assert [(c.category, c.total) for c in m.week.by_category] == [
        ("groceries", Decimal("329.50")),
        ("eating out", Decimal("135.00")),
        ("transport", Decimal("98.00")),
    ]
    # October adds home 1250, health 320, groceries 412.30; the September expense is excluded
    assert m.month.total == Decimal("2544.80")
    assert m.month.by_category[0].category == "home"
    assert m.other_currency_count == 0


def test_money_skips_other_currencies():
    expenses = parse_expenses(
        "- x-0001 | 2026-10-30 | 10.00 | SEK | groceries |\n"
        "- x-0002 | 2026-10-30 | 5.00 | EUR | groceries |\n"
    ).items
    m = money(TODAY, expenses, "SEK", "mon")
    assert m.week.total == Decimal("10.00") and m.other_currency_count == 1


def test_money_empty():
    m = money(TODAY, [], "SEK", "mon")
    assert m.week.total == 0 and m.week.by_category == []


def test_money_trends_compare_like_for_like():
    rows = [
        ("2026-09-03", "100.00"),  # last month, before the 30th: counted
        ("2026-09-30", "50.00"),  # last month, the same day: counted
        ("2026-08-31", "999.00"),  # two months ago: not counted
        ("2026-10-20", "70.00"),  # last week (19-25 Oct) Tuesday: counted (by Friday)
        ("2026-10-24", "30.00"),  # last week Saturday: after "Friday", not counted
        ("2026-10-30", "12.00"),  # today
    ]
    expenses = parse_expenses(
        "".join(f"- x-{i:04} | {d} | {a} | SEK | groceries |\n" for i, (d, a) in enumerate(rows))
    ).items
    m = money(TODAY, expenses, "SEK", "mon")
    assert m.prev_month_to_date == Decimal("150.00")
    assert m.prev_week_to_date == Decimal("70.00")
    assert len(m.daily) == 14
    assert m.daily[0].date.isoformat() == "2026-10-17"
    assert (m.daily[-1].date, m.daily[-1].total) == (TODAY, Decimal("12.00"))
    assert m.daily[3].total == Decimal("70.00")  # 20 Oct


def test_prev_month_clamps_to_a_shorter_month():
    from app.services.dashboard import _prev_month_to_date

    start, end = _prev_month_to_date(date(2026, 3, 31))
    assert (start, end) == (date(2026, 2, 1), date(2026, 2, 28))
