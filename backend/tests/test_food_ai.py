"""The frontier model for food: calories from a photo, and a week's plan. Both only when their
switch is on, both only proposals that the person confirms. Today is Friday 30 October 2026."""

import io
import json
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest
from PIL import Image

from app.services.week_planner import breaks_rule, forbidden
from app.storage.food import FoodIn
from tests.conftest import make_client
from tests.test_frontier import KEY, Provider

NOW = datetime(2026, 10, 30, 12, 30, tzinfo=ZoneInfo("Europe/Stockholm"))
PROFILE = """# Profile
## Family
- Alex | me | 1986-03-02
- Sara | wife |
- Mia | daughter | 2017-05-12
## Notes
- we do not eat pork. On sunday we eat biryani
"""


def jpeg() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 120, 40)).save(out, "JPEG")
    return out.getvalue()


def answer(data: dict) -> httpx.Response:
    return httpx.Response(200, json={"content": [{"type": "text", "text": json.dumps(data)}]})


def switch(api, **on):
    body = {
        "provider": "anthropic",
        "model": "claude-haiku-5-5",
        "key": KEY,
        "commands": False,
        "answers": False,
        "receipts": False,
        "food_photos": False,
        "food_plan": False,
    } | on
    assert api.put("/api/settings/frontier", json=body).status_code == 200  # fmt: skip


@pytest.fixture
def provider():
    return Provider()


