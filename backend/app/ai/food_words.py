"""Food-plan sentences, recognised in code before Needle and before Qwen (FOOD.md §6).

Needle has never seen a food tool, and Qwen can only answer, so these sentences are read
here: "fish and fries for lunch today", "for today lunch add fish and fries", "add pasta to
Friday's dinner", "today's lunch: soup", "change Friday's dinner to tacos", "something else
for lunch tomorrow". The day must be a plain day word and the food may not contain digits, so
"book a table for dinner on Friday at 7" is left alone.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.ai.when import resolve

_POLITE = r"(?:(?:please|can you|could you|would you|can we|could we|hey elsa|elsa)[,\s]+)*"
_MEAL = r"(?P<meal>breakfast|lunch|dinner)"
_DAY_WORD = (
    r"(?:today|tonight|tomorrow|(?:next |this )?(?:monday|tuesday|wednesday|thursday|friday"
    r"|saturday|sunday|mon|tue|wed|thu|fri|sat|sun))"
)
# "today's lunch", "today lunch", "the lunch"
_BEFORE = rf"(?:the\s+)?(?:(?P<when1>{_DAY_WORD})(?:'s)?\s+)?"
# "lunch today", "lunch on Friday", "lunch for tomorrow"
_AFTER = rf"(?:\s+(?:on\s+|for\s+)?(?P<when>{_DAY_WORD}))?"
_FOOD = r"(?P<food>[^\d?:]+?)"

_SOMETHING_ELSE = re.compile(
    rf"^{_POLITE}(?:i(?:'d| would) like |i want |give me |suggest |let'?s have |can i have )?"
    rf"(?:something else|something different|another(?: one| meal| option| idea)?|"
    rf"a different(?: one| meal)?)\s+(?:for\s+)?{_BEFORE}{_MEAL}{_AFTER}[.!?]?$",
    re.IGNORECASE,
)
# "add fish and fries for lunch today", "put soup in Friday's lunch", "add pasta to dinner"
_ADD = re.compile(
    rf"^{_POLITE}(?:add|put|set|plan)\s+{_FOOD}\s+(?:for|to|as|in|on)\s+{_BEFORE}{_MEAL}"
    rf"{_AFTER}[.!]?$",
    re.IGNORECASE,
)
# "for today lunch add fish and fries", "today's lunch: soup", "lunch tomorrow is pasta"
_MEAL_FIRST = re.compile(
    rf"^{_POLITE}(?:for\s+)?{_BEFORE}{_MEAL}{_AFTER}\s*(?:[:=,-]\s*|\s(?:add|put|have|make|"
    rf"cook|eat|is|will be|should be)\s+){_FOOD}[.!]?$",
    re.IGNORECASE,
)
# "dinner tomorrow black beans and rice", "today dinner chicken karahi": the day must be said,
# and "with Sara" / "at the restaurant" is an occasion, not a dish
_MEAL_DAY_FOOD = re.compile(
    rf"^{_POLITE}(?:(?P<when1>{_DAY_WORD})(?:'s)?\s+)?{_MEAL}(?:\s+(?:on\s+|for\s+)?"
    rf"(?P<when>{_DAY_WORD}))?\s+(?!(?:with|at|in|on|for|and|is|was|out|party)\b){_FOOD}[.!]?$",
    re.IGNORECASE,
)
# A calendar event title that is only a meal ("Dinner", "today's lunch"): it belongs in the
# food plan. "Christmas dinner" and "dinner with Sara" are occasions and stay events.
_MEAL_TITLE = re.compile(
    rf"^(?:the\s+|my\s+|our\s+)?(?:{_DAY_WORD}(?:'s)?\s+)?(?P<meal>breakfast|lunch|dinner|"
    rf"supper)(?:\s+(?:on\s+|for\s+)?{_DAY_WORD})?[.!]?$",
    re.IGNORECASE,
)
# "let's have biryani for lunch tomorrow", "pasta for dinner on Friday"
_HAVE = re.compile(
    rf"^{_POLITE}(?:(?:let'?s|we(?:'ll| will)|i(?:'ll| will)|i(?:'d| would) like(?: to)?"
    rf"|i want(?: to)?)"
    rf"\s+)?(?P<verb>have|eat|make|cook)?\s*{_FOOD}\s+for\s+{_BEFORE}{_MEAL}{_AFTER}[.!]?$",
    re.IGNORECASE,
)
# "change Friday's dinner to tacos", "swap lunch tomorrow for soup"
_CHANGE = re.compile(
    rf"^{_POLITE}(?:change|switch|swap|make|replace)\s+{_BEFORE}{_MEAL}{_AFTER}"
    rf"(?:\s+(?:to|into|for|with)\s+|\s*[:,-]\s*){_FOOD}[.!]?$",
    re.IGNORECASE,
)
# "make today dinner fish and potato"
_MAKE = re.compile(
    rf"^{_POLITE}(?:make|set)\s+{_BEFORE}{_MEAL}{_AFTER}\s+{_FOOD}[.!]?$",
    re.IGNORECASE,
)
# "modify today dinner", "change dinner": a change with no dish said
_BARE = re.compile(
    rf"^{_POLITE}(?:(?:i(?:'d| would) like to|i want to|let'?s)\s+)?"
    rf"(?:change|modify|edit|update|replace|fix|switch)\s+{_BEFORE}{_MEAL}{_AFTER}[.!?]?$",
    re.IGNORECASE,
)
# "update today dinner is fish and potato", "update Friday's lunch to soup", "edit dinner: pasta"
_UPDATE = re.compile(
    rf"^{_POLITE}(?:update|edit|modify|correct|fix|set)\s+{_BEFORE}{_MEAL}{_AFTER}\s*"
    rf"(?:[:=,-]\s*|\s(?:to|is|as|into|will be|should be)\s+){_FOOD}[.!]?$",
    re.IGNORECASE,
)
# A sentence that starts like this is something else, even with "for dinner" in it.
_NOT_FOOD = re.compile(
    r"^(?:remind|add|book|buy|pay|call|meet|reserve|log|note|save|spent|show|what|when|"
    r"where|who|how|is|are|do|does|did|search|find|invite|ask|tell|pick|get|order|bring|"
    r"go|take|send|set|check|need|prepare|put|plan)\b",
    re.IGNORECASE,
)
# Words that mean the "food" is really something else ("add milk to the shopping list",
# "lunch tomorrow, actually not")
_NOT_A_DISH = re.compile(
    r"\b(?:list|calendar|reminder|note|table|meeting|at|not|no|don't|dont|never|cancel|"
    r"nothing|none|calories|calorie|kcal|calculate|estimate)\b",
    re.IGNORECASE,
)
# After this time, a meal without a day means tomorrow's.
MEAL_ENDS = {"breakfast": time(10), "lunch": time(14), "dinner": time(21)}


@dataclass
class MealRequest:
    meal: str
    day: date
    food: str | None  # None: "something else"


def _day(phrase: str | None, meal: str, now: datetime) -> date | None:
    """The day a meal is for: "tonight", "Friday"; none said: today, or tomorrow after it."""
    if not phrase:
        return now.date() if now.time() < MEAL_ENDS[meal] else now.date() + timedelta(days=1)
    if phrase.lower() == "tonight":
        return now.date()
    return resolve(phrase, now.date()).date


meal_day = _day


def _food_name(food: str) -> str:
    food = re.sub(r"^(?:some|a|an|the)\s+", "", food.strip(), flags=re.IGNORECASE)
    return food[:1].upper() + food[1:]


food_name = _food_name


def meal_title(title: str) -> str | None:
    """The meal when an event title is only a meal ("Dinner", "today's lunch"), else None."""
    m = _MEAL_TITLE.match(" ".join(title.strip().replace("’", "'").split()))
    if m is None:
        return None
    meal = m.group("meal").lower()
    return "dinner" if meal == "supper" else meal


def ok_dish(food: str) -> bool:
    return _ok(_food_name(food))


def _ok(food: str) -> bool:
    words = food.lower().split()
    return (
        0 < len(words) <= 6
        and words[0] not in ("something", "another")
        and not _NOT_A_DISH.search(food)
    )


def _request(m: re.Match, now: datetime, with_food: bool = True) -> MealRequest | None:
    meal = m.group("meal").lower()
    day = _day(m.group("when1") or m.group("when"), meal, now)
    if day is None:
        return None
    if not with_food:
        return MealRequest(meal, day, None)
    food = _food_name(m.group("food"))
    return MealRequest(meal, day, food) if _ok(food) else None


def parse(text: str, now: datetime) -> MealRequest | None:
    sentence = " ".join(text.strip().replace("’", "'").split())
    if m := _SOMETHING_ELSE.match(sentence):
        return _request(m, now, with_food=False)
    for pattern in (_CHANGE, _UPDATE, _MAKE, _ADD, _MEAL_FIRST):
        if m := pattern.match(sentence):
            return _request(m, now)
    m = _MEAL_DAY_FOOD.match(sentence)
    if m and (m.group("when1") or m.group("when")):  # no colon: only with a day said
        return _request(m, now)
    m = _HAVE.match(sentence)
    if m and not _NOT_FOOD.match(re.sub(f"^{_POLITE}", "", sentence, flags=re.IGNORECASE)):
        if not m.group("verb") and len(m.group("food").split()) > 4:
            return None  # a long sentence without "have" or "eat" is probably not a meal
        return _request(m, now)
    return None


def bare_change(text: str, now: datetime) -> MealRequest | None:
    """ "modify today dinner": a change of a meal with no dish said. The caller asks which."""
    sentence = " ".join(text.strip().replace("’", "'").split())
    if m := _BARE.match(sentence):
        return _request(m, now, with_food=False)
    return None
