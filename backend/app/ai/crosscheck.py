"""A second look at what a model chose, before the person sees it.

The code rules (food_words, change_words, ...) read the sentences they know. Anything else goes
to Needle or the frontier model, and a model can pick a tool that is valid but wrong for the
sentence: "modify today dinner" became "read the dinner", then "add a note". Nothing checked that
the choice fits what was said. doubt() is that check, in code: it only flags a choice that
contradicts the sentence. What happens next (ask the frontier model, or ask the person) is up to
the caller (app.services.commands).
"""

import re

from app.ai.decision import Decision
from app.ai.tools import ANY_READ, WRITE_TOOLS

_POLITE = r"(?:(?:please|can you|could you|would you|can we|could we|hey elsa|elsa)[,\s]+)*"
_WISH = r"(?:(?:i(?:'d| would) like to|i want to|let'?s|i need to|we need to)\s+)?"
# Words that start a request to change something that already exists.
_EDIT_VERBS = (
    r"change|modify|edit|update|alter|amend|adjust|correct|fix|switch|swap|replace|rename|"
    r"move|reschedule|delete|remove|cancel|clear|redo"
)
_EDIT = re.compile(rf"^{_POLITE}{_WISH}(?:{_EDIT_VERBS})\b", re.IGNORECASE)
_MEAL = re.compile(r"\b(?:breakfast|lunch|dinner|meal|menu)\b", re.IGNORECASE)
# "note: dinner at mum's", "remember that ...": the person asked for a note.
_NOTE_ASKED = re.compile(
    rf"^{_POLITE}(?:note|remember|write down|save|jot|make a note)\b", re.IGNORECASE
)

# Tools that create something or only look something up: neither is "change an existing thing".
_NOT_A_CHANGE = WRITE_TOOLS | ANY_READ

CONCERNS = {
    "edit": "the sentence starts like a request to change something that exists, but the call "
    "adds something new or only reads",
    "meal": "the sentence is about a meal, but the call saves a note the user did not ask for",
}

ASKS = {
    "edit": (
        "I'm not sure what you want to change. Tell me which one, for example "
        "“change the dentist to 10:30”, “change the last expense to 300” or "
        "“change today's dinner to fish and potato”."
    ),
    "meal": (
        "Do you want to change the food plan? Say, for example, "
        "“change today's dinner to fish and potato”. I didn't save a note."
    ),
}


def doubt(text: str, decisions: list[Decision]) -> str | None:
    """A code for what looks wrong ("edit", "meal"), or None when the choice fits."""
    sentence = " ".join(text.strip().replace("’", "'").split())
    chosen = [d for d in decisions if d.action != "refuse" and d.tool]
    if not chosen:
        return None
    if _EDIT.match(sentence) and any(d.tool in _NOT_A_CHANGE for d in chosen):
        return "edit"
    if (
        _MEAL.search(sentence)
        and not _NOTE_ASKED.match(sentence)
        and any(d.tool == "add_note" for d in chosen)
    ):
        return "meal"
    return None
