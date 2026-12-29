"""Circles: people grouped into up to five circles (CIRCLES.md), and the appointments, trips
and visits they join. The only writer of circles.md.

The file is created on first use with Family, Friends and Colleagues, and the onboarding
family list is copied into Family once, so there is one place for people from then on.
"""

from collections.abc import Callable
from datetime import date, datetime

from pydantic import BaseModel

from app.services.actions import Conflict, Invalid, NotFound
from app.storage import writer
from app.storage.circles import (
    CIRCLES_SECTION,
    EVENTS_SECTION,
    FILE,
    HEADER,
    MAX_CIRCLES,
    MAX_EVENTS,
    MAX_PEOPLE,
    PEOPLE_SECTION,
    SLOTS,
    STARTING_CIRCLES,
    Circle,
    CircleEvent,
    CircleEventIn,
    CircleIn,
    CirclesData,
    Person,
    PersonIn,
    birthday_parts,
    circle_line,
    event_line,
    insert_in_section,
    person_line,
)
from app.storage.store import DataStore


class CircleOut(Circle):
    count: int


class CirclesOut(BaseModel):
    circles: list[CircleOut]
    people: list[Person]
    events: list[CircleEvent]  # by date; events without a date last


class MembershipIn(BaseModel):
    add: str | None = None
    remove: str | None = None


