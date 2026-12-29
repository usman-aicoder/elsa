"""The health coach: each person's daily reminders in Telegram (breakfast, snack, lunch, dinner,
a walk, water) and the morning check-in that comes with the briefing.

The reminders are rules in code, not a model, and they skip what is already done: no lunch
reminder once lunch is logged, no water reminder while the person is on pace for their glasses,
no walk reminder once the activity or step goal is reached. Meal times are learned: after four
days of logging lunch at about 13:10, the lunch reminder moves to 13:10. With "I follow the food
plan" on, a meal reminder names the day's planned dish and one tap logs its calories.

Every hour (09–21, as set) one message brings water (only when behind for the day) and a short
break chosen in code (rest the eyes, deep breaths, a 5-minute walk, 300 steps, stand and move
the arms, …), with buttons to log it done and to snooze water, breaks and the walk for 2 h, 8 h
or a day. At night the report card counts the day against the goals and lists the day's entries,
each removable (after a confirm); what is missing is added by saying it.

The check-in shows yesterday against the goals and today's aim (counted in code); Qwen on the Pi
adds one or two encouraging sentences from those facts only. Code checks them: too long, or a
number that is not in the facts, and a sentence written by code is used instead.
"""

import asyncio
import math
import re
import statistics
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from pydantic import BaseModel

from app.ai.llm_adapter import LLMUnavailable
from app.services.health import SUMMED, HealthService, goal_text, show

MEALS = ("breakfast", "lunch", "dinner")
REMIND = ("breakfast", "snack", "lunch", "dinner", "walk", "report")
DEFAULT = {"breakfast": time(7, 30), "snack": time(15, 30), "lunch": time(12, 30),
           "dinner": time(18, 30), "walk": time(17, 30), "report": time(21, 30)}  # fmt: skip
DEFAULT_WATER = 1  # hours between water reminders
DEFAULT_BREAKS = 1  # hours between break suggestions (with the water, in one message)
WATER_FROM, WATER_TO = time(9), time(21)
SNOOZE_HOURS = (2, 8, 24)
# A break every hour or so, chosen in code: (key, what to do, the done button, what it logs)
TIPS = [
    ("eyes", "👀 Rest your eyes for 2 minutes: look at something far away, or close them.",
     "✓ Eyes rested", ("breaks", 1)),
    ("breath", "🌬 Take 5 slow, deep breaths: in through the nose for 4, out for 6.",
     "✓ Done", ("breaks", 1)),
    ("walk", "🚶 Take a 5-minute walk, even just around the home.", "✓ Walked 5 min",
     ("activity", 5)),
    ("arms", "🙆 Stand up, roll your shoulders and swing your arms for a minute.", "✓ Done",
     ("breaks", 1)),
    ("steps", "👣 Walk 300 steps: to the kitchen and back a few times, or the stairs.",
     "✓ Did 300 steps", ("steps", 300)),
    ("stretch", "🤸 Stretch: reach up high, then slowly toward your toes, 20 seconds each.",
     "✓ Done", ("breaks", 1)),
    ("neck", "🧘 Relax your neck: slowly turn your head left and right, 5 times each side.",
     "✓ Done", ("breaks", 1)),
    ("posture", "🪑 Check how you sit: feet flat, back straight, shoulders down and loose.",
     "✓ Done", ("breaks", 1)),
]  # fmt: skip
TIP = {t[0]: t for t in TIPS}
TIP_DONE = {"eyes": "eyes rested", "breath": "deep breaths", "arms": "stood up and moved",
            "stretch": "stretched", "neck": "neck relaxed",
            "posture": "posture checked"}  # fmt: skip
LATE_MIN = 45  # a reminder more than this late (the Pi was off) is not sent
LEARN_DAYS, LEARN_MIN = 21, 4  # learn a meal time from the last 21 days, with 4 days of logs
QWEN_SECONDS = 60
UNIT = {"calories": "kcal", "steps": "steps", "activity": "min of activity",
        "water": "glasses of water"}  # fmt: skip
