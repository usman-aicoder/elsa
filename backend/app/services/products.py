"""The English catalogue of what was bought (products.md), and questions answered from it.

receipts.md holds the receipts as printed (Swedish, brands, sizes). This service turns every
item into an English name with a label ("Mjölk Arla 1,5l" -> milk, dairy & eggs) and keeps the
result in products.md: one line per item, rebuilt after every receipt change. Questions such as
"how many milk did we buy this month?" are counted here, in code, from that file; the same file
feeds the model's context and the grocery proposal. A name the dictionary does not know can be
translated by the frontier model, but only when the person presses the button.
"""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from statistics import median

from pydantic import BaseModel

from app.ai import products as words
from app.storage import writer
from app.storage.products import HEADER, NOTE, ProductRow, render_row
from app.storage.receipts import Receipt
from app.storage.store import DataStore

MAX_TRANSLATE = 60


class LabelTotal(BaseModel):
    label: str
    group: str
    total: Decimal
    items: int


class ShopTotal(BaseModel):
    shop: str
    total: Decimal
    trips: int


class Spending(BaseModel):
    """What the receipts of a period add up to, by label and by shop."""

    days: int
    total: Decimal
    labels: list[LabelTotal]
    shops: list[ShopTotal]
    unknown: int  # items still named as printed, waiting for a translation


@dataclass
class Answer:
    text: str
    items: int  # how many lines matched


def _num(d: Decimal) -> str:
    return format(d.normalize(), "f")


def _money(d: Decimal) -> str:
    return format(d.quantize(Decimal("0.01")), "f")


def _day(d: date) -> str:
    return f"{d.day} {d:%b}"


