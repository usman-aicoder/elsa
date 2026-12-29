"""Plain questions about the weather, the news, dinner, the calendar and spending, read in code.

A 26 MB router is unsure on short questions ("weather today" went from 0.53 to 0.05 when an
unrelated tool changed), and each of these has one obvious meaning, so the words decide here,
the same way app.ai.food_words reads a food-plan sentence. Only READ tools come out of this
(nothing is written), only for a question or a "show me ...", and anything with a date, a
comparison or a past tense is left to Needle and Qwen.
"""

import re

from app.ai.decision import Decision
from app.ai.guard import is_question

_WRITING = re.compile(
    r"\b(?:add|log|put|set|create|save|remind|book|schedule|plan|note|record|spent|paid)\b",
    re.IGNORECASE,
)
_OTHER = re.compile(
    r"\d|\b(?:yesterday|last|ago|more|less|than|compare|average|most|least|biggest|highest|"
    r"lowest|per|each|had|was|were|since|until|till)\b|\b(?:jan|feb|mar|apr|may|jun|jul|"
    r"aug|sep|oct|nov|dec)[a-z]*\b",
    re.IGNORECASE,
)
# Weather, dinner and the news are today's; "tomorrow" or "next week" is left to Needle.
_NOT_TODAY = re.compile(
    r"\b(?:tomorrow|next|week|weekend|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
    re.IGNORECASE,
)
_JUST_RANGE = re.compile(
    r"^(?:show|tell|give)(?:\s+me)?(?:\s+my)?(?:\s+the)?"
    r"\s+(today|tomorrow|this week|next week)\W*$",
    re.IGNORECASE,
)
_WEATHER = re.compile(r"\b(?:weather|forecast|temperature|rain|raining|snow|snowing)\b", re.I)
_NEWS = re.compile(r"\b(?:news|headlines)\b", re.IGNORECASE)
_DINNER = re.compile(r"\b(?:dinner|supper|cook)\b", re.IGNORECASE)
_CALENDAR = re.compile(
    r"\b(?:schedule|calendar|agenda|appointments?|events?|meetings?|what'?s on|whats on|"
    r"what do i have|what have i got|what is on)\b",
    re.IGNORECASE,
)
_MAIL = re.compile(r"\b(?:e-?mails?|mails?|inbox|gmail)\b", re.IGNORECASE)
_MONEY = re.compile(r"\b(?:spen[dt]|spending|expenses?|costs?)\b", re.IGNORECASE)


def _range(text: str) -> str | None:
    for word, value in (
        (r"next week", "next week"),
        (r"this week|the week|week", "this week"),
        (r"tomorrow", "tomorrow"),
        (r"today|tonight", "today"),
    ):
        if re.search(rf"\b(?:{word})\b", text, re.IGNORECASE):
            return value
    return None


def _period(text: str) -> str | None:
    for word, value in (
        (r"this month|month", "month"),
        (r"this week|week", "week"),
        (r"today", "today"),
    ):
        if re.search(rf"\b(?:{word})\b", text, re.IGNORECASE):
            return value
    return None


_SEARCH = re.compile(
    r"^(?:google|search(?:\s+the\s+(?:web|internet))?(?:\s+for)?|look\s+up|find\s+out)\s+(.{3,})$",
    re.IGNORECASE,
)


def _read(tool: str, args: dict) -> list[Decision]:
    return [Decision("auto", tool, args, None, "read_words")]


def read_decisions(text: str, categories: list[str]) -> list[Decision] | None:
    """The read decision for an unambiguous question, or None to ask Needle."""
    sentence = text.strip()
    if m := _SEARCH.match(sentence):  # leaves the house, so always a card with the exact query
        query = m.group(1).strip(" ?.!")[:200]
        return [Decision("card", "web_search", {"query": query}, None, "read_words")]
    asking = is_question(sentence) or bool(re.match(r"(?:show|tell|give)\b", sentence, re.I))
    if not asking or _WRITING.search(sentence) or _OTHER.search(sentence):
        return None
    if _MAIL.search(sentence):
        return _read("check_mail", {})
    if m := _JUST_RANGE.match(sentence):
        return _read("list_events", {"range": m.group(1).lower()})
    today = not _NOT_TODAY.search(sentence)
    if today and _WEATHER.search(sentence):
        return _read("get_briefing", {"part": "weather"})
    if today and _NEWS.search(sentence):
        return _read("get_briefing", {"part": "news"})
    if today and _DINNER.search(sentence):
        return _read("get_briefing", {"part": "dinner"})
    if _MONEY.search(sentence) and (period := _period(sentence)):
        args = {"period": period}
        named = [c for c in categories if re.search(rf"\b{re.escape(c)}\b", sentence, re.I)]
        if len(named) == 1:
            args["category"] = named[0]
        return _read("expense_summary", args)
    if _CALENDAR.search(sentence) and (rng := _range(sentence)):
        return _read("list_events", {"range": rng})
    return None
