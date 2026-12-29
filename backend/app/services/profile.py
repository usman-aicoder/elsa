"""What the onboarding answers turn into: upcoming important dates and the budget so far.
The important dates also include birthdays and the appointments, trips and visits in Circles."""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.storage.circles import Person, birthday_parts
from app.storage.models import Event
from app.storage.profile import Profile

AHEAD_DAYS = 60


class UpcomingDate(BaseModel):
    label: str
    date: date
    days: int  # 0 = today
    turns: int | None = None  # birthdays and anniversaries with a known year
    category: str = ""  # a Circles event: appointment, meeting, travel, visit, other
    people: list[str] = []  # who joins a Circles event


class Occasion(BaseModel):
    """A birthday or important date on its day in the calendar."""

    label: str
    date: date
    turns: int | None = None
    kind: Literal["birthday", "date"]


class BudgetStatus(BaseModel):
    monthly: Decimal
    spent: Decimal
    left: Decimal  # negative when over budget
    percent: int


def _next(month: int, day: int, today: date) -> date:
    for year in (today.year, today.year + 1):
        try:
            d = date(year, month, day)
        except ValueError:  # 29 Feb in a normal year: keep it on the 28th
            d = date(year, 2, 28)
        if d >= today:
            return d
    raise AssertionError("unreachable")


def _yearly(profile: Profile, people: Iterable[Person]) -> list[tuple]:
    """(label, month, day, year or None, kind) for every date that comes back each year."""
    items = [(d.label, d.month, d.day, d.year, "date") for d in profile.important_dates]
    in_circles = set()
    for p in people:
        in_circles.add(p.name.casefold())
        if p.birthday:
            items.append((f"{p.name}'s birthday", *birthday_parts(p.birthday), "birthday"))
    items += [
        (f"{m.name}'s birthday", m.birthday.month, m.birthday.day, m.birthday.year, "birthday")
        for m in profile.family
        if m.birthday and m.name.casefold() not in in_circles
    ]
    return items


def occasions_between(
    profile: Profile, start: date, end: date, people: Iterable[Person] = ()
) -> list[Occasion]:
    """Birthdays and important dates from start to end, for the calendar."""
    out = []
    for label, month, day, year, kind in _yearly(profile, people):
        for y in range(start.year, end.year + 1):
            try:
                when = date(y, month, day)
            except ValueError:  # 29 Feb in a normal year: keep it on the 28th
                when = date(y, 2, 28)
            if start <= when <= end and not (year and y < year):
                turns = y - year if year and y > year else None
                out.append(Occasion(label=label, date=when, turns=turns, kind=kind))
    return sorted(out, key=lambda o: (o.date, o.label))


def upcoming_dates(
    profile: Profile,
    today: date,
    ahead: int = AHEAD_DAYS,
    people: Iterable[Person] = (),
    events: Iterable[Event] = (),
) -> list[UpcomingDate]:
    """Important dates, birthdays and the dated events from Circles. People in Circles win
    over the onboarding family list, which Circles copied on first use, so nobody's birthday
    shows twice. Calendar events of my own are not important dates; Circles events are."""
    out = []
    for label, month, day, year, _ in _yearly(profile, people):
        when = _next(month, day, today)
        days = (when - today).days
        if days <= ahead:
            turns = when.year - year if year and when.year > year else None
            out.append(UpcomingDate(label=label, date=when, days=days, turns=turns))
    for e in events:
        days = (e.date - today).days
        if e.source == "circles" and 0 <= days <= ahead:
            out.append(
                UpcomingDate(
                    label=e.title, date=e.date, days=days, category=e.category, people=e.people
                )
            )
    return sorted(out, key=lambda u: (u.days, u.label))


def budget_status(profile: Profile, spent_this_month: Decimal) -> BudgetStatus | None:
    if profile.monthly_budget is None:
        return None
    monthly = profile.monthly_budget
    return BudgetStatus(
        monthly=monthly,
        spent=spent_this_month,
        left=monthly - spent_this_month,
        percent=round(spent_this_month / monthly * 100),
    )
