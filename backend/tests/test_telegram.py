"""Telegram bots: pairing, two-way chat through the same cards, notifications, token secrecy, and
several independent bots (one per person). Telegram itself is the fake below (no network);
Needle is scripted as in test_command_api."""

import json
import logging
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.ai.needle_router import NeedleRouter
from tests.conftest import make_client
from tests.fake_http import FakeWorld
from tests.test_command_api import FakeAgent

NOW = datetime(2026, 10, 30, 14, 5, tzinfo=ZoneInfo("Europe/Stockholm"))  # Friday
TOKEN = "123456789:AAH-secret_TOKEN_abcdefghijklmnop"
TOKEN2 = "987654321:BBH-second_TOKEN_abcdefghijklmnopq"
CHAT = 4242
BASE = "/api/settings/telegram"


class FakeTelegram(FakeWorld):
    """FakeWorld plus api.telegram.org: records every call and which bot made it."""

    def __init__(self):
        super().__init__()
        self.sent: list[dict] = []  # sendMessage params, plus "_bot": the bot's name
        self.calls: list[str] = []
        self.bots = {TOKEN: "elsa_bot", TOKEN2: "anna_bot"}  # the tokens Telegram knows
        self.offline = False
        self.blocked: set[int] = set()  # people who blocked the bot
        self.frontier_reply: dict = {}
        self.file = b"OggS"  # what a download gives (a voice note; a receipt photo in some tests)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if "anthropic.com" in str(request.url):  # the frontier model, when a test turns it on
            return httpx.Response(200, json=self.frontier_reply)
        if "api.telegram.org" not in str(request.url):
            return super().__call__(request)
        if self.offline:
            raise httpx.ConnectError("no internet", request=request)
        if "/file/bot" in str(request.url):  # the download of a voice note
            return httpx.Response(200, content=self.file)
        token, method = str(request.url).split("/bot")[1].split("/")
        self.calls.append(method)
        if token not in self.bots:
            return httpx.Response(401, json={"ok": False, "description": "Unauthorized"})
        params = json.loads(request.content or b"{}")
        if method == "getMe":
            return httpx.Response(200, json={"ok": True, "result": {"username": self.bots[token]}})
        if method == "getFile":
            return httpx.Response(
                200, json={"ok": True, "result": {"file_path": "voice/a.oga", "file_size": 900}}
            )
        if method == "sendMessage":
            if int(params["chat_id"]) in self.blocked:
                return httpx.Response(403, json={"ok": False, "description": "Forbidden: blocked"})
            self.sent.append(params | {"_bot": self.bots[token]})
        return httpx.Response(200, json={"ok": True, "result": True})

    def texts(self) -> list[str]:
        return [m["text"] for m in self.sent]


@pytest.fixture
def world():
    return FakeTelegram()


@pytest.fixture
def agent():
    class Scripted(FakeAgent):
        def complete(self, text):
            return SCRIPT[text]

    return Scripted()


def call(tool, args, confidence=0.9):
    return {
        "type": "call",
        "function_calls": [{"name": tool, "arguments": args}],
        "confidence": confidence,
        "reasoning": "test",
    }


SCRIPT = {
    "I spent 240 on groceries at ICA": call(
        "log_expense", {"amount": 240, "category": "groceries", "note": "ICA"}
    ),
    "what's on this week": call("list_events", {"range": "this week"}, 0.8),
    "how much this month?": {"type": "text", "function_calls": [], "confidence": 0.05},
}


@pytest.fixture
def api(world, agent, data_dir):
    needle = NeedleRouter(loader=lambda: agent)
    with make_client(world, needle=needle, data_dir=data_dir, clock=lambda: NOW) as c:
        needle.load()
        yield c


def deliver(api, update, bot="b1"):
    api.portal.call(api.app.state.telegram.bot(bot).handle_update, update)


def say(api, text, chat=CHAT, age=0, name="Alex", bot="b1"):
    deliver(
        api,
        {
            "update_id": 1,
            "message": {
                "chat": {"id": chat, "type": "private"},
                "from": {"first_name": name},
                "text": text,
                "date": int(time.time()) - age,
            },
        },
        bot,
    )


def tap(api, data, message_id=7, chat=CHAT, bot="b1"):
    deliver(
        api,
        {
            "update_id": 2,
            "callback_query": {
                "id": "cb1",
                "data": data,
                "message": {"message_id": message_id, "chat": {"id": chat, "type": "private"}},
            },
        },
        bot,
    )