NAME = {"calories": "calories", "steps": "steps", "activity": "activity", "water": "water"}


@dataclass
class Schedule:
    times: dict[str, time] = field(default_factory=dict)  # only the reminders that are on
    water: int | None = None  # hours between water reminders; None: off
    breaks: int | None = None  # hours between break suggestions; None: off

    @property
    def off(self) -> bool:
        return not self.times and self.water is None and self.breaks is None


def default_schedule() -> Schedule:
    return Schedule(dict(DEFAULT), DEFAULT_WATER, DEFAULT_BREAKS)


def render_schedule(s: Schedule) -> str:
    """ "breakfast 07:30, snack 15:30, lunch 12:30, dinner 18:30, walk 17:30, report 21:30,
    water every 1h, breaks every 1h" """
    if s.off:
        return "off"
    parts = [f"{k} {s.times[k]:%H:%M}" for k in REMIND if k in s.times]
    if s.water:
        parts.append(f"water every {s.water}h")
    if s.breaks:
        parts.append(f"breaks every {s.breaks}h")
    return ", ".join(parts)


def parse_schedule(text: str) -> Schedule | None:
    """What render_schedule wrote; None when nothing was set up."""
    text = text.strip().lower()
    if not text:
        return None
    s = Schedule()
    if text == "off":
        return s
    for kind in REMIND:
        if m := re.search(rf"\b{kind}\s+(\d{{1,2}}):(\d{{2}})", text):
            s.times[kind] = time(int(m.group(1)) % 24, int(m.group(2)) % 60)
    if m := re.search(r"\bwater\s+every\s+(\d)h", text):
        s.water = int(m.group(1))
    if m := re.search(r"\bbreaks\s+every\s+(\d)h", text):
        s.breaks = int(m.group(1))
    return s


def read_times(text: str, base: Schedule) -> Schedule | None:
    """A typed answer: "breakfast 8, lunch 13:15, no snack, walk 6 pm, water every 3 hours".
    What is not mentioned stays as in `base`; None when nothing could be read."""
    t = text.lower().replace(".", ":")
    s = Schedule(dict(base.times), base.water, base.breaks)
    found = False
    for kind in REMIND:
        if re.search(rf"\bno\s+{kind}s?\b", t):
            s.times.pop(kind, None)
            found = True
            continue
        m = re.search(rf"\b{kind}s?\s*(?:at\s+|@\s*)?(\d{{1,2}})(?::(\d{{2}}))?\s*(am|pm)?", t)
        if m:
            hour, minute = int(m.group(1)), int(m.group(2) or 0)
            if m.group(3) == "pm" and hour < 12:
                hour += 12
            if hour < 24 and minute < 60:
                s.times[kind] = time(hour, minute)
                found = True
    for name, words in (("water", "water"), ("breaks", r"(?:breaks?|exercises?|suggestions?)")):
        if re.search(rf"\bno\s+{words}\b", t):
            setattr(s, name, None)
            found = True
        elif m := re.search(rf"\b{words}\s+(?:every\s+)?(?:(\d)\s*(?:h|hours?)?|an?\s+hour|"
                            r"hour|hourly)\b", t):  # fmt: skip
            hours = int(m.group(1)) if m.group(1) else 1
            if 1 <= hours <= 6:
                setattr(s, name, hours)
                found = True
    return s if found else None


class Nudge(BaseModel):
    key: str  # unique in a day: "lunch:12:30", "water:11:00"
    text: str
    buttons: list = []  # (label, data) in one row, or rows of them


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def _entry(r) -> str:
    """ "13:10 lunch 600 kcal", "11:02 water 2", "15:00 eyes rested" """
    if r.kind == "breaks":
        return f"{r.at:%H:%M} {r.note or 'break'}"
    unit = {"calories": " kcal", "activity": " min", "steps": " steps", "weight": " kg",
            "sugar": " mmol/L", "water": " glass" if r.value == 1 else " glasses"}  # fmt: skip
    what = r.note.split(":")[0].strip() if r.kind == "calories" and ":" in r.note else r.kind
    return f"{r.at:%H:%M} {what} {show(r.value, r.kind)}{unit.get(r.kind, '')}"


