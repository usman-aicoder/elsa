from datetime import date, time

import pytest

from app.ai.when import resolve

TODAY = date(2026, 10, 30)  # Friday


@pytest.mark.parametrize(
    ("phrase", "day", "at"),
    [
        ("tomorrow at 9", date(2026, 10, 31), time(9)),
        ("tomorrow at 9am", date(2026, 10, 31), time(9)),
        ("today 18:30", TODAY, time(18, 30)),
        ("tonight", TODAY, time(20)),
        ("tomorrow morning", date(2026, 10, 31), time(9)),
        ("Friday", TODAY, None),  # today is Friday
        ("on Monday at 10", date(2026, 11, 2), time(10)),
        ("next Monday at 7:30", date(2026, 11, 2), time(7, 30)),
        ("next Friday", date(2026, 11, 6), None),
        ("this Sunday at 3pm", date(2026, 11, 1), time(15)),
        ("next week", date(2026, 11, 2), None),
        ("this weekend", date(2026, 10, 31), None),
        ("in 3 days", date(2026, 11, 2), None),
        ("in two weeks", date(2026, 11, 13), None),
        ("5 November at 14:00", date(2026, 11, 5), time(14)),
        ("November 5th 2pm", date(2026, 11, 5), time(14)),
        ("the 12th of November", date(2026, 11, 12), None),
        ("3 March", date(2027, 3, 3), None),  # already passed this year -> next year
        ("2026-12-24 17:00", date(2026, 12, 24), time(17)),
        ("Wednesday at 5", date(2026, 11, 4), time(17)),  # bare 1-6 means pm
        ("tomorrow at 12pm", date(2026, 10, 31), time(12)),
        ("tomorrow at 12am", date(2026, 10, 31), time(0)),
        ("tomorrow at 9.15", date(2026, 10, 31), time(9, 15)),
        ("day after tomorrow at noon", date(2026, 11, 1), time(12)),
    ],
)
def test_dates_and_times(phrase, day, at):
    w = resolve(phrase, TODAY)
    assert (w.date, w.time) == (day, at), phrase
    assert w.repeat is None


@pytest.mark.parametrize(
    ("phrase", "start", "end"),
    [
        ("tomorrow 9-10", time(9), time(10)),
        ("Monday 09:00-10:30", time(9), time(10, 30)),
        ("Friday from 2 to 4pm", time(14), time(16)),
        ("tomorrow 11 to 1", time(11), time(13)),
    ],
)
def test_time_ranges(phrase, start, end):
    w = resolve(phrase, TODAY)
    assert (w.time, w.end) == (start, end), phrase


@pytest.mark.parametrize(
    ("phrase", "repeat", "weekday", "at"),
    [
        ("every day at 8", "daily", None, time(8)),
        ("daily 08:00", "daily", None, time(8)),
        ("every Monday at 7:30", "weekly", 0, time(7, 30)),
        ("every week on Friday at 7", "weekly", 4, time(7)),
        ("Tuesdays at 6pm", "weekly", 1, time(18)),
    ],
)
def test_repeats(phrase, repeat, weekday, at):
    w = resolve(phrase, TODAY)
    assert (w.repeat, w.weekday, w.time, w.date) == (repeat, weekday, at, None)


def test_nothing_understood_leaves_fields_empty():
    w = resolve("sometime soon", TODAY)
    assert (w.date, w.time, w.repeat) == (None, None, None)


def test_past_dates_are_pointed_out():
    w = resolve("yesterday at 4pm", TODAY)
    assert w.date == date(2026, 10, 29)
    assert "in the past" in w.notes[0]


def test_impossible_date_is_pointed_out_not_guessed():
    w = resolve("31 November", TODAY)
    assert w.date is None and "not a real date" in w.notes[0]


def test_impossible_time_is_pointed_out():
    w = resolve("tomorrow at 25:00", TODAY)
    assert w.time is None and w.notes
