"""Cheaper offers for the shopping list, found with a Perplexity web search.

Only when the person presses the button: the product names on the open list (at most
`MAX_ITEMS`), the shops and the city go out, nothing else (no names, no receipts, no prices).
Perplexity is asked for this week's prices as JSON; code then decides what is shown: a row must
be for one of the asked items, at one of the asked shops, with a believable price, or it is
dropped. Code sorts by price, marks the cheapest shop for each item and compares with what the
receipts say is usually paid. Nothing is saved; the last answer is kept in memory for a day.
"""

import json
import re
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel

from app.ai import products as words
from app.integrations.perplexity import Perplexity, Source, plain
from app.services.actions import Invalid
from app.services.grocery import GroceryService

MAX_ITEMS = 15
SHOPS = ["Willys", "ICA", "Coop", "Lidl", "Hemköp"]
GROCERS = {"Willys", "ICA", "Coop", "Lidl", "Hemköp", "City Gross", "Tempo"}
MAX_PRICE = Decimal(5000)
KEEP_HOURS = 24
BELOW = Decimal("0.95")  # below what is usually paid: at least 5 % less

SYSTEM = (
    "You look up current grocery prices and weekly offers (veckans erbjudanden, extrapriser) in "
    "Swedish supermarkets. Use the shops' own websites and offer pages when you can. Answer with "
    "one JSON object only, no other text."
)
ASK = """Shopping list (numbered):
{items}

Shops: {shops}. City: {city}, Sweden. Today: {today}.

For each item, find this week's price at as many of these shops as you can, preferring a
product on offer this week. Prices in SEK. Answer with JSON:
{{"rows": [{{"n": <item number>, "shop": "<one of the shops>", "product": "<the product as the
shop names it, with brand and size>", "price": <SEK, number>, "unit": "<e.g. 1.5 l, 1 kg,
per kg, 12-pack>", "offer": <true if a campaign price this week>, "offer_text": "<e.g. 2 för
30 kr, or member price; empty if none>", "valid_until": "<YYYY-MM-DD or empty>", "source":
"<the page's URL>"}}], "note": "<one short sentence on how reliable this is>"}}
Leave an item out rather than guess a price."""


class Offer(BaseModel):
    shop: str
    product: str
    price: Decimal
    unit: str
    offer: bool
    offer_text: str
    valid_until: date | None
    source: str | None
    cheapest: bool = False


class ItemOffers(BaseModel):
    name: str
    qty: Decimal
    usual: Decimal | None  # about what one costs, from the receipts
    usual_shop: str | None
    offers: list[Offer]  # cheapest first
    below_usual: bool  # the cheapest found is at least 5 % under the usual price


class OfferResult(BaseModel):
    at: datetime
    city: str
    shops: list[str]
    items: list[ItemOffers]
    best_shop: str | None  # the shop that is cheapest for the most items
    note: str
    answer: str  # only when the answer could not be read as rows: the text as written
    sources: list[Source]
    dropped: int  # rows left out by the checks


class OffersView(BaseModel):
    send: list[str]  # what pressing the button sends
    more: int  # items on the list beyond MAX_ITEMS, not sent
    shops: list[str]
    city: str
    last: OfferResult | None


def _number(value) -> Decimal | None:
    if isinstance(value, bool):
        return None
    text = str(value).replace(",", ".").replace("kr", "").strip()
    text = re.sub(r"[^\d.]", "", text)
    try:
        n = Decimal(text)
    except InvalidOperation:
        return None
    return n.quantize(Decimal("0.01")) if 0 < n <= MAX_PRICE else None


def _day(value) -> date | None:
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        return None


