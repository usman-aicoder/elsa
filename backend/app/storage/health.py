"""health.md: each family member's goals and what they logged (weight, sugar, calories, ...).

    # Health
    ## Goals
    - Alex | calories | 1800
    - Alex | weight | 78 | 2027-03-31
    - Alex | sugar | 4.0-7.0
    - Alex | steps | 8000
    - Alex | activity | 30
    ## Log
    - h-ab12 | 2026-12-26 08:10 | Alex | weight | 82.0 |
    - h-cd34 | 2026-12-26 07:30 | Alex | sugar | 6.2 | fasting
    - h-ef56 | 2026-12-26 13:00 | Alex | calories | 620 | lunch: chicken biryani
    ## About
    - Alex | height | 175
    - Alex | sex | male
    - Alex | born | 1986
    - Alex | level | light
    - Alex | note | lactose intolerant

The About section is what the health setup in Telegram asks: height in cm, sex and birth year
(only for the calorie suggestion), how active a normal day is (sitting | light | active | very),
and a note to keep in mind. Units are fixed per kind: weight kg, sugar mmol/L, calories kcal,
steps, activity minutes.
A calorie goal is the most to eat in a day; steps and activity are the least to do; weight is a
target (by a date, optionally); sugar is a range.
"""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel

from app.storage.models import ParseWarning

Kind = Literal["weight", "sugar", "calories", "steps", "activity", "water", "breaks"]
KINDS: tuple[str, ...] = ("weight", "sugar", "calories", "steps", "activity", "water", "breaks")
UNITS = {"weight": "kg", "sugar": "mmol/L", "calories": "kcal", "steps": "steps",
         "activity": "min", "water": "glasses", "breaks": "breaks"}  # fmt: skip
HEADER = "# Health"
FILE = "health.md"
_ID = re.compile(r"^h-[0-9a-f]{4}$")


class Goal(BaseModel):
    person: str
    kind: Kind
    value: Decimal  # the target; for sugar the lowest of the range
    high: Decimal | None = None  # sugar: the highest of the range
    by: date | None = None  # weight: by when


class Reading(BaseModel):
    id: str
    at: datetime  # naive local time, as written
    person: str
    kind: Kind
    value: Decimal
    note: str = ""


FACTS: tuple[str, ...] = ("height", "sex", "born", "level", "note", "remind", "plan", "snooze")
LEVELS = ("sitting", "light", "active", "very")


class Fact(BaseModel):
    person: str
    key: str  # one of FACTS
    value: str


class HealthData(BaseModel):
    goals: list[Goal] = []
    readings: list[Reading] = []
    about: list[Fact] = []

    def facts(self, person: str) -> dict[str, str]:
        return {f.key: f.value for f in self.about if f.person.casefold() == person.casefold()}


def _num(text: str) -> Decimal:
    return Decimal(text.strip().replace(",", "."))


def parse_health(text: str) -> tuple[HealthData, list[ParseWarning]]:
    data, warnings, section = HealthData(), [], ""

    def warn(n: int, raw: str, why: str) -> None:
        warnings.append(ParseWarning(file=FILE, line_no=n, text=raw, reason=why))

    for n, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if line.startswith("## "):
            section = line[3:].strip().lower()
            continue
        if not line.startswith("- "):
            continue
        fields = [f.strip() for f in line[2:].split("|")]
        try:
            if section == "goals":
                if len(fields) < 3:
                    raise ValueError("expected '- person | kind | value'")
                person, kind, value = fields[0], fields[1].lower(), fields[2]
                if kind not in KINDS or not person:
                    raise ValueError(f"unknown kind '{kind}'")
                low, _, high = value.partition("-")
                by = date.fromisoformat(fields[3]) if len(fields) > 3 and fields[3] else None
                data.goals.append(Goal(person=person, kind=kind, value=_num(low),
                                       high=_num(high) if high else None, by=by))  # fmt: skip
            elif section == "log":
                if len(fields) < 5:
                    raise ValueError("expected '- h-xxxx | date time | person | kind | value'")
                rid, at, person, kind, value = fields[:5]
                if not _ID.match(rid) or kind.lower() not in KINDS:
                    raise ValueError("expected '- h-xxxx | date time | person | kind | value'")
                data.readings.append(Reading(
                    id=rid, at=datetime.fromisoformat(at), person=person, kind=kind.lower(),
                    value=_num(value), note=" | ".join(fields[5:]).strip(),
                ))  # fmt: skip
            elif section == "about":
                if len(fields) < 3 or fields[1].lower() not in FACTS or not fields[0]:
                    raise ValueError("expected '- person | height/sex/born/level/note | value'")
                value = " / ".join(f for f in fields[2:] if f)
                data.about.append(Fact(person=fields[0], key=fields[1].lower(), value=value))
            else:
                warn(n, raw, "entry outside the Goals, Log and About sections")
        except (ValueError, IndexError, InvalidOperation) as exc:
            warn(n, raw, str(exc) or "could not read this line")
    return data, warnings


