"""Model first: with the frontier model on for sentences, it reads every sentence and proposes
calls from every tool; code checks each one, works out dates and totals, and shows cards. With
no internet, the code rules and Needle answer, and the answer says so. Every sentence is kept
for training a local model later, with 👍/👎 for answers to new questions.
Today is Friday 30 October 2026, 14:05."""

# ruff: noqa: F811  (fixtures are imported)

import json
import time

import httpx
import pytest

from app.services.training import TrainingSet
from tests.conftest import make_client
from tests.test_food_ai import answer
from tests.test_frontier import BASE, KEY, NOW, Provider, agent, tool_use  # noqa: F401
from tests.test_health import PROFILE

ESTIMATE = {"food": True, "items": [
    {"name": "Chicken soup", "portion": "1 bowl", "kcal": 250},
    {"name": "Bread", "portion": "2 slices", "kcal": 160}], "kcal": 1,
    "note": "Butter on the bread is a guess."}  # fmt: skip


class Net(Provider):
    """The provider, or no internet at all."""

    offline = False

    def __call__(self, request):
        if self.offline and ("anthropic.com" in request.url.host):
            raise httpx.ConnectError("no route to host", request=request)
        return super().__call__(request)


@pytest.fixture
def provider():
    return Net()


@pytest.fixture
def api(data_dir, provider, agent):
    from app.ai.needle_router import NeedleRouter

    (data_dir / "profile.md").write_text(PROFILE, encoding="utf-8")
    needle = NeedleRouter(loader=lambda: agent)
    with make_client(provider, needle=needle, data_dir=data_dir, clock=lambda: NOW) as c:
        needle.load()
        yield c


def switch(api, commands=True, food_photos=False, answers=False):
    body = {"provider": "anthropic", "model": "claude-haiku-5-5", "key": KEY,
            "commands": commands, "answers": answers, "receipts": False,
            "food_photos": food_photos, "food_plan": False}  # fmt: skip
    assert api.put(BASE, json=body).status_code == 200


