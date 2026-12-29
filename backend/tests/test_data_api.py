from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from tests.conftest import make_client, ollama_up

NOW = datetime(2026, 10, 30, 14, 5, tzinfo=ZoneInfo("Europe/Stockholm"))


@pytest.fixture
def api(data_dir):
    with make_client(ollama_up, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def detail(resp) -> str:
    """All validation messages as one string, whatever shape FastAPI used."""
    d = resp.json()["detail"]
    return d if isinstance(d, str) else " | ".join(e["msg"] for e in d)


# --- calendar ------------------------------------------------------------------------


def test_event_round_trip(api, data_dir):
    new = {"date": "2026-11-03", "start": "08:15", "end": "09:00", "title": "Gym", "place": "SATS"}
    created = api.post("/api/calendar/events", json=new)
    assert created.status_code == 201
    event = created.json()
    assert event["id"].startswith("e-") and event["start"] == "08:15:00"
    line = f"- {event['id']} | 2026-11-03 | 08:15-09:00 | Gym | SATS"
    assert line in (data_dir / "calendar.md").read_text(encoding="utf-8").splitlines()

    changed = api.put(f"/api/calendar/events/{event['id']}", json={**new, "all_day": True})
    assert changed.json()["all_day"] is True and changed.json()["start"] is None
    week = api.get("/api/calendar", params={"from": "2026-11-02", "to": "2026-11-08"}).json()
    assert any(e["id"] == event["id"] and e["all_day"] for e in week)

    assert api.delete(f"/api/calendar/events/{event['id']}").status_code == 204
    assert event["id"] not in (data_dir / "calendar.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"date": "2026-11-03", "start": "08:00", "title": "  "}, "title is required"),
        ({"date": "2026-11-03", "start": "08:00", "title": "A | B"}, "must not contain '|'"),
        ({"date": "2026-02-30", "start": "08:00", "title": "X"}, "date"),
        ({"date": "2026-11-03", "title": "No time"}, "start time is required"),
        ({"date": "2026-11-03", "start": "10:00", "end": "09:00", "title": "X"}, "after start"),
        ({"date": "2026-11-03", "start": "08:00", "title": "x" * 101}, "at most 100"),
    ],
)
def test_event_rejected_with_clear_message(api, data_dir, body, message):
    before = (data_dir / "calendar.md").read_text(encoding="utf-8")
    resp = api.post("/api/calendar/events", json=body)
    assert resp.status_code == 422
    assert message in detail(resp)
    assert (data_dir / "calendar.md").read_text(encoding="utf-8") == before


def test_unknown_and_malformed_ids(api):
    assert api.delete("/api/calendar/events/e-ffff").status_code == 404
    assert "not found" in api.delete("/api/calendar/events/e-ffff").json()["detail"]
    assert api.delete("/api/calendar/events/x-a1b2").status_code == 422
    assert api.delete("/api/calendar/events/../../etc").status_code in (404, 422)


def test_unreadable_lines_survive_edits(api, data_dir):
    path = data_dir / "calendar.md"
    with path.open("a", encoding="utf-8") as f:
        f.write("- e-dead | 2026-02-30 | all-day | Keep me even though I'm broken |\n")
    api.delete("/api/calendar/events/e-7f3a")
    api.post("/api/calendar/events", json={"date": "2026-11-09", "all_day": True, "title": "New"})
    text = path.read_text(encoding="utf-8")
    assert "Keep me even though I'm broken" in text
    assert text.startswith("# Calendar\n")
    assert "e-7f3a" not in text


# --- reminders -----------------------------------------------------------------------


def test_reminder_kinds_and_validation(api):
    weekly = {"kind": "weekly", "weekday": 2, "time": "19:00", "text": "Choir"}
    assert api.post("/api/reminders", json=weekly).status_code == 201
    no_day = api.post("/api/reminders", json={**weekly, "weekday": None})
    assert no_day.status_code == 422 and "weekday is required" in detail(no_day)
    no_date = api.post("/api/reminders", json={"kind": "once", "text": "Hi"})
    assert "date is required" in detail(no_date)
    no_time = api.post("/api/reminders", json={"kind": "daily", "text": "Hi"})
    assert "time is required" in detail(no_time)
    texts = [r["text"] for r in api.get("/api/reminders").json()]
    assert "Choir" in texts and len(texts) == 7


