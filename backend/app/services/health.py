"""Health and goals for the family in profile.md: weight, blood sugar, calories, steps, activity.

Everything is counted here, in code, from health.md: today's progress against each goal, the
weight trend, sugar readings in range, and the answers to "how many calories today?". The model
only ever sees the short summary line, never the log.
"""

import calendar
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel

from app.storage import writer
from app.storage.health import (
    FACTS,
    FILE,
    HEADER,
    KINDS,
    UNITS,
    Goal,
    Kind,
    Reading,
    with_fact,
    with_goal,
    with_reading,
)
from app.storage.store import DataStore

SUMMED = ("calories", "steps", "activity", "water")  # added up per day; weight, sugar: readings
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS |= {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}


class HealthProblem(Exception):
    """Written for the person."""


class Point(BaseModel):
    day: date
    value: Decimal


class GoalOut(BaseModel):
    kind: Kind
    value: Decimal
    high: Decimal | None = None
    by: date | None = None
    text: str  # "at most 1800 kcal a day", "78 kg by 31 Mar 2027", "4–7 mmol/L"


class DayProgress(BaseModel):
    kind: Kind
    total: Decimal
    goal: Decimal | None = None
    text: str  # "1,240 of 1,800 kcal"


class About(BaseModel):
    """What the health setup asked (empty: not answered)."""

    height: Decimal | None = None  # cm
    sex: str = ""  # female | male
    born: int | None = None  # the year (from the profile's birthday when it has one)
    level: str = ""  # sitting | light | active | very
    note: str = ""
    bmi: Decimal | None = None  # from the height and the latest weight
    text: str = ""  # "175 cm · BMI 26.8 · lightly active"
    reminders: str = ""  # "reminders: lunch 13:10 (learned), water every 2h · follows the plan"


LEVEL_TEXT = {"sitting": "mostly sitting", "light": "lightly active", "active": "active",
              "very": "very active"}  # fmt: skip
LEVEL_FACTOR = {"sitting": 1.2, "light": 1.375, "active": 1.55, "very": 1.725}


def suggest_calories(sex: str, age: int | None, height: Decimal | None, weight: Decimal | None,
                     level: str, target: Decimal | None = None) -> int | None:  # fmt: skip
    """A day's calories for an adult (Mifflin-St Jeor × how active), 500 less to lose weight or
    300 more to gain; None when something it needs is missing or for a child."""
    if sex not in ("female", "male") or age is None or age < 18 or not height or not weight:
        return None
    base = 10 * float(weight) + 6.25 * float(height) - 5 * age + (5 if sex == "male" else -161)
    kcal = base * LEVEL_FACTOR.get(level, 1.2)
    if target is not None and target < weight - Decimal("0.5"):
        kcal -= 500
    elif target is not None and target > weight + Decimal("0.5"):
        kcal += 300
    return max(1500 if sex == "male" else 1200, int(round(kcal / 50) * 50))


class PersonHealth(BaseModel):
    name: str
    about: About = About()
    goals: list[GoalOut]
    today: list[DayProgress]  # calories, steps, activity so far today
    weight: Decimal | None = None
    weight_at: datetime | None = None
    weight_change_week: Decimal | None = None
    weight_series: list[Point] = []  # the last 90 days, one point a day
    sugar: Decimal | None = None
    sugar_at: datetime | None = None
    sugar_note: str = ""
    sugar_week: str = ""  # "5 of 6 readings in range this week"
    sugar_series: list[Point] = []
    recent: list[Reading] = []
    days: list["DayTotals"] = []  # the last 14 days, oldest first, today last
    meals_week: list["MealTotal"] = []  # calories by meal over the last 7 days
    meals_today: list[str] = []  # the meals logged today: breakfast, lunch, …
    streak: int = 0  # days in a row with something logged (up to today or yesterday)


class DayTotals(BaseModel):
    day: date
    calories: Decimal = Decimal(0)
    water: Decimal = Decimal(0)
    activity: Decimal = Decimal(0)
    steps: Decimal = Decimal(0)
    breaks: Decimal = Decimal(0)


class MealTotal(BaseModel):
    meal: str  # breakfast | lunch | dinner | snack | other
    kcal: Decimal
    days: int  # on how many of the 7 days it was logged


MEAL_NAMES = ("breakfast", "lunch", "dinner", "snack")


