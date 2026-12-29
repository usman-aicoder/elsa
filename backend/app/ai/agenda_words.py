"""A question about what is in the calendar or what the reminders are, for any day, week or
month ("events in January", "what's on next week?", "reminders for Friday", "what do I have
on 5 Feb"). Read in code with app.ai.ranges, so the answer does not depend on a small model
knowing the period. Only reads come out of here; nothing is written, and a sentence that
adds or changes something is left to the other readers.
"""

import re
from datetime import date

from app.ai import ranges
from app.ai.decision import Decision
from app.ai.guard import is_question
from app.ai.when import MONTHS, WEEKDAYS

_WRITING = re.compile(
    r"\b(?:add|log|put|set|create|save|remind me|book|schedule (?:a|an|the|me)|plan|note|record|"
    r"spent|paid|delete|remove|cancel|move|change|edit|update|rename|reschedule)\b",
    re.IGNORECASE,
)
_ELSEWHERE = re.compile(
    r"\b(?:spen[dt]|spending|expenses?|costs?|e-?mails?|inbox|weather|forecast|news|dinner|"
    r"lunch|breakfast|birthdays?)\b",
    re.IGNORECASE,
)
_ASKING = re.compile(r"^(?:show|tell|give|list|check|see|display|get|find|open)\b", re.IGNORECASE)
_REMINDERS = re.compile(r"\breminders?\b", re.IGNORECASE)
_EVENTS = re.compile(r"\b(?:events?|appointments?|meetings?)\b", re.IGNORECASE)
_CALENDAR = re.compile(
    r"\b(?:calendar|schedule|agenda|plans|what'?s on|whats on|what do i have|what have i got|"
    r"what is on|what am i doing|am i free|busy)\b",
    re.IGNORECASE,
)


# A short phrase of only these words ("events in January", "reminders next week", "calendar
# friday") is a request to look. Any other word ("dentist appointment tomorrow at 9") makes it
# something else, so it is left to the readers that add things.
_PLAIN = (
    {"in", "on", "for", "of", "the", "my", "all", "any", "from", "to", "till", "until", "and",
     "me", "next", "this", "last", "coming", "following", "week", "weekend", "month", "day",
     "days", "today", "tomorrow", "yesterday", "tonight", "after", "events", "event", "reminder",
     "reminders", "calendar", "schedule", "agenda", "appointments", "appointment", "meetings",
     "meeting", "plans", "year"}
    | set(MONTHS) | set(WEEKDAYS)
)  # fmt: skip


def _only_plain_words(sentence: str) -> bool:
    words = re.findall(r"[a-z]+|\d+", sentence.casefold())
    return bool(words) and all(w in _PLAIN or w.isdigit() for w in words)


def parse(text: str, today: date, week_start: str = "mon") -> Decision | None:
    sentence = ranges.fix_typos(text.strip()).strip()
    if not sentence or _WRITING.search(sentence) or _ELSEWHERE.search(sentence):
        return None
    reminders = bool(_REMINDERS.search(sentence))
    events = bool(_EVENTS.search(sentence))
    calendar = bool(_CALENDAR.search(sentence))
    if not (reminders or events or calendar):
        return None
    asking = is_question(sentence) or bool(_ASKING.match(sentence)) or _only_plain_words(sentence)
    if not asking:
        return None
    span = ranges.parse(sentence, today, week_start)
    if span is None:
        return None
    what = "reminders" if reminders and not (events or calendar) else "both"
    if events and not (reminders or calendar):
        what = "events"
    args = {"start": span.start.isoformat(), "end": span.end.isoformat(), "label": span.label,
            "what": what}  # fmt: skip
    return Decision("auto", "list_events", args, None, "agenda_words")