def _text(value, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _url(value, sources: list[Source]) -> str | None:
    url = str(value or "").strip()
    if url.startswith(("https://", "http://")) and " " not in url:
        return url[:300]
    return sources[0].url if sources else None


def _rows(answer: str) -> tuple[list, str] | None:
    found = re.search(r"\{.*\}", answer or "", re.S)
    try:
        raw = json.loads(found.group(0)) if found else None
    except ValueError:
        return None
    if not isinstance(raw, dict) or not isinstance(raw.get("rows"), list):
        return None
    return raw["rows"], _text(raw.get("note"), 200)


class OfferService:
    def __init__(
        self,
        grocery: GroceryService,
        search: Perplexity,
        city: str,
        clock: Callable[[], datetime],
    ):
        self.grocery, self.search, self.city, self.clock = grocery, search, city, clock
        self._last: OfferResult | None = None

    def _wanted(self) -> list:
        return [i for i in self.grocery.state().items if i.status == "open"]

    def shops(self) -> list[str]:
        """The big chains, and any other grocer the receipts show they shop at."""
        seen = Counter(words.chain(r.store) for r in self.grocery.store.receipts().items)
        extra = [s for s, _ in seen.most_common() if s in GROCERS and s not in SHOPS]
        return [*SHOPS, *extra]

    def view(self) -> OffersView:
        items = self._wanted()
        last = self._last
        if last and self.clock() - last.at > timedelta(hours=KEEP_HOURS):
            last = self._last = None
        return OffersView(send=[i.name for i in items[:MAX_ITEMS]],
                          more=max(0, len(items) - MAX_ITEMS), shops=self.shops(),
                          city=self.city, last=last)  # fmt: skip

    async def find(self) -> OfferResult:
        """Raises Invalid (nothing on the list) or SearchError (Perplexity)."""
        items = self._wanted()[:MAX_ITEMS]
        if not items:
            raise Invalid("Put something on the shopping list first.")
        shops = self.shops()
        now = self.clock()
        ask = ASK.format(items="\n".join(f"{n}. {i.name}" for n, i in enumerate(items, 1)),
                         shops=", ".join(shops), city=self.city,
                         today=now.date().isoformat())  # fmt: skip
        found = await self.search.ask(SYSTEM, ask, max_tokens=2500, recency="week")
        parsed = _rows(found.answer)
        result = OfferResult(at=now, city=self.city, shops=shops, items=[], best_shop=None,
                             note="", answer="", sources=found.sources, dropped=0)  # fmt: skip
        if parsed is None:  # not JSON: show the text as Perplexity wrote it
            result.answer = plain(found.answer)[:3000]
            self._last = result
            return result
        rows, note = parsed
        by_name = {s.casefold(): s for s in shops}
        offers: dict[int, list[Offer]] = {}
        dropped = 0
        for row in rows:
            if not isinstance(row, dict):
                dropped += 1
                continue
            try:
                n = int(row.get("n"))
            except (TypeError, ValueError):
                n = 0
            shop = by_name.get(words.chain(_text(row.get("shop"), 40)).casefold())
            price = _number(row.get("price"))
            if not (1 <= n <= len(items)) or shop is None or price is None:
                dropped += 1
                continue
            offers.setdefault(n, []).append(Offer(
                shop=shop, product=_text(row.get("product"), 80) or items[n - 1].name,
                price=price, unit=_text(row.get("unit"), 30),
                offer=row.get("offer") is True, offer_text=_text(row.get("offer_text"), 80),
                valid_until=_day(row.get("valid_until")),
                source=_url(row.get("source"), found.sources)))  # fmt: skip
        out, cheapest_at = [], Counter()
        for n, line in enumerate(items, 1):
            rows_for = sorted(offers.get(n, []), key=lambda o: (o.price, not o.offer))
            usual = (line.price / line.qty).quantize(Decimal("0.01")) if line.price else None
            if rows_for:
                rows_for[0].cheapest = True
                cheapest_at[rows_for[0].shop] += 1
            below = bool(rows_for and usual and rows_for[0].price <= usual * BELOW)
            out.append(ItemOffers(name=line.name, qty=line.qty, usual=usual,
                                  usual_shop=line.shop, offers=rows_for,
                                  below_usual=below))  # fmt: skip
        result.items, result.note, result.dropped = out, note, dropped
        result.best_shop = cheapest_at.most_common(1)[0][0] if cheapest_at else None
        self._last = result
        return result
