"""Google Calendar and Gmail (Settings → Google), and meal events that fill the food plan.
Google itself is the fake below: no network, every request recorded."""

import base64
import hashlib
import json
import logging
from datetime import datetime
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

import httpx
import pytest

from tests.conftest import make_client
from tests.fake_http import FakeWorld

NOW = datetime(2026, 10, 30, 14, 5, tzinfo=ZoneInfo("Europe/Stockholm"))  # Friday
CLIENT_ID = "1234567890-abcdefghijklmnop.apps.googleusercontent.com"
SECRET = "GOCSPX-super-secret-value-123"
REFRESH = "1//refresh-token-abcdefghijklmnopqrstuvwxyz"
ACCESS = "ya29.access-token-abcdefghijklmnopqrstuvwxyz"
ALL = (
    "https://www.googleapis.com/auth/calendar.events https://www.googleapis.com/auth/gmail.readonly"
)


class FakeGoogle(FakeWorld):
    def __init__(self):
        super().__init__()
        self.offline = False
        self.token_error: str | None = None
        self.expires_in = 3600
        self.granted = ALL
        self.verifiers: list[str] = []
        self.inserted: list[dict] = []
        self.patched: list[tuple[str, dict]] = []
        self.deleted: list[str] = []
        self.revoked = False
        self.google_events = [
            {
                "id": "gev1",
                "summary": "Dentist",
                "location": "Odenplan\nStockholm",
                "start": {"dateTime": "2026-10-31T09:00:00+01:00"},
                "end": {"dateTime": "2026-10-31T09:45:00+01:00"},
            },
            {
                "id": "gev2",
                "summary": "Trip",
                "start": {"date": "2026-11-02"},
                "end": {"date": "2026-11-04"},
            },
            {
                "id": "gev3",
                "status": "cancelled",
                "summary": "Gone",
                "start": {"date": "2026-11-05"},
            },
        ]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if not any(h in url for h in ("googleapis.com", "accounts.google.com")):
            return super().__call__(request)
        self.requests.append(request)
        if self.offline:
            raise httpx.ConnectError("no internet", request=request)
        if url.endswith("/revoke"):
            self.revoked = True
            return httpx.Response(200, json={})
        if url.endswith("/token"):
            form = parse_qs(request.content.decode())
            if self.token_error:
                return httpx.Response(400, json={"error": self.token_error})
            if form["grant_type"] == ["authorization_code"]:
                self.verifiers.append(form["code_verifier"][0])
                body = {"access_token": ACCESS, "refresh_token": REFRESH, "scope": self.granted}
            else:
                body = {"access_token": ACCESS + "2"}
            return httpx.Response(200, json={**body, "expires_in": self.expires_in})
        if request.headers.get("authorization", "").removeprefix("Bearer ") not in (
            ACCESS,
            ACCESS + "2",
        ):
            return httpx.Response(401, json={"error": {"message": "Invalid Credentials"}})
        path = urlparse(url).path
        if path.endswith("/calendars/primary"):
            return httpx.Response(200, json={"id": "me@gmail.com"})
        if "/calendars/primary/events/" in path and request.method == "PATCH":
            self.patched.append((path.rsplit("/", 1)[1], json.loads(request.content)))
            return httpx.Response(200, json={})
        if "/calendars/primary/events/" in path and request.method == "DELETE":
            self.deleted.append(path.rsplit("/", 1)[1])
            return httpx.Response(204)
        if path.endswith("/calendars/primary/events") and request.method == "POST":
            body = json.loads(request.content)
            self.inserted.append(body)
            return httpx.Response(200, json={"id": f"made{len(self.inserted)}"})
        if path.endswith("/calendars/primary/events"):
            made = [
                {
                    "id": f"made{i + 1}",
                    "summary": b["summary"],
                    "start": b["start"],
                    "end": b["end"],
                }
                for i, b in enumerate(self.inserted)
            ]
            return httpx.Response(200, json={"items": [*self.google_events, *made]})
        if path.endswith("/labels/INBOX"):
            return httpx.Response(200, json={"messagesUnread": 12})
        if path.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": "m1"}, {"id": "m2"}]})
        if "/messages/" in path:
            n = path.rsplit("/", 1)[1]
            return httpx.Response(
                200,
                json={
                    "snippet": f"Hello from {n}   with   spaces",
                    "internalDate": "1793000000000",
                    "payload": {
                        "headers": [
                            {"name": "From", "value": f'"Sara {n}" <sara@example.com>'},
                            {"name": "Subject", "value": f"Lunch {n}?"},
                        ]
                    },
                },
            )
        return httpx.Response(404)


