"""The guide: "hi Elsa" shows what Elsa can do, a topic word shows how to use it, and in
Telegram each topic is a button with questions to try."""

# ruff: noqa: F811  (the Telegram fixtures are imported)

from datetime import date

import pytest

from app.ai import agenda_words, grocery_words, health_words, help_words, read_words
from app.services import guide
from tests.test_health import PROFILE
from tests.test_telegram import BASE, agent, api, connect, say, tap, to, world  # noqa: F401


@pytest.mark.parametrize(
    "text, topic",
    [
        ("Hi Elsa", ""),
        ("hello!", ""),
        ("Hey Mitlda, what can you do?", ""),
        ("good morning", ""),
        ("Assalamu alaikum", ""),
        ("help", ""),
        ("how are you?", ""),
        ("what are your features?", ""),
        ("expenses", "expenses"),
        ("Expenses?", "expenses"),
        ("health", "health"),
        ("help with health goals", "health"),
        ("how do I use the calendar?", "calendar"),
        ("tell me about reminders", "reminders"),
        ("what can you do with groceries", "groceries"),
        ("hi there, food", "food"),
        ("how does email work", "email"),
    ],
)
def test_a_greeting_or_a_topic_is_read_in_code(text, topic):
    assert help_words.parse(text) == topic


@pytest.mark.parametrize(
    "text",
    ["hi, spent 200 on food", "hi elsa what's on today", "water", "weight",
     "what is the weather", "shopping list", "how much did I spend", "health setup",
     "remind me to call mum", "/help"],
)  # fmt: skip
def test_anything_more_is_not_the_guide(text):
    assert help_words.parse(text) is None


def test_every_question_to_try_is_a_read_done_in_code():
    """A "try" button runs its question at once, so it must never be a write or need Needle."""
    today, cats = date(2026, 12, 27), ["groceries", "food"]
    for t in guide.TOPICS:
        for _, q in t.tries:
            found = (agenda_words.parse(q, today, "mon") or read_words.read_decisions(q, cats)
                     or health_words.parse(q) or grocery_words.parse(q))  # fmt: skip
            assert found, q
            if isinstance(found, list):
                assert all(d.action == "auto" for d in found), q


def send(api, text):
    r = api.post("/api/command", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()


def test_in_the_web_app_hi_shows_every_topic_and_a_word_shows_one(api):
    [item] = send(api, "Hi Elsa")["items"]
    assert item["tool"] == "guide" and item["guide"]["topic"] is None
    assert [t["key"] for t in item["guide"]["topics"]] == [t.key for t in guide.TOPICS]
    assert "help with your daily life" in item["guide"]["greeting"]
    [item] = send(api, "expenses")["items"]
    shown = item["guide"]["topic"]
    assert shown["key"] == "expenses" and "Spent 240 on groceries" in shown["say"]
    assert shown["tries"] == ["how much did I spend this month?", "how much did I spend this week?"]
    assert any("Expenses page" in tip for tip in shown["tips"])  # the web's own tips
    [item] = send(api, "health")["items"]
    assert any("health setup reminders" in tip for tip in item["guide"]["topic"]["tips"])


def keyboard(world) -> list[tuple[str, str]]:
    rows = world.sent[-1]["reply_markup"]["inline_keyboard"]
    return [(b["text"], b["callback_data"]) for row in rows for b in row]


def test_in_telegram_hi_has_a_button_per_topic_and_each_topic_can_be_tried(api, world):
    connect(api)
    say(api, "Hi Elsa")
    assert to(world, 4242)[-1].startswith("Hi Alex 👋 I'm Elsa")
    buttons = keyboard(world)
    assert ("💸 Expenses", "gd:t:expenses") in buttons and len(buttons) == len(guide.TOPICS)
    tap(api, "gd:t:expenses")
    assert "Send a photo or PDF of a receipt" in world.texts()[-1]  # Telegram's own tips
    assert keyboard(world)[0] == ("▶ This month", "gd:r:expenses:0")
    assert keyboard(world)[-1] == ("⬅ All topics", "gd:m")
    tap(api, "gd:r:expenses:0")
    assert world.texts()[-1].startswith("Spent this month:")
    tap(api, "gd:m")
    assert len(keyboard(world)) == len(guide.TOPICS)


def test_in_telegram_the_health_guide_starts_the_setup(api, world, data_dir):
    (data_dir / "profile.md").write_text(PROFILE, encoding="utf-8")
    connect(api)
    say(api, "health")
    assert "“health setup”" in world.texts()[-1]
    assert ("⏰ Set reminders", "gd:hs:reminders") in keyboard(world)
    tap(api, "gd:hs:reminders")
    assert "Who is this chat for?" in world.texts()[-1]  # no person chosen for this chat yet
    api.put(f"{BASE}/bots/b1/chats/4242/options", json={
        "notify_briefing": False, "notify_reminders": True, "person": "Alex"})  # fmt: skip
    tap(api, "gd:hs:reminders")
    assert "remind" in world.texts()[-1].lower()


def test_help_is_the_guide_and_examples_is_the_long_list(api, world):
    connect(api)
    assert "Connected ✓" in world.texts()[-1] and len(keyboard(world)) == len(guide.TOPICS)
    say(api, "/help")
    assert world.texts()[-1].startswith("Hi Alex 👋")
    say(api, "/examples")
    assert world.texts()[-1].startswith("I'm Elsa. Write to me")


def test_the_welcome_in_telegram_is_plain_text():
    text = guide.text(guide.welcome("Alex", telegram=True))
    assert "*" not in text and "📅 Calendar: Your events" in text


def test_the_ask_bubble_asks_for_the_guide_first_and_nothing_is_logged(api, data_dir):
    log = data_dir / "logs" / "commands.jsonl"
    before = log.read_text("utf-8") if log.exists() else ""
    shown = api.post("/api/command/guide", json={"text": "What can you do?"}).json()
    assert shown["topic"] is None and len(shown["topics"]) == len(guide.TOPICS)
    shown = api.post("/api/command/guide", json={"text": "reminders"}).json()
    assert shown["topic"]["key"] == "reminders"
    assert api.post("/api/command/guide", json={"text": "how much this month?"}).json() is None
    assert (log.read_text("utf-8") if log.exists() else "") == before
