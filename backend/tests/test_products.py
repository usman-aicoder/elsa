"""The English catalogue (products.md), questions about what was bought, labels and shops, and
the grocery proposal from the food plan. Today is Friday 30 October 2026 (test_grocery's clock)."""

# ruff: noqa: F811

import json

import httpx
import pytest

from app.ai import product_words
from app.ai.products import chain, classify
from tests.conftest import make_client
from tests.test_frontier import KEY, Provider
from tests.test_grocery import HISTORY, NOW, api, item, receipts_md, send  # noqa: F401


@pytest.mark.parametrize(
    ("printed", "english", "label"),
    [
        ("Mjölk Arla 1,5l", "milk", "dairy & eggs"),
        ("KYCKLINGFILÉ 900g", "chicken", "meat"),
        ("Basmatiris 1kg", "rice", "grains & bread"),
        ("Kokosmjölk", "coconut milk", "pantry"),
        ("Handtvål Zendium", "hand soap", "bathroom & hygiene"),
        ("Diskmedel Yes", "dish soap", "kitchen & cleaning"),
        ("Frukostägg 12-p", "eggs", "dairy & eggs"),
        ("Tonfisk i vatten", "tuna", "fish"),
        ("milk", "milk", "dairy & eggs"),
        ("laundry detergent", "laundry detergent", "kitchen & cleaning"),
        # lines from real receipts
        ("Cleansing Cream", "face cleanser", "bathroom & hygiene"),
        ("Vit C Sorbet Cream", "face cream", "bathroom & hygiene"),
        ("BURGER SLICES CHILI", "cheese slices", "dairy & eggs"),
        ("Smörcroissant", "croissant", "grains & bread"),
        ("Champinjon", "mushrooms", "fruit & veg"),
        ("LAXFILÉ 4X125G", "salmon", "fish"),
        ("Städservett Tutti", "cleaning wipes", "kitchen & cleaning"),
        ("Standmjölk 3% ESL", "milk", "dairy & eggs"),
    ],
)
def test_a_printed_line_gets_an_english_name_and_a_label(printed, english, label):
    got = classify(printed)
    assert (got.english, got.label, got.known) == (english, label, True)


def test_an_unknown_line_is_left_as_printed_and_marked_unknown():
    got = classify("Zzxq Foo 500g")
    assert got.known is False and got.label == "other" and got.group == "other"


def test_shops_are_one_name():
    assert chain("WILLY:S TUMBA") == "Willys"
    assert chain("ICA Maxi Kungens Kurva") == "ICA"
    assert chain("Hemköp Söder") == "Hemköp"


def test_products_md_is_built_from_the_receipts_in_english(api, data_dir):
    text = (data_dir / "products.md").read_text("utf-8")
    assert text.startswith("# Products")
    assert "| milk | 2 | 30.00 | dairy & eggs | Mjölk Arla 1,5l" in text
    assert "| ICA | laundry detergent | 1 | 59.90 | kitchen & cleaning | Tvättmedel Via" in text
    assert "Pant" not in text  # a deposit is not a product
    assert api.get("/api/health").json()["ok"] is True


def test_products_md_follows_a_removed_receipt(api, data_dir):
    before = (data_dir / "products.md").read_text("utf-8")
    newest = api.get("/api/receipts").json()[0]
    assert api.delete(f"/api/receipts/{newest['id']}").status_code == 204
    after = (data_dir / "products.md").read_text("utf-8")
    assert len(after.splitlines()) < len(before.splitlines())
    assert f"- {newest['id']} |" not in after


@pytest.mark.parametrize(
    ("text", "kind", "term"),
    [
        ("how many milk did we buy?", "count", "milk"),
        ("how many eggs have we bought this month", "count", "eggs"),
        ("how often do we buy bananas", "count", "bananas"),
        ("how much did we spend on meat in October", "spend", "meat"),
        ("when did we last buy rice?", "last", "rice"),
        ("what did we buy last week?", "overview", ""),
    ],
)
def test_questions_about_purchases_are_read_in_code(text, kind, term):
    got = product_words.parse(text, NOW.date())
    assert got is not None and (got.kind, got.term) == (kind, term)


@pytest.mark.parametrize(
    "text",
    [
        "how much did I spend on groceries this month",  # an expense category: not this
        "how many people are coming on friday",
        "what did we do yesterday",
        "how much did we spend on holidays",
    ],
)
def test_other_questions_are_left_alone(text):
    assert product_words.parse(text, NOW.date()) is None


def test_how_many_milk_is_counted_from_the_catalogue(api):
    _, answer = send(api, "How many milk did we buy?")
    assert answer["type"] == "result" and answer["tool"] == "product_stats"
    assert answer["message"].startswith("Milk so far: bought 10 on 5 days, 150.00 SEK")
    assert "Last bought 23 Oct" in answer["message"] and "ICA" in answer["message"]


def test_a_period_in_the_question_limits_the_count(api):
    _, answer = send(api, "how many milk did we buy this month")
    assert "bought 8 on 4 days" in answer["message"]  # October only: 25 Sep is left out
    assert "in october 2026" in answer["message"]


def test_asking_in_swedish_words_or_for_a_label_works_too(api):
    _, by_label = send(api, "how much did we spend on dairy so far")
    assert "bought 10" in by_label["message"]
    _, rice = send(api, "how many ris did we buy")
    assert rice["message"].startswith("Ris so far: bought 2")


