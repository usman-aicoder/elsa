"""What happens to Needle's answer, in one place for Commands.handle and scripts/run_harness.py,
so the harness always scores exactly what the chat does."""

import re

from app.ai.decision import Decision, Policy, decide
from app.ai.grounding import ground
from app.ai.guard import is_question

# A comparison needs Qwen with the data: one week or month total cannot answer it.
_COMPARISON = re.compile(r"\b(?:more|less|than|compare|versus|vs|most|least|average)\b", re.I)


def _ask_qwen(text: str, confidence: float | None) -> list[Decision]:
    return [Decision("auto", "ask_assistant", {"question": text}, confidence, "question_fallback")]


def after_needle(
    text: str, response: dict, policy: Policy, categories: list[str]
) -> tuple[list[Decision], list[dict]]:
    """The decisions, and the arguments as Needle proposed them (before words were put back)."""
    decisions = decide(response, policy, text)
    confidence = response.get("confidence")
    if is_question(text) and all(d.reason in ("no_call", "low_confidence") for d in decisions):
        # Needle could not route a question: Qwen answers it from my data (read only).
        decisions = _ask_qwen(text, confidence)
    elif is_question(text) and _COMPARISON.search(text) and decisions[0].tool == "expense_summary":
        decisions = _ask_qwen(text, confidence)
    proposed = [dict(d.args) for d in decisions]
    ground(decisions, text, categories)
    return decisions, proposed
