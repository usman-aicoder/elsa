from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.ai.needle_router import NeedleRouter
from tests.conftest import make_client, ollama_up

NOW = datetime(2026, 10, 30, 14, 5, tzinfo=ZoneInfo("Europe/Stockholm"))  # Friday


def call(tool, args, confidence=0.9, **extra):
    return {"type": "call", "function_calls": [{"name": tool, "arguments": args}],
            "confidence": confidence, "reasoning": "test", **extra}  # fmt: skip


SCRIPT = {
    "dentist tomorrow at 9 at Odenplan": call(
        "add_event", {"title": "Dentist", "when": "tomorrow at 9", "place": "Odenplan"}
    ),
    "I spent 240 on groceries at ICA": call(
        "log_expense", {"amount": 240, "category": "groceries", "note": "ICA"}
    ),
    "I spent 50 on gadgets": call("log_expense", {"amount": 50, "category": "gadgets"}),
    "remind me every monday at 7:30 to plan the week": call(
        "add_reminder", {"text": "plan the week", "when": "every monday at 7:30"}
    ),
    "remind me at 6pm to call mum": call("add_reminder", {"text": "call mum", "when": "at 6pm"}),
    "note that the wifi code is 1234": call("add_note", {"text": "the wifi code is 1234"}, 0.85),
    "what's on this week": call("list_events", {"range": "this week"}, 0.8),
    "maybe show my week?": call("list_events", {"range": "this week"}, 0.35),
    "how much on groceries this week": call(
        "expense_summary", {"period": "week", "category": "groceries"}, 0.8
    ),
    "delete the dentist": call("delete_event", {"id": "e-7f3a"}, 0.99),
    "blah blah": {"type": "text", "function_calls": [], "confidence": 0.1},
    "remind me tomorrow at 8 to call the plumber": call(  # Needle-style names, as on the Pi
        "create_reminder", {"message": "call the plumber", "date_time_human": "tomorrow at 8"}
    ),
    "Remind me every Monday at 7:30 to put out the recycling": call(  # Pi run 2 dropped "every"
        "create_reminder", {"message": "put out the recycling", "date_time_human": "Monday at 7:30"}
    ),
    "how much this month?": {"type": "text", "function_calls": [], "confidence": 0.05},
    "search the web for systembolaget hours": call(
        "web_search", {"query": "systembolaget hours"}, 0.95
    ),
    "when is my next dentist appointment": call(
        "ask_assistant", {"question": "When is my next dentist appointment"}, 0.6
    ),
    "any news today": call("get_briefing", {"part": "news"}, 0.8),
    "unsure expense": call("log_expense", {"amount": 5, "category": "other"}, 0.05),
    "wipe my calendar": call("delete_event", {"id": "e-7f3a"}, 0.99),
    "lunch tomorrow, actually not": call(
        "add_event", {"title": "lunch", "when": "tomorrow"}, 0.9, validation={"negation": True}
    ),
    "don't add lunch tomorrow": call(
        "add_event", {"title": "lunch", "when": "tomorrow"}, 0.9, validation={"negation": True}
    ),
}


class FakeAgent:
    def __init__(self):
        self.seen: list[str] = []

    def complete(self, text: str) -> dict:
        self.seen.append(text)
        return SCRIPT[text]


@pytest.fixture
def agent():
    return FakeAgent()


@pytest.fixture
def api(data_dir, agent):
    needle = NeedleRouter(loader=lambda: agent)
    with make_client(ollama_up, needle=needle, data_dir=data_dir, clock=lambda: NOW) as c:
        needle.load()  # load synchronously for the test
        yield c


def files(data_dir) -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(data_dir.glob("*.md"))}


def send(api, text):
    resp = api.post("/api/command", json={"text": text})
    assert resp.status_code == 200, resp.text
    return resp.json()


# --- cards: nothing is written until the user confirms --------------------------------------


