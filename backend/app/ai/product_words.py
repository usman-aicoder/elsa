"""Questions about what was bought, read in code: "how many milk did we buy this month?",
"how much did we spend on meat in December?", "what did we buy at ICA last week?", "when did we
last buy rice?".

The answer is counted from products.md (app.services.products), never guessed by a model. A word
the dictionary does not know is not taken for a product ("how much did I spend on groceries" is
an expense question and is left to the expense reader).
"""

import re
from dataclasses import dataclass
from datetime import date

from app.ai import products as words
from app.ai import ranges

_BUY = r"(?:buy|bought|purchase|purchased|get|got|have\s+bought)"
_WE = r"(?:we|i|you)"
_HOW_MANY = re.compile(
    rf"\bhow\s+(?:many|much|often)\s+(?P<item>.+?)\s+(?:did|have|do|has)\s+{_WE}\s+{_BUY}\b",
    re.IGNORECASE,
)
_HOW_MUCH_SPENT = re.compile(
    rf"\bhow\s+much\s+(?:did|have|do)\s+{_WE}\s+(?:spend|spent|pay|paid)\s+(?:on|for)\s+"
    r"(?P<item>.+?)(?:\s+(?:in|during|last|this|since|from|on|over|the\s+past)\b.*)?[?.!]*$",
    re.IGNORECASE,
)
_LAST = re.compile(
    rf"\bwhen\s+(?:did|was)\s+{_WE}\s+(?:last\s+)?{_BUY}\s+(?P<item>.+?)(?:\s+last)?[?.!]*$",
    re.IGNORECASE,
)
_WHAT = re.compile(
    rf"\bwhat\s+(?:did|have)\s+{_WE}\s+{_BUY}\b(?P<rest>.*)$",
    re.IGNORECASE,
)
_AT = re.compile(
    r"\b(?:at|from|in)\s+(?P<shop>[A-Za-zÅÄÖåäö'’:&\- ]{2,30}?)"
    r"(?=\s+(?:last|this|in|on|since|during|over|the)\b|[?.!]*$)",
    re.IGNORECASE,
)
_OFTEN = re.compile(
    rf"\bhow\s+often\s+(?:do|did|have)\s+{_WE}\s+{_BUY}\s+(?P<item>.+?)[?.!]*$", re.IGNORECASE
)
_FILLER = re.compile(r"^(?:the|any|some|of|our|my)\s+", re.IGNORECASE)
_TRAILING = re.compile(
    r"\s+(?:in|during|last|this|since|from|over|the\s+past|so\s+far|until|till)\b.*$", re.IGNORECASE
)


@dataclass
class ProductQuestion:
    kind: str  # count | spend | last | overview
    term: str = ""  # milk, meat, ICA ...
    shop: str = ""  # overview at one shop
    start: date | None = None
    end: date | None = None
    label: str = "so far"  # "this month", "in December", "so far"


def _term(raw: str) -> str:
    text = _TRAILING.sub("", raw.strip(" .?!\"'"))
    text = _FILLER.sub("", text).strip()
    return text if 0 < len(text) <= 40 else ""


def _is_product(term: str) -> bool:
    """A word that names something on a receipt: a product, a label, a group or a shop."""
    t = words.fold(term).strip()
    forms = {f for f in (t, t.rstrip("s"), t[:-2] if t.endswith("es") else t) if f}
    if any(words.chain(f) in words.CHAINS.values() for f in forms):
        return True  # a known shop
    if words.classify(term).known:
        return True
    names = [words.fold(n) for n in (*words.LABELS, *words.GROUPS)]
    return any(len(f) >= 3 and any(f in n for n in names) for f in forms)


def _period(text: str, today: date, week_start: str) -> tuple[date | None, date | None, str]:
    span = ranges.parse(text, today, week_start)
    if span is None:
        return None, None, "so far"
    label = span.label.lower() if span.label else f"{span.start} to {span.end}"
    return span.start, span.end, label


def parse(text: str, today: date, week_start: str = "mon") -> ProductQuestion | None:
    sentence = " ".join(text.strip().replace("’", "'").split())
    start, end, label = _period(sentence, today, week_start)

    def make(kind: str, term: str = "", shop: str = "") -> ProductQuestion:
        return ProductQuestion(kind, term, shop, start, end, label)

    if m := _HOW_MANY.search(sentence):
        if (term := _term(m["item"])) and _is_product(term):
            return make("count", term)
    if m := _HOW_MUCH_SPENT.search(sentence):
        if (term := _term(m["item"])) and _is_product(term):
            return make("spend", term)
    if m := _OFTEN.search(sentence):
        if (term := _term(m["item"])) and _is_product(term):
            return make("count", term)
    if m := _LAST.search(sentence):
        if (term := _term(m["item"])) and _is_product(term):
            return make("last", term)
    if m := _WHAT.search(sentence):
        shop = ""
        if at := _AT.search(m["rest"]):
            if (name := words.chain(at["shop"])) in words.CHAINS.values():
                shop = name
        return make("overview", shop=shop)
    return None


def question_of(
    kind: str, item: str, shop: str, period: str, today: date, week_start: str = "mon"
) -> ProductQuestion | None:
    """The same question from a model's call (app.ai.model_tools purchases). None when the item
    is not something on a receipt: then it is not a question about what was bought."""
    start, end, label = _period(period, today, week_start) if period else (None, None, "so far")
    term = _term(item) if item else ""
    if kind != "overview" and not (term and _is_product(term)):
        return None
    name = words.chain(shop) if shop else ""
    shop = name if name in words.CHAINS.values() else ""
    return ProductQuestion(kind, term if kind != "overview" else "", shop, start, end, label)