def bots(api) -> list[dict]:
    return api.get(BASE).json()["bots"]


def add_bot(api, token=TOKEN) -> str:
    """Connects a bot by its token; returns its id."""
    r = api.post(f"{BASE}/bots", json={"token": token})
    assert r.status_code == 201, r.text
    return r.json()["bots"][-1]["id"]


def connect(api, chat=CHAT, name="Alex", bot="b1", token=TOKEN):
    """Pairs one person with a bot (the bot is added the first time)."""
    if bot not in [b["id"] for b in bots(api)]:
        assert add_bot(api, token) == bot
    code = api.post(f"{BASE}/bots/{bot}/pair").json()["bots"][-1]["pairing_code"]
    code = next(b["pairing_code"] for b in bots(api) if b["id"] == bot)
    say(api, f"/pair {code}", chat=chat, name=name, bot=bot)


def to(world, chat, bot=None) -> list[str]:
    return [
        m["text"]
        for m in world.sent
        if str(m["chat_id"]) == str(chat) and (bot is None or m["_bot"] == bot)
    ]


def expenses(data_dir) -> str:
    return (data_dir / "expenses.md").read_text("utf-8")


# --- the token --------------------------------------------------------------------------


def test_a_good_token_is_checked_stored_and_never_returned(api, world, data_dir):
    resp = api.post(f"{BASE}/bots", json={"token": TOKEN})
    assert resp.status_code == 201
    [bot] = resp.json()["bots"]
    assert bot["id"] == "b1" and bot["bot_username"] == "elsa_bot"
    assert TOKEN not in api.get(BASE).text
    assert TOKEN not in api.get("/api/settings").text
    assert TOKEN in (data_dir / "secrets.json").read_text()  # on the Pi, in secrets.json only


def test_a_wrong_token_is_refused_and_not_stored(api, world, data_dir):
    resp = api.post(f"{BASE}/bots", json={"token": "999999999:" + "x" * 35})
    assert resp.status_code == 400 and "does not accept" in resp.json()["detail"]
    assert bots(api) == []
    assert not (data_dir / "secrets.json").exists()


def test_a_token_that_is_not_shaped_like_one_is_refused(api):
    assert api.post(f"{BASE}/bots", json={"token": "hello"}).status_code == 422


def test_no_internet_is_said_clearly_without_the_token(api, world):
    world.offline = True
    resp = api.post(f"{BASE}/bots", json={"token": TOKEN})
    assert resp.status_code == 503 and TOKEN not in resp.text


def test_removing_a_bot_forgets_its_people_too(api):
    connect(api)
    assert api.delete(f"{BASE}/bots/b1").status_code == 204
    assert bots(api) == []
    assert api.delete(f"{BASE}/bots/b1").status_code == 404


def test_the_token_never_reaches_the_logs(api, world, caplog):
    caplog.set_level(logging.DEBUG)
    world.offline = True
    api.post(f"{BASE}/bots", json={"token": TOKEN})
    world.offline = False
    connect(api)
    say(api, "I spent 240 on groceries at ICA")
    assert TOKEN not in caplog.text


# --- pairing ----------------------------------------------------------------------------


def test_a_code_needs_a_bot_first(api):
    assert api.post(f"{BASE}/bots/b1/pair").status_code == 404


def test_pairing_with_the_code_connects_the_chat(api, world):
    add_bot(api)
    [b] = api.post(f"{BASE}/bots/b1/pair").json()["bots"]
    assert len(b["pairing_code"]) == 6
    assert b["pairing_link"] == f"https://t.me/elsa_bot?start={b['pairing_code']}"
    say(api, f"/start {b['pairing_code']}")  # what the link sends
    [after] = bots(api)
    assert after["paired"] and after["pairing_code"] is None
    assert [(c["id"], c["name"]) for c in after["chats"]] == [(str(CHAT), "Alex")]
    assert "Connected" in world.texts()[-1]


def test_a_wrong_code_does_not_pair_and_five_tries_burn_the_code(api, world):
    add_bot(api)
    code = api.post(f"{BASE}/bots/b1/pair").json()["bots"][0]["pairing_code"]
    for _ in range(5):
        say(api, "/pair 000000" if code != "000000" else "/pair 111111")
    say(api, f"/pair {code}")  # even the right code is now dead
    assert not bots(api)[0]["paired"]
    assert "expired" in world.texts()[-1]