def meal_of_note(note: str) -> str:
    """ "lunch: rice (photo, estimated)" -> lunch; anything else -> other."""
    head = note.split(":", 1)[0].strip().lower()
    head = {"supper": "dinner", "fika": "snack"}.get(head, head)
    return head if head in MEAL_NAMES else "other"


PersonHealth.model_rebuild()


class HealthOverview(BaseModel):
    people: list[PersonHealth]
    units: dict[str, str]


def show(d: Decimal | None, kind: str = "") -> str:
    if d is None:
        return "?"
    if kind in ("calories", "steps"):
        return f"{int(d):,}".replace(",", " ")
    return format(d.normalize(), "f")


def goal_text(g: Goal) -> str:
    u = UNITS[g.kind]
    if g.kind == "calories":
        return f"at most {show(g.value, 'calories')} {u} a day"
    if g.kind in ("steps", "activity", "water"):
        what = {"steps": "steps", "activity": "min of activity", "water": "glasses of water"}[
            g.kind
        ]
        return f"at least {show(g.value, g.kind)} {what} a day"
    if g.kind == "sugar":
        return (
            f"{show(g.value)}–{show(g.high)} {u}" if g.high is not None else f"{show(g.value)} {u}"
        )
    by = f" by {g.by.day} {g.by:%b %Y}" if g.by else ""
    return f"{show(g.value)} {u}{by}"


def by_date(words: str, today: date) -> date | None:
    """ "March", "end of March 2027", "2027-03-31" -> a date (a month means its last day)."""
    words = words.strip().lower()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", words):
        return date.fromisoformat(words)
    m = re.fullmatch(r"(?:the\s+)?(?:end\s+of\s+)?([a-z]+)(?:\s+(\d{4}))?", words)
    if not m or m.group(1) not in MONTHS:
        return None
    month = MONTHS[m.group(1)]
    year = int(m.group(2)) if m.group(2) else today.year + (month < today.month)
    return date(year, month, calendar.monthrange(year, month)[1])


