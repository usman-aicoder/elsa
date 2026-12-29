"""The grocery assistant: what is usually bought, how often, and a proposed shopping list.

Everything that can be counted is counted here, in code, from the items on saved receipts
(receipts.md): how often a product is bought (the median days between purchases), when it was
last bought, the usual quantity and price. A small model cannot be trusted with intervals; the
proposal is a rule, so the same receipts always give the same list, and each suggestion says
why ("weekly, last bought 21 Dec").

The person steers it: items can be added, changed, ticked off and removed; "not now" hides a
product for two weeks, "never" for good, "always weekly" keeps it on every list. Those answers
are saved in grocery.md and shape every later proposal. A saved receipt ticks off what it
bought. Nothing here sends anything anywhere.
"""

import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from difflib import SequenceMatcher
from statistics import median

from pydantic import BaseModel

from app.ai import products as words
from app.ai.receipt_reader import _key
from app.services.actions import Invalid, NotFound
from app.services.products import ProductService, Spending
from app.storage import writer
from app.storage.grocery import CADENCES, HEADER, GroceryEntry, render_entry
from app.storage.receipts import Receipt
from app.storage.store import DataStore

CATEGORIES = {"groceries", "home"}  # what goes on a shopping list
NOT_PRODUCTS = re.compile(r"\b(?:pant|påse|pase|rabatt|retur|bag)\b|kasse\b|kassar\b", re.I)
HORIZON_DAYS = 7  # a proposal covers the coming week
MIN_GAP_DAYS = 3  # two purchases closer than this are one shopping trip
SKIP_DAYS = 14  # "not now"
ENOUGH_RECEIPTS, ENOUGH_DAYS = 3, 14  # before this the proposal says it is still learning
MAX_NAME = 60
STAPLES = {"salt", "water", "ice"}  # in a recipe, never worth a line on the list
MODIFIER_OR = re.compile(
    r"^(?:frozen|fresh|canned|dried|homemade)\s+or\s+(?:(?:frozen|fresh|canned|dried|homemade)\s+)?",
    re.I,
)
RECENT_DAYS = 3  # bought this recently: a recipe's ingredient is probably at home


@dataclass
class Habit:
    key: str
    name: str
    n: int  # separate days it was bought
    interval: float | None  # median days between purchases (None: bought once)
    cadence: str
    last: date
    qty: Decimal  # the usual quantity per purchase
    price: Decimal  # about what that costs
    english: str = ""  # "milk" for "Mjölk Arla 1,5l" (empty: not translated)
    label: str = "other"
    shop: str | None = None  # where it is usually bought
    printed: str = ""  # the name as printed on the receipt

    @property
    def due(self) -> date | None:
        return None if self.interval is None else self.last + timedelta(days=round(self.interval))


class GroceryLine(BaseModel):
    id: str
    name: str
    qty: Decimal
    status: str
    note: str
    price: Decimal | None = None
    label: str = "other"
    group: str = "other"
    shop: str | None = None


class GrocerySuggestion(BaseModel):
    name: str
    qty: Decimal
    note: str  # why: "weekly, last bought 21 Dec"
    price: Decimal | None = None
    label: str = "other"
    group: str = "other"
    shop: str | None = None
    printed: str | None = None  # as printed on the receipt, when that differs from `name`
    source: str = "habit"  # habit | meal


class GroceryRule(BaseModel):
    id: str
    kind: str
    name: str
    detail: str  # "until 20 Jan", "weekly", ""


class GroceryInfo(BaseModel):
    receipts: int  # receipts with groceries that were looked at
    days: int  # from the first to the last of them
    learning: bool  # too little history for a good proposal
    message: str
    planned_meals: int = 0  # meals in the coming week's food plan with ingredients


class GroceryState(BaseModel):
    items: list[GroceryLine]
    suggestions: list[GrocerySuggestion]
    rules: list[GroceryRule]
    estimate: Decimal  # about what the open items on the list cost
    info: GroceryInfo
    spending: Spending | None = None  # the last 30 days, by label and shop


