"""Change and delete sentences, read in code before Needle (PROJECT.md §10).

Needle has no tool for these, and it should not: "delete the dentist" is read here, matched
to one real item (app.services.changes) and shown as a Yes / Cancel card that names that item.
Nothing is changed before the tap. Examples:

    delete the dentist event          remove my last expense        cancel padel on Sunday
    move the dentist to 10:30         reschedule dentist to Friday at 3
    change the reminder to call Sara to 6pm      rename dentist to Doctor
    change the last expense to 300    update my groceries expense to 250 transport
"""

import re
from dataclasses import dataclass, field
from datetime import date

from app.ai.when import WEEKDAYS, resolve

_POLITE = r"(?:(?:please|can you|could you|would you|hey elsa|elsa)[,\s]+)*"
_DELETE = re.compile(
    rf"^{_POLITE}(?:delete|remove|cancel|clear|erase)\s+(?P<rest>.+?)[.!?]?$", re.IGNORECASE
)
_EDIT = re.compile(
    rf"^{_POLITE}(?P<verb>move|reschedule|change|edit|update|rename|postpone)\s+(?P<rest>.+?)"
    rf"[.!?]?$",
    re.IGNORECASE,
)
_TO = re.compile(r"\s+(?:to|until|till|into)\s+", re.IGNORECASE)
_DAY = "|".join(sorted(WEEKDAYS, key=len, reverse=True))
_DAY_PHRASE = re.compile(
    rf"\b(?:(?:on|next|this)\s+)?(?:today|tomorrow|yesterday|(?:{_DAY}))\b(?:'s)?", re.IGNORECASE
)
_RECEIPT = re.compile(r"\breceipts?\b", re.IGNORECASE)
_EVERY = re.compile(r"\b(?:all|every|everything|each)\b", re.IGNORECASE)

KINDS = {
    "event": "event", "events": "event", "appointment": "event", "meeting": "event",
    "appointments": "event", "meetings": "event",
    "reminder": "reminder", "reminders": "reminder",
    "expense": "expense", "expenses": "expense", "spending": "expense",
    "purchase": "expense", "payment": "expense",
    "note": "note", "notes": "note",
}  # fmt: skip
LAST_WORDS = {"last", "latest", "recent", "newest", "previous"}
STOP = {
    "my", "the", "a", "an", "that", "this", "to", "for", "of", "about", "on", "at", "with",
    "in", "it", "please", "one", "called", "named", "entry", "item", "from", "is", "was",
}  # fmt: skip


@dataclass
class ChangeIntent:
    op: str  # "delete" or "edit"
    verb: str
    kind: str | None  # event, reminder, expense, note: when the sentence says which
    words: list[str]  # what names the item ("dentist"), without filler
    last: bool  # "the last expense"
    day: date | None  # "dentist tomorrow": the item must be on that day
    everything: bool  # "delete all notes": refused, one at a time
    new: str = field(default="")  # edit: what it should become ("10:30", "Friday at 3")
    receipt: bool = False  # delete: "the receipt of my last expense", not the expense itself


def _target(text: str, today: date) -> tuple[str | None, list[str], bool, date | None]:
    day = None
    if m := _DAY_PHRASE.search(text):
        day = resolve(m.group(0).replace("'s", ""), today).date
        text = text[: m.start()] + " " + text[m.end() :]
    kind, last, words = None, False, []
    for raw in re.findall(r"[\w'åäöÅÄÖ-]+", text.lower()):
        word = raw.strip("'-")
        if word in KINDS and kind is None:
            kind = KINDS[word]
        elif word in LAST_WORDS:
            last = True
        elif word and word not in STOP and word not in KINDS:
            words.append(word)
    return kind, words, last, day


def parse(text: str, today: date) -> ChangeIntent | None:
    """The intent of a change or delete sentence, or None for any other sentence."""
    sentence = " ".join(text.strip().replace("’", "'").split())
    if m := _DELETE.match(sentence):
        rest = m.group("rest")
        receipt = bool(_RECEIPT.search(rest))
        rest = _RECEIPT.sub(" ", rest)
        kind, words, last, day = _target(rest, today)
        if receipt and kind is None:
            kind = "expense"  # a receipt belongs to an expense: the words say which one
        return ChangeIntent(
            "delete", "delete", kind, words, last, day, bool(_EVERY.search(rest)), receipt=receipt
        )
    if m := _EDIT.match(sentence):
        rest, verb = m.group("rest"), m.group("verb").lower()
        found = list(_TO.finditer(rest))
        target, new = (rest[: found[-1].start()], rest[found[-1].end() :]) if found else (rest, "")
        target = re.sub(r"\s+from\s+\S+(?:\s*(?:am|pm))?$", "", target, flags=re.IGNORECASE)
        kind, words, last, day = _target(target, today)
        return ChangeIntent(
            "edit", verb, kind, words, last, day, bool(_EVERY.search(target)), new.strip()
        )
    return None


def intent_of(
    op: str,
    item: str,
    day: str,
    kind: str | None,
    latest: bool,
    new: str,
    receipt: bool,
    today: date,
) -> ChangeIntent:
    """The same intent from a model's call (app.ai.model_tools change_item): the item's words
    and day are read here, as for a sentence."""
    said_kind, words, last, on = _target(f"{item} {day}", today)
    kind = kind if kind in ("event", "reminder", "expense", "note") else said_kind
    receipt = receipt and op == "delete"
    if receipt and kind is None:
        kind = "expense"
    verb = "delete" if op == "delete" else "change"
    return ChangeIntent(op, verb, kind, words, latest or last, on, False, new.strip(), receipt)
