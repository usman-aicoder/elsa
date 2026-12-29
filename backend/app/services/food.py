"""Food: my foods, the daily calorie target and the week plan (FOOD.md). The only writer of
food.md.

The plan is made by code, not by Qwen (FOOD.md §2): only foods marked for a meal go there,
the same food is not repeated at a meal on consecutive days or twice in a day when there are
enough foods, and a day's calories stay near the target.
"""

import itertools
import random
import re
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime, timedelta

from pydantic import BaseModel, Field, field_validator

from app.ai import food_words
from app.services import food_library
from app.services.actions import Conflict, Invalid, NotFound
from app.storage import writer
from app.storage.food import (
    FILE,
    FOODS_SECTION,
    HEADER,
    MAX_CALORIES,
    MAX_FOODS,
    MEALS,
    MIN_CALORIES,
    PLAN_SECTION,
    DayPlan,
    Food,
    FoodData,
    FoodIn,
    Meal,
    add_food,
    food_line,
    set_diet,
    set_plan,
)
from app.storage.models import Event
from app.storage.store import DataStore
from app.timeutil import week_bounds

KEEP_WEEKS = 8
MEAL_WORD = re.compile(r"\b(breakfast|lunch|dinner|supper)\b", re.IGNORECASE)
POOL = 10  # candidates per meal and day; 10^3 combinations stays quick on a Pi

# --- the planner (pure, so it is easy to test) ----------------------------------------------


def _calorie_gap(foods: list[Food | None], target: int | None) -> float:
    if not target or any(f is None or f.calories is None for f in foods):
        return 0.0
    return abs(sum(f.calories for f in foods if f) - target) / 40  # 40 kcal off = 1 point


def plan_days(
    foods: list[Food],
    days: list[date],
    target: int | None,
    seed: str,
    around: dict[date, DayPlan] | None = None,
) -> list[DayPlan]:
    """A plan for `days`. `around` are the week's other planned days, which count for
    variety but are not changed."""
    around = dict(around or {})
    pools = {m: [f for f in foods if m in f.meals] for m in MEALS}
    used: Counter[str] = Counter(
        fid for d in around.values() for m in MEALS if (fid := d.get(m)) is not None
    )
    out: list[DayPlan] = []
    for day in days:
        rng = random.Random(f"{seed}/{day.isoformat()}")
        jitter = {f.id: rng.random() * 3 for f in foods}
        near = [p for n in (-1, 1) if (p := around.get(day + timedelta(days=n)))]
        options = []
        for m in MEALS:
            pool = sorted(pools[m], key=lambda f: (used[f.id], jitter[f.id]))[:POOL]
            options.append(pool or [None])
        best: tuple = (None, None, None)
        best_score = float("inf")
        for combo in itertools.product(*options):
            ids = [f.id for f in combo if f]
            score = sum(used[i] * 10 + jitter[i] for i in ids)
            for m, f in zip(MEALS, combo, strict=True):
                if f:
                    score += 25 * sum(1 for p in near if p.get(m) == f.id)
            score += 15 * (len(ids) - len(set(ids)))
            score += _calorie_gap(list(combo), target)
            if score < best_score:
                best, best_score = combo, score
        chosen = {m: f.id if f else None for m, f in zip(MEALS, best, strict=True)}
        plan = DayPlan(date=day, **chosen)
        used.update(fid for m in MEALS if (fid := plan.get(m)))
        around[day] = plan
        out.append(plan)
    return out


def pick_other(
    foods: list[Food],
    day: DayPlan,
    meal: str,
    target: int | None,
    week: dict[date, DayPlan],
    seed: str,
    avoid: tuple[str, ...] = (),
) -> Food | None:
    """Something else for one meal: the best food for that slot apart from the current one.
    `avoid` are the foods already swapped away from it, so pressing again goes round them all."""
    current = day.get(meal)
    pool = [f for f in foods if meal in f.meals and f.id != current]
    if not pool:
        return None
    rng = random.Random(seed)
    used = Counter(fid for d in week.values() for m in MEALS if (fid := d.get(m)) is not None)
    others = {m: day.get(m) for m in MEALS if m != meal}
    by_id = {f.id: f for f in foods}
    near = [week.get(day.date + timedelta(days=n)) for n in (-1, 1)]

    def score(f: Food) -> float:
        s = used[f.id] * 10 + rng.random() * 8 + 40 * (f.id in avoid)
        s += 25 * sum(1 for d in near if d is not None and d.get(meal) == f.id)
        s += 15 * (f.id in others.values())
        meals = [by_id.get(others[m]) if m != meal else f for m in MEALS]
        return s + _calorie_gap(meals, target)

    return min(pool, key=score)


# --- what the browser receives ---------------------------------------------------------------


