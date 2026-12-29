"""The health coach: daily reminders in Telegram that skip what is already done, learn the usual
meal times and name the planned dish; and the morning check-in, where Qwen's words are checked
against the facts. The clock is set per test (Friday 30 October 2026)."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.services.health_coach import (
    TIP,
    _numbers,
    default_schedule,
    parse_schedule,
    read_times,
    render_schedule,
)
from app.storage.food import DayPlan, FoodIn
from tests.conftest import make_client
from tests.test_health import PROFILE
from tests.test_telegram import BASE, FakeTelegram, connect, tap

TZ = ZoneInfo("Europe/Stockholm")
DAY = datetime(2026, 10, 30, 0, 0, tzinfo=TZ)
HEALTH = """# Health
## Goals
- Alex | calories | 1800
- Alex | activity | 30
- Alex | water | 8
## Log
## About
- Alex | remind | {times}
- Alex | plan | yes
""".format(
    times="breakfast 07:30, snack 15:30, lunch 12:30, dinner 18:30, walk 17:30, water every 2h"
)


def at(hh: int, mm: int = 0, days: int = 0) -> datetime:
    return DAY + timedelta(days=days, hours=hh, minutes=mm)


@pytest.fixture
def world():
    return FakeTelegram()


@pytest.fixture
def clock():
    return {"now": at(8)}


@pytest.fixture
def api(world, clock, data_dir):
    (data_dir / "profile.md").write_text(PROFILE, encoding="utf-8")
    (data_dir / "health.md").write_text(HEALTH, encoding="utf-8")
    with make_client(world, data_dir=data_dir, clock=lambda: clock["now"]) as c:
        food = c.app.state.food
        dal = food.add_food(FoodIn(name="Dal tadka", meals=["lunch"], calories=420,
                                   ingredients=["Lentils, 1 dl"]))  # fmt: skip
        food.save_days([DayPlan(date=DAY.date(), lunch=dal.id)])
        yield c


def coach(api):
    return api.app.state.health_coach


def kinds(nudges) -> list[str]:
    return [n.key.split(":")[0] for n in nudges]


def test_times_are_written_and_read_in_code():
    s = read_times("breakfast 8, lunch 13:15, no snack, walk 6 pm, water every 3 hours",
                   default_schedule())  # fmt: skip
    assert render_schedule(s) == ("breakfast 08:00, lunch 13:15, dinner 18:30, walk 18:00, "
                                  "report 21:30, water every 3h, breaks every 1h")  # fmt: skip
    assert parse_schedule(render_schedule(s)) == s
    s = read_times("no report, water every hour, breaks every 2 hours", s)
    assert render_schedule(s).endswith("walk 18:00, water every 1h, breaks every 2h")
    assert read_times("no breaks", s).breaks is None
    assert read_times("hello there", default_schedule()) is None
    assert parse_schedule("off").off and parse_schedule("") is None
    assert _numbers("1 650 of 1,800 kcal and 7.5 kg") == {"1650", "1800", "7.5"}


def test_a_meal_reminder_names_the_planned_dish_and_one_tap_logs_it(api, clock):
    c = coach(api)
    assert kinds(c.due("Alex", at(12, 29))) == []  # not yet
    lunch = next(n for n in c.due("Alex", at(12, 31)) if n.key.startswith("lunch"))
    assert lunch.text == ("🍽 Lunch time. Today's plan: Dal tadka (about 420 kcal). 1 800 kcal "
                          "left for today.")  # fmt: skip
    assert lunch.buttons[0] == ("✓ Ate the Dal tadka", "hn:ate:lunch")
    clock["now"] = at(12, 35)
    assert c.act("Alex", "ate", "lunch") == ("✓ Logged 420 kcal (lunch: Dal tadka). Today: 420 of "
                                              "1 800 kcal.")  # fmt: skip
    assert "lunch" not in kinds(c.due("Alex", at(12, 40)))  # eaten: no reminder
    assert kinds(c.due("Alex", at(14, 0))) == []  # too late for anything else at 14:00


def test_water_reminds_only_when_behind_and_the_walk_only_until_it_is_done(api, clock):
    c, h = coach(api), api.app.state.health
    water = next(n for n in c.due("Alex", at(11, 1)) if n.key == "water:11:00")
    assert water.text == "💧 Time for a glass of water. 0 of 8 glasses so far today."
    h.add("Alex", "water", Decimal(2), at=at(11, 2))
    assert "water" not in kinds(c.due("Alex", at(11, 5)))  # 2 by 11:00: on pace
    assert "water" in kinds(c.due("Alex", at(13, 1)))  # 13:00 wants 3
    walk = next(n for n in c.due("Alex", at(17, 31)) if n.key.startswith("walk"))
    assert walk.text.startswith("🚶 Time for a walk") and "30 more minutes" in walk.text
    clock["now"] = at(17, 40)
    assert c.act("Alex", "walk", "30") == "🚶 30 of 30 min of activity today. Well done!"
    assert "walk" not in kinds(c.due("Alex", at(17, 45)))


def test_meal_times_are_learned_from_when_they_are_logged(api):
    c, h = coach(api), api.app.state.health
    for d in range(1, 6):
        h.add("Alex", "calories", Decimal(600), "lunch: rice", at=at(13, 10, days=-d))
    assert c.times("Alex")["lunch"] == time(13, 10)
    assert "lunch 13:10 (learned)" in c.summary("Alex")
    assert "lunch" not in kinds(c.due("Alex", at(12, 31)))
    assert "lunch" in kinds(c.due("Alex", at(13, 11)))
    about = next(p for p in api.get("/api/wellness").json()["people"] if p["name"] == "Alex")
    assert "follows the food plan" in about["about"]["reminders"]


def test_the_check_in_uses_qwen_only_when_its_words_hold(api, world, clock):
    c, h = coach(api), api.app.state.health
    h.add("Alex", "water", Decimal(6), at=at(10, days=-1))
    h.add("Alex", "calories", Decimal(1650), "dinner", at=at(19, days=-1))
    world.answer = ["You drank 9 glasses yesterday, amazing!"]  # 9 is not true: not used
    text, buttons = api.portal.call(c.checkin, "Alex", DAY.date())
    assert text.startswith("🌱 Good morning, Alex! How is it going with your goals?")
    assert "Yesterday: calories 1 650 of 1 800 kcal · water 6 of 8 glasses." in text
    assert "9 glasses" not in text and "Good effort yesterday" in text
    assert "Today: at most 1 800 kcal, at least 30 min of activity, at least 8 glasses" in text
    assert [b[0] for b in buttons] == ["😀 Going well", "😐 So-so", "😕 Hard"]
    world.answer = ["Great job staying under your calories, Alex. Keep it up today!"]
    text, _ = api.portal.call(c.checkin, "Alex", DAY.date())
    assert "Great job staying under your calories, Alex. Keep it up today!" in text
    asked = world.requests[-1].content.decode()
    assert "1 650 of 1 800 kcal" in asked  # Qwen gets the counted facts


def test_in_telegram_reminders_come_once_and_the_buttons_log(api, world, clock, data_dir):
    connect(api, chat=1, name="Alex")
    api.put(f"{BASE}/bots/b1/chats/1/options", json={
        "notify_briefing": False, "notify_reminders": True, "person": "Alex"})  # fmt: skip
    clock["now"] = at(11, 1)
    api.portal.call(api.app.state.telegram.tick)
    api.portal.call(api.app.state.telegram.tick)  # the next minute: not again
    sent = [m for m in world.sent if m["text"].startswith("💧")]
    assert len(sent) == 1
    data = sent[0]["reply_markup"]["inline_keyboard"][0][1]["callback_data"]
    tap(api, data, chat=1)
    assert world.texts()[-1] == "💧 2 of 8 glasses today."
    assert "| Alex | water | 2 | reminder" in (data_dir / "health.md").read_text("utf-8")


def test_every_hour_water_and_a_break_that_can_be_done_or_snoozed(api, clock):
    c, h = coach(api), api.app.state.health
    h.set_fact("Alex", "remind", "water every 1h, breaks every 1h")
    n = next(n for n in c.due("Alex", at(10, 1)) if n.key == "water:10:00")
    key = c.tip("Alex", DAY.date(), 600)[0]
    assert n.text.startswith("💧 Time for a glass of water. 0 of 8 glasses so far today.\n")
    assert TIP[key][1] in n.text
    assert [b[1] for row in n.buttons for b in row] == [
        "hn:w:1", "hn:w:2", f"hn:did:{key}", "hn:snz:2", "hn:snz:8", "hn:snz:24"]  # fmt: skip
    assert c.tip("Alex", DAY.date(), 660)[0] != key  # another one at 11
    clock["now"] = at(10, 5)
    assert c.act("Alex", "did", "eyes") == "✓ Logged: eyes rested. 1 break today."
    assert c.act("Alex", "did", "walk") == "🚶 5 of 30 min of activity today. Well done!"
    text, buttons = c.act("Alex", "snz", "2")
    assert text.startswith("💤 Water, break and walk reminders are paused until 12:05.")
    assert buttons == [("▶ Resume now", "hn:snz:0")]
    assert c.due("Alex", at(11, 1)) == []  # snoozed
    assert c.due("Alex", at(12, 6))  # 12:00 comes after 12:05
    assert c.act("Alex", "snz", "0").startswith("▶")
    assert c.due("Alex", at(11, 1))


def test_the_report_card_counts_the_day_and_a_wrong_entry_can_be_removed(api, clock):
    c, h = coach(api), api.app.state.health
    h.set_fact("Alex", "remind", "report 21:30")
    h.add("Alex", "water", Decimal(8), at=at(10))
    h.add("Alex", "calories", Decimal(600), "lunch: rice", at=at(13))
    pizza = h.add("Alex", "calories", Decimal(900), "dinner: pizza", at=at(19))
    h.add("Alex", "breaks", Decimal(1), "eyes rested", at=at(11))
    card = next(n for n in c.due("Alex", at(21, 31)) if n.key == "report:21:30")
    for line in ("📋 Report card for Alex, Fri 30 Oct", "✅ Water: 8 of 8 glasses",
                 "✅ Calories: 1 500 of 1 800 kcal", "⬜ Activity: 0 of 30 min",
                 "🍽 Meals logged: breakfast ✗, lunch ✓, dinner ✓", "🧘 Breaks taken: 1",
                 "Goals reached: 2 of 3.", "Anything to add or remove?"):  # fmt: skip
        assert line in card.text, line
    assert card.buttons[0][0] == ("🗑 19:00 dinner 900 kcal", f"hn:del:{pizza.id}")
    clock["now"] = at(21, 40)
    text, buttons = c.act("Alex", "del", pizza.id)
    assert text == "Remove 19:00 dinner 900 kcal (dinner: pizza)?"
    assert buttons[0] == ("✓ Remove", f"hn:rm:{pizza.id}")
    assert c.act("Sara", "rm", pizza.id) == "That entry is not there any more."  # not hers
    assert "600 of 1 800 kcal" in c.act("Alex", "rm", pizza.id)
    assert not any(r.id == pizza.id for r in h.readings("Alex"))


def test_in_telegram_snooze_answers_with_a_resume_button(api, world, clock):
    connect(api, chat=1, name="Alex")
    api.put(f"{BASE}/bots/b1/chats/1/options", json={
        "notify_briefing": False, "notify_reminders": True, "person": "Alex"})  # fmt: skip
    api.app.state.health.set_fact("Alex", "remind", "water every 1h, breaks every 1h")
    clock["now"] = at(10, 1)
    api.portal.call(api.app.state.telegram.tick)
    rows = world.sent[-1]["reply_markup"]["inline_keyboard"]
    snooze = next(b for row in rows for b in row if b["text"] == "💤 8 h")
    tap(api, snooze["callback_data"], chat=1)
    assert world.sent[-1]["text"].startswith("💤 Water, break and walk reminders are paused "
                                             "until 18:01.")  # fmt: skip
    assert world.sent[-1]["reply_markup"]["inline_keyboard"][0][0]["text"] == "▶ Resume now"


def test_without_a_schedule_nothing_is_sent(api, data_dir):
    (data_dir / "health.md").write_text("# Health\n", encoding="utf-8")
    api.app.state.store.invalidate("health.md")
    assert coach(api).due("Alex", at(12, 31)) == []
