"""Which days a calendar question is about, read in code: "january", "next month", "friday",
"5 jan", "from 10 to 16 feb", "next 10 days", "this weekend".

The answer is a first and last day and a short label. Nothing is guessed: no period named
means None, and the caller falls back to the other readers. Misspellings of the month,
weekday and calendar words ("januray", "calnedar") are corrected first.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from difflib import get_close_matches

from app.ai.when import MONTHS, WEEKDAYS
from app.timeutil import month_bounds, week_bounds

MAX_DAYS = 400
FULL_MONTHS = [m for m in MONTHS if len(m) > 4 or m in ("june", "july", "march", "april")]
FULL_DAYS = [d for d in WEEKDAYS if d.endswith("day")]
VOCABULARY = [
    *FULL_MONTHS, *FULL_DAYS, "calendar", "schedule", "agenda", "appointments", "appointment",
    "reminders", "reminder", "events", "meetings", "tomorrow", "yesterday", "weekend",
    "tonight",
]  # fmt: skip
_KNOWN = set(MONTHS) | set(WEEKDAYS) | set(VOCABULARY)


@dataclass
class Span:
    start: date
    end: date
    label: str


def fix_typos(text: str) -> str:
    """Words of five letters or more that are one slip away from a month, weekday or calendar
    word are replaced by it ("januray" → "january"); everything else is kept."""
    out = []
    for word in re.split(r"(\W+)", text):
        low = word.casefold()
        if len(low) >= 5 and low.isalpha() and low not in _KNOWN:
            close = get_close_matches(low, VOCABULARY, n=1, cutoff=0.8)
            word = close[0] if close else word
        out.append(word)
    return "".join(out)


def _nearest(month: int, day: int, today: date, year: int | None) -> date | None:
    """`day month` in the given year, or in the year that puts it closest to today."""
    years = [year] if year else [today.year - 1, today.year, today.year + 1]
    options = []
    for y in years:
        try:
            options.append(date(y, month, day))
        except ValueError:
            continue
    return min(options, key=lambda d: abs((d - today).days)) if options else None


_ORD = r"(?:st|nd|rd|th)?"
_MON = "|".join(sorted(MONTHS, key=len, reverse=True))
_DAYS = "|".join(sorted(WEEKDAYS, key=len, reverse=True))
_DATE = re.compile(
    rf"\b(?:(?P<iso>\d{{4}})-(?P<im>\d{{1,2}})-(?P<id>\d{{1,2}})"
    rf"|(?P<d1>\d{{1,2}}){_ORD}(?:\s+of)?\s+(?P<m1>{_MON})\b\.?(?:,?\s+(?P<y1>\d{{4}}))?"
    rf"|(?P<m2>{_MON})\b\.?\s+(?P<d2>\d{{1,2}}){_ORD}\b(?:,?\s+(?P<y2>\d{{4}}))?)",
    re.IGNORECASE,
)
_MONTH = re.compile(rf"\b(?:in|during|for|of)?\s*\b(?P<m>{_MON})\b(?:,?\s+(?P<y>\d{{4}}))?", re.I)
_WEEKDAY = re.compile(rf"\b(?:(?P<which>next|last|this|on)\s+)?(?P<d>{_DAYS})\b", re.IGNORECASE)
_NEXT_N = re.compile(r"\b(?:next|coming|following)\s+(\d{1,3})\s+(days?|weeks?|months?)\b", re.I)


def _dates(text: str, today: date) -> list[date]:
    found = []
    for m in _DATE.finditer(text):
        if m["iso"]:
            try:
                found.append(date(int(m["iso"]), int(m["im"]), int(m["id"])))
            except ValueError:
                pass
            continue
        month = MONTHS[(m["m1"] or m["m2"]).lower()]
        year = m["y1"] or m["y2"]
        if d := _nearest(month, int(m["d1"] or m["d2"]), today, int(year) if year else None):
            found.append(d)
    return found


def _day_label(d: date, today: date) -> str:
    names = {0: "Today", 1: "Tomorrow", -1: "Yesterday"}
    return names.get((d - today).days) or f"{d:%a} {d.day} {d:%b}"


def parse(text: str, today: date, week_start: str = "mon") -> Span | None:
    text = fix_typos(text)
    low = text.casefold()

    if m := _NEXT_N.search(low):
        n = int(m[1])
        unit = m[2].rstrip("s")
        days = n * {"day": 1, "week": 7, "month": 30}[unit]
        end = today + timedelta(days=min(days, MAX_DAYS) - 1)
        return Span(today, end, f"The next {n} {m[2]}")

    # "10 to 16 feb": a day range inside one month
    if m := re.search(rf"\b(\d{{1,2}})\s*(?:to|-|–|till|until)\s*(\d{{1,2}})\s+({_MON})\b", low):
        month = MONTHS[m[3]]
        a = _nearest(month, int(m[1]), today, None)
        b = _nearest(month, int(m[2]), today, a.year if a else None)
        if a and b and a <= b:
            return Span(a, b, f"{a.day} {a:%b} – {b.day} {b:%b}")

    dates = _dates(low, today)
    if len(dates) >= 2 and re.search(r"\b(?:to|till|until|and|-|–)\b", low):
        first, last = sorted(dates[:2])
        if (last - first).days < MAX_DAYS:
            return Span(first, last, f"{first.day} {first:%b} – {last.day} {last:%b}")
    if dates:
        return Span(dates[0], dates[0], _day_label(dates[0], today))
    if "day after tomorrow" in low:
        d = today + timedelta(days=2)
        return Span(d, d, _day_label(d, today))
    for word, shift in (("tomorrow", 1), ("yesterday", -1)):
        if re.search(rf"\b{word}\b", low):
            d = today + timedelta(days=shift)
            return Span(d, d, word.capitalize())
    if re.search(r"\b(?:today|tonight)\b", low):
        return Span(today, today, "Today")
    if m := re.search(r"\b(this|next|last)\s+weekend\b", low):
        saturday = week_bounds(today, "mon")[0] + timedelta(days=5)
        saturday += timedelta(days={"this": 0, "next": 7, "last": -7}[m[1]])
        return Span(saturday, saturday + timedelta(days=1), f"{m[1].capitalize()} weekend")
    if m := re.search(r"\b(?:(this|next|last)\s+)?week\b", low):
        which = m[1] or "this"
        base = today + timedelta(days={"this": 0, "next": 7, "last": -7}[which])
        start, end = week_bounds(base, week_start)
        return Span(start, end, f"{which.capitalize()} week")
    if m := re.search(r"\b(this|next|last)\s+month\b", low):
        shift = {"this": 0, "next": 1, "last": -1}[m[1]]
        first = month_bounds(today)[0]
        base = (first + timedelta(days=32 * shift if shift > 0 else -1 if shift else 0)).replace(
            day=1
        )
        start, end = month_bounds(base)
        return Span(start, end, f"{start:%B %Y}")
    if m := _MONTH.search(low):
        month = MONTHS[m["m"].lower()]
        said_in = re.search(r"(?<!\w)(?:in|during|for|of)\s+may(?!\w)", low)
        if m["m"].lower() != "may" or m["y"] or said_in:  # "may" alone is a verb
            if m["y"]:
                year = int(m["y"])
            else:  # the month closest to today: "january" in December is next month
                year = min(
                    (today.year - 1, today.year, today.year + 1),
                    key=lambda y: abs((date(y, month, 15) - today).days),
                )
            start, end = month_bounds(date(year, month, 1))
            return Span(start, end, f"{start:%B %Y}")
    if m := _WEEKDAY.search(low):
        target = WEEKDAYS[m["d"].lower()]
        if m["which"] == "last":
            d = today - timedelta(days=(today.weekday() - target) % 7 or 7)
        else:  # "friday", "on friday", "this friday": today if it is one, else the coming one
            d = today + timedelta(days=(target - today.weekday()) % 7)
            if m["which"] == "next" and d == today:
                d += timedelta(days=7)
        return Span(d, d, _day_label(d, today))
    return None