def _title(name: str) -> str:
    name = " ".join(name.replace("|", " ").split())[:MAX_NAME]
    if name.isupper():
        name = name.lower()  # SHOUTING from a receipt
    return name[:1].upper() + name[1:]


# What people type in English, as the product is printed on a Swedish receipt (folded: no accents)
_SV = {
    "milk": "mjolk", "bread": "brod", "egg": "agg", "eggs": "agg", "cheese": "ost",
    "butter": "smor", "chicken": "kyckling", "rice": "ris", "potato": "potatis",
    "potatoes": "potatis", "tomato": "tomat", "tomatoes": "tomat", "cucumber": "gurka",
    "cucumbers": "gurka", "banana": "banan", "bananas": "banan", "apple": "apple",
    "apples": "apple", "orange": "apelsin", "oranges": "apelsin", "coffee": "kaffe",
    "salmon": "lax", "fish": "fisk", "meat": "kott", "juice": "juice", "water": "vatten",
    "soap": "tval", "detergent": "tvattmedel", "sugar": "socker", "flour": "mjol",
    "onion": "lok", "onions": "lok", "carrot": "morot", "carrots": "morot",
    "pepper": "paprika", "peppers": "paprika", "spinach": "spenat", "yogurt": "yoghurt",
    "yoghurt": "yoghurt", "cream": "gradde", "pasta": "pasta", "salt": "salt", "tea": "te",
    "chocolate": "choklad", "biscuits": "kex", "cookies": "kex", "ham": "skinka",
    "sausage": "korv", "sausages": "korv", "mince": "farsa", "toothpaste": "tandkram",
}  # fmt: skip


_BASE_WORDS = set(_SV.values())


def _fold(text: str) -> str:
    """Without accents or case: mjölk and mjolk are the same word."""
    return "".join(
        c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c)
    )


def _canon(key: str) -> list[str]:
    words = []
    for w in _fold(key).split():
        w = _SV.get(w, w)
        if len(w) > 4 and w.endswith(("er", "ar", "or", "en", "ne")):
            w = w[:-2]  # bananer -> banan, tomater -> tomat
        elif len(w) > 4 and w.endswith(("s", "a", "e")):
            w = w[:-1]
        words.append(w)
    return words


def _same(a: str, b: str) -> bool:
    """Two product keys that mean the same thing: "mjölk" and "mjölk arla", "bananas" and
    "bananer", "milk" and "mjölk arla 1,5l"."""
    wa, wb = _canon(a), _canon(b)
    if not wa or not wb:
        return False
    if wa == wb:
        return True
    pa, pb = words.classify(a), words.classify(b)
    if pa.known and pb.known:  # "milk" and "Mjölk Arla": one product in English
        return pa.english == pb.english
    return _words_match(wa, wb) or _words_match(wb, wa)


def _words_match(wa: list[str], wb: list[str]) -> bool:
    for x in wa:
        for y in wb:
            if len(x) >= 3 and (x == y or (x in _BASE_WORDS and x != "ost" and y.endswith(x))):
                return True  # "ris", or "agg" at the end of "frukostagg"
            if len(x) >= 4 and len(y) >= 4 and (x == y or x in y or y in x):
                return True
            if len(x) >= 5 and len(y) >= 5 and SequenceMatcher(None, x, y).ratio() >= 0.82:
                return True
    return False


def _nice(qty: Decimal) -> Decimal:
    if qty >= 5:
        return Decimal(round(qty))
    if qty == qty.to_integral():
        return qty.to_integral()
    return max(Decimal("0.5"), (qty * 2).quantize(Decimal(1)) / 2)  # a weight: half a unit