@pytest.fixture
def api(provider, data_dir):
    (data_dir / "profile.md").write_text(PROFILE, encoding="utf-8")
    with make_client(provider, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


PLATE = {"food": True, "items": [{"name": "Chicken biryani", "portion": "1 plate", "kcal": 620},
                                  {"name": "Raita", "portion": "1 small bowl", "kcal": 80}],
         "kcal": 9999, "protein_g": 35, "carbs_g": 80, "fat_g": 22,
         "note": "The amount of oil is hard to see."}  # fmt: skip


# -- food photos -----------------------------------------------------------------------------


def test_food_photos_are_off_until_switched_on(api, provider):
    switch(api)
    r = api.post("/api/wellness/food-photo?person=Alex", content=jpeg())
    assert r.status_code == 409 and "Food photos are off" in r.json()["detail"]
    assert provider.calls == []  # nothing left the house


def test_a_photo_becomes_an_estimate_that_is_saved_only_on_save(api, provider, data_dir):
    switch(api, food_photos=True)
    provider.reply = answer(PLATE)
    r = api.post("/api/wellness/food-photo?person=alex&caption=my%20lunch", content=jpeg())
    assert r.status_code == 200, r.text
    draft = r.json()
    assert draft["person"] == "Alex" and draft["meal"] == "lunch"
    assert draft["kcal"] == 700  # added up by code from the items, not the model's 9999
    assert [i["name"] for i in draft["items"]] == ["Chicken biryani", "Raita"]
    sent = json.loads(provider.calls[-1].content)["messages"][0]["content"]
    assert sent[0]["type"] == "image" and sent[0]["source"]["media_type"] == "image/jpeg"
    assert "my lunch" in sent[1]["text"] and "Alex" not in json.dumps(sent)  # no names sent
    assert not (data_dir / "health.md").exists()
    half = {"name": "Chicken biryani", "portion": "half a plate", "kcal": 310}
    body = {"person": "Alex", "meal": "lunch", "items": [half]}
    saved = api.post(f"/api/wellness/food-photo/{draft['id']}/save", json=body)
    assert saved.status_code == 201 and saved.json()["value"] == "310"
    text = (data_dir / "health.md").read_text("utf-8")
    assert "| Alex | calories | 310 | lunch: Chicken biryani (photo, estimated)" in text
    again = api.post(f"/api/wellness/food-photo/{draft['id']}/save", json=body)
    assert again.status_code == 404  # saved once


def test_a_photo_without_food_says_so(api, provider):
    switch(api, food_photos=True)
    provider.reply = answer({"food": False, "items": []})
    r = api.post("/api/wellness/food-photo?person=Alex", content=jpeg())
    assert r.status_code == 400 and "don't see any food" in r.json()["detail"]


def test_not_a_photo_is_refused_before_anything_is_sent(api, provider):
    switch(api, food_photos=True)
    r = api.post("/api/wellness/food-photo?person=Alex", content=b"%PDF-1.4 not a photo")
    assert r.status_code == 415 and provider.calls == []


def test_in_telegram_a_food_photo_is_estimated_scaled_and_logged(provider, data_dir):
    from tests.test_telegram import BASE, CHAT, FakeTelegram, connect, deliver, tap

    class Both(FakeTelegram):
        def __call__(self, request):
            if "anthropic.com" in str(request.url):
                return provider(request)
            return super().__call__(request)

    (data_dir / "profile.md").write_text(PROFILE, encoding="utf-8")
    tg = Both()
    tg.file = jpeg()
    with make_client(tg, data_dir=data_dir, clock=lambda: NOW) as api:
        switch(api, food_photos=True)
        provider.reply = answer(PLATE)
        connect(api)

        def photo(caption=None):
            m = {"chat": {"id": CHAT, "type": "private"}, "date": int(time.time()),
                 "photo": [{"file_id": "p1", "file_size": 900}]}  # fmt: skip
            if caption:
                m["caption"] = caption
            deliver(api, {"update_id": 5, "message": m})

        photo("lunch")
        assert "Who is this chat for?" in tg.texts()[-1]  # health is a person's own
        api.put(f"{BASE}/bots/b1/chats/{CHAT}/options", json={
            "notify_briefing": True, "notify_reminders": True, "person": "Alex"})  # fmt: skip
        photo()  # no caption: which is it?
        ask = tg.sent[-1]
        assert ask["text"] == "Is this a receipt or food?"
        food = [b for row in ask["reply_markup"]["inline_keyboard"] for b in row][1]
        assert food["text"] == "🍽 Food (calories)"
        tap(api, food["callback_data"])
        shown = tg.sent[-1]
        assert shown["text"].startswith("🍽 Lunch for Alex, about 700 kcal:")
        assert "• Raita (1 small bowl): 80 kcal" in shown["text"]
        buttons = [b for row in shown["reply_markup"]["inline_keyboard"] for b in row]
        bigger = next(b for b in buttons if b["text"] == "Bigger portion")
        tap(api, bigger["callback_data"])
        buttons = [b for row in tg.sent[-1]["reply_markup"]["inline_keyboard"] for b in row]
        assert buttons[0]["text"] == "✓ Save 875 kcal"
        tap(api, buttons[0]["callback_data"])
        assert tg.texts()[-1] == "✓ Logged 875 kcal (lunch) for Alex. Today: 875 kcal."
        assert "| Alex | calories | 875 |" in (data_dir / "health.md").read_text("utf-8")


def test_in_telegram_a_food_caption_is_never_read_as_a_receipt(provider, data_dir):
    from tests.test_telegram import CHAT, FakeTelegram, connect, deliver

    tg = FakeTelegram()
    tg.file = jpeg()
    with make_client(tg, data_dir=data_dir, clock=lambda: NOW) as api:
        switch(api)  # food photos off
        connect(api)
        m = {"chat": {"id": CHAT, "type": "private"}, "date": int(time.time()),
             "photo": [{"file_id": "p1", "file_size": 900}],
             "caption": "One plate eaten with chicken rice how much calories"}  # fmt: skip
        deliver(api, {"update_id": 5, "message": m})
        assert "calories from food photos are switched off" in tg.texts()[-1]
        assert "🧾" not in tg.texts()[-1] and provider.calls == []


def test_a_meal_said_in_words_is_read_in_code():
    from app.ai.health_words import calories_without_food, meal_said

    said = meal_said("Add breakfast calories for egg fried and two brown slice with one milk tea")
    assert (
        said.meal == "breakfast" and said.food == "egg fried and two brown slice with one milk tea"
    )
    assert meal_said("Breakfast: fried egg, two brown slices, milk tea").food == (
        "fried egg, two brown slices, milk tea")  # fmt: skip
    assert meal_said("I had chicken rice for lunch").meal == "lunch"
    assert meal_said("for dinner I had dal and two roti").food == "dal and two roti"
    assert meal_said("how many calories in a samosa?").food == "a samosa"
    for not_a_meal in ["I ate 650 kcal for lunch", "how many calories today?", "I had a meeting",
                       "what is lunch today?", "add dal tadka to the plan", "dinner was 700 kcal",
                       "add milk to the grocery list", "add lunch dal tadka on friday",
                       "I ate pizza yesterday"]:  # fmt: skip
        assert meal_said(not_a_meal) is None, not_a_meal
    assert calories_without_food("Add calories") and not calories_without_food("add milk")


def test_in_telegram_a_meal_in_words_is_estimated_and_saved_on_save(provider, data_dir):
    from tests.test_telegram import BASE, CHAT, FakeTelegram, connect, deliver, tap

    class Both(FakeTelegram):
        def __call__(self, request):
            if "anthropic.com" in str(request.url):
                return provider(request)
            return super().__call__(request)

    (data_dir / "profile.md").write_text(PROFILE, encoding="utf-8")
    tg = Both()
    with make_client(tg, data_dir=data_dir, clock=lambda: NOW) as api:
        connect(api)
        api.put(f"{BASE}/bots/b1/chats/{CHAT}/options", json={
            "notify_briefing": True, "notify_reminders": True, "person": "Alex"})  # fmt: skip

        def say(text, n=[10]):  # noqa: B006 - a counter for the update ids
            n[0] += 1
            deliver(api, {"update_id": n[0], "message": {"chat": {"id": CHAT, "type": "private"},
                          "date": int(time.time()), "text": text}})  # fmt: skip

        switch(api)  # food photos off: nothing is sent
        say("Breakfast: fried egg, two brown slices, milk tea")
        assert "Switch on “Food photos”" in tg.texts()[-1] and provider.calls == []
        say("Add calories")
        assert tg.texts()[-1].startswith("Tell me what you ate")

        switch(api, food_photos=True)
        provider.reply = answer({"food": True, "items": [
            {"name": "Fried egg", "portion": "1 egg", "kcal": 90},
            {"name": "Brown bread", "portion": "2 slices", "kcal": 160},
            {"name": "Milk tea", "portion": "1 cup", "kcal": 80}], "kcal": 330,
            "note": "Oil for the egg is a guess."})  # fmt: skip
        say("Add breakfast calories for egg fried and two brown slice with one milk tea")
        sent = json.loads(provider.calls[-1].content)
        asked = sent["messages"][0]["content"]
        assert "egg fried and two brown slice with one milk tea" in asked
        assert "Alex" not in json.dumps(sent)  # only the words, no name
        shown = tg.sent[-1]
        assert shown["text"].startswith("🍽 Breakfast for Alex, about 330 kcal:")  # 12:30, said
        assert "• Brown bread (2 slices): 160 kcal" in shown["text"]
        assert not (data_dir / "health.md").exists()  # not before Save
        buttons = [b for row in shown["reply_markup"]["inline_keyboard"] for b in row]
        tap(api, buttons[0]["callback_data"])
        assert tg.texts()[-1] == "✓ Logged 330 kcal (breakfast) for Alex. Today: 330 kcal."
        text = (data_dir / "health.md").read_text("utf-8")
        assert ("| Alex | calories | 330 | breakfast: Fried egg, Brown bread, Milk tea (said, "
                "estimated)") in text  # fmt: skip


def test_in_the_web_app_a_meal_in_words_needs_the_food_photos_switch(api, provider):
    switch(api)
    r = api.post("/api/command", json={"text": "I had chicken rice for lunch"})
    assert "Calorie estimates are off" in json.dumps(r.json()) and provider.calls == []


# -- the week plan ---------------------------------------------------------------------------


def test_the_rules_in_the_profile_notes_are_read():
    words = forbidden(["we do not eat pork. On sunday we eat biryani", "we never eat nuts"])
    assert "pork" in words and "bacon" in words and "nuts" in words
    ham = FoodIn(name="Ham sandwich", meals=["lunch"], ingredients=["Bread, 2 slices"])
    burger = FoodIn(name="Chicken burger", meals=["dinner"], ingredients=["Hamburger buns, 2"])
    assert breaks_rule(ham, words) == "ham" and breaks_rule(burger, words) is None


def test_the_week_plan_is_off_until_switched_on(api, provider):
    switch(api)
    r = api.post("/api/food/plan/frontier", json={"week": "2026-11-02"})
    assert r.status_code == 409 and provider.calls == []


def test_a_week_from_the_model_is_checked_and_used_only_when_accepted(api, provider, data_dir):
    switch(api, food_plan=True)
    foods = api.get("/api/food").json()["foods"]
    dinners = [f["name"] for f in foods if "dinner" in f["meals"]]
    days = [f"2026-11-0{n}" for n in range(2, 9)]
    plan = {
        "days": [{"date": d, "breakfast": None, "lunch": "Dal tadka",
                  "dinner": dinners[i % len(dinners)]} for i, d in enumerate(days)],
        "new_dishes": [
            {"name": "Dal tadka", "meals": ["lunch", "dinner"], "calories": 420,
             "ingredients": ["Yellow lentils, 1 dl", "Onion, 1", "Garlic, 2 cloves"],
             "steps": ["Boil the lentils", "Fry the onion and garlic, stir in"]},
            {"name": "Pork schnitzel", "meals": ["dinner"], "calories": 700,
             "ingredients": ["Pork loin, 150 g"], "steps": ["Fry"]},
        ],
        "note": "More lentils and fish this week.",
    }  # fmt: skip
    plan["days"][0]["dinner"] = "Pork schnitzel"  # broken by the rule: left empty
    plan["days"][1]["breakfast"] = "Unicorn pancakes"  # not a dish of theirs: left empty
    provider.reply = answer(plan)
    before = (data_dir / "food.md").read_text("utf-8")
    r = api.post("/api/food/plan/frontier", json={"week": "2026-11-02"})
    assert r.status_code == 200, r.text
    proposal = r.json()
    assert [f["name"] for f in proposal["new_foods"]] == ["Dal tadka"]
    assert proposal["days"][0]["dinner"] is None and proposal["days"][1]["breakfast"] is None
    assert any("Pork schnitzel (has pork)" in d for d in proposal["dropped"])
    assert any("Unicorn pancakes" in d for d in proposal["dropped"])
    assert (data_dir / "food.md").read_text("utf-8") == before  # nothing changed yet
    sent = json.loads(provider.calls[-1].content)["messages"][0]["content"]
    assert "we do not eat pork" in sent and dinners[0] in sent and "daughter, 9 years" in sent
    assert "Alex" not in sent and "Mia" not in sent  # relations and ages, not names

    week = api.post(f"/api/food/plan/frontier/{proposal['id']}/accept").json()
    names = {f["id"]: f["name"] for f in week["foods"]}
    assert "Dal tadka" in names.values()
    monday = next(d for d in week["week"]["days"] if d["date"] == "2026-11-02")
    assert names[monday["lunch"]] == "Dal tadka" and monday["dinner"] is None
    tuesday = next(d for d in week["week"]["days"] if d["date"] == "2026-11-03")
    assert names[tuesday["dinner"]] == dinners[1 % len(dinners)]
    again = api.post(f"/api/food/plan/frontier/{proposal['id']}/accept")
    assert again.status_code == 422  # one use
