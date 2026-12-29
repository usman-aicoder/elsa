import pytest

from app.ai.decision import Policy, decide

POLICY = Policy()


def response(tool=None, args=None, confidence=0.9, **extra):
    calls = [{"name": tool, "arguments": args or {}}] if tool else []
    return {"type": "call" if calls else "text", "function_calls": calls,
            "confidence": confidence, "reasoning": "", **extra}  # fmt: skip


def one(resp):
    (d,) = decide(resp, POLICY)
    return d


@pytest.mark.parametrize("tool", ["add_event", "add_reminder", "log_expense"])
@pytest.mark.parametrize("confidence", [0.31, 0.7, 0.99])
def test_writes_always_need_a_card(tool, confidence):
    assert one(response(tool, confidence=confidence)).action == "card"


def test_note_saves_itself_only_when_confident():
    assert one(response("add_note", {"text": "x"}, 0.7)).action == "auto"
    assert one(response("add_note", {"text": "x"}, 0.69)).action == "card"


@pytest.mark.parametrize("tool", ["list_events", "expense_summary", "get_briefing"])
def test_reads_run_from_0_4_and_ask_below(tool):
    assert one(response(tool, confidence=0.4)).action == "auto"
    assert one(response(tool, confidence=0.35)).action == "card"


@pytest.mark.parametrize("confidence", [0.0, 0.05, 0.09])
def test_below_0_1_nothing_happens(confidence):
    d = one(response("list_events", confidence=confidence))
    assert d.action == "refuse" and d.reason == "low_confidence" and d.tool is None


def test_no_call_is_refused():
    assert one(response()).reason == "no_call"


def test_negation_is_refused_even_when_confident():
    d = one(response("add_event", confidence=0.95, validation={"negation": True}))
    assert d.action == "refuse" and d.reason == "negation"


def test_unknown_tools_are_refused():
    # e.g. a hallucinated delete tool: there is no path from chat to a delete
    d = one(response("delete_event", {"id": "e-7f3a"}, 0.99))
    assert d.action == "refuse" and d.reason == "unknown_tool"


def test_ungrounded_values_never_act_automatically():
    resp = response("add_note", {"text": "x"}, 0.95, validation={"ungrounded": ["add_note.text"]})
    d = one(resp)
    assert d.action == "card" and d.warnings == ["'text' was not in your sentence"]
    resp = response("list_events", {"range": "today"}, 0.95,
                    validation={"ungrounded": ["list_events.range"]})  # fmt: skip
    assert one(resp).action == "card"


def test_missing_confidence_means_ask():
    assert one(response("list_events", confidence=None)).action == "card"
    assert one(response("add_note", {"text": "x"}, confidence=None)).action == "card"


def test_several_calls_are_decided_separately_and_capped():
    calls = [
        {"name": "add_note", "arguments": {"text": "a"}},
        {"name": "log_expense", "arguments": {"amount": 5, "category": "other"}},
        {"name": "list_events", "arguments": {"range": "today"}},
        {"name": "add_note", "arguments": {"text": "fourth is dropped"}},
    ]
    ds = decide({"type": "call", "function_calls": calls, "confidence": 0.9}, POLICY)
    assert [(d.tool, d.action) for d in ds] == [
        ("add_note", "auto"),
        ("log_expense", "card"),
        ("list_events", "auto"),
    ]
