"""Turn the user's own date/time words ("tomorrow at 9", "every Monday at 7:30") into values.

Needle copies these phrases verbatim; this module resolves them. Anything it cannot read is
left empty, and the confirmation card shows that so the user fills it in - never a guess
that is saved silently.
"""

import re
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from datetime import date as Date
from datetime import time as Time

WEEKDAYS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5, "sunday": 6, "sun": 6,
}  # fmt: skip
MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4,
    "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9, "october": 10, "oct": 10, "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}  # fmt: skip
PARTS_OF_DAY = {
    "morning": time(9),
    "noon": time(12),
    "midday": time(12),
    "lunchtime": time(12),
    "afternoon": time(14),
    "evening": time(18),
    "tonight": time(20),
    "night": time(20),
    "midnight": time(0),
}
NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}

_DAY = "|".join(sorted(WEEKDAYS, key=len, reverse=True))
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
_CLOCK = r"(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?"


@dataclass
class When:
    date: Date | None = None
    time: Time | None = None
    end: Time | None = None
    repeat: str | None = None  # None, "daily" or "weekly"
    weekday: int | None = None  # for weekly
    notes: list[str] = field(default_factory=list)  # what the card should point out


def _hour(h: int, minute: int, suffix: str | None, assume_pm_for_small: bool) -> time | None:
    suffix = (suffix or "").replace(".", "")
    if suffix == "pm" and h < 12:
        h += 12
    elif suffix == "am" and h == 12:
        h = 0
    elif not suffix and assume_pm_for_small and 1 <= h <= 6:
        h += 12  # "at 5" almost always means 17:00 for a personal assistant
    if not (0 <= h <= 23 and 0 <= minute <= 59):
        return None
    return time(h, minute)


def _take(pattern: str, text: str) -> tuple[re.Match | None, str]:
    m = re.search(pattern, text)
    if not m:
        return None, text
    return m, (text[: m.start()] + " " + text[m.end() :]).strip()


def _next_weekday(today: date, weekday: int, skip_this_week: bool) -> date:
    ahead = (weekday - today.weekday()) % 7
    if skip_this_week:
        monday_next = today + timedelta(days=7 - today.weekday())
        return monday_next + timedelta(days=weekday)
    return today + timedelta(days=ahead)


def resolve(phrase: str, today: date) -> When:
    text = " " + phrase.lower().replace(",", " ") + " "
    text = re.sub(r"\s+", " ", text)
    w = When()

    # --- repeats: "every day", "daily", "every monday", "mondays" ------------------------
    m, text = _take(r"\b(every ?day|daily|each day)\b", text)
    if m:
        w.repeat = "daily"
    else:
        m, text = _take(rf"\b(?:every|each)\s+(?:week\s+on\s+)?({_DAY})\b", text)
        if not m:
            m, text = _take(rf"\b({_DAY})s\b", text)
        if m:
            w.repeat, w.weekday = "weekly", WEEKDAYS[m.group(1)]

    # --- ISO dates first, so "2026-12-24" is not read as a time range ----------------------
    m, text = _take(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
    if m:
        try:
            w.date = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            w.notes.append(f"'{m.group(0)}' is not a real date")

    # --- time ranges and times (before other dates, so "9-10" is not read as a day) ------
    m, text = _take(rf"\b(?:from\s+)?{_CLOCK}\s*(?:-|–|to|until|till)\s*{_CLOCK}\b", text)
    if m:
        end_suffix = m.group(6)
        start_suffix = m.group(3) or (end_suffix if int(m.group(1)) <= int(m.group(4)) else None)
        w.time = _hour(int(m.group(1)), int(m.group(2) or 0), start_suffix, True)
        w.end = _hour(int(m.group(4)), int(m.group(5) or 0), end_suffix, True)
        if w.time and w.end and w.end <= w.time and not end_suffix:
            w.end = _hour(int(m.group(4)) + 12, int(m.group(5) or 0), None, False)
    else:
        m, text = _take(r"\b(\d{1,2})[:.](\d{2})\s*(am|pm|a\.m\.|p\.m\.)?\b", text)
        if not m:
            m, text = _take(r"\b(\d{1,2})()\s*(am|pm|a\.m\.|p\.m\.)(?=\s|$)", text)
        if not m:
            bare_hour = r"\b(?:at|@)\s+(\d{1,2})()()(?:\s*o'?clock)?\b(?!\s*(?:" + _MONTH + "))"
            m, text = _take(bare_hour, text)
        if m:
            w.time = _hour(int(m.group(1)), int(m.group(2) or 0), m.group(3) or None, True)
            if w.time is None:
                w.notes.append(f"Could not read the time in '{phrase}'")

    # --- other dates ----------------------------------------------------------------------
    if w.date is None:
        m, text = _take(
            rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH})\b(?:\s+(\d{{4}}))?", text
        )
        day_first = True
        if not m:
            m, text = _take(rf"\b({_MONTH})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:\s+(\d{{4}}))?", text)
            day_first = False
        if m:
            day, month = (m.group(1), m.group(2)) if day_first else (m.group(2), m.group(1))
            year = int(m.group(3)) if m.group(3) else today.year
            try:
                d = date(year, MONTHS[month], int(day))
                if not m.group(3) and d < today:
                    d = date(year + 1, MONTHS[month], int(day))
                w.date = d
            except ValueError:
                w.notes.append(f"'{m.group(0).strip()}' is not a real date")
    if w.date is None:
        rules = [
            (r"\bday after tomorrow\b", lambda _m: today + timedelta(days=2)),
            (r"\btomorrow\b", lambda _m: today + timedelta(days=1)),
            (r"\b(today|tonight)\b", lambda _m: today),
            (r"\byesterday\b", lambda _m: today - timedelta(days=1)),
            (
                r"\bin\s+(\d+|a|an|one|two|three|four|five)\s+(day|week)s?\b",
                lambda m: today
                + timedelta(
                    days=(int(m.group(1)) if m.group(1).isdigit() else NUMBER_WORDS[m.group(1)])
                    * (7 if m.group(2) == "week" else 1)
                ),
            ),
            (r"\bnext\s+week\b", lambda _m: _next_weekday(today, 0, skip_this_week=True)),
            (r"\b(?:this\s+)?weekend\b", lambda _m: _next_weekday(today, 5, False)),
            (
                rf"\bnext\s+({_DAY})\b",
                lambda m: _next_weekday(today, WEEKDAYS[m.group(1)], skip_this_week=True),
            ),
            (
                rf"\b(?:this\s+|on\s+)?({_DAY})\b",
                lambda m: _next_weekday(today, WEEKDAYS[m.group(1)], skip_this_week=False),
            ),
        ]
        for pattern, compute in rules:
            m, rest = _take(pattern, text)
            if m:
                w.date, text = compute(m), rest
                break

    # --- parts of the day ("tomorrow morning", "tonight") ---------------------------------
    for word, t in PARTS_OF_DAY.items():
        if re.search(rf"\b{word}\b", text) or (word == "tonight" and "tonight" in phrase.lower()):
            if w.time is None:
                w.time = t
            break

    if w.repeat:
        w.date = None
    if w.date is not None and w.date < today:
        w.notes.append(f"{w.date.isoformat()} is in the past")
    return w
