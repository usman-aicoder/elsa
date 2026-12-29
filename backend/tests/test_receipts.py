"""Receipts: reading, the receipts.md format, and the scan -> check -> save flow.
The OCR is a fake that returns fixed text; the reading rules are tested on real-looking text."""

import json
import os
import time
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.ai import receipt_reader as reader
from app.integrations.ocr import OcrError
from app.storage.receipts import (
    Receipt,
    ReceiptItem,
    parse_receipts,
    remove_receipt,
    render_receipt,
)
from tests.conftest import make_client, ollama_up

NOW = datetime(2026, 10, 30, 14, 5, tzinfo=ZoneInfo("Europe/Stockholm"))
TODAY = date(2026, 10, 30)
CATEGORIES = ["groceries", "transport", "eating out", "home", "health", "other"]

ICA = """ICA Maxi Alby
Alby Torg 3, 145 63 Norsborg
Tel: 08-123 45 67
Org.nr 556012-3456
KVITTO
Mjölk Arla 1,5l            14,90
Bananer Ekologiska
 0,845 kg x 24,90 kr/kg    21,04
Bröd Pågen Lantbröd
2 st x 16,25               32,50
Kycklingfilé               89,00
Rabatt Kyckling           -10,00
Pant                        2,00
Tvättmedel Via             59,90
Totalt 6 varor            209,34
Att betala                209,34 SEK
Moms 12%                   22,50
Visa                      209,34
2026-10-28 14:32
Tack för besöket"""

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 300


# --- reading -----------------------------------------------------------------------------------


def test_a_swedish_grocery_receipt_is_read_into_items_and_a_total():
    p = reader.parse(ICA, TODAY, "SEK")
    reader.categorize(p, CATEGORIES, {})
    assert p.store == "ICA Maxi Alby" and p.day == date(2026, 10, 28)
    assert p.total == Decimal("209.34") and p.warnings == []
    rows = [(i.name, i.qty, i.amount, i.category) for i in p.items]
    assert rows == [
        ("Mjölk Arla 1,5l", 1, Decimal("14.90"), "groceries"),
        ("Bananer Ekologiska", Decimal("0.845"), Decimal("21.04"), "groceries"),
        ("Bröd Pågen Lantbröd", 2, Decimal("32.50"), "groceries"),
        ("Kycklingfilé", 1, Decimal("89.00"), "groceries"),
        ("Rabatt Kyckling", 1, Decimal("-10.00"), "groceries"),  # with what it discounts
        ("Pant", 1, Decimal("2.00"), "groceries"),
        ("Tvättmedel Via", 1, Decimal("59.90"), "home"),
    ]


def test_items_that_do_not_add_up_to_the_total_are_flagged_not_fixed():
    p = reader.parse(ICA.replace("14,90", "4,90"), TODAY, "SEK")
    assert p.total == Decimal("209.34")  # what the receipt says wins
    assert any("add up to 199.34" in w for w in p.warnings)


def test_a_missing_total_is_the_items_added_up_and_says_so():
    text = "Corner Cafe\nCappuccino   3.50\nCroissant   2.80\n12/20/2025"
    p = reader.parse(text, TODAY, "SEK")
    reader.categorize(p, CATEGORIES, {})
    assert p.total == Decimal("6.30") and p.day == date(2025, 12, 20)  # month first when it must be
    assert any("could not find the total" in w for w in p.warnings)
    assert {i.category for i in p.items} == {"eating out"}  # a café


def test_thousands_decimals_and_vat_letters():
    p = reader.parse("Biltema\nVerktygslåda   1 234,50 A\nSumma   1 234,50", TODAY, "SEK")
    assert p.items[0].amount == Decimal("1234.50") and p.total == Decimal("1234.50")


def test_a_date_in_the_future_or_long_ago_is_not_believed():
    assert reader.read_date("2031-01-01 and 2010-05-05", TODAY) is None
    assert reader.read_date("Datum 21.10.2026", TODAY) == date(2026, 10, 21)
    assert reader.read_date("3 dec 2025", TODAY) == date(2025, 12, 3)