def _cadence(days: float) -> str:
    if days <= 9:
        return "weekly"
    if days <= 18:
        return "every 2 weeks"
    if days <= 45:
        return "monthly"
    return f"every {round(days / 30)} months"


def _short(d: date) -> str:
    return f"{d.day} {d:%b}"


def purchases(receipts: list[Receipt]) -> dict[str, list[tuple[date, Decimal, Decimal, str]]]:
    """product key -> [(day, quantity, money, printed name)], one entry per product per day."""
    found: dict[str, dict[date, list]] = {}
    for r in receipts:
        for i in r.items:
            if i.amount <= 0 or i.category not in CATEGORIES or NOT_PRODUCTS.search(i.name):
                continue
            key = _key(i.name)
            if not key:
                continue
            day = found.setdefault(key, {}).setdefault(r.date, [Decimal(0), Decimal(0), i.name])
            day[0] += i.qty
            day[1] += i.amount
            day[2] = i.name
    return {
        k: [(d, v[0], v[1], v[2]) for d, v in sorted(days.items())] for k, days in found.items()
    }


def habits(receipts: list[Receipt], catalog: dict | None = None) -> list[Habit]:
    """`catalog`: (receipt id, printed name) -> its products.md row, for the English name,
    label and shop (a translation the person asked for is kept there)."""
    catalog = catalog or {}
    shops: dict[str, Counter] = {}
    labelled: dict[str, tuple[str, str]] = {}
    for r in receipts:
        for i in r.items:
            key = _key(i.name)
            row = catalog.get((r.id, i.name))
            p = words.classify(i.name)
            english, label = (row.english, row.label) if row else (p.english, p.label)
            if label != "other":
                labelled[key] = (english, label)
            shops.setdefault(key, Counter())[words.chain(r.store)] += 1
    out = []
    for key, rows in purchases(receipts).items():
        days = [d for d, *_ in rows]
        gaps = [
            (b - a).days
            for a, b in zip(days, days[1:], strict=False)
            if (b - a).days >= MIN_GAP_DAYS
        ]
        qty = _nice(Decimal(str(median(float(q) for _, q, _, _ in rows))))
        unit = Decimal(str(median(float(m / q) for _, q, m, _ in rows if q > 0)))
        interval = float(median(gaps)) if gaps else None
        english, label = labelled.get(key, ("", "other"))
        shop = shops[key].most_common(1)[0][0] if shops.get(key) else None
        out.append(
            Habit(
                key=key,
                name=_title(english or rows[-1][3]),
                english=english,
                label=label,
                shop=shop,
                printed=_title(rows[-1][3]),
                n=len(rows),
                interval=interval,
                cadence=_cadence(interval) if interval else "once",
                last=days[-1],
                qty=qty,
                price=(unit * qty).quantize(Decimal("0.01")),
            )
        )
    return sorted(out, key=lambda h: (h.interval or 999, h.name))


def _reason(h: Habit, today: date) -> str:
    due = h.due
    late = f", due {_short(due)}" if due and due > today else ""
    return f"{h.cadence}, last bought {_short(h.last)}{late}"


