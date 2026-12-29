"""The dates a money question asks about, read in code so the total can be added up in code.

Qwen only gets totals for this week, this month and last month. Asked "from 30 October till
1 November", a 0.5B model picks one of those instead of adding the days up, so the period in
the question is found here and its total is written into the facts.
"""

import re
from datetime import date, timedelta

from app.ai.when import MONTHS

_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
_ORD = r"(?:st|nd|rd|th)?"
_DATE = re.compile(
    rf"\b(?:(?P<iso>\d{{4}})-(?P<im>\d{{1,2}})-(?P<id>\d{{1,2}})"
    rf"|(?P<d1>\d{{1,2}}){_ORD}(?:\s+of)?\s+(?P<m1>{_MONTH})\.?(?:,?\s+(?P<y1>\d{{4}}))?"
    rf"|(?P<m2>{_MONTH})\.?\s+(?P<d2>\d{{1,2}}){_ORD}(?:,?\s+(?P<y2>\d{{4}}))?"
    r"|(?P<rel>today|yesterday))\b",
    re.IGNORECASE,
)
_MONTH_ONLY = re.compile(
    rf"(?:\b(?P<prep>in|during|for|of)\s+)?\b(?P<m>{_MONTH})\b(?:,?\s+(?P<y>\d{{4}}))?",
    re.IGNORECASE,
)
_LAST_DAYS = re.compile(r"\b(?:last|past)\s+(\d{1,3})\s+days\b", re.IGNORECASE)
_SINCE = re.compile(r"\b(?:since|from)\s*$", re.IGNORECASE)
MONEY_WORDS = re.compile(
    r"\b(?:how\s+much|spen[dt]|spending|expenses?|cost|costs|paid|pay|money|total|kr|kronor|sek)\b",
    re.IGNORECASE,
)


def _date(m: re.Match, today: date) -> date | None:
    if m["rel"]:
        return today - timedelta(days=1) if m["rel"].lower() == "yesterday" else today
    if m["iso"]:
        year, month, day = int(m["iso"]), int(m["im"]), int(m["id"])
    else:
        day = int(m["d1"] or m["d2"])
        month = MONTHS[(m["m1"] or m["m2"]).lower()]
        year = int(m["y1"] or m["y2"] or 0)
    try:
        d = date(year or today.year, month, day)
    except ValueError:
        return None
    if not year and d > today:
        d = d.replace(year=d.year - 1)  # "30 December" asked in January is the last one
    return d


def asked_period(question: str, today: date) -> tuple[date, date] | None:
    """The first and last day a money question is about, or None if it names no dates."""
    if not MONEY_WORDS.search(question):
        return None
    if m := _LAST_DAYS.search(question):
        days = max(1, min(int(m[1]), 366))
        return today - timedelta(days=days - 1), today
    found = [(m.start(), d) for m in _DATE.finditer(question) if (d := _date(m, today))]
    if not found:  # a date that does not exist ("31 February") is not a whole month
        return None if _DATE.search(question) else _whole_month(question, today)
    if len(found) == 1:
        at, d = found[0]
        if _SINCE.search(question[:at]):
            return d, today
        return d, d
    first, last = found[0][1], found[1][1]
    return (first, last) if first <= last else (last, first)


def _whole_month(question: str, today: date) -> tuple[date, date] | None:
    """ "expenses in october" or "spent in march 2026": the whole month, with no day named.
    Without a year it is the latest such month that has begun ("may" alone is a verb, so it
    needs "in" or a year)."""
    for m in _MONTH_ONLY.finditer(question):
        month = MONTHS[m["m"].lower()]
        if m["m"].lower() == "may" and not (m["prep"] or m["y"]):
            continue
        year = int(m["y"]) if m["y"] else today.year - (1 if month > today.month else 0)
        start = date(year, month, 1)
        return start, (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    return None
