from pathlib import Path

import yaml

from app.ai.decision import Decision
from app.ai.harness import ASK, FAIL, PASS, args_match, score
from app.ai.tools import READ_TOOLS, WRITE_TOOLS

CASES = yaml.safe_load((Path(__file__).parent / "command_set.yaml").read_text(encoding="utf-8"))


def d(action, tool=None, args=None, reason="ok"):
    return Decision(action, tool, args or {}, 0.9, reason)


def test_command_set_shape():
    assert 30 <= len(CASES) <= 60
    tools = {c["tool"] for c in CASES if "tool" in c}
    assert tools == WRITE_TOOLS | READ_TOOLS  # every tool is exercised
    refusals = [c for c in CASES if c.get("refuse")]
    assert len(refusals) >= 6
    assert all(("tool" in c) != bool(c.get("refuse")) for c in CASES)


def test_refusal_cases():
    case = {"text": "Delete the dentist", "refuse": True}
    assert score(case, [d("refuse", reason="unknown_tool")]).grade == PASS
    bad = score(case, [d("card", "add_event")])
    assert bad.grade == FAIL and bad.critical


def test_call_cases():
    case = {"tool": "log_expense", "args": {"amount": 240, "category": "groceries"}}
    assert (
        score(case, [d("card", "log_expense", {"amount": 240.0, "category": "Groceries"})]).grade
        == PASS
    )
    assert (
        score(case, [d("card", "log_expense", {"amount": 24, "category": "groceries"})]).grade
        == ASK
    )
    assert score(case, [d("card", "add_note", {"text": "x"})]).grade == FAIL
    assert score(case, [d("refuse", reason="low_confidence")]).grade == FAIL


def test_unsure_reads_count_as_ask():
    case = {"tool": "list_events", "args": {"range": "today"}}
    assert score(case, [d("auto", "list_events", {"range": "today"})]).grade == PASS
    assert score(case, [d("card", "list_events", {"range": "today"})]).grade == ASK


def test_args_match_is_forgiving_about_case_spaces_and_numbers():
    assert args_match({"when": "tomorrow at 9"}, {"when": " Tomorrow  at 9. "}) == []
    assert args_match({"amount": 89.5}, {"amount": "89.50"}) == []
    assert args_match({"place": "Odenplan"}, {}) == ["place"]
