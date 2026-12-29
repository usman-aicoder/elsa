"""Events in Circles (CIRCLES.md §2.5): appointments, meetings, trips and visits with the
people in my circles. Every field is optional; dated ones also show in the calendar, the
important dates and Qwen's facts."""

from datetime import date, time

import pytest

from app.ai.context import build_context
from app.storage.circles import (
    CircleEvent,
    CircleEventIn,
    as_calendar_event,
    event_line,
    event_title,
    parse_circles,
)
from tests.conftest import make_client, ollama_up
from tests.test_data_api import NOW, detail

SAMPLE = """# Circles
## Circles
- c-1a2b | Family | 1
## People
- p-7a8b | Sara | | | c-1a2b
- p-9c0d | Omar
## Events
- v-5e6f | travel | Trip to Lahore | 2026-12-20 | | Lahore | p-7a8b p-9c0d | Bring gifts
- v-6a7b | appointment | | 2026-11-12 | 14:30 | Odenplan | p-7a8b
- v-7c8d | visit | Grandma | | | | p-ffff
- v-8e9f | | | | | | |
- v-9a0b | party | Bad category
- v-0c1d | meeting | Bad day | 2026-02-30
"""


@pytest.fixture
def api(data_dir):
    (data_dir / "circles.md").unlink()  # a Pi that has never opened Circles
    with make_client(ollama_up, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def person(api, name: str) -> str:
    return api.post("/api/people", json={"name": name}).json()["id"]


# --- the file -----------------------------------------------------------------------


def test_parse_events_and_warn_about_bad_lines():
    data, warnings = parse_circles(SAMPLE)
    trip, dentist, grandma = data.events
    assert trip == CircleEvent(
        id="v-5e6f",
        category="travel",
        title="Trip to Lahore",
        date=date(2026, 12, 20),
        place="Lahore",
        people=["p-7a8b", "p-9c0d"],
        note="Bring gifts",
    )
    assert dentist.time == time(14, 30) and dentist.title == ""
    assert grandma.people == [] and grandma.date is None  # unknown person dropped
    reasons = " / ".join(w.reason for w in warnings)
    assert "person who does not exist" in reasons
    assert "fill in at least one field" in reasons
    assert "Input should be" in reasons  # 'party' is not a category
    assert len(warnings) == 4


def test_event_line_round_trip_drops_empty_tail():
    data, _ = parse_circles(SAMPLE)
    assert [event_line(e) for e in data.events] == [
        "- v-5e6f | travel | Trip to Lahore | 2026-12-20 | | Lahore | p-7a8b p-9c0d | Bring gifts",
        "- v-6a7b | appointment | | 2026-11-12 | 14:30 | Odenplan | p-7a8b",
        "- v-7c8d | visit | Grandma",
    ]


def test_titles_for_events_without_one():
    assert event_title(CircleEventIn(category="visit")) == "Visit"
    assert event_title(CircleEventIn(category="other", place="Home")) == "Event"
    assert event_title(CircleEventIn(note="Ask about the date")) == "Event"
    assert event_title(CircleEventIn(category="travel", title="Trip")) == "Trip"


def test_calendar_view_of_an_event():
    data, _ = parse_circles(SAMPLE)
    names = {p.id: p.name for p in data.people}
    e = as_calendar_event(data.events[1], names)
    assert (e.title, e.all_day, e.start, e.source, e.people) == (
        "Appointment",
        False,
        time(14, 30),
        "circles",
        ["Sara"],
    )
    assert as_calendar_event(data.events[0], names).all_day


# --- the API ------------------------------------------------------------------------


def test_add_edit_and_delete_an_event(api, data_dir):
    sara, omar = person(api, "Sara"), person(api, "Omar")
    resp = api.post(
        "/api/circles/events",
        json={
            "category": "travel",
            "title": " Trip to  Lahore ",
            "date": "2026-12-20",
            "people": [sara, omar, sara],
            "note": "Bring gifts",
        },
    )
    assert resp.status_code == 201, resp.text
    event = resp.json()
    assert event["id"].startswith("v-")
    assert event["title"] == "Trip to Lahore" and event["people"] == [sara, omar]
    assert "## Events" in (data_dir / "circles.md").read_text("utf-8")

    changed = {**event, "time": "09:15", "place": "Arlanda"}
    del changed["id"]
    resp = api.put(f"/api/circles/events/{event['id']}", json=changed)
    assert resp.json()["time"] == "09:15:00"
    assert api.get("/api/circles").json()["events"][0]["place"] == "Arlanda"

    assert api.delete(f"/api/circles/events/{event['id']}").status_code == 204
    assert api.get("/api/circles").json()["events"] == []
    assert api.delete(f"/api/circles/events/{event['id']}").status_code == 404


def test_every_field_is_optional_but_one_is_needed(api):
    assert api.post("/api/circles/events", json={"category": "visit"}).status_code == 201
    assert api.post("/api/circles/events", json={"title": "Plan a trip"}).status_code == 201
    resp = api.post("/api/circles/events", json={})
    assert resp.status_code == 422
    assert "fill in at least one field" in detail(resp)


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"title": "x" * 81}, "at most 80"),
        ({"title": "a | b"}, "must not contain '|'"),
        ({"category": "party"}, "Input should be"),
        ({"date": "2026-02-30"}, "date"),
        ({"time": "25:00"}, "time"),
        ({"people": ["p-zzzz"]}, "bad person id"),
        ({"note": "n" * 301}, "at most 300"),
    ],
)
def test_bad_events_are_refused(api, body, message):
    resp = api.post("/api/circles/events", json=body)
    assert resp.status_code == 422
    assert message in detail(resp)


