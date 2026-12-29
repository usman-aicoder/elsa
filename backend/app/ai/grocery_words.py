"""Sentences about the shopping list, read in code ("what should we buy?", "add milk and eggs
to the grocery list", "take bananas off the list", "never suggest burger slices", "skip bananas
this week", "always add milk every week").

Showing the list is a read. Everything that changes the list or what is suggested comes back as
a card naming exactly what will happen, like every other change from chat. The product names are
the person's own words; matching them to the list is done in app.services.grocery.
"""

import re
from dataclasses import dataclass, field

_LIST = r"(?:grocery|groceries|shopping|shop)\s+list"
_THE = r"(?:the|my|our|a|your)?\s*"
# "the list" alone is enough to add to or take off (a sentence about the list in a shop assistant)
_ANYLIST = r"(?:(?:grocery|groceries|shopping|shop)\s+)?list"
_SHOW = re.compile(
    rf"\b{_LIST}\b|\bwhat\s+(?:should|shall|do|must)\s+(?:i|we)\s+(?:buy|need\s+to\s+buy|get)\b|"
    r"\bwhat\s+(?:do\s+)?(?:i|we)\s+need\s+(?:to\s+buy|from\s+the\s+(?:shop|store|supermarket))\b|"
    r"\bwhat\s+(?:is|are)\s+(?:on\s+)?(?:the\s+)?(?:shopping|grocery)\b",
    re.IGNORECASE,
)
_ADD = re.compile(
    rf"\b(?:add|put|include|write)\s+(?P<items>.+?)\s+(?:to|on|onto|in|into)\s+{_THE}{_ANYLIST}"
    r"(?:\s+(?:every|each)\s+(?P<cad>week|two\s+weeks|2\s+weeks|fortnight|month))?\W*$",
    re.IGNORECASE,
)
_REMOVE = re.compile(
    rf"\b(?:remove|delete|take|cross|drop|scratch|clear)\s+(?P<items>.+?)\s+(?:off|from|out\s+of)\s+"
    rf"{_THE}{_ANYLIST}\W*$",
    re.IGNORECASE,
)
_ALWAYS = re.compile(
    r"\balways\s+(?:add|put|suggest|buy|include)\s+(?P<items>.+?)"
    r"(?:\s+(?:every|each)\s+(?P<cad>week|two\s+weeks|2\s+weeks|fortnight|month))?\W*$",
    re.IGNORECASE,
)
_NEVER = re.compile(
    # "suggest" is about the proposals; a bare "don't add lunch tomorrow" is a negation, not this
    r"\b(?:never|stop|don'?t|do\s+not)\s+(?:ever\s+)?(?:suggest|suggesting|propose|proposing)"
    r"\s+(?P<items>.+?)(?:\s+(?:again|anymore|any\s+more))?\W*$|"
    r"\b(?:never|stop|don'?t|do\s+not)\s+(?:ever\s+)?(?:add|adding)\s+(?P<items2>.+?)"
    r"\s+to\s+(?:the|my|our)\s+(?:(?:grocery|shopping)\s+)?list\W*$",
    re.IGNORECASE,
)
_SKIP = re.compile(
    r"\b(?:skip|not\s+now|no)\s+(?P<items>.+?)\s+(?:this\s+week|for\s+now|for\s+a\s+while|this\s+time|"
    r"for\s+(?:two\s+weeks|2\s+weeks|a\s+(?:week|month)))\W*$|"
    r"\b(?:don'?t|do\s+not)\s+(?:suggest|add)\s+(?P<items2>.+?)\s+(?:this\s+week|for\s+now|"
    r"for\s+a\s+while|this\s+time|for\s+(?:two\s+weeks|2\s+weeks|a\s+(?:week|month)))\W*$",
    re.IGNORECASE,
)
_CADENCE = {"week": "weekly", "two weeks": "biweekly", "2 weeks": "biweekly",
            "fortnight": "biweekly", "month": "monthly"}  # fmt: skip
_FILLER = re.compile(r"^(?:some|the|a|an|more|any|our|my)\s+", re.IGNORECASE)


@dataclass
class GroceryIntent:
    op: str  # show | add | remove | never | skip | always
    names: list[str] = field(default_factory=list)
    cadence: str = "weekly"  # always
    days: int = 14  # skip


def _names(text: str) -> list[str]:
    out = []
    for part in re.split(r"\s*,\s*|\s+and\s+|\s*&\s*", text.strip(" .!?\"'")):
        name = _FILLER.sub("", part.strip(" .!?\"'"))
        if name and len(name) <= 60 and name.casefold() not in {"it", "that", "this", "them"}:
            out.append(name)
    return out[:5]


def parse(text: str) -> GroceryIntent | None:
    sentence = text.strip().replace("’", "'")
    if m := _SKIP.search(sentence):
        names = _names(m["items"] or m["items2"] or "")
        if names:
            return GroceryIntent(
                "skip", names, days=30 if re.search(r"month", sentence, re.I) else 14
            )
    if m := _NEVER.search(sentence):
        if names := _names(m["items"] or m["items2"] or ""):
            return GroceryIntent("never", names)
    if m := _ALWAYS.search(sentence):
        if names := _names(m["items"]):
            return GroceryIntent(
                "always", names, _CADENCE.get((m["cad"] or "week").lower(), "weekly")
            )
    if m := _REMOVE.search(sentence):
        if names := _names(m["items"]):
            return GroceryIntent("remove", names)
    if m := _ADD.search(sentence):
        if names := _names(m["items"]):
            if m["cad"]:
                return GroceryIntent(
                    "always", names, _CADENCE[re.sub(r"\s+", " ", m["cad"].lower())]
                )
            return GroceryIntent("add", names)
    if _SHOW.search(sentence):
        return GroceryIntent("show")
    return None
