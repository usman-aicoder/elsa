"""The optional frontier model: key never returned, off until switched on, proposes only."""

import json
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.ai.needle_router import NeedleRouter
from tests.conftest import make_client, ollama_up

NOW = datetime(2026, 10, 30, 14, 5, tzinfo=ZoneInfo("Europe/Stockholm"))
KEY = "sk-ant-secret-key-1234567890"
BASE = "/api/settings/frontier"


class Provider:
    """Stands in for Anthropic / OpenAI, and records what was sent."""

    def __init__(self):
        self.calls: list[httpx.Request] = []
        self.reply = httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}]})
        self.queue: list[httpx.Response] = []  # answered first, one each, before `reply`

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if "anthropic.com" in request.url.host or "openai.com" in request.url.host:
            self.calls.append(request)
            return self.queue.pop(0) if self.queue else self.reply
        return ollama_up(request)


class Agent:
    def __init__(self):
        self.seen: list[str] = []

    def complete(self, text: str) -> dict:
        self.seen.append(text)
        return {"type": "text", "function_calls": [], "confidence": 0.0}


@pytest.fixture
def provider():
    return Provider()


@pytest.fixture
def agent():
    return Agent()


@pytest.fixture
def api(data_dir, provider, agent):
    needle = NeedleRouter(loader=lambda: agent)
    with make_client(provider, needle=needle, data_dir=data_dir, clock=lambda: NOW) as c:
        needle.load()
        yield c


def switch_on(api, commands=True, answers=False, provider="anthropic", model="claude-haiku-5-5"):
    resp = api.put(BASE, json={"provider": provider, "model": model, "key": KEY,
                               "commands": commands, "answers": answers})  # fmt: skip
    assert resp.status_code == 200, resp.text
    return resp.json()


def tool_use(name, args):
    return httpx.Response(
        200, json={"content": [{"type": "tool_use", "name": name, "input": args}]}
    )


def test_off_by_default_and_the_key_never_comes_back(api, data_dir):
    status = api.get(BASE).json()
    assert status["key_set"] is False and status["commands"] is False and status["answers"] is False
    saved = switch_on(api)
    assert saved["key_set"] is True and saved["key_last4"].endswith("7890")
    assert KEY not in json.dumps(saved) and KEY not in api.get(BASE).text
    assert KEY in (data_dir / "secrets.json").read_text("utf-8")  # kept on the Pi only


def test_it_cannot_be_switched_on_without_a_key(api):
    resp = api.put(BASE, json={"provider": "anthropic", "model": "claude-haiku-5-5",
                               "commands": True, "answers": False})  # fmt: skip
    assert resp.status_code == 400
    assert api.put(BASE, json={"provider": "x", "model": "m1", "key": KEY}).status_code == 422


def test_without_the_switch_needle_reads_and_nothing_is_sent(api, provider, agent):
    switch_on(api, commands=False)
    api.post("/api/command", json={"text": "blah blah"})
    assert agent.seen == ["blah blah"] and provider.calls == []


def test_commands_go_to_the_frontier_model_and_still_become_a_card(api, provider, agent, data_dir):
    switch_on(api)
    provider.reply = tool_use("log_expense", {"amount": 240, "category": "groceries"})
    before = (data_dir / "expenses.md").read_text("utf-8")
    resp = api.post("/api/command", json={"text": "I spent 240 on groceries"}).json()
    (card,) = resp["items"]
    assert card["type"] == "card" and card["tool"] == "log_expense"
    assert card["expense"]["amount"] == "240.00"
    assert (data_dir / "expenses.md").read_text("utf-8") == before  # proposes only
    assert agent.seen == []  # Needle was not asked
    (call,) = provider.calls
    assert call.headers["x-api-key"] == KEY
    sent = json.loads(call.content)
    assert sent["model"] == "claude-haiku-5-5" and {t["name"] for t in sent["tools"]} >= {
        "add_event"
    }


def test_a_notes_card_is_still_shown_not_saved_silently(api, provider, data_dir):
    switch_on(api)
    provider.reply = tool_use("add_note", {"text": "the wifi code is 1234"})
    (item,) = api.post("/api/command", json={"text": "note the wifi code is 1234"}).json()["items"]
    assert item["type"] == "card"


def test_openai_shape_is_read_too(api, provider):
    switch_on(api, provider="openai", model="gpt-4.1-mini")
    provider.reply = httpx.Response(
        200,
        json={
            "choices": [
                {
                    "message": {
                        "tool_calls": [
                            {"function": {"name": "list_events", "arguments": '{"range": "today"}'}}
                        ]
                    }
                }
            ]
        },
    )
    (item,) = api.post("/api/command", json={"text": "zzz plans for today zzz"}).json()["items"]
    assert item["type"] == "result" and item["tool"] == "list_events"
    (call,) = provider.calls
    assert call.headers["authorization"] == f"Bearer {KEY}"


def test_a_model_that_refuses_tools_while_reasoning_is_asked_again_with_it_off(api, provider):
    switch_on(api, provider="openai", model="gpt-6-luna")
    message = (
        "On this model, function tools conflict with the default 'reasoning_effort' in Chat "
        "Completions. To disable reasoning in Chat, set 'reasoning_effort' to 'none'."
    )
    call = {"name": "ask_assistant", "arguments": '{"question": "Expenses in october"}'}
    ok = {"choices": [{"message": {"tool_calls": [{"function": call}]}}]}
    provider.queue = [httpx.Response(400, json={"error": {"message": message}})]
    provider.reply = httpx.Response(200, json=ok)
    (item,) = api.post("/api/command", json={"text": "Expenses in october"}).json()["items"]
    assert item["type"] == "result" and item["tool"] == "ask_assistant"
    first, second = (json.loads(c.content) for c in provider.calls)
    assert "reasoning_effort" not in first and second["reasoning_effort"] == "none"
    api.post("/api/command", json={"text": "Expenses in october"})
    assert json.loads(provider.calls[-1].content)["reasoning_effort"] == "none"  # remembered


