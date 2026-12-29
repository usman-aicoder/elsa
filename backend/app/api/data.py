"""Create, update and delete endpoints. All writes go through app.services.actions."""

from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel

from app.services import dashboard as svc
from app.services.actions import Actions
from app.services.inputs import EventIn, ExpenseIn, NoteIn, ReminderIn
from app.storage.models import Event, Expense, Note, Preferences, Reminder
from app.timeutil import month_bounds

router = APIRouter(prefix="/api", tags=["data"])

EventId = Annotated[str, Path(pattern=r"^e-[0-9a-f]{4}$")]
ReminderId = Annotated[str, Path(pattern=r"^r-[0-9a-f]{4}$")]
ExpenseId = Annotated[str, Path(pattern=r"^x-[0-9a-f]{4}$")]
NoteId = Annotated[str, Path(pattern=r"^n-[0-9a-f]{4}$")]

MAX_RANGE_DAYS = 366


def _actions(request: Request) -> Actions:
    return request.app.state.actions


def _today(request: Request) -> date:
    return request.app.state.clock().date()


def _no_content() -> Response:
    return Response(status_code=204)


# --- calendar ------------------------------------------------------------------------


@router.post("/calendar/events", status_code=201)
def add_event(request: Request, data: EventIn) -> Event:
    return _actions(request).add_event(data)


@router.put("/calendar/events/{entry_id}")
def update_event(request: Request, entry_id: EventId, data: EventIn) -> Event:
    return _actions(request).update_event(entry_id, data)


@router.delete("/calendar/events/{entry_id}", status_code=204)
def delete_event(request: Request, entry_id: EventId) -> Response:
    _actions(request).delete_event(entry_id)
    return _no_content()


# --- reminders -----------------------------------------------------------------------


class DoneIn(BaseModel):
    done: bool


@router.get("/reminders")
def list_reminders(request: Request) -> list[Reminder]:
    items = request.app.state.store.reminders().items
    order = {"once": 0, "daily": 1, "weekly": 2}
    return sorted(items, key=lambda r: (order[r.kind], r.date or date.min, r.text.lower()))


@router.post("/reminders", status_code=201)
def add_reminder(request: Request, data: ReminderIn) -> Reminder:
    return _actions(request).add_reminder(data)


@router.put("/reminders/{entry_id}")
def update_reminder(request: Request, entry_id: ReminderId, data: ReminderIn) -> Reminder:
    return _actions(request).update_reminder(entry_id, data)


@router.post("/reminders/{entry_id}/done")
def set_reminder_done(request: Request, entry_id: ReminderId, data: DoneIn) -> Reminder:
    return _actions(request).set_reminder_done(entry_id, data.done, _today(request))


@router.delete("/reminders/{entry_id}", status_code=204)
def delete_reminder(request: Request, entry_id: ReminderId) -> Response:
    _actions(request).delete_reminder(entry_id)
    return _no_content()


# --- expenses ------------------------------------------------------------------------


@router.get("/expenses")
def list_expenses(
    request: Request,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
) -> list[Expense]:
    month_start, month_end = month_bounds(_today(request))
    start, end = start or month_start, end or month_end
    if end < start:
        raise HTTPException(422, "'to' must be on or after 'from'")
    if end - start > timedelta(days=MAX_RANGE_DAYS):
        raise HTTPException(422, f"range is limited to {MAX_RANGE_DAYS} days")
    store = request.app.state.store
    receipt_of = {e: r.id for r in store.receipts().items for e in r.expense_ids}
    found = (x for x in store.expenses().items if start <= x.date <= end)
    return sorted(
        (x.model_copy(update={"receipt_id": receipt_of.get(x.id)}) for x in found),
        key=lambda x: (x.date, x.id),
        reverse=True,
    )


@router.get("/expenses/summary")
def expense_summary(
    request: Request,
    period: Literal["week", "month"] = "month",
    day: date | None = None,
) -> svc.PeriodTotal:
    settings = request.app.state.settings
    day = day or _today(request)
    money = svc.money(
        day, request.app.state.store.expenses().items, settings.currency, settings.week_start
    )
    return money.week if period == "week" else money.month


@router.post("/expenses", status_code=201)
def log_expense(request: Request, data: ExpenseIn) -> Expense:
    return _actions(request).log_expense(data)


@router.put("/expenses/{entry_id}")
def update_expense(request: Request, entry_id: ExpenseId, data: ExpenseIn) -> Expense:
    return _actions(request).update_expense(entry_id, data)


@router.delete("/expenses/{entry_id}", status_code=204)
def delete_expense(request: Request, entry_id: ExpenseId) -> Response:
    _actions(request).delete_expense(entry_id)
    return _no_content()


# --- notes ---------------------------------------------------------------------------


@router.get("/notes")
def list_notes(request: Request) -> list[Note]:
    items = request.app.state.store.notes().items
    return sorted(items, key=lambda n: (n.created, n.id), reverse=True)


@router.post("/notes", status_code=201)
def add_note(request: Request, data: NoteIn) -> Note:
    return _actions(request).add_note(data)


@router.delete("/notes/{entry_id}", status_code=204)
def delete_note(request: Request, entry_id: NoteId) -> Response:
    _actions(request).delete_note(entry_id)
    return _no_content()


# --- preferences (read-only; edited by hand) -------------------------------------------


@router.get("/preferences")
def preferences(request: Request) -> Preferences:
    return request.app.state.store.preferences()[0]
