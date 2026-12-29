"""Gmail from chat: one email opened when asked for, and drafts (saved in Gmail, never sent).
Google is a fake: no network, every request recorded."""

import base64
import json
from email import message_from_bytes
from email.policy import default
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.ai import mail_words
from tests.conftest import make_client
from tests.test_google import ALL, NOW, FakeGoogle, run, sign_in

COMPOSE = "https://www.googleapis.com/auth/gmail.compose"


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


class FakeGmail(FakeGoogle):
    def __init__(self):
        super().__init__()
        self.granted = f"{ALL} {COMPOSE}"
        self.drafts: list[dict] = []
        self.queries: list[str] = []
        self.html_only = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = urlparse(str(request.url))
        if "gmail.googleapis.com" not in url.netloc:
            return super().__call__(request)
        if request.headers.get("authorization", "") == "":
            return super().__call__(request)
        self.requests.append(request)
        path, query = url.path, parse_qs(url.query)
        if path.endswith("/drafts") and request.method == "POST":
            self.drafts.append(json.loads(request.content))
            return httpx.Response(200, json={"id": f"d{len(self.drafts)}"})
        if path.endswith("/messages") and "q" in query:
            q = query["q"][0]
            self.queries.append(q)
            if "nobody" in q.casefold():
                return httpx.Response(200, json={})
            return httpx.Response(200, json={"messages": [{"id": "j1"}]})
        if path.endswith("/messages/j1"):
            headers = [
                {"name": "From", "value": "Lina Berg <lina@example.com>"},
                {"name": "To", "value": "Me <me@gmail.com>"},
                {"name": "Subject", "value": "School trip"},
                {"name": "Message-ID", "value": "<abc123@mail.example.com>"},
            ]
            text = "Hi!\n\nThe school trip is on Friday at 08:30.\nBring a lunch box.\n\nLina"
            body = (
                {"mimeType": "text/html",
                 "body": {"data": _b64(f"<p>{text.replace(chr(10), '<br>')}</p><style>x{{}}"
                                       "</style>")}}
                if self.html_only else
                {"mimeType": "multipart/alternative", "parts": [
                    {"mimeType": "text/plain", "body": {"data": _b64(text)}},
                    {"mimeType": "text/html", "body": {"data": _b64("<p>html</p>")}},
                ]}
            )  # fmt: skip
            return httpx.Response(200, json={
                "id": "j1", "threadId": "t1", "internalDate": "1793000000000",
                "snippet": "The school trip is on Friday",
                "payload": {"headers": headers, **body},
            })  # fmt: skip
        return super().__call__(request)


@pytest.fixture
def world():
    return FakeGmail()


@pytest.fixture
def api(world, data_dir):
    with make_client(world, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def connect(api, world, drafts=True):
    sign_in(api, world)
    if drafts:  # the tokens say which permissions were given
        tokens = api.app.state.google.api.tokens()
        tokens["features"] = ["calendar", "gmail", "drafts"]
        api.app.state.google.api.save_tokens(tokens)


def ask(api, text):
    return api.post("/api/command", json={"text": text}).json()


def raw_of(draft: dict):
    raw = draft["message"]["raw"]
    return message_from_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)),
                              policy=default)  # fmt: skip


@pytest.mark.parametrize(
    ("text", "op", "who", "about", "message"),
    [
        ("read the email from Lina", "read", "Lina", "", ""),
        ("what did Skatteverket send me?", "read", "Skatteverket", "", ""),
        ("open my latest email about the school", "read", "", "the school", ""),
        ("read Lina's email", "read", "Lina", "", ""),
        ("draft an email to Lina saying I'll be late", "draft", "Lina", "", "I'll be late"),
        ("email sara@example.com about the meeting", "draft", "sara@example.com",
         "the meeting", ""),
        ("can you write an email to my boss telling him that I am sick today", "draft",
         "my boss", "", "I am sick today"),
        ("Write email to lina: Hi, can we meet?", "draft", "lina", "", "Hi, can we meet?"),
        ("send an email to Ali and say I will come at 5", "draft", "Ali", "", "I will come at 5"),
    ],
)  # fmt: skip
def test_mail_sentences_are_read_in_code(text, op, who, about, message):
    got = mail_words.parse(text)
    assert got is not None and (got.op, got.who, got.about, got.message) == (
        op, who, about, message
    )  # fmt: skip


