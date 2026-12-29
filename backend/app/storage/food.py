"""food.md: my foods, a daily calorie target and the week plan (FOOD.md).

    # Food
    ## Diet
    - calories: 2000
    ## Foods
    - f-1a2b | Oatmeal | breakfast | 350 | Oats, 1 dl; Milk, 2 dl | Boil the milk; Add the oats
    - f-3c4d | Pasta | dinner
    ## Plan
    - 2026-11-02 | f-1a2b | | f-3c4d

A food line is id | name | meals | calories | ingredients | steps; ingredients and steps are
separated by ';'. A plan line is date | breakfast | lunch | dinner, each a food id or empty.
"""

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.storage.circles import insert_in_section
from app.storage.models import ParseWarning

FILE = "food.md"
HEADER = "# Food"
DIET_SECTION = "## Diet"
FOODS_SECTION = "## Foods"
PLAN_SECTION = "## Plan"
MEALS: tuple[str, ...] = ("breakfast", "lunch", "dinner")
Meal = Literal["breakfast", "lunch", "dinner"]
MAX_FOODS = 200
MIN_CALORIES, MAX_CALORIES = 1000, 5000

FOOD_ID = re.compile(r"^f-[0-9a-f]{4}$")
DIET_LINE = re.compile(r"^-\s*calories\s*:\s*(\d+)\s*$", re.IGNORECASE)


def _text(value: str, what: str, semicolon: bool = False) -> str:
    value = " ".join(value.split())
    if "|" in value or (semicolon and ";" in value):
        raise ValueError(f"{what} must not contain '|'" + (" or ';'" if semicolon else ""))
    return value


def _items(values: list[str], what: str, longest: int) -> list[str]:
    out = [_text(v, what, semicolon=True) for v in values]
    if any(len(v) > longest for v in out):
        raise ValueError(f"each {what} can be at most {longest} characters")
    return [v for v in out if v]


class FoodIn(BaseModel):
    name: str = Field(max_length=60)
    meals: list[Meal] = Field(min_length=1)
    calories: int | None = Field(None, ge=0, le=3000)  # one serving
    ingredients: list[str] = Field(default=[], max_length=20)
    steps: list[str] = Field(default=[], max_length=15)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = _text(v, "name")
        if not v:
            raise ValueError("name is required")
        return v

    @field_validator("meals")
    @classmethod
    def _meals(cls, v: list[str]) -> list[str]:
        return [m for m in MEALS if m in v]  # breakfast, lunch, dinner order; no repeats

    @field_validator("ingredients")
    @classmethod
    def _ingredients(cls, v: list[str]) -> list[str]:
        return _items(v, "ingredient", 80)

    @field_validator("steps")
    @classmethod
    def _steps(cls, v: list[str]) -> list[str]:
        return _items(v, "step", 300)


class Food(FoodIn):
    id: str


class DayPlan(BaseModel):
    date: date
    breakfast: str | None = None
    lunch: str | None = None
    dinner: str | None = None

    def get(self, meal: str) -> str | None:
        return getattr(self, meal)


class FoodData(BaseModel):
    calories: int | None = None  # daily target
    foods: list[Food] = []
    plan: dict[date, DayPlan] = {}

    def food(self, food_id: str | None) -> Food | None:
        return next((f for f in self.foods if f.id == food_id), None) if food_id else None


def food_line(f: Food) -> str:
    fields = [
        f.id,
        f.name,
        " ".join(f.meals),
        "" if f.calories is None else str(f.calories),
        "; ".join(f.ingredients),
        "; ".join(f.steps),
    ]
    return ("- " + " | ".join(fields)).rstrip(" |")


def plan_line(d: DayPlan) -> str:
    slots = "".join(f" | {d.get(m)}" if d.get(m) else " |" for m in MEALS)
    return f"- {d.date.isoformat()}{slots}".rstrip(" |")


def diet_line(calories: int) -> str:
    return f"- calories: {calories}"


def _section_bounds(lines: list[str], section: str) -> tuple[int, int] | None:
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip() == section)
    except StopIteration:
        return None
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].strip().startswith("## ")),
        len(lines),
    )
    return start, end


def set_diet(lines: list[str], calories: int | None) -> list[str]:
    bounds = _section_bounds(lines, DIET_SECTION)
    if bounds is None:
        if calories is None:
            return lines
        header = 1 if lines and lines[0].startswith("# ") else 0
        return [*lines[:header], DIET_SECTION, diet_line(calories), *lines[header:]]
    start, end = bounds
    body = [ln for ln in lines[start + 1 : end] if not DIET_LINE.match(ln.strip())]
    new = [diet_line(calories)] if calories is not None else []
    return [*lines[: start + 1], *new, *body, *lines[end:]]


