from datetime import datetime
from zoneinfo import ZoneInfo

from app.ai.context import build_context
from app.integrations.news import NewsItem, merge, parse_rss
from app.storage.store import DataStore
from tests.fake_http import rss

NOW = datetime(2026, 10, 30, 14, 5, tzinfo=ZoneInfo("Europe/Stockholm"))


def item(title: str, source: str = "A") -> NewsItem:
    return NewsItem(title=title, summary="", link="https://x", source=source)


def test_parse_rss_keeps_linked_items_with_summaries():
    items = parse_rss(rss("Storm", "Election"), "BBC World")
    assert [(i.title, i.summary, i.source) for i in items] == [
        ("Storm", "Summary of Storm.", "BBC World"),
        ("Election", "Summary of Election.", "BBC World"),
    ]
    assert items[0].published.isoformat() == "2026-10-30T06:00:00+00:00"


def test_merge_takes_turns_and_drops_repeated_titles():
    a = [item("One"), item("Two"), item("Three")]
    b = [item("one", "B"), item("Four", "B")]
    assert [i.title for i in merge([a, b], limit=4)] == ["One", "Two", "Four", "Three"]


def test_context_has_code_computed_facts(data_dir):
    text = build_context(DataStore(data_dir), NOW, "SEK")
    assert "Today is Friday 30 October 2026, time 14:05." in text
    assert "This week (26 Oct - 1 Nov): total 562.50 SEK" in text
    assert "groceries 329.50 SEK" in text
    assert "Last month, September (1 Sep - 30 Sep): total 199.00 SEK" in text
    assert "Next event: Fri 30 Oct 2026 (today), 18:30: Padel with Ali at Kungsholmen" in text
    assert "- Put out the recycling: every Friday at 07:30" in text
    assert "Sat 31 Oct 2026 (tomorrow), all day: Halloween" in text
    assert len(text) < 6000  # fits the 2048-token context with room for the answer


def test_every_gate_question_is_answerable_from_the_facts(data_dir):
    import yaml

    from scripts.run_chat_eval import QUESTIONS, check

    cases = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    assert len(cases) == 11
    for case in cases[:-1]:  # the last one is the trap: its answer is not in the data
        text = build_context(DataStore(data_dir), NOW, "SEK", question=case["question"])
        missing = [g for g in case["must"] if not any(a.casefold() in text.casefold() for a in g)]
        assert not missing, case["question"]
    assert check("You spent 741.80 SEK.", cases[0]) == []
    assert check("I don't have a flight in your data.", cases[-1]) == []
    assert check("Your flight departs at 9.", cases[-1]) != []


def test_dates_in_a_money_question_are_added_up_in_code(data_dir):
    from datetime import datetime

    now = datetime(2026, 11, 1, 12, 0)
    question = "tell me the total expenses from 30th october till 1st November"
    text = build_context(DataStore(data_dir), now, "SEK", question=question)
    # 30 Oct (49.00) and nothing on 31 Oct or 1 Nov: not November's total alone
    assert "- The dates asked about, 3 days (30 Oct - 1 Nov): total 49.00 SEK" in text
    assert "dates asked about" not in build_context(DataStore(data_dir), now, "SEK")


def test_a_bare_month_is_added_up_in_code(data_dir):
    text = build_context(DataStore(data_dir), NOW, "SEK", question="Expenses in september")
    assert "- The dates asked about, 30 days (1 Sep - 30 Sep): total 199.00 SEK" in text


def test_a_frontier_model_gets_every_month_and_more_rows(data_dir):
    small = build_context(DataStore(data_dir), NOW, "SEK")
    full = build_context(DataStore(data_dir), NOW, "SEK", full=True)
    assert "Every month with expenses" not in small
    assert "Every month with expenses (already added up):" in full
    assert "- September 2026 (1 Sep - 30 Sep): total 199.00 SEK" in full
    assert len(full) >= len(small)