def test_what_the_person_chose_before_beats_the_word_lists():
    p = reader.parse("ICA\nPant   2,00\nMjölk   10,00\nTotalt  12,00", TODAY, "SEK")
    memory = reader.learn([("Pant", "other"), ("Pant", "other"), ("Pant", "groceries")])
    reader.categorize(p, CATEGORIES, memory)
    assert [i.category for i in p.items] == ["other", "groceries"]


def test_only_the_persons_own_categories_are_used():
    p = reader.parse("Apotek Hjärtat\nAlvedon  45,00\nSumma  45,00", TODAY, "SEK")
    reader.categorize(p, ["groceries", "other"], {})  # no "health" category
    assert p.items[0].category == "other"


# --- the file -----------------------------------------------------------------------------------


def test_receipts_md_round_trips_and_bad_lines_become_warnings():
    r = Receipt(
        id="b-a1b2", date=date(2026, 10, 28), total=Decimal("209.34"), currency="SEK",
        store="ICA Maxi", file="receipts/2026/10/b-a1b2.jpg", expense_ids=["x-9f31", "x-77aa"],
        items=[ReceiptItem(name="Mjölk", qty=Decimal(1), amount=Decimal("14.90"),
                           category="groceries"),
               ReceiptItem(name="Bananer", qty=Decimal("0.845"), amount=Decimal("21.04"),
                           category="groceries")],
    )  # fmt: skip
    text = "# Receipts\n" + "\n".join(render_receipt(r)) + "\n- b-0000 | not-a-date | 1 | SEK | X\n"
    text += "  - orphan | 1 | 1.00 | groceries\n"
    parsed = parse_receipts(text)
    assert parsed.items == [r]
    assert len(parsed.warnings) == 2
    assert render_receipt(r)[0].endswith("| ICA Maxi | receipts/2026/10/b-a1b2.jpg | x-9f31,x-77aa")
    kept = remove_receipt(text.splitlines(), "b-a1b2")
    assert not any("b-a1b2" in line or "Mjölk" in line for line in kept)


# --- the flow -----------------------------------------------------------------------------------


class FakeOcr:
    def __init__(self, text: str = ICA):
        self.text, self.photos, self.broken = text, 0, False

    def installed_languages(self):
        return [] if self.broken else ["eng", "swe"]

    def can_read_pdf(self):
        return True

    @staticmethod
    def tidy(data: bytes) -> bytes:
        return data

    def read_photo(self, jpeg: bytes) -> str:
        if self.broken:
            raise OcrError("Reading photos is not set up on this Pi: install Tesseract.")
        self.photos += 1
        return self.text

    def read_pdf(self, data: bytes):
        return self.text, False


class Provider:
    def __init__(self):
        self.calls: list[httpx.Request] = []
        self.reply = httpx.Response(200, json={"content": [{"type": "text", "text": "{}"}]})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if "anthropic.com" in request.url.host:
            self.calls.append(request)
            return self.reply
        return ollama_up(request)


@pytest.fixture
def provider():
    return Provider()


@pytest.fixture
def ocr():
    return FakeOcr()


@pytest.fixture
def api(data_dir, ocr, provider):
    with make_client(provider, data_dir=data_dir, clock=lambda: NOW) as c:
        c.app.state.receipts.ocr = ocr
        yield c


def files(data_dir):
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(data_dir.glob("*.md"))}


def scan(api, data=JPEG):
    resp = api.post("/api/receipts/scan", content=data)
    assert resp.status_code == 200, resp.text
    return resp.json()


def body(draft, **over):
    items = [{"name": i["name"], "qty": i["qty"], "amount": i["amount"], "category": i["category"]}
             for i in draft["items"]]  # fmt: skip
    base = {"draft_id": draft["draft_id"], "date": draft["date"], "store": draft["store"],
            "total": draft["total"], "split": False, "category": "groceries",
            "items": items}  # fmt: skip
    return base | over


