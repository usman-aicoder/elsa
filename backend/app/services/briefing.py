"""The morning briefing (PROJECT.md §11 Phase 5): built by a scheduled job at 05:30 and cached,
so the dashboard never waits for Qwen (§3 principle 6). Every part has a fallback written by
code, so the briefing exists even when Ollama or the internet is down."""

import asyncio
import json
import logging
import os
import re
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Literal, NamedTuple

from pydantic import BaseModel

from app.ai.llm_adapter import LLM, LLMUnavailable
from app.integrations.news import NewsItem, NewsService
from app.integrations.weather import Weather, WeatherService
from app.services import dashboard as svc
from app.services.actions import Conflict
from app.services.food import SlotIn
from app.storage.store import DataStore

log = logging.getLogger(__name__)

KEEP_DAYS = 7
HISTORY_KEEP = 30


class Dinner(BaseModel):
    idea: str
    line: str


class BriefingPart(BaseModel):
    name: Literal["weather", "plans", "reminders"]
    text: str
    by: Literal["qwen", "code"]


class Briefing(BaseModel):
    date: date
    generated_at: datetime
    summary: str  # the parts, compiled into one text
    summary_by: Literal["qwen", "code"]
    weather: Weather | None
    news: list[NewsItem]
    dinner: Dinner | None
    week: str  # the agenda as one line (the name is kept for the API)
    # Today's events and open reminders, one line each, written by code (old briefings: [])
    agenda: list[str] = []
    # Weather, then plans, then reminders and dinner: one Qwen answer each (old briefings: [])
    parts: list[BriefingPart] = []
    # One line per family member about yesterday's health against their goals (code, not Qwen).
    # The web shows all; a Telegram chat gets only its own person's line.
    health: list[str] = []
    errors: list[str] = []


# --- dinner ---------------------------------------------------------------------------------


class DinnerPicker:
    """Rotates through the ideas in preferences.md and avoids the most recent ones."""

    def __init__(self, history_file: Path):
        self.history_file = history_file

    def history(self) -> list[dict]:
        try:
            return json.loads(self.history_file.read_text("utf-8"))
        except (OSError, ValueError):
            return []

    def pick(self, ideas: list[str], day: date, avoid: str | None = None) -> Dinner | None:
        if not ideas:
            return None
        recent = [h["idea"] for h in self.history()]
        window = min(len(ideas) - 1, 7)
        blocked = set(recent[-window:]) if window else set()
        if avoid and len(ideas) > 1:
            blocked.add(avoid)
        fresh = [i for i in ideas if i not in blocked] or [i for i in ideas if i != avoid]
        # least recently used first; never-used ideas first of all, in preferences order
        last_used = {idea: n for n, idea in enumerate(recent)}
        idea = min(fresh or ideas, key=lambda i: last_used.get(i, -1))
        self._record(day, idea)
        return Dinner(idea=idea, line=f"Tonight: {idea}.")

    def _record(self, day: date, idea: str) -> None:
        history = (self.history() + [{"date": day.isoformat(), "idea": idea}])[-HISTORY_KEEP:]
        _write_json(self.history_file, history)


# --- text written by code -------------------------------------------------------------------


def _clock(e) -> str:
    return "all day" if e.all_day or e.start is None else e.start.strftime("%H:%M")


class Item(NamedTuple):
    """One thing on today's list. `title` and `at` are what Qwen must not leave out."""

    key: tuple
    line: str
    title: str
    at: time | None


def _events(store: DataStore, today: date) -> list[Item]:
    items = []
    for e in svc.events_between(store.events(), today, today):
        timed = e.start is not None and not e.all_day
        line = f"{_clock(e)} {e.title}" if timed else f"All day: {e.title}"
        line += f", with {', '.join(e.people)}" if e.people else ""
        line += f", at {e.place}" if e.place else ""  # never the notes
        items.append(Item((timed, e.start or time.min), line, e.title, e.start if timed else None))
    return sorted(items, key=lambda i: i.key)


def _reminders(store: DataStore, today: date, week_start: str) -> list[Item]:
    items = []
    for r in svc.reminders_for(today, store.reminders().items, week_start):
        if r.done:
            continue
        at = r.time
        if r.overdue and r.due_date:
            d, at = r.due_date, None  # its time was on another day
            line = f"Reminder, still open from {d:%a} {d.day} {d:%b}: {r.text}"
        else:
            line = f"{r.time:%H:%M} Reminder: {r.text}" if r.time else f"Reminder: {r.text}"
        items.append(Item((r.time is not None, r.time or time.min), line, r.text, at))
    return sorted(items, key=lambda i: i.key)


