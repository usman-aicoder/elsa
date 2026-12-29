"""Read-side calculations for the dashboard. Pure functions: the caller supplies `today`."""

from datetime import date, datetime, time, timedelta
from datetime import date as Date
from datetime import time as Time
from decimal import Decimal

from pydantic import BaseModel

from app.storage.models import Event, Expense, Reminder
from app.timeutil import month_bounds, week_bounds


class TodayReminder(BaseModel):
    id: str
    text: str
    kind: str
    time: Time | None
    done: bool
    overdue: bool
    due_date: Date | None  # set for one-off reminders
    day: Date  # the day this showing is for (today, or tomorrow in the next 24 hours)
    # Ticking records "done today", so a daily or weekly reminder can only be ticked on its day
    can_tick: bool = True


class DayEvents(BaseModel):
    date: Date
    events: list[Event]


class CategoryTotal(BaseModel):
    category: str
    total: Decimal


class PeriodTotal(BaseModel):
    start: Date
    end: Date
    total: Decimal
    by_category: list[CategoryTotal]


class DayTotal(BaseModel):
    date: Date
    total: Decimal


class Money(BaseModel):
    currency: str
    week: PeriodTotal
    month: PeriodTotal
    other_currency_count: int  # expenses skipped because they are in another currency
    # For trends: the same stretch of the previous week/month (start up to the same day),
    # so "this month so far" is compared like for like, not with a whole month.
    prev_week_to_date: Decimal
    prev_month_to_date: Decimal
    daily: list[DayTotal]  # the last DAILY_DAYS days, oldest first, today last


def _event_sort_key(e: Event) -> tuple:
    return (e.date, not e.all_day, e.start or time.min, e.title.lower())


def _showing(r: Reminder, day: date, week_start: str) -> TodayReminder | None:
    """`r` as it applies to `day`, or None. Overdue one-offs are handled by the caller."""
    if r.kind == "once":
        if r.date != day:
            return None
        done = r.done_on is not None
    elif r.kind == "daily":
        done = r.done_on == day
    elif r.weekday == day.weekday():
        done = r.done_on is not None and week_bounds(r.done_on, week_start) == week_bounds(
            day, week_start
        )
    else:
        return None
    return TodayReminder(
        id=r.id, text=r.text, kind=r.kind, time=r.time, done=done,
        overdue=False, due_date=r.date, day=day,
    )  # fmt: skip


def _overdue(r: Reminder, day: date) -> TodayReminder | None:
    if r.kind != "once" or r.date >= day or r.done_on is not None:
        return None
    return TodayReminder(
        id=r.id, text=r.text, kind=r.kind, time=r.time, done=False,
        overdue=True, due_date=r.date, day=r.date,
    )  # fmt: skip


def reminders_for(day: date, reminders: list[Reminder], week_start: str) -> list[TodayReminder]:
    """Reminders that apply to `day`, plus one-off reminders still open from earlier days."""
    out = [t for r in reminders if (t := _overdue(r, day) or _showing(r, day, week_start))]
    out.sort(key=lambda t: (not t.overdue, t.time or time.min, t.text.lower()))
    return out


def reminders_next(
    now: datetime, reminders: list[Reminder], week_start: str
) -> list[TodayReminder]:
    """The reminders for the next 24 hours, for the home screen: today's (with open one-offs
    from earlier days) and tomorrow's up to this time of day, all-day ones included."""
    tomorrow, at = now.date() + timedelta(days=1), now.time().replace(tzinfo=None)
    out = reminders_for(now.date(), reminders, week_start)
    for r in reminders:
        t = _showing(r, tomorrow, week_start)
        if t and (t.time is None or t.time <= at):
            out.append(t.model_copy(update={"can_tick": r.kind == "once"}))
    out.sort(key=lambda t: (not t.overdue, t.day, t.time or time.min, t.text.lower()))
    return out


def events_between(events: list[Event], start: date, end: date) -> list[Event]:
    return sorted((e for e in events if start <= e.date <= end), key=_event_sort_key)


def week_days(day: date, events: list[Event], week_start: str) -> list[DayEvents]:
    start, end = week_bounds(day, week_start)
    in_week = events_between(events, start, end)
    return [
        DayEvents(date=d, events=[e for e in in_week if e.date == d])
        for d in (start + timedelta(days=i) for i in range(7))
    ]


def upcoming(day: date, events: list[Event], week_start: str, limit: int = 5) -> list[Event]:
    """The next events after the current week."""
    _, week_end = week_bounds(day, week_start)
    later = sorted((e for e in events if e.date > week_end), key=_event_sort_key)
    return later[:limit]


def period(expenses: list[Expense], start: date, end: date) -> PeriodTotal:
    """Totals for start..end, both days included."""
    totals: dict[str, Decimal] = {}
    for x in expenses:
        if start <= x.date <= end:
            totals[x.category] = totals.get(x.category, Decimal(0)) + x.amount
    by_category = [
        CategoryTotal(category=c, total=t)
        for c, t in sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    return PeriodTotal(
        start=start, end=end, total=sum(totals.values(), Decimal(0)), by_category=by_category
    )


DAILY_DAYS = 14


def _sum(expenses: list[Expense], start: date, end: date) -> Decimal:
    return sum((x.amount for x in expenses if start <= x.date <= end), Decimal(0))


def _prev_month_to_date(day: date) -> tuple[date, date]:
    """1st of last month up to the same day of the month (the last day if it is shorter)."""
    last_month_end = day.replace(day=1) - timedelta(days=1)
    return last_month_end.replace(day=1), last_month_end.replace(
        day=min(day.day, last_month_end.day)
    )


def money(day: date, expenses: list[Expense], currency: str, week_start: str) -> Money:
    mine = [x for x in expenses if x.currency == currency]
    week_start_day, _ = week_bounds(day, week_start)
    prev_week = week_start_day - timedelta(days=7)
    by_day: dict[date, Decimal] = {}
    first = day - timedelta(days=DAILY_DAYS - 1)
    for x in mine:
        if first <= x.date <= day:
            by_day[x.date] = by_day.get(x.date, Decimal(0)) + x.amount
    return Money(
        currency=currency,
        week=period(mine, *week_bounds(day, week_start)),
        month=period(mine, *month_bounds(day)),
        other_currency_count=len(expenses) - len(mine),
        prev_week_to_date=_sum(mine, prev_week, prev_week + (day - week_start_day)),
        prev_month_to_date=_sum(mine, *_prev_month_to_date(day)),
        daily=[
            DayTotal(date=d, total=by_day.get(d, Decimal(0)))
            for d in (first + timedelta(days=i) for i in range(DAILY_DAYS))
        ],
    )
