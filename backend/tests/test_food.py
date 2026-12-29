from datetime import date, timedelta

import pytest

from app.ai.context import build_context
from app.services.food import plan_days
from app.storage.food import (
    DayPlan,
    Food,
    FoodIn,
    food_line,
    parse_food,
    plan_line,
    set_diet,
    set_plan,
)
from app.storage.store import DataStore
from tests.conftest import make_client, ollama_up
from tests.test_data_api import NOW

MONDAY = date(2026, 10, 26)  # NOW is Friday 30 October 2026
WEEK = [MONDAY + timedelta(days=n) for n in range(7)]

SAMPLE = """# Food
## Diet
- calories: 2000
## Foods
- f-0001 | Oatmeal | breakfast | 350 | Oats, 1 dl; Milk, 2 dl | Boil the milk; Add the oats
- f-0002 | Pasta | dinner
- f-0003 | Soup | lunch  dinner | 380 | | Heat it | through
- f-0004 | Bad | brunch
- f-0005 | Too much | dinner | 9000
- nonsense
## Plan
- 2026-10-26 | f-0001 | f-0003 | f-0002
- 2026-10-27 | f-0001 | | f-dead
- 2026-13-01 | f-0001
"""


def food(fid: str, name: str, meals: str, kcal: int | None = None) -> Food:
    return Food(id=fid, name=name, meals=meals.split(), calories=kcal)


FOODS = [
    food("f-0b01", "Oatmeal", "breakfast", 350),
    food("f-0b02", "Eggs", "breakfast", 400),
    food("f-0b03", "Yoghurt", "breakfast", 300),
    food("f-0c01", "Wrap", "lunch", 520),
    food("f-0c02", "Daal", "lunch dinner", 550),
    food("f-0c03", "Soup", "lunch dinner", 380),
    food("f-0d01", "Biryani", "dinner", 650),
    food("f-0d02", "Salmon", "dinner", 600),
    food("f-0d03", "Tacos", "dinner", 620),
]