def day_agenda(store: DataStore, today: date, week_start: str) -> list[str]:
    """Today's events and open reminders, one line each, in time order (all-day first).
    Today only: given later days, qwen2.5:0.5b moved them to today."""
    items = _events(store, today) + _reminders(store, today, week_start)
    return [i.line for i in sorted(items, key=lambda i: i.key)]


def _words(text: str) -> str:
    return " " + " ".join(re.findall(r"\w+", text.lower())) + " "


def mentions(text: str, item: Item) -> bool:
    """Did Qwen keep this item: its title, and its time as 09:15 or 9:15?"""
    said = _words(text)
    if _words(item.title) not in said:
        return False
    return item.at is None or any(
        f" {h} {item.at.minute:02d} " in said for h in (f"{item.at.hour:02d}", str(item.at.hour))
    )


def day_overview(agenda: list[str]) -> str:
    return ("Today: " + "; ".join(agenda) + ".") if agenda else "Nothing planned today."


def weather_line(weather: Weather | None) -> str:
    if weather is None:
        return "No weather yet."
    today = weather.daily[0] if weather.daily else None
    line = (
        f"{round(weather.current.temperature_c)}° and "
        f"{weather.current.description.lower()} in {weather.location}"
    )
    if today:
        line += f", high {round(today.max_c)}°, low {round(today.min_c)}°"
        if today.precipitation_probability:
            line += f", {today.precipitation_probability}% chance of rain"
    return line + "."


PARTS_OF_DAY = (("Morning", 6, 12), ("Afternoon", 12, 18), ("Evening", 18, 24))
WET = ("rain", "drizzle", "shower", "snow", "thunder")
RAIN_WORTH_SAYING = 30  # %


class Forecast(NamedTuple):
    text: str  # written by code: the fallback, and the facts Qwen gets
    high: int
    low: int
    wet: bool  # rain or snow worth mentioning today


def day_forecast(weather: Weather | None, now: datetime) -> Forecast | None:
    """Today's forecast: the day, then morning, afternoon and evening (what is left of them)."""
    days = weather.daily if weather else []
    today = next((d for d in days if d.date == now.date()), None)
    if today is None:  # no weather, or an old cache without today in it
        return None
    high, low = round(today.max_c), round(today.min_c)
    rain = today.precipitation_probability or 0
    text = f"Today in {weather.location}: {today.description.lower()}, {low}° to {high}°"
    text += f", {rain}% chance of rain." if rain >= RAIN_WORTH_SAYING else "."
    pieces = []
    for name, start, end in PARTS_OF_DAY:
        hours = [
            h for h in weather.hourly
            if h.time.date() == today.date and start <= h.time.hour < end
            and h.time.hour >= now.hour
        ]  # fmt: skip
        if not hours:
            continue
        temp = round(sum(h.temperature_c for h in hours) / len(hours))
        worst = max(hours, key=lambda h: h.weather_code)  # higher WMO codes are worse
        piece = f"{name} {temp}°, {worst.description.lower()}"
        chance = max((h.precipitation_probability or 0) for h in hours)
        piece += f" ({chance}% rain)" if chance >= RAIN_WORTH_SAYING else ""
        pieces.append(piece)
        rain = max(rain, chance)
    if pieces:
        text += " " + "; ".join(pieces) + "."
    text += f" Right now {round(weather.current.temperature_c)}°."
    if weather.current.wind_kmh >= 30:
        text += f" Windy, {round(weather.current.wind_kmh)} km/h."
    return Forecast(text, high, low, rain >= RAIN_WORTH_SAYING or
                    any(w in text.lower() for w in WET))  # fmt: skip


def tells_forecast(text: str, forecast: Forecast) -> bool:
    """Qwen's weather sentence must give the high and the low, and rain when it is likely."""
    said = _words(text)
    temps = all(f" {abs(t)} " in said for t in (forecast.high, forecast.low))
    return temps and (not forecast.wet or any(w in said for w in WET))


# --- the service ----------------------------------------------------------------------------


