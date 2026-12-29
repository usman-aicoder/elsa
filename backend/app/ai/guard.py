"""Sentences Elsa refuses before Needle sees them (PROJECT.md §10: no edit or delete in chat).

Needle refuses most of these itself, but close to the threshold (probe, 2026-10-30:
"Change the car service to 11:00" 0.17, "Do not add lunch..." 0.19). Checking the opening
words in code makes the refusal certain and instant. Only the start of the sentence counts,
so "remind me to change the oil" is still a reminder.
"""

import re

_POLITE = r"(?:(?:please|can you|could you|would you|hey elsa|elsa)[,\s]+)*"
_EDIT = re.compile(
    rf"^{_POLITE}(?:delete|remove|cancel|change|edit|move|reschedule|update|rename|clear)\b",
    re.IGNORECASE,
)
_NEGATION = re.compile(
    rf"^{_POLITE}(?:don'?t|do not|never|stop)\b(?!\s+(?:forget|let me forget))",
    re.IGNORECASE,
)


def unsupported(text: str) -> str | None:
    """The refusal reason for a sentence chat must not act on, or None."""
    sentence = text.strip().replace("’", "'")
    if _NEGATION.match(sentence):
        return "negation"
    if _EDIT.match(sentence):
        return "edit_or_delete"
    return None


_QUESTION = re.compile(
    r"^(?:how|what|when|where|which|who|why|did|do|does|is|are|was|were|have|has|can|any"
    r"|whats|show|list|tell|give|check)\b",
    re.IGNORECASE,
)


def is_question(text: str) -> bool:
    """A question Needle could not route goes to Qwen (ask_assistant) - reading only."""
    sentence = text.strip()
    return sentence.endswith("?") or bool(_QUESTION.match(sentence))
