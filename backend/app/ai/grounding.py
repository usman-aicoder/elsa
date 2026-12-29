"""Put back words Needle dropped when it copied from the sentence (harness run 2, 2026-10-30).

Only words that are in the user's sentence, right next to what Needle copied, are restored:
- "every" / "each" before a time phrase: "Monday at 7:30" -> "every Monday at 7:30", which
  turns a one-off reminder back into the weekly one the user asked for;
- a leading "the" / "a" / "an" / "my" on texts and places: "plumber comes Friday" ->
  "the plumber comes Friday" (not on titles: "I have a meeting" stays "meeting");
- a missing expense_summary category the user named: "...on groceries this week".
"""

import re

from app.ai.decision import Decision

_PHRASES = ("title", "place", "text", "when", "note")


def _extend(value: str, sentence: str, words: str) -> str:
    m = re.search(rf"\b({words})\s+{re.escape(value)}", sentence, re.IGNORECASE)
    return f"{m.group(1)} {value}" if m else value


def ground(decisions: list[Decision], sentence: str, categories: list[str]) -> list[Decision]:
    for d in decisions:
        if d.action == "refuse":
            continue
        args = dict(d.args)
        for key in _PHRASES:
            value = args.get(key)
            if not isinstance(value, str) or not value.strip():
                continue
            value = value.strip()
            if key == "when" and not re.match(r"(every|each)\b", value, re.IGNORECASE):
                value = _extend(value, sentence, "every|each")
            if key in ("text", "place"):
                value = _extend(value, sentence, "the|a|an|my")
            args[key] = value
        if d.tool == "expense_summary" and not args.get("category"):
            named = [c for c in categories if re.search(rf"\b{re.escape(c)}\b", sentence, re.I)]
            if len(named) == 1:
                args["category"] = named[0]
        d.args = args
    return decisions
