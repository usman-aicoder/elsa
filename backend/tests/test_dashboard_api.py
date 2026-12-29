import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from tests.conftest import make_client, ollama_up
from tests.test_weather import OPEN_METEO

NOW = datetime(2026, 10, 30, 7, 45, tzinfo=ZoneInfo("Europe/Stockholm"))


def open_meteo_or_ollama(request):
    if "open-meteo" in request.url.host:
        import httpx

        return httpx.Response(200, json=OPEN_METEO)
    return ollama_up(request)


@pytest.fixture
def api(data_dir):
    with make_client(open_meteo_or_ollama, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def test_dashboard_from_sample_data(api):
    body = api.get("/api/dashboard").json()
    assert body["today"]["date"] == "2026-10-30"
    assert body["today"]["weekday"] == "Friday"
    assert (body["today"]["week_start"], body["today"]["week_end"]) == ("2026-10-26", "2026-11-01")
    assert [r["id"] for r in body["reminders"]] == ["r-9e01", "r-56ef", "r-12ab"]
    assert len(body["week"]) == 7
    assert [e["title"] for e in body["week"][4]["events"]] == ["Dentist", "Padel with Ali"]
    assert [e["id"] for e in body["upcoming"]] == ["e-91bc", "e-3b8f", "e-c0de", "e-44f1"]
    assert body["money"]["week"]["total"] == "562.50"
    assert body["money"]["month"]["total"] == "2544.80"
    assert body["weather"] is None  # no job has run yet
    assert body["warnings"] == []


def test_dashboard_shows_weather_after_refresh(api):
    asyncio.run(api.app.state.weather.refresh(NOW))
    body = api.get("/api/dashboard").json()
    assert body["weather"]["current"]["temperature_c"] == 6.4
    assert api.get("/api/weather").json()["daily"][0]["max_c"] == 8.1


def test_bad_line_is_reported_not_dropped(api, data_dir):
    with (data_dir / "calendar.md").open("a", encoding="utf-8") as f:
        f.write("- e-9999 | 2026-02-30 | all-day | Impossible date |\n")
    body = api.get("/api/dashboard").json()
    assert len(body["warnings"]) == 1
    warning = body["warnings"][0]
    assert warning["file"] == "calendar.md" and "bad date" in warning["reason"]
    assert "Impossible date" in warning["text"]
    assert len(body["upcoming"]) == 4  # the good lines still show


def test_file_change_is_picked_up(api, data_dir):
    assert len(api.get("/api/reminders/today").json()) == 3
    (data_dir / "reminders.md").write_text("# Reminders\n", encoding="utf-8")
    assert api.get("/api/reminders/today").json() == []


def test_empty_data_folder(tmp_path):
    with make_client(ollama_up, data_dir=tmp_path / "missing", clock=lambda: NOW) as c:
        body = c.get("/api/dashboard").json()
    assert body["reminders"] == [] and body["upcoming"] == []
    assert all(day["events"] == [] for day in body["week"])
    assert body["money"]["week"]["total"] == "0"


def test_calendar_range(api):
    default = api.get("/api/calendar").json()
    mine = [e for e in default if e["source"] != "reminder"]
    assert {e["date"] for e in mine} == {"2026-10-28", "2026-10-30", "2026-10-31"}
    assert any(e["source"] == "reminder" and e["title"].startswith("⏰ ") for e in default)
    november = api.get("/api/calendar", params={"from": "2026-11-01", "to": "2026-11-30"}).json()
    assert [e["id"] for e in november if e["source"] != "reminder"] == [
        "e-91bc",
        "e-3b8f",
        "e-c0de",
        "e-44f1",
    ]


def test_calendar_rejects_bad_ranges(api):
    assert (
        api.get("/api/calendar", params={"from": "2026-11-02", "to": "2026-11-01"}).status_code
        == 422
    )
    assert (
        api.get("/api/calendar", params={"from": "2026-01-01", "to": "2027-06-01"}).status_code
        == 422
    )
    assert api.get("/api/calendar", params={"from": "not-a-date"}).status_code == 422
