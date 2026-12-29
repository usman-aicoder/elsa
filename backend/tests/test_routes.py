"""Routes with SL: the sentences, home, calendar events as destinations, and the answers.
SL is a fake here: no network, every request recorded. Today is Friday 30 October 2026."""

import time
from datetime import datetime
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.ai import route_words
from tests.conftest import make_client
from tests.fake_http import FakeWorld

TZ = ZoneInfo("Europe/Stockholm")
NOW = datetime(2026, 10, 30, 8, 0, tzinfo=TZ)
STOPS = {
    "karlbergsvägen 3a": {"id": "street:karlberg", "name": "Stockholm, Karlbergsvägen 3A",
                          "coord": [59.3429, 18.0491]},
    "odenplan": {"id": "9091001000009117", "name": "Stockholm, Odenplan", "disassembledName":
                 "Odenplan", "coord": [59.3429, 18.0491]},
    "kungsträdgården": {"id": "9091001000009340", "name": "Stockholm, Kungsträdgården",
                        "coord": [59.3308, 18.0733]},
}  # fmt: skip


def point(name: str, t: str, kind: str, platform: str = "") -> dict:
    p = {"name": f"{name}, Stockholm", f"{kind}TimePlanned": t, f"{kind}TimeEstimated": t}
    if platform:
        p["properties"] = {"platformName": platform}
    return p


def leg(start, end, dep, arr, mode=None, line="", towards="", platform="") -> dict:
    """Times in UTC as SL sends them (Stockholm is UTC+1 on 30 October 2026)."""
    raw = {"origin": point(start, dep, "departure", platform),
           "destination": point(end, arr, "arrival"), "duration": 60}  # fmt: skip
    if mode is not None:
        raw["transportation"] = {
            "product": {"class": mode, "name": "x"},
            "disassembledName": line,
            "destination": {"name": towards},
        }
    return raw


def journey(*legs, changes=0) -> dict:
    return {"interchanges": changes, "legs": list(legs)}


METRO = journey(
    leg("Karlbergsvägen 3A", "Odenplan", "2026-10-30T07:41:00Z", "2026-10-30T07:44:00Z"),
    leg("Odenplan", "Odenplan", "2026-10-30T07:44:00Z", "2026-10-30T07:45:00Z"),
    leg("Odenplan", "T-Centralen", "2026-10-30T07:45:00Z", "2026-10-30T07:50:00Z", 2, "17",
        "Skarpnäck", "2"),
    leg("T-Centralen", "Kungsträdgården", "2026-10-30T07:55:00Z", "2026-10-30T07:56:00Z", 2, "10",
        "Kungsträdgården", "6"),
    changes=1,
)  # fmt: skip
TRAIN = journey(
    leg("Karlbergsvägen 3A", "Stockholm Odenplan", "2026-10-30T07:37:00Z", "2026-10-30T07:42:00Z"),
    leg("Stockholm Odenplan", "Stockholm City", "2026-10-30T07:42:00Z", "2026-10-30T07:45:00Z", 0,
        "41", "Södertälje centrum", "2"),
    leg("Stockholm City", "Kungsträdgården", "2026-10-30T07:46:00Z", "2026-10-30T07:51:00Z"),
)  # fmt: skip
LATE = journey(
    leg("Karlbergsvägen 3A", "Odenplan", "2026-10-30T07:55:00Z", "2026-10-30T07:58:00Z"),
    leg("Odenplan", "Kungsträdgården", "2026-10-30T07:58:00Z", "2026-10-30T08:09:00Z", 5, "4",
        "Radiohuset"),
)  # fmt: skip


class FakeSL(FakeWorld):
    def __init__(self):
        super().__init__()
        self.trips: list[dict] = []
        self.journeys = [METRO, TRAIN, LATE]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = urlparse(str(request.url))
        if "journeyplanner.integration.sl.se" not in url.netloc:
            return super().__call__(request)
        self.requests.append(request)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path.endswith("/stop-finder"):
            found = STOPS.get(q["name_sf"].casefold())
            places = (
                [{**found, "type": "stop", "isBest": True, "matchQuality": 1000}] if found else []
            )
            return httpx.Response(200, json={"locations": places})
        self.trips.append(q)
        return httpx.Response(200, json={"journeys": self.journeys})


@pytest.fixture
def world():
    return FakeSL()


