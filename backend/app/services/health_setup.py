"""The health setup: a short chat in Telegram where Elsa asks a family member, one question at
a time, for their health details and goals, and saves them only after a last Save button.

Run again, it shows what is saved now ("Keep 175 cm"), so it is also how things are changed
later; "health setup weight goal" asks just that one question. Every answer is read and checked
here, in code (no model), and only the chat's own person is ever asked about. Nothing is
written until Save: then the About facts, a new weight reading and the goals go to health.md.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from app.services.health import (
    LEVEL_TEXT,
    HealthService,
    by_date,
    goal_text,
    show,
    suggest_calories,
)
from app.services.health_coach import (
    default_schedule,
    parse_schedule,
    read_times,
    render_schedule,
)
from app.storage.health import Goal

IDLE_MINUTES = 30
NONE = "none"  # an answer that removes the value ("No goal", "Nothing")
KEEP = "keep"
STEPS = ("height", "born", "sex", "weight", "weight_goal", "level", "calories", "sugar", "steps",
         "activity", "water", "note", "reminders", "plan")  # fmt: skip
TOPICS = {
    "height": "height", "tall": "height", "born": "born", "age": "born", "birth": "born",
    "sex": "sex", "gender": "sex", "weight goal": "weight_goal", "goal weight": "weight_goal",
    "target weight": "weight_goal", "weight": "weight", "active": "level", "level": "level",
    "calorie": "calories", "calories": "calories", "kcal": "calories", "sugar": "sugar",
    "glucose": "sugar", "step": "steps", "steps": "steps", "exercise": "activity",
    "activity": "activity", "workout": "activity", "note": "note", "notes": "note",
    "water": "water", "glasses": "water", "reminders": "reminders", "reminder": "reminders",
    "remind": "reminders", "times": "reminders", "breaks": "reminders", "report": "reminders",
    "report card": "reminders", "snooze": "reminders", "food plan": "plan", "plan": "plan",
}  # fmt: skip
LEVEL_BUTTONS = [("Mostly sitting", "sitting"), ("Lightly active", "light"),
                 ("Active", "active"), ("Very active", "very")]  # fmt: skip
_STOP = re.compile(r"^(?:stop|cancel|quit|exit|end|enough|later)$", re.I)
_KEEP = re.compile(r"^(?:keep|skip|same|next|pass|keep it|no change|unchanged)$", re.I)
_NONE = re.compile(r"^(?:no|none|nothing|no goal|not needed|n/?a|remove|delete|clear)$", re.I)

Buttons = list[list[tuple[str, str]]]  # rows of (label, value)


@dataclass
class Reply:
    text: str
    buttons: Buttons = field(default_factory=list)
    step: str = ""  # the question being asked ("" when it is the summary, or the end)
    done: bool = False  # the setup is over (saved, stopped or nothing to do)


@dataclass
class Session:
    person: str
    steps: list[str]
    at: int = 0
    answers: dict = field(default_factory=dict)
    seen: datetime | None = None

    @property
    def step(self) -> str:
        return self.steps[self.at] if self.at < len(self.steps) else ""


def _num(text: str) -> Decimal | None:
    m = re.search(r"\d+(?:[.,]\d+)?", text.replace(" ", ""))
    if not m:
        return None
    try:
        return Decimal(m.group(0).replace(",", "."))
    except InvalidOperation:
        return None


class HealthSetup:
    def __init__(self, health: HealthService, clock: Callable[[], datetime]):
        self.health, self.clock = health, clock
        self._sessions: dict[str, Session] = {}

    # -- the conversation --------------------------------------------------------------------

    def active(self, key: str) -> bool:
        s = self._sessions.get(key)
        if s and s.seen and self.clock() - s.seen > timedelta(minutes=IDLE_MINUTES):
            del self._sessions[key]
            return False
        return s is not None

    def stop(self, key: str) -> Reply:
        self._sessions.pop(key, None)
        return Reply("Stopped. Nothing was saved. Say “health setup” to start again.", done=True)

    def start(self, key: str, person: str, topic: str = "") -> Reply:
        """`topic`: "weight goal", "height" … asks just that; empty: all the questions."""
        person = self.health.person(person)
        steps = list(STEPS)
        topic = " ".join(topic.lower().split())
        if topic:
            found = next((s for w, s in TOPICS.items() if re.search(rf"\b{w}\b", topic)), None)
            if found is None:
                return Reply(f"I can ask about: {', '.join(sorted(set(TOPICS.values())))}. Or "
                             "say “health setup” for all of it.", done=True)  # fmt: skip
            steps = [found]
        else:
            age = self.health.age(person)
            if self.health.born(person) is not None:
                steps.remove("born")  # the profile has the birthday
            if age is not None and age < 18:
                steps.remove("sex")  # only used for an adult's calorie suggestion
        s = Session(person=person, steps=steps, seen=self.clock())
        self._sessions[key] = s
        intro = "" if topic else (
            f"Let's set up {person}'s health. {len(steps)} short questions; tap a button or type "
            "the answer. “Stop” ends it, and nothing is saved until the last step.\n\n"
        )  # fmt: skip
        reply = self._question(s)
        reply.text = intro + reply.text
        return reply

    def answer(self, key: str, text: str, step: str | None = None) -> Reply:
        """A typed answer, or a button (`step` is the question it was under)."""
        s = self._sessions.get(key)
        if s is None:
            return Reply("That setup has ended. Say “health setup” to start again.", done=True)
        s.seen = self.clock()
        text = " ".join(text.split())
        if step is not None and step != s.step:
            return self._question(s)  # an old button: ask the current question again
        if _STOP.match(text):
            return self.stop(key)
        if not s.step:  # the summary is waiting for Save
            if re.match(r"^(?:save|yes|ok|okay|✓.*)$", text, re.I):
                return self.save(key)
            return self._summary(s)
        if s.step == "plan" and not _KEEP.match(text):
            yes = re.match(r"^(?:yes|y|ja|sure|ok|i do|follow)", text, re.I)
            no = re.match(r"^(?:no|n|nej|not|i don)", text, re.I)
            if not (yes or no):
                return Reply("Yes or no?\n\n" + self._question(s).text,
                             self._question(s).buttons, s.step)  # fmt: skip
            return self._next(s, "yes" if yes else "no")
        if s.step == "reminders" and not _KEEP.match(text) and text != KEEP:
            if re.match(r"^(?:yes|y|ok|okay|sure|default|these)", text, re.I):
                return self._next(s, render_schedule(self._schedule(s)))
            if text == NONE or _NONE.match(text):
                return self._next(s, "off")
            if text == "change" or re.match(r"^change", text, re.I):
                s.steps.insert(s.at + 1, "times")
                s.at += 1
                return self._question(s)
            s.steps[s.at] = "times"  # typed the times straight away
        if s.step == "times" and not _KEEP.match(text):
            found = read_times(text, self._schedule(s))
            if found is None:
                return Reply("I couldn't read those times. Like “breakfast 8, lunch 13:15, no "
                             "snack, walk 18, water every 3 hours”.\n\n" + self._question(s).text,
                             self._question(s).buttons, s.step)  # fmt: skip
            s.answers["reminders"] = render_schedule(found)
            s.at += 1
            return self._question(s) if s.step else self._summary(s)
        if _KEEP.match(text) or text == KEEP:
            value = KEEP
        elif text == NONE or _NONE.match(text):
            value = NONE if s.step in ("weight_goal", "calories", "sugar", "steps", "activity",
                                       "water", "note") else KEEP  # fmt: skip
        else:
            value = self._read(s, text)
            if isinstance(value, Reply):
                return value
        return self._next(s, value)

    def _next(self, s: Session, value) -> Reply:
        if value != KEEP:
            s.answers[s.step] = value
        s.at += 1
        return self._question(s) if s.step else self._summary(s)

    def _schedule(self, s: Session):
        """The reminders as answered in this session, else as saved, else the default times."""
        text = s.answers.get("reminders") or self._now(s, "reminders") or ""
        found = parse_schedule(text)
        return found if found is not None and not found.off else default_schedule()

    # -- reading an answer -------------------------------------------------------------------

    def _read(self, s: Session, text: str):
        step, t = s.step, text.lower()
        again = lambda why: Reply(why + "\n\n" + self._question(s).text,  # noqa: E731
                                  self._question(s).buttons, step)  # fmt: skip
        n = _num(t)
        if step == "height":
            if n is not None and Decimal(1) < n < Decimal(3):
                n *= 100  # 1.75 (metres)
            if n is None or not 50 <= n <= 250:
                return again("I need the height in cm, like 172.")
            return n.quantize(Decimal(1))
        if step == "born":
            year = self.clock().year
            if n is None or not 1900 <= n <= year - 1 or n != n.to_integral():
                return again("I need the year, like 1986.")
            return int(n)
        if step == "sex":
            if re.search(r"\b(?:female|woman|f|girl|kvinna)\b", t):
                return "female"
            if re.search(r"\b(?:male|man|m|boy|man)\b", t.replace("woman", "")):
                return "male"
            return again("Female or male? Or tap Skip.")
        if step == "weight":
            if n is None or not 2 <= n <= 400:
                return again("I need the weight in kg, like 82.5.")
            return n
        if step == "weight_goal":
            m = re.match(r"^\D*?(\d+(?:[.,]\d+)?)\s*(?:kg|kgs|kilos?)?(?:\s+by\s+(?P<by>.+))?$", t)
            if not m:
                return again("Send the weight you want to reach, like “75” or “75 by June”.")
            value = Decimal(m.group(1).replace(",", "."))
            by = by_date(m.group("by"), self.clock().date()) if m.group("by") else None
            if m.group("by") and by is None:
                return again(f"I couldn't read “by {m.group('by')}”. Try “by June”.")
            if not 2 <= value <= 400:
                return again("That doesn't look like a weight in kg.")
            return (value, by)
        if step == "level":
            for word, level in (("very", "very"), ("sit", "sitting"), ("light", "light"),
                                ("bit", "light"), ("active", "active")):  # fmt: skip
                if word in t:
                    return level
            if t in LEVEL_TEXT:
                return t
            return again("Tap one of the buttons, or say “lightly active”.")
        if step == "calories":
            if "use" in t and (sug := self._suggestion(s)):
                return Decimal(sug)
            if n is None or not 800 <= n <= 6000:
                return again("I need calories a day, like 1900.")
            return n.quantize(Decimal(1))
        if step == "sugar":
            m = re.match(r"^(\d+(?:[.,]\d+)?)\s*(?:-|–|to|and)\s*(\d+(?:[.,]\d+)?)", t)
            if not m:
                return again("Send a range in mmol/L, like “4-7”, or tap Not needed.")
            low, high = (Decimal(x.replace(",", ".")) for x in m.groups())
            if not (1 <= low < high <= 30):
                return again("That range doesn't look right; like “4-7”.")
            return (low, high)
        if step == "steps":
            if n is not None and re.search(r"\d\s*k\b", t):
                n *= 1000
            if n is None or not 500 <= n <= 100000:
                return again("I need steps a day, like 8000.")
            return n.quantize(Decimal(1))
        if step == "activity":
            if n is not None and re.search(r"\bh(?:ours?|rs?)?\b", t):
                n *= 60
            if n is None or not 5 <= n <= 600:
                return again("I need minutes a day, like 30.")
            return n.quantize(Decimal(1))
        if step == "water":
            if n is None or not 1 <= n <= 30:
                return again("I need glasses a day, like 8.")
            return n.quantize(Decimal(1))
        if step == "note":
            return text[:120]
        return KEEP

    # -- what is asked -----------------------------------------------------------------------

    def _now(self, s: Session, step: str):
        """What is saved for this step now (None: nothing)."""
        h, p = self.health, s.person
        facts = h.store.health()[0].facts(p)
        if step in ("height", "sex", "level", "note", "born", "plan"):
            return facts.get(step) or None
        if step in ("reminders", "times"):
            return facts.get("remind") or None
        if step == "weight":
            return h.latest_weight(p)
        kind = {"weight_goal": "weight"}.get(step, step)
        return h.goal(p, kind)

    def _value(self, s: Session, step: str):
        """The answer given in this session, else what is saved."""
        if step in s.answers:
            return None if s.answers[step] == NONE else s.answers[step]
        now = self._now(s, step)
        if isinstance(now, Goal):
            return (now.value, now.by) if step == "weight_goal" else now.value
        return now

    def _suggestion(self, s: Session) -> int | None:
        height = self._value(s, "height")
        weight = self._value(s, "weight")
        target = self._value(s, "weight_goal")
        born = self._value(s, "born")
        age = self.health.age(s.person)
        if age is None and born:
            age = self.clock().year - int(born)
        return suggest_calories(
            str(self._value(s, "sex") or ""), age,
            Decimal(str(height)) if height else None, Decimal(str(weight)) if weight else None,
            str(self._value(s, "level") or ""), target[0] if target else None,
        )  # fmt: skip

    def _shown(self, s: Session, step: str) -> str:
        """What is saved now, said short: "175 cm", "75 kg by 30 Jun 2027"."""
        now = self._now(s, step)
        if now is None:
            return ""
        if isinstance(now, Goal):
            return goal_text(now)
        if step == "height":
            return f"{now} cm"
        if step == "weight":
            return f"{show(now)} kg"
        if step == "level":
            return LEVEL_TEXT.get(str(now), str(now))
        if step == "plan":
            return "you follow it" if now == "yes" else "you don't follow it"
        return str(now)

    def _question(self, s: Session) -> Reply:
        step = s.step
        n = f"({s.at + 1}/{len(s.steps)}) " if len(s.steps) > 1 else ""
        text, rows = {
            "height": ("How tall are you, in cm? (like 172)", []),
            "born": ("What year were you born? Only for the calorie suggestion.", []),
            "sex": ("For the calorie suggestion: female or male?",
                    [[("Female", "female"), ("Male", "male")]]),
            "weight": ("What do you weigh now, in kg?", []),
            "weight_goal": ("Is there a weight you want to reach? Send a number like “75”, or "
                            "“75 by June”.", [[("No goal", NONE)]]),
            "level": ("How active is a normal day for you?",
                      [LEVEL_BUTTONS[:2], LEVEL_BUTTONS[2:]]),
            "calories": ("How many calories a day, at most, should you aim for?",
                         [[("No goal", NONE)]]),
            "sugar": ("Do you keep an eye on blood sugar? Send the range your doctor gave you, "
                      "like “4-7” (mmol/L).", [[("Not needed", NONE)]]),
            "steps": ("How many steps a day would you like to reach?",
                      [[("8 000", "8000"), ("10 000", "10000"), ("No goal", NONE)]]),
            "activity": ("How many minutes of exercise a day would you like?",
                         [[("20 min", "20"), ("30 min", "30"), ("No goal", NONE)]]),
            "water": ("How many glasses of water a day would you like to drink?",
                      [[("6", "6"), ("8", "8"), ("10", "10"), ("No goal", NONE)]]),
            "note": ("Anything I should keep in mind about your health, like “type 2 diabetes” "
                     "or “lactose intolerant”? It stays on the Pi.", [[("Nothing", NONE)]]),
            "reminders": ("Shall I remind you through the day? " + _plain(self._schedule(s))
                          + ". A reminder is skipped when it's already done (a meal logged, "
                          "enough water, the walk), meal times follow when you usually eat, and "
                          "💤 snoozes water and breaks for 2 h, 8 h or a day.",
                          [[("Yes, these times", "default"), ("Change times", "change")],
                           [("No reminders", NONE)]]),
            "times": ("Send the times you want, like “breakfast 8, lunch 13:15, no snack, walk "
                      "18, report 22, water every 2 hours, breaks every hour” (or “no breaks”). "
                      "What you don't mention stays: "
                      + _plain(self._schedule(s)) + ".", []),
            "plan": ("Do you follow the weekly food plan? Then the breakfast, lunch and dinner "
                     "reminders say what's planned, and one tap logs its calories.",
                     [[("Yes", "yes"), ("No", "no")]]),
        }[step]  # fmt: skip
        rows = [list(r) for r in rows]
        if step == "calories" and (sug := self._suggestion(s)):
            low = (self._value(s, "weight_goal") or (None,))[0]
            weight = self._value(s, "weight")
            why = " with 500 less to lose weight" if low and weight and low < weight else ""
            kcal = show(Decimal(sug), "calories")
            text += (f"\nI suggest about {kcal} kcal, from your height, weight, age and how "
                     f"active you are{why}. A rough guide, not advice.")  # fmt: skip
            rows.insert(0, [(f"Use {kcal}", str(sug))])
        current = self._shown(s, step) if step != "times" else ""
        if step == "reminders" and current:
            current = "off" if current == "off" else _plain(parse_schedule(current) or
                                                           default_schedule())  # fmt: skip
        label = "Keep these" if step == "reminders" else f"Keep {current}"[:40]
        last = [(label, KEEP)] if current else [("Skip", KEEP)]
        rows.append([*last, ("Stop", "stop")])
        if current:
            text += f"\nNow: {current}."
        return Reply(n + text, rows, step)

    # -- the end -----------------------------------------------------------------------------

    def _changes(self, s: Session) -> list[str]:
        out = []
        for step in s.steps:
            if step not in s.answers:
                continue
            v = s.answers[step]
            if step == "height":
                out.append(f"Height: {v} cm")
            elif step == "born":
                out.append(f"Born: {v}")
            elif step == "sex":
                out.append(f"Sex: {v}")
            elif step == "weight":
                out.append(f"Weight: {show(v)} kg (a new reading, today)")
            elif step == "level":
                out.append(f"How active: {LEVEL_TEXT[v]}")
            elif step == "note":
                out.append("Note: removed" if v == NONE else f"Note: {v}")
            elif step == "reminders":
                out.append(
                    "Reminders: off"
                    if v == "off"
                    else f"Reminders: {_plain(parse_schedule(v) or default_schedule())}"
                )
            elif step == "plan":
                out.append(f"Follows the food plan: {v}")
            else:
                name = {"weight_goal": "Weight goal", "calories": "Calorie goal",
                        "sugar": "Blood sugar range", "steps": "Step goal",
                        "activity": "Exercise goal", "water": "Water goal"}[step]  # fmt: skip
                out.append(f"{name}: " + ("none (removed)" if v == NONE else
                                          goal_text(self._goal(s, step, v))))  # fmt: skip
        return out

    def _goal(self, s: Session, step: str, v) -> Goal:
        kind = {"weight_goal": "weight"}.get(step, step)
        if step == "weight_goal":
            return Goal(person=s.person, kind="weight", value=v[0], by=v[1])
        if step == "sugar":
            return Goal(person=s.person, kind="sugar", value=v[0], high=v[1])
        return Goal(person=s.person, kind=kind, value=Decimal(str(v)))

    def _summary(self, s: Session) -> Reply:
        changes = self._changes(s)
        if not changes:
            self._sessions.pop(next(k for k, v in self._sessions.items() if v is s), None)
            return Reply("Nothing changed, so there is nothing to save.", done=True)
        text = f"Here is what I'll save for {s.person}:\n" + "\n".join(f"• {c}" for c in changes)
        return Reply(text, [[("✓ Save", "save"), ("✗ Cancel", "stop")]])

    def save(self, key: str) -> Reply:
        s = self._sessions.pop(key, None)
        if s is None:
            return Reply("That setup has ended. Say “health setup” to start again.", done=True)
        h, p = self.health, s.person
        for step, v in s.answers.items():
            if step in ("height", "born", "sex", "level", "note", "plan"):
                h.set_fact(p, step, None if v == NONE else str(v))
            elif step == "reminders":
                h.set_fact(p, "remind", v)
            elif step == "weight":
                h.add(p, "weight", v, "health setup")
            elif v == NONE:
                h.set_goal(p, {"weight_goal": "weight"}.get(step, step), None)
            else:
                g = self._goal(s, step, v)
                h.set_goal(p, g.kind, g.value, g.high, g.by)
        about = h.about(p).text
        return Reply(f"✓ Saved for {p}." + (f" {about}." if about else "") + " Ask “how am I "
                     "doing?” any time, or say “health setup” again to change something.",
                     done=True)  # fmt: skip


def _plain(schedule) -> str:
    """ "breakfast 07:30, snack 15:30, lunch 12:30, dinner 18:30, a walk at 17:30 and water every
    2 hours (09–21)" """
    if schedule.off:
        return "no reminders"
    names = {"walk": "a walk at", "report": "the day's report card at"}
    parts = [f"{names.get(k, k)} {t:%H:%M}" for k, t in schedule.times.items()]
    order = ["breakfast", "snack", "lunch", "dinner", "a walk at", "the day's report"]
    parts.sort(key=lambda x: next((i for i, o in enumerate(order) if x.startswith(o)), 9))

    def every(h: int) -> str:
        return "every hour" if h == 1 else f"every {h} hours"

    if schedule.water and schedule.water == schedule.breaks:
        parts.append(f"water and a short break (eyes, breathing, a few steps) "
                     f"{every(schedule.water)} 09–21")  # fmt: skip
    else:
        if schedule.water:
            parts.append(f"water {every(schedule.water)} (09–21)")
        if schedule.breaks:
            parts.append(f"a short break (eyes, breathing, a few steps) {every(schedule.breaks)} "
                         "(09–21)")  # fmt: skip
    if not parts:
        return "no reminders"
    text = ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1]
    return text[:1].upper() + text[1:]
