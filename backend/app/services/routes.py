"""Routes with SL: "next bus to Odenplan", "how do I get to the dentist?".

Where to: a calendar event the sentence names (its place, and its start as the time to be
there), else a stop, address or place SL knows. From where: what the sentence says, else a
location just shared in Telegram, else home (Settings → Routes, kept in preferences.md). Up to
three ways come back; picking one shows the steps and offers a reminder to leave.
"""

import re
import secrets
from datetime import date, datetime, timedelta

from pydantic import BaseModel

from app.ai.route_words import RouteIntent
from app.ai.when import resolve
from app.integrations.sl import SL, Place, RouteError, Trip
from app.storage import writer
from app.storage.store import DataStore

EVENT_DAYS = 14
LEAVE_EARLY_MIN = 5
ICONS = {"walk": "🚶", "bus": "🚌", "metro": "🚇", "train": "🚆", "tram": "🚋", "boat": "⛴",
         "taxi": "🚕"}  # fmt: skip


class RouteLeg(BaseModel):
    mode: str
    line: str
    direction: str
    start: str
    end: str
    depart: datetime
    arrive: datetime
    platform: str = ""
    minutes: int


class RouteOption(BaseModel):
    depart: datetime
    arrive: datetime
    minutes: int
    changes: int
    summary: str  # "🚶 5 · 🚇 17 · 🚇 10"
    legs: list[RouteLeg]
    leave_at: datetime  # when a reminder to leave would go off


class Routes(BaseModel):
    id: str
    start: str
    end: str
    asked: str  # "leaving now", "arriving by 09:00 on Mon 28 Dec"
    event: str = ""  # the calendar event the destination came from
    options: list[RouteOption]
    note: str | None = None


def _hhmm(d: datetime) -> str:
    return f"{d:%H:%M}"


def _option(t: Trip) -> RouteOption:
    legs = [RouteLeg(**vars(leg)) for leg in t.legs]
    parts = [f"{ICONS.get(leg.mode, '•')} {leg.line or f'{leg.minutes} min'}" for leg in legs
             if leg.mode != "walk" or leg.minutes >= 2]  # fmt: skip
    return RouteOption(depart=t.depart, arrive=t.arrive, minutes=t.minutes, changes=t.changes,
                       summary=" · ".join(parts), legs=legs,
                       leave_at=t.depart - timedelta(minutes=LEAVE_EARLY_MIN))  # fmt: skip


def _fold(text: str) -> str:
    t = re.sub(r"^(?:the|my|our)\s+", "", text.casefold().strip())
    return re.sub(r"\s+(?:appointment|meeting|event)$", "", t)


class RouteService:
    def __init__(self, sl: SL, store: DataStore, clock):
        self.sl, self.store, self.clock = sl, store, clock

    # -- home ------------------------------------------------------------------------------

    def home(self) -> str:
        return self.store.preferences()[0].home

    async def set_home(self, text: str) -> str:
        """Check the address with SL, then keep it under "## Home" in preferences.md."""
        text = " ".join(text.split())[:200]
        if text:
            place = await self.sl.find(text)
            if place is None:
                raise RouteError(f"SL does not know “{text}”. Try the street and number, or a "
                                 "stop near home.", "not_found")  # fmt: skip
        path = self.store.path("preferences.md")
        old = path.read_text(encoding="utf-8") if path.exists() else "# Preferences\n"
        lines, out, skipping = old.splitlines(), [], False
        for line in lines:
            if line.strip().lower() == "## home":
                skipping = True
                continue
            if skipping and line.startswith("## "):
                skipping = False
            if not skipping:
                out.append(line)
        while out and not out[-1].strip():
            out.pop()
        if text:
            out += ["## Home", f"- {text}"]
        writer.atomic_write(path, "\n".join(out) + "\n")
        self.store.invalidate("preferences.md")
        return text

    # -- planning --------------------------------------------------------------------------

    def _event(self, wanted: str, now: datetime):
        """The next event the sentence names ("the dentist"), with a place."""
        want = _fold(wanted)
        if len(want) < 3:
            return None
        soon = [
            e for e in self.store.events()
            if e.place and now.date() <= e.date <= now.date() + timedelta(days=EVENT_DAYS)
            and (want in _fold(e.title) or _fold(e.title) in want)
            and not (e.date == now.date() and e.start and e.start <= now.time())
        ]  # fmt: skip
        soon.sort(key=lambda e: (e.date, e.start or datetime.min.time()))
        return soon[0] if soon else None

    async def _place(self, name: str, what: str) -> Place:
        if name.casefold() == "home":
            if not self.home():
                raise RouteError("I don't know where home is yet. Add it in Settings → Routes.",
                                 "no_home")  # fmt: skip
            name = self.home()
        place = await self.sl.find(name)
        if place is None:
            raise RouteError(f"SL does not know “{name}” ({what}). Try a stop or street name.",
                             "not_found")  # fmt: skip
        return place

    async def plan(self, intent: RouteIntent, here: tuple[float, float] | None = None) -> Routes:
        now = self.clock()
        at: datetime | None = None
        arrive = intent.arrive
        event = self._event(intent.to, now) if intent.to.casefold() != "home" else None
        to_name = event.place if event else intent.to
        if intent.when:
            w = resolve(intent.when, now.date())
            day: date = w.date or now.date()
            if w.time is not None:
                at = datetime.combine(day, w.time, now.tzinfo)
                if w.date is None and at < now:  # "at 8" when it is already 9: tomorrow
                    at += timedelta(days=1)
            else:
                at = datetime.combine(day, now.time(), now.tzinfo) if day != now.date() else None
        elif event and event.start:
            at, arrive = datetime.combine(event.date, event.start, now.tzinfo), True
        end = await self._place(to_name, "where to")
        if intent.origin:
            start = await self._place(intent.origin, "where from")
        elif here:
            start = Place(name="where you are", lat=here[0], lon=here[1])
        elif self.home():
            start = await self._place("home", "where from")
        else:
            raise RouteError("Where from? Add your home in Settings → Routes, send your location "
                             "in Telegram, or say “… from Odenplan”.", "no_start")  # fmt: skip
        trips = await self.sl.trips(start, end, at or now, arrive, intent.mode)
        # SL also lists one that has just left; that is no use any more
        trips = [t for t in trips if t.depart >= now - timedelta(minutes=1)] or trips
        note = None
        if intent.mode:
            same = [t for t in trips if any(leg.mode == intent.mode for leg in t.legs)]
            if same:
                trips = same
            else:
                note = f"No {intent.mode} on these trips; here are the quickest ways."
        trips = sorted(trips, key=lambda t: t.arrive if arrive else t.depart)[:3]
        if not trips:
            raise RouteError(f"SL found no way from {start.name} to {end.name} then.", "not_found")
        if at is None:
            asked = "leaving now"
        else:
            day_word = "today" if at.date() == now.date() else f"on {at:%a} {at.day} {at:%b}"
            asked = f"{'arriving by' if arrive else 'leaving at'} {_hhmm(at)} {day_word}"
        label = f"{event.title} ({event.place})" if event else ""
        return Routes(id="r-" + secrets.token_hex(4), start=start.name, end=end.name, asked=asked,
                      event=label, options=[_option(t) for t in trips], note=note)  # fmt: skip
