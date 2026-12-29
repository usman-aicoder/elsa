"""Entries back to their one-line Markdown form. Round trip: parse(render(x)) == x."""

from decimal import Decimal

from app.storage.models import Event, Expense, Note, Reminder
from app.storage.parsers import WEEKDAYS


def _hhmm(t) -> str:
    return t.strftime("%H:%M")


def event_line(e: Event) -> str:
    if e.all_day:
        when = "all-day"
    else:
        when = _hhmm(e.start) + (f"-{_hhmm(e.end)}" if e.end else "")
    return f"- {e.id} | {e.date.isoformat()} | {when} | {e.title} | {e.place}".rstrip()


def reminder_line(r: Reminder) -> str:
    if r.kind == "daily":
        when = f"daily {_hhmm(r.time)}"
    elif r.kind == "weekly":
        when = f"weekly {WEEKDAYS[r.weekday]} {_hhmm(r.time)}"
    else:
        when = r.date.isoformat() + (f" {_hhmm(r.time)}" if r.time else "")
    status = f"done {r.done_on.isoformat()}" if r.done_on else "open"
    return f"- {r.id} | {when} | {status} | {r.text}"


def expense_line(x: Expense) -> str:
    amount = x.amount.quantize(Decimal("0.01"))
    line = f"- {x.id} | {x.date.isoformat()} | {amount} | {x.currency} | {x.category} | {x.note}"
    return line.rstrip()


def note_line(n: Note) -> str:
    return f"- {n.id} | {n.created.strftime('%Y-%m-%d %H:%M')} | {n.text}"