class BriefingService:
    def __init__(
        self,
        store: DataStore,
        weather: WeatherService,
        news: NewsService,
        llm: LLM,
        cache_dir: Path,
        week_start: str,
        clock: Callable[[], datetime],
        food=None,  # app.services.food.FoodService: tonight's dinner from the week plan
        health=None,  # app.services.health.HealthService: a line per person
    ):
        self.store, self.weather, self.news, self.llm = store, weather, news, llm
        self.food = food
        self.health = health
        self.cache_dir, self.week_start, self.clock = cache_dir, week_start, clock
        self.dinner = DinnerPicker(cache_dir / "dinner-history.json")
        self._lock = asyncio.Lock()

    def path(self, day: date) -> Path:
        return self.cache_dir / f"briefing-{day.isoformat()}.json"

    def today(self) -> Briefing | None:
        try:
            return Briefing.model_validate_json(self.path(self.clock().date()).read_text("utf-8"))
        except (OSError, ValueError):
            return None

    async def ensure_today(self) -> None:
        """At startup: build today's briefing if the 05:30 run was missed."""
        if self.today() is None:
            await self.build()

    async def build(self) -> Briefing:
        async with self._lock:
            now = self.clock()
            today = now.date()
            prefs = self.store.preferences()[0]
            errors: list[str] = []

            news = self.news.cached(now)
            if news is None or news.stale:
                await self.news.refresh(prefs.news_feeds, now)
                news = self.news.cached(now)
            if news is None:
                errors.append(f"News unavailable: {self.news.last_error or 'not fetched yet'}")
            weather = self.weather.cached(now)
            if weather is None:
                errors.append("Weather unavailable: not fetched yet.")

            events = _events(self.store, today)
            reminders = _reminders(self.store, today, self.week_start)
            agenda = day_agenda(self.store, today, self.week_start)
            if self.food:
                self.food.overview(today)  # plans a new week the first time, if there are foods
            dinner = self._planned(today) or self.dinner.pick(prefs.dinner_ideas, today)
            parts = await self._write_parts(weather, events, reminders, dinner, errors)
            summary_by = "qwen" if any(p.by == "qwen" for p in parts) else "code"

            briefing = Briefing(
                date=today,
                generated_at=now,
                summary=" ".join(p.text for p in parts),
                summary_by=summary_by,
                parts=parts,
                weather=weather,
                news=news.items[:5] if news else [],
                dinner=dinner,
                week=day_overview(agenda),
                agenda=agenda,
                health=self._health_lines(today),
                errors=errors,
            )
            _write_json(self.path(today), json.loads(briefing.model_dump_json()))
            self._cleanup(today)
            log.info("Briefing built for %s (summary by %s)", today, summary_by)
            return briefing

    async def _write_parts(
        self,
        weather: Weather | None,
        events: list[Item],
        reminders: list[Item],
        dinner: Dinner | None,
        errors: list[str],
    ) -> list[BriefingPart]:
        """Asks Qwen one small thing at a time, one after the other. It runs once a day, so
        slow is fine. A part that leaves out an appointment, a reminder or the dinner is
        written by code instead; once Qwen is down, the rest is written by code too."""
        forecast = day_forecast(weather, self.clock())
        weather_text = forecast.text if forecast else weather_line(weather)
        must_rest = reminders + ([Item((), "", dinner.idea, None)] if dinner else [])

        def left_out(must: list[Item]) -> Callable[[str], list[str]]:
            return lambda written: [i.title for i in must if not mentions(written, i)]

        def forecast_left_out(written: str) -> list[str]:
            ok = forecast is None or tells_forecast(written, forecast)
            return [] if ok else ["the forecast (the high, the low or the rain)"]

        # (part, prompt, anything to tell?, what Qwen left out, written by code)
        asks = [
            ("weather", _weather_prompt(weather_text), True, forecast_left_out,
             f"Good morning! {weather_text}"),
            ("plans", _plans_prompt(events), bool(events), left_out(events), plans_line(events)),
            # with no reminder there is nothing for Qwen to say; given "none" it invents a chore
            ("reminders", _rest_prompt(reminders, dinner), bool(reminders), left_out(must_rest),
             rest_line(reminders, dinner)),
        ]  # fmt: skip
        parts: list[BriefingPart] = []
        qwen_up = True
        for name, prompt, worth_asking, check, fallback in asks:
            text, by = fallback, "code"
            if qwen_up and worth_asking:
                try:
                    written = (await self.llm.complete(prompt, max_tokens=120)).strip()
                    missing = check(written)
                    if written and not missing:
                        text, by = written, "qwen"
                    elif written:
                        errors.append(f"The {name} part was written by code: Qwen left out "
                                      + ", ".join(missing))  # fmt: skip
                except LLMUnavailable as exc:
                    errors.append(f"Summary written without Qwen: {exc}")
                    qwen_up = False
            parts.append(BriefingPart(name=name, text=text, by=by))
        return parts

    def _health_lines(self, today: date) -> list[str]:
        if self.health is None:
            return []
        lines = (self.health.line(p, today) for p in self.health.people())
        return [line for line in lines if line]

    def _planned(self, day: date) -> Dinner | None:
        food = self.food.meals_on(day).get("dinner") if self.food else None
        return Dinner(idea=food.name, line=f"Tonight: {food.name}.") if food else None

    def _swap_planned(self, day: date) -> Dinner | None:
        if self._planned(day) is None:
            return None
        try:
            self.food.set_slot(day, "dinner", SlotIn(swap=True))
        except Conflict:  # no other dinner food
            return None
        return self._planned(day)

    def sync_dinner(self) -> None:
        """The food plan changed for today: today's briefing shows the planned dinner."""
        current, dinner = self.today(), self._planned(self.clock().date())
        if current and dinner:
            current.dinner = dinner
            _write_json(self.path(self.clock().date()), json.loads(current.model_dump_json()))

    def suggest_dinner(self) -> Dinner | None:
        """Another idea; it replaces the dinner in today's briefing (and in the week plan,
        when tonight's dinner comes from there)."""
        today = self.clock().date()
        current = self.today()
        avoid = current.dinner.idea if current and current.dinner else None
        dinner = self._swap_planned(today) or self.dinner.pick(
            self.store.preferences()[0].dinner_ideas, today, avoid=avoid
        )
        if current and dinner:
            current.dinner = dinner
            _write_json(self.path(today), json.loads(current.model_dump_json()))
        return dinner

    def _cleanup(self, today: date) -> None:
        for p in self.cache_dir.glob("briefing-*.json"):
            try:
                day = date.fromisoformat(p.stem.removeprefix("briefing-"))
            except ValueError:
                continue
            if day < today - timedelta(days=KEEP_DAYS):
                p.unlink(missing_ok=True)