def _numbers(text: str) -> set[str]:
    """The numbers in a text, "1 650" and "1,650" both as 1650, "7.5" as 7.5."""
    text = re.sub(r"(?<=\d)[ , ](?=\d{3}\b)", "", text)
    return set(re.findall(r"\d+(?:\.\d+)?", text))


class HealthCoach:
    def __init__(self, health: HealthService, llm, clock: Callable[[], datetime]):
        self.health, self.llm, self.clock = health, llm, clock

    # -- what each person asked for ----------------------------------------------------------

    def _facts(self, person: str) -> dict[str, str]:
        return self.health.store.health()[0].facts(person)

    def schedule(self, person: str) -> Schedule | None:
        return parse_schedule(self._facts(person).get("remind", ""))

    def follows_plan(self, person: str) -> bool:
        return self._facts(person).get("plan", "") == "yes"

    def _meal_logs(self, person: str, meal: str) -> list[datetime]:
        return [r.at for r in self.health.readings(person, "calories")
                if r.note.lower().startswith(meal)]  # fmt: skip

    def learned(self, person: str, meal: str, today: date) -> time | None:
        """The usual time this meal is logged, over the last weeks (None: not enough yet)."""
        start = today - timedelta(days=LEARN_DAYS)
        first: dict[date, int] = {}
        for at in sorted(self._meal_logs(person, meal)):
            if start <= at.date() < today:
                first.setdefault(at.date(), _minutes(at.time()))
        if len(first) < LEARN_MIN:
            return None
        m = int(round(statistics.median(first.values()) / 5) * 5)
        return time(m // 60 % 24, m % 60)

    def times(self, person: str, today: date | None = None) -> dict[str, time]:
        """The reminder times in use: the ones set, a meal moved to when it is usually logged."""
        today = today or self.clock().date()
        s = self.schedule(person)
        if s is None:
            return {}
        out = dict(s.times)
        for meal in ("breakfast", "lunch", "dinner", "snack"):
            if meal in out and (usual := self.learned(person, meal, today)):
                if abs(_minutes(usual) - _minutes(out[meal])) <= 180:
                    out[meal] = usual
        return out

    def summary(self, person: str) -> str:
        """ "lunch 13:10 (learned), dinner 18:30, water every 2h · follows the food plan" """
        s = self.schedule(person)
        if s is None:
            return ""
        if s.off:
            return "reminders off"
        used = self.times(person)
        parts = [f"{k} {used[k]:%H:%M}" + (" (learned)" if used[k] != s.times[k] else "")
                 for k in REMIND if k in used]  # fmt: skip
        if s.water:
            parts.append(f"water every {s.water}h")
        if s.breaks:
            parts.append(f"breaks every {s.breaks}h")
        plan = " · follows the food plan" if self.follows_plan(person) else ""
        until = self.snoozed(person, self.clock())
        paused = f" · paused until {until:%H:%M}" if until else ""
        return "reminders: " + ", ".join(parts) + plan + paused

    def snoozed(self, person: str, now: datetime) -> datetime | None:
        """Until when the water, break and walk reminders are paused (None: they are not)."""
        text = self._facts(person).get("snooze", "")
        try:
            until = datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=now.tzinfo)
        except ValueError:
            return None
        return until if until > now else None

    # -- the reminders -----------------------------------------------------------------------

    def _today_total(self, person: str, kind: str, day: date) -> Decimal:
        return self.health.total(person, kind, day, day)

    def _logged(self, person: str, meal: str, day: date) -> bool:
        return any(at.date() == day for at in self._meal_logs(person, meal))

    def _dish(self, meal: str, day: date):
        data, _ = self.health.store.food()
        plan = data.plan.get(day)
        return data.food(plan.get(meal)) if plan is not None else None

    def due(self, person: str, now: datetime) -> list[Nudge]:
        """What to send this minute (the caller remembers what it already sent today)."""
        s = self.schedule(person)
        if s is None or s.off:
            return []
        today, minute = now.date(), _minutes(now.time())
        paused = self.snoozed(person, now) is not None  # water, breaks and the walk wait
        out = []
        for kind, at in self.times(person, today).items():
            if not 0 <= minute - _minutes(at) <= LATE_MIN or (paused and kind == "walk"):
                continue
            if kind == "report":
                nudge = self.report(person, today)
            elif kind == "walk":
                nudge = self._walk(person, today)
            else:
                nudge = self._meal(person, kind, today)
            if nudge:
                out.append(nudge.model_copy(update={"key": f"{kind}:{at:%H:%M}"}))
        if paused:
            return out
        start = _minutes(WATER_FROM)
        for slot in range(start, _minutes(WATER_TO) + 1, 60):
            if not 0 <= minute - slot <= LATE_MIN:
                continue
            hours = (slot - start) // 60
            water = bool(s.water) and hours % s.water == 0
            tip = bool(s.breaks) and hours % s.breaks == 0
            if (water or tip) and (n := self._hourly(person, today, slot, water, tip)):
                key = f"{'water' if water else 'break'}:{slot // 60:02d}:00"
                out.append(n.model_copy(update={"key": key}))
        return out

    def tip(self, person: str, day: date, slot: int) -> tuple:
        """This hour's break: a different one each hour, and a different order each day."""
        seed = day.toordinal() * 3 + sum(map(ord, person))
        return TIPS[(seed + slot // 60) % len(TIPS)]

    def _hourly(self, person: str, day: date, slot: int, water: bool, tip: bool) -> Nudge | None:
        """Water (only when behind for the day) and a short break, in one message, with buttons
        to log them and to snooze."""
        w = self._water(person, day, slot) if water else None
        snooze = [("💤 2 h", "hn:snz:2"), ("💤 8 h", "hn:snz:8"), ("💤 1 day", "hn:snz:24")]
        if not tip:
            return Nudge(key="", text=w.text, buttons=[w.buttons, snooze]) if w else None
        key, what, done, _ = self.tip(person, day, slot)
        text = (w.text + "\n" if w else "") + what
        if key in ("walk", "steps") and (g := self.health.goal(person, "steps")):
            text += (f" {show(self._today_total(person, 'steps', day))} of {show(g.value)} steps "
                     "logged today.")  # fmt: skip
        rows = [w.buttons] if w else []
        rows += [[(done, f"hn:did:{key}")], snooze]
        return Nudge(key="", text=text, buttons=rows)

    # -- the report card at the end of the day ------------------------------------------------

    def report(self, person: str, day: date) -> Nudge:
        """The day against the goals, counted here, and the day's entries to remove if wrong."""
        lines, met, counted = [f"📋 Report card for {person}, {day:%a} {day.day} {day:%b}"], 0, 0
        shown = (("water", "💧", "Water"), ("calories", "🔥", "Calories"),
                 ("activity", "🚶", "Activity"), ("steps", "👣", "Steps"))  # fmt: skip
        for kind, icon, name in shown:
            g, total = self.health.goal(person, kind), self._today_total(person, kind, day)
            if not g and not total:
                continue
            unit = UNIT[kind].split(" of ")[0]
            if not g:
                lines.append(f"{icon} {name}: {show(total, kind)} {unit}")
                continue
            ok = 0 < total <= g.value if kind == "calories" else total >= g.value
            counted += 1
            met += ok
            mark = "✅" if ok else "⬜"
            lines.append(f"{mark} {name}: {show(total, kind)} of {show(g.value, kind)} {unit}")
        meals = [f"{m} {'✓' if self._logged(person, m, day) else '✗'}" for m in MEALS]
        lines.append("🍽 Meals logged: " + ", ".join(meals))
        breaks = self._today_total(person, "breaks", day)
        lines.append(f"🧘 Breaks taken: {show(breaks)}")
        if counted:
            lines.append(f"\nGoals reached: {met} of {counted}. " + (
                "A great day, well done! 🌟" if met == counted else
                "Good effort. Tomorrow is a new chance 💪" if met else
                "Tomorrow is a new day: one glass and one short walk at a time 💪"))  # fmt: skip
        lines.append("\nAnything to add or remove? Tell me what's missing, like “dinner: chicken "
                     "curry and rice” or “drank 2 glasses of water”, or tap an entry below to "
                     "remove it.")  # fmt: skip
        entries = sorted((r for r in self.health.readings(person) if r.at.date() == day),
                         key=lambda r: r.at, reverse=True)[:8]  # fmt: skip
        labels = [(f"🗑 {_entry(r)}"[:32], f"hn:del:{r.id}") for r in entries]
        rows = [labels[i : i + 2] for i in range(0, len(labels), 2)]
        return Nudge(key="", text="\n".join(lines), buttons=rows)

    def _meal(self, person: str, meal: str, day: date) -> Nudge | None:
        if self._logged(person, meal, day):
            return None  # already eaten and logged
        eaten = self._today_total(person, "calories", day)
        goal = self.health.goal(person, "calories")
        left = goal.value - eaten if goal else None
        if meal == "snack":
            if left is not None and left <= 0:
                return None  # at today's calories already
            text = "🍎 Snack time: something small, like fruit or yoghurt."
            if left is not None:
                text += f" You have about {show(left, 'calories')} kcal left today."
            return Nudge(key="", text=text)
        text = f"🍽 {meal.capitalize()} time."
        buttons = []
        dish = self._dish(meal, day) if self.follows_plan(person) else None
        if dish:
            kcal = f" (about {dish.calories} kcal)" if dish.calories else ""
            text += f" Today's plan: {dish.name}{kcal}."
            if dish.calories:
                buttons = [(f"✓ Ate the {dish.name}"[:40], f"hn:ate:{meal}"),
                           ("Something else", f"hn:else:{meal}")]  # fmt: skip
        if left is not None:
            text += (f" {show(left, 'calories')} kcal left for today." if left > 0
                     else " You're at today's calories already.")  # fmt: skip
        if not buttons:
            text += f" Send a photo of it, or tell me “I had 600 kcal for {meal}”."
        return Nudge(key="", text=text, buttons=buttons)

    def _walk(self, person: str, day: date) -> Nudge | None:
        done = self._today_total(person, "activity", day)
        goal = self.health.goal(person, "activity")
        steps_goal = self.health.goal(person, "steps")
        if goal and done >= goal.value:
            return None
        if steps_goal and self._today_total(person, "steps", day) >= steps_goal.value:
            return None
        text = "🚶 Time for a walk or some exercise."
        if goal:
            text += f" {show(goal.value - done)} more minutes reaches today's {show(goal.value)}."
        return Nudge(key="", text=text, buttons=[("✓ Walked 15 min", "hn:walk:15"),
                                                 ("✓ 30 min", "hn:walk:30")])  # fmt: skip

    def _water(self, person: str, day: date, slot: int) -> Nudge | None:
        had = self._today_total(person, "water", day)
        goal = self.health.goal(person, "water")
        text = "💧 Time for a glass of water."
        if goal:
            span = _minutes(WATER_TO) - _minutes(WATER_FROM)
            pace = math.ceil(float(goal.value) * (slot - _minutes(WATER_FROM)) / span)
            if had >= max(1, pace) or had >= goal.value:
                return None  # on pace: no reminder
            text += f" {show(had)} of {show(goal.value)} glasses so far today."
        return Nudge(key="", text=text, buttons=[("+1 glass", "hn:w:1"), ("+2 glasses", "hn:w:2")])

    # -- the buttons -------------------------------------------------------------------------

    def act(self, person: str, action: str, arg: str):
        """A reminder's button. Returns what to say (text, or text and buttons)."""
        now = self.clock()
        today = now.date()
        h = self.health
        if action == "did" and arg in TIP:
            kind, value = TIP[arg][3]
            if kind == "activity":
                return self.act(person, "walk", str(value))
            if kind == "steps":
                h.add(person, "steps", Decimal(value), "break")
                g = h.goal(person, "steps")
                of = f" of {show(g.value)}" if g else ""
                return f"👣 {show(self._today_total(person, 'steps', today))}{of} steps today."
            h.add(person, "breaks", Decimal(value), TIP_DONE.get(arg, arg))
            n = self._today_total(person, "breaks", today)
            return f"✓ Logged: {TIP_DONE.get(arg, arg)}. {show(n)} break{'s' * (n != 1)} today."
        if action == "snz":
            if arg == "0":
                h.set_fact(person, "snooze", None)
                return "▶ Water and break reminders are back on."
            hours = int(arg) if arg.isdigit() and int(arg) in SNOOZE_HOURS else 2
            until = now + timedelta(hours=hours)
            h.set_fact(person, "snooze", f"{until:%Y-%m-%d %H:%M}")
            when = f"{until:%H:%M}" if until.date() == today else f"{until:%a} {until:%H:%M}"
            return (f"💤 Water, break and walk reminders are paused until {when}. Meal "
                    "reminders and the report card still come.",
                    [("▶ Resume now", "hn:snz:0")])  # fmt: skip
        if action == "del":
            r = next((r for r in h.readings(person) if r.id == arg), None)
            if r is None:
                return "That entry is not there any more."
            note = f" ({r.note})" if r.note else ""
            return (f"Remove {_entry(r)}{note}?",
                    [("✓ Remove", f"hn:rm:{r.id}"), ("Keep it", "hn:keep:")])  # fmt: skip
        if action == "rm":
            if not any(r.id == arg for r in h.readings(person)):  # only this person's own
                return "That entry is not there any more."
            h.delete(arg)
            return (
                "🗑 Removed. Today: "
                + " · ".join(p.text for p in h.of(person, today).today if p.total or p.goal)
                + "."
            )
        if action == "keep":
            return "Kept as it is."
        if action == "w":
            h.add(person, "water", Decimal(arg), "reminder")
            had = self._today_total(person, "water", today)
            goal = h.goal(person, "water")
            of = f" of {show(goal.value)}" if goal else ""
            done = " Goal reached ✓" if goal and had >= goal.value else ""
            return f"💧 {show(had)}{of} glasses today.{done}"
        if action == "walk":
            h.add(person, "activity", Decimal(arg), "walk")
            done = self._today_total(person, "activity", today)
            goal = h.goal(person, "activity")
            of = f" of {show(goal.value)}" if goal else ""
            return f"🚶 {show(done)}{of} min of activity today. Well done!"
        if action == "ate":
            dish = self._dish(arg, today)
            if dish is None or not dish.calories:
                return "Today's plan has nothing for that meal any more. Tell me what you ate."
            h.add(person, "calories", Decimal(dish.calories), f"{arg}: {dish.name} (plan)")
            return f"✓ Logged {dish.calories} kcal ({arg}: {dish.name}). Today: " + h.of(
                person, today).today[0].text + "."  # fmt: skip
        if action == "else":
            return (f"Send a photo of what you ate with the caption “{arg}”, or tell me “I had "
                    f"600 kcal for {arg}”.")  # fmt: skip
        if action == "feel":
            return {
                "good": "That's great to hear. Keep the same rhythm today 💪",
                "ok": "Thanks for telling me. One small step today is enough: a glass of water, "
                      "a short walk, a planned meal.",
                "hard": "That's OK, every day doesn't have to be perfect. Small steps still count. "
                        "If a goal feels too much, say “health setup” and change it.",
            }.get(arg, "Thanks!")  # fmt: skip
        return "That button has expired."

    # -- the morning check-in ----------------------------------------------------------------

    def facts(self, person: str, today: date) -> tuple[list[str], list[str], int, int]:
        """(yesterday's lines, today's aim, goals met yesterday, goals with something to
        count yesterday): all counted here."""
        y = today - timedelta(days=1)
        lines, aims, met, counted = [], [], 0, 0
        for kind in SUMMED:
            g = self.health.goal(person, kind)
            total = self.health.total(person, kind, y, y)
            if g:
                aims.append(goal_text(g).replace(" a day", ""))
                ok = total <= g.value if kind == "calories" else total >= g.value
                if total:
                    counted += 1
                    met += ok
                    lines.append(f"{NAME[kind]} {show(total, kind)} of {show(g.value, kind)} "
                                 f"{UNIT[kind].split(' of ')[0]}")  # fmt: skip
            elif total:
                lines.append(f"{NAME[kind]} {show(total, kind)} {UNIT[kind].split(' of ')[0]}")
        w = self.health.latest_weight(person)
        wg = self.health.goal(person, "weight")
        if w is not None:
            text = f"weight {show(w)} kg"
            if wg:
                gap = w - wg.value
                text += (f", {show(abs(gap))} kg to go to {show(wg.value)} kg" if gap > 0
                         else f", at or below the goal of {show(wg.value)} kg")  # fmt: skip
            lines.append(text)
        return lines, aims, met, counted

    def _code_words(self, met: int, counted: int, behind: str) -> str:
        if counted and met == counted:
            return "Yesterday you reached every goal you logged. Well done, keep the same rhythm!"
        if counted:
            return f"Good effort yesterday. A little more {behind} today and you're there."
        return "A new day: log what you eat and drink, and every small step counts."

    async def _qwen(self, person: str, facts: list[str]) -> str | None:
        system = (
            "You write one or two short, warm sentences that encourage a person toward their "
            "health goals. Use only the facts given. Do not mention any number, food, person, "
            "pet, place, chore or event that is not in the facts. No greeting, no list, no "
            "medical advice."
        )
        user = f"Name: {person.split()[0]}\nFacts:\n" + "\n".join(f"- {f}" for f in facts)
        try:
            text = await asyncio.wait_for(
                self.llm.complete([{"role": "system", "content": system},
                                   {"role": "user", "content": user}], max_tokens=90),
                QWEN_SECONDS,
            )  # fmt: skip
        except (LLMUnavailable, TimeoutError):
            return None
        text = " ".join(str(text or "").split()).strip("\"' ")
        if not 10 <= len(text) <= 300 or "\n" in text or "http" in text.lower():
            return None
        if not _numbers(text) <= _numbers(" ".join(facts)):
            return None  # a number that is not in the facts: invented
        return text

    async def checkin(self, person: str, today: date | None = None):
        """(text, buttons) for the morning, or None when there is nothing to talk about yet."""
        today = today or self.clock().date()
        lines, aims, met, counted = self.facts(person, today)
        has_goals = bool(aims) or self.health.goal(person, "weight") is not None
        if not lines and not has_goals:
            return None
        behind = next((NAME[k] for k in ("water", "activity", "steps")
                       if self.health.goal(person, k)), "movement")  # fmt: skip
        words = await self._qwen(person, lines + [f"today's aim: {a}" for a in aims]) if lines \
            else None  # fmt: skip
        words = words or self._code_words(met, counted, behind)
        text = f"🌱 Good morning, {person}! How is it going with your goals?"
        if lines:
            text += "\nYesterday: " + " · ".join(lines) + "."
        text += f"\n\n{words}"
        if aims:
            text += "\n\nToday: " + ", ".join(aims) + "."
        buttons = [("😀 Going well", "hn:feel:good"), ("😐 So-so", "hn:feel:ok"),
                   ("😕 Hard", "hn:feel:hard")]  # fmt: skip
        return text, buttons