def _show(d: Decimal) -> str:
    return format(d.normalize(), "f")


def goal_line(g: Goal) -> str:
    value = _show(g.value) + (f"-{_show(g.high)}" if g.high is not None else "")
    return f"- {g.person} | {g.kind} | {value}" + (f" | {g.by}" if g.by else "")


def reading_line(r: Reading) -> str:
    note = " ".join(r.note.replace("|", "/").split())
    line = f"- {r.id} | {r.at:%Y-%m-%d %H:%M} | {r.person} | {r.kind} | {_show(r.value)}"
    return f"{line} | {note}" if note else line


def _section(lines: list[str], name: str) -> tuple[int, int]:
    """(index of the heading, index after the section's last line); adds the section if missing."""
    head = next((i for i, x in enumerate(lines) if x.strip().lower() == f"## {name}"), None)
    if head is None:
        lines.append(f"## {name.capitalize()}")
        return len(lines) - 1, len(lines)
    end = next((i for i in range(head + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    while end > head + 1 and not lines[end - 1].strip():
        end -= 1
    return head, end


def with_goal(lines: list[str], g: Goal | None, person: str, kind: str) -> list[str]:
    """The Goals section with this person's goal of this kind replaced (or removed: g None).
    Every other line, readable or not, stays as it was."""
    lines = list(lines) or [HEADER]
    _section(lines, "goals")
    _section(lines, "log")  # Goals first in a new file
    head, end = _section(lines, "goals")
    keep = []
    for i, line in enumerate(lines):
        fields = (
            [f.strip() for f in line.strip()[2:].split("|")]
            if line.strip().startswith("- ")
            else []
        )
        same = (head < i < end and len(fields) >= 2 and fields[0].casefold() == person.casefold()
                and fields[1].lower() == kind)  # fmt: skip
        if not same:
            keep.append(line)
    head, end = _section(keep, "goals")
    if g is not None:
        keep.insert(end, goal_line(g))
    return keep


def with_fact(lines: list[str], person: str, key: str, value: str | None) -> list[str]:
    """The About section with this person's `key` replaced (or removed: value None or empty)."""
    lines = list(lines) or [HEADER]
    _section(lines, "goals")
    _section(lines, "log")
    head, end = _section(lines, "about")
    keep = []
    for i, line in enumerate(lines):
        fields = (
            [f.strip() for f in line.strip()[2:].split("|")] if line.strip()[:2] == "- " else []
        )
        same = (head < i < end and len(fields) >= 2 and fields[0].casefold() == person.casefold()
                and fields[1].lower() == key)  # fmt: skip
        if not same:
            keep.append(line)
    value = " ".join((value or "").replace("|", "/").split())
    if value:
        _, end = _section(keep, "about")
        keep.insert(end, f"- {person} | {key} | {value}")
    return keep


def with_reading(lines: list[str], r: Reading) -> list[str]:
    lines = list(lines) or [HEADER]
    _section(lines, "goals")
    _, end = _section(lines, "log")
    lines.insert(end, reading_line(r))
    return lines
