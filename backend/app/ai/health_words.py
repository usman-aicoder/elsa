"""Health sentences read in code: logging a reading, setting a goal, asking how it goes.

  "my weight is 82.5 kg", "I weigh 82", "Mia weighs 26 kg"         -> log weight
  "sugar 6.2 fasting", "my blood sugar was 7.8 after lunch"          -> log sugar (+ note)
  "8000 steps today", "walked 30 minutes", "I ran for 1 hour"         -> log steps / activity
  "I ate 650 kcal for lunch", "dinner was 700 calories"               -> log calories
  "set my calorie goal to 1800", "weight goal 78 kg by March",
  "sugar target 4 to 7", "step goal 8000"                             -> a goal
  "how many calories today?", "how is my weight going?", "how am I doing this week?",
  "what was my sugar this week?", "how many steps did Mia do?"     -> a question

The person is the speaker unless the sentence names one ("for Mia", "Mia's ...").
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

_NUM = r"(?P<v>\d+(?:[.,]\d+)?)"
_WHO = r"(?P<who>[A-Za-zÀ-ÿ]+)"
_FOR = re.compile(rf"\s+for\s+{_WHO}\s*$", re.I)
_POSS = re.compile(rf"^{_WHO}'s\s+", re.I)
_NOT_NAMES = {"my", "the", "today", "yesterday", "this", "that", "me", "lunch", "dinner",
              "breakfast", "a", "an", "week", "month", "snack"}  # fmt: skip
_MEAL = r"(?P<meal>breakfast|lunch|dinner|supper|a snack|snack|fika)"

_GLASS = r"(?:glass(?:es)?|cups?|bottles?)"
_COUNT = r"(?P<v>\d+(?:[.,]\d+)?|a|an|one|two|three|four|five|six)"
_WORD_NUM = {"a": "1", "an": "1", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
             "six": "6"}  # fmt: skip
_LOG = [
    (
        "water",
        re.compile(
            rf"^(?:i\s+)?(?:drank|had|drunk|have had)\s+{_COUNT}\s+{_GLASS}\s+"
            r"(?:of\s+)?water(?:\s+today)?$",
            re.I,
        ),
    ),  # fmt: skip
    ("water", re.compile(rf"^{_COUNT}\s+{_GLASS}\s+(?:of\s+)?water(?:\s+today)?$", re.I)),
    ("water", re.compile(rf"^water\s+{_NUM}(?:\s+{_GLASS})?$", re.I)),
    (
        "weight",
        re.compile(
            rf"^(?:my\s+)?weight\s+(?:is\s+|was\s+|today\s+|this morning\s+)*"
            rf"(?:is\s+)?{_NUM}\s*(?:kg|kgs|kilos?)?$",
            re.I,
        ),
    ),
    ("weight", re.compile(rf"^i\s+weigh(?:ed)?\s+{_NUM}\s*(?:kg|kgs|kilos?)?(?:\s+today)?$", re.I)),
    ("weight", re.compile(rf"^{_WHO}\s+weighs\s+{_NUM}\s*(?:kg|kgs|kilos?)?$", re.I)),
    (
        "sugar",
        re.compile(
            r"^(?:my\s+)?(?:(?P<pre>fasting|morning|bedtime|after\s+(?:breakfast|lunch|dinner|food|"
            r"eating|a meal)|before\s+(?:breakfast|lunch|dinner|bed|food|eating))\s+)?(?:blood\s+)?"
            r"(?:sugar|glucose|bs)(?:\s+level)?(?:\s+(?:is|was|reading))?\s*(?::\s*)?"
            rf"{_NUM}\s*(?:mmol(?:/l)?)?(?:\s+(?P<post>fasting|in the morning|at bedtime|"
            r"after\s+(?:breakfast|lunch|dinner|food|eating|a meal)|before\s+(?:breakfast|lunch|"
            r"dinner|bed|food|eating)))?(?:\s+today)?$",
            re.I,
        ),
    ),
    (
        "steps",
        re.compile(
            r"^(?:i\s+)?(?:walked|did|made|took|have)?\s*(?P<v>\d[\d ,.]*\d|\d+)"
            r"\s*(?:k\s*)?steps(?:\s+today)?$",
            re.I,
        ),
    ),
    (
        "activity",
        re.compile(
            r"^(?:i\s+)?(?P<what>walked|ran|jogged|cycled|biked|swam|exercised|worked out|trained|"
            r"did yoga|did a workout|went to the gym|played\s+\w+)(?:\s+for)?(?:\s+about)?\s+"
            rf"{_NUM}\s*(?P<unit>min(?:ute)?s?|h(?:ours?|rs?)?)(?:\s+today)?$",
            re.I,
        ),
    ),
    (
        "activity",
        re.compile(
            rf"^{_NUM}\s*(?P<unit>min(?:ute)?s?|h(?:ours?|rs?)?)\s+(?:of\s+)?(?P<what>walk(?:ing)?|"
            r"run(?:ning)?|jogging|cycling|swimming|exercise|workout|training|yoga|gym)(?:\s+today)?$",
            re.I,
        ),
    ),
    (
        "calories",
        re.compile(
            rf"^(?:i\s+)?(?:ate|had|eaten|have eaten)\s+{_NUM}\s*(?:kcal|calories|cals?)"
            rf"(?:\s+(?:for|at)\s+{_MEAL})?(?:\s+today)?$",
            re.I,
        ),
    ),
    (
        "calories",
        re.compile(
            rf"^(?:my\s+)?{_MEAL}\s+(?:was|had)\s+(?:about\s+)?{_NUM}\s*(?:kcal|calories|cals?)$",
            re.I,
        ),
    ),
    (
        "calories",
        re.compile(
            rf"^(?:i\s+)?(?:ate|had)\s+(?P<food>.+?),?\s+(?:about\s+)?{_NUM}\s*(?:kcal|calories|cals?)$",
            re.I,
        ),
    ),
]

_KIND_WORDS = {
    "calorie": "calories", "calories": "calories", "kcal": "calories", "weight": "weight",
    "sugar": "sugar", "blood sugar": "sugar", "glucose": "sugar", "step": "steps",
    "steps": "steps", "activity": "activity", "exercise": "activity", "walking": "activity",
    "water": "water",
}  # fmt: skip
_GOAL = re.compile(
    r"^(?:set\s+|change\s+|make\s+)?(?:(?:my|the)\s+)?(?P<kind>calorie|calories|kcal|weight|"
    r"blood sugar|sugar|glucose|steps?|activity|exercise|walking|water)\s+(?:goal|target|limit)"
    r"(?:\s+(?:is|to|at|of)|:)?\s+(?P<rest>.+)$",
    re.I,
)
_GOAL_WEIGH = re.compile(rf"^i\s+want\s+to\s+(?:weigh|reach|get to|be)\s+{_NUM}\s*(?:kg|kilos?)"
                         r"(?:\s+by\s+(?P<by>.+))?$", re.I)  # fmt: skip
_RANGE = re.compile(r"^(?P<a>\d+(?:[.,]\d+)?)\s*(?:-|–|to|and)\s*(?P<b>\d+(?:[.,]\d+)?)", re.I)

_ASK_KIND = [
    ("water", r"water|glasses"),
    ("calories", r"calories|kcal|eaten|eat"),
    ("steps", r"steps"),
    ("activity", r"activity|exercise|active|workout|walked|walking|minutes"),
    ("weight", r"weight|weigh"),
    ("sugar", r"sugar|glucose"),
]
_ASK = re.compile(r"^(?:how|what|did|have|am|is|was|show|tell)\b", re.I)
_HEALTH_ASK = re.compile(
    r"\b(?:calories|kcal|steps|weight|weigh|sugar|glucose|activity|exercise|workout|"
    r"health|goals?|water|glasses)\b|\bhow am i doing\b|\bhow (?:is|was) \w+ doing\b",
    re.I,
)
_PERIOD = [
    (r"\byesterday\b", "yesterday"),
    (r"\bthis week\b|\bthe week\b|\blast 7 days\b", "this week"),
    (r"\blast week\b", "last week"),
    (r"\bthis month\b|\bthe month\b|\blast 30 days\b", "this month"),
    (r"\btoday\b|\bso far\b", "today"),
]


_SETUP = re.compile(
    r"^(?:please\s+|can you\s+|let'?s\s+)?(?:/healthsetup|(?:start|do|run|begin|open)?\s*"
    r"(?:(?:my|the)\s+)?health\s+(?:setup|set\s?up|onboarding|questions|data|profile|info|details)"
    r"|set\s?up\s+my\s+health|ask\s+me\s+(?:the\s+)?health\s+questions|"
    r"(?:update|change|edit|fill(?:\s+in)?)\s+my\s+health(?:\s+(?:data|info|profile|details))?)"
    r"(?:\s+(?:for\s+)?(?P<topic>[a-z ]+))?$",
    re.I,
)


def setup(text: str) -> str | None:
    """ "health setup", "update my health data", "health setup weight goal" -> the topic
    ("" for all the questions); None when it is not asking for the health setup."""
    sentence = " ".join(text.replace("’", "'").split()).strip(" .!?")
    m = _SETUP.match(sentence)
    return None if m is None else (m.group("topic") or "").strip().lower()


_KCAL = r"(?:calories|calorie|kcal|cals?)"
_ADD = r"(?:please\s+)?(?:add|log|count|track|save|note)"
_EAT = r"(?:i\s+)?(?:ate|have eaten|i'?ve eaten|eaten|had|have had|i'?ve had)"
_MEAL_SAID = [  # a meal said in words, without a number of kcal: estimated by the frontier model
    re.compile(rf"^(?:the\s+)?{_KCAL}\s+(?:for|of|in)\s+(?:(?:today'?s?|tonight'?s?|my|the)\s+)?"
               rf"{_MEAL}(?:\s+today)?\s*[.:,;-]+\s*(?P<food>.+)$", re.I),
    re.compile(rf"^{_ADD}\s+(?:the\s+|my\s+)?(?:{_MEAL}\s+)?{_KCAL}\s+(?:for|of|from)\s+"
               rf"(?:(?:my|the)\s+)?(?:{_MEAL.replace('<meal>', '<meal2>')}\s*[:,-]?\s+)?"
               r"(?P<food>.+)$", re.I),
    re.compile(rf"^{_ADD}\s+(?:my\s+)?{_MEAL}\s*(?::|-|,)?\s+(?P<food>.+)$", re.I),
    re.compile(rf"^{_ADD}\s+(?P<food>.+?)\s+(?:for|as|at)\s+(?:my\s+)?{_MEAL}$", re.I),
    re.compile(rf"^(?:my\s+)?{_MEAL}\s*(?::|-|was|today was|today:)\s*(?P<food>.+)$", re.I),
    re.compile(rf"^(?:for\s+)?{_MEAL}\s+(?:today\s+)?{_EAT}\s+(?P<food>.+)$", re.I),
    re.compile(rf"^{_EAT}\s+(?P<food>.+?)\s+(?:for|at)\s+{_MEAL}(?:\s+today)?$", re.I),
    re.compile(r"^(?:i\s+)?(?:ate|have eaten|i'?ve eaten)\s+(?P<food>.+)$", re.I),
    re.compile(rf"^how\s+(?:many|much)\s+{_KCAL}\s+(?:are\s+|is\s+)?(?:there\s+)?(?:in|for)\s+"
               r"(?P<food>.+)$", re.I),
]  # fmt: skip
_MEAL_ONLY = re.compile(rf"^{_ADD}\s+(?:my\s+|the\s+)?(?:{_MEAL}\s+)?{_KCAL}(?:\s+today)?$", re.I)
_NOT_FOOD = re.compile(
    r"\b(?:tomorrow|plan|planned|week|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"recipe|grocery|groceries|shopping|list|remind|reminder|calendar|meeting|call|appointment|"
    r"note|goal|target|today|yesterday|so far|it|that|this)$|\byesterday\b|"
    r"\b(?:to the plan|to the list|food plan|meal plan|on the plan|grocery list|shopping list|"
    r"reminder|calendar|meeting|appointment)\b",
    re.I,
)


@dataclass
class MealSaid:
    food: str  # as written: "fried egg, two brown slices and a milk tea"
    meal: str = ""  # breakfast | lunch | dinner | snack; empty: from the time of day


def meal_said(text: str) -> MealSaid | None:
    """ "breakfast: fried egg, two brown slices, milk tea", "add breakfast calories for egg
    fried and two brown slice", "I had chicken rice for lunch" -> the food in words, for an
    estimate. None for a sentence with a number of kcal (`parse` logs it), a question about the
    totals, or anything about the food plan, the grocery list or reminders."""
    sentence = " ".join(text.replace("’", "'").split()).strip(" .!")
    if not sentence or len(sentence) > 300:
        return None
    read = parse(sentence)
    if read is not None and read.op != "ask":
        return None
    if re.search(rf"\d+(?:[.,]\d+)?\s*{_KCAL}\b", sentence, re.I):
        return None  # a number of kcal that `parse` did not read: not guessed
    for pattern in _MEAL_SAID[-1:] if read is not None else _MEAL_SAID:  # "how many … in X"
        if not (m := pattern.match(sentence.rstrip("?"))):
            continue
        food = re.sub(r"\s+(?:today|this morning|just now)$", "", m.group("food"), flags=re.I)
        food = food.strip(" .,:;-?")
        if len(food) < 3 or _NOT_FOOD.search(food) or re.fullmatch(_KCAL, food, re.I):
            return None
        groups = m.groupdict()
        meal = (groups.get("meal") or groups.get("meal2") or "").lower()
        meal = {"supper": "dinner", "fika": "snack", "a snack": "snack"}.get(meal, meal)
        return MealSaid(food=food[:200], meal=meal)
    return None


_DAY_WORD = r"(?:today|tonight|tomorrow|yesterday)"
_PLANNED = re.compile(
    rf"^(?:please\s+)?(?:(?:calculate|count|estimate|check|tell me|show|show me|what are|"
    rf"what's|whats|how many|how much)\s+)?(?:the\s+)?{_KCAL}\s+(?:are\s+|is\s+)?(?:there\s+)?"
    rf"(?:for|of|in)\s+(?:(?P<day>{_DAY_WORD})(?:'s|s)?\s+|(?:my|the)\s+)?{_MEAL}"
    rf"(?:\s+(?P<day2>{_DAY_WORD}))?$",
    re.I,
)


def planned_meal(text: str) -> tuple[str, str] | None:
    """ "calculate calories for today dinner", "how many calories in tomorrow's lunch?" -> (meal,
    day as said): the planned dish is estimated. None when the food is said ("meal_said")."""
    sentence = " ".join(text.replace("’", "'").split()).strip(" .!?")
    if not (m := _PLANNED.match(sentence)):
        return None
    meal = {"supper": "dinner"}.get(m["meal"].lower(), m["meal"].lower())
    if meal not in ("breakfast", "lunch", "dinner"):
        return None
    return meal, (m["day"] or m["day2"] or "").lower()


def calories_without_food(text: str) -> bool:
    """ "add calories", "log my lunch calories": what was eaten is missing."""
    return bool(_MEAL_ONLY.match(" ".join(text.split()).strip(" .!?")))


@dataclass
class HealthIntent:
    op: str  # log | goal | ask
    kind: str | None = None  # weight | sugar | calories | steps | activity; None: everything
    value: Decimal | None = None
    high: Decimal | None = None
    by: str = ""  # a weight goal's "by March", as said
    note: str = ""
    who: str = ""  # a name in the sentence; empty: the speaker
    period: str = "today"
    extra: dict = field(default_factory=dict)


def _dec(text: str) -> Decimal | None:
    try:
        return Decimal(text.replace(" ", "").replace(",", "."))
    except InvalidOperation:
        return None


def _person(sentence: str) -> tuple[str, str]:
    """(the sentence without the name, the name) for "... for Mia" and "Mia's ..."."""
    who = ""
    if (m := _FOR.search(sentence)) and m.group("who").lower() not in _NOT_NAMES:
        who, sentence = m.group("who"), sentence[: m.start()]
    elif (m := _POSS.match(sentence)) and m.group("who").lower() not in _NOT_NAMES:
        who, sentence = m.group("who"), "my " + sentence[m.end() :]
    return sentence.strip(), who


def parse(text: str) -> HealthIntent | None:
    sentence = " ".join(text.replace("’", "'").split()).rstrip(" .!")
    asking = sentence.endswith("?")
    sentence = sentence.rstrip(" ?")
    core, who = _person(sentence)
    if not asking:
        for kind, pattern in _LOG:
            if not (m := pattern.match(core)):
                continue
            found = m.groupdict()
            value = _dec(_WORD_NUM.get(found["v"].lower(), found["v"]))
            if value is None:
                return None
            name = who or (found.get("who") or "")
            if name.lower() in ("i", "my"):
                name = ""
            note = ""
            if kind == "steps" and re.search(r"\d\s*k\s*steps", core, re.I):
                value *= 1000
            if kind == "sugar":
                note = (found.get("pre") or found.get("post") or "").lower()
            if kind == "activity":
                unit = (found.get("unit") or "").lower()
                if unit.startswith("h"):
                    value *= 60
                note = (found.get("what") or "").lower()
            if kind == "calories":
                note = " ".join(x for x in (found.get("meal"), found.get("food")) if x)
            return HealthIntent(op="log", kind=kind, value=value, note=note, who=name)
        if m := _GOAL.match(core):
            kind = _KIND_WORDS[m.group("kind").lower().rstrip("s") if m.group("kind").lower()
                               not in _KIND_WORDS else m.group("kind").lower()]  # fmt: skip
            rest = m.group("rest").strip()
            if kind == "sugar" and (r := _RANGE.match(rest)):
                return HealthIntent(op="goal", kind="sugar", value=_dec(r.group("a")),
                                    high=_dec(r.group("b")), who=who)  # fmt: skip
            num = re.match(r"^(?:about\s+)?(\d[\d ,.]*\d|\d+)\s*(?:k\b)?", rest)
            if not num:
                return None
            value = _dec(num.group(1))
            if value is not None and re.match(r"^\d+\s*k\b", rest, re.I):
                value *= 1000
            by = ""
            if b := re.search(r"\bby\s+(.+)$", rest, re.I):
                by = b.group(1)
            return HealthIntent(op="goal", kind=kind, value=value, by=by, who=who)
        if m := _GOAL_WEIGH.match(core):
            return HealthIntent(op="goal", kind="weight", value=_dec(m.group("v")),
                                by=m.group("by") or "", who=who)  # fmt: skip
    if not (_ASK.match(core) and _HEALTH_ASK.search(core)):
        return None
    if re.search(r"\b(?:remind|add|note|spent|spend|buy|bought|recipe|cook)\b", core, re.I):
        return None  # "remind me to check my sugar", "how much did we spend on ..."
    kind = next((k for k, words in _ASK_KIND if re.search(rf"\b(?:{words})\b", core, re.I)),
                None)  # fmt: skip
    period = next((p for pattern, p in _PERIOD if re.search(pattern, core, re.I)), "")
    if not period:
        period = "this week" if kind in ("sugar",) else "today"
    if not who and (m := re.search(rf"\b(?:did|has|is|was|does)\s+{_WHO}\b", core, re.I)):
        if m.group("who").lower() not in _NOT_NAMES | {"i", "my", "it", "there", "she", "he",
                                                       "we"}:  # fmt: skip
            who = m.group("who")
    return HealthIntent(op="ask", kind=kind, who=who, period=period)
