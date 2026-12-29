"""Reads the data folder. Files are re-parsed only when they change on disk.
Writes go through app.services.actions, which calls invalidate() after each one."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.storage import parsers
from app.storage.circles import CirclesData, as_calendar_event, parse_circles
from app.storage.food import FoodData, parse_food
from app.storage.grocery import parse_grocery
from app.storage.health import HealthData, parse_health
from app.storage.models import Event, ParseWarning, Preferences
from app.storage.products import parse_products
from app.storage.profile import Profile, parse_profile
from app.storage.receipts import parse_receipts


class DataStore:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self._cache: dict[str, tuple[tuple[int, int], Any]] = {}
        # Events that live elsewhere and are only shown (Google Calendar); set at startup.
        self.external_events: Callable[[], list[Event]] | None = None

    def path(self, name: str) -> Path:
        return self.data_dir / name

    def invalidate(self, name: str) -> None:
        self._cache.pop(name, None)

    def _load(self, name: str, parse) -> Any:
        path = self.data_dir / name
        try:
            stat = path.stat()
        except FileNotFoundError:
            return parse("")
        key = (stat.st_mtime_ns, stat.st_size)
        cached = self._cache.get(name)
        if cached and cached[0] == key:
            return cached[1]
        value = parse(path.read_text(encoding="utf-8"))
        self._cache[name] = (key, value)
        return value

    def calendar(self) -> parsers.ParseResult:
        return self._load("calendar.md", parsers.parse_calendar)

    def reminders(self) -> parsers.ParseResult:
        return self._load("reminders.md", parsers.parse_reminders)

    def expenses(self) -> parsers.ParseResult:
        return self._load("expenses.md", parsers.parse_expenses)

    def grocery(self) -> parsers.ParseResult:
        return self._load("grocery.md", parse_grocery)

    def products(self) -> parsers.ParseResult:
        return self._load("products.md", parse_products)

    def receipts(self) -> parsers.ParseResult:
        return self._load("receipts.md", parse_receipts)

    def health(self) -> tuple[HealthData, list[ParseWarning]]:
        return self._load("health.md", parse_health)

    def notes(self) -> parsers.ParseResult:
        return self._load("notes.md", parsers.parse_notes)

    def preferences(self) -> tuple[Preferences, list[ParseWarning]]:
        return self._load("preferences.md", parsers.parse_preferences)

    def profile(self) -> tuple[Profile, list[ParseWarning]]:
        return self._load("profile.md", parse_profile)

    def events(self) -> list[Event]:
        """Everything the calendar shows: calendar.md, the dated events from Circles and the
        copy of Google Calendar. Writes still go to their own file (calendar routes, Circles);
        Google's events are read only."""
        circles = self.circles()[0]
        names = {p.id: p.name for p in circles.people}
        dated = [as_calendar_event(e, names) for e in circles.events if e.date]
        google = self.external_events() if self.external_events else []
        return [*self.calendar().items, *dated, *google]

    def circles(self) -> tuple[CirclesData, list[ParseWarning]]:
        return self._load("circles.md", parse_circles)

    def food(self) -> tuple[FoodData, list[ParseWarning]]:
        return self._load("food.md", parse_food)

    def all_warnings(self) -> list[ParseWarning]:
        return [
            *self.calendar().warnings,
            *self.reminders().warnings,
            *self.expenses().warnings,
            *self.receipts().warnings,
            *self.products().warnings,
            *self.grocery().warnings,
            *self.notes().warnings,
            *self.preferences()[1],
            *self.profile()[1],
            *self.circles()[1],
            *self.food()[1],
            *self.health()[1],
        ]
