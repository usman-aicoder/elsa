from datetime import date

import pytest

from app.ai.periods import asked_period

TODAY = date(2026, 11, 1)


@pytest.mark.parametrize(
    "question, period",
    [
        ("total expenses from 30th october till 1st November", ("2026-10-30", "2026-11-01")),
        ("How much did I spend between Oct 22 and October 28?", ("2026-10-22", "2026-10-28")),
        ("spending from 1 Nov to 30 Oct", ("2026-10-30", "2026-11-01")),  # either order
        ("how much did I spend since 27 Oct", ("2026-10-27", "2026-11-01")),
        ("what did I spend yesterday", ("2026-10-31", "2026-10-31")),
        ("money spent in the last 7 days", ("2026-10-26", "2026-11-01")),
        ("how much on 2026-10-27", ("2026-10-27", "2026-10-27")),
        ("expenses on 30 December", ("2025-12-30", "2025-12-30")),  # not a future date
        ("expenses on 31 February", None),
        ("Expenses in october", ("2026-10-01", "2026-10-31")),
        ("how much did I spend in march 2026", ("2026-03-01", "2026-03-31")),
        ("what did I spend in december", ("2025-12-01", "2025-12-31")),  # not a future month
        ("can I spend more, may I?", None),  # "may" alone is a verb
        ("how much this month", None),  # the month total is already in the facts
        ("when is my dentist on 5 November", None),  # not about money
    ],
)
def test_asked_period(question, period):
    got = asked_period(question, TODAY)
    assert (tuple(d.isoformat() for d in got) if got else None) == period
