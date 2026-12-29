"""The health setup in Telegram: Elsa asks one question at a time, reads each answer in code,
and saves only on the last button. Run again, it shows what is saved, so it is also how things
are changed. Today is Friday 30 October 2026."""

from decimal import Decimal

import pytest

from app.ai.health_words import setup as setup_words
from app.services.health import suggest_calories
from app.storage.health import parse_health, with_fact
from tests.conftest import make_client
from tests.test_health import NOW, PROFILE
from tests.test_telegram import BASE, FakeTelegram, connect, tap
from tests.test_telegram import say as tg_say


@pytest.fixture
def tg():
    return FakeTelegram()


@pytest.fixture
def api(tg, data_dir):
    (data_dir / "profile.md").write_text(PROFILE, encoding="utf-8")
    with make_client(tg, data_dir=data_dir, clock=lambda: NOW) as c:
        for chat, person in ((1, "Alex"), (2, "Sara")):
            connect(c, chat=chat, name=person)
            c.put(f"{BASE}/bots/b1/chats/{chat}/options", json={
                "notify_briefing": True, "notify_reminders": True, "person": person})  # fmt: skip
        yield c


def buttons(tg) -> list[tuple[str, str]]:
    markup = tg.sent[-1].get("reply_markup") or {"inline_keyboard": []}
    return [(b["text"], b["callback_data"]) for row in markup["inline_keyboard"] for b in row]


def press(api, tg, label, chat=1):
    data = next(d for t, d in buttons(tg) if t == label)
    tap(api, data, chat=chat)


def health_md(data_dir) -> str:
    return (data_dir / "health.md").read_text("utf-8")


def test_the_phrases_that_start_it():
    assert setup_words("health setup") == "" and setup_words("Update my health data") == ""
    assert setup_words("ask me the health questions") == "" and setup_words("health data") == ""
    assert setup_words("health setup weight goal") == "weight goal"
    assert setup_words("/healthsetup") == ""
    assert setup_words("how is my health?") is None and setup_words("my weight is 82") is None


def test_the_calorie_suggestion_is_a_rule_in_code():
    # 42-year-old man, 175 cm, 82.5 kg, lightly active, wants to reach 75 kg: 500 less
    assert suggest_calories("male", 42, Decimal(175), Decimal("82.5"), "light", Decimal(75)) == 1850
    assert suggest_calories("female", 40, Decimal(165), Decimal(60), "sitting") == 1500
    assert suggest_calories("female", 10, Decimal(140), Decimal(30), "active") is None  # a child
    assert suggest_calories("", 40, Decimal(165), Decimal(60), "light") is None


def test_the_about_lines_are_kept_with_everything_else():
    lines = ["# Health", "## Goals", "- Alex | calories | 1800", "## Log", "junk line"]
    lines = with_fact(lines, "Alex", "height", "175")
    lines = with_fact(lines, "Alex", "note", "lactose | intolerant")
    lines = with_fact(lines, "Alex", "height", "176")
    data, warnings = parse_health("\n".join(lines))
    assert data.facts("alex") == {"height": "176", "note": "lactose / intolerant"}
    assert "junk line" in lines and data.goals[0].value == 1800
    assert with_fact(lines, "Alex", "note", None).count("- Alex | note | lactose / intolerant") == 0