class ProductService:
    def __init__(self, store: DataStore, currency: str):
        self.store, self.currency = store, currency

    # -- building products.md ------------------------------------------------------------------

    def rows(self) -> list[ProductRow]:
        return self.store.products().items

    def _build(
        self, receipts: list[Receipt], extra: dict[str, tuple[str, str]]
    ) -> list[ProductRow]:
        """Rows for the receipts. A name the rules do not know keeps what an earlier translation
        (kept in the file) or `extra` said."""
        kept: dict[tuple[str, str, int], ProductRow] = {}
        seen: Counter = Counter()
        for row in self.rows():
            if row.label != "other":
                kept[(row.receipt, row.printed, seen[(row.receipt, row.printed)])] = row
            seen[(row.receipt, row.printed)] += 1
        out: list[ProductRow] = []
        for r in sorted(receipts, key=lambda r: (r.date, r.id)):
            count: Counter = Counter()
            shop = words.chain(r.store)
            for item in r.items:
                if item.amount <= 0 or words.NOT_A_PRODUCT.search(item.name):
                    continue
                p = words.classify(item.name)
                english, label = p.english, p.label
                if not p.known:
                    old = kept.get((r.id, item.name, count[item.name]))
                    if item.name in extra:
                        english, label = extra[item.name]
                    elif old:
                        english, label = old.english, old.label
                count[item.name] += 1
                out.append(ProductRow(receipt=r.id, date=r.date, shop=shop, english=english,
                                      qty=item.qty, amount=item.amount, label=label,
                                      printed=item.name))  # fmt: skip
        return out

    def sync(self, extra: dict[str, tuple[str, str]] | None = None) -> int:
        """Rebuild products.md from receipts.md. Returns how many lines it has."""
        rows = self._build(self.store.receipts().items, extra or {})
        lines = [HEADER, NOTE, "", *(render_row(r) for r in rows)]
        text = "\n".join(lines) + "\n"
        path = self.store.path("products.md")
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            writer.atomic_write(path, text)
            self.store.invalidate("products.md")
        return len(rows)

    async def translate(self, frontier) -> tuple[int, int]:
        """Ask the frontier model for the names the dictionary does not know. Returns
        (translated, still unknown). A failure is raised, not hidden."""
        names = self.unknown_names()
        if not names:
            return 0, 0
        found = await frontier.translate_products(names, list(words.LABELS))
        if found:
            self.sync(found)
        return len(found), len(self.unknown_names())

    def after_receipt(self, _receipt: object = None) -> None:
        self.sync()

    def unknown_names(self) -> list[str]:
        names = {r.printed for r in self.rows() if r.label == "other"}
        known = {r.printed for r in self.rows() if r.label != "other"}
        return sorted(names - known)[:MAX_TRANSLATE]

    # -- reading -----------------------------------------------------------------------------

    def between(self, start: date | None, end: date | None) -> list[ProductRow]:
        return [
            r
            for r in self.rows()
            if (start is None or r.date >= start) and (end is None or r.date <= end)
        ]

    def spending(self, start: date, end: date) -> Spending:
        rows = self.between(start, end)
        by_label: dict[str, list[ProductRow]] = defaultdict(list)
        by_shop: dict[str, list[ProductRow]] = defaultdict(list)
        for r in rows:
            by_label[r.label].append(r)
            by_shop[r.shop].append(r)
        labels = [
            LabelTotal(label=k, group=words.LABELS.get(k, "other"),
                       total=sum((r.amount for r in v), Decimal(0)), items=len(v))
            for k, v in by_label.items()
        ]  # fmt: skip
        shops = [
            ShopTotal(shop=k, total=sum((r.amount for r in v), Decimal(0)),
                      trips=len({(r.receipt) for r in v}))
            for k, v in by_shop.items()
        ]  # fmt: skip
        labels.sort(key=lambda x: -x.total)
        shops.sort(key=lambda x: -x.total)
        total = sum((x.total for x in labels), Decimal(0))
        unknown = sum(1 for r in rows if r.label == "other")
        return Spending(
            days=(end - start).days + 1, total=total, labels=labels, shops=shops, unknown=unknown
        )

    @staticmethod
    def _variants(term: str) -> set[str]:
        t = words.fold(term).strip()
        forms = {t}
        for suffix in ("es", "s"):
            if t.endswith(suffix) and len(t) > len(suffix) + 2:
                forms.add(t[: -len(suffix)])
        return forms

    def matches(self, row: ProductRow, term: str) -> bool:
        """Is this line "milk", "dairy", "ICA" or the Swedish word for it?"""
        forms = self._variants(term)
        english, printed = words.fold(row.english), words.fold(row.printed)
        label, shop = words.fold(row.label), words.fold(row.shop)
        asked = words.classify(term)
        for t in forms:
            if re.search(rf"\b{re.escape(t)}\b", english) or t == shop or t in printed:
                return True
            # a label by its name or first word ("dairy", "meat", "fruit"), or a whole group; not
            # any word inside it, or "eggs" would also be the milk and the cheese
            first = label.split(" ")[0]
            if len(t) >= 3 and (t in (label, first) or t == words.fold(row.group)):
                return True
            if t in ("veg", "vegetable", "vegetables") and row.label == "fruit & veg":
                return True
        return asked.known and asked.english == row.english

    def ask(self, term: str, start: date | None, end: date | None, label: str) -> Answer:
        """How much of `term` was bought in the period, from the catalogue."""
        rows = [r for r in self.between(start, end) if self.matches(r, term)]
        name = term.strip()
        if not rows:
            known = bool(self.rows())
            say = f"I found no {name} on your receipts {label}."
            if not known:
                say = "I have no receipts yet, so I can't tell. Add receipts under Expenses."
            return Answer(say, 0)
        qty = sum((r.qty for r in rows), Decimal(0))
        money = sum((r.amount for r in rows), Decimal(0))
        trips = sorted({r.date for r in rows})
        shops = Counter(r.shop for r in rows).most_common(2)
        first = f"{name.capitalize()} {label}: bought {_num(qty)}"
        if len({r.english for r in rows}) > 1 and len(rows) > 1:
            kinds = Counter(r.english for r in rows).most_common(4)
            first += " (" + ", ".join(f"{k} {_num(sum(x.qty for x in rows if x.english == k))}"
                                      for k, _ in kinds) + ")"  # fmt: skip
        first += f" on {len(trips)} day{'s' if len(trips) != 1 else ''}"
        parts = [first + f", {_money(money)} {self.currency}"]
        tail = f"Last bought {_day(trips[-1])}"
        if len(trips) >= 3:
            gaps = [(b - a).days for a, b in zip(trips, trips[1:], strict=False) if (b - a).days]
            if gaps:
                tail += f"; about every {round(median(gaps))} days"
        tail += " at " + " and ".join(s for s, _ in shops) + "."
        return Answer(parts[0] + ". " + tail, len(rows))

    def overview(self, start: date, end: date, label: str, shop: str | None = None) -> Answer:
        """What was bought in the period, by label (and, optionally, only at one shop)."""
        rows = self.between(start, end)
        if shop:
            rows = [r for r in rows if words.fold(r.shop) == words.fold(shop)]
        if not rows:
            return Answer(f"No receipts {label}" + (f" at {shop}" if shop else "") + ".", 0)
        by_label: dict[str, Decimal] = defaultdict(Decimal)
        for r in rows:
            by_label[r.label] += r.amount
        total = sum(by_label.values(), Decimal(0))
        lines = [f"Bought {label}" + (f" at {shop}" if shop else "") + f": {_money(total)} "
                 f"{self.currency} on {len({r.receipt for r in rows})} receipt(s)."]  # fmt: skip
        for k, v in sorted(by_label.items(), key=lambda kv: -kv[1]):
            top = Counter(r.english for r in rows if r.label == k).most_common(4)
            lines.append(f"• {k}: {_money(v)} {self.currency} ({', '.join(n for n, _ in top)})")
        return Answer("\n".join(lines), len(rows))

    def summary_lines(self, today: date, days: int = 60, limit: int = 40) -> list[str]:
        """For the model's context: what was bought lately, in English, counted."""
        rows = self.between(today - timedelta(days=days), today)
        if not rows:
            return []
        by_product: dict[str, list[ProductRow]] = defaultdict(list)
        for r in rows:
            by_product[r.english].append(r)
        lines = []
        for name, v in sorted(by_product.items(), key=lambda kv: -len(kv[1]))[:limit]:
            qty = sum((r.qty for r in v), Decimal(0))
            money = sum((r.amount for r in v), Decimal(0))
            days_bought = sorted({r.date for r in v})
            shop = Counter(r.shop for r in v).most_common(1)[0][0]
            lines.append(
                f"- {name} ({v[0].label}): {_num(qty)} bought on {len(days_bought)} days, "
                f"{_money(money)} {self.currency}, last {_day(days_bought[-1])}, mostly at {shop}"
            )
        return lines

    def usual_shop(self, english: str) -> str | None:
        shops = Counter(r.shop for r in self.rows() if r.english == english)
        return shops.most_common(1)[0][0] if shops else None