class DayOut(DayPlan):
    calories: int | None  # the known calories of the day's meals
    complete: bool  # every planned meal has known calories


class WeekOut(BaseModel):
    start: date
    days: list[DayOut]
    planned: bool


class FoodOut(BaseModel):
    calories: int | None
    foods: list[Food]
    week: WeekOut


class DietIn(BaseModel):
    calories: int | None = Field(None, ge=MIN_CALORIES, le=MAX_CALORIES)


class SetupItem(BaseModel):
    name: str = Field(max_length=60)
    meals: list[Meal] = []  # empty: the starter food's meals


class SetupIn(BaseModel):
    foods: list[SetupItem] = Field(max_length=60)


class WishIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)


class MealWish(BaseModel):
    """A food-plan sentence, read but not saved: the chat shows it as a card first."""

    date: date
    meal: Meal
    food: str  # empty when there is nothing to suggest
    new: bool  # not in my foods yet; saving adds it


class PlanIn(BaseModel):
    week: date


class SlotIn(BaseModel):
    food: str | None = None  # one of my foods, or None to leave the meal empty
    swap: bool = False  # "something else": Elsa picks
    name: str | None = Field(None, max_length=60)  # a food by name, added to my foods if new

    @field_validator("name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = " ".join(v.split())
        if not v or "|" in v or ";" in v:
            raise ValueError("write a food name without '|' or ';'")
        return v


# --- the service ----------------------------------------------------------------------------


class FoodService:
    def __init__(self, store: DataStore, week_start: str, clock: Callable[[], datetime]):
        self.store = store
        self.week_start = week_start
        self.clock = clock
        self._swapped: dict[tuple[date, str], list[str]] = {}  # foods "something else" replaced
        self.on_today_changed: Callable[[], None] | None = None  # the briefing's dinner

    @property
    def _path(self):
        return self.store.path(FILE)

    def _today(self) -> date:
        return self.clock().date()

    def _edit(self, change: Callable[[list[str]], list[str]]) -> None:
        self.ensure()
        writer.edit_lines(self._path, HEADER, change)
        self.store.invalidate(FILE)

    def data(self) -> FoodData:
        self.ensure()
        return self.store.food()[0]

    def ensure(self) -> None:
        """Create food.md from the dinner ideas in preferences.md the first time."""
        if self._path.exists():
            return
        ideas = self.store.preferences()[0].dinner_ideas

        def seed(lines: list[str]) -> list[str]:
            if any(writer.line_id(line) for line in lines):
                return lines  # another request created it first
            out = [HEADER, FOODS_SECTION]
            for idea in ideas[:MAX_FOODS]:
                known = food_library.find(idea)
                try:
                    base = known or FoodIn(name=idea, meals=["dinner"])
                except ValueError:
                    continue
                if any(f"| {base.name} |" in ln for ln in out):
                    continue
                out.append(food_line(Food(id=writer.new_id("f", out), **base.model_dump())))
            return [*out, PLAN_SECTION]

        writer.edit_lines(self._path, HEADER, seed)
        self.store.invalidate(FILE)

    # --- reading -----------------------------------------------------------------------------

    def week_start_of(self, day: date) -> date:
        return week_bounds(day, self.week_start)[0]

    def overview(self, week: date | None = None) -> FoodOut:
        start = self.week_start_of(week or self._today())
        days = [start + timedelta(days=n) for n in range(7)]
        data = self.data()
        this_week = self.week_start_of(self._today())
        planned = any(d in data.plan for d in days)
        if not planned and data.foods and start in (this_week, this_week + timedelta(days=7)):
            self._save_days(plan_days(data.foods, days, data.calories, start.isoformat()))
            data, planned = self.data(), True
        return FoodOut(
            calories=data.calories,
            foods=sorted(data.foods, key=lambda f: f.name.casefold()),
            week=WeekOut(
                start=start,
                days=[self._day_out(data, data.plan.get(d) or DayPlan(date=d)) for d in days],
                planned=planned,
            ),
        )

    @staticmethod
    def _day_out(data: FoodData, plan: DayPlan) -> DayOut:
        meals = [data.food(plan.get(m)) for m in MEALS]
        known = [f.calories for f in meals if f and f.calories is not None]
        return DayOut(
            **plan.model_dump(),
            calories=sum(known) if known else None,
            complete=all(f is None or f.calories is not None for f in meals),
        )

    def meals_on(self, day: date) -> dict[str, Food | None]:
        """What is planned for a day, without planning anything."""
        if not self._path.exists():
            return {}
        data = self.store.food()[0]
        plan = data.plan.get(day)
        return {m: data.food(plan.get(m)) for m in MEALS} if plan else {}

    def planned(self, day: date, meal: str) -> str | None:
        """The name of the dish planned for one meal (the plan holds a dish's id)."""
        if not self._path.exists():
            return None
        data = self.store.food()[0]
        plan = data.plan.get(day)
        key = plan.get(meal) if plan else None
        if not key:
            return None
        found = data.food(key)
        return found.name if found else key

    # --- the plan ----------------------------------------------------------------------------

    def save_days(self, days: list[DayPlan]) -> None:
        self._save_days(days)

    def _save_days(self, days: list[DayPlan]) -> None:
        keep_from = self._today() - timedelta(weeks=KEEP_WEEKS)
        self._edit(lambda lines: set_plan(lines, days, keep_from))
        if self.on_today_changed and any(d.date == self._today() for d in days):
            self.on_today_changed()  # tonight's dinner in the briefing follows the plan

    def plan_event(self, event: Event) -> None:
        """A calendar event that is a meal ("Christmas dinner", "lunch with Sara") also fills
        that day's slot, so the Food page, the briefing, chat and Telegram agree with the
        calendar. A bare "dinner" says nothing about the food, so it is left alone."""
        found = MEAL_WORD.search(event.title)
        if event.source != "calendar" or not found:
            return
        word = found.group(1).lower()
        name = " ".join(event.title.split())[:60]
        if name.casefold() == word:
            return
        self.choose_by_name(event.date, "dinner" if word == "supper" else word, name)  # type: ignore[arg-type]

    def replan(self, week: date) -> FoodOut:
        """Plan the week again. In the current week, days that have passed stay as they were."""
        start = self.week_start_of(week)
        data = self.data()
        if not data.foods:
            raise Invalid("add some foods first")
        today = self._today()
        days = [start + timedelta(days=n) for n in range(7)]
        todo = [d for d in days if d >= today] or days
        kept = {d: p for d, p in data.plan.items() if d in days and d not in todo}
        seed = f"{start.isoformat()}/{self.clock().timestamp()}"
        self._save_days(plan_days(data.foods, todo, data.calories, seed, kept))
        return self.overview(start)

    def set_slot(self, day: date, meal: Meal, body: SlotIn) -> DayOut:
        data = self.data()
        plan = data.plan.get(day) or DayPlan(date=day)
        if body.name:
            food_id: str | None = self._by_name(meal, body.name).id
        elif body.swap:
            other = self._other(data, plan, meal)
            if other is None:
                raise Conflict(f"there is no other food for {meal}; add one in Settings")
            if current := plan.get(meal):
                gone = self._swapped.setdefault((day, meal), [])
                self._swapped[(day, meal)] = [*gone, current][-5:]
            food_id = other.id if isinstance(other, Food) else self._by_name(meal, other.name).id
        else:
            if body.food is not None and data.food(body.food) is None:
                raise Invalid(f"food '{body.food}' not found")
            food_id = body.food
        plan = plan.model_copy(update={meal: food_id})
        self._save_days([plan])
        data = self.data()
        return self._day_out(data, data.plan[day])

    def choose_by_name(self, day: date, meal: Meal, name: str) -> Food:
        """From chat: put a food in a slot by name, adding it as a new food when needed."""
        food = self._by_name(meal, name)
        self.set_slot(day, meal, SlotIn(food=food.id))
        return food

    def _by_name(self, meal: Meal, name: str) -> Food:
        """My food with this name (marked for this meal), added first when it is new: from the
        starter foods when it is one of them, so it comes with its recipe."""
        data = self.data()
        food = next((f for f in data.foods if f.name.casefold() == name.casefold()), None)
        if food is None:
            known = food_library.find(name)
            base = FoodIn(**known.model_dump() | {"meals": [*known.meals, meal]}) if known else None
            food = self.add_food(base or FoodIn(name=name, meals=[meal]))
        elif meal not in food.meals:
            food = self.update_food(
                food.id, FoodIn(**food.model_dump(exclude={"id"}) | {"meals": food.meals + [meal]})
            )
        return food

    def wish(self, text: str) -> MealWish | None:
        """'fish and fries for lunch today' -> the meal it would change, or None."""
        req = food_words.parse(text, self.clock())
        if req is None:
            return None
        name = req.food
        if name is None:  # "something else"
            other = self.suggestion(req.day, req.meal)
            name = other.name if other else ""
        mine = {f.name.casefold() for f in self.data().foods}
        new = bool(name) and name.casefold() not in mine
        return MealWish(date=req.day, meal=req.meal, food=name, new=new)

    def suggestion(self, day: date, meal: Meal) -> Food | FoodIn | None:
        """Something else for a slot, without saving it (the chat card shows it first). A
        starter food (FoodIn) when none of my foods fits."""
        data = self.data()
        plan = data.plan.get(day) or DayPlan(date=day)
        return self._other(data, plan, meal)

    def _starter(self, data: FoodData, plan: DayPlan, meal: str) -> FoodIn | None:
        """A starter food for this meal that is not in my foods yet, so "something else" works
        even with few foods of my own."""
        mine = {f.name.casefold() for f in data.foods}
        pool = [
            f for f in food_library.LIBRARY if meal in f.meals and f.name.casefold() not in mine
        ]
        if not pool:
            return None
        return random.Random(f"{plan.date}/{meal}/{self.clock().timestamp()}").choice(pool)

    def _other(self, data: FoodData, plan: DayPlan, meal: str) -> Food | FoodIn | None:
        """Another of my foods for this meal; once all of them have been swapped away, a
        starter food I don't have yet, so pressing again keeps offering something new."""
        week = {d: p for d, p in data.plan.items() if abs((d - plan.date).days) <= 7}
        seed = f"{plan.date}/{meal}/{self.clock().timestamp()}"
        avoid = tuple(self._swapped.get((plan.date, meal), []))
        mine = pick_other(data.foods, plan, meal, data.calories, week, seed, avoid)
        if mine is not None and mine.id not in avoid:
            return mine
        return self._starter(data, plan, meal) or mine

    # --- foods and the diet ----------------------------------------------------------------

    def set_diet(self, body: DietIn) -> DietIn:
        self._edit(lambda lines: set_diet(lines, body.calories))
        return body

    def _unique(self, data: FoodData, name: str, keep: str | None = None) -> None:
        if any(f.name.casefold() == name.casefold() and f.id != keep for f in data.foods):
            raise Conflict(f"there is already a food called '{name}'")

    def add_food(self, body: FoodIn) -> Food:
        data = self.data()
        if len(data.foods) >= MAX_FOODS:
            raise Conflict(f"you can have at most {MAX_FOODS} foods")
        self._unique(data, body.name)
        created: list[Food] = []

        def change(lines: list[str]) -> list[str]:
            created.append(Food(id=writer.new_id("f", lines), **body.model_dump()))
            return add_food(lines, food_line(created[0]))

        self._edit(change)
        return created[0]

    def update_food(self, food_id: str, body: FoodIn) -> Food:
        data = self.data()
        if data.food(food_id) is None:
            raise NotFound(f"food '{food_id}' not found")
        self._unique(data, body.name, keep=food_id)
        food = Food(id=food_id, **body.model_dump())
        self._edit(lambda lines: writer.replace_line(lines, food_id, food_line(food)))
        # a food taken off a meal leaves that meal's slots
        dropped = [m for m in MEALS if m not in food.meals]
        changed = [
            p.model_copy(update={m: None for m in dropped if p.get(m) == food_id})
            for p in data.plan.values()
            if any(p.get(m) == food_id for m in dropped)
        ]
        if changed:
            self._save_days(changed)
        return food

    def delete_food(self, food_id: str) -> None:
        data = self.data()
        if data.food(food_id) is None:
            raise NotFound(f"food '{food_id}' not found")
        changed = [
            p.model_copy(update={m: None for m in MEALS if p.get(m) == food_id})
            for p in data.plan.values()
            if any(p.get(m) == food_id for m in MEALS)
        ]
        self._edit(lambda lines: writer.remove_line(lines, food_id))
        if changed:
            self._save_days(changed)

    def fill_gaps(self) -> None:
        """After foods are added: give empty meals from today on (this week and next, where
        planned) a food, so new breakfast or lunch foods show up without "Plan again"."""
        data = self.data()
        today = self._today()
        start = self.week_start_of(today)
        week = dict(data.plan)
        changed = []
        for day in (start + timedelta(days=n) for n in range(14)):
            if day < today or day not in week:
                continue
            plan = week[day]
            for meal in MEALS:
                if plan.get(meal) is None:
                    seed = f"{day}/{meal}/fill"
                    food = pick_other(data.foods, plan, meal, data.calories, week, seed)
                    if food:
                        plan = plan.model_copy(update={meal: food.id})
            if plan != week[day]:
                week[day] = plan
                changed.append(plan)
        if changed:
            self._save_days(changed)

    def setup(self, body: SetupIn) -> FoodOut:
        """Onboarding: add the foods I usually eat (starter foods by name, or new ones)."""
        names = {f.name.casefold() for f in self.data().foods}
        for item in body.foods:
            known = food_library.find(item.name)
            if known:
                base = known.model_copy(update={"meals": item.meals}) if item.meals else known
            elif item.meals:
                base = FoodIn(name=item.name, meals=item.meals)
            else:
                raise Invalid(f"say which meals '{item.name}' is for")
            if base.name.casefold() in names:
                continue
            self.add_food(base)
            names.add(base.name.casefold())
        self.fill_gaps()
        return self.overview()
