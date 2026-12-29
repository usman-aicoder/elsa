"""One function per action. Forms call these now; Needle tools call the same ones in Phase 4.
This is the only write path to the data files."""

import logging
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from app.services.inputs import EventIn, ExpenseIn, NoteIn, ReminderIn
from app.storage import render, writer
from app.storage.models import Event, Expense, Note, Reminder
from app.storage.store import DataStore

log = logging.getLogger(__name__)


class NotFound(LookupError):
    pass


class Invalid(ValueError):
    pass


class Conflict(Exception):
    """The request is fine but clashes with what is stored (a 6th circle, a duplicate name)."""


FILES = {
    "calendar": ("calendar.md", "# Calendar", "e"),
    "reminders": ("reminders.md", "# Reminders", "r"),
    "expenses": ("expenses.md", "# Expenses", "x"),
    "notes": ("notes.md", "# Notes", "n"),
}


class Actions:
    def __init__(self, store: DataStore, currency: str, now: Callable[[], datetime]):
        self.store = store
        self.currency = currency
        self.now = now
        # Called after an event is saved (meal events fill the food plan, new events go to
        # Google). A hook that fails never fails the save.
        self.after_event: list[Callable[[Event], None]] = []
        # Called with (op, kind, item) after an event or reminder is created, updated or
        # deleted (for a delete the item is its id): Google gets the same change.
        self.on_sync: list[Callable[[str, str, Any], None]] = []
        # Called with the id of an expense after it is deleted (a receipt forgets it).
        self.after_expense_delete: list[Callable[[str], None]] = []

    def _sync(self, op: str, kind: str, item: Any) -> None:
        for hook in self.on_sync:
            try:
                hook(op, kind, item)
            except Exception:
                log.exception("Sending a change to Google failed; the change itself is saved")

    # --- shared helpers -------------------------------------------------------------

    def _create(self, kind: str, build: Callable[[str], object], line: Callable) -> object:
        name, header, prefix = FILES[kind]
        created: list[object] = []

        def change(lines: list[str]) -> list[str]:
            item = build(writer.new_id(prefix, lines))
            created.append(item)
            return writer.append_line(lines, line(item))

        writer.edit_lines(self.store.path(name), header, change)
        self.store.invalidate(name)
        return created[0]

    def _replace(self, kind: str, entry_id: str, item: object, line: Callable) -> None:
        name, header, _ = FILES[kind]
        writer.edit_lines(
            self.store.path(name), header, lambda ls: writer.replace_line(ls, entry_id, line(item))
        )
        self.store.invalidate(name)

    def _delete(self, kind: str, entry_id: str) -> None:
        name, header, _ = FILES[kind]
        writer.edit_lines(
            self.store.path(name), header, lambda ls: writer.remove_line(ls, entry_id)
        )
        self.store.invalidate(name)

    @staticmethod
    def _find(items: list, entry_id: str, what: str):
        for item in items:
            if item.id == entry_id:
                return item
        raise NotFound(f"{what} '{entry_id}' not found")

    # --- calendar ------------------------------------------------------------------

    def add_event(self, data: EventIn) -> Event:
        event = self._create(
            "calendar", lambda i: Event(id=i, **data.model_dump()), render.event_line
        )
        for hook in self.after_event:
            try:
                hook(event)
            except Exception:
                log.exception("An after-event step failed; the event itself is saved")
        self._sync("create", "event", event)
        return event

    def update_event(self, entry_id: str, data: EventIn) -> Event:
        self._find(self.store.calendar().items, entry_id, "event")
        event = Event(id=entry_id, **data.model_dump())
        self._replace("calendar", entry_id, event, render.event_line)
        self._sync("update", "event", event)
        return event

    def delete_event(self, entry_id: str) -> None:
        self._find(self.store.calendar().items, entry_id, "event")
        self._delete("calendar", entry_id)
        self._sync("delete", "event", entry_id)

    # --- reminders -----------------------------------------------------------------

    def add_reminder(self, data: ReminderIn) -> Reminder:
        reminder = self._create(
            "reminders", lambda i: Reminder(id=i, **data.model_dump()), render.reminder_line
        )
        self._sync("create", "reminder", reminder)
        return reminder

    def update_reminder(self, entry_id: str, data: ReminderIn) -> Reminder:
        old = self._find(self.store.reminders().items, entry_id, "reminder")
        reminder = Reminder(id=entry_id, done_on=old.done_on, **data.model_dump())
        self._replace("reminders", entry_id, reminder, render.reminder_line)
        self._sync("update", "reminder", reminder)
        return reminder

    def set_reminder_done(self, entry_id: str, done: bool, today: date) -> Reminder:
        old = self._find(self.store.reminders().items, entry_id, "reminder")
        reminder = old.model_copy(update={"done_on": today if done else None})
        self._replace("reminders", entry_id, reminder, render.reminder_line)
        return reminder

    def delete_reminder(self, entry_id: str) -> None:
        self._find(self.store.reminders().items, entry_id, "reminder")
        self._delete("reminders", entry_id)
        self._sync("delete", "reminder", entry_id)

    # --- expenses ------------------------------------------------------------------

    def _check_category(self, category: str) -> None:
        allowed = self.store.preferences()[0].expense_categories
        if allowed and category not in allowed:
            raise Invalid(f"unknown category '{category}'; choose one of: {', '.join(allowed)}")

    def log_expense(self, data: ExpenseIn) -> Expense:
        self._check_category(data.category)
        return self._create(
            "expenses",
            lambda i: Expense(id=i, currency=self.currency, **data.model_dump()),
            render.expense_line,
        )

    def update_expense(self, entry_id: str, data: ExpenseIn) -> Expense:
        old = self._find(self.store.expenses().items, entry_id, "expense")
        self._check_category(data.category)
        expense = Expense(id=entry_id, currency=old.currency, **data.model_dump())
        self._replace("expenses", entry_id, expense, render.expense_line)
        return expense

    def delete_expense(self, entry_id: str) -> None:
        self._find(self.store.expenses().items, entry_id, "expense")
        self._delete("expenses", entry_id)
        for hook in self.after_expense_delete:
            try:
                hook(entry_id)
            except Exception:
                log.exception("A step after deleting an expense failed; the expense is deleted")

    # --- notes ---------------------------------------------------------------------

    def add_note(self, data: NoteIn) -> Note:
        created = self.now().replace(second=0, microsecond=0, tzinfo=None)
        return self._create(
            "notes", lambda i: Note(id=i, created=created, text=data.text), render.note_line
        )

    def delete_note(self, entry_id: str) -> None:
        self._find(self.store.notes().items, entry_id, "note")
        self._delete("notes", entry_id)
