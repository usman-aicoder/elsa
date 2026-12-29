"""Tidying what Whistle heard (app.ai.spoken): number words to digits, hinted words in lower
case. Real Whistle output from the laptop test (VOICE.md §7) is among the cases."""

import pytest

from app.ai.spoken import numbers_to_digits, tidy


@pytest.mark.parametrize(
    ("heard", "tidied"),
    [
        # from the laptop test with Whistle
        (
            "I spent two hundred and forty kronor on groceries today.",
            "I spent 240 kronor on groceries today.",
        ),
        ("Remind Me Tomorrow at nine to call Sara.", "Remind me tomorrow at 9 to call Sara."),
        ("For Today Lunch Add fish and fries.", "For today lunch add fish and fries."),
        # times
        ("Remind me at nine thirty", "Remind me at 9:30"),
        ("Dinner at seven p.m.", "Dinner at 7 p.m."),
        ("Call Omar at eleven fifteen tomorrow", "Call Omar at 11:15 tomorrow"),
        # amounts and lengths
        ("five kronor", "5 kronor"),
        ("in two hours", "in 2 hours"),
        ("twenty five", "25"),
        ("twenty-five apples", "25 apples"),
        ("one thousand two hundred kronor", "1200 kronor"),
        ("I spent three thousand kronor", "I spent 3000 kronor"),
        # digits and words mixed, as heard through the browser
        ("I spent 200 and forty kronor on groceries", "I spent 240 kronor on groceries"),
        ("3000 and 500 kronor", "3500 kronor"),
        ("200 and 300 people", "200 and 300 people"),
        # words that are not numbers here stay as they are
        ("this one is for no one", "this one is for no one"),
        ("buy one thing", "buy one thing"),
        ("two three", "two three"),
        ("nine thirty", "nine thirty"),
        ("Is there Something Else for Dinner?", "Is there something else for dinner?"),
        ("Fortnight Notebook additional", "Fortnight Notebook additional"),
        ("remind me to buy milk. Remind Me later", "Remind me to buy milk. Remind me later"),
        ("  lots   of   space  ", "lots of space"),
        ("", ""),
    ],
)
def test_tidy(heard, tidied):
    assert tidy(heard) == tidied


def test_numbers_keep_punctuation_and_other_text():
    assert numbers_to_digits("At nine, then ten kronor; done.") == "At 9, then 10 kronor; done."