def test_a_whole_setup_in_telegram_is_saved_only_on_save(api, tg, data_dir):
    tg_say(api, "health setup", chat=1)
    assert "Let's set up Alex's health. 13 short questions" in tg.texts()[-1]
    assert "(1/13) How tall are you, in cm?" in tg.texts()[-1]  # no birth year: the profile has it
    tg_say(api, "175", chat=1)
    assert tg.texts()[-1].startswith("(2/13) For the calorie suggestion: female or male?")
    press(api, tg, "Male")
    tg_say(api, "82,5 kg", chat=1)
    assert tg.texts()[-1].startswith("(4/13) Is there a weight you want to reach?")
    tg_say(api, "75 by June", chat=1)
    press(api, tg, "Lightly active")
    assert "I suggest about 1 850 kcal" in tg.texts()[-1] and "500 less" in tg.texts()[-1]
    press(api, tg, "Use 1 850")
    press(api, tg, "Not needed")  # blood sugar
    tg_say(api, "8k", chat=1)  # steps
    press(api, tg, "30 min")
    press(api, tg, "8")  # glasses of water
    tg_say(api, "lactose intolerant", chat=1)
    assert "Shall I remind you through the day? Breakfast 07:30, snack 15:30" in tg.texts()[-1]
    press(api, tg, "Change times")
    tg_say(api, "breakfast 8, lunch 13:15, no snack, water every 3 hours", chat=1)
    assert "Do you follow the weekly food plan?" in tg.texts()[-1]
    press(api, tg, "Yes")
    summary = tg.texts()[-1]
    assert summary.startswith("Here is what I'll save for Alex:")
    for line in ("• Height: 175 cm", "• Sex: male", "• Weight: 82.5 kg (a new reading, today)",
                 "• Weight goal: 75 kg by 30 Jun 2027", "• How active: lightly active",
                 "• Calorie goal: at most 1 850 kcal a day", "• Blood sugar range: none (removed)",
                 "• Step goal: at least 8 000 steps a day",
                 "• Exercise goal: at least 30 min of activity a day",
                 "• Note: lactose intolerant",
                 "• Water goal: at least 8 glasses of water a day",
                 "• Reminders: Breakfast 08:00, lunch 13:15, dinner 18:30, a walk at 17:30, the "
                 "day's report card at 21:30, water every 3 hours (09–21) and a short break "
                 "(eyes, breathing, a few steps) every hour (09–21)",
                 "• Follows the food plan: yes"):  # fmt: skip
        assert line in summary
    assert not (data_dir / "health.md").exists()  # nothing yet
    press(api, tg, "✓ Save")
    assert tg.texts()[-1].startswith("✓ Saved for Alex. 175 cm · BMI 26.9 · lightly active.")
    text = health_md(data_dir)
    for line in ("- Alex | height | 175", "- Alex | sex | male", "- Alex | level | light",
                 "- Alex | calories | 1850", "- Alex | weight | 75 | 2027-06-30",
                 "- Alex | steps | 8000", "- Alex | activity | 30",
                 "- Alex | note | lactose intolerant", "- Alex | water | 8",
                 "- Alex | remind | breakfast 08:00, lunch 13:15, dinner 18:30, walk 17:30, "
                 "report 21:30, water every 3h, breaks every 1h",
                 "- Alex | plan | yes"):  # fmt: skip
        assert line in text
    assert "| Alex | weight | 82.5 | health setup" in text and "| sugar |" not in text
    alex = next(p for p in api.get("/api/wellness").json()["people"] if p["name"] == "Alex")
    assert alex["about"]["text"] == "175 cm · BMI 26.9 · lightly active"
    assert alex["about"]["note"] == "lactose intolerant" and alex["about"]["born"] == 1986

    # again: what is saved is shown, and keeping everything changes nothing
    tg_say(api, "update my health data", chat=1)
    assert "Now: 175 cm." in tg.texts()[-1] and ("Keep 175 cm", "hs:height:keep") in buttons(tg)
    for _ in range(13):
        tg_say(api, "keep", chat=1)
    assert tg.texts()[-1] == "Nothing changed, so there is nothing to save."
    assert health_md(data_dir) == text


def test_one_thing_can_be_changed_on_its_own(api, tg, data_dir):
    tg_say(api, "health setup steps", chat=1)
    assert tg.texts()[-1].startswith("How many steps a day")  # one question, no numbering
    tg_say(api, "10000", chat=1)
    assert tg.texts()[-1] == ("Here is what I'll save for Alex:\n"
                              "• Step goal: at least 10 000 steps a day")  # fmt: skip
    tg_say(api, "save", chat=1)
    assert "- Alex | steps | 10000" in health_md(data_dir)


def test_wrong_answers_are_asked_again_and_stop_saves_nothing(api, tg, data_dir):
    tg_say(api, "health setup", chat=2)
    assert "14 short questions" in tg.texts()[-1]  # Sara's birthday is not in the profile
    tg_say(api, "quite tall", chat=2)
    assert tg.texts()[-1].startswith("I need the height in cm, like 172.\n\n(1/14) How tall")
    tg_say(api, "1.65", chat=2)  # metres are understood
    assert tg.texts()[-1].startswith("(2/14) What year were you born?")
    tap(api, "hs:height:keep", chat=2)  # an old button: the current question again
    assert tg.texts()[-1].startswith("(2/14) What year were you born?")
    press(api, tg, "Stop", chat=2)
    assert tg.texts()[-1].startswith("Stopped. Nothing was saved.")
    assert not (data_dir / "health.md").exists()
    tg_say(api, "how is my weight going?", chat=2)  # back to normal questions
    assert tg.texts()[-1] == "No weight logged for Sara yet."


def test_a_chat_without_a_person_is_asked_to_choose_one(api, tg):
    connect(api, chat=3, name="Guest")
    tg_say(api, "health setup", chat=3)
    assert tg.texts()[-1].startswith("Who is this chat for?")


def test_the_web_app_points_to_telegram(api):
    r = api.post("/api/command", json={"text": "health setup"}).json()
    assert "short chat in Telegram" in r["items"][0]["message"]
