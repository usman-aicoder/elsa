"""Route sentences read in code: where to, from where, when, and by what.

"next bus to Odenplan"                         -> to Odenplan, now, bus
"how do I get to the dentist?"                 -> to "the dentist" (its event gives place/time)
"how can we get to Kungsträdgården by 9"       -> arrive by 09:00
"route to T-Centralen from Odenplan at 8:30"   -> from Odenplan, leave at 08:30
"I need to be at Skansen tomorrow before 11"   -> arrive by 11:00 tomorrow
"""

import re
from dataclasses import dataclass

_POLITE = r"^(?:(?:can|could|would|will) you\s+|please\s+|elsa\s+)*"
_MODE = (
    r"(?P<mode>bus|buses|train|trains|metro|tube|subway|tunnelbana|t-bana|tram|boat|ferry|"
    r"pendelt[aå]g|commuter train)"
)
_HEADS = [
    rf"(?:when(?:'s| is| does)\s+)?(?:the\s+)?(?:next|first|last)\s+(?:{_MODE}\s+)?"
    r"(?:to|for|towards|into)\s+",
    r"how\s+(?:do|can|should|would|could)\s+(?:i|we)\s+(?:get|go|travel|come)\s+(?:to|into)\s+",
    r"how\s+(?:to|can i|can we)\s+(?:get|go|travel)\s+(?:to|into)\s+",
    r"(?:(?:show|find|give|plan|get)\s+(?:me\s+|us\s+)?)?(?:a\s+|the\s+)?(?:best\s+|fastest\s+|quickest\s+)?"
    r"(?:route|routes|directions|way|trip|journey|connection|travel)\s+(?:to|for)\s+",
    r"(?:i|we)\s+(?:need|want|have|got)\s+to\s+(?:go|get|be|travel)\s+(?:to|at|in)\s+",
    r"take\s+(?:me|us)\s+to\s+",
]
_HEAD = re.compile(_POLITE + r"(?:" + "|".join(_HEADS) + r")(?P<rest>.+)$", re.I)

_DAY = (
    r"today|tonight|tomorrow|(?:on\s+)?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
)
_CLOCK = r"\d{1,2}(?:[:.]\d{2})?\s*(?:am|pm)?"
_TIME = re.compile(
    rf"(?:\s+|^)(?P<day>{_DAY})?\s*(?:(?P<kind>leaving at|leave at|departing at|arriving at|"
    rf"arrive by|to arrive by|to be there by|by|before|at|around|for)\s+(?P<clock>{_CLOCK}))?"
    rf"(?:\s+(?P<day2>{_DAY}))?\s*$",
    re.I,
)
_FROM = re.compile(r"\s+from\s+(?P<origin>.+?)(?=\s+(?:at|by|before|around|leaving|arriving|"
                   rf"{_DAY})\b|\s+by\s+{_MODE}\b|$)", re.I)  # fmt: skip
_BY_MODE = re.compile(rf"\s+(?:by|with|on)\s+(?:the\s+)?{_MODE}\b", re.I)
# "[how do I get | next bus | route | buses] from A to B ...": only after words that ask for a
# way to go (or nothing at all), so "remind me to call from home to ..." is not a route
_ANY_MODE = _MODE.replace("(?P<mode>", "(?:")
_FROM_FIRST = re.compile(
    _POLITE + r"(?P<pre>(?:how\s+(?:do|can|should|would|could)\s+(?:i|we)\s+(?:get|go|travel)|"
    r"how\s+to\s+(?:get|go|travel)|(?:when(?:'s| is)\s+)?(?:the\s+)?(?:next|first|last)"
    rf"(?:\s+{_ANY_MODE})?|(?:(?:show|find|give|plan|get)\s+(?:me\s+|us\s+)?)?(?:a\s+|the\s+)?"
    rf"(?:best\s+|fastest\s+|quickest\s+)?(?:(?:route|routes|directions|way|trip|journey|"
    rf"connection)|{_ANY_MODE})|)\s*)from\s+(?P<origin>.+?)\s+to\s+(?P<rest>.+)$",
    re.I,
)
_GO_HOME = re.compile(r"^(?P<head>.*?\b(?:get|go|travel|come))\s+home\b", re.I)
_ARRIVE = {"by", "before", "arriving at", "arrive by", "to arrive by", "to be there by"}


@dataclass
class RouteIntent:
    to: str
    origin: str = ""  # empty: home, or where the person is (a location sent in Telegram)
    when: str = ""  # a time phrase for app.ai.when ("tomorrow at 9"); empty: now
    arrive: bool = False  # the time is when to be there, not when to leave
    mode: str = ""  # bus | metro | train | tram | boat; empty: any


def _mode(word: str | None) -> str:
    w = (word or "").lower()
    if w in ("bus", "buses"):
        return "bus"
    if w in ("metro", "tube", "subway", "tunnelbana", "t-bana"):
        return "metro"
    if w in ("tram",):
        return "tram"
    if w in ("boat", "ferry"):
        return "boat"
    return "train" if w else ""


def parse(text: str) -> RouteIntent | None:
    sentence = " ".join(text.replace("’", "'").split()).rstrip(" ?!.")
    sentence = _GO_HOME.sub(r"\g<head> to home", sentence)  # "how do I get home" has no "to"
    if found := _FROM_FIRST.match(sentence):  # "from Rönninge to Odenplan": the start comes first
        origin, head = found.group("origin"), found.group("pre").strip() or "route"
        if re.fullmatch(rf"(?:{_DAY}|now|here|then)", origin, re.I):
            return None  # "from today to Friday": days, not places
        if (bare := re.search(rf"\b({_ANY_MODE})$", head, re.I)) and not re.search(
            r"\b(?:next|first|last)\s+\S+$", head, re.I
        ):
            head = f"next {bare.group(1)}"  # "buses from A to B" -> "next buses to B from A"
        sentence = f"{head} to {found.group('rest')} from {origin}"
    m = _HEAD.match(sentence)
    if not m:
        return None
    rest, mode = m.group("rest"), _mode(m.group("mode"))
    if found := _BY_MODE.search(rest):
        mode = mode or _mode(found.group("mode"))
        rest = rest[: found.start()] + rest[found.end() :]
    origin = ""
    if found := _FROM.search(rest):
        origin = found.group("origin").strip(" ,")
        rest = rest[: found.start()] + rest[found.end() :]
    when, arrive = "", False
    if (found := _TIME.search(rest)) and (found.group("clock") or found.group("day")
                                          or found.group("day2")):  # fmt: skip
        day = found.group("day") or found.group("day2") or ""
        clock = found.group("clock") or ""
        when = " ".join(x for x in (day, f"at {clock}" if clock else "") if x)
        arrive = (found.group("kind") or "").lower() in _ARRIVE
        rest = rest[: found.start()]
    to = rest.strip(" ,")
    if not to or len(to) > 80 or to.lower() in ("there", "it", "here"):
        return None
    return RouteIntent(to=to, origin=origin, when=when, arrive=arrive, mode=mode)
