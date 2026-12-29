"""Any day, week or month of the calendar and reminders, read in code (not by a model)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.ai import agenda_words, ranges
from tests.conftest import make_client, ollama_up

NOW = datetime(2026, 10, 30, 14, 5, tzinfo=ZoneInfo("Europe/Stockholm"))  # Friday
TODAY = date(2026, 12, 24)  # a Thursday


@pytest.mark.parametrize(
    ("text", "start", "end"),
    [
        ("events today", "2026-12-24", "2026-12-24"),
        ("what is on tomorrow", "2026-12-25", "2026-12-25"),
        ("this week", "2026-12-21", "2026-12-27"),
        ("next week", "2026-12-28", "2027-01-03"),
        ("last week", "2026-12-14", "2026-12-20"),
        ("next month", "2027-01-01", "2027-01-31"),
        ("this month", "2026-12-01", "2026-12-31"),
        ("events in october", "2026-10-01", "2026-10-31"),  # the closest october: last one
        ("what Januray events", "2027-01-01", "2027-01-31"),  # typo
        ("january 2028", "2028-01-01", "2028-01-31"),
        ("friday", "2026-12-25", "2026-12-25"),
        ("this thursday", "2026-12-24", "2026-12-24"),
        ("next thursday", "2026-12-31", "2026-12-31"),
        ("last monday", "2026-12-21", "2026-12-21"),
        ("on 5 jan", "2027-01-05", "2027-01-05"),
        ("on 2027-02-03", "2027-02-03", "2027-02-03"),
        ("from 10 to 16 feb", "2027-02-10", "2027-02-16"),
        ("10 jan to 15 jan", "2027-01-10", "2027-01-15"),
        ("the next 10 days", "2026-12-24", "2027-01-02"),
        ("this weekend", "2026-12-26", "2026-12-27"),
        ("in may", "2027-05-01", "2027-05-31"),
    ],
)
def test_the_days_a_phrase_means(text, start, end):
    span = ranges.parse(text, TODAY)
    assert span and (span.start.isoformat(), span.end.isoformat()) == (start, end)


@pytest.mark.parametrize("text", ["may I add this", "nothing about time", "ten past nine"])
def test_no_period_named_is_none(text):
    assert ranges.parse(text, TODAY) is None


@pytest.mark.parametrize(
    "text",
    [
        "dentist appointment tomorrow at 9",  # that adds an event
        "add padel on friday",
        "remind me on friday to call mum",
        "delete the dentist event on friday",
        "how much did I spend in october",  # money has its own reader
        "will it rain tomorrow",
        "what is in the news this week",
    ],
)
def test_only_questions_about_the_calendar_are_taken(text):
    assert agenda_words.parse(text, TODAY) is None


@pytest.mark.parametrize(
    "text",
    [
        "events in January",
        "reminders next week",
        "calendar friday",
        "January events",
        "my events on 5 feb",
    ],
)
def test_a_short_phrase_of_calendar_words_is_a_request_to_look(text):
    assert agenda_words.parse(text, TODAY) is not None


def test_reminders_only_events_only_or_both():
    d = agenda_words.parse("what reminders do I have next week?", TODAY)
    assert d and d.args["what"] == "reminders" and d.args["start"] == "2026-12-28"
    d = agenda_words.parse("any appointments in january?", TODAY)
    assert d and d.args["what"] == "events"
    d = agenda_words.parse("what's on in january?", TODAY)
    assert d and d.args["what"] == "both"
    d = agenda_words.parse("Check jan 2027 events from calendar", TODAY)
    assert d and d.args["label"] == "January 2027"


@pytest.fixture
def api(data_dir):
    with make_client(ollama_up, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def ask(api, text):
    resp = api.post("/api/command", json={"text": text})
    assert resp.status_code == 200, resp.text
    (item,) = resp.json()["items"]
    return item


def test_reminders_are_in_the_calendar_page_data(api):
    rows = api.get("/api/calendar?from=2026-11-02&to=2026-11-08").json()
    mine = [e for e in rows if e["source"] == "reminder"]
    titles = sorted({e["title"] for e in mine})
    assert titles == ["⏰ Plan the week", "⏰ Put out the recycling", "⏰ Water the plants"]
    plan = next(e for e in mine if "Plan the week" in e["title"])
    assert plan["date"] == "2026-11-02" and plan["start"] == "09:00:00"  # Monday 09:00


def test_reminders_for_any_month_in_chat(api):
    item = ask(api, "what reminders do I have in november?")
    assert item["type"] == "result" and item["title"] == "Reminders, November 2026"
    assert all(e["source"] == "reminder" for e in item["events"])
    assert [e["date"] for e in item["events"]].count("2026-11-02") >= 2  # Plan the week, plants
    assert {e["title"] for e in item["events"]} >= {"⏰ Plan the week", "⏰ Put out the recycling"}


def test_events_and_reminders_for_a_day(api):
    item = ask(api, "what is on 31 oct")
    titles = [e["title"] for e in item["events"]]
    assert "Halloween" in titles and "⏰ Call the plumber" in titles
    assert item["title"] == "Tomorrow"


def test_a_misspelled_month_and_calendar_still_work(api):
    item = ask(api, "What Novmber events from calnedar")
    assert item["type"] == "result" and item["title"] == "November 2026"


def test_a_long_period_is_cut_with_a_note(api):
    item = ask(api, "show my reminders for the next 300 days")
    assert len(item["events"]) == 60 and "first 60" in item["message"]