def test_a_failing_frontier_model_is_shown_not_hidden_by_needle(api, provider, agent):
    switch_on(api)
    provider.reply = httpx.Response(401, json={"error": {"message": "key expired"}})
    (item,) = api.post("/api/command", json={"text": "blah blah"}).json()["items"]
    assert item["type"] == "refusal" and "key expired" in item["message"]
    assert agent.seen == []  # Needle was not asked in its place


def test_a_failing_frontier_answer_is_shown_not_given_by_qwen(api, provider):
    switch_on(api, commands=False, answers=True)
    provider.reply = httpx.Response(401, json={"error": {"message": "key expired"}})
    resp = api.post("/api/chat", json={"question": "what is my next appointment?"})
    assert resp.status_code == 503 and "key expired" in resp.json()["detail"]


def test_switched_off_the_local_models_are_used_again(api, provider, agent):
    switch_on(api)
    switch_on(api, commands=False, answers=False)
    api.post("/api/command", json={"text": "blah blah"})
    assert agent.seen == ["blah blah"] and provider.calls == []


def test_answers_come_from_the_frontier_model_when_asked_for(api, provider):
    switch_on(api, commands=False, answers=True)
    provider.reply = httpx.Response(200, json={"content": [{"type": "text", "text": "Dentist."}]})
    resp = api.post("/api/chat", json={"question": "what is my next appointment?"})
    assert resp.text == "Dentist."
    sent = json.loads(provider.calls[0].content)
    assert "FACTS" in sent["system"] and sent["messages"][0]["role"] == "user"


def test_the_test_button_reports_the_providers_complaint_without_the_key(api, provider):
    switch_on(api)
    provider.reply = httpx.Response(404, json={"error": {"message": "model: nope not found"}})
    out = api.post(f"{BASE}/test").json()
    assert out["ok"] is False and "not found" in out["message"] and KEY not in out["message"]
    provider.reply = httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}]})
    assert api.post(f"{BASE}/test").json()["ok"] is True


def test_removing_it_forgets_the_key_and_the_choices(api, data_dir):
    switch_on(api)
    assert api.delete(BASE).status_code == 204
    assert api.get(BASE).json()["key_set"] is False
    assert KEY not in (data_dir / "secrets.json").read_text("utf-8")


# --- a second look at what a model chose (app.ai.crosscheck) ------------------------------------

JUDGED = "adjust the plumber thing"  # an edit word the code rules do not read


def verdict(fits, ask=""):
    text = json.dumps({"fits": fits, "ask": ask})
    return httpx.Response(200, json={"content": [{"type": "text", "text": text}]})


def test_a_choice_that_contradicts_the_sentence_is_judged_and_replaced_by_a_question(
    api, provider, data_dir
):
    switch_on(api)
    before = (data_dir / "notes.md").read_text("utf-8") if (data_dir / "notes.md").exists() else ""
    provider.queue = [
        tool_use("add_note", {"text": JUDGED}),
        verdict(False, "Which plumber appointment do you want to adjust?"),
    ]
    (item,) = api.post("/api/command", json={"text": JUDGED}).json()["items"]
    assert item["type"] == "refusal" and item["reason"] == "unsure"
    assert item["message"] == "Which plumber appointment do you want to adjust?"
    assert len(provider.calls) == 2  # the choice, then the second opinion
    after = (data_dir / "notes.md").read_text("utf-8") if (data_dir / "notes.md").exists() else ""
    assert after == before  # nothing was saved


def test_a_choice_the_model_says_fits_is_kept(api, provider):
    switch_on(api)
    provider.queue = [tool_use("add_note", {"text": JUDGED}), verdict(True)]
    (item,) = api.post("/api/command", json={"text": JUDGED}).json()["items"]
    assert item["type"] == "card" and item["tool"] == "add_note"


def test_when_the_second_opinion_fails_the_person_is_asked_not_guessed_for(api, provider):
    switch_on(api)
    provider.queue = [
        tool_use("add_note", {"text": JUDGED}),
        httpx.Response(401, json={"error": {"message": "key expired"}}),
    ]
    (item,) = api.post("/api/command", json={"text": JUDGED}).json()["items"]
    assert item["type"] == "refusal" and item["reason"] == "unsure"
    assert "what you want to change" in item["message"]


def test_an_ordinary_sentence_costs_no_second_call(api, provider):
    switch_on(api)
    provider.reply = tool_use("log_expense", {"amount": 240, "category": "groceries"})
    api.post("/api/command", json={"text": "I spent 240 on groceries"})
    assert len(provider.calls) == 1


def test_doubt_rules():
    from app.ai.crosscheck import doubt
    from app.ai.decision import Decision

    note = [Decision("card", "add_note", {"text": "x"}, 0.65, "ok")]
    read = [Decision("auto", "ask_assistant", {"question": "x"}, 0.65, "ok")]
    refuse = [Decision("refuse", None, {}, None, "no_call")]
    assert doubt("modify today dinner", read) == "edit"
    assert doubt("Can you adjust the plumber", note) == "edit"
    assert doubt("remind me to change the oil", note) is None  # not a change request
    assert doubt("dinner at mum's on Sunday", note) == "meal"
    assert doubt("note: dinner at mum's on Sunday", note) is None  # a note was asked for
    assert doubt("modify today dinner", refuse) is None  # already not acting
