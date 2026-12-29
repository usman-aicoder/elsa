"""circles.md: the important people, grouped into up to five circles (CIRCLES.md).

Two sections; entries are edited line by line like the other data files:

    # Circles
    ## Circles
    - c-1a2b | Family | 1
    ## People
    - p-7a8b | Sara Khan | 1990-05-12 | +46 70 123 45 67 | c-1a2b c-3c4d | Loves tulips
    - p-9c0d | Omar | 05-28 | | c-3c4d |
    ## Events
    - v-5e6f | travel | Trip to Lahore | 2026-12-20 | | Lahore | p-7a8b p-9c0d | Bring gifts
    - v-6a7b | appointment | Dentist with Sara | 2026-11-12 | 14:30 | Odenplan | p-7a8b |

An event line is `id | category | title | date | time | place | people | note`; every field
but the id may be empty. Dated events also show in the calendar and the important dates.
A birthday is YYYY-MM-DD, or MM-DD when the year is unknown. The colour slot (1-5) is fixed
when a circle is made, so removing a circle never repaints the others.
"""

import re
from datetime import date
from datetime import date as Date
from datetime import time as Time
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from app.storage.models import Event, ParseWarning

FILE = "circles.md"
HEADER = "# Circles"
CIRCLES_SECTION = "## Circles"
PEOPLE_SECTION = "## People"
EVENTS_SECTION = "## Events"
MAX_CIRCLES = 5
MAX_PEOPLE = 500
MAX_EVENTS = 1000
SLOTS = range(1, MAX_CIRCLES + 1)
STARTING_CIRCLES = ("Family", "Friends", "Colleagues")

CIRCLE_ID = re.compile(r"^c-[0-9a-f]{4}$")
PERSON_ID = re.compile(r"^p-[0-9a-f]{4}$")
EVENT_ID = re.compile(r"^v-[0-9a-f]{4}$")
BIRTHDAY = re.compile(r"^(?:(\d{4})-)?(\d{2})-(\d{2})$")
PHONE = re.compile(r"^[0-9+()\- ]*$")


def _one_line(value: str, what: str) -> str:
    value = " ".join(value.split())
    if "|" in value:
        raise ValueError(f"{what} must not contain '|'")
    return value


def birthday_parts(text: str) -> tuple[int, int, int | None]:
    """(month, day, year or None) of a stored birthday; ValueError when it is not a real day."""
    m = BIRTHDAY.match(text)
    if not m:
        raise ValueError(f"bad birthday '{text}', expected YYYY-MM-DD or MM-DD")
    year = int(m.group(1)) if m.group(1) else None
    month, day = int(m.group(2)), int(m.group(3))
    if year is not None and year < 1900:
        raise ValueError("birth year must be 1900 or later")
    date(year or 2000, month, day)  # 2000 is a leap year: 29 Feb is fine without a year
    return month, day, year


class Circle(BaseModel):
    id: str
    name: str
    slot: int = Field(ge=1, le=MAX_CIRCLES)


class PersonIn(BaseModel):
    name: str = Field(max_length=60)
    birthday: str = ""  # YYYY-MM-DD, MM-DD or empty
    phone: str = Field("", max_length=30)
    circles: list[str] = Field(default=[], max_length=MAX_CIRCLES)
    note: str = Field("", max_length=200)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = _one_line(v, "name")
        if not v:
            raise ValueError("name is required")
        return v

    @field_validator("birthday")
    @classmethod
    def _birthday(cls, v: str) -> str:
        v = v.strip()
        if v:
            birthday_parts(v)
        return v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        v = _one_line(v, "phone")
        if not PHONE.match(v):
            raise ValueError("phone may only contain digits, spaces and + - ( )")
        return v

    @field_validator("circles")
    @classmethod
    def _circles(cls, v: list[str]) -> list[str]:
        if any(not CIRCLE_ID.match(c) for c in v):
            raise ValueError("bad circle id")
        return list(dict.fromkeys(v))  # drop repeats, keep order

    @field_validator("note")
    @classmethod
    def _note(cls, v: str) -> str:
        return _one_line(v, "note")


class Person(PersonIn):
    id: str


class CircleIn(BaseModel):
    name: str = Field(max_length=30)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = _one_line(v, "circle name")
        if not v:
            raise ValueError("circle name is required")
        return v


Category = Literal["", "appointment", "meeting", "travel", "visit", "other"]
CATEGORY_LABELS = {
    "appointment": "Appointment",
    "meeting": "Meeting",
    "travel": "Travel",
    "visit": "Visit",
    "other": "Event",
}


class CircleEventIn(BaseModel):
    """An appointment, meeting, trip or visit with people from my circles. Every field is
    optional so it is quick to jot down and fill in later; one of them must be filled in."""

    category: Category = ""
    title: str = Field("", max_length=80)
    date: Date | None = None
    time: Time | None = None
    place: str = Field("", max_length=80)
    people: list[str] = Field(default=[], max_length=20)  # person ids
    note: str = Field("", max_length=300)

    @field_validator("title", "place", "note")
    @classmethod
    def _text(cls, v: str, info) -> str:
        return _one_line(v, info.field_name)

    @field_validator("time")
    @classmethod
    def _minutes(cls, v: Time | None) -> Time | None:
        return v.replace(second=0, microsecond=0) if v else v

    @field_validator("people")
    @classmethod
    def _people(cls, v: list[str]) -> list[str]:
        if any(not PERSON_ID.match(p) for p in v):
            raise ValueError("bad person id")
        return list(dict.fromkeys(v))

    @model_validator(mode="after")
    def _something(self):
        if not (self.title or self.category or self.date or self.place or self.note or self.people):
            raise ValueError("fill in at least one field")
        return self