def test_unknown_person_is_refused(api):
    resp = api.post("/api/circles/events", json={"title": "Lunch", "people": ["p-0000"]})
    assert resp.status_code == 422
    assert "unknown person 'p-0000'" in detail(resp)


def test_events_are_sorted_by_date_with_undated_last(api):
    for body in [
        {"title": "Later", "date": "2026-12-01"},
        {"title": "Someday"},
        {"title": "Sooner", "date": "2026-11-03", "time": "18:00"},
        {"title": "Sooner all day", "date": "2026-11-03"},
    ]:
        api.post("/api/circles/events", json=body)
    titles = [e["title"] for e in api.get("/api/circles").json()["events"]]
    assert titles == ["Sooner all day", "Sooner", "Later", "Someday"]


def test_deleting_a_person_keeps_their_events_without_them(api):
    sara, omar = person(api, "Sara"), person(api, "Omar")
    api.post("/api/circles/events", json={"title": "Dinner", "people": [sara, omar]})
    api.delete(f"/api/people/{sara}")
    (event,) = api.get("/api/circles").json()["events"]
    assert event["people"] == [omar]


# --- shown elsewhere ----------------------------------------------------------------


def test_dated_events_show_in_the_calendar_and_dashboard(api):
    sara = person(api, "Sara")
    api.post(
        "/api/circles/events",
        json={"category": "appointment", "title": "Dentist with Sara", "date": "2026-10-31",
              "time": "14:30", "place": "Odenplan", "people": [sara], "note": "Bring card"},
    )  # fmt: skip
    api.post("/api/circles/events", json={"title": "No date yet", "people": [sara]})
    events = api.get("/api/calendar?from=2026-10-26&to=2026-11-01").json()
    dentist = next(e for e in events if e["title"] == "Dentist with Sara")
    assert dentist["source"] == "circles"
    assert dentist["people"] == ["Sara"] and dentist["category"] == "appointment"
    assert dentist["start"] == "14:30:00" and dentist["note"] == "Bring card"
    assert all(e["title"] != "No date yet" for e in events)

    week = api.get("/api/dashboard").json()["week"]
    saturday = next(d for d in week if d["date"] == "2026-10-31")
    assert "Dentist with Sara" in [e["title"] for e in saturday["events"]]


def test_events_in_the_next_60_days_are_important_dates(api):
    sara = person(api, "Sara")
    api.post(
        "/api/circles/events",
        json={"category": "travel", "title": "Trip to Lahore", "date": "2026-11-20",
              "people": [sara]},
    )  # fmt: skip
    api.post("/api/circles/events", json={"title": "Too far", "date": "2027-03-01"})
    api.post("/api/circles/events", json={"title": "Already past", "date": "2026-10-01"})
    dates = api.get("/api/dashboard").json()["important_dates"]
    assert {
        "label": "Trip to Lahore",
        "date": "2026-11-20",
        "days": 21,
        "turns": None,
        "category": "travel",
        "people": ["Sara"],
    } in dates
    labels = [d["label"] for d in dates]
    assert "Too far" not in labels and "Already past" not in labels


def test_calendar_routes_cannot_change_a_circles_event(api):
    event = api.post("/api/circles/events", json={"title": "Visit", "date": "2026-11-02"}).json()
    assert api.delete(f"/api/calendar/events/{event['id']}").status_code in (404, 422)


def test_qwen_gets_names_but_never_the_event_note(api):
    sara = person(api, "Sara")
    api.post(
        "/api/circles/events",
        json={"title": "Trip to Lahore", "date": "2026-11-20", "people": [sara],
              "note": "Secret surprise"},
    )  # fmt: skip
    facts = build_context(api.app.state.store, NOW, "SEK")
    assert "- Trip to Lahore: " in facts and "with Sara" in facts
    assert "Secret surprise" not in facts
