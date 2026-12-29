"""Receipt text (from a PDF or from OCR) read into a store, a date, the items and the total.

Plain rules, no model: a 0.5B model cannot be trusted with prices, and a rule can be tested.
The result is only a proposal. The person sees every line on a card and fixes it before
anything is saved, and the items are checked against the printed total here, so a misread
price shows up as a warning instead of a wrong number in the books.

Written for Swedish and English receipts: decimal comma, "Summa / Att betala / Totalt",
"2 st x 12,50", "0,845 kg x 24,90 kr/kg", discount ("Rabatt") and deposit ("Pant") lines, and
the table of an e-receipt ("Name  article-number  price  1,00 st  sum"). A photo's text has
noise in it (stray marks after a price, "26, 90"), which is cleaned line by line.
"""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

MONEY = r"-?\d{1,3}(?: \d{3})*[.,]\d{2}(?!\d)|-?\d+[.,]\d{2}(?!\d)"
_MONEY = re.compile(MONEY)
_TRAILING = re.compile(rf"^(?P<name>.*?\S)\s+(?P<amt>{MONEY})\s*(?:kr|sek|:-|[A-Za-z])?\s*$", re.I)
_ONLY_AMOUNT = re.compile(rf"^\s*(?P<amt>{MONEY})\s*(?:kr|sek|:-|[A-Za-z])?\s*$", re.I)
# an e-receipt row: name, article number, unit price, quantity and unit, line sum
_TABLE = re.compile(
    rf"^(?P<name>.*?[^\W\d_].*?)\s+\d{{6,14}}\s+(?:{MONEY})\s+(?P<q>\d+(?:[.,]\d+)?)\s*"
    rf"(?:st|stk|kg|hg|l|pcs)\s+(?P<amt>{MONEY})\s*$",
    re.I,
)
_QTY_UNIT = re.compile(
    r"(?<![\w.,])(?P<q>\d+(?:[.,]\d+)?)\s*(?:st|5t|stk|pcs|kg|g|l|hg)?\s*[x×*@#]\s*"
    r"(?P<p>\d+(?:[.,]\d+)?)(?!\w)(?:\s*(?:kr|sek))?(?:\s*/\s*(?:kg|st|l|hg))?",
    re.I,
)
# a line that only says a campaign applies ("*KAMPANJ*"): never an item's name
_PROMO = re.compile(r"^\W*(?:kampanj\w*|erbjudande|extrapris)\W*$", re.I)
_KG = re.compile(r"(?P<q>\d+[.,]\d+)\s*kg", re.I)
JUNK_AFTER = 14  # characters of noise after the last price that are ignored