def set_plan(lines: list[str], days: list[DayPlan], keep_from: date) -> list[str]:
    """Put these days into the Plan section, sorted by date. Days before `keep_from` are
    dropped; lines that are not plan days are kept at the end of the section."""
    bounds = _section_bounds(lines, PLAN_SECTION)
    if bounds is None:
        lines, bounds = [*lines, PLAN_SECTION], (len(lines), len(lines) + 1)
    start, end = bounds
    by_date: dict[date, str] = {}
    other: list[str] = []
    for ln in lines[start + 1 : end]:
        day = _plan_date(ln)
        if day is None:
            if ln.strip():
                other.append(ln)
        elif day >= keep_from:
            by_date[day] = ln
    for d in days:
        by_date[d.date] = plan_line(d)
    body = [by_date[d] for d in sorted(by_date)] + other
    return [*lines[: start + 1], *body, *lines[end:]]


def _plan_date(line: str) -> date | None:
    s = line.strip()
    if not s.startswith("- "):
        return None
    try:
        return date.fromisoformat(s[2:].split("|")[0].strip())
    except ValueError:
        return None


def add_food(lines: list[str], line: str) -> list[str]:
    if _section_bounds(lines, FOODS_SECTION) is None and (
        b := _section_bounds(lines, PLAN_SECTION)
    ):
        lines = [*lines[: b[0]], FOODS_SECTION, *lines[b[0] :]]  # Foods before Plan
    return insert_in_section(lines, FOODS_SECTION, line)


def _reason(exc: ValueError) -> str:
    if isinstance(exc, ValidationError):
        return exc.errors()[0]["msg"].removeprefix("Value error, ")
    return str(exc)


def _split(text: str) -> list[str]:
    return [p.strip() for p in text.split(";") if p.strip()]


def parse_food(text: str) -> tuple[FoodData, list[ParseWarning]]:
    data = FoodData()
    warnings: list[ParseWarning] = []
    section = ""

    def warn(line_no: int, raw: str, reason: str) -> None:
        warnings.append(ParseWarning(file=FILE, line_no=line_no, text=raw, reason=reason))

    plan_rows: list[tuple[int, str, list[str]]] = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if line.startswith("## "):
            section = line
            continue
        if not line or line.startswith("#"):
            continue
        if not line.startswith("- "):
            warn(line_no, raw, "not an entry line (entries start with '- ')")
            continue
        if section == DIET_SECTION:
            m = DIET_LINE.match(line)
            if not m or not MIN_CALORIES <= int(m.group(1)) <= MAX_CALORIES:
                warn(line_no, raw, f"expected 'calories: {MIN_CALORIES}-{MAX_CALORIES}'")
                continue
            data.calories = int(m.group(1))
            continue
        fields = [f.strip() for f in line[2:].split("|")]
        if section == FOODS_SECTION:
            try:
                if not FOOD_ID.match(fields[0]) or len(fields) < 3:
                    raise ValueError(
                        "expected 'f-xxxx | name | meals | calories | ingredients | steps'"
                    )
                if any(f.id == fields[0] for f in data.foods):
                    raise ValueError(f"duplicate id '{fields[0]}'")
                if len(data.foods) == MAX_FOODS:
                    raise ValueError(f"more than {MAX_FOODS} foods")
                name, meals, calories, ingredients = (fields[1:] + [""] * 3)[:4]
                food = Food(
                    id=fields[0],
                    name=name,
                    meals=meals.lower().split(),
                    calories=int(calories) if calories else None,
                    ingredients=_split(ingredients),
                    steps=_split("; ".join(fields[5:])),  # a hand-typed '|' in the steps
                )
            except ValueError as exc:
                warn(line_no, raw, _reason(exc))
                continue
            data.foods.append(food)
        elif section == PLAN_SECTION:
            plan_rows.append((line_no, raw, fields))
        else:
            warn(line_no, raw, "entry outside the Diet, Foods and Plan sections")

    known = {f.id for f in data.foods}
    for line_no, raw, fields in plan_rows:
        try:
            day = date.fromisoformat(fields[0])
        except ValueError:
            warn(line_no, raw, "expected 'YYYY-MM-DD | breakfast | lunch | dinner'")
            continue
        slots = (fields[1:] + [""] * 3)[:3]
        if any(s and s not in known for s in slots):
            warn(line_no, raw, "refers to a food that does not exist; left empty")
        data.plan[day] = DayPlan(
            date=day, **{m: (s if s in known else None) for m, s in zip(MEALS, slots, strict=True)}
        )
    return data, warnings
