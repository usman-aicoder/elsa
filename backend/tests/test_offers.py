"""Cheaper offers for the shopping list, from a Perplexity web search on a button. Only the
product names, the shops and the city go out; code checks every row before it is shown.
Today is Friday 30 October 2026."""

import json

import httpx
import pytest

from tests.conftest import make_client
from tests.test_grocery import HISTORY, NOW, receipts_md

KEY = "pplx-TESTKEY-abcdefghijklmnop-1234"


class Perplexity:
    def __init__(self):
        self.calls: list[httpx.Request] = []
        self.reply: dict | str = {"rows": [], "note": ""}
        self.status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if "perplexity.ai" not in str(request.url):
            return httpx.Response(404)
        self.calls.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "nope"}})
        text = self.reply if isinstance(self.reply, str) else json.dumps(self.reply)
        return httpx.Response(200, json={
            "choices": [{"message": {"content": text}}],
            "search_results": [{"title": "Willys erbjudanden", "url": "https://www.willys.se/erbjudanden"}],
        })  # fmt: skip


@pytest.fixture
def web():
    return Perplexity()


@pytest.fixture
def api(web, data_dir):
    (data_dir / "receipts.md").write_text(receipts_md(HISTORY), encoding="utf-8")
    with make_client(web, data_dir=data_dir, clock=lambda: NOW) as c:
        c.put("/api/settings/perplexity-key", json={"key": KEY})
        yield c


def fill(api):
    for name, qty in [("Milk", 2), ("Bananas", 1), ("Basmati rice", 1)]:
        assert api.post("/api/grocery/items", json={"name": name, "qty": qty}).status_code == 201


def test_nothing_is_sent_until_the_button_and_the_page_shows_what_would_be(api, web):
    fill(api)
    view = api.get("/api/grocery/offers").json()
    assert view["send"] == ["Milk", "Bananas", "Basmati rice"] and view["more"] == 0
    assert view["shops"][:5] == ["Willys", "ICA", "Coop", "Lidl", "Hemköp"]
    assert view["city"] == "Stockholm" and view["last"] is None
    assert web.calls == []


def test_an_empty_list_is_not_searched(api, web):
    r = api.post("/api/grocery/offers")
    assert r.status_code == 422 and "shopping list first" in r.json()["detail"]
    assert web.calls == []


def test_offers_are_checked_sorted_and_compared_with_what_is_usually_paid(api, web, data_dir):
    fill(api)
    web.reply = "```json\n" + json.dumps({
        "rows": [
            {"n": 1, "shop": "ICA", "product": "Arla mellanmjölk 1,5 l", "price": 19.9,
             "unit": "1.5 l", "offer": False, "offer_text": "", "source": "https://ica.se/x"},
            {"n": 1, "shop": "Willys", "product": "Garant mellanmjölk 1,5 l", "price": "12,90 kr",
             "unit": "1.5 l", "offer": True, "offer_text": "Extrapris", "valid_until": "2026-11-01",
             "source": ""},
            {"n": 2, "shop": "Lidl", "product": "Bananer", "price": 21.9, "unit": "per kg",
             "offer": False},
            {"n": 2, "shop": "Mathem", "product": "Bananer", "price": 5},  # not asked
            {"n": 9, "shop": "Coop", "product": "Something", "price": 10},  # no such item
            {"n": 3, "shop": "Coop", "product": "Basmati", "price": 0},  # no price
            "nonsense",
        ],
        "note": "Prices from the shops' offer pages this week.",
    }) + "\n```"  # fmt: skip
    r = api.post("/api/grocery/offers")
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["dropped"] == 4 and res["note"].startswith("Prices from")
    milk, bananas, rice = res["items"]
    assert [o["shop"] for o in milk["offers"]] == ["Willys", "ICA"]  # cheapest first
    cheap = milk["offers"][0]
    assert cheap["cheapest"] and cheap["price"] == "12.90" and cheap["offer"] is True
    assert cheap["valid_until"] == "2026-11-01"
    assert cheap["source"] == "https://www.willys.se/erbjudanden"  # no URL: the search's source
    assert milk["usual"] == "15.00" and milk["usual_shop"] == "ICA"  # 30 kr for 2 on receipts
    assert milk["below_usual"] is True
    assert bananas["offers"][0]["shop"] == "Lidl" and bananas["below_usual"] is False
    assert rice["offers"] == []
    assert res["best_shop"] == "Willys"  # a tie with Lidl: the first item decides

    sent = json.loads(web.calls[-1].content)
    ask = sent["messages"][1]["content"]
    assert "1. Milk\n2. Bananas\n3. Basmati rice" in ask and "Stockholm" in ask
    assert sent["search_recency_filter"] == "week"
    assert "30.00" not in ask and "b-0001" not in ask  # no prices or receipts go out
    assert api.get("/api/grocery/offers").json()["last"]["items"][0]["name"] == "Milk"
    assert KEY not in (data_dir / "logs" / "search.jsonl").read_text("utf-8")
    assert not (data_dir / "offers.md").exists()  # nothing is saved


def test_an_answer_that_is_not_json_is_shown_as_text(api, web):
    fill(api)
    web.reply = "**Willys** has milk for 12.90 kr this week [1]."
    res = api.post("/api/grocery/offers").json()
    assert res["items"] == [] and res["answer"] == "Willys has milk for 12.90 kr this week."
    assert res["sources"][0]["url"] == "https://www.willys.se/erbjudanden"


def test_perplexity_errors_are_clear(api, web):
    fill(api)
    web.status = 429
    r = api.post("/api/grocery/offers")
    assert r.status_code == 429 and "rate limiting" in r.json()["detail"]
    assert KEY not in r.text
