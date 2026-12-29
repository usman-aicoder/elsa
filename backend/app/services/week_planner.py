"""A week of meals written by the frontier model: healthy, a desi and western mix, mostly the
family's own dishes. Only when "Food plan" is switched on (Settings → Frontier model), and only
when the person presses the button on the Food page.

What is sent: the dish names (with their meals and calories), the household notes from the
profile ("we do not eat pork", "on Sunday we eat biryani"), the family's relations and ages (no
names) and the calorie goals. The answer is a proposal: code checks every slot is a known dish or
one of at most three new ones, drops anything that breaks a "we do not eat …" rule, and nothing
changes until the person presses "Use this plan".
"""

import re
import secrets
import time
from datetime import date, timedelta

from pydantic import BaseModel, ValidationError

from app.integrations.frontier import FrontierError
from app.services.actions import Conflict, Invalid
from app.services.food import FoodOut, FoodService
from app.storage.food import MEALS, DayPlan, FoodIn

MAX_NEW = 3
KEEP_SECONDS = 2 * 60 * 60
# "we do not eat pork" also means these
ALSO = {
    "pork": ["pork", "bacon", "ham", "pancetta", "prosciutto", "salami", "chorizo", "lard",
             "gammon", "fläsk", "skinka", "pepperoni"],
    "beef": ["beef", "steak", "nötkött", "veal"],
    "alcohol": ["wine", "beer", "rum", "brandy", "vodka", "sherry"],
}  # fmt: skip
NEVER = re.compile(r"\b(?:do not|don't|dont|never|no)\s+(?:eat|eats|have|drink)\s+([a-zåäö ,]+)",
                   re.I)  # fmt: skip


class PlannedDay(BaseModel):
    date: date
    breakfast: str | None = None
    lunch: str | None = None
    dinner: str | None = None


class PlanProposal(BaseModel):
    id: str
    week: date
    days: list[PlannedDay]  # dish names, as they will be planned
    new_foods: list[FoodIn]  # dishes that are not in the family's list yet
    note: str = ""
    dropped: list[str] = []  # what code left out, and why


def forbidden(notes: list[str]) -> list[str]:
    words: list[str] = []
    for note in notes:
        for m in NEVER.finditer(note):
            for word in re.split(r",|\band\b|\bor\b", m.group(1)):
                w = word.strip().lower()
                if w:
                    words += ALSO.get(w, [w.rstrip("s"), w])
    return sorted(set(words))


def breaks_rule(food: FoodIn, words: list[str]) -> str | None:
    """The rule word in the dish, if any. Short words must be whole words ("ham" is not in
    "hamburger"); longer ones may start a compound ("fläskfilé")."""
    text = " ".join([food.name, *food.ingredients]).lower()
    for w in words:
        end = r"\b" if len(w) < 5 else ""
        if re.search(rf"\b{re.escape(w)}{end}", text):
            return w
    return None