@pytest.fixture
def world():
    return FakeGoogle()


@pytest.fixture
def api(world, data_dir):
    with make_client(world, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def sign_in(api, world, features=("calendar", "gmail")) -> None:
    assert (
        api.put(
            "/api/settings/google/client", json={"client_id": CLIENT_ID, "client_secret": SECRET}
        ).status_code
        == 200
    )
    url = api.post(
        "/api/settings/google/connect", json={f: f in features for f in ("calendar", "gmail")}
    ).json()["auth_url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    pasted = f"http://localhost:8080/?state={state}&code=4%2Fabc&scope=x"
    r = api.post("/api/settings/google/finish", json={"url": pasted})
    assert r.status_code == 200, r.text


def run(api, coro_fn, *args):
    return api.portal.call(coro_fn, *args)


def calendar(api, start="2026-10-30", end="2026-11-10"):
    return api.get(f"/api/calendar?from={start}&to={end}").json()


def test_the_sign_in_link_asks_for_the_right_things(api):
    api.put("/api/settings/google/client", json={"client_id": CLIENT_ID, "client_secret": SECRET})
    url = api.post("/api/settings/google/connect", json={"calendar": True, "gmail": False}).json()[
        "auth_url"
    ]
    q = parse_qs(urlparse(url).query)
    assert q["client_id"] == [CLIENT_ID] and q["code_challenge_method"] == ["S256"]
    assert q["scope"] == ["https://www.googleapis.com/auth/calendar.events"]  # no Gmail asked for
    assert q["redirect_uri"] == ["http://localhost:8080/"] and q["access_type"] == ["offline"]


def test_signing_in_stores_a_lasting_login_and_copies_google_events(api, world):
    sign_in(api, world)
    s = api.get("/api/settings/google").json()
    assert s["connected"] and s["email"] == "me@gmail.com" and s["calendar"] and s["gmail"]
    assert (
        s["google_events"] == 3
    )  # Dentist, and the two days of the trip; the cancelled one is out
    # PKCE: what Google got back matches the challenge in the link
    assert world.verifiers and len(world.verifiers[0]) >= 43
    events = calendar(api)
    by_title = {e["title"]: e for e in events}
    assert by_title["Dentist"]["source"] == "google" and by_title["Dentist"]["start"] == "09:00:00"
    assert by_title["Dentist"]["place"] == "Odenplan"
    assert [e["date"] for e in events if e["title"] == "Trip"] == ["2026-11-02", "2026-11-03"]
    assert "Gone" not in by_title


def test_the_challenge_is_the_hash_of_the_verifier(api, world):
    api.put("/api/settings/google/client", json={"client_id": CLIENT_ID, "client_secret": SECRET})
    url = api.post("/api/settings/google/connect", json={}).json()["auth_url"]
    challenge = parse_qs(urlparse(url).query)["code_challenge"][0]
    state = parse_qs(urlparse(url).query)["state"][0]
    api.post(
        "/api/settings/google/finish", json={"url": f"http://localhost:8080/?state={state}&code=c"}
    )
    digest = hashlib.sha256(world.verifiers[0].encode()).digest()
    assert base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == challenge


@pytest.mark.parametrize(
    ("pasted", "words"),
    [
        ("http://localhost:8080/?error=access_denied", "cancelled"),
        ("http://localhost:8080/", "no sign-in code"),
        ("http://localhost:8080/?state=wrong&code=c", "expired or was not started"),
    ],
)
def test_a_bad_paste_is_explained(api, pasted, words):
    api.put("/api/settings/google/client", json={"client_id": CLIENT_ID, "client_secret": SECRET})
    api.post("/api/settings/google/connect", json={})
    r = api.post("/api/settings/google/finish", json={"url": pasted})
    assert r.status_code in (400, 403) and words in r.json()["detail"]
    assert not api.get("/api/settings/google").json()["connected"]


def test_a_client_id_that_is_not_one_is_refused(api):
    r = api.put(
        "/api/settings/google/client",
        json={"client_id": "not-a-client-id-at-all", "client_secret": SECRET},
    )
    assert r.status_code == 400 and "client ID" in r.json()["detail"]


def test_nothing_secret_is_ever_returned_or_logged(api, world, caplog):
    caplog.set_level(logging.DEBUG)
    sign_in(api, world)
    run(api, api.app.state.google.sync, True)
    texts = [api.get(p).text for p in ("/api/settings/google", "/api/mail", "/api/calendar")]
    everything = " ".join(texts) + caplog.text
    for secret in (SECRET, REFRESH, ACCESS, "4%2Fabc"):
        assert secret not in everything
    assert api.get("/api/settings/google").json()["client_id_tail"] == CLIENT_ID[-4:]


def test_an_event_added_in_elsa_goes_to_google_once_and_is_not_imported_twice(api, world):
    sign_in(api, world)
    r = api.post(
        "/api/calendar/events",
        json={
            "date": "2026-11-03",
            "all_day": False,
            "start": "10:30:00",
            "title": "Parent meeting",
            "place": "School",
        },
    )
    assert r.status_code == 201
    assert api.get("/api/settings/google").json()["waiting_to_add"] == 1
    run(api, api.app.state.google.tick)
    run(api, api.app.state.google.tick)  # a second minute must not add it again
    assert len(world.inserted) == 1
    sent = world.inserted[0]
    assert sent["summary"] == "Parent meeting" and sent["location"] == "School"
    assert sent["start"] == {"dateTime": "2026-11-03T10:30:00", "timeZone": "Europe/Stockholm"}
    assert sent["end"]["dateTime"] == "2026-11-03T11:30:00"  # no end given: an hour
    run(api, api.app.state.google.sync, True)  # Google now lists it, with the id it gave
    mine = [e for e in calendar(api) if e["title"] == "Parent meeting"]
    assert [e["source"] for e in mine] == ["calendar"]  # only my own copy
    assert api.get("/api/settings/google").json()["waiting_to_add"] == 0


def test_without_the_calendar_feature_nothing_is_added_to_google(api, world):
    sign_in(api, world, features=("gmail",))
    api.post("/api/calendar/events", json={"date": "2026-11-03", "all_day": True, "title": "Trip"})
    run(api, api.app.state.google.tick)
    assert world.inserted == [] and api.get("/api/settings/google").json()["waiting_to_add"] == 0


def test_mail_is_a_count_and_the_newest_unread(api, world):
    sign_in(api, world)
    mail = api.get("/api/mail").json()
    assert mail["connected"] and mail["unread"] == 12
    assert mail["items"][0]["sender"] == "Sara m1" and mail["items"][0]["subject"] == "Lunch m1?"
    assert mail["items"][0]["snippet"] == "Hello from m1 with spaces"


def test_asking_about_mail_in_chat_reads_the_copy(api, world):
    sign_in(api, world)
    item = api.post("/api/command", json={"text": "Any new emails?"}).json()["items"][0]
    assert (
        item["type"] == "result" and item["tool"] == "check_mail" and item["mail"]["unread"] == 12
    )


def test_mail_in_chat_without_gmail_says_how_to_connect(api, world):
    item = api.post("/api/command", json={"text": "any new emails?"}).json()["items"][0]
    assert item["type"] == "result" and "Settings" in item["message"]


def test_an_expiring_login_is_renewed_quietly(api, world):
    world.expires_in = 30  # already inside the renewal margin
    sign_in(api, world)
    run(api, api.app.state.google.sync, True)
    grants = [r for r in world.requests if str(r.url).endswith("/token")]
    assert len(grants) >= 2 and "refresh_token" in grants[-1].content.decode()
    assert api.get("/api/settings/google").json()["error"] is None


def test_when_google_is_unreachable_the_last_copy_stays(api, world):
    sign_in(api, world)
    world.offline = True
    run(api, api.app.state.google.sync, True)
    assert "Could not reach Google" in api.get("/api/settings/google").json()["error"]
    assert any(e["title"] == "Dentist" for e in calendar(api))


def test_a_revoked_login_asks_to_connect_again(api, world):
    sign_in(api, world)
    world.token_error = "invalid_grant"
    world.expires_in = 3600
    api.app.state.google.api.save_tokens({**api.app.state.google.api.tokens(), "expires_at": 0})
    run(api, api.app.state.google.sync, True)
    assert "Connect Google again" in api.get("/api/settings/google").json()["error"]


def test_disconnecting_removes_the_login_the_copies_and_the_events(api, world):
    sign_in(api, world)
    assert api.delete("/api/settings/google").status_code == 204
    s = api.get("/api/settings/google").json()
    assert not s["connected"] and s["client_set"] and s["google_events"] == 0
    assert world.revoked
    assert all(e["source"] != "google" for e in calendar(api))
    assert api.get("/api/mail").json()["connected"] is False
    assert api.delete("/api/settings/google/client").status_code == 204
    assert not api.get("/api/settings/google").json()["client_set"]


# --- meal events fill the food plan -------------------------------------------------------


def dinner_on(api, day):
    week = api.get(f"/api/food?week={day}").json()["week"]["days"]
    return next(d for d in week if d["date"] == day)["dinner"], {
        f["id"]: f["name"] for f in api.get("/api/food").json()["foods"]
    }


def test_a_dinner_event_also_becomes_that_days_dinner(api):
    api.get("/api/food")  # the plan for the week exists
    r = api.post(
        "/api/calendar/events",
        json={
            "date": "2026-11-02",
            "all_day": False,
            "start": "19:00:00",
            "title": "Christmas dinner",
            "place": "chicken sajji",
        },
    )
    assert r.status_code == 201
    slot, names = dinner_on(api, "2026-11-02")
    assert names[slot] == "Christmas dinner"


def test_other_events_and_a_bare_meal_word_leave_the_plan_alone(api):
    api.get("/api/food")
    before = dinner_on(api, "2026-11-02")[0]
    for title in ("Dentist", "Dinner"):
        api.post(
            "/api/calendar/events", json={"date": "2026-11-02", "all_day": True, "title": title}
        )
    assert dinner_on(api, "2026-11-02")[0] == before


def test_a_dinner_event_for_today_is_todays_dinner_in_the_plan(api):
    api.get("/api/food")
    api.post(
        "/api/calendar/events",
        json={
            "date": "2026-10-30",
            "all_day": False,
            "start": "19:00:00",
            "title": "Dinner with Sara",
        },
    )
    plan = api.get("/api/food").json()["week"]["days"]
    today = next(d for d in plan if d["date"] == "2026-10-30")
    names = {f["id"]: f["name"] for f in api.get("/api/food").json()["foods"]}
    assert names[today["dinner"]] == "Dinner with Sara"


# --- the calendar is the same in both places ---------------------------------------------------


def minute(api):
    run(api, api.app.state.google.tick)


def test_a_reminder_goes_to_google_as_an_event_with_a_popup(api, world):
    sign_in(api, world)
    api.post("/api/reminders", json={"kind": "once", "date": "2026-11-03", "time": "09:00:00",
                                     "text": "Call the school"})  # fmt: skip
    api.post("/api/reminders", json={"kind": "weekly", "weekday": 2, "time": "07:30:00",
                                     "text": "Bins"})  # fmt: skip
    minute(api)
    once, weekly = world.inserted
    assert once["summary"] == "⏰ Call the school"
    assert once["start"]["dateTime"] == "2026-11-03T09:00:00"
    assert once["end"]["dateTime"] == "2026-11-03T09:15:00"
    assert once["reminders"]["overrides"] == [{"method": "popup", "minutes": 0}]
    assert weekly["recurrence"] == ["RRULE:FREQ=WEEKLY;BYDAY=WE"]
    assert weekly["start"]["dateTime"].startswith("2026-11-04T07:30")  # the next Wednesday
    run(api, api.app.state.google.sync, True)  # Google lists its copies: not imported back
    assert [e for e in calendar(api) if e["source"] == "google" and "Bins" in e["title"]] == []


def test_changing_or_deleting_in_elsa_changes_google_too(api, world):
    sign_in(api, world)
    meeting = {"all_day": False, "title": "Parent meeting"}
    made = api.post("/api/calendar/events", json={**meeting, "date": "2026-11-03",
                                                   "start": "10:30:00"})  # fmt: skip
    entry = made.json()["id"]
    minute(api)
    api.put(f"/api/calendar/events/{entry}", json={**meeting, "date": "2026-11-04",
                                                    "start": "11:00:00"})  # fmt: skip
    minute(api)
    (gid, body) = world.patched[0]
    assert gid == "made1" and body["start"]["dateTime"] == "2026-11-04T11:00:00"
    assert api.delete(f"/api/calendar/events/{entry}").status_code == 204
    minute(api)
    assert world.deleted == ["made1"]


def test_an_event_changed_before_it_was_sent_is_sent_once_with_the_new_values(api, world):
    sign_in(api, world)
    made = api.post("/api/calendar/events", json={"date": "2026-11-03", "all_day": True,
                                                   "title": "Trip"})  # fmt: skip
    entry = made.json()["id"]
    api.put(f"/api/calendar/events/{entry}", json={"date": "2026-11-05", "all_day": True,
                                                    "title": "Trip"})  # fmt: skip
    minute(api)
    assert len(world.inserted) == 1 and world.inserted[0]["start"] == {"date": "2026-11-05"}
    api.post("/api/calendar/events", json={"date": "2026-11-06", "all_day": True, "title": "Nope"})
    entry = api.get("/api/calendar?from=2026-11-06&to=2026-11-06").json()[0]["id"]
    api.delete(f"/api/calendar/events/{entry}")  # never reached Google: nothing to take back
    minute(api)
    assert len(world.inserted) == 1 and world.deleted == []


def test_an_event_that_came_from_google_can_be_moved_and_deleted_from_chat(api, world):
    world.google_events.append({"id": "gev4", "summary": "Piano lesson",
                                "start": {"dateTime": "2026-11-06T14:00:00+01:00"},
                                "end": {"dateTime": "2026-11-06T15:00:00+01:00"}})  # fmt: skip
    sign_in(api, world)
    body = api.post("/api/command", json={"text": "move the piano lesson to 16:00"}).json()
    (card,) = body["items"]
    assert card["tool"] == "edit_item" and card["event"]["start"] == "16:00:00"
    done = api.post("/api/command/confirm", json={"command_id": body["id"], "tool": "edit_item",
                                                   "event": card["event"]}).json()  # fmt: skip
    assert "Piano lesson" in done["message"]
    piano = [e for e in calendar(api, "2026-11-06", "2026-11-06") if e["title"] == "Piano lesson"]
    assert piano[0]["start"] == "16:00:00"  # already in Elsa's copy
    minute(api)
    gid, patch = world.patched[0]
    assert gid == "gev4" and patch["start"]["dateTime"] == "2026-11-06T16:00:00"
    assert "source" not in patch  # Google's own event is not stamped as Elsa's

    body = api.post("/api/command", json={"text": "delete the piano lesson event"}).json()
    (card,) = body["items"]
    api.post("/api/command/confirm", json={"command_id": body["id"], "tool": "delete_item",
                                           "read_args": card["read_args"]})  # fmt: skip
    minute(api)
    assert world.deleted == ["gev4"]
    assert [
        e for e in calendar(api, "2026-11-06", "2026-11-06") if e["title"] == "Piano lesson"
    ] == []


def test_a_repeating_or_several_day_google_event_is_changed_in_google(api, world):
    at = "2026-11-06T18:00:00+01:00"
    world.google_events.append({"id": "gev5_20261106", "recurringEventId": "gev5",
                                "summary": "Choir", "start": {"dateTime": at},
                                "end": {"dateTime": "2026-11-06T19:00:00+01:00"}})  # fmt: skip
    sign_in(api, world)
    (item,) = api.post("/api/command", json={"text": "delete the choir event"}).json()["items"]
    assert item["type"] == "refusal" and "repeating Google event" in item["message"]
    (item,) = api.post("/api/command", json={"text": "delete the trip event on monday"}).json()[
        "items"
    ]
    assert item["type"] == "refusal" and "several days" in item["message"]


def test_sending_what_is_only_in_elsa_to_google_is_a_button_not_automatic(api, world, data_dir):
    sign_in(api, world)
    minute(api)
    assert world.inserted == []  # signing in sends nothing by itself
    out = api.post("/api/settings/google/send-upcoming").json()
    # the sample data: events from today on, and the open reminders
    assert out["queued"] >= 5
    titles = [b["summary"] for b in world.inserted]
    assert "⏰ Plan the week" in titles and "Dentist" in titles
    again = api.post("/api/settings/google/send-upcoming").json()
    assert again["queued"] == 0  # nothing is sent twice