def test_scanning_proposes_and_saves_nothing_but_the_waiting_file(api, data_dir):
    before = files(data_dir)
    draft = scan(api)
    assert draft["store"] == "ICA Maxi Alby" and draft["date"] == "2026-10-28"
    assert draft["total"] == "209.34" and draft["method"] == "ocr" and draft["warnings"] == []
    assert [i["category"] for i in draft["items"]][-1] == "home"
    assert files(data_dir) == before  # no expense, no receipts.md
    assert api.get(f"/api/receipts/pending/{draft['draft_id']}/file").content == JPEG


def test_saving_one_expense_for_the_receipt_and_the_items_beside_it(api, data_dir):
    draft = scan(api)
    resp = api.post("/api/receipts", json=body(draft))
    assert resp.status_code == 201, resp.text
    saved = resp.json()
    (expense,) = saved["expenses"]
    assert expense["amount"] == "209.34" and expense["category"] == "groceries"
    assert expense["note"] == "ICA Maxi Alby" and expense["date"] == "2026-10-28"
    receipt = saved["receipt"]
    assert receipt["file"] == f"receipts/2026/10/{receipt['id']}.jpg"
    assert receipt["expense_ids"] == [expense["id"]] and len(receipt["items"]) == 7
    text = files(data_dir)["receipts.md"]
    assert f"- {receipt['id']} | 2026-10-28 | 209.34 | SEK | ICA Maxi Alby |" in text
    assert "  - Mjölk Arla 1,5l | 1 | 14.90 | groceries" in text
    assert (data_dir / receipt["file"]).read_bytes() == JPEG
    assert api.get(f"/api/receipts/pending/{draft['draft_id']}/file").status_code == 404
    assert api.get(f"/api/receipts/{receipt['id']}/file").content == JPEG
    assert [r["id"] for r in api.get("/api/receipts").json()] == [receipt["id"]]


def test_splitting_makes_one_expense_per_category(api):
    draft = scan(api)
    saved = api.post("/api/receipts", json=body(draft, split=True)).json()
    by = {e["category"]: e["amount"] for e in saved["expenses"]}
    assert by == {"groceries": "149.44", "home": "59.90"}  # 14.90+21.04+32.50+89-10+2 and the soap
    assert sum(Decimal(v) for v in by.values()) == Decimal("209.34")


def test_an_unknown_category_saves_nothing_at_all(api, data_dir):
    draft = scan(api)
    before = files(data_dir)
    items = body(draft)["items"]
    items[0]["category"] = "yachts"
    resp = api.post("/api/receipts", json=body(draft, items=items))
    assert resp.status_code == 422 and "yachts" in resp.json()["detail"]
    assert files(data_dir) == before
    assert api.get(f"/api/receipts/pending/{draft['draft_id']}/file").status_code == 200  # kept


def test_deleting_a_receipt_keeps_the_expense_unless_asked(api, data_dir):
    first = api.post("/api/receipts", json=body(scan(api))).json()
    second = api.post("/api/receipts", json=body(scan(api))).json()
    r1, r2 = first["receipt"], second["receipt"]
    assert api.delete(f"/api/receipts/{r1['id']}").status_code == 204
    assert not (data_dir / r1["file"]).exists() and (data_dir / r2["file"]).exists()
    assert first["expenses"][0]["id"] in files(data_dir)["expenses.md"]  # still counted
    assert api.delete(f"/api/receipts/{r2['id']}?expenses=true").status_code == 204
    assert second["expenses"][0]["id"] not in files(data_dir)["expenses.md"]
    assert api.get("/api/receipts").json() == []


def test_a_receipt_typed_in_by_hand_needs_no_photo(api):
    resp = api.post("/api/receipts", json={"date": "2026-10-29", "store": "Market", "total": "55",
                                           "category": "groceries",
                                           "items": [{"name": "Apples", "amount": "55",
                                                      "category": "groceries"}]})  # fmt: skip
    assert resp.status_code == 201 and resp.json()["receipt"]["file"] == ""


def test_what_i_chose_before_is_used_next_time(api):
    draft = scan(api)
    items = body(draft)["items"]
    next(i for i in items if i["name"] == "Pant")["category"] = "other"
    api.post("/api/receipts", json=body(draft, items=items))
    again = scan(api)
    assert next(i for i in again["items"] if i["name"] == "Pant")["category"] == "other"


