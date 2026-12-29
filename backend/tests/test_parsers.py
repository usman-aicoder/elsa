from datetime import date, time
from decimal import Decimal

from app.storage.parsers import (
    parse_calendar,
    parse_expenses,
    parse_notes,
    parse_preferences,
    parse_reminders,
)


def test_empty_files_give_nothing_and_no_warnings():
    for parse in (parse_calendar, parse_reminders, parse_expenses, parse_notes):
        result = parse("")
        assert result.items == [] and result.warnings == []
    prefs, warnings = parse_preferences("")
    assert prefs.expense_categories == [] and warnings == []


def test_header_only_file():
    assert parse_calendar("# Calendar\n\n").items == []


def test_calendar_valid_lines():
    result = parse_calendar(
        "# Calendar\n"
        "- e-7f3a | 2026-10-30 | 09:00-10:00 | Dentist | Odenplan\n"
        "- e-91bc | 2026-11-02 | all-day | Birthday dinner |\n"
        "- e-2c41 | 2026-10-30 | 18:30 | Padel\n"
    )
    assert result.warnings == []
    dentist, birthday, padel = result.items
    assert (dentist.start, dentist.end, dentist.place) == (time(9), time(10), "Odenplan")
    assert birthday.all_day and birthday.place == "" and birthday.start is None
    assert padel.start == time(18, 30) and padel.end is None and padel.place == ""


def test_calendar_bad_lines_become_warnings_and_good_lines_survive():
    text = (
        "# Calendar\n"
        "- e-7f3a | 2026-10-30 | 09:00-10:00 | Dentist | Odenplan\n"
        "- e-0001 | 2026-13-01 | all-day | Bad month |\n"
        "- e-0002 | 2026-10-30 | 10:00-09:00 | Ends before start |\n"
        "- E-XYZ | 2026-10-30 | all-day | Bad id |\n"
        "- e-7f3a | 2026-10-31 | all-day | Duplicate id |\n"
        "- e-0003 | 2026-10-30\n"
        "Some stray text\n"
    )
    result = parse_calendar(text)
    assert [e.title for e in result.items] == ["Dentist"]
    reasons = [(w.line_no, w.reason) for w in result.warnings]
    assert [n for n, _ in reasons] == [3, 4, 5, 6, 7, 8]
    assert "bad date" in reasons[0][1]
    assert "not after start" in reasons[1][1]
    assert "bad id" in reasons[2][1]
    assert "duplicate id" in reasons[3][1]
    assert "at least 4 fields" in reasons[4][1]
    assert "not an entry line" in reasons[5][1]
    assert all(w.file == "calendar.md" for w in result.warnings)


def test_reminders_all_kinds():
    result = parse_reminders(
        "- r-34cd | 2026-10-31 18:00 | open | Call the plumber\n"
        "- r-9e01 | 2026-10-29 | open | Pay the bill\n"
        "- r-12ab | daily 08:00 | done 2026-10-29 | Water the plants\n"
        "- r-56ef | weekly fri 07:30 | open | Recycling\n"
    )
    assert result.warnings == []
    once, no_time, daily, weekly = result.items
    assert (once.kind, once.date, once.time, once.done_on) == (
        "once",
        date(2026, 10, 31),
        time(18),
        None,
    )
    assert no_time.time is None
    assert (daily.kind, daily.done_on) == ("daily", date(2026, 10, 29))
    assert (weekly.kind, weekly.weekday, weekly.time) == ("weekly", 4, time(7, 30))


def test_reminders_bad_lines():
    result = parse_reminders(
        "- r-0001 | weekly funday 07:30 | open | Bad weekday\n"
        "- r-0002 | daily | open | Missing time\n"
        "- r-0003 | daily 08:00 | finished | Bad status\n"
        "- r-0004 | daily 08:00 | done yesterday | Bad done date\n"
        "- r-0005 | daily 25:00 | open | Bad time\n"
    )
    assert result.items == []
    reasons = [w.reason for w in result.warnings]
    assert "bad weekday" in reasons[0]
    assert "expected 'YYYY-MM-DD HH:MM'" in reasons[1]
    assert "bad status" in reasons[2]
    assert "bad date" in reasons[3]
    assert "bad time" in reasons[4]


def test_expenses_valid_and_invalid():
    result = parse_expenses(
        "- x-a1b2 | 2026-10-27 | 240.00 | SEK | Groceries | ICA\n"
        "- x-c3d4 | 2026-10-27 | 49 | SEK | transport\n"
        "- x-0001 | 2026-10-27 | -5.00 | SEK | groceries |\n"
        "- x-0002 | 2026-10-27 | abc | SEK | groceries |\n"
        "- x-0003 | 2026-10-27 | 10.00 | sek | groceries |\n"
        "- x-0004 | 2026-10-27 | 10.00 | SEK |  |\n"
    )
    first, second = result.items
    assert first.amount == Decimal("240.00") and first.category == "groceries"
    assert second.note == "" and second.amount == Decimal("49")
    reasons = [w.reason for w in result.warnings]
    assert "positive" in reasons[0]
    assert "bad amount" in reasons[1]
    assert "bad currency" in reasons[2]
    assert "missing category" in reasons[3]


def test_last_field_keeps_pipes():
    notes = parse_notes("- n-e5f6 | 2026-10-27 14:05 | Code is 12|34\n")
    assert notes.items[0].text == "Code is 12|34"


def test_notes_bad_timestamp():
    result = parse_notes("- n-0001 | 27/10/2026 | Hello\n")
    assert result.items == [] and "bad timestamp" in result.warnings[0].reason


def test_preferences():
    prefs, warnings = parse_preferences(
        "# Preferences\n"
        "## Expense categories\n"
        "- groceries, transport, Eating Out\n"
        "## Dinner ideas\n"
        "- Lentil soup\n"
        "## News feeds\n"
        "- BBC | https://feeds.bbci.co.uk/news/rss.xml\n"
        "- Broken feed without url\n"
    )
    assert prefs.expense_categories == ["groceries", "transport", "eating out"]
    assert prefs.dinner_ideas == ["Lentil soup"]
    assert [f.name for f in prefs.news_feeds] == ["BBC"]
    assert len(warnings) == 1 and warnings[0].line_no == 8
