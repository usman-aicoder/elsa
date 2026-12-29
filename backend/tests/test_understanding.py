"""The code around Needle: cleaning, taking back held-back calls, and plain read questions."""

import pytest

from app.ai.clean import for_needle
from app.ai.decision import Policy, decide
from app.ai.read_words import read_decisions
from app.ai.tools import to_elsa

CATEGORIES = ["groceries", "transport", "eating out", "home", "other"]
POLICY = Policy()


@pytest.mark.parametrize(
    ("said", "sent"),
    [
        ("Ok add chritmas dinner tomorrow at 7PM", "add chritmas dinner tomorrow at 7PM"),
        ("Hey Elsa, what's on today ?", "what's on today?"),
        ("please   remind me at 5pm", "remind me at 5pm"),
        ("ok", "ok"),
        ("Add dentist tomorrow at 9", "Add dentist tomorrow at 9"),
    ],
)
def test_filler_is_dropped_and_nothing_else(said, sent):
    assert for_needle(said) == sent


def held_back(name, arguments, confidence):
    return to_elsa(
        {
            "type": "call",
            "function_calls": [],
            "suppressed_calls": [{"name": name, "arguments": arguments}],
            "confidence": confidence,
            "validation": {"ungrounded": [], "negation": False},
        }
    )


def test_a_held_back_call_the_sentence_proves_is_shown_as_a_card():
    said = "add chritmas dinner tomorrow at 7PM, chicken sajji"
    response = held_back(
        "create_calendar_event",
        {
            "title": "Chritmas dinner",
            "start_time_human": "tomorrow at 7PM",
            "location": "chicken sajji",
        },
        0.0973,
    )
    [d] = decide(response, POLICY, said)
    assert (d.action, d.tool, d.reason) == ("card", "add_event", "rescued")
    assert d.args == {
        "title": "Chritmas dinner",
        "when": "tomorrow at 7PM",
        "place": "chicken sajji",
    }
    assert d.warnings  # the card says it was not sure
    assert decide(response, POLICY)[0].reason == "no_call"  # without the sentence: as before


@pytest.mark.parametrize(
    ("said", "name", "arguments", "confidence"),
    [
        ("hello", "list_events", {"range": "this week"}, 0.09),  # a choice the sentence never made
        ("how are you", "get_briefing", {"part": "weather"}, 0.12),
        (
            "add dinner tomorrow",
            "create_calendar_event",
            {"title": "Lunch", "start_time_human": "tomorrow"},
            0.09,
        ),
        ("spent 200 on petrol", "log_expense", {"amount": 250, "category": "transport"}, 0.2),
        ("what can you do", "web_search", {"query": "what can you do"}, 0.01),  # too unsure
    ],
)
def test_a_held_back_call_the_sentence_does_not_prove_is_still_refused(
    said, name, arguments, confidence
):
    [d] = decide(held_back(name, arguments, confidence), POLICY, said)
    assert d.action == "refuse"


def test_a_negated_request_is_never_taken_back():
    response = held_back("create_reminder", {"message": "call mom", "date_time_human": "at 5"}, 0.3)
    response["validation"]["negation"] = True
    assert decide(response, POLICY, "do not remind me to call mom at 5")[0].action == "refuse"


@pytest.mark.parametrize(
    ("said", "tool", "args"),
    [
        ("What is total expense today ?", "expense_summary", {"period": "today"}),
        ("how much did I spend on groceries this month", "expense_summary",
         {"period": "month", "category": "groceries"}),
        ("whats on this week", "list_events", {"range": "this week"}),
        ("Show me tomorrow", "list_events", {"range": "tomorrow"}),
        ("What is the weather like?", "get_briefing", {"part": "weather"}),
        ("What should I cook for dinner?", "get_briefing", {"part": "dinner"}),
        ("what is the news", "get_briefing", {"part": "news"}),
    ],
)  # fmt: skip
def test_plain_questions_are_read_in_code(said, tool, args):
    [d] = read_decisions(said, CATEGORIES)
    assert (d.action, d.tool, d.args) == ("auto", tool, args)


@pytest.mark.parametrize(
    "said",
    [
        "spent 200 on petrol",  # a write
        "add dinner tomorrow at 8",
        "Remind me to check the weather",
        "What's the weather like next week?",  # not today's
        "What did we have for dinner yesterday?",  # the past
        "Did I spend more on transport than on eating out this week",  # a comparison
        "what do I have on 5 November",  # a date
        "show my expenses",  # no period: Needle and Qwen decide
    ],
)
def test_everything_else_is_left_to_needle(said):
    assert read_decisions(said, CATEGORIES) is None


@pytest.mark.parametrize(
    ("said", "query"),
    [
        ("Google how long to boil an egg", "how long to boil an egg"),
        ("search the web for ICA opening hours?", "ICA opening hours"),
        ("look up train times to Uppsala", "train times to Uppsala"),
    ],
)
def test_a_search_request_is_a_card_with_the_exact_query(said, query):
    [d] = read_decisions(said, CATEGORIES)
    assert (d.action, d.tool, d.args) == ("card", "web_search", {"query": query})
