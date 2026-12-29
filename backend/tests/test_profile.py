from datetime import date
from decimal import Decimal

import pytest

from app.services.profile import budget_status, occasions_between, upcoming_dates
from app.storage.profile import Profile, parse_profile, render_profile
from tests.conftest import make_client, ollama_up
from tests.test_command_api import NOW

ANSWERS = {
    "family": [
        {"name": "Sara", "relation": "wife", "birthday": "1990-11-02"},
        {"name": "Adam", "relation": "son", "birthday": None},
    ],
    "monthly_budget": "15000",
    "important_dates": [
        {"label": "Wedding anniversary", "month": 11, "day": 20, "year": 2015},
        {"label": "Mum's birthday", "month": 2, "day": 29},
    ],
    "notes": ["We eat vegetarian on Mondays", "  Adam has football\non Tuesdays  "],
}


@pytest.fixture
def api(data_dir):
    with make_client(ollama_up, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def test_first_time_is_not_onboarded_and_saving_makes_it_so(api, data_dir):
    first = api.get("/api/profile").json()
    assert first["onboarded"] is False
    assert first["profile"] == {"family": [], "monthly_budget": None, "important_dates": [],
                                "notes": []}  # fmt: skip
    saved = api.put("/api/profile", json=ANSWERS).json()
    assert saved["onboarded"] is True
    assert saved["profile"]["notes"][1] == "Adam has football on Tuesdays"
    assert api.get("/api/profile").json() == saved
    text = (data_dir / "profile.md").read_text("utf-8")
    assert "- Sara | wife | 1990-11-02" in text
    assert "- 11-20 | Wedding anniversary | 2015" in text
    assert "- 15000.00" in text


def test_skipping_everything_still_finishes_onboarding(api):
    assert api.put("/api/profile", json={}).json()["onboarded"] is True


@pytest.mark.parametrize(
    "bad",
    [
        {"family": [{"name": "A | B"}]},
        {"family": [{"name": ""}]},
        {"monthly_budget": "-5"},
        {"important_dates": [{"label": "x", "month": 2, "day": 30}]},
        {"important_dates": [{"label": "x", "month": 13, "day": 1}]},
        {"notes": ["x" * 301]},
    ],
)
def test_bad_answers_are_rejected(api, data_dir, bad):
    assert api.put("/api/profile", json=bad).status_code == 422
    assert not (data_dir / "profile.md").exists()


def test_render_and_parse_round_trip():
    p = Profile.model_validate(ANSWERS)
    back, warnings = parse_profile(render_profile(p))
    assert back == p and warnings == []


def test_a_broken_line_is_a_warning_not_a_crash():
    p, warnings = parse_profile(
        "# Profile\n## Important dates\n- 13-45 | Nonsense\n- 05-01 | May Day\n"
    )
    assert [d.label for d in p.important_dates] == ["May Day"]
    assert warnings[0].line_no == 3


def test_upcoming_dates_include_birthdays_and_ages():
    p = Profile.model_validate(ANSWERS)
    up = upcoming_dates(p, date(2026, 10, 30))
    assert [(u.label, u.days, u.turns) for u in up] == [
        ("Sara's birthday", 3, 36),
        ("Wedding anniversary", 21, 11),
    ]
    feb = upcoming_dates(p, date(2027, 2, 1))
    assert ("Mum's birthday", date(2027, 2, 28)) in [(u.label, u.date) for u in feb]


def test_occasions_in_a_calendar_range():
    p = Profile.model_validate(ANSWERS)
    got = occasions_between(p, date(2026, 11, 1), date(2026, 11, 30))
    assert [(o.label, o.date.isoformat(), o.turns, o.kind) for o in got] == [
        ("Sara's birthday", "2026-11-02", 36, "birthday"),
        ("Wedding anniversary", "2026-11-20", 11, "date"),
    ]
    # a range across the new year, and 29 Feb on the 28th in a normal year
    got = occasions_between(p, date(2026, 12, 1), date(2027, 3, 1))
    assert [(o.label, o.date.isoformat()) for o in got] == [("Mum's birthday", "2027-02-28")]
    assert occasions_between(p, date(2014, 11, 1), date(2014, 11, 30))[0].label == (
        "Sara's birthday"  # the anniversary is not shown before the wedding year
    )


def test_calendar_dates_endpoint(api):
    api.put("/api/profile", json=ANSWERS)
    got = api.get("/api/calendar/dates?from=2026-11-01&to=2026-11-30").json()
    assert got[0] == {"label": "Sara's birthday", "date": "2026-11-02", "turns": 36,
                      "kind": "birthday"}  # fmt: skip
    assert api.get("/api/calendar/dates?from=2026-11-30&to=2026-11-01").status_code == 422


def test_budget_status():
    p = Profile(monthly_budget=Decimal("2000"))
    b = budget_status(p, Decimal("2544.80"))
    assert (b.left, b.percent) == (Decimal("-544.80"), 127)
    assert budget_status(Profile(), Decimal(1)) is None


def test_dashboard_and_qwen_facts_use_the_answers(api):
    api.put("/api/profile", json=ANSWERS)
    dash = api.get("/api/dashboard").json()
    assert dash["important_dates"][0] == {"label": "Sara's birthday", "date": "2026-11-02",
                                          "days": 3, "turns": 36,
                                          "category": "", "people": []}  # fmt: skip
    assert dash["budget"] == {"monthly": "15000.00", "spent": "2544.80", "left": "12455.20",
                              "percent": 17}  # fmt: skip
    facts = api.app.state.chat.context()
    assert "- Sara (wife), born 2 November 1990" in facts
    assert "- We eat vegetarian on Mondays" in facts
    assert "BUDGET: 15000.00 SEK per month; spent 2544.80 SEK (17%), 12455.20 SEK left" in facts
    assert "- Wedding anniversary: Fri 20 Nov 2026, in 21 days, 11 years" in facts


def test_reset_keeps_preferences_and_secrets(data_dir):
    from app.jobs.reset_data import reset
    from app.storage.store import DataStore

    (data_dir / "profile.md").write_text("# Profile\n")
    (data_dir / "secrets.json").write_text("{}")
    (data_dir / "cache").mkdir()
    (data_dir / "cache" / "briefing-2026-10-30.json").write_text("{}")
    prefs = (data_dir / "preferences.md").read_text("utf-8")
    reset(data_dir)
    store = DataStore(data_dir)
    assert store.calendar().items == store.expenses().items == store.notes().items == []
    assert store.reminders().items == []
    assert not (data_dir / "profile.md").exists()
    assert not (data_dir / "cache" / "briefing-2026-10-30.json").exists()
    assert (data_dir / "preferences.md").read_text("utf-8") == prefs
    assert (data_dir / "secrets.json").exists()