def send(api, text) -> dict:
    r = api.post("/api/command", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()


def sent_tools(provider, n=-1) -> list[str]:
    return [t["name"] for t in json.loads(provider.calls[n].content).get("tools", [])]


def kept(data_dir) -> list[dict]:
    path = data_dir / "training" / "examples.jsonl"
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


# -- every sentence goes to the model --------------------------------------------------------


def test_a_sentence_a_code_rule_knows_still_goes_to_the_model(api, provider):
    switch(api)
    provider.reply = tool_use("plan_meal", {"meal": "dinner", "day": "today",
                                            "food": "soup with two bread"})  # fmt: skip
    body = send(api, "Change today dinner to soup with two bread")
    assert len(provider.calls) == 1 and body["trace"]["source"] == "frontier"
    tools = sent_tools(provider)
    for name in ("change_item", "plan_meal", "meal_calories", "health", "shopping_list",
                 "show_calendar", "log_expense", "ask_assistant"):  # fmt: skip
        assert name in tools, name
    assert "list_events" not in tools  # any period: show_calendar, worked out in code
    [card] = body["items"]
    assert card["type"] == "card" and card["tool"] == "plan_meal"
    assert card["meal"] == {"date": "2026-10-30", "meal": "dinner", "food": "Soup with two bread"}


def test_the_calories_of_the_planned_dinner_are_estimated_and_logged_on_save(
    api, provider, data_dir
):
    switch(api, food_photos=True)
    assert api.put("/api/food/plan/2026-10-30/dinner", json={"name": "Chicken soup"}).is_success
    provider.queue = [tool_use("meal_calories", {"meal": "dinner", "day": "today"}),
                      answer(ESTIMATE)]  # fmt: skip
    body = send(api, "Calculate calories for today dinner")
    [item] = body["items"]
    assert item["tool"] == "estimate_meal" and item["food"]["kcal"] == 410  # code adds up
    assert item["title"] == "Dinner for Alex: about 410 kcal"
    asked = json.loads(provider.calls[-1].content)["messages"][0]["content"]
    assert "Chicken soup" in asked and "Alex" not in asked  # the dish only, no name
    assert not (data_dir / "health.md").exists()  # not before Save
    draft = item["food"]
    saved = api.post(f"/api/wellness/food-photo/{draft['id']}/save", json={
        "person": "Alex", "meal": "dinner", "items": draft["items"]})  # fmt: skip
    assert saved.status_code == 201
    assert "| Alex | calories | 410 | dinner: Chicken soup, Bread" in (
        data_dir / "health.md").read_text("utf-8")  # fmt: skip


def test_a_meal_said_with_the_food_is_estimated_from_those_words(api, provider):
    switch(api, food_photos=True)
    provider.queue = [tool_use("meal_calories", {"meal": "dinner",
                                                 "food": "chicken soup and two breads"}),
                      answer(ESTIMATE)]  # fmt: skip
    [item] = send(api, "Calories for today dinner . Chicken soup and two breads")["items"]
    assert item["tool"] == "estimate_meal"
    assert "chicken soup and two breads" in provider.calls[-1].content.decode()


def test_nothing_planned_or_estimates_off_is_said_plainly(api, provider):
    switch(api, food_photos=True)
    provider.reply = tool_use("meal_calories", {"meal": "lunch", "day": "tomorrow"})
    [item] = send(api, "calories for tomorrow's lunch")["items"]
    assert item["type"] == "refusal" and "Nothing is planned for Saturday 31 Oct's lunch" in (
        item["message"])  # fmt: skip
    switch(api, food_photos=False)
    provider.reply = tool_use("meal_calories", {"meal": "lunch", "food": "rice and dal"})
    [item] = send(api, "lunch was rice and dal")["items"]
    assert "Calorie estimates are off" in item["message"]


@pytest.mark.parametrize(
    "call, expect",
    [
        (("show_calendar", {"period": "next week", "what": "events"}), ("result", "list_events")),
        (("change_item", {"action": "change", "item": "dentist"}), ("refusal", "What should it")),
        (("shopping_list", {"action": "add"}), ("refusal", "Which items?")),
        (("shopping_list", {"action": "add", "items": ["milk", "eggs"]}),
         ("card", "grocery_edit")),
        (("health", {"action": "log"}), ("refusal", "Which one")),
        (("health", {"action": "log", "kind": "weight", "value": 82}), ("card", "log_health")),
        (("health", {"action": "ask", "period": "this week"}), ("result", "health_stats")),
        (("health", {"action": "log", "kind": "weight", "value": "lots"}),
         ("refusal", "say it another way")),
        (("purchases", {"question": "count", "item": "milk", "period": "this month"}),
         ("result", "product_stats")),
        (("purchases", {"question": "count", "item": "happiness"}), ("result", "ask_assistant")),
        (("plan_meal", {"meal": "dinner"}), ("refusal", "What should today's dinner be?")),
        (("launch_rocket", {}), ("refusal", "can't do that")),
    ],
)  # fmt: skip
def test_every_call_is_checked_by_code(api, provider, call, expect):
    switch(api)
    provider.reply = tool_use(*call)
    [item] = send(api, "anything at all")["items"]
    kind, what = expect
    assert item["type"] == kind, item
    if kind == "refusal":
        assert what in item["message"]
    else:
        assert item["tool"] == what


def test_a_period_from_the_model_is_worked_out_in_code(api, provider):
    switch(api)
    provider.reply = tool_use("show_calendar", {"period": "next week"})
    [item] = send(api, "what's on next week")["items"]
    assert item["title"] == "Next week"  # Monday 2 to Sunday 8 November
    assert send(api, "what's on next week")["trace"]["decisions"][0]["args"]["start"] == (
        "2026-11-02")  # fmt: skip


def test_a_change_from_the_model_is_matched_to_one_item_and_shown_on_a_card(api, provider):
    switch(api, commands=False)
    made = api.post("/api/calendar/events", json={"title": "Physio", "date": "2026-10-31",
                                                  "start": "09:00"})  # fmt: skip
    assert made.is_success, made.text
    switch(api)
    provider.reply = tool_use("change_item", {"action": "change", "item": "physio",
                                              "new": "10:30"})  # fmt: skip
    [card] = send(api, "can u push my physio thing to half past ten")["items"]
    assert card["type"] == "card" and card["tool"] == "edit_item"
    assert card["change"]["item"] == "“Physio” on Sat 31 Oct at 09:00"
    assert card["event"]["start"] == "10:30:00"  # the time read in code, not by the model


# -- no internet -----------------------------------------------------------------------------


def test_with_no_internet_the_code_rules_answer_and_say_so(api, provider, agent):
    switch(api)
    provider.offline = True
    body = send(api, "how much did I spend this week?")
    assert body["items"][0]["tool"] == "expense_summary" and body["trace"]["source"] == "code"
    assert "can't be reached" in body["note"] and "own rules answered" in body["note"]
    body = send(api, "blah blah")  # not a code rule: Needle reads it
    assert agent.seen == ["blah blah"] and body["trace"]["source"] == "needle"


def test_a_bad_key_is_shown_not_answered_by_the_rules(api, provider):
    switch(api)
    provider.reply = httpx.Response(401, json={"error": {"message": "key expired"}})
    [item] = send(api, "how much did I spend this week?")["items"]
    assert item["type"] == "refusal" and "key expired" in item["message"]


# -- kept for training -----------------------------------------------------------------------


def test_every_sentence_is_kept_with_how_it_ended(api, provider, data_dir):
    switch(api)
    provider.reply = tool_use("log_expense", {"amount": 750, "category": "transport",
                                              "note": "cab"})  # fmt: skip
    body = send(api, "cab 750 kr")
    assert body["rate"] is False  # a card: Yes or Cancel says it already
    card = body["items"][0]
    api.post("/api/command/confirm", json={"command_id": body["id"], "tool": "log_expense",
                                           "expense": card["expense"]})  # fmt: skip
    events = kept(data_dir)
    example = next(e for e in events if e["kind"] == "example")
    assert example["text"] == "cab 750 kr" and example["source"] == "frontier"
    assert example["model"] == "claude-haiku-5-5"
    assert example["calls"] == [{"name": "log_expense", "arguments": {
        "amount": 750, "category": "transport", "note": "cab"}}]  # fmt: skip
    outcome = next(e for e in events if e["kind"] == "outcome")
    assert outcome["result"] == "confirmed" and outcome["fields"]["expense"]["amount"] == "750.00"
    routes, _ = TrainingSet(data_dir / "training" / "examples.jsonl", lambda: NOW).export()
    assert routes[0]["label"] == "good" and routes[0]["saved"][0]["expense"]["amount"] == "750.00"


def test_a_new_question_asks_for_a_rating_once(api, provider, data_dir):
    switch(api)
    provider.reply = tool_use("expense_summary", {"period": "week"})
    body = send(api, "What did I spend this week?")
    assert body["rate"] is True
    assert api.post(f"/api/command/{body['id']}/rating", json={"good": False}).status_code == 204
    again = send(api, "what did i spend this week")  # the same sentence: not asked again
    assert again["rate"] is False
    assert api.post("/api/command/c-nothing/rating", json={"good": True}).status_code == 404
    routes, _ = TrainingSet(data_dir / "training" / "examples.jsonl", lambda: NOW).export()
    assert [r["label"] for r in routes] == ["bad", "unrated"]
    assert send(api, "hi Elsa")["rate"] is False  # the guide is fixed text


def test_a_question_answered_in_words_keeps_what_the_model_saw(api, provider, data_dir):
    switch(api, answers=True)
    provider.queue = [tool_use("ask_assistant", {"question": "did I spend more than last week?"})]
    provider.reply = httpx.Response(200, json={"content": [{"type": "text", "text": "Less."}]})
    body = send(api, "did I spend more than last week?")
    assert body["items"][0]["ask"] and body["rate"] is True
    r = api.post("/api/chat", json={"question": "did I spend more than last week?",
                                    "command_id": body["id"]})  # fmt: skip
    assert r.status_code == 200
    answered = next(e for e in kept(data_dir) if e["kind"] == "answer")
    assert answered["id"] == body["id"] and answered["answer"] == r.text
    assert answered["messages"][0]["role"] == "system"  # with the facts from the files


def test_what_an_email_says_is_never_kept(data_dir):
    t = TrainingSet(data_dir / "training" / "examples.jsonl", lambda: NOW)
    t.example("c-1", "read the email from Lina", "web", "frontier", "m",
              [], [{"tool": "read_mail", "args": {}}], ["result"])  # fmt: skip
    t.answer("c-1", [{"role": "user", "content": "the email says ..."}], "It says ...", "qwen")
    t.outcome("c-2", "draft_mail", "confirmed", {"mail": {"body": "Dear Lina"}})
    events = t.events()
    assert [e["kind"] for e in events] == ["example", "outcome"]
    assert events[1]["fields"] == {}


# -- Telegram --------------------------------------------------------------------------------


def test_in_telegram_the_model_reads_meals_and_answers_get_rating_buttons(provider, data_dir):
    from tests.test_telegram import CHAT, FakeTelegram, connect, deliver, tap

    class Both(FakeTelegram):
        def __call__(self, request):
            if "anthropic.com" in str(request.url):
                return provider(request)
            return super().__call__(request)

    (data_dir / "profile.md").write_text(PROFILE, encoding="utf-8")
    tg = Both()
    with make_client(tg, data_dir=data_dir, clock=lambda: NOW) as api:
        connect(api)
        api.put(f"/api/settings/telegram/bots/b1/chats/{CHAT}/options", json={
            "notify_briefing": True, "notify_reminders": True, "person": "Alex"})  # fmt: skip
        switch(api, food_photos=True)

        def say(text, n=[10]):  # noqa: B006 - a counter for the update ids
            n[0] += 1
            deliver(api, {"update_id": n[0], "message": {"chat": {"id": CHAT, "type": "private"},
                          "date": int(time.time()), "text": text}})  # fmt: skip

        provider.queue = [tool_use("meal_calories", {"meal": "dinner",
                                                     "food": "chicken soup and two breads"}),
                          answer(ESTIMATE)]  # fmt: skip
        say("Calories for today dinner. Chicken soup and two breads")
        shown = tg.sent[-1]
        assert shown["text"].startswith("🍽 Dinner for Alex, about 410 kcal:")
        assert shown["reply_markup"]["inline_keyboard"][0][0]["text"] == "✓ Save 410 kcal"

        provider.reply = tool_use("expense_summary", {"period": "month"})
        say("what did i spend this month")
        buttons = [b for row in tg.sent[-1]["reply_markup"]["inline_keyboard"] for b in row]
        assert [b["text"] for b in buttons] == ["👍", "👎"]
        tap(api, buttons[0]["callback_data"])
        assert tg.texts()[-1] == "Thanks! 👍 Noted."
        ratings = [e for e in kept(data_dir) if e["kind"] == "rating"]
        assert ratings[0]["good"] is True and ratings[0]["channel"] == "telegram"


def test_without_the_model_the_rules_read_both_dinner_sentences(api, provider):
    """The two sentences that failed (27 December), with the frontier model off for sentences."""
    switch(api, commands=False, food_photos=True)
    assert api.put("/api/food/plan/2026-10-30/dinner", json={"name": "Soup with two bread"})
    provider.reply = answer(ESTIMATE)
    [item] = send(api, "Calculate calories for today dinner")["items"]
    assert item["tool"] == "estimate_meal"  # not a dish called "Calculate calories"
    assert "Soup with two bread" in provider.calls[-1].content.decode()
    [item] = send(api, "Calories for today dinner . Chicken soup and two breads")["items"]
    assert item["tool"] == "estimate_meal"
    assert "Chicken soup and two breads" in provider.calls[-1].content.decode()
    assert len(provider.calls) == 2  # only the two estimates: the sentences were read in code


def test_a_question_in_the_ask_bubble_is_kept_and_can_be_rated(api, provider, data_dir):
    switch(api, commands=False, answers=True)
    provider.reply = httpx.Response(200, json={"content": [{"type": "text", "text": "Dentist."}]})
    r = api.post("/api/chat", json={"question": "What is my next appointment?"})
    answer_id = r.headers["X-Answer-Id"]
    assert r.text == "Dentist." and r.headers["X-Rate"] == "1"
    assert api.post(f"/api/command/{answer_id}/rating", json={"good": True}).status_code == 204
    again = api.post("/api/chat", json={"question": "what is my next appointment"})
    assert "X-Rate" not in again.headers  # rated before
    _, answers = TrainingSet(data_dir / "training" / "examples.jsonl", lambda: NOW).export()
    assert answers[0]["label"] == "good" and answers[0]["messages"][-1] == {
        "role": "assistant", "content": "Dentist."}  # fmt: skip


# -- a meal is the food plan, never a calendar event -----------------------------------------


def test_a_meal_the_model_puts_in_the_calendar_goes_to_the_food_plan(api, provider):
    switch(api)
    provider.reply = tool_use("add_event", {"title": "Dinner", "when": "tomorrow",
                                            "place": "black beans with rice or roti"})  # fmt: skip
    [card] = send(api, "Dinner tomorrow black beans with rice or roti")["items"]
    assert card["type"] == "card" and card["tool"] == "plan_meal"
    assert card["meal"] == {"date": "2026-10-31", "meal": "dinner",
                            "food": "Black beans with rice or roti"}  # fmt: skip


def test_a_bare_meal_as_an_event_asks_for_the_dish_and_saves_nothing(api, provider):
    switch(api)
    provider.reply = tool_use("add_event", {"title": "dinner", "when": "today"})
    [item] = send(api, "Yes add to today dinner")["items"]
    assert item["type"] == "refusal"
    assert "food plan, not the calendar" in item["message"] and "today's dinner" in item["message"]


@pytest.mark.parametrize("title", ["Christmas dinner", "Dinner with Sara"])
def test_a_meal_that_is_an_occasion_stays_an_event(api, provider, title):
    switch(api)
    provider.reply = tool_use("add_event", {"title": title, "when": "Friday at 7pm"})
    [card] = send(api, f"{title} on Friday at 7pm")["items"]
    assert card["tool"] == "add_event" and card["event"]["title"] == title


def test_without_the_model_the_rules_read_a_meal_said_without_a_colon(api, agent):
    body = send(api, "Dinner tomorrow black beans with rice or roti")
    [card] = body["items"]
    assert card["tool"] == "plan_meal" and agent.seen == []  # code rule, Needle not asked
    assert card["meal"]["food"] == "Black beans with rice or roti"