class GroceryService:
    def __init__(
        self,
        store: DataStore,
        currency: str,
        clock: Callable[[], datetime],
        products: ProductService | None = None,
    ):
        self.store, self.currency, self.clock = store, currency, clock
        self.products = products

    def _today(self) -> date:
        return self.clock().date()

    # -- reading -----------------------------------------------------------------------------

    def habits(self) -> list[Habit]:
        catalog = {}
        if self.products:
            for row in self.products.rows():
                catalog.setdefault((row.receipt, row.printed), row)
        return habits(self.store.receipts().items, catalog)

    def _entries(self) -> list[GroceryEntry]:
        return self.store.grocery().items

    def suggest(
        self, today: date | None = None, horizon: int = HORIZON_DAYS
    ) -> list[GrocerySuggestion]:
        """What to put on the list for the coming week, from the habits and the person's
        answers. Never what is already on the open list."""
        today = today or self._today()
        entries = self._entries()
        listed = [_key(e.name) for e in entries if e.kind == "item" and e.status == "open"]
        never = [_key(e.name) for e in entries if e.kind == "never"]
        skipped = [
            _key(e.name) for e in entries if e.kind == "skip" and e.until and e.until > today
        ]
        always = {_key(e.name): e for e in entries if e.kind == "always"}
        out: list[GrocerySuggestion] = []
        used: set[str] = set()

        def blocked(key: str) -> bool:
            return any(_same(key, k) for k in [*listed, *never, *skipped])

        habits = self.habits()
        for h in habits:
            rule = next((r for k, r in always.items() if _same(h.key, k)), None)
            if rule:
                used.add(next(k for k in always if _same(h.key, k)))
                gap = CADENCES[rule.cadence]
                if h.last + timedelta(days=gap) > today + timedelta(days=horizon):
                    continue
                note = f"{rule.cadence} (you asked), last bought {_short(h.last)}"
            else:
                if h.interval is None or h.due is None or h.due > today + timedelta(days=horizon):
                    continue
                if (today - h.last).days > 3 * h.interval + horizon:
                    continue  # not bought for ages: probably not a habit any more
                note = _reason(h, today)
            if not any(_same(h.key, k) for k in never) and not blocked(h.key):
                out.append(self._suggestion(h, note))
        for key, rule in always.items():  # asked for, but never seen on a receipt
            if key not in used and not blocked(key):
                p = words.classify(rule.name)
                out.append(GrocerySuggestion(name=_title(rule.name), qty=Decimal(1),
                                      note=f"{rule.cadence} (you asked)", label=p.label,
                                      group=p.group))  # fmt: skip
        out += self._for_the_plan(today, horizon, out, blocked, habits)
        return sorted(out, key=lambda s: (s.group, s.label, s.name.casefold()))

    def _suggestion(self, h: Habit, note: str) -> GrocerySuggestion:
        p = words.classify(h.english or h.name)
        printed = h.printed if h.printed and h.printed.casefold() != h.name.casefold() else None
        return GrocerySuggestion(name=h.name, qty=h.qty, note=note, price=h.price, label=h.label,
                                 group=words.LABELS.get(h.label, p.group), shop=h.shop,
                                 printed=printed)  # fmt: skip

    def planned_ingredients(
        self, today: date, horizon: int = HORIZON_DAYS
    ) -> list[tuple[str, date, str, str]]:
        """(ingredient, day, meal, dish) for the meals planned in the coming days."""
        data, _ = self.store.food()
        out = []
        for offset in range(horizon):
            day = today + timedelta(days=offset)
            plan = data.plan.get(day)
            if plan is None:
                continue
            for meal in ("breakfast", "lunch", "dinner"):
                dish = data.food(plan.get(meal))
                if dish is None:
                    continue
                for text in dish.ingredients:
                    text = MODIFIER_OR.sub("", text.strip())  # "Frozen or homemade paratha"
                    name = re.split(r",|\s+or\s+|\(", text, maxsplit=1)[0].strip()
                    if name and words.fold(name) not in STAPLES:
                        out.append((name, day, meal, dish.name))
        return out

    def _for_the_plan(self, today, horizon, found, blocked, habits) -> list[GrocerySuggestion]:
        """What the food plan for the coming week needs, apart from what is already suggested,
        listed or was bought in the last days."""
        out: list[GrocerySuggestion] = []
        for name, day, meal, dish in self.planned_ingredients(today, horizon):
            if blocked(_key(name)):
                continue
            when = "today" if day == today else f"{day:%a}"
            reason = f"for {when}'s {meal}: {dish}"
            same = next((s for s in [*found, *out] if _same(_key(s.name), _key(name))), None)
            if same:
                if reason not in same.note:
                    same.note += f"; {reason}"
                continue
            h = next((h for h in habits if _same(h.key, _key(name))), None)
            if h and (today - h.last).days <= RECENT_DAYS:
                continue  # bought a moment ago
            p = words.classify(name)
            out.append(GrocerySuggestion(
                name=_title(p.english if p.known else name), qty=Decimal(1), note=reason,
                price=h.price if h else None, label=p.label, group=p.group,
                shop=h.shop if h else None, source="meal"))  # fmt: skip
        return out

    def info(self) -> GroceryInfo:
        rows = [r for r in self.store.receipts().items
                if any(i.category in CATEGORIES for i in r.items)]  # fmt: skip
        days = (max(r.date for r in rows) - min(r.date for r in rows)).days if rows else 0
        learning = len(rows) < ENOUGH_RECEIPTS or days < ENOUGH_DAYS
        if not rows:
            message = "No receipts yet. Add receipts under Expenses and I learn what you buy."
        elif learning:
            plural = "s" if len(rows) != 1 else ""
            message = (
                f"I have seen {len(rows)} receipt{plural} over {days} day{'s' * (days != 1)}. "
                "The suggestions get good after about a month of receipts."
            )
        else:
            message = f"Based on {len(rows)} receipts over {days} days."
        planned = len({(d, m) for _, d, m, _ in self.planned_ingredients(self._today())})
        return GroceryInfo(receipts=len(rows), days=days, learning=learning, message=message,
                           planned_meals=planned)  # fmt: skip

    def state(self) -> GroceryState:
        today = self._today()
        entries = self._entries()
        known = {h.key: h for h in self.habits()}
        items = []
        for e in entries:
            if e.kind != "item":
                continue
            h = next((h for k, h in known.items() if _same(_key(e.name), k)), None)
            price = (h.price / h.qty * e.qty).quantize(Decimal("0.01")) if h and h.qty else None
            p = words.classify(e.name)
            label = h.label if h and h.label != "other" else p.label
            items.append(GroceryLine(id=e.id, name=e.name, qty=e.qty, status=e.status, note=e.note,
                              price=price, label=label, group=words.LABELS.get(label, "other"),
                              shop=h.shop if h else None))  # fmt: skip
        rules = []
        for e in entries:
            if e.kind == "skip" and e.until and e.until > today:
                rules.append(
                    GroceryRule(
                        id=e.id, kind="skip", name=e.name, detail=f"until {_short(e.until)}"
                    )
                )
            elif e.kind == "never":
                rules.append(GroceryRule(id=e.id, kind="never", name=e.name, detail=""))
            elif e.kind == "always":
                rules.append(GroceryRule(id=e.id, kind="always", name=e.name, detail=e.cadence))
        estimate = sum((i.price or Decimal(0) for i in items if i.status == "open"), Decimal(0))
        spending = (
            self.products.spending(today - timedelta(days=29), today) if self.products else None
        )
        return GroceryState(items=items, suggestions=self.suggest(today), rules=rules,
                            estimate=estimate, info=self.info(), spending=spending)  # fmt: skip

    # -- changing ----------------------------------------------------------------------------

    def _edit(self, change: Callable[[list[str]], list[str]]) -> None:
        writer.edit_lines(self.store.path("grocery.md"), HEADER, change)
        self.store.invalidate("grocery.md")

    def _append(self, entry: GroceryEntry) -> None:
        def change(lines: list[str]) -> list[str]:
            return [*lines, render_entry(entry)]

        self._edit(change)

    def _new_id(self) -> str:
        path = self.store.path("grocery.md")
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return writer.new_id("g", lines)

    def _find(self, entry_id: str) -> GroceryEntry:
        for e in self._entries():
            if e.id == entry_id:
                return e
        raise NotFound(f"grocery entry '{entry_id}' not found")

    def add(self, name: str, qty: Decimal = Decimal(1), note: str = "added by you") -> GroceryEntry:
        name = _title(name)
        if not name:
            raise Invalid("say what to add")
        if qty <= 0 or qty > 1000:
            raise Invalid("the quantity must be above 0")
        for e in self._entries():  # already waiting on the list: no second line
            if e.kind == "item" and e.status == "open" and _same(_key(e.name), _key(name)):
                return e
        entry = GroceryEntry(id=self._new_id(), kind="item", name=name, qty=qty, note=note)
        self._append(entry)
        # a product the person adds again is wanted again: lift an earlier "skip" or "never"
        self._drop_rules(name, {"skip", "never"})
        return entry

    def find_open(self, name: str) -> GroceryEntry | None:
        key = _key(name)
        return next(
            (e for e in self._entries()
             if e.kind == "item" and e.status == "open" and _same(_key(e.name), key)),
            None,
        )  # fmt: skip

    def accept(self, names: list[str]) -> list[GroceryEntry]:
        wanted = {_key(n) for n in names}
        out = []
        for s in self.suggest():
            if _key(s.name) in wanted:
                out.append(self.add(s.name, s.qty, s.note))
        return out

    def update(self, entry_id: str, qty: Decimal | None = None, status: str | None = None) -> None:
        entry = self._find(entry_id)
        if entry.kind != "item":
            raise Invalid("only list items can be changed")
        if qty is not None and not 0 < qty <= 1000:
            raise Invalid("the quantity must be above 0")
        new = entry.model_copy(update={"qty": qty if qty is not None else entry.qty,
                                       "status": status or entry.status})  # fmt: skip
        self._edit(lambda ls: writer.replace_line(ls, entry_id, render_entry(new)))

    def remove(self, entry_id: str, feedback: str | None = None) -> None:
        """Take a line off. `feedback`: "skip" hides the product for two weeks, "never" for good."""
        entry = self._find(entry_id)
        self._edit(lambda ls: writer.remove_line(ls, entry_id))
        if feedback and entry.kind == "item":
            self.rule(feedback, entry.name)

    def rule(self, kind: str, name: str, cadence: str = "weekly", days: int = SKIP_DAYS) -> None:
        name = _title(name)
        if not name:
            raise Invalid("say which product")
        if kind not in ("skip", "never", "always"):
            raise Invalid("a rule is skip, never or always")
        if kind == "always" and cadence not in CADENCES:
            raise Invalid("always takes weekly, biweekly or monthly")
        self._drop_rules(name, {"skip", "never", "always"})
        until = self._today() + timedelta(days=days)
        self._append(GroceryEntry(id=self._new_id(), kind=kind, name=name,  # type: ignore[arg-type]
                                  until=until if kind == "skip" else None,
                                  cadence=cadence if kind == "always" else ""))  # fmt: skip

    def _drop_rules(self, name: str, kinds: set[str]) -> None:
        key = _key(name)
        gone = {e.id for e in self._entries() if e.kind in kinds and _same(_key(e.name), key)}
        if gone:
            self._edit(lambda ls: [line for line in ls if writer.line_id(line) not in gone])

    def forget_rule(self, entry_id: str) -> None:
        if self._find(entry_id).kind == "item":
            raise Invalid("that is a list item, not a rule")
        self._edit(lambda ls: writer.remove_line(ls, entry_id))

    def clear_done(self) -> None:
        done = {e.id for e in self._entries() if e.kind == "item" and e.status == "done"}
        self._edit(lambda ls: [line for line in ls if writer.line_id(line) not in done])

    def bought(self, receipt: Receipt) -> int:
        """A saved receipt ticks off what it bought. Returns how many items were ticked."""
        keys = [_key(i.name) for i in receipt.items if i.amount > 0]
        ticked = 0
        for e in self._entries():
            if e.kind == "item" and e.status == "open":
                if any(_same(_key(e.name), k) for k in keys):
                    self.update(e.id, status="done")
                    ticked += 1
        return ticked
