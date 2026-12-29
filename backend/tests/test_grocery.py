"""The grocery assistant: habits counted from receipts, a proposed list, and the person's answers.
Today is Friday 30 October 2026 (the clock of every test here)."""

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.storage.grocery import parse_grocery
from app.storage.receipts import Receipt, ReceiptItem, render_receipt
from tests.conftest import make_client, ollama_up

NOW = datetime(2026, 10, 30, 14, 5, tzinfo=ZoneInfo("Europe/Stockholm"))


def item(name, amount, qty=1, category="groceries"):
    return ReceiptItem(name=name, qty=Decimal(qty), amount=Decimal(amount), category=category)


def receipts_md(rows: list[tuple[str, list[ReceiptItem]]]) -> str:
    lines = ["# Receipts"]
    for n, (day, items) in enumerate(rows, start=1):
        total = sum((i.amount for i in items), Decimal(0))
        r = Receipt(id=f"b-{n:04x}", date=date.fromisoformat(day), total=total, currency="SEK",
                    store="ICA", items=items)  # fmt: skip
        lines += render_receipt(r)
    return "\n".join(lines) + "\n"


MILK = "Mjölk Arla 1,5l"
HISTORY = [  # (day, items)
    ("2026-08-02", [item("Tvättmedel Via", "59.90", category="home")]),
    ("2026-09-01", [item("Tvättmedel Via", "59.90", category="home")]),
    ("2026-09-18", [item("Bananer", "20.00", "1.2")]),
    ("2026-09-20", [item("Basmati ris", "30.00")]),
    ("2026-09-25", [item(MILK, "30.00", 2)]),
    ("2026-10-01", [item("Tvättmedel Via", "59.90", category="home")]),
    ("2026-10-02", [item(MILK, "30.00", 2), item("Bananer", "20.00", "1.2")]),
    ("2026-10-09", [item(MILK, "30.00", 2), item("Pant", "2.00"), item("Kaviar", "45.00")]),
    ("2026-10-16", [item(MILK, "30.00", 2), item("Bananer", "20.00", "1.2")]),
    ("2026-10-20", [item("Basmati ris", "30.00")]),
    ("2026-10-23", [item(MILK, "30.00", 2)]),
    ("2025-12-16", [item("Julmust", "25.00")]),
    ("2025-12-23", [item("Julmust", "25.00")]),
]


