"""Tidy what Whistle heard before it is typed into the Ask box (VOICE.md §7).

Whistle writes most numbers as words ("two hundred and forty kronor", "at nine thirty"), and a
hinted word sometimes comes back capitalised mid-sentence ("Remind Me Tomorrow"). Elsa's
date and amount reading wants digits, so number words become digits where it is clearly a
number: two or more number words, or one before a unit ("five kronor", "two hours") or after
"at" ("at nine"). "this one" and "no one" stay as they are. I still read and correct the text.
"""

import re

# Hints for the words Elsa's commands use. Common words normally gain nothing, but in a
# test with the Pi's voice these fixed "to morrow" -> "tomorrow", "ad" -> "add", "Four" -> "For".
APP_WORDS = [
    "today",
    "tonight",
    "tomorrow",
    "yesterday",
    "this week",
    "next week",
    "remind me",
    "reminder",
    "add",
    "for",
    "spent",
    "kronor",
    "breakfast",
    "lunch",
    "dinner",
    "something else",
    "calendar",
    "note",
    "birthday",
]

_UNITS = {
    w: i
    for i, w in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen".split()
    )
}
_TENS = {
    w: 10 * i
    for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)
}
_SCALES = {"hundred": 100, "thousand": 1000}
_AFTER_ONE = re.compile(
    r"^(?:kronor|krona|kr|sek|crowns|euros?|dollars?|hours?|minutes?|days?|weeks?|months?|"
    r"years?|times|o'clock|am|pm|a\.m\.|p\.m\.|percent)$",
    re.IGNORECASE,
)
_WORD = re.compile(r"[A-Za-z]+(?:-[A-Za-z]+)?|\S")


def _value(words: list[str]) -> int | None:
    """The number a run of number words says, or None if it isn't one ("two three")."""
    total = current = 0
    last = ""  # unit | teen | ten | scale
    for word in words:
        if word in _SCALES:
            if last in ("", "scale") and word == "hundred":
                return None
            if word == "hundred":
                current *= 100
            else:
                total += (current or 1) * 1000
                current = 0
            last = "scale"
        elif word in _TENS:
            if last in ("unit", "teen", "ten"):
                return None
            current += _TENS[word]
            last = "ten"
        else:
            value = _UNITS[word]
            if last in ("unit", "teen") or (last == "ten" and value >= 10):
                return None
            current += value
            last = "teen" if value >= 10 else "unit"
    return total + current


def _is_number(word: str) -> bool:
    return word in _UNITS or word in _TENS or word in _SCALES


def numbers_to_digits(text: str) -> str:
    tokens = _WORD.findall(text)
    spans = [m.span() for m in _WORD.finditer(text)]
    out: list[str] = []
    at = 0  # position in text
    i = 0
    while i < len(tokens):
        words = [w.lower() for w in tokens[i].split("-")]
        if not all(_is_number(w) for w in words):
            i += 1
            continue
        # The longest run of number words, with "and" allowed inside ("two hundred and forty").
        j, run = i + 1, words
        while j < len(tokens):
            nxt = [w.lower() for w in tokens[j].split("-")]
            if all(_is_number(w) for w in nxt):
                run, j = run + nxt, j + 1
            elif (
                tokens[j].lower() == "and"
                and j + 1 < len(tokens)
                and all(_is_number(w) for w in tokens[j + 1].lower().split("-"))
            ):
                j += 1
            else:
                break
        prev = tokens[i - 1].lower() if i else ""
        after = tokens[j] if j < len(tokens) else ""
        replacement = None
        if prev == "at" and run[0] in _UNITS and 1 <= _UNITS[run[0]] <= 12 and len(run) > 1:
            minutes = _value(run[1:])  # "at nine thirty" is a time, not 39
            if minutes is not None and 10 <= minutes <= 59:
                replacement = f"{_UNITS[run[0]]}:{minutes:02d}"
        if replacement is None and (len(run) > 1 or prev == "at" or _AFTER_ONE.match(after)):
            value = _value(run)
            replacement = None if value is None else str(value)
        if replacement is not None:
            start, end = spans[i][0], spans[j - 1][1]
            out.append(text[at:start] + replacement)
            at = end
        i = j
    out.append(text[at:])
    return "".join(out)


def _lower_hints(text: str) -> str:
    """'Remind Me Tomorrow at 9' -> 'Remind me tomorrow at 9': hinted words come back
    capitalised; the first word of the sentence keeps its capital."""
    for word in APP_WORDS:
        pattern = re.compile(rf"(?<![\w'-]){re.escape(word)}\b", re.IGNORECASE)
        text = pattern.sub(lambda m, w=word, t=text: _like_start(m, w, t), text)
    return text


def _like_start(m: re.Match, word: str, text: str) -> str:
    at_start = not text[: m.start()].strip() or text[: m.start()].rstrip()[-1] in ".!?"
    return word[:1].upper() + word[1:] if at_start else word


# Whistle sometimes mixes digits and words: "200 and forty" -> "200 and 40" -> "240".
_AND = re.compile(r"\b(\d*[1-9])(00|000) and (\d{1,3})\b")


def _join_and(m: re.Match) -> str:
    head, tail = int(m.group(1) + m.group(2)), int(m.group(3))
    return str(head + tail) if tail < (100 if m.group(2) == "00" else 1000) else m.group(0)


_SPLIT_WORDS = re.compile(r"\bto morrow\b", re.IGNORECASE)
_CLOCK = re.compile(r"\b(\d{1,2}(?::\d{2})?)\s*([ap])\.?\s?m\b\.?", re.IGNORECASE)


def _clock(m: re.Match) -> str:
    return f"{m.group(1)}{m.group(2).lower()}m"


def tidy(text: str) -> str:
    text = _CLOCK.sub(_clock, _SPLIT_WORDS.sub("tomorrow", " ".join(text.split())))  # 7 p.m. -> 7pm
    return _AND.sub(_join_and, numbers_to_digits(_lower_hints(text)))