class CircleEvent(CircleEventIn):
    id: str


def event_title(e: CircleEventIn) -> str:
    """What to call an event that may have no title: 'Trip to Lahore', 'Visit', 'Event'."""
    return e.title or CATEGORY_LABELS.get(e.category, "") or "Event"


def as_calendar_event(e: CircleEvent, names: dict[str, str]) -> Event:
    """A dated Circles event as the calendar shows it."""
    assert e.date is not None
    return Event(
        id=e.id,
        date=e.date,
        all_day=e.time is None,
        start=e.time,
        title=event_title(e),
        place=e.place,
        source="circles",
        category=e.category,
        people=[names[p] for p in e.people if p in names],
        note=e.note,
    )


class CirclesData(BaseModel):
    circles: list[Circle] = []
    people: list[Person] = []
    events: list[CircleEvent] = []


def circle_line(c: Circle) -> str:
    return f"- {c.id} | {c.name} | {c.slot}"


def person_line(p: Person) -> str:
    fields = [p.id, p.name, p.birthday, p.phone, " ".join(p.circles), p.note]
    return ("- " + " | ".join(fields)).rstrip(" |")


def event_line(e: CircleEvent) -> str:
    fields = [
        e.id,
        e.category,
        e.title,
        e.date.isoformat() if e.date else "",
        e.time.strftime("%H:%M") if e.time else "",
        e.place,
        " ".join(e.people),
        e.note,
    ]
    # an empty field is written as "| |", not "|  |"
    return ("- " + fields[0] + "".join(f" | {f}" if f else " |" for f in fields[1:])).rstrip(" |")


def insert_in_section(lines: list[str], section: str, line: str) -> list[str]:
    """Put a new entry at the end of its section (before any blank lines that close it)."""
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip() == section)
    except StopIteration:
        return [*lines, section, line]
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].strip().startswith("## ")),
        len(lines),
    )
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return [*lines[:end], line, *lines[end:]]


def _reason(exc: ValueError) -> str:
    if isinstance(exc, ValidationError):
        return exc.errors()[0]["msg"].removeprefix("Value error, ")
    return str(exc)


def parse_circles(text: str) -> tuple[CirclesData, list[ParseWarning]]:
    data = CirclesData()
    warnings: list[ParseWarning] = []
    seen: set[str] = set()
    section = ""

    def warn(line_no: int, raw: str, reason: str) -> None:
        warnings.append(ParseWarning(file=FILE, line_no=line_no, text=raw, reason=reason))

    rows: list[tuple[int, str, list[str]]] = []
    event_rows: list[tuple[int, str, list[str]]] = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if line.startswith("## "):
            section = line
            continue
        if not line or line.startswith("#"):
            continue
        if not line.startswith("- "):
            warn(line_no, raw, "not an entry line (entries start with '- ')")
            continue
        fields = [f.strip() for f in line[2:].split("|")]
        if fields[0] in seen:
            warn(line_no, raw, f"duplicate id '{fields[0]}'")
            continue
        if section == CIRCLES_SECTION:
            try:
                if len(fields) != 3 or not CIRCLE_ID.match(fields[0]):
                    raise ValueError("expected 'c-xxxx | name | slot 1-5'")
                if len(data.circles) == MAX_CIRCLES:
                    raise ValueError(f"more than {MAX_CIRCLES} circles")
                name = CircleIn(name=fields[1]).name
                circle = Circle(id=fields[0], name=name, slot=int(fields[2]))
            except ValueError as exc:
                warn(line_no, raw, _reason(exc))
                continue
            seen.add(circle.id)
            data.circles.append(circle)
        elif section == PEOPLE_SECTION:
            rows.append((line_no, raw, fields))
        elif section == EVENTS_SECTION:
            event_rows.append((line_no, raw, fields))
        else:
            warn(line_no, raw, "entry outside the Circles, People and Events sections")

    known = {c.id for c in data.circles}
    for line_no, raw, fields in rows:
        try:
            if not PERSON_ID.match(fields[0]) or len(fields) < 2:
                raise ValueError("expected 'p-xxxx | name | birthday | phone | circles | note'")
            name, birthday, phone, circles = (fields[1:] + [""] * 3)[:4]
            note = " / ".join(f for f in fields[5:] if f)  # a hand-typed '|' in the note
            ids = circles.split()
            person = Person(
                id=fields[0],
                name=name,
                birthday=birthday,
                phone=phone,
                circles=[c for c in ids if c in known],
                note=note,
            )
        except ValueError as exc:
            warn(line_no, raw, _reason(exc))
            continue
        if any(c not in known for c in ids):
            warn(line_no, raw, "refers to a circle that does not exist; ignored")
        seen.add(person.id)
        data.people.append(person)

    people = {p.id for p in data.people}
    for line_no, raw, fields in event_rows:
        try:
            if not EVENT_ID.match(fields[0]):
                raise ValueError(
                    "expected 'v-xxxx | category | title | date | time | place | people | note'"
                )
            if len(data.events) == MAX_EVENTS:
                raise ValueError(f"more than {MAX_EVENTS} events")
            category, title, day, at, place, who = (fields[1:] + [""] * 6)[:6]
            ids = who.split()
            event = CircleEvent(
                id=fields[0],
                category=category.lower(),
                title=title,
                date=day or None,
                time=at or None,
                place=place,
                people=[p for p in ids if p in people],
                note=" / ".join(f for f in fields[7:] if f),
            )
        except ValueError as exc:
            warn(line_no, raw, _reason(exc))
            continue
        if any(p not in people for p in ids):
            warn(line_no, raw, "refers to a person who does not exist; ignored")
        seen.add(event.id)
        data.events.append(event)
    return data, warnings