def test_event_card_resolves_the_date_and_writes_nothing(api, data_dir):
    before = files(data_dir)
    body = send(api, "dentist tomorrow at 9 at Odenplan")
    (card,) = body["items"]
    assert card["type"] == "card" and card["tool"] == "add_event"
    assert card["event"] == {
        "date": "2026-10-31",
        "all_day": False,
        "start": "09:00:00",
        "end": None,
        "title": "Dentist",
        "place": "Odenplan",
    }
    assert card["question"] == "Add “Dentist” on Sat 31 Oct at 09:00?"
    assert files(data_dir) == before


def test_confirm_saves_the_edited_fields_through_the_normal_path(api, data_dir):
    body = send(api, "dentist tomorrow at 9 at Odenplan")
    edited = {"date": "2026-11-02", "start": "10:30", "title": "Dentist (moved)", "place": ""}
    saved = api.post(
        "/api/command/confirm",
        json={"command_id": body["id"], "tool": "add_event", "event": edited},
    ).json()
    assert saved["type"] == "saved" and saved["entry_id"].startswith("e-")
    line = f"- {saved['entry_id']} | 2026-11-02 | 10:30 | Dentist (moved) |"
    assert line in files(data_dir)["calendar.md"].splitlines()


def test_confirm_uses_the_same_validation_as_the_forms(api, data_dir):
    body = send(api, "dentist tomorrow at 9 at Odenplan")
    bad = {"date": "2026-11-02", "start": "10:30", "end": "09:00", "title": "X"}
    resp = api.post(
        "/api/command/confirm", json={"command_id": body["id"], "tool": "add_event", "event": bad}
    )
    assert resp.status_code == 422 and "after start" in resp.text


def test_a_card_can_only_be_used_once_and_only_for_its_own_tool(api):
    body = send(api, "I spent 240 on groceries at ICA")
    expense = {"date": "2026-10-30", "amount": "240", "category": "groceries", "note": "ICA"}
    wrong_tool = api.post(
        "/api/command/confirm",
        json={"command_id": body["id"], "tool": "add_note", "note": {"text": "sneaky"}},
    )
    assert wrong_tool.status_code == 422
    ok = {"command_id": body["id"], "tool": "log_expense", "expense": expense}
    assert api.post("/api/command/confirm", json=ok).status_code == 200
    assert api.post("/api/command/confirm", json=ok).status_code == 422
    unknown = {**ok, "command_id": "c-00000000"}
    assert api.post("/api/command/confirm", json=unknown).status_code == 422


def test_expense_card_and_unknown_category(api):
    (card,) = send(api, "I spent 240 on groceries at ICA")["items"]
    assert card["expense"] == {
        "date": "2026-10-30",
        "amount": "240.00",
        "category": "groceries",
        "note": "ICA",
    }
    assert card["question"] == "Log 240 SEK, groceries, today?"
    (card,) = send(api, "I spent 50 on gadgets")["items"]
    assert card["expense"]["category"] == ""
    assert "'gadgets' is not one of your categories" in card["warnings"][0]


def test_reminder_cards(api):
    (weekly,) = send(api, "remind me every monday at 7:30 to plan the week")["items"]
    assert weekly["reminder"] == {
        "kind": "weekly",
        "date": None,
        "weekday": 0,
        "time": "07:30:00",
        "text": "plan the week",
    }
    assert weekly["question"] == "Remind you to “plan the week” every Monday at 07:30?"
    (once,) = send(api, "remind me at 6pm to call mum")["items"]
    assert once["reminder"]["date"] == "2026-10-30"  # 18:00 is still ahead today
    assert once["reminder"]["time"] == "18:00:00"


# --- refusals: nothing happens, no delete is reachable --------------------------------------


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("blah blah", "no_call"),
        ("unsure expense", "low_confidence"),
        ("lunch tomorrow, actually not", "negation"),
        ("wipe my calendar", "unknown_tool"),
        ("don't add lunch tomorrow", "negation"),
        ("delete the zebra", "change_failed"),  # nothing by that name
        ("delete", "edit_or_delete"),  # no shape to read
    ],
)
def test_refused_commands_write_nothing(api, data_dir, text, reason):
    before = files(data_dir)
    (item,) = send(api, text)["items"]
    assert item["type"] == "refusal" and item["reason"] == reason
    assert files(data_dir) == before