def test_a_pdf_with_text_is_read_without_ocr(api, ocr):
    draft = scan(api, b"%PDF-1.4 fake")
    assert draft["method"] == "pdf-text" and draft["file_kind"] == "pdf"
    assert ocr.photos == 0
    saved = api.post("/api/receipts", json=body(draft)).json()["receipt"]
    assert saved["file"].endswith(".pdf")


def test_what_cannot_be_used_is_refused_with_a_reason(api, ocr):
    assert api.post("/api/receipts/scan", content=b"hello").status_code == 415
    assert (
        api.post("/api/receipts/scan", content=JPEG + b"0" * (12 * 1024 * 1024)).status_code == 413
    )
    ocr.broken = True
    resp = api.post("/api/receipts/scan", content=JPEG)
    assert resp.status_code == 503 and "Tesseract" in resp.json()["detail"]
    assert api.get("/api/receipts/status").json()["photos"] is False


def test_a_waiting_file_can_be_dropped_and_old_ones_are_swept(api, data_dir):
    old = scan(api)
    path = next((data_dir / "receipts" / "pending").glob(f"{old['draft_id']}.*"))
    long_ago = time.time() - 3 * 24 * 3600
    os.utime(path, (long_ago, long_ago))
    new = scan(api)  # scanning sweeps the pending folder
    assert not path.exists()
    assert api.delete(f"/api/receipts/pending/{new['draft_id']}").status_code == 204
    assert api.get(f"/api/receipts/pending/{new['draft_id']}/file").status_code == 404


# --- the frontier model reads the picture -------------------------------------------------------

ANSWER = {"store": "ICA Maxi", "date": "2026-10-27", "total": 30.4, "currency": "SEK",
          "items": [{"name": "Mjölk", "qty": 1, "amount": 14.9, "category": "groceries"},
                    {"name": "Diskmedel", "qty": 1, "amount": 15.5,
                     "category": "home"}]}  # fmt: skip


def switch_on(api):
    resp = api.put("/api/settings/frontier", json={"provider": "anthropic", "model": "claude-x1",
                                                   "key": "sk-ant-secret-key-1234567890",
                                                   "receipts": True})  # fmt: skip
    assert resp.status_code == 200 and resp.json()["receipts"] is True


def test_with_the_switch_on_the_frontier_model_reads_the_picture_not_the_pi(api, ocr, provider):
    switch_on(api)
    provider.reply = httpx.Response(
        200, json={"content": [{"type": "text", "text": "Here: " + json.dumps(ANSWER)}]}
    )
    draft = scan(api)
    assert draft["method"] == "frontier" and draft["store"] == "ICA Maxi"
    got = [(i["name"], i["category"]) for i in draft["items"]]
    assert got == [("Mjölk", "groceries"), ("Diskmedel", "home")]
    assert ocr.photos == 0 and api.get("/api/receipts/status").json()["frontier"] is True
    (call,) = provider.calls
    sent = json.loads(call.content)
    block = sent["messages"][0]["content"][0]
    assert block["type"] == "image" and block["source"]["media_type"] == "image/jpeg"


def test_a_failing_frontier_model_is_shown_and_local_ocr_does_not_step_in(api, ocr, provider):
    switch_on(api)
    provider.reply = httpx.Response(401, json={"error": {"message": "key expired"}})
    resp = api.post("/api/receipts/scan", content=JPEG)
    assert resp.status_code == 502 and "key expired" in resp.json()["detail"]
    assert ocr.photos == 0


def test_an_unreadable_frontier_answer_is_an_error_not_an_empty_receipt(api, provider):
    switch_on(api)
    provider.reply = httpx.Response(200, json={"content": [{"type": "text", "text": "sorry"}]})
    resp = api.post("/api/receipts/scan", content=JPEG)
    assert resp.status_code == 502 and "not a readable receipt" in resp.json()["detail"]