# (priority, words): the line that says what was paid
_TOTALS = [
    (3, re.compile(r"\b(?:att\s+betala|amount\s+due|balance\s+due|total\s+to\s+pay)\b", re.I)),
    (2, re.compile(r"\b(?:totalt|total|totalsumma|grand\s+total)\b", re.I)),
    (1, re.compile(r"\b(?:summa|sum|belopp|betalt|betalat|paid)\b", re.I)),
]
# "Totalt före rabatt", "Erhållen rabatt -109,60": sums of discounts already inside the items
_SUMMARY_DISCOUNT = re.compile(
    r"\b(?:totalt|total|summa|erhållen|erhallen)\s+(?:före\s+|fore\s+)?(?:rabatt|discount)\b|"
    r"\b(?:sparat|you\s+saved)\b|\brabatt\s+totalt\b",
    re.I,
)
_NOT_ITEMS = re.compile(
    r"\b(?:moms|vat|kontant|cash|kort|card|visa|mastercard|maestro|amex|växel|vaxel|change|"
    r"retur|erhållet|erhallet|swish|netto|brutto|avrundning|öresavrundning|bonus|poäng|"
    r"saldo|org\.?\s?nr|tel|telefon|www|http|kvitto|receipt|terminal|kassa|kassör|datum|"
    r"antal\s+varor|varor|produkter|items|subtotal|delsumma|öppet|tack|välkommen|betalning|"
    r"sparat|you\s+saved|autogiro|aid|pan|ref|auth|köp|varav|lojalitet\w*|beskrivning)\b",
    re.I,
)
_DISCOUNT = re.compile(r"\b(?:rabatt|discount|kupong|coupon|erbjudande|extrapris|mix)\b", re.I)
_HEADER_NOISE = re.compile(
    r"^\W*(?:kvitto|receipt|välkommen|welcome|tack|org|tel|www|öppet|kopia|copy)\b|\d{3,}|@|\.se\b|"
    r"\.com\b",
    re.I,
)
_CHAINS = (
    "ica", "willys", "coop", "hemköp", "hemkop", "lidl", "city gross", "maxi", "tempo", "netto",
    "apotek", "apoteket", "clas ohlson", "biltema", "jula", "rusta", "ikea", "h&m", "kjell",
    "systembolaget", "pressbyrån", "pressbyran", "7-eleven", "circle k", "okq8", "preem", "ingo",
    "shell", "max", "mcdonald", "burger king", "espresso house", "wayne's", "foodora", "sl ",
    "dollarstore", "tiger", "normal", "lyko", "kicks", "elgiganten", "mediamarkt", "jysk",
)  # fmt: skip
STORE_CATEGORY = {
    "groceries": ("ica", "willys", "coop", "hemköp", "hemkop", "lidl", "city gross", "maxi",
                  "tempo", "netto", "pressbyrån", "pressbyran", "7-eleven"),
    "health": ("apotek", "apoteket", "kicks", "lyko"),
    "transport": ("circle k", "okq8", "preem", "ingo", "shell", "sl "),
    "eating out": ("mcdonald", "burger king", "espresso house", "wayne's", "foodora", "max ",
                   "cafe", "café", "restaurang", "restaurant", "pizzeria", "kebab", "grill",
                   "bageri", "bistro"),
    "home": ("clas ohlson", "biltema", "jula", "rusta", "ikea", "jysk", "kjell", "elgiganten",
             "mediamarkt", "dollarstore", "tiger", "normal"),
}  # fmt: skip
WORDS = {
    "groceries": (
        "mjölk mjolk milk bröd brod bread ost cheese kött kott kyckling chicken fisk lax ägg agg "
        "egg smör smor butter frukt banan äpple apple tomat gurka potatis lök sallad grönsak "
        "pasta ris rice flingor kaffe juice läsk lask vatten godis chips glass yoghurt fil "
        "grädde mjöl socker pant korv skinka bacon fläsk flask nötfärs färs bulle kaka kex "
        "müsli musli havre olja sås sas ketchup senap soppa pizza fryst bär bar apelsin citron "
        "paprika morot broccoli spenat böna bona linser nötter rädis radis guava plommon "
        "avokado avocado granatäpple majs pita soja salt oliver crunch champinjon dill "
        "basmati paratha frukostägg laxfilé köttbullar bun burger slices tortilla ostbågar"
    ).split(),
    "home": (
        "tvål tval schampo diskmedel tvättmedel tvattmedel toalettpapper hushållspapper "
        "hushallspapper påse pase batteri glödlampa glodlampa städ stad sopsäck sopsack "
        "tändare tandare ljus servett folie bakplåtspapper kasse plastkasse pappkasse"
    ).split(),
    "health": "alvedon ipren vitamin tandkräm tandkram plåster plaster nässpray tablett".split(),
    "transport": "bensin diesel drivmedel parkering biljett etanol".split(),
    "eating out": "lunch restaurang café cafe fika meny".split(),
}  # fmt: skip
MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "maj": 5, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "okt": 10, "oct": 10, "nov": 11, "dec": 12,
}  # fmt: skip


@dataclass
class Line:
    name: str
    qty: Decimal
    amount: Decimal
    category: str = ""


