"""Take back a call Needle held back, when the sentence itself proves it right.

Needle's engine suppresses a call when its own checks fail: confidence under its cut-off, or a
value it could not tie to the sentence. In practice many of those calls are right ("Ok add
chritmas dinner tomorrow at 7PM, chicken sajji" came back at 0.097, just under the cut-off),
and the rest are noise ("hello" -> list_events). Confidence cannot tell them apart, so the code
checks the call against the sentence instead (Needle's own `extract()` also falls back to
suppressed calls):

- every required argument is present;
- every phrase (title, time, place, text, query...) appears in the sentence, word for word;
- an amount is a number that appears in the sentence;
- a choice (period, range, part) is named in the sentence - "hello" cannot justify "this week".

A rescued call is only ever shown as a card (decide() never lets it run by itself), so the
person still says yes. Pure and deterministic.
"""

import re
from typing import Any

from app.ai.tools import REQUIRED

MIN_CONFIDENCE = 0.03  # under this the engine had nothing: "what can you do" 0.01
_PHRASES = ("title", "when", "place", "text", "note", "query", "question")
_CHOICES = ("range", "period", "part")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def _words(value: Any) -> str:
    """Lower case, punctuation gone, words joined by single spaces (':' stays: 7:30)."""
    return " ".join(re.sub(r"[^\w:]+", " ", str(value).casefold()).split())


def _in_sentence(value: Any, sentence: str) -> bool:
    wanted = _words(value)
    return bool(wanted) and f" {wanted} " in f" {_words(sentence)} "


def _numbers(sentence: str) -> set[float]:
    return {float(n.replace(",", ".")) for n in _NUMBER.findall(sentence)}


def grounded(tool: str, args: dict, sentence: str) -> bool:
    required = REQUIRED.get(tool)
    if required is None or any(args.get(k) in (None, "") for k in required):
        return False
    for key, value in args.items():
        if key in _PHRASES:
            ok = _in_sentence(value, sentence)
        elif key in _CHOICES:
            ok = value != "all" and _in_sentence(value, sentence)
        elif key == "amount":
            ok = isinstance(value, int | float) and float(value) in _numbers(sentence)
        else:  # category and the rest: checked later, when the card is confirmed
            ok = True
        if not ok:
            return False
    return True


def rescue(response: dict, sentence: str) -> dict | None:
    """The first held-back call that the sentence supports, or None."""
    confidence = response.get("confidence")
    if confidence is None or confidence < MIN_CONFIDENCE:
        return None
    for call in response.get("suppressed_calls") or []:
        tool, args = str(call.get("name")), call.get("arguments") or {}
        if grounded(tool, args, sentence):
            return {"name": tool, "arguments": args}
    return None
