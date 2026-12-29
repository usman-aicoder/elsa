from pathlib import Path

import pytest

from app.storage import parsers, render

SAMPLE = Path(__file__).resolve().parents[2] / "data-sample"

CASES = [
    ("calendar.md", parsers.parse_calendar, render.event_line),
    ("reminders.md", parsers.parse_reminders, render.reminder_line),
    ("expenses.md", parsers.parse_expenses, render.expense_line),
    ("notes.md", parsers.parse_notes, render.note_line),
]


@pytest.mark.parametrize(("name", "parse", "line"), CASES)
def test_round_trip_sample_data(name, parse, line):
    items = parse((SAMPLE / name).read_text(encoding="utf-8")).items
    again = parse("\n".join(line(i) for i in items)).items
    assert again == items


@pytest.mark.parametrize(("name", "parse", "line"), CASES)
def test_rendered_lines_match_sample_files_exactly(name, parse, line):
    text = (SAMPLE / name).read_text(encoding="utf-8")
    entry_lines = [ln for ln in text.splitlines() if ln.startswith("- ")]
    assert [line(i) for i in parse(text).items] == entry_lines