@dataclass
class Parsed:
    store: str = ""
    day: date | None = None
    total: Decimal | None = None
    currency: str | None = None
    items: list[Line] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def amount_of(text: str) -> Decimal:
    """'1 234,50' and '1.234,50' and '14.90' -> Decimal."""
    t = text.replace(" ", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return Decimal(t).quantize(Decimal("0.01"))
    except InvalidOperation:
        return Decimal("0.00")


def _number(text: str) -> Decimal:
    try:
        return Decimal(text.replace(",", "."))
    except InvalidOperation:
        return Decimal(1)


def _letters(text: str) -> int:
    return len(re.findall(r"[^\W\d_]", text))


def clean_name(name: str) -> str:
    name = re.sub(r"^\d{5,}\s+", "", name.strip())  # a barcode in front
    name = re.sub(r"[|]", " ", name)
    name = re.sub(r"[.…_]{2,}|\s{2,}", " ", name).strip(" .:-*=~<>«»\"'“”")
    # a struck-through old price read as part of the name ("KYCKLINGBEN 49:06", "GUAVA 5R.01")
    name = re.sub(
        r"(?:\s+(?:[A-Za-z]?\d{1,3}[A-Za-z]?[-:.,]\d{2}|\d{5,}))(?:\s+\S{1,2})*$", "", name
    ).strip(" .:-*=~—–")
    # noise in front of a name in a photo's text ("SH AVOCADO", "= — BANANER", "7 GRANATÄPPLE")
    stripped = re.sub(
        r"^(?:(?:[^\w\s]{1,3}|[A-Za-zÅÄÖåäö]{1,2}|[A-Za-zÅÄÖåäö]{1,3}[,.;]|\d{1,2})\s+)+", "", name
    )
    if _letters(stripped) >= 4:
        name = stripped
    return name[:60]


def read_date(text: str, today: date) -> date | None:
    """The first plausible date on the receipt (not in the future, not older than 5 years)."""
    candidates: list[date] = []

    def add(y: int, m: int, d: int) -> None:
        try:
            candidates.append(date(y + 2000 if y < 100 else y, m, d))
        except ValueError:
            pass

    for m in re.finditer(r"\b(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})\b", text):
        add(int(m[1]), int(m[2]), int(m[3]))
    for m in re.finditer(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2}|\d{2})\b", text):
        day, month = int(m[1]), int(m[2])
        if month > 12 and day <= 12:  # 12/20/2026: the month first
            day, month = month, day
        add(int(m[3]), month, day)
    month_names = "|".join(MONTHS)
    for m in re.finditer(
        rf"\b(\d{{1,2}})\s+({month_names})[a-z]*\.?,?\s+(20\d{{2}})\b", text, re.I
    ):
        add(int(m[3]), MONTHS[m[2].lower()[:3]], int(m[1]))
    low, high = today - timedelta(days=365 * 5), today + timedelta(days=1)
    return next((c for c in candidates if low <= c <= high), None)


def _store_name(line: str) -> str:
    name = clean_name(line)
    short = re.sub(
        r"(?:\s+(?:[^\W\d_]{1,2}|[^\w\s]+))+$", "", name
    )  # "WILLY:S TUMBA SÅ": noise at the end
    return (short if _letters(short) >= 4 else name)[:50]


def read_store(lines: list[str]) -> str:
    head = [ln for ln in lines[:25] if ln.strip()]
    for ln in head:  # a known chain, whatever the punctuation ("WILLY:S TUMBA")
        plain = re.sub(r"[^\w\s&'-]", "", ln).casefold()
        if any(re.search(rf"\b{re.escape(c.strip())}\b", plain) for c in _CHAINS):
            return _store_name(ln)
    for ln in head[:12]:
        if (
            _letters(ln) >= 4
            and _letters(ln) / len(ln) >= 0.7
            and not re.search(r"\d|kampanj", ln, re.I)
            and re.search(r"[^\W\d_]{3,}", ln)
            and not _HEADER_NOISE.search(ln)
        ):
            return clean_name(ln)[:50]
    return ""


def _currency(text: str) -> str | None:
    for symbol, code in (("€", "EUR"), ("eur", "EUR"), ("£", "GBP"), ("gbp", "GBP"),
                         ("$", "USD"), ("usd", "USD"), ("nok", "NOK"), ("dkk", "DKK")):  # fmt: skip
        if symbol in text.casefold():
            return code
    return None


def finish(out: Parsed, currency: str) -> Parsed:
    """The checks every reading gets, whoever did it: the items against the total, the date,
    the currency. They are warnings on the card, never silent fixes."""
    spent = sum((i.amount for i in out.items), Decimal(0))
    if out.total is None and out.items:
        out.total = spent
        out.warnings.append(
            "I could not find the total on the receipt; this is the items added up."
        )
    if not out.items:
        out.warnings.append("I could not read any items. Add them below, or enter the total only.")
    elif out.total is not None and abs(spent - out.total) > Decimal("0.05"):
        out.warnings.append(
            f"The items add up to {spent}, but the receipt total is {out.total}. "
            "Check the prices (a line may be missing or misread)."
        )
    if out.day is None:
        out.warnings.append("I could not read the date; check it.")
    if out.currency and out.currency != currency:
        out.warnings.append(f"This looks like {out.currency}; Elsa records {currency}.")
    return out