def test_needle_style_answers_become_elsa_cards(api):
    (card,) = send(api, "remind me tomorrow at 8 to call the plumber")["items"]
    assert card["type"] == "card" and card["tool"] == "add_reminder"
    assert card["reminder"]["text"] == "call the plumber"
    assert card["reminder"]["date"] == "2026-10-31" and card["reminder"]["time"] == "08:00:00"


def test_dropped_every_is_put_back_so_the_reminder_stays_weekly(api):
    (card,) = send(api, "Remind me every Monday at 7:30 to put out the recycling")["items"]
    assert card["reminder"]["kind"] == "weekly" and card["reminder"]["weekday"] == 0
    assert card["question"] == "Remind you to “put out the recycling” every Monday at 07:30?"


def test_edit_delete_and_negation_never_reach_needle(api, agent):
    assert send(api, "delete the dentist")["items"][0]["type"] == "card"  # read in code
    assert send(api, "move the dentist to 11")["items"][0]["type"] == "card"
    assert send(api, "don't add lunch tomorrow")["items"][0]["type"] == "refusal"
    assert agent.seen == []


def test_no_delete_or_edit_is_reachable_from_chat(api, data_dir):
    body = send(api, "delete the dentist")
    before = files(data_dir)
    for tool in ("delete_event", "update_event", "delete_expense"):
        resp = api.post(
            "/api/command/confirm", json={"command_id": body["id"], "tool": tool, "read_args": {}}
        )
        assert resp.status_code == 422
    assert files(data_dir) == before
    assert "e-7f3a" in before["calendar.md"]


# --- automatic actions ---------------------------------------------------------------------


def test_confident_note_saves_itself(api, data_dir):
    (item,) = send(api, "note that the wifi code is 1234")["items"]
    assert item["type"] == "saved" and item["tool"] == "add_note"
    assert (
        f"{item['entry_id']} | 2026-10-30 14:05 | the wifi code is 1234"
        in files(data_dir)["notes.md"]
    )


def test_confident_reads_answer_inline(api):
    (item,) = send(api, "what's on this week")["items"]
    assert item["type"] == "result" and item["title"] == "This week"
    own = [e for e in item["events"] if e["source"] != "reminder"]
    assert [e["title"] for e in own] == [
        "Lunch with team",
        "Dentist",
        "Padel with Ali",
        "Halloween",
    ]
    assert any(
        e["title"].startswith("⏰ ") for e in item["events"]
    )  # reminders are in the calendar
    (item,) = send(api, "how much on groceries this week")["items"]
    assert item["title"] == "Spent on groceries this week"
    assert item["summary"]["total"] == "329.50"


def test_unsure_read_asks_first_then_runs_on_confirm(api):
    body = send(api, "maybe show my week?")
    (card,) = body["items"]
    assert card["type"] == "card" and card["read_args"] == {"range": "this week"}
    result = api.post(
        "/api/command/confirm",
        json={"command_id": body["id"], "tool": "list_events", "read_args": card["read_args"]},
    ).json()
    assert (
        result["type"] == "result"
        and len([e for e in result["events"] if e["source"] != "reminder"]) == 4
    )


# --- plumbing ------------------------------------------------------------------------------


def test_every_command_and_confirmation_is_logged(api):
    body = send(api, "I spent 240 on groceries at ICA")
    expense = {"date": "2026-10-30", "amount": "240", "category": "groceries", "note": ""}
    api.post(
        "/api/command/confirm",
        json={"command_id": body["id"], "tool": "log_expense", "expense": expense},
    )
    send(api, "blah blah")
    log = api.get("/api/command/log").json()
    assert [r["kind"] for r in log] == ["command", "confirm", "command"]
    assert log[2]["text"] == "I spent 240 on groceries at ICA"
    assert log[2]["trace"]["decisions"][0]["action"] == "card"
    assert log[0]["trace"]["decisions"][0]["reason"] == "no_call"
    assert log[1]["entry_id"].startswith("x-")