class Circles:
    def __init__(self, store: DataStore, clock: Callable[[], datetime]):
        self.store = store
        self.clock = clock

    @property
    def _path(self):
        return self.store.path(FILE)

    def _edit(self, change: Callable[[list[str]], list[str]]) -> None:
        self.ensure()
        writer.edit_lines(self._path, HEADER, change)
        self.store.invalidate(FILE)

    def _data(self) -> CirclesData:
        self.ensure()
        return self.store.circles()[0]

    # --- first use --------------------------------------------------------------------

    def ensure(self) -> None:
        """Create circles.md with the starting circles and the onboarding family."""
        if self._path.exists():
            return
        family = self.store.profile()[0].family

        def seed(lines: list[str]) -> list[str]:
            if any(writer.line_id(line) for line in lines):
                return lines  # another request created it first
            out = [HEADER, CIRCLES_SECTION]
            ids: list[str] = []
            for slot, name in enumerate(STARTING_CIRCLES, start=1):
                ids.append(writer.new_id("c", out))
                out.append(circle_line(Circle(id=ids[-1], name=name, slot=slot)))
            out.append(PEOPLE_SECTION)
            for m in family:
                person = Person(
                    id=writer.new_id("p", out),
                    name=m.name,
                    birthday=m.birthday.isoformat() if m.birthday else "",
                    circles=[ids[0]],
                    note=m.relation.capitalize(),
                )
                out.append(person_line(person))
            return out

        writer.edit_lines(self._path, HEADER, seed)
        self.store.invalidate(FILE)

    # --- reading ----------------------------------------------------------------------

    def overview(self) -> CirclesOut:
        data = self._data()
        counts = {c.id: 0 for c in data.circles}
        for p in data.people:
            for c in p.circles:
                counts[c] += 1
        return CirclesOut(
            circles=[CircleOut(**c.model_dump(), count=counts[c.id]) for c in data.circles],
            people=sorted(data.people, key=lambda p: p.name.casefold()),
            events=sorted(
                data.events,
                key=lambda e: (e.date is None, e.date or date.min, e.time is not None, e.time),
            ),
        )

    @staticmethod
    def _find(items: list, entry_id: str, what: str):
        for item in items:
            if item.id == entry_id:
                return item
        raise NotFound(f"{what} '{entry_id}' not found")

    # --- circles ----------------------------------------------------------------------

    @staticmethod
    def _unique(data: CirclesData, name: str, keep: str | None = None) -> None:
        if any(c.name.casefold() == name.casefold() and c.id != keep for c in data.circles):
            raise Conflict(f"there is already a circle called '{name}'")

    def add_circle(self, data_in: CircleIn) -> Circle:
        data = self._data()
        if len(data.circles) >= MAX_CIRCLES:
            raise Conflict(f"you can have at most {MAX_CIRCLES} circles")
        self._unique(data, data_in.name)
        used = {c.slot for c in data.circles}
        slot = next(s for s in SLOTS if s not in used)
        created: list[Circle] = []

        def change(lines: list[str]) -> list[str]:
            circle = Circle(id=writer.new_id("c", lines), name=data_in.name, slot=slot)
            created.append(circle)
            return insert_in_section(lines, CIRCLES_SECTION, circle_line(circle))

        self._edit(change)
        return created[0]

    def rename_circle(self, circle_id: str, data_in: CircleIn) -> Circle:
        data = self._data()
        old = self._find(data.circles, circle_id, "circle")
        self._unique(data, data_in.name, keep=circle_id)
        circle = old.model_copy(update={"name": data_in.name})
        self._edit(lambda ls: writer.replace_line(ls, circle_id, circle_line(circle)))
        return circle

    def delete_circle(self, circle_id: str) -> None:
        """Remove the circle; its people stay and only leave this circle."""
        data = self._data()
        self._find(data.circles, circle_id, "circle")
        changed = {}
        for p in data.people:
            if circle_id in p.circles:
                left = [c for c in p.circles if c != circle_id]
                changed[p.id] = person_line(p.model_copy(update={"circles": left}))

        def change(lines: list[str]) -> list[str]:
            out = []
            for line in lines:
                entry = writer.line_id(line)
                if entry == circle_id:
                    continue
                out.append(changed.get(entry, line) if entry else line)
            return out

        self._edit(change)

    # --- people -----------------------------------------------------------------------

    def _check(self, data: CirclesData, person: PersonIn) -> None:
        known = {c.id for c in data.circles}
        unknown = [c for c in person.circles if c not in known]
        if unknown:
            raise Invalid(f"unknown circle '{unknown[0]}'")
        if person.birthday:
            month, day, year = birthday_parts(person.birthday)
            if year is not None and date(year, month, day) > self.clock().date():
                raise Invalid("birthday cannot be in the future")

    def add_person(self, data_in: PersonIn) -> Person:
        data = self._data()
        if len(data.people) >= MAX_PEOPLE:
            raise Conflict(f"you can have at most {MAX_PEOPLE} people")
        self._check(data, data_in)
        created: list[Person] = []

        def change(lines: list[str]) -> list[str]:
            person = Person(id=writer.new_id("p", lines), **data_in.model_dump())
            created.append(person)
            return insert_in_section(lines, PEOPLE_SECTION, person_line(person))

        self._edit(change)
        return created[0]

    def update_person(self, person_id: str, data_in: PersonIn) -> Person:
        data = self._data()
        self._find(data.people, person_id, "person")
        self._check(data, data_in)
        person = Person(id=person_id, **data_in.model_dump())
        self._edit(lambda ls: writer.replace_line(ls, person_id, person_line(person)))
        return person

    def change_membership(self, person_id: str, change_in: MembershipIn) -> Person:
        data = self._data()
        old = self._find(data.people, person_id, "person")
        circles = [c for c in old.circles if c != change_in.remove]
        if change_in.add and change_in.add not in circles:
            self._find(data.circles, change_in.add, "circle")
            circles.append(change_in.add)
        person = old.model_copy(update={"circles": circles})
        self._edit(lambda ls: writer.replace_line(ls, person_id, person_line(person)))
        return person

    def delete_person(self, person_id: str) -> None:
        """Remove the person; their events stay, without them."""
        data = self._data()
        self._find(data.people, person_id, "person")
        changed = {
            e.id: event_line(
                e.model_copy(update={"people": [p for p in e.people if p != person_id]})
            )
            for e in data.events
            if person_id in e.people
        }

        def change(lines: list[str]) -> list[str]:
            out = []
            for line in lines:
                entry = writer.line_id(line)
                if entry == person_id:
                    continue
                out.append(changed.get(entry, line) if entry else line)
            return out

        self._edit(change)

    # --- events (appointments, meetings, trips, visits) -------------------------------

    @staticmethod
    def _check_event(data: CirclesData, event: CircleEventIn) -> None:
        known = {p.id for p in data.people}
        unknown = [p for p in event.people if p not in known]
        if unknown:
            raise Invalid(f"unknown person '{unknown[0]}'")

    def add_event(self, data_in: CircleEventIn) -> CircleEvent:
        data = self._data()
        if len(data.events) >= MAX_EVENTS:
            raise Conflict(f"you can have at most {MAX_EVENTS} events")
        self._check_event(data, data_in)
        created: list[CircleEvent] = []

        def change(lines: list[str]) -> list[str]:
            event = CircleEvent(id=writer.new_id("v", lines), **data_in.model_dump())
            created.append(event)
            return insert_in_section(lines, EVENTS_SECTION, event_line(event))

        self._edit(change)
        return created[0]

    def update_event(self, event_id: str, data_in: CircleEventIn) -> CircleEvent:
        data = self._data()
        self._find(data.events, event_id, "event")
        self._check_event(data, data_in)
        event = CircleEvent(id=event_id, **data_in.model_dump())
        self._edit(lambda ls: writer.replace_line(ls, event_id, event_line(event)))
        return event

    def delete_event(self, event_id: str) -> None:
        self._find(self._data().events, event_id, "event")
        self._edit(lambda ls: writer.remove_line(ls, event_id))