def test_tick_reminder_done_and_undo(api, data_dir):
    today = api.get("/api/reminders/today").json()
    assert next(r for r in today if r["id"] == "r-12ab")["done"] is False

    resp = api.post("/api/reminders/r-12ab/done", json={"done": True})
    assert resp.json()["done_on"] == "2026-10-30"
    assert "r-12ab | daily 08:00 | done 2026-10-30 |" in (data_dir / "reminders.md").read_text(
        encoding="utf-8"
    )
    today = api.get("/api/dashboard").json()["reminders"]
    assert next(r for r in today if r["id"] == "r-12ab")["done"] is True

    api.post("/api/reminders/r-12ab/done", json={"done": False})
    assert "r-12ab | daily 08:00 | open |" in (data_dir / "reminders.md").read_text(
        encoding="utf-8"
    )


def test_editing_a_reminder_keeps_its_done_date(api):
    body = {"kind": "daily", "time": "09:00", "text": "Water the plants (new time)"}
    updated = api.put("/api/reminders/r-12ab", json=body).json()
    assert updated["done_on"] == "2026-10-29" and updated["time"] == "09:00:00"


# --- expenses ------------------------------------------------------------------------


def test_expense_round_trip_and_summary(api, data_dir):
    before = api.get("/api/expenses/summary", params={"period": "week"}).json()
    assert before["total"] == "562.50"

    new = {"date": "2026-10-30", "amount": "120.5", "category": "Groceries", "note": "Willys"}
    created = api.post("/api/expenses", json=new).json()
    assert created["category"] == "groceries" and created["currency"] == "SEK"
    assert f"- {created['id']} | 2026-10-30 | 120.50 | SEK | groceries | Willys" in (
        data_dir / "expenses.md"
    ).read_text(encoding="utf-8")

    after = api.get("/api/expenses/summary", params={"period": "week"}).json()
    assert after["total"] == "683.00"  # 562.50 + 120.50
    assert api.get("/api/expenses/summary").json()["total"] == "2665.30"  # month 2544.80 + 120.50

    api.put(f"/api/expenses/{created['id']}", json={**new, "amount": "20"})
    assert api.get("/api/expenses/summary", params={"period": "week"}).json()["total"] == "582.50"
    api.delete(f"/api/expenses/{created['id']}")
    assert api.get("/api/expenses/summary", params={"period": "week"}).json()["total"] == "562.50"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"amount": "-5"}, "greater than 0"),
        ({"amount": "0"}, "greater than 0"),
        ({"amount": "12.345"}, "at most 2 decimals"),
        ({"amount": "abc"}, "decimal"),
        ({"category": "gadgets"}, "unknown category 'gadgets'"),
        ({"date": "30/10/2026"}, "date"),
    ],
)
def test_expense_rejected_with_clear_message(api, change, message):
    body = {"date": "2026-10-30", "amount": "10", "category": "groceries", **change}
    resp = api.post("/api/expenses", json=body)
    assert resp.status_code == 422
    assert message in detail(resp)


def test_expense_list_defaults_to_this_month_newest_first(api):
    items = api.get("/api/expenses").json()
    assert len(items) == 8  # the September expense is outside October
    assert items[0]["date"] == "2026-10-30" and items[-1]["date"] == "2026-10-08"


def test_preferences(api):
    assert "groceries" in api.get("/api/preferences").json()["expense_categories"]


# --- notes ---------------------------------------------------------------------------


def test_notes_and_unique_ids(api):
    ids = {api.post("/api/notes", json={"text": f"Note {i}"}).json()["id"] for i in range(60)}
    assert len(ids) == 60
    notes = api.get("/api/notes").json()
    assert len(notes) == 62
    assert notes[0]["created"] == "2026-10-30T14:05:00"
    assert api.post("/api/notes", json={"text": ""}).status_code == 422
    first = notes[0]["id"]
    assert api.delete(f"/api/notes/{first}").status_code == 204
    assert len(api.get("/api/notes").json()) == 61
