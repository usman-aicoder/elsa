"""Chat can change and delete, but only one named item, only after a Yes, only that item."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from tests.conftest import make_client, ollama_up

NOW = datetime(2026, 10, 30, 14, 5, tzinfo=ZoneInfo("Europe/Stockholm"))  # Friday


@pytest.fixture
def api(data_dir):
    with make_client(ollama_up, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def files(data_dir) -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(data_dir.glob("*.md"))}


def send(api, text):
    resp = api.post("/api/command", json={"text": text})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    return body, body["items"][0]


def yes(api, body, card, **fields):
    resp = api.post(
        "/api/command/confirm",
        json={"command_id": body["id"], "tool": card["tool"], "read_args": card["read_args"]}
        | fields,
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


# --- delete -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "kind", "needle"),
    [
        ("Delete the dentist event", "event", "Dentist"),
        ("please remove the dentist appointment", "event", "Dentist"),
        ("cancel padel", "event", "Padel with Ali"),
        ("delete my last expense", "expense", "49 SEK on transport"),
        ("remove the reminder to call the plumber", "reminder", "Call the plumber"),
        ("delete the car service", "event", "Car service"),
    ],
)
def test_delete_names_the_item_and_changes_nothing_before_yes(api, data_dir, text, kind, needle):
    before = files(data_dir)
    body, card = send(api, text)
    assert card["type"] == "card" and card["tool"] == "delete_item"
    assert card["change"]["op"] == "delete" and card["change"]["kind"] == kind
    assert needle in card["question"] and card["question"].startswith("Delete ")
    assert files(data_dir) == before


def test_yes_deletes_exactly_that_item(api, data_dir):
    body, card = send(api, "delete the dentist event")
    saved = yes(api, body, card)
    assert saved["type"] == "saved" and saved["message"].startswith("Deleted “Dentist”")
    calendar = files(data_dir)["calendar.md"]
    assert "e-7f3a" not in calendar and "Padel with Ali" in calendar  # nothing else touched
    again = api.post(  # the card is used up
        "/api/command/confirm",
        json={"command_id": body["id"], "tool": "delete_item", "read_args": card["read_args"]},
    )
    assert again.status_code in (400, 404, 409, 422)


def test_the_browser_cannot_point_a_delete_at_another_item(api, data_dir):
    body, card = send(api, "delete the dentist event")
    yes(api, body, card, event={"date": "2026-11-05", "title": "Car service", "start": "10:00"})
    assert "e-3b8f" in files(data_dir)["calendar.md"]  # the card named the dentist only


def test_cancel_keeps_it(api, data_dir):
    before = files(data_dir)
    body, card = send(api, "delete the dentist event")
    api.post("/api/command/cancel", json={"command_id": body["id"], "tool": "delete_item"})
    assert files(data_dir) == before


def test_delete_a_note(api, data_dir):
    first = api.post("/api/notes", json={"text": "the wifi code is 1234"})
    assert first.status_code == 201
    body, card = send(api, "delete the note about wifi")
    assert card["change"]["kind"] == "note"
    yes(api, body, card)
    assert "wifi code" not in files(data_dir)["notes.md"]


# --- change -----------------------------------------------------------------------------------


def test_move_an_event_keeps_its_length_and_fills_the_form(api, data_dir):
    before = files(data_dir)
    body, card = send(api, "move the dentist to 10:30")
    assert card["tool"] == "edit_item" and card["change"]["op"] == "edit"
    assert card["event"]["start"] == "10:30:00" and card["event"]["end"] == "11:30:00"
    assert card["event"]["date"] == "2026-10-30" and card["event"]["title"] == "Dentist"
    assert card["question"].startswith("Change “Dentist” on Fri 30 Oct at 09:00–10:00 → ")
    assert files(data_dir) == before
    saved = yes(api, body, card, event=card["event"])
    assert saved["type"] == "saved" and saved["message"].startswith("Changed")
    line = "- e-7f3a | 2026-10-30 | 10:30-11:30 | Dentist | Odenplan"
    assert line in files(data_dir)["calendar.md"].splitlines()


def test_the_person_can_still_fix_the_card_before_yes(api, data_dir):
    body, card = send(api, "reschedule the car service to Monday at 3")
    assert card["event"]["date"] == "2026-11-02" and card["event"]["start"] == "15:00:00"
    fixed = card["event"] | {"start": "15:30"}
    yes(api, body, card, event=fixed)
    assert "e-3b8f | 2026-11-02 | 15:30" in files(data_dir)["calendar.md"]


def test_rename_an_event(api, data_dir):
    body, card = send(api, "rename the concert to Jazz night")
    assert card["event"]["title"] == "Jazz night" and card["event"]["date"] == "2026-11-20"
    yes(api, body, card, event=card["event"])
    assert "Jazz night" in files(data_dir)["calendar.md"]


def test_change_an_expense_amount(api, data_dir):
    body, card = send(api, "change the last expense to 55")
    assert card["expense"]["amount"] == "55.00" and card["expense"]["category"] == "transport"
    yes(api, body, card, expense=card["expense"])
    assert "x-3c4d | 2026-10-30 | 55.00 | SEK | transport | SL" in files(data_dir)["expenses.md"]


def test_move_a_reminder(api, data_dir):
    body, card = send(api, "change the reminder to call the plumber to tomorrow at 9")
    assert card["reminder"]["date"] == "2026-10-31" and card["reminder"]["time"] == "09:00:00"
    yes(api, body, card, reminder=card["reminder"])
    assert "r-34cd | 2026-10-31 09:00 | open | Call the plumber" in files(data_dir)["reminders.md"]


# --- when it is not clear, nothing is proposed -----------------------------------------------


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("delete the zebra event", "couldn't find"),
        ("delete all my notes", "one thing at a time"),
        ("delete it", "Which one"),
        ("move the dentist", "Change it to what"),
        ("delete the last", "The last what"),
        ("change the last groceries expense to blue", "Change it to what"),
    ],
)
def test_unclear_changes_are_explained_not_guessed(api, data_dir, text, said):
    before = files(data_dir)
    _, item = send(api, text)
    assert item["type"] == "refusal" and said in item["message"]
    assert files(data_dir) == before


def test_several_matches_are_listed(api, data_dir):
    _, item = send(api, "delete the groceries expense")
    assert item["type"] == "refusal" and item["message"].startswith("I found 3")


def test_a_note_cannot_be_edited_but_can_be_deleted(api):
    api.post("/api/notes", json={"text": "the wifi code is 1234"})
    _, item = send(api, "change the wifi note to 5678")
    assert item["type"] == "refusal" and "Delete it and add a new one" in item["message"]


def test_a_sentence_that_only_contains_the_word_is_left_alone():
    from datetime import date

    from app.ai.change_words import parse

    for text in ("remind me to change the oil", "add dentist tomorrow at 9", "what is on today"):
        assert parse(text, date(2026, 10, 30)) is None


# --- the food plan ---------------------------------------------------------------------------


def test_update_todays_dinner_is_a_meal_card(api):
    api.get("/api/food")
    body, card = send(api, "Update today dinner is fish and mesh potato with pasta")
    assert card["tool"] == "plan_meal"
    assert card["meal"]["food"] == "Fish and mesh potato with pasta"
    assert card["meal"]["date"] == "2026-10-30" and card["meal"]["meal"] == "dinner"


def test_a_typo_in_the_stored_title_still_finds_it(api):
    api.post("/api/calendar/events", json={"date": "2026-12-24", "title": "Chritmas dinner",
                                           "start": "19:00"})  # fmt: skip
    _, card = send(api, "move christmas dinner to 8pm")
    assert card["tool"] == "edit_item" and card["event"]["start"] == "20:00:00"
    assert card["event"]["title"] == "Chritmas dinner"