@pytest.fixture
def api(world, data_dir):
    with make_client(world, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def ask(api, text):
    return api.post("/api/command", json={"text": text}).json()["items"][0]


def set_home(api, home="Karlbergsvägen 3A"):
    r = api.put("/api/settings/routes", json={"home": home})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize(
    ("text", "to", "origin", "when", "arrive", "mode"),
    [
        ("next bus to Odenplan", "Odenplan", "", "", False, "bus"),
        ("how do I get to the dentist?", "the dentist", "", "", False, ""),
        ("how can we get to Kungsträdgården by 9", "Kungsträdgården", "", "at 9", True, ""),
        ("route to T-Centralen from Odenplan at 8:30", "T-Centralen", "Odenplan", "at 8:30",
         False, ""),
        ("I need to be at Skansen tomorrow before 11", "Skansen", "", "tomorrow at 11", True, ""),
        ("directions to Slussen by metro", "Slussen", "", "", False, "metro"),
        ("how do we get home from Skansen at 18", "home", "Skansen", "at 18", False, ""),
        # the start first
        ("From rönninge to odenplan ?", "odenplan", "rönninge", "", False, ""),
        ("how do I get from Rönninge to Odenplan by 9", "Odenplan", "Rönninge", "at 9", True, ""),
        ("next bus from Rönninge to Odenplan", "Odenplan", "Rönninge", "", False, "bus"),
        ("trains from Rönninge to Stockholm City", "Stockholm City", "Rönninge", "", False,
         "train"),
    ],
)  # fmt: skip
def test_route_sentences_are_read_in_code(text, to, origin, when, arrive, mode):
    got = route_words.parse(text)
    assert got is not None
    assert (got.to, got.origin, got.when, got.arrive, got.mode) == (to, origin, when, arrive, mode)


@pytest.mark.parametrize(
    "text", ["what is next to the window", "remind me to go home at 5", "what is on next week",
             "add dinner at mum on Sunday", "from today to friday what is on",
             "remind me to call from home to say hi"],
)  # fmt: skip
def test_other_sentences_are_not_routes(text):
    assert route_words.parse(text) is None


def test_home_is_checked_with_sl_and_kept_in_preferences(api, data_dir):
    set_home(api)
    text = (data_dir / "preferences.md").read_text("utf-8")
    assert text.rstrip().endswith("## Home\n- Karlbergsvägen 3A")
    assert "## Expense categories" in text  # the rest is kept
    assert api.get("/api/settings/routes").json() == {"home": "Karlbergsvägen 3A"}
    set_home(api, "Odenplan")  # replaced, not added twice
    assert (data_dir / "preferences.md").read_text("utf-8").count("## Home") == 1
    bad = api.put("/api/settings/routes", json={"home": "Nowhere Street 99"})
    assert bad.status_code == 400 and "SL does not know" in bad.json()["detail"]


def test_without_a_start_it_asks_where_from(api):
    item = ask(api, "how do I get to Kungsträdgården")
    assert item["type"] == "refusal" and "Where from?" in item["message"]


def test_ways_from_home_with_their_steps_in_local_time(api, world):
    set_home(api)
    item = ask(api, "how do I get to Kungsträdgården")
    assert item["type"] == "result" and item["tool"] == "find_route"
    routes = item["routes"]
    assert routes["start"] == "Karlbergsvägen 3A" and routes["end"] == "Kungsträdgården"
    assert routes["asked"] == "leaving now"
    first = routes["options"][0]  # leaving soonest first
    assert first["depart"].startswith("2026-10-30T08:37") and first["minutes"] == 14
    assert first["summary"] == "🚶 5 min · 🚆 41 · 🚶 5 min"
    metro = routes["options"][1]
    assert [x["mode"] for x in metro["legs"]] == ["walk", "metro", "metro"]  # walks merged
    assert metro["legs"][1]["line"] == "17" and metro["legs"][1]["platform"] == "2"
    assert metro["leave_at"].startswith("2026-10-30T08:36")
    sent = world.trips[-1]
    assert sent["name_origin"] == "street:karlberg" and sent["name_destination"].endswith("9340")
    assert (sent["itd_time"], sent["itd_trip_date_time_dep_arr"]) == ("0800", "dep")  # now


def test_arrive_by_drops_a_trip_that_is_late(api, world):
    set_home(api)
    routes = ask(api, "how can we get to Kungsträdgården by 9")["routes"]
    sent = world.trips[-1]
    assert sent["itd_trip_date_time_dep_arr"] == "arr" and sent["itd_time"] == "0900"
    assert routes["asked"] == "arriving by 09:00 today"
    assert len(routes["options"]) == 2  # the 09:09 bus is too late


def test_a_calendar_event_gives_the_place_and_the_time(api, world):
    set_home(api)
    event = {"date": "2026-10-31", "all_day": False, "start": "09:00:00", "title": "Physio",
             "place": "Odenplan"}  # fmt: skip
    assert api.post("/api/calendar/events", json=event).status_code == 201
    routes = ask(api, "how do I get to the physio appointment?")["routes"]
    assert routes["event"] == "Physio (Odenplan)" and routes["end"] == "Odenplan"
    sent = world.trips[-1]
    assert sent["itd_date"] == "20261031" and sent["itd_time"] == "0900"
    assert sent["itd_trip_date_time_dep_arr"] == "arr"
    assert routes["asked"] == "arriving by 09:00 on Sat 31 Oct"


def test_a_trip_that_has_already_left_is_not_shown(api, world):
    set_home(api)
    gone = journey(leg("Karlbergsvägen 3A", "Odenplan", "2026-10-30T06:50:00Z",
                       "2026-10-30T06:58:00Z", 5, "4", "Radiohuset"))  # fmt: skip
    world.journeys = [gone, METRO]
    routes = ask(api, "how do I get to Kungsträdgården")["routes"]
    assert [o["depart"][11:16] for o in routes["options"]] == ["08:41"]


def test_asking_for_a_bus_keeps_the_bus_trips(api, world):
    set_home(api)
    routes = ask(api, "next bus to Kungsträdgården")["routes"]
    sent = world.trips[-1]
    assert sent["incl_mot_5"] == "true" and sent["calc_number_of_trips"] == "3"  # SL allows 3
    assert [o["legs"][-1]["line"] for o in routes["options"]] == ["4"] and routes["note"] is None


def test_a_mode_with_no_trip_says_so(api, world):
    set_home(api)
    world.journeys = [METRO]
    routes = ask(api, "next tram to Kungsträdgården")["routes"]
    assert routes["note"].startswith("No tram on these trips")


def test_a_shared_location_is_where_it_starts(api, world):
    commands = api.app.state.commands
    resp = api.portal.call(commands.handle, "next train to Kungsträdgården", True, (59.33, 18.06))
    assert resp.items[0].routes.start == "where you are"
    sent = world.trips[-1]
    assert sent["type_origin"] == "coord" and sent["name_origin"].startswith("18.060000:59.330000")


def test_in_telegram_a_way_is_picked_and_a_reminder_to_leave_is_one_tap(world, data_dir):
    from tests.test_telegram import CHAT, FakeTelegram, connect, deliver, say, tap

    class Both(FakeTelegram):
        def __init__(self):
            super().__init__()
            self.sl = FakeSL()

        def __call__(self, request):
            if "journeyplanner" in str(request.url):
                return self.sl(request)
            return super().__call__(request)

    both = Both()
    with make_client(both, data_dir=data_dir, clock=lambda: NOW) as api:
        connect(api)
        location = {"update_id": 3, "message": {
            "chat": {"id": CHAT, "type": "private"}, "date": int(time.time()),
            "location": {"latitude": 59.33, "longitude": 18.06}}}  # fmt: skip
        deliver(api, location)
        assert both.texts()[-1].startswith("📍 Got it.")
        say(api, "how do I get to Kungsträdgården")
        assert both.sl.trips[-1]["type_origin"] == "coord"  # from the shared location
        listed = both.sent[-1]
        assert listed["text"].startswith("🗺 To Kungsträdgården from where you are")
        first = listed["reply_markup"]["inline_keyboard"][0][0]
        assert first["text"] == "1) 08:37 → 08:51"
        tap(api, first["callback_data"])
        steps = both.sent[-1]
        assert steps["text"].startswith("08:37 → 08:51") and "train 41" in steps["text"]
        remind = steps["reply_markup"]["inline_keyboard"][0][0]
        assert remind["text"] == "⏰ Remind me at 08:32 to leave"
        tap(api, remind["callback_data"])
        assert both.texts()[-1].startswith("✓ Reminder set for 08:32")
        saved = (data_dir / "reminders.md").read_text("utf-8")
        assert "2026-10-30 08:32 | open | Leave for Kungsträdgården" in saved


def test_telegram_lists_the_ways_and_the_steps(api):
    from app.services import telegram_text as words
    from app.services.routes import Routes

    set_home(api)
    routes = Routes(**ask(api, "how do I get to Kungsträdgården")["routes"])
    text = words.routes_text(routes)
    assert text.startswith("🗺 To Kungsträdgården from Karlbergsvägen 3A, leaving now:")
    assert "1) 08:37 → 08:51  (14 min, direct)" in text
    steps = words.route_steps_text(routes, routes.options[1])
    assert "🚇 08:45 metro 17 towards Skarpnäck from Odenplan (platform 2) → T-Centralen 08:50" in (
        steps
    )
    assert steps.startswith("08:41 → 08:56")
