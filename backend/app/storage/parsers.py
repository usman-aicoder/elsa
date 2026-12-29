"""Read the Markdown data files. Bad lines become warnings; they are never dropped silently.

Each entry is one line: "- <id> | field | field ...". The last field may contain "|".
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Generic, TypeVar

from app.storage.models import (
    Event,
    Expense,
    NewsFeed,
    Note,
    ParseWarning,
    Preferences,
    Reminder,
)

T = TypeVar("T")

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
ID_PATTERN = r"^{prefix}-[0-9a-f]{{4}}$"


@dataclass
class ParseResult(Generic[T]):
    items: list[T] = field(default_factory=list)
    warnings: list[ParseWarning] = field(default_factory=list)


def parse_date(text: str) -> date:
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"bad date '{text}', expected YYYY-MM-DD") from None


def parse_time(text: str) -> time:
    try:
        return datetime.strptime(text, "%H:%M").time()
    except ValueError:
        raise ValueError(f"bad time '{text}', expected HH:MM") from None


def _entries(
    text: str,
    file: str,
    prefix: str,
    min_fields: int,
    max_fields: int,
    build: Callable[[list[str]], T],
) -> ParseResult[T]:
    result: ParseResult[T] = ParseResult()
    id_re = re.compile(ID_PATTERN.format(prefix=prefix))
    seen: set[str] = set()

    def warn(line_no: int, line: str, reason: str) -> None:
        result.warnings.append(ParseWarning(file=file, line_no=line_no, text=line, reason=reason))

    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not line.startswith("- "):
            warn(line_no, raw, "not an entry line (entries start with '- ')")
            continue
        fields = [f.strip() for f in line[2:].split("|", max_fields - 1)]
        if len(fields) < min_fields:
            warn(line_no, raw, f"expected at least {min_fields} fields, found {len(fields)}")
            continue
        entry_id = fields[0]
        if not id_re.match(entry_id):
            warn(line_no, raw, f"bad id '{entry_id}', expected {prefix}- and 4 hex characters")
            continue
        if entry_id in seen:
            warn(line_no, raw, f"duplicate id '{entry_id}'")
            continue
        try:
            item = build(fields)
        except ValueError as exc:
            warn(line_no, raw, str(exc))
            continue
        seen.add(entry_id)
        result.items.append(item)
    return result


def _event(f: list[str]) -> Event:
    entry_id, day, when, title = f[0], parse_date(f[1]), f[2], f[3]
    place = f[4] if len(f) > 4 else ""
    if not title:
        raise ValueError("missing title")
    if when == "all-day":
        return Event(id=entry_id, date=day, all_day=True, title=title, place=place)
    start_text, _, end_text = when.partition("-")
    start = parse_time(start_text)
    end = parse_time(end_text) if end_text else None
    if end is not None and end <= start:
        raise ValueError(f"end time {end_text} is not after start time {start_text}")
    return Event(
        id=entry_id, date=day, all_day=False, start=start, end=end, title=title, place=place
    )


def _reminder(f: list[str]) -> Reminder:
    entry_id, when, status, text = f
    if not text:
        raise ValueError("missing text")

    if status == "open":
        done_on = None
    elif status.startswith("done "):
        done_on = parse_date(status[5:].strip())
    else:
        raise ValueError(f"bad status '{status}', expected 'open' or 'done YYYY-MM-DD'")

    parts = when.split()
    common = {"id": entry_id, "done_on": done_on, "text": text}
    if parts and parts[0] == "daily" and len(parts) == 2:
        return Reminder(kind="daily", time=parse_time(parts[1]), **common)
    if parts and parts[0] == "weekly" and len(parts) == 3:
        if parts[1] not in WEEKDAYS:
            raise ValueError(f"bad weekday '{parts[1]}', expected one of {', '.join(WEEKDAYS)}")
        return Reminder(
            kind="weekly", weekday=WEEKDAYS.index(parts[1]), time=parse_time(parts[2]), **common
        )
    if len(parts) in (1, 2) and parts[0] not in ("daily", "weekly"):
        reminder_time = parse_time(parts[1]) if len(parts) == 2 else None
        return Reminder(kind="once", date=parse_date(parts[0]), time=reminder_time, **common)
    raise ValueError(
        f"bad time '{when}', expected 'YYYY-MM-DD HH:MM', 'daily HH:MM' or 'weekly mon HH:MM'"
    )


def _expense(f: list[str]) -> Expense:
    entry_id, day, amount_text, currency, category = f[:5]
    note = f[5] if len(f) > 5 else ""
    try:
        amount = Decimal(amount_text)
    except InvalidOperation:
        raise ValueError(f"bad amount '{amount_text}'") from None
    if not amount.is_finite() or amount <= 0:
        raise ValueError(f"amount must be a positive number, got '{amount_text}'")
    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError(f"bad currency '{currency}', expected 3 capital letters like SEK")
    if not category:
        raise ValueError("missing category")
    return Expense(
        id=entry_id,
        date=parse_date(day),
        amount=amount,
        currency=currency,
        category=category.lower(),
        note=note,
    )


def _note(f: list[str]) -> Note:
    entry_id, created, text = f
    try:
        stamp = datetime.strptime(created, "%Y-%m-%d %H:%M")
    except ValueError:
        raise ValueError(f"bad timestamp '{created}', expected YYYY-MM-DD HH:MM") from None
    if not text:
        raise ValueError("missing text")
    return Note(id=entry_id, created=stamp, text=text)


def parse_calendar(text: str) -> ParseResult[Event]:
    return _entries(text, "calendar.md", "e", 4, 5, _event)


def parse_reminders(text: str) -> ParseResult[Reminder]:
    return _entries(text, "reminders.md", "r", 4, 4, _reminder)


def parse_expenses(text: str) -> ParseResult[Expense]:
    return _entries(text, "expenses.md", "x", 5, 6, _expense)


def parse_notes(text: str) -> ParseResult[Note]:
    return _entries(text, "notes.md", "n", 3, 3, _note)


def parse_preferences(text: str) -> tuple[Preferences, list[ParseWarning]]:
    prefs = Preferences()
    warnings: list[ParseWarning] = []
    section = ""
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if line.startswith("## "):
            section = line[3:].strip().lower()
            continue
        if not line.startswith("- "):
            continue
        value = line[2:].strip()
        if section == "expense categories":
            prefs.expense_categories += [c.strip().lower() for c in value.split(",") if c.strip()]
        elif section == "dinner ideas":
            prefs.dinner_ideas.append(value)
        elif section == "home":
            prefs.home = prefs.home or value[:200]
        elif section == "news feeds":
            name, _, url = (p.strip() for p in value.partition("|"))
            if not name or not url.startswith(("http://", "https://")):
                warnings.append(
                    ParseWarning(
                        file="preferences.md",
                        line_no=line_no,
                        text=raw,
                        reason="expected '<feed name> | <http(s) URL>'",
                    )
                )
                continue
            prefs.news_feeds.append(NewsFeed(name=name, url=url))
    return prefs, warnings
