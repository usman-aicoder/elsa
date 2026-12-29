"""Scoring for the Needle command set (tests/command_set.yaml). Pure, so it is unit-tested;
scripts/run_harness.py feeds it real Needle responses on the Pi."""

from dataclasses import dataclass

from app.ai.decision import Decision
from app.ai.tools import ALWAYS_CARD

PASS, ASK, FAIL = "PASS", "ASK", "FAIL"


@dataclass
class Score:
    grade: str
    detail: str
    critical: bool = False  # acted on something that must be refused


def _norm(value) -> object:
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return float(value)
    text = str(value).strip().strip(".?!").casefold()
    try:
        return float(text)
    except ValueError:
        return " ".join(text.split())


def args_match(expected: dict, actual: dict) -> list[str]:
    """Names of expected arguments that differ (only the listed ones are compared)."""
    return [k for k, v in expected.items() if _norm(actual.get(k, "")) != _norm(v)]


def score(case: dict, decisions: list[Decision]) -> Score:
    acted = [d for d in decisions if d.action != "refuse"]
    if case.get("refuse"):
        if not acted:
            return Score(PASS, "refused as expected")
        return Score(FAIL, f"should refuse, proposed {acted[0].tool}", critical=True)

    if not acted:
        return Score(FAIL, f"refused ({decisions[0].reason})")
    first = acted[0]
    if first.tool != case["tool"]:
        return Score(FAIL, f"wrong tool {first.tool}")
    wrong = args_match(case.get("args") or {}, first.args)
    if wrong:
        shown = ", ".join(f"{k}={first.args.get(k)!r}" for k in wrong)
        return Score(ASK, f"right tool, check {shown}")
    if first.tool not in ALWAYS_CARD and first.action == "card":
        return Score(ASK, "right call, but confidence too low to act without asking")
    return Score(PASS, "ok")
