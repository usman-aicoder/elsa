"""The calendar as one list: events, plus the reminders that fall on each day.

A reminder is a thing to do at a time, so it belongs in the calendar too (and Google gets it
as an event). `store.events()` stays events only, because the dashboard and the briefing list
reminders on their own; this merged view is for the calendar page and for "what is on in
January?". Reminder days are worked out here, in code, for any range up to MAX_DAYS.
"""

from datetime import date, timedelta
from typing import Literal

from app.services.dashboard import events_between
from app.storage.models import Event, Reminder
from app.storage.store import DataStore

MAX_DAYS = 400
What = Literal["both", "events", "reminders"]
MARK = "⏰ "


def reminder_events(reminders: list[Reminder], start: date, end: date, today: date) -> list[Event]:
    """The days in start..end on which each open reminder applies, as read-only calendar rows.
    One-off reminders keep their own day (even a past one); repeating ones only from today."""
    end = min(end, start + timedelta(days=MAX_DAYS))
    out: list[Event] = []

    def add(r: Reminder, day: date) -> None:
        out.append(
            Event(
                id=f"rem-{r.id}-{day.isoformat()}",
                date=day,
                all_day=r.time is None,
                start=r.time,
                title=f"{MARK}{r.text}",
                source="reminder",
            )
        )

    for r in reminders:
        if r.kind == "once":
            if r.date and start <= r.date <= end and r.done_on is None:
                add(r, r.date)
            continue
        day = max(start, today)
        while day <= end:
            if r.kind == "daily" or day.weekday() == r.weekday:
                add(r, day)
            day += timedelta(days=1)
    return out


def between(
    store: DataStore, start: date, end: date, today: date, what: What = "both"
) -> list[Event]:
    events: list[Event] = []
    if what in ("both", "events"):
        events += store.events()
    if what in ("both", "reminders"):
        events += reminder_events(store.reminders().items, start, end, today)
    return events_between(events, start, end)