def test_switched_off_again_the_pi_reads_receipts(api, ocr, provider):
    switch_on(api)
    api.put("/api/settings/frontier", json={"provider": "anthropic", "model": "claude-x1",
                                            "receipts": False})  # fmt: skip
    assert scan(api)["method"] == "ocr" and provider.calls == []


# --- real receipts ----------------------------------------------------------------------------
# Two photos taken on a table and an e-receipt PDF, as the Pi read them (tests/receipt_samples.py).


def read(text):
    p = reader.parse(text, date(2026, 12, 24), "SEK")
    reader.categorize(p, CATEGORIES, {})
    return p


def test_the_ica_e_receipt_is_read_exactly_even_with_two_totals():
    from tests.receipt_samples import ICA_PDF

    p = read(ICA_PDF)
    assert p.store == "ICA Supermarket Salem" and p.day == date(2026, 12, 22)
    assert len(p.items) == 14 and p.total == Decimal("443.86")
    assert sum(i.amount for i in p.items) == p.total  # the card slip's 393.86 is not the total
    lax = next(i for i in p.items if i.name == "Laxfilé")
    assert (lax.qty, lax.amount) == (Decimal("1.32"), Decimal("275.19"))
    assert [i.amount for i in p.items if i.amount < 0] == [Decimal("-104.65"), Decimal("-4.95")]
    assert all("Moms" not in i.name and "rabatt" not in i.name.lower() for i in p.items)
    assert p.warnings == ["The receipt also shows 393.86; a card amount can be lower when "
                          "points or vouchers were used."]  # fmt: skip


def test_a_noisy_willys_photo_is_read_and_a_misread_total_is_not_trusted():
    from tests.receipt_samples import WILLYS_PHOTO

    p = read(WILLYS_PHOTO)
    assert p.store == "WILLY:S TUMBA" and len(p.items) == 14
    assert [i.name for i in p.items][:3] == ["HALKIDIKI OLIVER UK", "MAJS 3P", "SUPER CRUNCH 750G"]
    assert next(i for i in p.items if i.name.startswith("LAXFIL")).qty == 1  # 4X125G is a size
    gurka = next(i for i in p.items if i.name == "GURKA IMPORT")
    assert (gurka.qty, gurka.amount) == (3, Decimal("44.70"))
    assert next(i for i in p.items if i.name.startswith("Rabatt")).amount == Decimal("-15.00")
    assert p.total == Decimal("410.49") == sum(i.amount for i in p.items)  # "0,49" was misread
    assert any("0.49" in w and "misread" in w for w in p.warnings)


def test_a_long_creased_receipt_with_prices_far_from_the_names():
    from tests.receipt_samples import LONG_PHOTO

    p = read(LONG_PHOTO)
    names = [i.name for i in p.items]
    assert len(p.items) == 20 and p.store == ""
    assert names[:5] == ["Paratha", "KYCKLINGBEN", "KYCKLINGFILE", "HEL KYCKLING", "BASMATI RIS"]
    assert not any("KAMPANJ" in n or "FOR19" in n for n in names)  # a campaign tag is not a product
    by = {i.name: i for i in p.items}
    assert by["KYCKLINGBEN"].amount == Decimal("39.95")  # the price, not the struck-out old one
    assert (by["GURKA"].qty, by["GURKA"].amount) == (2, Decimal("16.95"))
    assert (by["HEL KYCKLING"].qty, by["HEL KYCKLING"].amount) == (
        Decimal("1.660"),
        Decimal("61.33"),
    )
    assert all(i.amount > 0 for i in p.items)  # the "2 för" explanation lines are not items
    assert any("could not find the total" in w for w in p.warnings)  # said, not guessed


def test_a_total_that_cannot_be_right_is_not_used():
    text = "Shop\nApples  10,00\nBread  20,00\nTotalt  -3,00\nAtt betala  1,00"
    p = reader.parse(text, TODAY, "SEK")
    assert p.total == Decimal("30.00") and any("misread" in w for w in p.warnings)


# --- reading one receipt again with the frontier model ----------------------------------------