@pytest.fixture
def api(data_dir):
    with make_client(ollama_up, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


@pytest.fixture
def fresh(data_dir):
    (data_dir / "food.md").unlink()  # as on a Pi that has never opened Food
    with make_client(ollama_up, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def names(body: dict) -> dict[str, str]:
    return {f["id"]: f["name"] for f in body["foods"]}


def day_of(body: dict, d: date) -> dict:
    return next(x for x in body["week"]["days"] if x["date"] == d.isoformat())


# --- the file -------------------------------------------------------------------------------


def test_parse_keeps_good_lines_and_warns_about_bad_ones():
    data, warnings = parse_food(SAMPLE)
    assert data.calories == 2000
    assert [f.name for f in data.foods] == ["Oatmeal", "Pasta", "Soup"]
    oats, pasta, soup = data.foods
    assert oats.ingredients == ["Oats, 1 dl", "Milk, 2 dl"] and oats.steps[1] == "Add the oats"
    assert pasta.calories is None and pasta.ingredients == [] and pasta.steps == []
    assert soup.meals == ["lunch", "dinner"] and soup.steps == ["Heat it", "through"]
    assert data.plan[MONDAY] == DayPlan(
        date=MONDAY, breakfast="f-0001", lunch="f-0003", dinner="f-0002"
    )
    assert data.plan[MONDAY + timedelta(days=1)].dinner is None  # unknown food, with a warning
    assert len(warnings) == 5
    reasons = " ".join(w.reason for w in warnings)
    assert "does not exist" in reasons and "less than or equal to 3000" in reasons


def test_lines_round_trip_and_sections_are_kept():
    data, _ = parse_food(SAMPLE)
    for f in data.foods:
        again, warnings = parse_food("## Foods\n" + food_line(f))
        assert again.foods == [f] and warnings == []
    assert plan_line(DayPlan(date=MONDAY, breakfast="f-0001")) == "- 2026-10-26 | f-0001"
    lines = SAMPLE.splitlines()
    lines = set_diet(lines, 1800)
    assert "- calories: 1800" in lines and "- calories: 2000" not in lines
    assert "- calories" not in "\n".join(set_diet(lines, None))
    later = set_plan(lines, [DayPlan(date=WEEK[3], dinner="f-0002")], keep_from=WEEK[1])
    plan = later[later.index("## Plan") + 1 :]
    assert plan == [
        "- 2026-10-27 | f-0001 | | f-dead",
        "- 2026-10-29 | | | f-0002",
        "- 2026-13-01 | f-0001",
    ]


def test_the_sample_file_reads_cleanly(data_dir):
    data, warnings = DataStore(data_dir).food()
    assert warnings == [] and len(data.foods) == 9 and data.calories == 2000


def test_text_with_separators_is_refused():
    with pytest.raises(ValueError):
        FoodIn(name="Fish | chips", meals=["dinner"])
    with pytest.raises(ValueError):
        FoodIn(name="Fish", meals=["dinner"], ingredients=["salt; pepper"])
    with pytest.raises(ValueError):
        FoodIn(name="Fish", meals=[])


# --- the planner ----------------------------------------------------------------------------


def test_plan_uses_the_right_foods_and_varies_them():
    plan = plan_days(FOODS, WEEK, 1600, "2026-10-26")
    by_id = {f.id: f for f in FOODS}
    for day, before in zip(plan[1:], plan, strict=False):
        for meal in ("breakfast", "lunch", "dinner"):
            assert meal in by_id[day.get(meal)].meals
            assert day.get(meal) != before.get(meal)  # never the same meal two days running
        assert len({day.breakfast, day.lunch, day.dinner}) == 3  # not twice in one day
    assert plan == plan_days(FOODS, WEEK, 1600, "2026-10-26")  # the same week, the same plan
    assert plan != plan_days(FOODS, WEEK, 1600, "again")


def test_plan_stays_near_the_calorie_target():
    def totals(target):
        return [
            sum(f.calories for f in FOODS if f.id in (d.breakfast, d.lunch, d.dinner))
            for d in plan_days(FOODS, WEEK, target, "x")
        ]

    assert sum(totals(1250)) < sum(totals(1700))


def test_plan_leaves_a_meal_empty_without_foods_for_it():
    plan = plan_days([food("f-0001", "Pasta", "dinner")], WEEK[:2], None, "x")
    assert [(d.breakfast, d.lunch, d.dinner) for d in plan] == [(None, None, "f-0001")] * 2


# --- the API --------------------------------------------------------------------------------


def test_first_use_copies_the_dinner_ideas(fresh):
    body = fresh.get("/api/food").json()
    assert sorted(names(body).values()) == [
        "Chicken biryani",
        "Lentil soup",
        "Salmon with potatoes",
    ]
    biryani = next(f for f in body["foods"] if f["name"] == "Chicken biryani")
    assert biryani["calories"] == 650 and biryani["steps"]  # from the starter foods
    assert body["week"]["planned"] and all(d["dinner"] for d in body["week"]["days"])
    assert all(d["breakfast"] is None for d in body["week"]["days"])


def test_this_and_next_week_are_planned_when_opened(api):
    body = api.get("/api/food").json()
    assert body["week"]["start"] == "2026-10-26" and body["week"]["planned"]
    friday = day_of(body, NOW.date())
    assert friday["breakfast"] and friday["lunch"] and friday["dinner"]
    assert friday["complete"] and friday["calories"] > 1000
    assert api.get("/api/food").json() == body  # nothing changes on a second look
    assert api.get("/api/food", params={"week": "2026-11-04"}).json()["week"]["planned"]
    later = api.get("/api/food", params={"week": "2026-11-20"}).json()["week"]
    assert not later["planned"] and later["start"] == "2026-11-16"


def test_plan_again_keeps_the_days_that_have_passed(api):
    before = api.get("/api/food").json()
    after = api.post("/api/food/plan", json={"week": "2026-10-28"}).json()
    for n in range(4):  # Monday to Thursday have passed
        assert day_of(after, WEEK[n]) == day_of(before, WEEK[n])
    assert [day_of(after, d) for d in WEEK[4:]] != [day_of(before, d) for d in WEEK[4:]]


def test_something_else_and_choosing_change_one_meal(api):
    body = api.get("/api/food").json()
    today = day_of(body, NOW.date())
    url = "/api/food/plan/2026-10-30"
    swapped = api.put(f"{url}/dinner", json={"swap": True}).json()
    assert swapped["dinner"] != today["dinner"]
    assert (swapped["breakfast"], swapped["lunch"]) == (today["breakfast"], today["lunch"])
    tacos = next(i for i, n in names(body).items() if n == "Friday tacos")
    assert api.put(f"{url}/dinner", json={"food": tacos}).json()["dinner"] == tacos
    assert api.put(f"{url}/lunch", json={"food": None}).json()["lunch"] is None
    assert api.put(f"{url}/lunch", json={"food": "f-ffff"}).status_code == 422
    assert api.put(f"{url}/brunch", json={"swap": True}).status_code == 422


def test_foods_can_be_added_changed_and_removed(api):
    body = api.get("/api/food").json()
    new = {
        "name": "Pizza",
        "meals": ["dinner"],
        "calories": 800,
        "ingredients": ["Dough", "Cheese"],
        "steps": ["Bake it"],
    }
    pizza = api.post("/api/foods", json=new).json()
    assert pizza["id"].startswith("f-") and pizza["ingredients"] == ["Dough", "Cheese"]
    assert api.post("/api/foods", json=new | {"name": "pizza"}).status_code == 409

    biryani = next(i for i, n in names(body).items() if n == "Chicken biryani")
    days_with = [d["date"] for d in body["week"]["days"] if d["dinner"] == biryani]
    assert days_with
    assert api.delete(f"/api/foods/{biryani}").status_code == 204
    after = api.get("/api/food").json()
    assert biryani not in names(after)
    assert all(day_of(after, date.fromisoformat(d))["dinner"] is None for d in days_with)
    assert api.delete(f"/api/foods/{biryani}").status_code == 404

    daal = next(i for i, n in names(after).items() if n == "Daal and rice")
    lunch_days = [d["date"] for d in after["week"]["days"] if d["lunch"] == daal]
    edit = {"name": "Daal and rice", "meals": ["dinner"], "calories": 550}
    assert api.put(f"/api/foods/{daal}", json=edit).json()["meals"] == ["dinner"]
    again = api.get("/api/food").json()
    assert all(day_of(again, date.fromisoformat(d))["lunch"] is None for d in lunch_days)


def test_diet_setup_and_library(fresh):
    assert fresh.put("/api/food/diet", json={"calories": 1800}).json() == {"calories": 1800}
    assert fresh.put("/api/food/diet", json={"calories": 300}).status_code == 422
    library = fresh.get("/api/food/library").json()
    assert len(library) >= 20 and all(f["calories"] and f["steps"] for f in library)
    chosen = [
        {"name": "oatmeal with berries"},
        {"name": "Kebab", "meals": ["dinner"]},
        {"name": "Lentil soup"},
    ]
    body = fresh.post("/api/food/setup", json={"foods": chosen}).json()
    assert body["calories"] == 1800
    assert {"Oatmeal with berries", "Kebab", "Lentil soup"} <= set(names(body).values())
    assert list(names(body).values()).count("Lentil soup") == 1  # already there: not twice
    assert fresh.post("/api/food/setup", json={"foods": [{"name": "Mystery"}]}).status_code == 422


# --- chat and Qwen --------------------------------------------------------------------------


def test_chat_food_sentence_makes_a_card_and_saves_on_confirm(api):
    api.get("/api/food")
    body = api.post("/api/command", json={"text": "pasta for dinner on Monday"}).json()
    card = body["items"][0]
    assert card["type"] == "card" and card["tool"] == "plan_meal"
    assert card["meal"] == {"date": "2026-11-02", "meal": "dinner", "food": "Pasta"}
    assert "not in your foods yet" in card["warnings"][0]
    assert body["trace"]["decisions"][0]["reason"] == "food_words"
    assert "Pasta" not in names(api.get("/api/food").json()).values()  # not until confirmed

    saved = api.post(
        "/api/command/confirm",
        json={"command_id": body["id"], "tool": "plan_meal", "meal": card["meal"]},
    ).json()
    assert saved["type"] == "saved" and saved["message"] == "Monday 2 Nov, dinner: Pasta."
    week = api.get("/api/food", params={"week": "2026-11-02"}).json()
    assert names(week)[day_of(week, date(2026, 11, 2))["dinner"]] == "Pasta"


def test_chat_something_else_and_change(api):
    api.get("/api/food")
    card = api.post("/api/command", json={"text": "something else for dinner"}).json()["items"][0]
    assert card["meal"]["date"] == "2026-10-30" and card["meal"]["food"]
    card = api.post("/api/command", json={"text": "Change Friday's dinner to tacos"}).json()
    assert card["items"][0]["meal"]["food"] == "Tacos"
    moved = api.post("/api/command", json={"text": "change the car service to 11:00"}).json()
    card = moved["items"][0]  # an event, not a meal: a change card for the event itself
    assert card["tool"] == "edit_item" and card["event"]["start"] == "11:00:00"


def test_qwen_facts_include_todays_meals(api, data_dir):
    api.get("/api/food")
    facts = build_context(DataStore(data_dir), NOW, "SEK")
    assert "FOOD PLAN:" in facts and "Daily calorie target: 2000 kcal" in facts
    today = next(line for line in facts.splitlines() if "(today)" in line and "breakfast" in line)
    assert "kcal" in today and "lunch" in today and "dinner" in today


@pytest.mark.parametrize(
    ("text", "meal", "day", "food"),
    [
        ("for today lunch add fish and fries", "lunch", "2026-10-30", "Fish and fries"),
        ("Today's lunch: fish and fries", "lunch", "2026-10-30", "Fish and fries"),
        ("add fish and fries to today's lunch", "lunch", "2026-10-30", "Fish and fries"),
        ("lunch tomorrow is pasta", "lunch", "2026-10-31", "Pasta"),
        (
            "replace Monday's dinner with chicken with rice",
            "dinner",
            "2026-11-02",
            "Chicken with rice",
        ),
        ("something else for today's lunch", "lunch", "2026-10-30", None),
        (
            "Dinner tomorrow black beans with rice or roti",
            "dinner",
            "2026-10-31",
            "Black beans with rice or roti",
        ),  # fmt: skip
        ("today dinner chicken karahi", "dinner", "2026-10-30", "Chicken karahi"),
    ],
)
def test_more_ways_to_say_it(text, meal, day, food):
    from app.ai.food_words import parse

    got = parse(text, NOW.replace(hour=11))
    assert (got.meal, got.day.isoformat(), got.food) == (meal, day, food)


@pytest.mark.parametrize(
    "text",
    ["add milk to the shopping list for dinner", "lunch tomorrow, actually not", "dinner is at 7",
     "dinner tomorrow with Sara", "dinner Friday at the Thai place", "lunch tomorrow at 12"],
)  # fmt: skip
def test_not_food(text):
    from app.ai.food_words import parse

    assert parse(text, NOW) is None


def test_something_else_uses_a_common_food_when_mine_run_out(fresh):
    body = fresh.get("/api/food").json()  # only the three dinner ideas: no lunch foods
    url = "/api/food/plan/2026-10-30/lunch"
    first = fresh.put(url, json={"swap": True}).json()["lunch"]
    second = fresh.put(url, json={"swap": True}).json()["lunch"]
    after = fresh.get("/api/food").json()
    added = {f["id"]: f for f in after["foods"]}
    assert first and second and first != second
    assert len(after["foods"]) == len(body["foods"]) + 2
    assert "lunch" in added[first]["meals"] and added[first]["steps"]  # with its recipe


def test_a_typed_food_goes_into_the_meal(api):
    api.get("/api/food")
    day = api.put("/api/food/plan/2026-10-30/lunch", json={"name": " fish  and fries "}).json()
    foods = {f["id"]: f for f in api.get("/api/food").json()["foods"]}
    assert foods[day["lunch"]]["name"] == "fish and fries"
    assert foods[day["lunch"]]["meals"] == ["lunch"]
    again = api.put("/api/food/plan/2026-10-31/lunch", json={"name": "Fish and fries"}).json()
    assert again["lunch"] == day["lunch"]  # the same food, not a second one
    assert api.put("/api/food/plan/2026-10-30/lunch", json={"name": "a|b"}).status_code == 422


def test_wish_reads_a_sentence_without_saving(api):
    api.get("/api/food")
    wish = api.post("/api/food/wish", json={"text": "for today lunch add fish and fries"}).json()
    assert wish == {"date": "2026-10-30", "meal": "lunch", "food": "Fish and fries", "new": True}
    assert "Fish and fries" not in names(api.get("/api/food").json()).values()
    other = api.post("/api/food/wish", json={"text": "something else for dinner"}).json()
    assert other["food"] and other["new"] is False
    assert api.post("/api/food/wish", json={"text": "how much did I spend?"}).json() is None


def test_new_foods_fill_the_empty_meals_from_today_on(fresh):
    before = fresh.get("/api/food").json()
    assert all(d["breakfast"] is None for d in before["week"]["days"])
    body = fresh.post("/api/food/setup", json={"foods": [{"name": "Oatmeal with berries"}]}).json()
    days = {d["date"]: d for d in body["week"]["days"]}
    assert days["2026-10-29"]["breakfast"] is None  # Thursday has passed
    assert all(days[d]["breakfast"] for d in ("2026-10-30", "2026-10-31", "2026-11-01"))
    assert [d["dinner"] for d in body["week"]["days"]] == [
        d["dinner"] for d in before["week"]["days"]
    ]
    new = {"name": "Toast", "meals": ["breakfast"], "calories": 250}
    fresh.post("/api/foods", json=new)
    nxt = fresh.get("/api/food", params={"week": "2026-11-02"}).json()
    assert all(d["breakfast"] for d in nxt["week"]["days"])


@pytest.mark.parametrize(
    "text",
    [
        "make today dinner fish and potato",
        "I want fish and potato for today dinner",
        "can we change today dinner to fish and potato",
        "change today's dinner, fish and potato",
    ],
)
def test_more_ways_to_change_a_dinner(text):
    from app.ai.food_words import parse

    got = parse(text, NOW.replace(hour=11))
    assert (got.meal, got.day.isoformat()) == ("dinner", "2026-10-30")
    assert got.food.startswith("Fish")


def test_changing_a_dinner_without_a_dish_asks_which_not_note_or_read(api):
    api.get("/api/food")
    for text in ["modify today dinner", "can you modify today's dinner", "edit dinner"]:
        body = api.post("/api/command", json={"text": text}).json()
        item = body["items"][0]
        assert item["type"] == "refusal", text
        assert "What should" in item["message"] and "dinner be?" in item["message"]
