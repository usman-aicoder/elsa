"""The facts Qwen answers from, written by code (PROJECT.md §11 Phase 5).

A 0.5B model is poor at arithmetic and dates, so everything that can be computed is computed
here: totals per period and category, "today"/"tomorrow" labels, the next event. Qwen only
has to find the right line and say it in words. Kept short so it fits a 2048-token context.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

from app.ai.periods import asked_period
from app.integrations.weather import Weather
from app.services import dashboard as svc
from app.services.grocery import habits as grocery_habits
from app.services.products import ProductService
from app.services.profile import budget_status, upcoming_dates
from app.storage.circles import birthday_parts
from app.storage.food import MEALS
from app.storage.models import Event
from app.storage.store import DataStore
from app.timeutil import month_bounds, week_bounds

PAST_DAYS = 14
AHEAD_DAYS = 60
MAX_EVENTS = 25
MAX_EXPENSES = 30
MAX_NOTES = 15
MAX_PEOPLE = 30  # the prompt stays short; a Pi 4 reads long prompts slowly
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _born(birthday: str) -> str:
    if not birthday:
        return ""
    month, day, year = birthday_parts(birthday)
    return f", born {day} {date(2000, month, 1):%B}" + (f" {year}" if year else "")


def _day(d: date, today: date) -> str:
    label = f"{d.strftime('%a')} {d.day} {d.strftime('%b')} {d.year}"
    rel = {0: "today", 1: "tomorrow", -1: "yesterday"}.get((d - today).days)
    return f"{label} ({rel})" if rel else label


def _money(amount: Decimal, currency: str) -> str:
    return f"{amount.quantize(Decimal('0.01'))} {currency}"


def _event(e: Event, today: date) -> str:
    if e.all_day or e.start is None:
        when = "all day"
    else:
        when = e.start.strftime("%H:%M") + (f"-{e.end.strftime('%H:%M')}" if e.end else "")
    place = f" at {e.place}" if e.place else ""
    who = f" with {', '.join(e.people)}" if e.people else ""  # names only, never the note
    return f"- {_day(e.date, today)}, {when}: {e.title}{who}{place}"


def _period(label: str, total: svc.PeriodTotal, currency: str) -> str:
    span = f"{total.start.day} {total.start:%b} - {total.end.day} {total.end:%b}"
    if total.start.year != total.end.year:
        span = f"{total.start.day} {total.start:%b %Y} - {total.end.day} {total.end:%b %Y}"
    parts = ", ".join(f"{c.category} {_money(c.total, currency)}" for c in total.by_category)
    return f"- {label} ({span}): total {_money(total.total, currency)}" + (
        f"; by category: {parts}" if parts else "; nothing spent"
    )


def build_context(
    store: DataStore,
    now: datetime,
    currency: str,
    week_start: str = "mon",
    weather: Weather | None = None,
    question: str | None = None,
    full: bool = False,
) -> str:
    """`full` is for a frontier model, which can read far more than Qwen's 2048 tokens: every
    month's totals, a year of expenses and events. The facts are still added up here."""
    today = now.date()
    past_days = 366 if full else PAST_DAYS
    ahead_days = 730 if full else AHEAD_DAYS
    max_events = 400 if full else MAX_EVENTS
    max_expenses = 600 if full else MAX_EXPENSES
    max_notes = 100 if full else MAX_NOTES
    week = week_bounds(today, week_start)
    lines = [
        f"Today is {DAYS[today.weekday()]} {today.day} {today:%B %Y}, time {now:%H:%M}.",
        f"This week is {week[0].day} {week[0]:%b} - {week[1].day} {week[1]:%b} (Monday to "
        "Sunday). Amounts are in " + currency + ".",
    ]

    events = sorted(
        (
            e
            for e in store.events()
            if today - timedelta(days=past_days) <= e.date <= today + timedelta(days=ahead_days)
        ),
        key=lambda e: (e.date, not e.all_day, e.start or datetime.min.time()),
    )[:max_events]
    later = [e for e in events if e.date > today or (e.date == today and not e.all_day
             and e.start and e.start >= now.time())]  # fmt: skip
    lines.append("\nCALENDAR:")
    lines += [_event(e, today) for e in events] or ["- no events"]
    if later:
        lines.append(f"Next event: {_event(later[0], today)[2:]}")

    lines.append("\nREMINDERS:")
    reminders = store.reminders().items
    for r in reminders:
        if r.kind == "once":
            if r.done_on and r.date and r.date < today - timedelta(days=PAST_DAYS):
                continue
            at = f" at {r.time:%H:%M}" if r.time else ""
            state = "done" if r.done_on else "open"
            day = _day(r.date, today) if r.date else "no date"
            lines.append(f"- {r.text}: {day}{at}, {state}")
        else:
            at = f" at {r.time:%H:%M}" if r.time else ""
            every = "every day" if r.kind == "daily" else f"every {DAYS[r.weekday or 0]}"
            lines.append(f"- {r.text}: {every}{at}")
    if not reminders:
        lines.append("- no reminders")

    expenses = [x for x in store.expenses().items if x.currency == currency]
    m = svc.money(today, expenses, currency, week_start)
    last_month_day = month_bounds(today)[0] - timedelta(days=1)
    last = svc.money(last_month_day, expenses, currency, week_start).month
    lines.append("\nSPENDING (already added up, use these totals):")
    asked = asked_period(question, today) if question else None
    if asked:  # the dates in the question, added up here: Qwen cannot add reliably
        days = (asked[1] - asked[0]).days + 1
        label = f"The dates asked about, {days} day{'s' if days > 1 else ''}"
        lines.append(_period(label, svc.period(expenses, *asked), currency))
    lines.append(_period("This week", m.week, currency))
    lines.append(_period(f"This month, {today:%B}", m.month, currency))
    lines.append(_period(f"Last month, {last_month_day:%B}", last, currency))
    if full:
        lines.append("Every month with expenses (already added up):")
        months = sorted({(x.date.year, x.date.month) for x in expenses}, reverse=True)[:24]
        for year, month in months:
            first = date(year, month, 1)
            total = svc.period(expenses, *month_bounds(first))
            lines.append(_period(first.strftime("%B %Y"), total, currency))
    since = date.min if full else last.start
    recent = sorted((x for x in expenses if x.date >= since), key=lambda x: x.date, reverse=True)[
        :max_expenses
    ]
    if recent:
        lines.append("Expenses, newest first:")
        lines += [
            f"- {_day(x.date, today)}: {_money(x.amount, currency)}, {x.category}"
            + (f", {x.note}" if x.note else "")
            for x in recent
        ]

    profile = store.profile()[0]
    if profile.family or profile.notes:
        lines.append("\nABOUT THE FAMILY:")
        for f in profile.family:
            born = f", born {f.birthday.day} {f.birthday:%B %Y}" if f.birthday else ""
            lines.append(f"- {f.name}" + (f" ({f.relation})" if f.relation else "") + born)
        lines += [f"- {n}" for n in profile.notes]
    budget = budget_status(profile, m.month.total)
    if budget:
        state = "left" if budget.left >= 0 else "over budget"
        lines.append(
            f"\nBUDGET: {_money(budget.monthly, currency)} per month; spent "
            f"{_money(budget.spent, currency)} ({budget.percent}%), "
            f"{_money(abs(budget.left), currency)} {state} this month."
        )
    circles = store.circles()[0]
    if circles.people:
        # Names, circles and birthdays only: phone numbers and notes never reach the model.
        names = {c.id: c.name for c in circles.circles}
        lines.append("\nPEOPLE IN MY CIRCLES:")
        for p in circles.people[:MAX_PEOPLE]:
            groups = ", ".join(names[c] for c in p.circles) or "no circle"
            lines.append(f"- {p.name} ({groups})" + _born(p.birthday))
    dates = upcoming_dates(profile, today, ahead=365, people=circles.people, events=store.events())
    if dates:
        lines.append("\nIMPORTANT DATES (next occurrence):")
        lines += [
            f"- {u.label}: {_day(u.date, today)}, in {u.days} days"
            + (f", {u.turns} years" if u.turns else "")
            + (f", with {', '.join(u.people)}" if u.people else "")
            for u in dates[:12]
        ]

    food = store.food()[0]
    planned = [(d, food.plan[d]) for d in (today, today + timedelta(days=1)) if d in food.plan]
    if planned:
        lines.append("\nFOOD PLAN:")
        if food.calories:
            lines.append(f"- Daily calorie target: {food.calories} kcal")
        for d, plan in planned:
            meals = []
            for meal in MEALS:
                f = food.food(plan.get(meal))
                if f:
                    kcal = f" ({f.calories} kcal)" if f.calories is not None else ""
                    meals.append(f"{meal} {f.name}{kcal}")
            lines.append(f"- {_day(d, today)}: " + ("; ".join(meals) or "nothing planned"))

    bought = [  # habits still going: not something bought a few times long ago
        h
        for h in grocery_habits(store.receipts().items)
        if h.interval is not None and (today - h.last).days <= 3 * h.interval + 7
    ]
    listed = [e for e in store.grocery().items if e.kind == "item" and e.status == "open"]
    if bought or listed:
        lines.append("\nSHOPPING HABITS (counted from saved receipts):")
        for h in bought[: 30 if full else 10]:
            lines.append(f"- {h.name}: {h.cadence}, last bought {_day(h.last, today)}")
        if listed:
            lines.append("Shopping list now: " + ", ".join(f"{e.name} x{e.qty:g}" for e in listed))
    seen = ProductService(store, currency).summary_lines(
        today, days=90 if full else 30, limit=60 if full else 8
    )
    if seen:  # products.md: what was bought, in English, counted in code
        lines.append("\nWHAT WAS BOUGHT (English names, from receipts, counted):")
        lines += seen

    notes = sorted(store.notes().items, key=lambda n: n.created, reverse=True)[:max_notes]
    lines.append("\nNOTES:")
    lines += [f"- {n.text} (saved {_day(n.created.date(), today)})" for n in notes] or [
        "- no notes"
    ]

    if weather:
        lines.append("\nWEATHER:")
        lines.append(
            f"- Now in {weather.location}: {round(weather.current.temperature_c)} degrees, "
            f"{weather.current.description.lower()}."
        )
        for d in weather.daily[:3]:
            rain = (
                f", {d.precipitation_probability}% chance of rain"
                if d.precipitation_probability is not None
                else ""
            )
            lines.append(
                f"- {_day(d.date, today)}: {d.description.lower()}, high "
                f"{round(d.max_c)}, low {round(d.min_c)}{rain}"
            )
    return "\n".join(lines)


SYSTEM = (
    "You are Elsa, a personal assistant. Answer the question using only the FACTS below. "
    "Use the totals exactly as written; do not add numbers up yourself. If the facts do not "
    "contain the answer, say you don't have that in your data. Never invent events, amounts, "
    "names or dates. You cannot add, change or delete anything yourself: if asked to, tell "
    "them to say it as a command, like “add dentist tomorrow at 9” or “delete the dentist "
    "event”, and Elsa will ask them to confirm. Write plain text only: no Markdown, no "
    "** or #. Answer in one to three short sentences. When listing several items, put each "
    "on its own line starting with “• ”, day first, like “• Mon 4 Jan, 16:00–17:00: Doctor”."
)


def chat_messages(question: str, context: str) -> list[dict]:
    return [
        {"role": "system", "content": f"{SYSTEM}\n\nFACTS:\n{context}"},
        {"role": "user", "content": question},
    ]