class WeekPlanner:
    def __init__(self, food: FoodService, frontier, store, clock):
        self.food, self.frontier, self.store, self.clock = food, frontier, store, clock
        self._proposals: dict[str, tuple[float, PlanProposal]] = {}

    def ready(self) -> bool:
        return bool(self.frontier and self.frontier.food_plan_on)

    def _ask(self, days: list[date]) -> str:
        data = self.food.data()
        profile = self.store.profile()[0]
        today = self.clock().date()
        family = []
        for m in profile.family:
            age = ""
            if m.birthday:
                years = (
                    today.year
                    - m.birthday.year
                    - ((today.month, today.day) < (m.birthday.month, m.birthday.day))
                )
                age = f", {years} years"  # fmt: skip
            family.append(f"{m.relation or 'family member'}{age}")
        goals = [g for g in self.store.health()[0].goals if g.kind == "calories"]
        dishes = "\n".join(
            f"- {f.name} ({', '.join(f.meals)}{f', {f.calories} kcal' if f.calories else ''})"
            for f in sorted(data.foods, key=lambda f: f.name.casefold())
        )
        lines = [
            "Plan breakfast, lunch and dinner for these days: "
            + ", ".join(f"{d:%A} {d.isoformat()}" for d in days)
            + ".",
            "The family: " + ("; ".join(family) or "not given") + ".",
            "Household rules (follow every one): " + ("; ".join(profile.notes) or "none") + ".",
        ]
        if data.calories:
            lines.append(f"Daily calorie target per adult: about {data.calories} kcal.")
        if goals:
            lines.append("Calorie goals: " + ", ".join(f"at most {g.value} kcal a day"
                                                       for g in goals) + ".")  # fmt: skip
        lines += [
            "Their dishes (use these for most meals, with these exact names):",
            dishes or "- none yet",
            "Make it healthy and varied: a mix of desi (South Asian) and western dishes, "
            "vegetables every day, fish at least twice a week, lentils or beans at least twice, "
            "not the same dinner twice in the week, lighter dinners on work days. A dish may only "
            "go in a meal it is marked for, unless it is a new dish.",
            f"You may add at most {MAX_NEW} new dishes the family would like (desi or western), "
            "each with ingredients as 'Name, amount' and short steps.",
            'Reply with JSON: {"days": [{"date": "YYYY-MM-DD", "breakfast": dish name, "lunch": '
            'dish name, "dinner": dish name}], "new_dishes": [{"name": string, "meals": '
            '["breakfast"|"lunch"|"dinner"], "calories": number per serving, "ingredients": '
            '[string], "steps": [string]}], "note": "one sentence on the idea of this week"}',
        ]
        return "\n".join(lines)

    async def propose(self, week: date) -> PlanProposal:
        if not self.ready():
            raise Conflict("The food plan by the frontier model is off. Switch on “Food plan” "
                           "under Settings → Frontier model.")  # fmt: skip
        start = self.food.week_start_of(week)
        today = self.clock().date()
        days = [d for d in (start + timedelta(days=n) for n in range(7)) if d >= today]
        if not days:
            raise Invalid("that week is over")
        try:
            raw = await self.frontier.plan_week(self._ask(days))
        except FrontierError as exc:
            raise FrontierPlanError(str(exc)) from exc
        return self._check(raw, start, days)

    def _check(self, raw: dict, start: date, days: list[date]) -> PlanProposal:
        data = self.food.data()
        rules = forbidden(self.store.profile()[0].notes)
        mine = {f.name.casefold(): f for f in data.foods}
        dropped: list[str] = []
        new: dict[str, FoodIn] = {}
        for row in (raw.get("new_dishes") or [])[: MAX_NEW + 2]:
            if not isinstance(row, dict) or len(new) >= MAX_NEW:
                continue

            def clean(values, longest: int, most: int) -> list[str]:
                return [" ".join(str(v).replace(";", ",").replace("|", "/").split())[:longest]
                        for v in values or []][:most]  # fmt: skip

            try:
                food = FoodIn(
                    name=" ".join(str(row.get("name") or "").replace("|", " ").split())[:60],
                    meals=[m for m in row.get("meals") or [] if m in MEALS] or ["dinner"],
                    calories=int(row["calories"]) if row.get("calories") else None,
                    ingredients=clean(row.get("ingredients"), 80, 20),
                    steps=clean(row.get("steps"), 300, 15),
                )
            except (ValidationError, ValueError, TypeError):
                dropped.append(f"a new dish that could not be read ({row.get('name')})")
                continue
            if food.name.casefold() in mine:
                continue  # they already have it
            if word := breaks_rule(food, rules):
                dropped.append(f"{food.name} (has {word})")
                continue
            new[food.name.casefold()] = food
        by_day = {}
        for row in raw.get("days") or []:
            if isinstance(row, dict):
                try:
                    by_day[date.fromisoformat(str(row.get("date")))] = row
                except ValueError:
                    continue
        planned = []
        for d in days:
            row = by_day.get(d, {})
            slots: dict[str, str | None] = {}
            for meal in MEALS:
                name = " ".join(str(row.get(meal) or "").split())
                found = mine.get(name.casefold()) or new.get(name.casefold())
                if name and found is None:
                    dropped.append(f"{d:%a} {meal}: “{name}” is not one of your dishes")
                slots[meal] = found.name if found else None
            planned.append(PlannedDay(date=d, **slots))
        used = {n.casefold() for p in planned for n in (p.breakfast, p.lunch, p.dinner) if n}
        proposal = PlanProposal(
            id="wp-" + secrets.token_hex(4), week=start, days=planned,
            new_foods=[f for k, f in new.items() if k in used],
            note=str(raw.get("note") or "")[:300], dropped=dropped[:10],
        )  # fmt: skip
        if not any(n for p in planned for n in (p.breakfast, p.lunch, p.dinner)):
            raise FrontierPlanError("The model's plan used none of your dishes. Try again.")
        self._tidy()
        self._proposals[proposal.id] = (time.monotonic(), proposal)
        return proposal

    def _tidy(self) -> None:
        now = time.monotonic()
        for key in [k for k, (at, _) in self._proposals.items() if now - at > KEEP_SECONDS]:
            del self._proposals[key]

    def accept(self, proposal_id: str) -> FoodOut:
        """Add the new dishes, then plan the days exactly as proposed (empty slots stay empty)."""
        self._tidy()
        found = self._proposals.pop(proposal_id, None)
        if found is None:
            raise Invalid("that plan is no longer waiting; ask for a new one")
        proposal = found[1]
        for food in proposal.new_foods:
            if not any(f.name.casefold() == food.name.casefold() for f in self.food.data().foods):
                self.food.add_food(food)
        ids = {f.name.casefold(): f.id for f in self.food.data().foods}
        today = self.clock().date()
        plans = [
            DayPlan(date=p.date, **{m: ids.get((getattr(p, m) or "").casefold()) for m in MEALS})
            for p in proposal.days if p.date >= today
        ]  # fmt: skip
        self.food.save_days(plans)
        return self.food.overview(proposal.week)

    def discard(self, proposal_id: str) -> None:
        self._proposals.pop(proposal_id, None)


class FrontierPlanError(Exception):
    """The provider failed or answered nonsense: shown to the person (502)."""