@pytest.mark.parametrize(
    "text",
    ["any new emails?", "remind me to email Sara tomorrow", "add a note to email the school",
     "how many emails do I have"],
)  # fmt: skip
def test_other_mail_words_are_left_alone(text):
    assert mail_words.parse(text) is None


def test_reading_one_email_from_someone(api, world):
    connect(api, world, drafts=False)
    item = ask(api, "read the email from Lina")["items"][0]
    assert item["type"] == "result" and item["tool"] == "read_mail"
    email = item["email"]
    assert email["sender"] == "Lina Berg" and email["address"] == "lina@example.com"
    assert email["subject"] == "School trip" and "Friday at 08:30" in email["text"]
    assert "from:(Lina) -in:sent -in:drafts" in world.queries


def test_an_html_email_is_shown_as_text(api, world):
    world.html_only = True
    connect(api, world, drafts=False)
    email = ask(api, "read my latest email")["items"][0]["email"]
    assert "Friday at 08:30" in email["text"] and "<" not in email["text"]
    assert "x{}" not in email["text"]  # the style is not text
    assert world.queries[-1].startswith("in:inbox")


def test_no_such_email_says_so(api, world):
    connect(api, world, drafts=False)
    item = ask(api, "read the email from Nobody")["items"][0]
    assert item["type"] == "refusal" and item["message"] == "I found no email from Nobody."


def test_without_gmail_reading_asks_to_connect(api):
    item = ask(api, "read the email from Lina")["items"][0]
    assert item["type"] == "refusal" and "Connect it in Settings" in item["message"]


def test_drafting_needs_the_drafts_permission(api, world):
    connect(api, world, drafts=False)
    item = ask(api, "draft an email to Lina saying I'll be late")["items"][0]
    assert item["type"] == "refusal" and "Gmail drafts" in item["message"]
    assert world.drafts == []


def test_the_connect_link_asks_for_drafts_only_when_ticked(api):
    from tests.test_google import CLIENT_ID, SECRET

    api.put("/api/settings/google/client", json={"client_id": CLIENT_ID, "client_secret": SECRET})
    url = api.post(
        "/api/settings/google/connect", json={"calendar": False, "gmail": True, "drafts": True}
    ).json()["auth_url"]
    scopes = parse_qs(urlparse(url).query)["scope"][0].split()
    assert COMPOSE in scopes
    url = api.post("/api/settings/google/connect", json={"gmail": True}).json()["auth_url"]
    assert COMPOSE not in parse_qs(urlparse(url).query)["scope"][0]


def test_a_draft_is_a_card_and_yes_saves_it_in_drafts_never_sends(api, world):
    connect(api, world)
    world.answers = ["Hi Lina,\n\nI'm running late today, sorry!\n\nBest regards"]
    resp = ask(api, "draft an email to Lina saying I'll be late")
    card = resp["items"][0]
    assert card["type"] == "card" and card["tool"] == "draft_mail"
    draft = card["mail_draft"]
    assert draft["to"] == "lina@example.com" and draft["name"] == "Lina Berg"
    assert draft["subject"] == "I'll be late" and "running late" in draft["body"]
    assert draft["written_by"] == "qwen"
    assert world.drafts == []  # nothing yet: only the card
    body = {
        "command_id": resp["id"],
        "tool": "draft_mail",
        "mail_draft": {"to": draft["to"], "subject": "Late today", "body": draft["body"]},
    }
    saved = api.post("/api/command/confirm", json=body).json()  # fmt: skip
    assert saved["type"] == "saved" and "not sent" in saved["message"]
    assert len(world.drafts) == 1
    sent = raw_of(world.drafts[0])
    assert sent["To"] == "lina@example.com" and sent["Subject"] == "Late today"
    assert "running late" in sent.get_content()
    assert not any("/send" in str(r.url) for r in world.requests)  # never sent


