from datetime import date, datetime, timedelta
from datetime import date as Date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from app.integrations.news import News
from app.integrations.weather import Weather
from app.services import agenda
from app.services import dashboard as svc
from app.services.briefing import Briefing
from app.services.profile import (
    BudgetStatus,
    Occasion,
    UpcomingDate,
    budget_status,
    occasions_between,
    upcoming_dates,
)
from app.storage.models import Event, ParseWarning
from app.timeutil import week_bounds

router = APIRouter(prefix="/api", tags=["dashboard"])

MAX_RANGE_DAYS = 366


class Today(BaseModel):
    now: datetime
    date: Date
    weekday: str
    timezone: str
    week_start: Date
    week_end: Date


class Dashboard(BaseModel):
    today: Today
    weather: Weather | None
    reminders: list[svc.TodayReminder]  # the next 24 hours
    week: list[svc.DayEvents]
    upcoming: list[Event]
    money: svc.Money
    news: News | None
    important_dates: list[UpcomingDate]  # next 60 days: dates, birthdays, Circles events
    budget: BudgetStatus | None
    briefing: Briefing | None  # today's, built at 05:30 (None until the first build)
    warnings: list[ParseWarning]


def _context(request: Request):
    s = request.app.state
    now = s.clock()
    return s, s.settings, now, now.date()


@router.get("/dashboard")
def dashboard(request: Request) -> Dashboard:
    state, settings, now, today = _context(request)
    store, week_start = state.store, settings.week_start
    events = store.events()
    start, end = week_bounds(today, week_start)
    money = svc.money(today, store.expenses().items, settings.currency, week_start)
    profile = store.profile()[0]
    return Dashboard(
        today=Today(
            now=now,
            date=today,
            weekday=today.strftime("%A"),
            timezone=settings.tz,
            week_start=start,
            week_end=end,
        ),
        weather=state.weather.cached(now),
        reminders=svc.reminders_next(now, store.reminders().items, week_start),
        week=svc.week_days(today, events, week_start),
        upcoming=svc.upcoming(today, events, week_start),
        money=money,
        news=state.news.cached(now),
        important_dates=upcoming_dates(
            profile, today, people=store.circles()[0].people, events=events
        ),
        budget=budget_status(profile, money.month.total),
        briefing=state.briefing.today(),
        warnings=store.all_warnings(),
    )


@router.get("/calendar")
def calendar(
    request: Request,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
) -> list[Event]:
    state, settings, _, today = _context(request)
    week_start, week_end = week_bounds(today, settings.week_start)
    start, end = start or week_start, end or week_end
    if end < start:
        raise HTTPException(422, "'to' must be on or after 'from'")
    if end - start > timedelta(days=MAX_RANGE_DAYS):
        raise HTTPException(422, f"range is limited to {MAX_RANGE_DAYS} days")
    return agenda.between(state.store, start, end, today)  # events and reminders


@router.get("/calendar/dates")
def calendar_dates(
    request: Request,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
) -> list[Occasion]:
    """Birthdays and important dates in a range (default this week), shown in the calendar."""
    state, settings, _, today = _context(request)
    week_start, week_end = week_bounds(today, settings.week_start)
    start, end = start or week_start, end or week_end
    if end < start:
        raise HTTPException(422, "'to' must be on or after 'from'")
    if end - start > timedelta(days=MAX_RANGE_DAYS):
        raise HTTPException(422, f"range is limited to {MAX_RANGE_DAYS} days")
    store = state.store
    return occasions_between(store.profile()[0], start, end, people=store.circles()[0].people)


@router.get("/reminders/today")
def reminders_today(request: Request) -> list[svc.TodayReminder]:
    """The next 24 hours (the path keeps its old name)."""
    state, settings, now, _ = _context(request)
    return svc.reminders_next(now, state.store.reminders().items, settings.week_start)


@router.get("/weather")
def weather(request: Request) -> Weather | None:
    state, _, now, _ = _context(request)
    return state.weather.cached(now)