@pytest.fixture
def api(data_dir):
    (data_dir / "receipts.md").write_text(receipts_md(HISTORY), encoding="utf-8")
    with make_client(ollama_up, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def state(api):
    resp = api.get("/api/grocery")
    assert resp.status_code == 200, resp.text
    return resp.json()


def names(rows):
    return [r["name"] for r in rows]


# --- the proposal ---------------------------------------------------------------------------


def test_what_is_due_this_week_is_suggested_with_the_usual_quantity_and_a_reason(api):
    suggested = {s["name"]: s for s in state(api)["suggestions"]}
    assert set(suggested) == {"Milk", "Laundry detergent", "Banana"}
    milk = suggested["Milk"]
    assert Decimal(milk["qty"]) == 2 and Decimal(milk["price"]) == Decimal("30.00")
    assert milk["note"] == "weekly, last bought 23 Oct"
    assert suggested["Laundry detergent"]["note"] == "monthly, last bought 1 Oct, due 31 Oct"
    assert suggested["Banana"]["note"].startswith("every 2 weeks")
    assert Decimal(suggested["Banana"]["qty"]) == Decimal("1")  # 1.2 kg, rounded to half units


def test_what_is_not_a_habit_is_left_out(api):
    left_out = {"Kaviar": "bought once", "Basmati ris": "monthly, next due 19 Nov",
                "Julmust": "stale", "Pant": "a deposit, not a product"}  # fmt: skip
    got = names(state(api)["suggestions"])
    assert not any(n.casefold().startswith(k.casefold()) for k in left_out for n in got)


def test_it_says_how_much_it_has_to_go_on(api, data_dir):
    info = state(api)["info"]
    assert info["receipts"] == 13 and info["learning"] is False
    assert info["message"].startswith("Based on 13 receipts over")
    (data_dir / "receipts.md").write_text(receipts_md(HISTORY[:2]), encoding="utf-8")
    info = state(api)["info"]
    assert info["learning"] is True and "get good after about a month" in info["message"]
    (data_dir / "receipts.md").write_text("# Receipts\n", encoding="utf-8")
    assert state(api)["info"]["message"].startswith("No receipts yet")
    assert state(api)["suggestions"] == []


# --- the list and the answers ------------------------------------------------------------------


def test_accepting_a_suggestion_puts_it_on_the_list_once(api, data_dir):
    out = api.post("/api/grocery/accept", json={"names": ["Milk", "Banana"]}).json()
    assert sorted(names(out["items"])) == ["Banana", "Milk"]
    assert "Milk" not in names(out["suggestions"])  # not suggested again
    assert Decimal(out["estimate"]) == Decimal("46.67")  # 2 x 15, and 1 kg at the usual 16.67
    api.post("/api/grocery/accept", json={"names": ["Milk"]})
    assert names(state(api)["items"]).count("Milk") == 1
    text = (data_dir / "grocery.md").read_text("utf-8")
    assert "| item | Milk | 2 | open | weekly, last bought 23 Oct" in text


def test_adding_by_hand_changing_ticking_and_clearing(api):
    out = api.post("/api/grocery/items", json={"name": "ris", "qty": 3}).json()
    row = out["items"][0]
    assert row["name"] == "Ris" and Decimal(row["qty"]) == 3 and row["note"] == "added by you"
    api.put(f"/api/grocery/items/{row['id']}", json={"qty": 5})
    out = api.put(f"/api/grocery/items/{row['id']}", json={"status": "done"}).json()
    assert (Decimal(out["items"][0]["qty"]), out["items"][0]["status"]) == (5, "done")
    assert state(api)["items"] != [] and api.post("/api/grocery/clear-done").json()["items"] == []


def test_removing_with_feedback_changes_the_next_proposal(api):
    api.post("/api/grocery/accept", json={"names": ["Banana", "Laundry detergent"]})
    ids = {r["name"]: r["id"] for r in state(api)["items"]}
    out = api.delete(f"/api/grocery/items/{ids['Banana']}?feedback=skip").json()
    assert "Banana" not in names(out["suggestions"])  # hidden for two weeks
    assert {"kind": "skip", "name": "Banana", "detail": "until 13 Nov"} == {
        k: v for k, v in next(r for r in out["rules"] if r["name"] == "Banana").items() if k != "id"
    }
    out = api.delete(f"/api/grocery/items/{ids['Laundry detergent']}?feedback=never").json()
    assert "Laundry detergent" not in names(out["suggestions"])
    assert [r["kind"] for r in out["rules"]] == ["skip", "never"]
    never = next(r for r in out["rules"] if r["kind"] == "never")
    again = api.delete(f"/api/grocery/rules/{never['id']}").json()
    assert "Laundry detergent" in names(again["suggestions"])  # the answer can be taken back


def test_adding_a_product_again_lifts_an_earlier_never(api):
    api.post("/api/grocery/rules", json={"kind": "never", "name": "Banana"})
    assert "Banana" not in names(state(api)["suggestions"])
    api.post("/api/grocery/items", json={"name": "Banana"})
    assert state(api)["rules"] == [] and names(state(api)["items"]) == ["Banana"]


def test_always_keeps_a_product_on_every_list_at_the_rhythm_asked_for(api):
    api.post("/api/grocery/rules", json={"kind": "always", "name": "Smör", "cadence": "weekly"})
    smör = next(s for s in state(api)["suggestions"] if s["name"] == "Smör")
    assert smör["note"] == "weekly (you asked)"  # never on a receipt, but asked for
    api.post("/api/grocery/rules", json={"kind": "always", "name": "Milk",
                                         "cadence": "monthly"})  # fmt: skip
    assert "Milk" not in names(state(api)["suggestions"])  # bought a week ago: not yet


def test_a_saved_receipt_ticks_off_what_it_bought(api):
    api.post("/api/grocery/accept", json={"names": ["Milk", "Banana"]})
    saved = api.post("/api/receipts", json={
        "date": "2026-10-30", "store": "ICA", "total": "30", "category": "groceries",
        "items": [{"name": "Mjölk Arla 1,5l", "amount": "30", "qty": 2, "category": "groceries"}],
    })  # fmt: skip
    assert saved.status_code == 201
    status = {r["name"]: r["status"] for r in state(api)["items"]}
    assert status == {"Milk": "done", "Banana": "open"}


def test_the_list_file_keeps_unreadable_lines_as_warnings():
    parsed = parse_grocery(
        "# Groceries\n- g-aaaa | item | Mjölk | 2 | open | weekly\n- g-bbbb | skip | Ost | soon\n"
        "- g-cccc | never | Burger slices\n- g-dddd | always | Smör | daily\n- x\n"
    )
    assert [e.kind for e in parsed.items] == ["item", "never"]
    assert len(parsed.warnings) == 3


def test_the_habits_reach_the_assistant_that_answers_questions(api):
    from app.ai.context import build_context
    from app.storage.store import DataStore

    text = build_context(DataStore(api.app.state.settings.app_data_dir), NOW, "SEK")
    assert (
        "SHOPPING HABITS" in text
        and "Milk: weekly, last bought Fri 23 Oct 2026" in text
        and "Julmust" not in text
    )


# --- from chat -----------------------------------------------------------------------------------


def send(api, text):
    resp = api.post("/api/command", json={"text": text})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    return body, body["items"][0]


def yes(api, body, card):
    resp = api.post("/api/command/confirm", json={"command_id": body["id"], "tool": card["tool"],
                                                  "read_args": card["read_args"]})  # fmt: skip
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.parametrize(
    "text", ["make me a grocery list", "what should we buy this week?", "show the shopping list"]
)
def test_asking_for_the_list_shows_it_with_the_suggestions(api, text):
    _, item = send(api, text)
    assert item["type"] == "result" and item["tool"] == "list_grocery"
    assert names(item["grocery"]["suggestions"]) == ["Milk", "Banana", "Laundry detergent"]
    assert item["grocery"]["info"]["message"].startswith("Based on 13 receipts")


def test_changes_from_chat_are_cards_that_name_what_will_happen(api, data_dir):
    before = (data_dir / "grocery.md").exists()
    body, card = send(api, "add rice and eggs to the grocery list")
    assert card["type"] == "card" and card["tool"] == "grocery_edit"
    assert card["question"] == "Add “rice” and “eggs” to your shopping list?"
    assert not before and not (data_dir / "grocery.md").exists()  # nothing yet
    assert yes(api, body, card)["message"] == "Added “rice” and “eggs” to your shopping list."
    assert names(state(api)["items"]) == ["Rice", "Eggs"]

    body, card = send(api, "take rice off the list")
    assert card["question"] == "Take “rice” off your shopping list?"
    yes(api, body, card)
    assert names(state(api)["items"]) == ["Eggs"]


def test_what_the_card_says_is_what_yes_does_even_if_the_browser_says_otherwise(api):
    body, card = send(api, "add rice to the shopping list")
    card["read_args"] = {"edit": "delete everything"}  # a tampered request body changes nothing
    yes(api, body, card)
    assert names(state(api)["items"]) == ["Rice"]


def test_feedback_from_chat_shapes_the_suggestions(api):
    body, card = send(api, "never suggest bananas")
    assert card["question"] == "Never suggest “bananas” again?"
    yes(api, body, card)
    assert "Banana" not in names(state(api)["suggestions"])
    body, card = send(api, "skip milk this week")
    assert "for 14 days" in card["question"]
    yes(api, body, card)
    assert "Milk" not in names(state(api)["suggestions"])
    body, card = send(api, "always add smör every two weeks")
    assert card["question"] == "Always put “smör” on the list, every two weeks?"
    yes(api, body, card)
    rules = {r["name"]: (r["kind"], r["detail"]) for r in state(api)["rules"]}
    assert rules["Bananas"] == ("never", "") and rules["Smör"] == ("always", "biweekly")


def test_taking_off_something_that_is_not_on_the_list_says_so(api):
    _, item = send(api, "remove caviar from the shopping list")
    assert item["type"] == "refusal" and "“caviar” is not on your shopping list" in item["message"]


def test_other_deletes_are_not_taken_for_the_shopping_list(api):
    _, card = send(api, "delete the dentist event")
    assert card["tool"] == "delete_item"


def test_telegram_shows_the_list_as_text(api):
    from app.services.telegram_text import grocery_text

    text = grocery_text(api.app.state.grocery.state())
    assert text.startswith("🛒 Your shopping list is empty.")
    assert "Dairy & eggs:\n• Milk ×2  (weekly, last bought 23 Oct, about 30.00 kr, ICA)" in text
    assert "Based on 13 receipts" in text and "never suggest milk" in text