def save_key(api, receipts=False):
    resp = api.put("/api/settings/frontier", json={"provider": "anthropic", "model": "claude-x1",
                                                   "key": "sk-ant-secret-key-1234567890",
                                                   "receipts": receipts})  # fmt: skip
    assert resp.status_code == 200


def test_one_receipt_can_be_read_again_by_the_frontier_model_on_request(api, ocr, provider):
    assert api.get("/api/receipts/status").json()["frontier_ready"] is False
    draft = scan(api)
    assert draft["method"] == "ocr"
    resp = api.post(f"/api/receipts/pending/{draft['draft_id']}/frontier")
    assert resp.status_code == 409 and "API key" in resp.json()["detail"]  # no key: nothing sent
    save_key(api)  # the switch stays OFF: this is a single, asked-for read
    assert api.get("/api/receipts/status").json()["frontier_ready"] is True
    provider.reply = httpx.Response(
        200, json={"content": [{"type": "text", "text": json.dumps(ANSWER)}]}
    )
    again = api.post(f"/api/receipts/pending/{draft['draft_id']}/frontier").json()
    assert again["draft_id"] == draft["draft_id"] and again["method"] == "frontier"
    assert again["total"] == "30.40" and len(provider.calls) == 1
    assert scan(api)["method"] == "ocr" and len(provider.calls) == 1  # the next one is local again
    saved = api.post("/api/receipts", json=body(again))  # and the new reading is what gets saved
    assert saved.status_code == 201 and saved.json()["receipt"]["store"] == "ICA Maxi"


def test_reading_again_a_receipt_that_is_gone_says_so(api):
    save_key(api)
    resp = api.post("/api/receipts/pending/d-000000000000/frontier")
    assert resp.status_code == 404


# --- expenses are linked to their receipts ---------------------------------------------------


def test_an_expense_made_from_a_receipt_says_which_one(api):
    saved = api.post("/api/receipts", json=body(scan(api), split=True)).json()
    receipt_id = saved["receipt"]["id"]
    rows = api.get("/api/expenses?from=2026-10-01&to=2026-10-31").json()
    linked = {x["id"]: x["receipt_id"] for x in rows if x["receipt_id"]}
    assert linked == {e["id"]: receipt_id for e in saved["expenses"]}  # both category expenses
    assert any(x["receipt_id"] is None for x in rows)  # the sample's own expenses have none


def test_deleting_an_expense_unlinks_it_but_keeps_the_receipt_and_its_items(api, data_dir):
    saved = api.post("/api/receipts", json=body(scan(api), split=True)).json()
    first, second = (e["id"] for e in saved["expenses"])
    assert api.delete(f"/api/expenses/{first}").status_code == 204
    (receipt,) = api.get("/api/receipts").json()
    assert receipt["expense_ids"] == [second] and len(receipt["items"]) == 7
    assert "  - Mjölk Arla 1,5l | 1 | 14.90 | groceries" in (data_dir / "receipts.md").read_text(
        "utf-8"
    )
    api.delete(f"/api/expenses/{second}")
    assert api.get("/api/receipts").json()[0]["expense_ids"] == []
    assert not any(
        x["receipt_id"] for x in api.get("/api/expenses?from=2026-10-01&to=2026-10-31").json()
    )


# --- a receipt is managed from its expense: add later, replace, remove -----------------------


def an_expense(api, amount="209.34", note="ICA"):
    made = api.post("/api/expenses", json={"date": "2026-10-28", "amount": amount,
                                           "category": "groceries", "note": note})  # fmt: skip
    assert made.status_code == 201
    return made.json()["id"]


def attach(api, expense_id, **over):
    return api.post("/api/receipts", json=body(scan(api), expense_id=expense_id, **over))