def _tidy_line(line: str) -> str:
    """One line of OCR text: "26, 90" -> "26,90", and the stray marks after the last price
    ("28,90 =", "32.92% itee=") dropped, so the price is the end of the line."""
    line = re.sub(r"(\d),\s(\d{2})(?!\d)", r"\1,\2", line)
    if _DISCOUNT.search(line):  # a minus sign read as a quote: Rabatt:GURKA “15,00
        line = re.sub(r"[“”‘’\"'~—–](?=\d{1,3}[.,]\d{2}(?!\d))", "-", line)
    found = list(_MONEY.finditer(line))
    if found:
        end = found[-1].end()
        if len(line[end:].strip()) <= JUNK_AFTER:
            line = line[:end]
    return line


def _choose_total(totals: list[tuple[int, Decimal]], spent: Decimal) -> tuple[Decimal | None, str]:
    """The total that matches the items if one does (a card slip may show less after points),
    else the most specific one. A reading that cannot be right (not above 0, or under half of
    what the items add up to: a bold total is easily misread) is not used. Also a note about
    the other amounts that were labelled a total."""
    totals = [(p, a) for p, a in totals if a > 0]
    if not totals:
        return None, ""
    matching = [a for _, a in reversed(totals) if abs(a - spent) <= Decimal("0.05")]
    if matching:
        total = matching[0]
    else:
        best = max(p for p, _ in totals)
        total = [a for p, a in totals if p == best][-1]
        if spent > 0 and total < spent / 2:
            return spent, f"The total ({total}) was misread, so this is the items added up."
    others = sorted({a for _, a in totals if a != total})
    note = ""
    if others and matching:
        shown = ", ".join(str(a) for a in others)
        note = (f"The receipt also shows {shown}; a card amount can be lower when points or "
                "vouchers were used.")  # fmt: skip
    return total, note


def _qty_line(
    q: re.Match, amount: Decimal, pending: str | None, fresh: Line | None, out: Parsed
) -> bool:
    """A line that is only a quantity: "2 x 12.95   19.95" or "0,655 x 89.95 KR / KG". Its
    total belongs to the name above it. True if the line was used."""
    qty, unit = _number(q["q"]), _number(q["p"])
    if "." not in q["p"] and "," not in q["p"]:
        unit /= 100  # "3st #1490": the decimal mark lost in the photo
    only_unit_price = abs(amount - unit) <= Decimal("0.005")
    total = (qty * unit).quantize(Decimal("0.01")) if only_unit_price else amount
    if pending:
        out.items.append(Line(clean_name(pending), qty, total))
        return True
    if fresh is not None and not only_unit_price:
        fresh.qty, fresh.amount = qty, total  # the name line carried an old, struck-out price
        return True
    return fresh is not None  # the name line already has its total; this only says how many


