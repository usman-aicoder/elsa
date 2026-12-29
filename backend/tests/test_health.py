"""Health and goals for the family: sentences, cards, counting, the page's API, the briefing
line, and Telegram showing each chat only its own person. Today is Friday 30 October 2026."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.ai import health_words
from tests.conftest import make_client
from tests.fake_http import FakeWorld

NOW = datetime(2026, 10, 30, 14, 5, tzinfo=ZoneInfo("Europe/Stockholm"))
PROFILE = """# Profile
## Family
- Alex | me | 1986-03-02
- Sara | wife |
- Mia | daughter | 2017-05-12
"""


@pytest.fixture
def world():
    return FakeWorld()


@pytest.fixture
def api(world, data_dir):
    (data_dir / "profile.md").write_text(PROFILE, encoding="utf-8")
    with make_client(world, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def say(api, text):
    return api.post("/api/command", json={"text": text}).json()


def yes(api, resp):
    card = resp["items"][0]
    assert card["type"] == "card", card
    body = {"command_id": resp["id"], "tool": card["tool"], "read_args": card["read_args"]}
    return api.post("/api/command/confirm", json=body).json()


@pytest.mark.parametrize(
    ("text", "op", "kind", "value", "note", "who"),
    [
        ("my weight is 82.5 kg", "log", "weight", "82.5", "", ""),
        ("Mia weighs 26 kg", "log", "weight", "26", "", "Mia"),
        ("sugar 6.2 fasting", "log", "sugar", "6.2", "fasting", ""),
        ("my blood sugar was 7,8 after lunch", "log", "sugar", "7.8", "after lunch", ""),
        ("I walked 8k steps", "log", "steps", "8000", "", ""),
        ("I ran for 1 hour", "log", "activity", "60", "ran", ""),
        ("30 min walk", "log", "activity", "30", "walk", ""),
        ("I ate 650 kcal for lunch", "log", "calories", "650", "lunch", ""),
        ("I had chicken biryani, 650 kcal", "log", "calories", "650", "chicken biryani", ""),
        ("set my calorie goal to 1800", "goal", "calories", "1800", "", ""),
        ("step goal 8000 for Sara", "goal", "steps", "8000", "", "Sara"),
        ("I want to weigh 78 kg by end of March", "goal", "weight", "78", "", ""),
    ],
)  # fmt: skip
def test_health_sentences_are_read_in_code(text, op, kind, value, note, who):
    got = health_words.parse(text)
    assert got is not None
    assert (got.op, got.kind, got.value, got.note, got.who) == (op, kind, Decimal(value), note, who)


@pytest.mark.parametrize(
    ("text", "kind", "period", "who"),
    [
        ("how many calories today?", "calories", "today", ""),
        ("how is my weight going?", "weight", "today", ""),
        ("what was my sugar this week?", "sugar", "this week", ""),
        ("how many steps did Mia do yesterday?", "steps", "yesterday", "Mia"),
        ("how am I doing this week?", None, "this week", ""),
    ],
)
def test_health_questions_are_read_in_code(text, kind, period, who):
    got = health_words.parse(text)
    assert got is not None and (got.op, got.kind, got.period, got.who) == ("ask", kind, period, who)


@pytest.mark.parametrize(
    "text",
    ["remind me to check my sugar at 9", "check blood sugar", "what is the weather",
     "how much did we spend on groceries this month", "add a note: buy a scale"],
)  # fmt: skip
def test_other_sentences_are_not_health(text):
    assert health_words.parse(text) is None


def test_logging_is_a_card_and_yes_writes_health_md(api, data_dir):
    resp = say(api, "my weight is 82.5 kg")
    card = resp["items"][0]
    assert card["tool"] == "log_health"
    assert card["question"] == "Log weight 82.5 kg for Alex, today 14:05?"
    assert not (data_dir / "health.md").exists()  # nothing before Yes
    saved = yes(api, resp)
    assert saved["message"] == "Logged weight 82.5 kg for Alex."
    text = (data_dir / "health.md").read_text("utf-8")
    assert text.startswith("# Health\n## Goals\n## Log\n- h-")
    assert "| 2026-10-30 14:05 | Alex | weight | 82.5" in text


def test_goals_progress_and_answers(api, data_dir):
    for sentence in ("set my calorie goal to 1800", "I ate 650 kcal for lunch",
                     "dinner was 700 calories", "step goal 8000", "I walked 5000 steps",
                     "sugar target 4 to 7", "sugar 6.2 fasting", "sugar 8.1 after dinner",
                     "weight goal 78 kg by March"):  # fmt: skip
        assert yes(api, say(api, sentence))["type"] == "saved", sentence
    answer = say(api, "how many calories today?")["items"][0]
    assert answer["tool"] == "health_stats"
    assert answer["message"] == "1 350 kcal today (goal 1 800): 450 left."
    steps = say(api, "how many steps today?")["items"][0]["message"]
    assert steps == "5 000 steps today (goal 8 000): 3 000 to go."
    sugar = say(api, "what was my sugar this week?")["items"][0]["message"]
    assert "8.1 mmol/L" in sugar and "1 of 2 in 4–7" in sugar
    page = api.get("/api/wellness").json()
    alex = next(p for p in page["people"] if p["name"] == "Alex")
    assert {g["kind"]: g["text"] for g in alex["goals"]} == {
        "calories": "at most 1 800 kcal a day",
        "weight": "78 kg by 31 Mar 2027",
        "sugar": "4–7 mmol/L",
        "steps": "at least 8 000 steps a day",
    }
    assert [t["text"] for t in alex["today"]] == ["1 350 of 1 800 kcal", "5 000 of 8 000 steps",
                                                   "0 min", "0 glasses"]  # fmt: skip
    assert alex["sugar_week"] == "1 of 2 readings in range this week"
    assert [p["name"] for p in page["people"]] == ["Alex", "Sara", "Mia"]


def test_someone_not_in_the_family_is_refused(api):
    item = say(api, "Bob weighs 80 kg")["items"][0]
    assert item["type"] == "refusal" and "not in the family" in item["message"]


def test_the_page_api_adds_and_removes_readings_and_goals(api, data_dir):
    r = api.post("/api/wellness/readings", json={"person": "mia", "kind": "weight",
                                                  "value": 26.4})  # fmt: skip
    assert r.status_code == 201 and r.json()["person"] == "Mia"
    bad = api.post("/api/wellness/readings", json={"person": "Mia", "kind": "sugar",
                                                    "value": 95})  # fmt: skip
    assert bad.status_code == 400 and "does not look like" in bad.json()["detail"]
    page = api.put("/api/wellness/goals", json={"person": "Sara", "kind": "activity",
                                                 "value": 30}).json()  # fmt: skip
    sara = next(p for p in page["people"] if p["name"] == "Sara")
    assert sara["goals"][0]["text"] == "at least 30 min of activity a day"
    api.put("/api/wellness/goals", json={"person": "Sara", "kind": "activity", "value": None})
    assert "Sara | activity" not in (data_dir / "health.md").read_text("utf-8")
    assert api.delete(f"/api/wellness/readings/{r.json()['id']}").status_code == 204
    assert "Mia | weight" not in (data_dir / "health.md").read_text("utf-8")


def test_a_hand_written_line_that_cannot_be_read_is_kept(api, data_dir):
    (data_dir / "health.md").write_text("# Health\n## Goals\n- my own scribble\n## Log\n",
                                        encoding="utf-8")  # fmt: skip
    yes(api, say(api, "set my calorie goal to 2000"))
    text = (data_dir / "health.md").read_text("utf-8")
    assert "- my own scribble" in text and "- Alex | calories | 2000" in text


def test_the_briefing_has_a_line_per_person_about_yesterday(api, world):
    service = api.app.state.health
    yesterday = datetime(2026, 10, 29, 12, 0)
    service.set_goal("Alex", "calories", Decimal(1800))
    service.add("Alex", "calories", Decimal(1750), "lunch", yesterday)
    service.add("Alex", "weight", Decimal("82.0"), at=datetime(2026, 10, 22, 8, 0))
    service.add("Alex", "weight", Decimal("81.4"), at=datetime(2026, 10, 30, 8, 0))
    world.ollama = "down"
    b = api.post("/api/briefing/refresh").json()
    assert b["health"] == ["Alex: Yesterday 1 750 of 1 800 kcal; weight 81.4 kg (-0.6 this week)."]


def test_in_telegram_each_chat_sees_only_its_own_person(world, data_dir):
    from tests.test_telegram import BASE, FakeTelegram, connect, tap
    from tests.test_telegram import say as tg_say

    (data_dir / "profile.md").write_text(PROFILE, encoding="utf-8")
    tg = FakeTelegram()
    with make_client(tg, data_dir=data_dir, clock=lambda: NOW) as api:
        connect(api, chat=1, name="Alex")
        connect(api, chat=2, name="Sara")
        tg_say(api, "my weight is 82 kg", chat=1)
        assert "Who is this chat for?" in tg.texts()[-1]  # not chosen yet: nothing is logged
        for chat, person in ((1, "Alex"), (2, "Sara")):
            r = api.put(f"{BASE}/bots/b1/chats/{chat}/options", json={
                "notify_briefing": True, "notify_reminders": True, "person": person})  # fmt: skip
            assert r.status_code == 200
        tg_say(api, "my weight is 82 kg", chat=1)
        assert tg.sent[-1]["text"].startswith("Log weight 82 kg for Alex")
        tap(api, tg.sent[-1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"], chat=1)
        assert tg.texts()[-1] == "✓ Logged weight 82 kg for Alex."
        tg_say(api, "how is Alex's weight going?", chat=2)
        assert tg.texts()[-1] == "In this chat I only show and log Sara's health."
        tg_say(api, "how is my weight going?", chat=2)
        assert tg.texts()[-1] == "No weight logged for Sara yet."

        from app.services.briefing import Briefing
        from app.services.telegram_text import briefing_text

        b = Briefing(date=NOW.date(), generated_at=NOW, summary="Hi.", summary_by="code",
                     weather=None, news=[], dinner=None, week="",
                     health=["Alex: weight 82 kg.", "Sara: Yesterday 30 min active."])  # fmt: skip
        assert "🩺 weight 82 kg." in briefing_text(b, "Alex")
        assert "Sara" not in briefing_text(b, "Alex") and "🩺" not in briefing_text(b, "")


def test_the_report_card_numbers_by_day_meal_and_streak(data_dir):
    now = datetime(2026, 10, 30, 20, 0, tzinfo=ZoneInfo("Europe/Stockholm"))
    (data_dir / "profile.md").write_text(PROFILE, encoding="utf-8")
    with make_client(FakeWorld(), data_dir=data_dir, clock=lambda: now) as api:
        h = api.app.state.health
        for days_ago in (0, 1, 2):
            h.add("Alex", "water", Decimal(2), at=datetime(2026, 10, 30 - days_ago, 10))
        h.add("Alex", "calories", Decimal(400), "breakfast: eggs", at=datetime(2026, 10, 30, 8))
        h.add("Alex", "calories", Decimal(600), "lunch: rice", at=datetime(2026, 10, 29, 13))
        h.add("Alex", "calories", Decimal(500), "lunch: dal", at=datetime(2026, 10, 30, 13))
        h.add("Alex", "calories", Decimal(300), "", at=datetime(2026, 10, 30, 16))
        h.add("Alex", "water", Decimal(1), at=datetime(2026, 10, 20, 10))  # a gap before
        alex = next(p for p in api.get("/api/wellness").json()["people"] if p["name"] == "Alex")
        assert len(alex["days"]) == 14 and alex["days"][-1]["day"] == "2026-10-30"
        assert alex["days"][-1]["calories"] == "1200" and alex["days"][-1]["water"] == "2"
        assert alex["meals_week"] == [
            {"meal": "breakfast", "kcal": "400", "days": 1},
            {"meal": "lunch", "kcal": "1100", "days": 2},
            {"meal": "other", "kcal": "300", "days": 1},
        ]
        assert alex["meals_today"] == ["breakfast", "lunch"]
        assert alex["streak"] == 3