def test_trace_of_a_guarded_sentence(api):
    trace = send(api, "delete")["trace"]
    assert trace["guard"] == "edit_or_delete" and trace["needle_calls"] == []
    assert trace["decisions"][0]["action"] == "refuse"


def test_trace_keeps_needles_names_and_the_words_put_back(api):
    trace = send(api, "Remind me every Monday at 7:30 to put out the recycling")["trace"]
    assert trace["guard"] is None
    assert trace["needle_calls"] == [
        {"name": "create_reminder",
         "arguments": {"message": "put out the recycling", "date_time_human": "Monday at 7:30"}}
    ]  # fmt: skip
    assert trace["decisions"][0]["tool"] == "add_reminder"
    assert trace["fixes"] == [
        {"tool": "add_reminder", "arg": "when", "before": "Monday at 7:30",
         "after": "every Monday at 7:30"}
    ]  # fmt: skip
    assert trace["policy"]["refuse_below"] == 0.1


def test_cancel_closes_the_card(api):
    body = send(api, "I spent 240 on groceries at ICA")
    cancel = {"command_id": body["id"], "tool": "log_expense"}
    assert api.post("/api/command/cancel", json=cancel).status_code == 204
    expense = {"date": "2026-10-30", "amount": "240", "category": "groceries", "note": ""}
    resp = api.post("/api/command/confirm", json={**cancel, "expense": expense})
    assert resp.status_code == 422


def test_chat_unavailable_when_needle_is_not_loaded(data_dir):
    needle = NeedleRouter(enabled=False)
    with make_client(ollama_up, needle=needle, data_dir=data_dir, clock=lambda: NOW) as c:
        resp = c.post("/api/command", json={"text": "dentist tomorrow at 9"})
        hello = c.post("/api/command", json={"text": "hello"})  # the guide: read in code
    assert hello.status_code == 200
    assert resp.status_code == 503 and "pages still work" in resp.json()["detail"]


def test_empty_command_rejected(api):
    assert api.post("/api/command", json={"text": ""}).status_code == 422


def test_date_warnings_reach_the_card(api):
    # (not "Dinner": a meal goes to the food plan, not the calendar)
    SCRIPT["party sometime"] = call("add_event", {"title": "Party", "when": "sometime"})
    (card,) = send(api, "party sometime")["items"]
    assert card["event"]["date"] is None
    assert any("Pick a date" in w for w in card["warnings"])


# --- Phase 5: questions, web search, briefing -------------------------------------------------


def test_a_question_needle_cannot_route_goes_to_qwen(api):
    body = send(api, "how much this month?")
    (item,) = body["items"]
    assert item == {
        **item,
        "type": "result",
        "tool": "ask_assistant",
        "ask": "how much this month?",
    }
    assert body["trace"]["decisions"][0]["reason"] == "question_fallback"


def test_a_statement_needle_cannot_route_is_still_refused(api):
    (item,) = send(api, "blah blah")["items"]
    assert item["type"] == "refusal"


def test_ask_assistant_hands_the_question_to_the_chat_stream(api):
    (item,) = send(api, "when is my next dentist appointment")["items"]
    assert item["type"] == "result" and item["ask"] == "When is my next dentist appointment"


def test_web_search_always_shows_the_query_first(api, data_dir):
    body = send(api, "search the web for systembolaget hours")
    (card,) = body["items"]
    assert card["type"] == "card" and card["tool"] == "web_search"  # even at 0.95
    assert card["question"].startswith("Search the web for “systembolaget hours”?")
    out = api.post("/api/command/confirm", json={"command_id": body["id"], "tool": "web_search",
                                                 "read_args": card["read_args"]})  # fmt: skip
    assert out.json() == {**out.json(), "type": "result", "search": "systembolaget hours"}


def test_news_from_chat_before_the_first_fetch(api):
    (item,) = send(api, "any news today")["items"]
    assert item["tool"] == "get_briefing" and item["title"] == "News"
    assert item["message"] == "No news yet; headlines are fetched every hour."