def parse(text: str, today: date, currency: str = "SEK") -> Parsed:
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    out = Parsed(store=read_store(lines), day=read_date(text, today))
    out.currency = _currency(text) or None
    totals: list[tuple[int, Decimal]] = []
    pending: str | None = None  # a name line whose price is on a later line
    fresh: Line | None = None  # the item made from the line just above, if any
    summary = False
    for raw in lines:
        if not raw:
            continue
        ln = _tidy_line(raw)
        low = ln.casefold()
        before = fresh
        fresh = None
        if _SUMMARY_DISCOUNT.search(low):
            pending, summary = None, True  # what follows explains the discounts: no more items
            continue
        if table := _TABLE.match(ln):
            name = clean_name(table["name"])
            out.items.append(Line(name, _number(table["q"]), amount_of(table["amt"])))
            fresh, pending = out.items[-1], None
            continue
        priority = next((p for p, rx in _TOTALS if rx.search(low)), 0)
        if priority and (found := _MONEY.findall(ln)):
            totals.append((priority, amount_of(found[-1])))
            pending = None
            continue
        if summary:
            continue
        discount = bool(_DISCOUNT.search(low))
        if _NOT_ITEMS.search(low) and not discount:
            pending = None
            continue
        if _PROMO.match(ln):  # "*KAMPANJ*" on its own: keep the name above it waiting
            fresh = before
            continue
        row = _TRAILING.match(ln)
        only = _ONLY_AMOUNT.match(ln)
        if only and pending:
            out.items.append(Line(clean_name(pending), Decimal(1), amount_of(only["amt"])))
            fresh, pending = out.items[-1], None
            continue
        if not row:
            pending = ln if _letters(ln) >= 3 else pending if _PROMO.match(ln) else None
            continue
        name, amount = row["name"], amount_of(row["amt"])
        qty = Decimal(1)
        if q := _QTY_UNIT.search(name + f" {row['amt']}"):
            rest = (name + f" {row['amt']}")[: q.start()].strip()
            if _letters(rest) < 2:  # nothing but a quantity: it belongs to the name above
                if _qty_line(q, amount, pending, before, out):
                    fresh = out.items[-1] if pending else before
                    pending = None
                    continue
                pending = None
                continue
            qty = _number(q["q"])
            name = (name[: q.start()] + name[q.end() :]).strip()
        elif q := _KG.search(name):
            qty = _number(q["q"])
            name = (name[: q.start()] + name[q.end() :]).strip()
        name = clean_name(name)
        if _PROMO.match(name) or _letters(name) < 2:  # "*KAMPANJ* 39.95": the name is above
            if before is not None and _PROMO.match(name):
                before.amount = amount  # the campaign price replaces the old one
                fresh = before
                continue
            name = clean_name(pending or "")
        if _letters(name) < 2:
            pending = None
            continue
        if discount and amount > 0:
            amount = -amount  # the minus sign is often lost in OCR
        out.items.append(Line(name, qty, amount))
        fresh, pending = out.items[-1], None

    if len(out.items) >= 3:  # a garbled "Totalt 410,49" read as a product ("är 410,49")
        last, before = out.items[-1], sum((i.amount for i in out.items[:-1]), Decimal(0))
        if last.amount > 0 and abs(last.amount - before) <= Decimal("0.05"):
            out.items.pop()
            totals.append((2, last.amount))
    spent = sum((i.amount for i in out.items), Decimal(0))
    out.total, note = _choose_total(totals, spent)
    out = finish(out, currency)
    if note:
        out.warnings.append(note)
    return out


# --- categories --------------------------------------------------------------------------------


def _key(name: str) -> str:
    return " ".join(re.sub(r"[\d.,%]+|\b(?:st|kg|g|l|ml|cl|dl|x)\b", " ", name.casefold()).split())


def _starts(words: set[str], known: tuple | list) -> bool:
    return any(w.startswith(x) and len(x) >= 4 for w in words for x in known)


def learn(known: list[tuple[str, str]]) -> dict[str, str]:
    """name -> category the person chose most often before ((name, category) per past item)."""
    counts: dict[str, dict[str, int]] = {}
    for name, category in known:
        if key := _key(name):
            counts.setdefault(key, {}).setdefault(category, 0)
            counts[key][category] += 1
    return {k: max(v, key=lambda c: v[c]) for k, v in counts.items()}


def categorize(
    parsed: Parsed, allowed: list[str], memory: dict[str, str], default: str = "groceries"
) -> None:
    """Fill in each item's category: what the person chose before, then the item's words,
    then what the store sells. Only categories the person has are used."""
    store = parsed.store.casefold() + " "
    store_default = next(
        (cat for cat, names in STORE_CATEGORY.items() if any(n in store for n in names)), ""
    )

    def allowed_or(cat: str) -> str:
        if not allowed or cat in allowed:
            return cat
        other = next((c for c in allowed if c == "other"), allowed[-1])
        return other

    for item in parsed.items:
        if item.category and (not allowed or item.category in allowed):
            continue  # already chosen (by the frontier model)
        cat = memory.get(_key(item.name), "")
        if not cat:
            words = set(re.findall(r"[^\W\d_]+", item.name.casefold()))
            cat = next((c for c, ws in WORDS.items() if words & set(ws)), "")
            if not cat:  # a prefix is enough: "mjölkchoklad", "kycklingfilé"
                cat = next((c for c, ws in WORDS.items() if _starts(words, ws)), "")
        item.category = allowed_or(cat or store_default or default)
    # a discount belongs with what it is a discount on
    for i, item in enumerate(parsed.items):
        if item.amount < 0 and i > 0:
            item.category = parsed.items[i - 1].category