def test_an_unpaired_chat_only_gets_the_how_to(api, world, data_dir):
    add_bot(api)
    before = expenses(data_dir)
    say(api, "I spent 240 on groceries at ICA")
    assert "Settings" in world.texts()[-1]
    assert expenses(data_dir) == before


def test_after_pairing_other_chats_are_ignored(api, world):
    connect(api)
    sent = len(world.sent)
    say(api, "/help", chat=999)
    say(api, "I spent 240 on groceries at ICA", chat=999)
    tap(api, "y:c-1:0", chat=999)
    assert len(world.sent) == sent


def test_unpairing_lets_the_chat_go(api):
    connect(api)
    assert api.delete(f"{BASE}/bots/b1/chats/{CHAT}").status_code == 204
    assert bots(api)[0]["paired"] is False


def test_old_messages_from_while_the_pi_was_off_are_not_run(api, world, data_dir):
    connect(api)
    sent = len(world.sent)
    say(api, "I spent 240 on groceries at ICA", age=3600)
    assert len(world.sent) == sent


# --- asking Elsa ---------------------------------------------------------------------


def test_a_write_becomes_buttons_and_yes_saves_it(api, world, data_dir):
    connect(api)
    before = expenses(data_dir)
    say(api, "I spent 240 on groceries at ICA")
    card = world.sent[-1]
    assert "240" in card["text"]
    assert [b["text"] for b in card["reply_markup"]["inline_keyboard"][0]] == ["✓ Yes", "✗ Cancel"]
    assert expenses(data_dir) == before  # nothing written before the tap
    yes = card["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    tap(api, yes)
    assert len(expenses(data_dir).splitlines()) == len(before.splitlines()) + 1
    assert world.texts()[-1].startswith("✓ Logged 240")


def test_cancel_saves_nothing_and_a_button_works_once(api, world, data_dir):
    connect(api)
    before = expenses(data_dir)
    say(api, "I spent 240 on groceries at ICA")
    buttons = world.sent[-1]["reply_markup"]["inline_keyboard"][0]
    tap(api, buttons[1]["callback_data"])
    assert world.texts()[-1] == "Cancelled."
    assert expenses(data_dir) == before
    tap(api, buttons[0]["callback_data"])  # the card is gone
    assert "expired" in world.texts()[-1]
    assert expenses(data_dir) == before


def test_delete_and_change_are_buttons_too_and_name_the_item(api, world, data_dir):
    connect(api)
    before = expenses(data_dir)
    say(api, "delete my last expense")
    card = world.sent[-1]
    assert card["text"].startswith("Delete the expense 49 SEK on transport")
    assert expenses(data_dir) == before  # nothing before the tap
    tap(api, card["reply_markup"]["inline_keyboard"][0][0]["callback_data"])
    assert world.texts()[-1].startswith("✓ Deleted the expense 49 SEK")
    assert "x-3c4d" not in expenses(data_dir) and "x-1a2b" in expenses(data_dir)

    say(api, "change the last expense to 99")  # now the Lidl one (89.50)
    card = world.sent[-1]
    assert "→ the expense 99 SEK on groceries" in card["text"]
    tap(api, card["reply_markup"]["inline_keyboard"][0][0]["callback_data"])
    assert "x-1a2b | 2026-10-29 | 99.00 | SEK | groceries | Lidl" in expenses(data_dir)


def test_unclear_change_is_explained_in_chat(api, world, data_dir):
    connect(api)
    before = expenses(data_dir)
    say(api, "delete the zebra event")
    assert "couldn't find" in world.texts()[-1]
    assert expenses(data_dir) == before


def test_reading_the_week_answers_in_chat(api, world):
    connect(api)
    say(api, "what's on this week")
    assert world.texts()[-1].startswith("This week:")
    assert "Dentist" in world.texts()[-1]


def test_a_question_goes_to_qwen_and_the_answer_comes_back(api, world):
    connect(api)
    say(api, "how much this month?")  # Needle has no route, so it is a question for Qwen
    assert world.texts()[-1] == "You spent 2544.80 SEK this month."


def test_slash_today_lists_todays_events_and_reminders(api, world):
    connect(api)
    api.post(
        "/api/reminders",
        json={"kind": "once", "date": "2026-10-30", "time": "18:00", "text": "Call mum"},
    )
    say(api, "/today")
    assert "Call mum" in world.texts()[-1]


# --- messages from Elsa --------------------------------------------------------------


def test_the_briefing_is_sent_once_a_day(api, world):
    connect(api)
    api.post("/api/briefing/refresh")
    sent = len(world.sent)
    api.portal.call(api.app.state.telegram.tick)
    api.portal.call(api.app.state.telegram.tick)
    assert len(world.sent) == sent + 1
    assert world.texts()[-1].startswith("Good morning")


def test_a_due_reminder_is_sent_once_with_a_done_button(api, world):
    connect(api)
    made = api.post(
        "/api/reminders",
        json={"kind": "once", "date": "2026-10-30", "time": "14:00", "text": "Call the plumber"},
    )
    rid = made.json()["id"]
    api.post(
        "/api/reminders",
        json={"kind": "once", "date": "2026-10-30", "time": "18:00", "text": "Not yet"},
    )
    api.portal.call(api.app.state.telegram.tick)
    api.portal.call(api.app.state.telegram.tick)
    due = [m for m in world.sent if "Call the plumber" in m["text"]]
    assert len(due) == 1 and not any("Not yet" in t for t in world.texts())
    assert due[0]["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == f"d:{rid}"
    tap(api, f"d:{rid}")
    today = api.get("/api/reminders/today").json()
    assert [r["done"] for r in today if r["id"] == rid] == [True]


def test_a_reminder_missed_by_hours_is_skipped_not_sent_late(api, world):
    connect(api)
    api.post(
        "/api/reminders",
        json={"kind": "once", "date": "2026-10-30", "time": "07:00", "text": "Water the plants"},
    )
    api.portal.call(api.app.state.telegram.tick)
    assert not any("Water the plants" in t for t in world.texts())


def test_the_switches_turn_the_messages_off(api, world):
    connect(api)
    api.put(
        f"{BASE}/bots/b1/chats/{CHAT}/options",
        json={"notify_briefing": False, "notify_reminders": False},
    )
    api.post("/api/briefing/refresh")
    api.post(
        "/api/reminders",
        json={"kind": "once", "date": "2026-10-30", "time": "14:00", "text": "Call the plumber"},
    )
    sent = len(world.sent)
    api.portal.call(api.app.state.telegram.tick)
    assert len(world.sent) == sent


def test_a_failed_send_is_retried_on_the_next_minute(api, world):
    connect(api)
    api.post(
        "/api/reminders",
        json={"kind": "once", "date": "2026-10-30", "time": "14:00", "text": "Call the plumber"},
    )
    world.offline = True
    api.portal.call(api.app.state.telegram.tick)
    world.offline = False
    api.portal.call(api.app.state.telegram.tick)
    assert sum("Call the plumber" in t for t in world.texts()) == 1


def test_the_test_button_sends_and_says_when_it_cannot(api, world):
    connect(api)
    assert api.post(f"{BASE}/bots/b1/chats/{CHAT}/test").json()["ok"] is True
    assert "connected" in world.texts()[-1]
    world.offline = True
    out = api.post(f"{BASE}/bots/b1/chats/{CHAT}/test").json()
    assert out["ok"] is False and TOKEN not in out["message"]


# --- more than one person on one bot ----------------------------------------------------

ANNA = 777


def test_a_second_person_can_be_connected_with_their_own_code(api, world):
    connect(api)
    connect(api, chat=ANNA, name="Anna")
    chats = bots(api)[0]["chats"]
    assert [(c["id"], c["name"]) for c in chats] == [(str(CHAT), "Alex"), (str(ANNA), "Anna")]
    assert "Connected" in to(world, ANNA)[-1]


def test_a_code_works_for_one_person_only(api, world):
    connect(api)
    code = api.post(f"{BASE}/bots/b1/pair").json()["bots"][0]["pairing_code"]
    say(api, f"/pair {code}", chat=ANNA, name="Anna")
    say(api, f"/pair {code}", chat=888, name="Bo")  # the same code, a third person
    assert [c["id"] for c in bots(api)[0]["chats"]] == [str(CHAT), str(ANNA)]


def test_a_stranger_gets_nothing_without_a_live_code(api, world):
    connect(api)
    sent = len(world.sent)
    say(api, "hello", chat=ANNA)
    say(api, "/pair 123456", chat=ANNA)
    assert len(world.sent) == sent


def test_each_person_gets_their_own_answers_and_cards(api, world, data_dir):
    connect(api)
    connect(api, chat=ANNA, name="Anna")
    before = expenses(data_dir)
    say(api, "I spent 240 on groceries at ICA", chat=ANNA)
    card = world.sent[-1]
    assert str(card["chat_id"]) == str(ANNA)
    yes = card["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    tap(api, yes, chat=CHAT)  # Alex cannot confirm Anna's card
    assert expenses(data_dir) == before
    assert "expired" in to(world, CHAT)[-1]
    tap(api, yes, chat=ANNA)
    assert len(expenses(data_dir).splitlines()) == len(before.splitlines()) + 1


def test_the_briefing_and_reminders_go_to_everyone_who_wants_them(api, world):
    connect(api)
    connect(api, chat=ANNA, name="Anna")
    api.put(
        f"{BASE}/bots/b1/chats/{ANNA}/options",
        json={"notify_briefing": True, "notify_reminders": False},
    )
    api.post("/api/briefing/refresh")
    api.post(
        "/api/reminders",
        json={"kind": "once", "date": "2026-10-30", "time": "14:00", "text": "Call the plumber"},
    )
    api.portal.call(api.app.state.telegram.tick)
    api.portal.call(api.app.state.telegram.tick)
    assert sum(t.startswith("Good morning") for t in to(world, CHAT)) == 1
    assert sum(t.startswith("Good morning") for t in to(world, ANNA)) == 1
    assert any("Call the plumber" in t for t in to(world, CHAT))
    assert not any("Call the plumber" in t for t in to(world, ANNA))


def test_one_person_blocking_the_bot_does_not_stop_the_others(api, world):
    connect(api)
    connect(api, chat=ANNA, name="Anna")
    world.blocked = {CHAT}
    api.post("/api/briefing/refresh")
    api.portal.call(api.app.state.telegram.tick)
    assert any(t.startswith("Good morning") for t in to(world, ANNA))


def test_disconnecting_one_person_keeps_the_other(api, world):
    connect(api)
    connect(api, chat=ANNA, name="Anna")
    assert api.delete(f"{BASE}/bots/b1/chats/{CHAT}").status_code == 204
    assert [c["id"] for c in bots(api)[0]["chats"]] == [str(ANNA)]
    sent = len(world.sent)
    say(api, "/help", chat=CHAT)  # no longer connected, no live code
    assert len(world.sent) == sent
    assert api.delete(f"{BASE}/bots/b1/chats/{CHAT}").status_code == 404


def test_the_number_of_people_on_one_bot_is_limited(api):
    connect(api)
    for n in range(1, 5):
        connect(api, chat=1000 + n, name=f"P{n}")
    assert api.post(f"{BASE}/bots/b1/pair").status_code == 409


# --- several bots, each its own person's ------------------------------------------------


def two_bots(api):
    """Alex has the first bot, Anna her own."""
    connect(api)
    connect(api, chat=ANNA, name="Anna", bot="b2", token=TOKEN2)


def test_two_bots_each_have_their_own_name_people_and_code(api):
    two_bots(api)
    first, second = bots(api)
    assert (first["id"], first["bot_username"]) == ("b1", "elsa_bot")
    assert (second["id"], second["bot_username"]) == ("b2", "anna_bot")
    assert [c["name"] for c in first["chats"]] == ["Alex"]
    assert [c["name"] for c in second["chats"]] == ["Anna"]
    code = api.post(f"{BASE}/bots/b1/pair").json()["bots"][0]["pairing_code"]
    assert [b["pairing_code"] for b in bots(api)] == [code, None]  # a code belongs to one bot


def test_each_person_talks_to_elsa_through_their_own_bot(api, world, data_dir):
    two_bots(api)
    say(api, "what's on this week", chat=CHAT, bot="b1")
    say(api, "I spent 240 on groceries at ICA", chat=ANNA, bot="b2", name="Anna")
    assert world.sent[-2]["_bot"] == "elsa_bot" and str(world.sent[-2]["chat_id"]) == str(CHAT)
    assert world.sent[-1]["_bot"] == "anna_bot" and str(world.sent[-1]["chat_id"]) == str(ANNA)
    assert world.sent[-2]["text"].startswith("This week:")
    assert "240" in world.sent[-1]["text"]


def test_a_code_for_one_bot_does_not_work_on_the_other(api, world):
    two_bots(api)
    code = api.post(f"{BASE}/bots/b1/pair").json()["bots"][0]["pairing_code"]
    say(api, f"/pair {code}", chat=888, name="Bo", bot="b2")  # the wrong bot
    assert [c["name"] for c in bots(api)[1]["chats"]] == ["Anna"]
    assert bots(api)[0]["pairing_code"] == code  # still waiting for its own person


def test_one_bot_does_not_answer_the_other_bots_person(api, world):
    two_bots(api)
    sent = len(world.sent)
    say(api, "/help", chat=ANNA, bot="b1")  # Anna is not a person of Alex's bot
    say(api, "/help", chat=CHAT, bot="b2")
    assert len(world.sent) == sent


def test_a_card_is_confirmed_on_the_bot_that_showed_it(api, world, data_dir):
    two_bots(api)
    before = expenses(data_dir)
    say(api, "I spent 240 on groceries at ICA", chat=ANNA, bot="b2", name="Anna")
    yes = world.sent[-1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    tap(api, yes, chat=ANNA, bot="b1")  # Anna is not on that bot, so nothing happens
    assert expenses(data_dir) == before
    tap(api, yes, chat=ANNA, bot="b2")
    assert len(expenses(data_dir).splitlines()) == len(before.splitlines()) + 1


def test_the_briefing_reaches_each_person_through_their_own_bot_once(api, world):
    two_bots(api)
    api.post("/api/briefing/refresh")
    api.portal.call(api.app.state.telegram.tick)
    api.portal.call(api.app.state.telegram.tick)
    assert [m["_bot"] for m in world.sent if m["text"].startswith("Good morning")] == [
        "elsa_bot",
        "anna_bot",
    ]


def test_the_same_person_on_two_bots_is_two_separate_conversations(api, world):
    connect(api)
    connect(api, chat=CHAT, name="Alex", bot="b2", token=TOKEN2)
    api.post("/api/briefing/refresh")
    api.portal.call(api.app.state.telegram.tick)
    assert len([t for t in to(world, CHAT) if t.startswith("Good morning")]) == 2


def test_one_bot_failing_does_not_stop_the_other(api, world):
    two_bots(api)
    world.blocked = {CHAT}
    api.post("/api/briefing/refresh")
    api.portal.call(api.app.state.telegram.tick)
    assert any(t.startswith("Good morning") for t in to(world, ANNA, bot="anna_bot"))


def test_removing_one_bot_keeps_the_other_working(api, world):
    two_bots(api)
    assert api.delete(f"{BASE}/bots/b1").status_code == 204
    assert [b["id"] for b in bots(api)] == ["b2"]
    say(api, "/help", chat=ANNA, bot="b2", name="Anna")
    assert "Elsa" in to(world, ANNA)[-1]
    assert add_bot(api, TOKEN) == "b1"  # the freed name is reused, with no leftovers


def test_the_same_bot_cannot_be_connected_twice(api):
    add_bot(api)
    r = api.post(f"{BASE}/bots", json={"token": TOKEN})
    assert r.status_code == 409 and "already" in r.json()["detail"]


def test_the_number_of_bots_is_limited(api, world):
    for n in range(5):
        token = f"{100000000 + n}:" + "A" * 35
        world.bots[token] = f"bot_{n}"
        add_bot(api, token)
    extra = "200000000:" + "B" * 35
    world.bots[extra] = "one_too_many"
    assert api.post(f"{BASE}/bots", json={"token": extra}).status_code == 409


# --- an install from before there were several bots ------------------------------------


def old_install(api, data_dir, sent=True):
    """As the first versions left it: one token, its chats, its bot name, one day's state."""
    secrets = api.app.state.secrets
    secrets.set("telegram_bot_token", TOKEN)
    person = {"id": str(CHAT), "name": "Alex", "notify_briefing": True, "notify_reminders": True}
    secrets.set("telegram_chats", json.dumps([person]))
    (data_dir / "telegram.json").write_text(json.dumps({"bot_username": "elsa_bot"}))
    if sent:
        (data_dir / "cache").mkdir(exist_ok=True)
        (data_dir / "cache" / "telegram-sent.json").write_text(
            json.dumps({"briefing": {str(CHAT): "2026-10-30"}, "reminders": {}})
        )


def test_an_older_single_bot_becomes_the_first_bot_with_its_people(api, world, data_dir):
    old_install(api, data_dir)
    [b] = bots(api)
    assert (b["id"], b["bot_username"]) == ("b1", "elsa_bot")
    assert [c["id"] for c in b["chats"]] == [str(CHAT)]
    say(api, "/help")  # still connected, no new pairing
    assert "Elsa" in to(world, CHAT)[-1]
    secrets = json.loads((data_dir / "secrets.json").read_text())
    assert "telegram_bot_token" not in secrets and "telegram_bots" in secrets


def test_what_was_already_sent_today_is_not_sent_again_after_the_move(api, world, data_dir):
    old_install(api, data_dir)
    api.post("/api/briefing/refresh")
    sent = len(world.sent)
    api.portal.call(api.app.state.telegram.tick)
    assert not any(t.startswith("Good morning") for t in world.texts()[sent:])


def test_the_first_versions_single_chat_id_is_still_understood(api, world, data_dir):
    api.app.state.secrets.set("telegram_bot_token", TOKEN)
    api.app.state.secrets.set("telegram_chat_id", str(CHAT))  # the very first version
    assert [c["id"] for c in bots(api)[0]["chats"]] == [str(CHAT)]


# --- voice ------------------------------------------------------------------------------


def voice(api, seconds=3, chat=CHAT, bot="b1"):
    deliver(
        api,
        {
            "update_id": 5,
            "message": {
                "chat": {"id": chat, "type": "private"},
                "voice": {"file_id": "f1", "duration": seconds},
                "date": int(time.time()),
            },
        },
        bot,
    )


def test_a_voice_note_is_heard_and_then_asked_like_typed_text(api, world, monkeypatch):
    from app.ai.speech import Transcript

    async def heard(wav, keywords):
        assert wav == b"wav" and "groceries" in keywords  # Whistle gets the names to favour
        return Transcript(text="what's on this week", seconds=2.0, ms=90)

    async def wav(data):
        assert data == b"OggS"
        return b"wav"

    monkeypatch.setattr(api.app.state.speech, "transcribe", heard)
    monkeypatch.setattr("app.services.telegram.to_wav", wav)
    connect(api)
    voice(api)
    sent = to(world, CHAT)
    at = next(i for i, t in enumerate(sent) if "I heard: “what's on this week”" in t)
    assert len(sent) > at + 1  # and then the answer, as for typed text


def test_a_long_voice_note_and_a_missing_voice_engine_get_a_plain_answer(api, world):
    connect(api)
    voice(api, seconds=45)
    assert "up to 30 seconds" in to(world, CHAT)[-1]
    voice(api)  # Whistle is not loaded in tests
    assert to(world, CHAT)[-1]


def test_a_models_markdown_is_shown_as_plain_chat_text():
    from app.services.telegram_text import plain

    said = "January: **Jan 1** ITHS; __Jan 4__ Doctor\n\n\n\n## Later\n- one\n* two `x`"
    assert plain(said) == "January: Jan 1 ITHS; Jan 4 Doctor\n\nLater\n• one\n• two x"


# --- receipts ---------------------------------------------------------------------------------


def send_file(api, kind="photo", chat=CHAT, bot="b1", mime="application/pdf"):
    message = {"chat": {"id": chat, "type": "private"}, "date": int(time.time())}
    if kind == "photo":  # Telegram sends several sizes; the biggest is the one to read
        message["photo"] = [
            {"file_id": "small", "file_size": 10},
            {"file_id": "big", "file_size": 900},
        ]
    else:
        message["document"] = {"file_id": "doc1", "mime_type": mime}
    deliver(api, {"update_id": 9, "message": message}, bot)


@pytest.fixture
def receipt_api(api, world):
    from tests.test_receipts import ICA, JPEG, FakeOcr

    api.app.state.receipts.ocr = FakeOcr(ICA)
    world.file = JPEG
    connect(api)
    return api


def test_a_receipt_photo_is_read_and_shown_with_buttons_and_saves_nothing(
    receipt_api, world, data_dir
):
    before = expenses(data_dir)
    send_file(receipt_api)
    text = to(world, CHAT)[-1]
    assert "ICA Maxi Alby, 28 Oct 2026" in text and "• Mjölk Arla 1,5l  14.90  (groceries)" in text
    assert "Total: 209.34 SEK" in text and "Nothing is saved yet" in text
    buttons = [b["text"] for row in world.sent[-1]["reply_markup"]["inline_keyboard"] for b in row]
    attach = "Attach to an expense I have"
    assert buttons == ["Save as one expense", "Split by category", attach, "Cancel"]
    assert expenses(data_dir) == before


def test_save_as_one_expense_saves_the_receipt_and_its_items(receipt_api, world, data_dir):
    send_file(receipt_api)
    data = world.sent[-1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    assert data.startswith("rc:o:d-")
    tap(receipt_api, data)
    assert "✓ Saved ICA Maxi Alby (7 items): 209.34 groceries." in to(world, CHAT)[-1]
    assert "| 2026-10-28 | 209.34 | SEK | groceries | ICA Maxi Alby" in expenses(data_dir)
    assert "  - Mjölk Arla 1,5l | 1 | 14.90 | groceries" in (data_dir / "receipts.md").read_text(
        "utf-8"
    )
    tap(receipt_api, data)  # pressing it twice does not save twice
    assert "no longer waiting" in to(world, CHAT)[-1]
    assert expenses(data_dir).count("ICA Maxi Alby") == 1


def test_split_and_cancel_buttons(receipt_api, world, data_dir):
    send_file(receipt_api, kind="document", mime="image/jpeg")  # sent as a file
    rows = world.sent[-1]["reply_markup"]["inline_keyboard"][0]
    split = next(b["callback_data"] for b in rows if b["text"] == "Split by category")
    tap(receipt_api, split)
    assert "149.44 groceries, 59.90 home" in to(world, CHAT)[-1]
    send_file(receipt_api)
    cancel = world.sent[-1]["reply_markup"]["inline_keyboard"][0][-1]["callback_data"]
    before = expenses(data_dir)
    tap(receipt_api, cancel)
    assert to(world, CHAT)[-1].startswith("Cancelled") and expenses(data_dir) == before


def test_a_file_that_is_not_a_receipt_is_explained(receipt_api, world):
    world.file = b"hello"
    send_file(receipt_api)
    assert "not a photo" in to(world, CHAT)[-1]
    deliver(receipt_api, {"update_id": 10, "message": {"chat": {"id": CHAT, "type": "private"},
            "sticker": {"file_id": "s"}, "date": int(time.time())}})  # fmt: skip
    assert "photos or PDFs of receipts" in to(world, CHAT)[-1]


def test_the_frontier_button_appears_only_with_a_key_and_reads_that_receipt_again(
    receipt_api, world
):
    import json as _json

    send_file(receipt_api)
    buttons = [b["text"] for row in world.sent[-1]["reply_markup"]["inline_keyboard"] for b in row]
    assert "Read again with the frontier model" not in buttons  # no key saved
    key = {"provider": "anthropic", "model": "claude-x1", "key": "sk-ant-secret-key-1234567890"}
    receipt_api.put("/api/settings/frontier", json=key)
    item = {"name": "Mjölk", "qty": 1, "amount": 30.4, "category": "groceries"}
    answer = {"store": "ICA Maxi", "date": "2026-10-27", "total": 30.4, "currency": "SEK",
              "items": [item]}  # fmt: skip
    world.frontier_reply = {"content": [{"type": "text", "text": _json.dumps(answer)}]}
    send_file(receipt_api)
    rows = world.sent[-1]["reply_markup"]["inline_keyboard"][0]
    again = next(b["callback_data"] for b in rows if b["text"].startswith("Read again"))
    tap(receipt_api, again)
    text = to(world, CHAT)[-1]
    assert "ICA Maxi, 27 Oct 2026 · read from the frontier model" in text and "Mjölk" in text
    after = [b["text"] for row in world.sent[-1]["reply_markup"]["inline_keyboard"] for b in row]
    assert "Read again with the frontier model" not in after  # once is enough


def test_a_receipt_can_be_attached_to_an_expense_that_exists_from_telegram(
    receipt_api, world, data_dir
):
    fields = {"date": "2026-10-28", "amount": "209.34", "category": "groceries", "note": "ICA"}
    made = receipt_api.post("/api/expenses", json=fields)
    expense_id = made.json()["id"]
    before = expenses(data_dir)
    send_file(receipt_api)
    rows = world.sent[-1]["reply_markup"]["inline_keyboard"][0]
    pick = next(b["callback_data"] for b in rows if b["text"] == "Attach to an expense I have")
    tap(receipt_api, pick)
    text = to(world, CHAT)[-1]
    assert text.startswith("Which expense is this receipt for?")
    assert "1) 209.34 SEK groceries, ICA (28 Oct)" in text
    choose = world.sent[-1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    assert choose.endswith(f":{expense_id}")
    tap(receipt_api, choose)
    assert (
        "The receipt (7 items) is now on 209.34 SEK groceries, ICA (28 Oct)" in to(world, CHAT)[-1]
    )
    assert expenses(data_dir) == before  # no new expense, the old one untouched
    (receipt,) = receipt_api.get("/api/receipts").json()
    assert receipt["expense_ids"] == [expense_id]
    tap(receipt_api, choose)  # a second press does nothing twice
    assert "no longer waiting" in to(world, CHAT)[-1]
