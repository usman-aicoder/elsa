"""The model proposes, the program decides (PROJECT.md §3 principle 1, §10).

decide() turns one raw Needle response into decisions: refuse, show a card, or act now.
Pure and deterministic - it is unit-tested with recorded responses, no model needed.
"""

from dataclasses import dataclass, field
from typing import Literal

from app.ai.rescue import rescue
from app.ai.tools import ALWAYS_CARD, READ_TOOLS, WRITE_TOOLS

Action = Literal["refuse", "card", "auto"]
MAX_CALLS = 3


@dataclass(frozen=True)
class Policy:
    refuse_below: float = 0.1  # below this: nothing at all (writes still need a card)
    read_auto_at: float = 0.4  # read tools run without asking from here
    note_auto_at: float = 0.7  # add_note saves without asking from here


@dataclass
class Decision:
    action: Action
    tool: str | None
    args: dict
    confidence: float | None
    reason: str
    warnings: list[str] = field(default_factory=list)


def _refuse(reason: str, confidence: float | None) -> Decision:
    return Decision("refuse", None, {}, confidence, reason)


def decide(response: dict, policy: Policy, sentence: str | None = None) -> list[Decision]:
    """With the user's `sentence`, a call Needle held back may be taken back (app.ai.rescue)."""
    confidence = response.get("confidence")
    calls = response.get("function_calls") or []
    validation = response.get("validation") or {}
    answered = response.get("type") in (None, "call")

    rescued = False
    if not calls and sentence and answered and not validation.get("negation"):
        if back := rescue(response, sentence):
            calls, rescued = [back], True

    if not calls or not answered:
        return [_refuse("no_call", confidence)]
    if validation.get("negation"):
        return [_refuse("negation", confidence)]
    if confidence is not None and confidence < policy.refuse_below and not rescued:
        return [_refuse("low_confidence", confidence)]

    ungrounded: dict[str, list[str]] = {}
    for name in validation.get("ungrounded") or []:
        tool, _, path = str(name).partition(".")
        ungrounded.setdefault(tool, []).append(path or tool)

    decisions = []
    for call in calls[:MAX_CALLS]:
        tool = str(call.get("name"))
        args = call.get("arguments") or {}
        if tool not in WRITE_TOOLS | READ_TOOLS:
            decisions.append(_refuse("unknown_tool", confidence))
            continue
        warnings = [f"'{path}' was not in your sentence" for path in ungrounded.get(tool, [])]
        sure = confidence is not None and not warnings and not rescued
        if rescued:
            warnings.append("I was not sure I understood this; please check it.")
        if tool in ALWAYS_CARD:
            auto = False  # add_event, add_reminder, log_expense, web_search
        elif tool in READ_TOOLS:
            auto = sure and confidence >= policy.read_auto_at
        else:  # add_note
            auto = sure and confidence >= policy.note_auto_at
        decisions.append(
            Decision(
                "auto" if auto else "card",
                tool,
                args,
                confidence,
                "rescued" if rescued else "ok",
                warnings,
            )
        )
    return decisions