def test_a_product_word_is_not_a_whole_label(api):
    # "eggs" is a word inside the label "dairy & eggs": it must not count the milk and cheese
    _, answer = send(api, "how many milk did we buy")
    assert "bought 10 on 5 days" in answer["message"]
    api.app.state.products.sync()
    rows = api.app.state.products.rows()
    eggs = [r for r in rows if api.app.state.products.matches(r, "eggs")]
    assert {r.english for r in eggs} <= {"eggs"}
    dairy = [r for r in rows if api.app.state.products.matches(r, "dairy")]
    assert {r.english for r in dairy} == {"milk"}


def test_an_item_never_bought_says_so(api):
    _, answer = send(api, "how many tomatoes did we buy")
    # "tomatoes" is a product the dictionary knows, but no receipt has one
    assert answer["message"] == "I found no tomatoes on your receipts so far."


def test_what_did_we_buy_gives_labels_and_shops(api):
    _, answer = send(api, "what did we buy in October at ICA")
    assert answer["tool"] == "product_stats"
    assert "dairy & eggs" in answer["message"] and "milk" in answer["message"]


def test_the_grocery_page_has_labels_shops_and_spending(api):
    state = api.get("/api/grocery").json()
    by_name = {s["name"]: s for s in state["suggestions"]}
    assert by_name["Milk"]["label"] == "dairy & eggs" and by_name["Milk"]["group"] == "food"
    assert by_name["Milk"]["shop"] == "ICA" and by_name["Milk"]["printed"] == "Mjölk Arla 1,5l"
    assert by_name["Laundry detergent"]["group"] == "kitchen & home"
    spending = state["spending"]
    assert {x["label"] for x in spending["labels"]} >= {"dairy & eggs", "fruit & veg"}
    assert spending["shops"][0]["shop"] == "ICA"


def test_the_assistant_gets_the_english_purchases_in_its_context(api):
    from app.ai.context import build_context

    store = api.app.state.store
    text = build_context(store, NOW, "SEK", full=True)
    assert "WHAT WAS BOUGHT" in text and "- milk (dairy & eggs): 10 bought on 5 days" in text


def test_the_food_plan_adds_what_the_meals_need(api):
    dish = {
        "name": "Omelette",
        "meals": ["dinner"],
        "ingredients": ["Eggs, 3", "Cheese, 1 dl", "Salt, a pinch", "Tomato, 2"],
        "steps": ["Whisk", "Fry"],
    }
    api.get("/api/food")
    assert api.post("/api/foods", json=dish).status_code == 201
    assert api.put("/api/food/plan/2026-10-31/dinner", json={"name": "Omelette"}).status_code == 200
    state = api.get("/api/grocery").json()
    wanted = {s["name"]: s for s in state["suggestions"] if s["source"] == "meal"}
    assert set(wanted) >= {"Eggs", "Cheese", "Tomato"} and "Salt" not in wanted
    assert wanted["Cheese"]["note"] == "for Sat's dinner: Omelette"
    assert wanted["Eggs"]["label"] == "dairy & eggs"
    assert state["info"]["planned_meals"] >= 1


def test_an_ingredient_with_a_modifier_is_the_food_not_the_modifier(api):
    ingredients = ["Frozen or homemade paratha, 1", "Fresh or canned tomatoes, 2"]
    dish = {"name": "Paratha plate", "meals": ["dinner"], "steps": ["Heat"],
            "ingredients": ingredients}  # fmt: skip
    api.get("/api/food")
    api.post("/api/foods", json=dish)
    api.put("/api/food/plan/2026-10-31/dinner", json={"name": "Paratha plate"})
    wanted = {s["name"] for s in api.get("/api/grocery").json()["suggestions"]}
    assert "Paratha" in {w.capitalize() for w in wanted} and "Frozen" not in wanted
    assert "Fresh" not in wanted


def test_translating_unknown_names_needs_the_button_and_a_key(data_dir):
    rows = [*HISTORY, ("2026-10-25", [item("Gojibär 100g", "40.00")])]
    (data_dir / "receipts.md").write_text(receipts_md(rows), encoding="utf-8")
    provider = Provider()
    with make_client(provider, data_dir=data_dir, clock=lambda: NOW) as c:
        text = (data_dir / "products.md").read_text("utf-8")
        assert "| other | Gojibär 100g" in text
        assert provider.calls == []  # nothing is sent by itself
        assert c.post("/api/grocery/products/translate").status_code == 409  # no key yet

        settings = {"provider": "anthropic", "model": "claude-haiku-5-5", "key": KEY,
                    "commands": False, "answers": False}  # fmt: skip
        c.put("/api/settings/frontier", json=settings)
        reply = {"items": [{"printed": "Gojibär 100g", "english": "Goji berries",
                            "label": "snacks & sweets"}]}  # fmt: skip
        provider.reply = httpx.Response(
            200, json={"content": [{"type": "text", "text": json.dumps(reply)}]}
        )
        out = c.post("/api/grocery/products/translate").json()
        assert out["translated"] == 1 and out["unknown"] == 0
        sent = json.loads(provider.calls[0].content)["messages"][0]["content"]
        assert "Gojibär 100g" in sent and "40.00" not in sent and "ICA" not in sent  # names only
        assert "| goji berries | 1 | 40.00 | snacks & sweets | Gojibär 100g" in (
            data_dir / "products.md"
        ).read_text("utf-8")

        # the translation is kept when the catalogue is rebuilt
        c.app.state.products.sync()
        assert "| goji berries |" in (data_dir / "products.md").read_text("utf-8")
