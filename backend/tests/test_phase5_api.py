"""Phase 5 gate, backend part: chat over my data, briefing, news, dinner, Perplexity and the
key's secrecy. Every outside service is the fake in tests/fake_http.py."""

import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from tests.conftest import make_client
from tests.fake_http import FakeWorld

NOW = datetime(2026, 10, 30, 6, 0, tzinfo=ZoneInfo("Europe/Stockholm"))  # Friday morning
KEY = "pplx-SECRET-abcdefgh1234"


@pytest.fixture
def world():
    return FakeWorld()


@pytest.fixture
def api(world, data_dir):
    with make_client(world, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def logs_text(data_dir) -> str:
    return "".join(p.read_text("utf-8") for p in (data_dir / "logs").glob("*.jsonl"))


# --- chat -----------------------------------------------------------------------------------


def test_chat_streams_the_answer_and_sends_computed_facts(api, world, data_dir):
    with api.stream("POST", "/api/chat", json={"question": "How much this month?"}) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/plain")
        pieces = list(resp.iter_text())
    assert "".join(pieces) == "You spent 2544.80 SEK this month."
    sent = world.last_json("11434")
    assert sent["stream"] is True and sent["options"]["num_ctx"] == 2048
    facts = sent["messages"][0]["content"]
    assert "total 2544.80 SEK" in facts  # the sum was done by code, not by Qwen
    assert "Dentist at Odenplan" in facts and "Wi-Fi password" in facts
    assert sent["messages"][1] == {"role": "user", "content": "How much this month?"}
    (entry,) = [json.loads(line) for line in (data_dir / "logs" / "chat.jsonl").open()]
    assert entry["answer"] == "You spent 2544.80 SEK this month."
    assert entry["first_token_ms"] is not None and entry["error"] is None


@pytest.mark.parametrize(
    ("state", "text"),
    [("down", "Ollama is not running"), ("missing", "ollama pull qwen2.5:0.5b")],
)
def test_chat_says_clearly_when_qwen_is_unavailable(api, world, state, text):
    world.ollama = state
    resp = api.post("/api/chat", json={"question": "How much this month?"})
    assert resp.status_code == 503 and text in resp.json()["detail"]


def test_chat_rejects_empty_questions(api):
    assert api.post("/api/chat", json={"question": ""}).status_code == 422


# --- news, briefing, dinner -----------------------------------------------------------------


def test_briefing_with_qwen(api, world):
    world.answers = [
        "Good morning! A grey but dry day in Stockholm.",
        "You see the Dentist at Odenplan at 9:00, then Padel with Ali at 18:30.",
        # leaves out the plants and the dinner, so code writes this part
        "Pay the electricity bill and put out the recycling at 07:30.",
    ]
    b = api.post("/api/briefing/refresh").json()
    assert b["date"] == "2026-10-30" and b["summary_by"] == "qwen"
    weather, plans, rest = b["parts"]
    assert weather == {"name": "weather", "by": "qwen",
                       "text": "Good morning! A grey but dry day in Stockholm."}  # fmt: skip
    assert plans["by"] == "qwen" and plans["text"].startswith("You see the Dentist")
    assert rest["by"] == "code" and rest["text"].startswith(
        "Remember: Reminder, still open from Thu 29 Oct: Pay the electricity bill; "
        "07:30 Reminder: Put out the recycling; 08:00 Reminder: Water the plants."
    )
    assert rest["text"].endswith(f"Tonight: {tonight(api)}.")
    assert any("Qwen left out Water the plants" in e for e in b["errors"])
    assert b["summary"] == " ".join(p["text"] for p in b["parts"])
    # asked one part at a time: the weather alone, then only today's appointments
    asked = [json.loads(r.content)["messages"][0]["content"] for r in world.requests
             if r.url.path == "/api/chat"]  # fmt: skip
    assert len(asked) == 3
    assert "Weather forecast for today:" in asked[0] and "Dentist" not in asked[0]
    assert "Dentist" in asked[1] and "Padel" in asked[1] and "Halloween" not in asked[1]
    assert "Water the plants" in asked[2] and "Dentist" not in asked[2]
    # Every event and open reminder of today, in time order, written by code. Today only:
    # tomorrow's Halloween party is not in it.
    assert b["agenda"] == [
        "Reminder, still open from Thu 29 Oct: Pay the electricity bill",
        "07:30 Reminder: Put out the recycling",
        "08:00 Reminder: Water the plants",
        "09:00 Dentist, at Odenplan",
        "18:30 Padel with Ali, at Kungsholmen",
    ]
    assert not any("Halloween" in line for line in b["agenda"])
    assert b["dinner"]["idea"] == tonight(api)  # from the week plan in food.md
    titles = [n["title"] for n in b["news"]]
    # round-robin over the feeds in preferences.md order
    assert titles[:4] == ["news story one", "world story one", "technology story one",
                          "news story two"]  # fmt: skip
    assert "No link" not in titles and len(b["news"]) == 5
    assert api.get("/api/briefing/today").json() == b
    dash = api.get("/api/dashboard").json()
    assert dash["briefing"]["summary"] == b["summary"] and len(dash["news"]["items"]) == 6


def test_no_reminders_means_qwen_is_not_asked_to_invent_one(api, world):
    import asyncio

    from app.services.briefing import Dinner

    world.answers = ["Good morning! Dry."] * 3
    dinner = Dinner(idea="Chicken biryani", line="Tonight: Chicken biryani.")
    parts = asyncio.run(api.app.state.briefing._write_parts(None, [], [], dinner, []))
    rest = next(p for p in parts if p.name == "reminders")
    assert rest.by == "code" and rest.text == "Tonight: Chicken biryani."
    asked = [r for r in world.requests if r.url.path == "/api/chat"]
    assert len(asked) == 1  # the weather only; no plans, no reminders, nothing to invent


def test_a_part_must_keep_the_title_and_the_time():
    from datetime import time

    from app.services.briefing import Item, mentions

    meeting = Item((), "12:20 Meeting with the teacher Sara", "Meeting with the teacher Sara",
                   time(12, 20))  # fmt: skip
    assert mentions("At 12:20 you have a meeting with the teacher Sara.", meeting)
    assert not mentions("At noon you have a meeting with the teacher Sara.", meeting)
    assert not mentions("At 12:20 you meet Sara.", meeting)
    early = meeting._replace(at=time(9, 15))
    assert mentions("Meeting with the teacher Sara at 9:15 AM.", early)


def test_briefing_without_qwen_or_internet_still_exists(api, world):
    world.ollama, world.feeds_down = "down", True
    b = api.post("/api/briefing/refresh").json()
    assert b["summary_by"] == "code" and b["summary"].startswith("Good morning! No weather yet.")
    assert b["news"] == [] and b["dinner"]["idea"] == tonight(api)
    assert any("Summary written without Qwen" in e for e in b["errors"])
    assert any(e.startswith("News unavailable") for e in b["errors"])


def test_no_briefing_yet_is_a_404(api):
    assert api.get("/api/briefing/today").status_code == 404
    assert api.get("/api/dashboard").json()["briefing"] is None


def test_dinner_comes_from_the_week_plan_and_changes_it(api):
    # The dinner ideas become dinner foods, and the briefing plans the week (FOOD.md)
    first = api.post("/api/briefing/refresh").json()["dinner"]["idea"]
    seen = [first] + [api.get("/api/dinner/suggest").json()["idea"] for _ in range(4)]
    dinners = {f["name"] for f in api.get("/api/food").json()["foods"] if "dinner" in f["meals"]}
    assert set(seen) <= dinners and len(set(seen)) > 2
    assert all(a != b for a, b in zip(seen, seen[1:], strict=False))
    assert api.get("/api/briefing/today").json()["dinner"]["idea"] == seen[-1] == tonight(api)


def tonight(api) -> str:
    food = api.get("/api/food").json()
    names = {f["id"]: f["name"] for f in food["foods"]}
    today = next(d for d in food["week"]["days"] if d["date"] == NOW.date().isoformat())
    return names[today["dinner"]]


# --- Perplexity and the key -----------------------------------------------------------------


def test_key_is_stored_but_never_returned(api, data_dir):
    assert api.get("/api/settings").json()["perplexity"] == {"set": False, "last4": None}
    put = api.put("/api/settings/perplexity-key", json={"key": f"  {KEY}  "})
    assert put.json() == {"set": True, "last4": "1234"}
    responses = [put, api.get("/api/settings"), api.post("/api/settings/perplexity-key/test")]
    for r in responses:
        assert KEY not in r.text and "SECRET" not in r.text
    assert json.loads((data_dir / "secrets.json").read_text())["perplexity_api_key"] == KEY
    if sys.platform != "win32":
        assert oct(os.stat(data_dir / "secrets.json").st_mode & 0o777) == "0o600"
    assert api.delete("/api/settings/perplexity-key").status_code == 204
    assert api.get("/api/settings").json()["perplexity"]["set"] is False


@pytest.mark.parametrize("bad", ["short", "has space inside", "x" * 201])
def test_bad_keys_are_rejected(api, bad):
    assert api.put("/api/settings/perplexity-key", json={"key": bad}).status_code == 422


def test_search_sends_the_key_only_to_perplexity(api, world, data_dir):
    api.put("/api/settings/perplexity-key", json={"key": KEY})
    r = api.post("/api/search", json={"query": "Systembolaget Odenplan opening hours"})
    assert r.status_code == 200
    assert r.json() == {
        "query": "Systembolaget Odenplan opening hours",
        "answer": "Open 10-19 on weekdays.",
        "sources": [{"title": "Systembolaget Odenplan", "url": "https://www.systembolaget.se/x"}],
    }
    auth = [r.headers.get("authorization") for r in world.requests]
    assert auth.count(f"Bearer {KEY}") == 1  # one request, to Perplexity only
    assert all(
        "perplexity.ai" in str(r.url) for r in world.requests if r.headers.get("authorization")
    )
    assert KEY not in logs_text(data_dir)


@pytest.mark.parametrize(
    ("state", "status", "text"),
    [
        ("no_key", 400, "Add a Perplexity key on the Settings page."),
        ("bad_key", 400, "Perplexity rejected the key"),
        ("offline", 503, "No internet"),
        ("rate_limited", 429, "try again in a minute"),
        ("bad_request", 502, "(400): Invalid model 'sonar-x'. Permitted models: sonar"),
    ],
)
def test_search_errors_are_clear(api, world, data_dir, state, status, text):
    if state != "no_key":
        api.put("/api/settings/perplexity-key", json={"key": KEY})
        world.perplexity = state
    r = api.post("/api/search", json={"query": "anything"})
    assert r.status_code == status and text in r.json()["detail"]
    assert KEY not in r.text and KEY not in logs_text(data_dir)
    test = api.post("/api/settings/perplexity-key/test").json()
    assert test["ok"] is False and text in test["message"]


def test_backup_keeps_secrets_private(api, data_dir, tmp_path):
    from app.jobs.backup import run_backup

    api.put("/api/settings/perplexity-key", json={"key": KEY})
    target = run_backup(data_dir, tmp_path / "backups", 14, NOW)
    copied = target / "secrets.json"
    assert copied.exists()
    if sys.platform != "win32":
        assert oct(os.stat(copied).st_mode & 0o777) == "0o600"


def test_search_answers_lose_markdown_and_citation_numbers():
    from app.integrations.perplexity import plain

    assert (
        plain("The capital of Sweden is **Stockholm**.[1]") == "The capital of Sweden is Stockholm."
    )
    assert plain("## Hours\nOpen __10-19__ [2][3] on weekdays.") == "Hours\nOpen 10-19 on weekdays."