def test_a_model_draft_with_blanks_to_fill_is_replaced_by_a_plain_one(api, world):
    connect(api, world)
    world.answers = ["Dear [Name],\n\nI will be late.\n\n[Your Name]"]
    draft = ask(api, "email Lina that I will be late")["items"][0]["mail_draft"]
    assert draft["written_by"] == "code" and "[" not in draft["body"]
    assert draft["body"].startswith("Hi Lina,\n\nI will be late.")


def test_a_reply_goes_to_the_same_conversation(api, world):
    connect(api, world)
    world.answers = ["Hi Lina,\n\nThanks, we will be there.\n\nBest regards"]
    resp = ask(api, "reply to Lina saying thanks, we will be there")
    draft = resp["items"][0]["mail_draft"]
    assert draft["subject"] == "Re: School trip" and draft["reply_to"] == "School trip"
    body = {
        "command_id": resp["id"],
        "tool": "draft_mail",
        "mail_draft": {k: draft[k] for k in ("to", "subject", "body")},
    }
    api.post("/api/command/confirm", json=body)  # fmt: skip
    made = world.drafts[0]["message"]
    assert made["threadId"] == "t1"
    assert raw_of(world.drafts[0])["In-Reply-To"] == "<abc123@mail.example.com>"


def test_an_unknown_address_is_typed_on_the_card(api, world):
    connect(api, world)
    world.answers = ["Hi,\n\nSee you soon.\n\nBest regards"]
    resp = ask(api, "draft an email to Nobody saying see you soon")
    card = resp["items"][0]
    assert card["mail_draft"]["to"] == "" and any("email address" in w for w in card["warnings"])
    bad = {
        "command_id": resp["id"],
        "tool": "draft_mail",
        "mail_draft": {"to": "not an address", "subject": "Hi", "body": "See you soon."},
    }
    refused = api.post("/api/command/confirm", json=bad)
    assert refused.status_code == 422 and "email address" in refused.text
    assert world.drafts == []
    good = {**bad, "mail_draft": {**bad["mail_draft"], "to": "nobody@example.com"}}
    assert api.post("/api/command/confirm", json=good).json()["type"] == "saved"
    assert raw_of(world.drafts[0])["To"] == "nobody@example.com"


def test_telegram_shows_the_draft_and_the_email_as_text(api, world):
    from app.services import telegram_text as words
    from app.services.commands import Card, Result

    connect(api, world)
    world.answers = ["Hi Lina,\n\nRunning late.\n\nBest regards"]
    card = Card(**ask(api, "draft an email to Lina saying I'll be late")["items"][0])
    text = words.card_text(card)
    assert "To: lina@example.com" in text and "Running late." in text
    result = Result(**ask(api, "read the email from Lina")["items"][0])
    text = words.result_text(result)
    assert "✉ School trip" in text and "From: Lina Berg <lina@example.com>" in text
    assert "Bring a lunch box." in text


def test_a_chat_not_allowed_gmail_gets_none_of_it(api, world):
    connect(api, world)
    world.queries.clear()  # signing in fetched the unread list for the dashboard
    commands = api.app.state.commands
    for text in ("read the email from Lina", "draft an email to Lina saying hi",
                 "any new emails?"):  # fmt: skip
        resp = run(api, commands.handle, text, False)
        assert resp.items[0].type == "refusal" and resp.items[0].reason == "mail_not_here"
    assert world.drafts == [] and world.queries == []