class HealthService:
    def __init__(self, store: DataStore, clock):
        self.store, self.clock = store, clock
        self.reminders_text = None  # set by the health coach: person -> "reminders: ..."

    # -- who --------------------------------------------------------------------------------

    def people(self) -> list[str]:
        return [m.name for m in self.store.profile()[0].family if m.name]

    def me(self) -> str | None:
        family = self.store.profile()[0].family
        found = next((m.name for m in family if m.relation.casefold() in ("me", "myself", "self")),
                     None)  # fmt: skip
        return found or (family[0].name if family else None)

    def person(self, name: str | None) -> str:
        """The family member a name means ("mia" -> "Mia"); "me" or nothing: the owner."""
        if not name or name.casefold() in ("me", "my", "i", "myself"):
            found = self.me()
            if found is None:
                raise HealthProblem("Add your family in Settings → Profile first.")
            return found
        for p in self.people():
            if p.casefold() == name.casefold() or p.split()[0].casefold() == name.casefold():
                return p
        raise HealthProblem(f"{name} is not in the family in your profile (Settings → Profile).")

    def born(self, person: str) -> int | None:
        """The birth year: the profile's birthday, else what the health setup was told."""
        member = next((m for m in self.store.profile()[0].family if m.name == person), None)
        if member and member.birthday:
            return member.birthday.year
        year = self.store.health()[0].facts(person).get("born", "")
        return int(year) if year.isdigit() else None

    def age(self, person: str, today: date | None = None) -> int | None:
        today = today or self.clock().date()
        member = next((m for m in self.store.profile()[0].family if m.name == person), None)
        if member and member.birthday:
            b = member.birthday
            return today.year - b.year - ((today.month, today.day) < (b.month, b.day))
        year = self.born(person)
        return today.year - year if year else None

    def latest_weight(self, person: str) -> Decimal | None:
        rows = self.readings(person, "weight")
        return max(rows, key=lambda r: r.at).value if rows else None

    def about(self, person: str) -> About:
        facts = self.store.health()[0].facts(person)
        try:
            height = Decimal(facts["height"]) if facts.get("height") else None
        except InvalidOperation:
            height = None
        weight = self.latest_weight(person)
        bmi = None
        if height and weight:
            bmi = (weight / (height / 100) ** 2).quantize(Decimal("0.1"))
        level = facts.get("level", "")
        parts = [f"{show(height)} cm" if height else "", f"BMI {show(bmi)}" if bmi else "",
                 LEVEL_TEXT.get(level, "")]  # fmt: skip
        return About(height=height, sex=facts.get("sex", ""), born=self.born(person),
                     level=level if level in LEVEL_TEXT else "", note=facts.get("note", ""),
                     bmi=bmi, text=" · ".join(p for p in parts if p),
                     reminders=self.reminders_text(person) if self.reminders_text
                     else "")  # fmt: skip

    # -- writing ----------------------------------------------------------------------------

    def set_fact(self, person: str, key: str, value: str | None) -> None:
        person = self.person(person)
        if key not in FACTS:
            raise HealthProblem(f"I don't keep '{key}'.")
        self._edit(lambda lines: with_fact(lines, person, key, value))

    def _edit(self, change) -> None:
        writer.edit_lines(self.store.path(FILE), HEADER, change)
        self.store.invalidate(FILE)

    def set_goal(self, person: str, kind: Kind, value: Decimal | None, high: Decimal | None = None,
                 by: date | None = None) -> Goal | None:  # fmt: skip
        """value None removes the goal."""
        person = self.person(person)
        goal = None
        if value is not None:
            if value <= 0 or (high is not None and high <= value):
                raise HealthProblem("That goal does not look right.")
            goal = Goal(person=person, kind=kind, value=value, high=high, by=by)
        self._edit(lambda lines: with_goal(lines, goal, person, kind))
        return goal

    def add(self, person: str, kind: Kind, value: Decimal, note: str = "",
            at: datetime | None = None) -> Reading:  # fmt: skip
        person = self.person(person)
        limits = {"weight": (1, 400), "sugar": (0.5, 40), "calories": (1, 10000),
                  "steps": (1, 200000), "activity": (1, 1440), "water": (1, 30),
                  "breaks": (1, 50)}  # fmt: skip
        low, high = limits[kind]
        if not low <= value <= high:
            raise HealthProblem(f"{show(value)} {UNITS[kind]} does not look like a {kind} reading.")
        when = (at or self.clock()).replace(tzinfo=None, second=0, microsecond=0)
        made: list[Reading] = []

        def change(lines: list[str]) -> list[str]:
            r = Reading(id=writer.new_id("h", lines), at=when, person=person, kind=kind,
                        value=value, note=note[:120])  # fmt: skip
            made.append(r)
            return with_reading(lines, r)

        self._edit(change)
        return made[0]

    def delete(self, reading_id: str) -> None:
        if not any(r.id == reading_id for r in self.readings()):
            raise HealthProblem("That reading is not there any more.")
        self._edit(lambda lines: writer.remove_line(lines, reading_id))

    # -- reading ----------------------------------------------------------------------------

    def readings(self, person: str | None = None, kind: str | None = None) -> list[Reading]:
        rows = self.store.health()[0].readings
        return [r for r in rows if (person is None or r.person.casefold() == person.casefold())
                and (kind is None or r.kind == kind)]  # fmt: skip

    def goal(self, person: str, kind: str) -> Goal | None:
        goals = self.store.health()[0].goals
        return next((g for g in goals if g.person.casefold() == person.casefold()
                     and g.kind == kind), None)  # fmt: skip

    def total(self, person: str, kind: str, start: date, end: date) -> Decimal:
        return sum((r.value for r in self.readings(person, kind) if start <= r.at.date() <= end),
                   Decimal(0))  # fmt: skip

    def _series(self, person: str, kind: str, days: int, today: date) -> list[Point]:
        last: dict[date, Reading] = {}
        for r in sorted(self.readings(person, kind), key=lambda r: r.at):
            if r.at.date() >= today - timedelta(days=days):
                last[r.at.date()] = r
        return [Point(day=d, value=r.value) for d, r in sorted(last.items())]

    def _today_line(self, person: str, kind: str, day: date) -> DayProgress:
        total = self.total(person, kind, day, day)
        g = self.goal(person, kind)
        unit = {"calories": "kcal", "steps": "steps", "activity": "min", "water": "glasses"}[kind]
        text = f"{show(total, kind)} {unit}"
        if g:
            text = f"{show(total, kind)} of {show(g.value, kind)} {unit}"
        return DayProgress(kind=kind, total=total, goal=g.value if g else None, text=text)

    def _weight_change(self, person: str, today: date) -> Decimal | None:
        series = self._series(person, "weight", 40, today)
        if len(series) < 2:
            return None
        week_ago = [p for p in series if p.day <= today - timedelta(days=7)]
        before = week_ago[-1] if week_ago else series[0]
        return series[-1].value - before.value if before.day != series[-1].day else None

    def _sugar_week(self, person: str, today: date) -> str:
        g = self.goal(person, "sugar")
        week = [
            r for r in self.readings(person, "sugar") if r.at.date() > today - timedelta(days=7)
        ]
        if not week:
            return ""
        if g is None or g.high is None:
            return f"{len(week)} reading{'s' if len(week) != 1 else ''} this week"
        inside = sum(1 for r in week if g.value <= r.value <= g.high)
        return f"{inside} of {len(week)} readings in range this week"

    def of(self, person: str, today: date | None = None) -> PersonHealth:
        today = today or self.clock().date()
        goals = [
            g for g in self.store.health()[0].goals if g.person.casefold() == person.casefold()
        ]
        goals.sort(key=lambda g: KINDS.index(g.kind))
        weights = self.readings(person, "weight")
        sugars = self.readings(person, "sugar")
        w = max(weights, key=lambda r: r.at) if weights else None
        s = max(sugars, key=lambda r: r.at) if sugars else None
        recent = sorted(self.readings(person), key=lambda r: (r.at, r.id), reverse=True)[:20]
        return PersonHealth(
            name=person,
            about=self.about(person),
            goals=[GoalOut(kind=g.kind, value=g.value, high=g.high, by=g.by, text=goal_text(g))
                   for g in goals],  # fmt: skip
            today=[self._today_line(person, k, today) for k in SUMMED],
            weight=w.value if w else None, weight_at=w.at if w else None,
            weight_change_week=self._weight_change(person, today),
            weight_series=self._series(person, "weight", 90, today),
            sugar=s.value if s else None, sugar_at=s.at if s else None,
            sugar_note=s.note if s else "", sugar_week=self._sugar_week(person, today),
            sugar_series=[Point(day=r.at.date(), value=r.value) for r in sorted(sugars,
                          key=lambda r: r.at) if r.at.date() > today - timedelta(days=30)],
            recent=recent,
            **self._week(person, today),
        )  # fmt: skip

    def _week(self, person: str, today: date) -> dict:
        """The report card's numbers: 14 days of totals, calories by meal this week, the
        meals logged today and the streak."""
        rows = self.readings(person)
        start = today - timedelta(days=13)
        days = {start + timedelta(days=i): DayTotals(day=start + timedelta(days=i))
                for i in range(14)}  # fmt: skip
        week_start = today - timedelta(days=6)
        meals: dict[str, tuple[Decimal, set[date]]] = {}
        logged_on: set[date] = set()
        today_meals: list[str] = []
        for r in rows:
            d = r.at.date()
            logged_on.add(d)
            if d in days and r.kind in ("calories", "water", "activity", "steps", "breaks"):
                t = days[d]
                setattr(t, r.kind, getattr(t, r.kind) + r.value)
            if r.kind == "calories" and week_start <= d <= today:
                meal = meal_of_note(r.note)
                kcal, seen = meals.get(meal, (Decimal(0), set()))
                meals[meal] = (kcal + r.value, seen | {d})
                if d == today and meal != "other" and meal not in today_meals:
                    today_meals.append(meal)
        streak, d = 0, today if today in logged_on else today - timedelta(days=1)
        while d in logged_on:
            streak, d = streak + 1, d - timedelta(days=1)
        order = [*MEAL_NAMES, "other"]
        return {
            "days": list(days.values()),
            "meals_week": [MealTotal(meal=m, kcal=meals[m][0], days=len(meals[m][1]))
                           for m in order if m in meals],
            "meals_today": [m for m in MEAL_NAMES if m in today_meals],
            "streak": streak,
        }  # fmt: skip

    def overview(self) -> HealthOverview:
        return HealthOverview(people=[self.of(p) for p in self.people()], units=UNITS)

    # -- words ------------------------------------------------------------------------------

    def line(self, person: str, today: date) -> str:
        """One short line for the morning briefing: yesterday against the goals, and weight."""
        yesterday = today - timedelta(days=1)
        parts = []
        for kind in SUMMED:
            total = self.total(person, kind, yesterday, yesterday)
            g = self.goal(person, kind)
            if not total and not g:
                continue
            unit = {
                "calories": "kcal",
                "steps": "steps",
                "activity": "min active",
                "water": "glasses of water",
            }[kind]
            if g and total:
                parts.append(f"{show(total, kind)} of {show(g.value, kind)} {unit}")
            elif total:
                parts.append(f"{show(total, kind)} {unit}")
        health = self.of(person, today)
        if health.weight is not None:
            change = health.weight_change_week
            trend = f" ({'+' if change > 0 else ''}{show(change)} this week)" if change else ""
            parts.append(f"weight {show(health.weight)} kg{trend}")
        if health.sugar_week:
            parts.append(f"sugar: {health.sugar_week}")
        if not parts:
            return ""
        lead = (
            "Yesterday " if any(k in " ".join(parts) for k in ("kcal", "steps", "active")) else ""
        )
        return f"{person}: {lead}" + "; ".join(parts) + "."

    def answer(self, person: str, kind: str | None, start: date, end: date, label: str) -> str:
        """ "how many calories today?", "how is my weight going?", "how am I doing?" """
        if kind is None:
            lines = [f"{person}, {label}:"]
            for k in SUMMED:
                total = self.total(person, k, start, end)
                g = self.goal(person, k)
                if total or g:
                    lines.append("• " + self.answer(person, k, start, end, label))
            for k in ("weight", "sugar"):
                if self.readings(person, k) or self.goal(person, k):
                    lines.append("• " + self.answer(person, k, start, end, label))
            if len(lines) == 1:
                return (f"Nothing logged for {person} yet. Say “health setup” and I'll ask you a "
                        "few questions, or just tell me: “my weight is 82 kg”, “sugar 6.2 "
                        "fasting”, “walked 30 minutes”, “8000 steps”.")  # fmt: skip
            return "\n".join(lines)
        g = self.goal(person, kind)
        if kind in SUMMED:
            total = self.total(person, kind, start, end)
            unit = {
                "calories": "kcal",
                "steps": "steps",
                "activity": "min of activity",
                "water": "glasses of water",
            }[kind]
            days = (end - start).days + 1
            text = f"{show(total, kind)} {unit} {label}"
            if g:
                aim = g.value * days
                text += f" (goal {show(aim, kind)})"
                if kind == "calories":
                    left = aim - total
                    text += (
                        f": {show(left, kind)} left."
                        if left >= 0
                        else f": {show(-left, kind)} over."
                    )
                else:
                    text += ": done ✓" if total >= aim else f": {show(aim - total, kind)} to go."
            return text[:1].upper() + text[1:]
        rows = sorted((r for r in self.readings(person, kind) if r.at.date() <= end),
                      key=lambda r: r.at)  # fmt: skip
        if not rows:
            return f"No {kind} logged for {person} yet."
        last = rows[-1]
        when = f"{last.at.day} {last.at:%b} {last.at:%H:%M}"
        if kind == "weight":
            text = f"Weight {show(last.value)} kg ({when})"
            change = self._weight_change(person, end)
            if change:
                text += f", {'+' if change > 0 else ''}{show(change)} kg in a week"
            if g:
                gap = last.value - g.value
                by = f" by {g.by.day} {g.by:%b}" if g.by else ""
                text += f"; goal {show(g.value)} kg{by}: {show(abs(gap))} kg " + (
                    "to go" if gap > 0 else "below it ✓" if gap < 0 else "reached ✓"
                )
            return text + "."
        within = [r for r in rows if start <= r.at.date() <= end]
        note = f", {last.note}" if last.note else ""
        text = f"Sugar {show(last.value)} mmol/L ({when}{note})"
        if within and len(within) > 1:
            avg = sum((r.value for r in within), Decimal(0)) / len(within)
            text += f"; average {show(avg.quantize(Decimal('0.1')))} {label} over {len(within)}"
        if g and g.high is not None:
            inside = sum(1 for r in within if g.value <= r.value <= g.high)
            text += f"; {inside} of {len(within)} in {show(g.value)}–{show(g.high)}"
        return text + "."

    def totals_by_day(self, person: str, kind: str, start: date, end: date) -> dict[date, Decimal]:
        out: dict[date, Decimal] = defaultdict(Decimal)
        for r in self.readings(person, kind):
            if start <= r.at.date() <= end:
                out[r.at.date()] += r.value
        return dict(out)