def plans_line(events: list[Item]) -> str:
    if not events:
        return "Nothing is planned today."
    return "Today: " + "; ".join(i.line for i in events) + "."


def rest_line(reminders: list[Item], dinner: Dinner | None) -> str:
    text = ("Remember: " + "; ".join(i.line for i in reminders) + ".") if reminders else ""
    if dinner:
        text = f"{text} {dinner.line}".strip()
    return text or "No reminders today."


_ELSA = "You are Elsa, a friendly home assistant. "


def _ask(system: str, user: str) -> list[dict]:
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _weather_prompt(weather: str) -> list[dict]:
    return _ask(
        _ELSA + "Say good morning, then tell me today's weather forecast in two short "
        "sentences: the lowest and highest temperature, how the morning, afternoon and "
        "evening will be, and rain or snow if it is likely. Use only this forecast. Do not "
        f"mention plans, appointments, reminders or food. Do not invent anything.\n\n"
        f"Weather forecast for today: {weather}",
        "Good morning! What will the weather be like today?",
    )


def _plans_prompt(events: list[Item]) -> list[dict]:
    listed = "\n".join(f"- {i.line}" for i in events)
    return _ask(
        _ELSA + "Tell me about my appointments today in one or two short sentences. "
        "Mention every appointment below, with its time as written (like 09:15). Use only "
        f"these facts. Do not mention other days. Do not invent anything.\n\n"
        f"Appointments today ({len(events)}):\n{listed}",
        "What appointments do I have today?",
    )


def _rest_prompt(reminders: list[Item], dinner: Dinner | None) -> list[dict]:
    listed = "\n".join(f"- {i.line}" for i in reminders) or "- none"
    food = dinner.idea if dinner else "not planned"
    return _ask(
        _ELSA + "In one or two short sentences, remind me of every reminder below, with "
        "its time as written (like 09:15), then tell me what is for dinner tonight. Use only "
        f"these facts. Do not invent anything.\n\nReminders today ({len(reminders)}):\n"
        f"{listed}\n\nDinner tonight: {food}",
        "What do I need to remember today, and what is for dinner?",
    )


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