def test_a_receipt_can_be_added_later_to_an_expense_that_exists(api, data_dir):
    expense_id = an_expense(api)
    before = (data_dir / "expenses.md").read_text("utf-8")
    saved = attach(api, expense_id)
    assert saved.status_code == 201, saved.text
    receipt = saved.json()["receipt"]
    assert receipt["expense_ids"] == [expense_id] and len(receipt["items"]) == 7
    assert (data_dir / receipt["file"]).read_bytes() == JPEG
    assert (data_dir / "expenses.md").read_text("utf-8") == before  # the expense is untouched
    rows = api.get("/api/expenses?from=2026-10-28&to=2026-10-28").json()
    assert next(x for x in rows if x["id"] == expense_id)["receipt_id"] == receipt["id"]


def test_an_expense_that_has_a_receipt_asks_before_taking_another(api):
    expense_id = an_expense(api)
    first = attach(api, expense_id).json()["receipt"]
    refused = attach(api, expense_id)
    assert refused.status_code == 422 and "already has a receipt" in refused.json()["detail"]
    swapped = attach(api, expense_id, replace=True)
    assert swapped.status_code == 201
    (kept,) = api.get("/api/receipts").json()  # one receipt for it: the new one
    assert kept["id"] == swapped.json()["receipt"]["id"] != first["id"]
    assert kept["expense_ids"] == [expense_id]


def test_removing_a_receipt_keeps_the_expense_and_a_new_one_can_follow(api, data_dir):
    expense_id = an_expense(api)
    receipt = attach(api, expense_id).json()["receipt"]
    assert api.delete(f"/api/receipts/{receipt['id']}").status_code == 204
    assert not (data_dir / receipt["file"]).exists()
    assert expense_id in (data_dir / "expenses.md").read_text("utf-8")
    assert attach(api, expense_id).status_code == 201  # add a new one afterwards


def test_attaching_to_an_expense_that_is_gone_is_refused(api):
    assert attach(api, "x-dead").status_code == 404


def test_the_expense_candidates_for_a_receipt_are_the_closest_ones_without_one(api):
    expense_id = an_expense(api, "209.34")
    an_expense(api, "15.00")
    first = api.app.state.receipts.attachable(Decimal("209.34"), date(2026, 10, 28))
    assert first[0].id == expense_id  # the same amount, the same day
    attach(api, expense_id)
    again = api.app.state.receipts.attachable(Decimal("209.34"), date(2026, 10, 28))
    assert expense_id not in [x.id for x in again]  # it has one now


def test_remove_the_receipt_of_an_expense_from_chat_is_a_card_naming_it(api, data_dir):
    expense_id = an_expense(api, note="Zebra shop")
    receipt = attach(api, expense_id).json()["receipt"]
    resp = api.post("/api/command", json={"text": "delete the receipt of the zebra shop expense"})
    body_, (card,) = resp.json(), resp.json()["items"]
    assert card["type"] == "card" and card["tool"] == "delete_item"
    assert "the receipt (7 items) of the expense" in card["question"]
    assert card["question"].endswith("The expense stays.")
    assert api.get("/api/receipts").json() != []  # nothing yet
    confirm = {"command_id": body_["id"], "tool": "delete_item", "read_args": card["read_args"]}
    done = api.post("/api/command/confirm", json=confirm).json()
    assert done["message"].startswith("Removed the receipt")
    assert api.get("/api/receipts").json() == []
    assert expense_id in (data_dir / "expenses.md").read_text("utf-8")
    assert not (data_dir / receipt["file"]).exists()


def test_an_expense_without_a_receipt_says_so_in_chat(api):
    an_expense(api, note="Zebra shop")
    text = "remove the receipt of the zebra shop expense"
    (item,) = api.post("/api/command", json={"text": text}).json()["items"]
    assert item["type"] == "refusal" and "has no receipt" in item["message"]


def test_a_garbled_total_line_is_not_taken_for_a_product():
    from tests.receipt_samples import WILLYS_PHOTO

    # the bold "Totalt 410,49 SEK" came out as "är 410,49": it equals everything above it
    text = WILLYS_PHOTO.replace("Totalt        | 0,49  SEK    N", "är 410,49")
    p = read(text)
    assert len(p.items) == 14 and all(i.name != "är" for i in p.items)
    assert p.total == Decimal("410.49") == sum(i.amount for i in p.items)
    assert not any("add up" in w for w in p.warnings)
