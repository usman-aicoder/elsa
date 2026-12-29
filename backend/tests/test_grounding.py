import pytest

from app.ai.decision import Decision
from app.ai.grounding import ground

CATEGORIES = ["groceries", "transport", "eating out"]


def one(tool: str, args: dict, sentence: str, action: str = "card") -> dict:
    (d,) = ground([Decision(action, tool, args, 0.5, "ok")], sentence, CATEGORIES)
    return d.args


@pytest.mark.parametrize(
    ("sentence", "when", "expected"),
    [
        ("Remind me every Monday at 7:30 to put out the recycling", "Monday at 7:30",
         "every Monday at 7:30"),
        ("remind me each day at 8 to stretch", "day at 8", "each day at 8"),
        ("Remind me every day at 8", "every day at 8", "every day at 8"),
        ("Remind me tomorrow at 8 to call the plumber", "tomorrow at 8", "tomorrow at 8"),
    ],
)  # fmt: skip
def test_repeat_words_are_put_back(sentence, when, expected):
    assert one("add_reminder", {"text": "x", "when": when}, sentence)["when"] == expected


def test_leading_article_is_put_back_only_when_it_is_in_the_sentence():
    args = one(
        "add_event",
        {"title": "parent meeting", "when": "next Thursday at 5pm", "place": "school"},
        "I have a parent meeting next Thursday at 5pm at the school",
    )
    assert args == {"title": "parent meeting", "when": "next Thursday at 5pm",
                    "place": "the school"}  # fmt: skip
    note = one("add_note", {"text": "plumber comes Friday at 10"},
               "Note that the plumber comes Friday at 10")  # fmt: skip
    assert note["text"] == "the plumber comes Friday at 10"
    assert one("add_note", {"text": "dentist"}, "Add dentist tomorrow")["text"] == "dentist"


def test_named_category_fills_a_missing_summary_category():
    sentence = "How much did I spend on groceries this week?"
    assert one("expense_summary", {"period": "week"}, sentence)["category"] == "groceries"
    assert "category" not in one("expense_summary", {"period": "month"}, "How much this month?")
    both = "groceries or transport this week?"
    assert "category" not in one("expense_summary", {"period": "week"}, both)


def test_refusals_are_left_alone():
    (d,) = ground([Decision("refuse", None, {}, 0.05, "low_confidence")], "every x", CATEGORIES)
    assert d.args == {}
