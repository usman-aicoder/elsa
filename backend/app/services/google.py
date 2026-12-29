"""Google Calendar and Gmail for Elsa (Settings → Google).

Calendar: Google's events are copied into cache/google-events.json every 10 minutes and shown
beside Elsa's own (the calendar page, dashboard, briefing, chat and Telegram all read
`store.events()`, which merges them in). An event confirmed in Elsa is queued and added to
Google within a minute. Every reminder goes too, as an event with a pop-up at its time.
Changing or deleting one of those in Elsa changes it in Google too, and an event that came
from Google can be changed or deleted from chat as well (not a repeating or several-day one).
Events she added herself are not imported back as duplicates.

Gmail: the unread count and the newest unread senders, subjects and a short snippet are cached
on the Pi for the dashboard and for "any new emails?". One email is opened when asked for ("read
the email from Lina"), and not kept. With "Gmail drafts" allowed, "draft an email to ..." puts
an email in Gmail's Drafts after a Yes; Elsa never sends one. Mail reaches a Telegram chat
only if that chat is allowed Gmail (Settings → Telegram).

Everything here fails soft: Google being unreachable or the sign-in expiring leaves the last
copy in place and shows a message in Settings; it never breaks the rest of Elsa.
"""

import base64
import hashlib
import html
import json
import logging
import re
import secrets as rnd
import time
from datetime import date, datetime, timedelta
from datetime import time as Time
from email.message import EmailMessage
from email.utils import getaddresses, parseaddr
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from app.integrations import google as g
from app.integrations.google import GoogleError
from app.services.secrets import SecretStore, masked
from app.storage.models import Event

log = logging.getLogger(__name__)

SYNC_EVERY_S = 600
DAYS_BACK = 31
DAYS_AHEAD = 400  # a year ahead, so "events in March" works
MAX_EVENTS = 1000
MAX_MULTI_DAY = 14
MAIL_ITEMS = 8
SNIPPET = 140
MESSAGE_CHARS = 3000
QUEUE_MAX = 300
PENDING_MINUTES = 15
CLIENT_ID_FORMAT = re.compile(r"^[\w.-]{10,200}\.apps\.googleusercontent\.com$")


class MailItem(BaseModel):
    id: str
    sender: str
    subject: str
    snippet: str
    at: datetime | None = None


class Mail(BaseModel):
    connected: bool
    unread: int = 0
    items: list[MailItem] = []
    fetched_at: datetime | None = None


class MailMessage(BaseModel):
    """One email, opened because it was asked for ("read the email from Lina")."""

    id: str
    thread_id: str = ""
    sender: str
    address: str = ""
    subject: str
    at: datetime | None = None
    text: str  # the plain text, shortened to MESSAGE_CHARS
    cut: bool = False  # the text was longer than what is shown
    message_id: str = ""  # the Message-ID header, so a reply lands in the same conversation


class GoogleStatus(BaseModel):
    client_set: bool
    client_id_tail: str | None
    connected: bool
    email: str | None
    calendar: bool
    gmail: bool
    drafts: bool = False  # Gmail drafts may be saved ("draft an email to ...")
    last_sync: datetime | None
    error: str | None
    google_events: int
    waiting_to_add: int
    pending_sign_in: bool
    redirect: str


def _read(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return default


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, default=str), "utf-8")
    tmp.replace(path)


def _challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _clean(text: str | None, limit: int) -> str:
    return " ".join((text or "").split())[:limit]


def _query_words(text: str) -> str:
    """Words safe to put in a Gmail search (no operators, quotes or brackets of their own)."""
    return " ".join(re.sub(r"[^\w@.+' -]", " ", text or "").split())[:80]


def _decode(data: str) -> str:
    try:
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")
    except (ValueError, TypeError):
        return ""


def _from_html(markup: str) -> str:
    markup = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", markup)
    markup = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>|</h\d>", "\n", markup)
    text = html.unescape(re.sub(r"<[^>]+>", " ", markup))
    return "\n".join(" ".join(line.split()) for line in text.splitlines())


def _body_text(part: dict) -> str:
    """The readable text of a message: its text/plain part, else its HTML without the tags."""
    plain, rich = [], []

    def walk(p: dict) -> None:
        kind = str(p.get("mimeType") or "")
        data = (p.get("body") or {}).get("data")
        if data and kind == "text/plain":
            plain.append(_decode(data))
        elif data and kind == "text/html":
            rich.append(_from_html(_decode(data)))
        for child in p.get("parts") or []:
            walk(child)

    walk(part)
    return "\n".join(plain).strip() or "\n".join(rich).strip()


class GoogleSync:
    def __init__(
        self, api: g.Google, secrets: SecretStore, cache_dir: Path, tz: str, clock
    ) -> None:
        self.api, self.secrets, self.cache = api, secrets, cache_dir
        self.tz, self.clock = ZoneInfo(tz), clock
        self.tz_name = tz
        self.error: str | None = None
        self._pending: dict[str, tuple[str, list[str], float]] = {}  # state -> verifier, ...
        self._events_cache: tuple[float, list[Event]] | None = None

    # -- files -----------------------------------------------------------------------------

    @property
    def _events_path(self) -> Path:
        return self.cache / "google-events.json"

    @property
    def _mail_path(self) -> Path:
        return self.cache / "google-mail.json"

    @property
    def _push_path(self) -> Path:
        return self.cache / "google-push.json"

    # -- status and credentials ------------------------------------------------------------

    def connected(self) -> bool:
        return self.api.tokens() is not None

    def _features(self) -> list[str]:
        tokens = self.api.tokens()
        return [f for f in (tokens or {}).get("features", []) if f in g.SCOPES]

    def status(self) -> GoogleStatus:
        features = self._features()
        saved = _read(self._events_path, {})
        push = _read(self._push_path, {})
        self._drop_old_pending()
        return GoogleStatus(
            client_set=bool(self.secrets.get(g.CLIENT_ID) and self.secrets.get(g.CLIENT_SECRET)),
            client_id_tail=masked(self.secrets.get(g.CLIENT_ID)),
            connected=self.connected(),
            email=(self.api.tokens() or {}).get("email"),
            calendar="calendar" in features,
            gmail="gmail" in features,
            drafts="drafts" in features,
            last_sync=saved.get("fetched_at") if self.connected() else None,
            error=self.error,
            google_events=len(saved.get("events", [])) if self.connected() else 0,
            waiting_to_add=len(push.get("queue", [])),
            pending_sign_in=bool(self._pending),
            redirect=g.REDIRECT,
        )

    def set_client(self, client_id: str, client_secret: str) -> None:
        client_id, client_secret = client_id.strip(), client_secret.strip()
        if not CLIENT_ID_FORMAT.match(client_id):
            raise GoogleError(
                "That does not look like a client ID: it ends in .apps.googleusercontent.com.",
                "bad_client",
            )
        if len(client_secret) < 10:
            raise GoogleError("The client secret is too short.", "bad_client")
        self.secrets.set(g.CLIENT_ID, client_id)
        self.secrets.set(g.CLIENT_SECRET, client_secret)
        self.error = None

    async def disconnect(self, forget_client: bool = False) -> None:
        await self.api.revoke()
        self.secrets.delete(g.TOKENS)
        for path in (self._events_path, self._mail_path, self._push_path):
            path.unlink(missing_ok=True)
        self._events_cache = None
        self._pending.clear()
        self.error = None
        if forget_client:
            self.secrets.delete(g.CLIENT_ID)
            self.secrets.delete(g.CLIENT_SECRET)

    # -- signing in ------------------------------------------------------------------------

    def _drop_old_pending(self) -> None:
        now = time.time()
        for state in [s for s, (_, _, until) in self._pending.items() if until < now]:
            del self._pending[state]

    def start(self, features: list[str]) -> str:
        features = [f for f in features if f in g.SCOPES]
        if not features:
            raise GoogleError("Choose Calendar, Gmail or both.", "error")
        client_id, _ = self.api.client()
        self._drop_old_pending()
        verifier = rnd.token_urlsafe(48)
        state = rnd.token_urlsafe(16)
        self._pending[state] = (verifier, features, time.time() + PENDING_MINUTES * 60)
        return g.auth_url(client_id, features, state, _challenge(verifier))

    async def finish(self, pasted: str) -> None:
        """`pasted` is the address the browser ended on (http://localhost:8080/?code=...)."""
        self._drop_old_pending()
        query = parse_qs(urlparse(pasted.strip()).query)
        if query.get("error"):
            raise GoogleError("Google sign-in was cancelled or refused.", "denied")
        code, state = (query.get("code") or [""])[0], (query.get("state") or [""])[0]
        if not code or not state:
            raise GoogleError(
                "That address has no sign-in code. Copy the whole address from the page that "
                "did not open (it starts with http://localhost:8080/?state=).",
                "bad_paste",
            )
        pending = self._pending.pop(state, None)
        if pending is None:
            raise GoogleError(
                "That sign-in has expired or was not started here. Press Connect again.",
                "bad_paste",
            )
        verifier, features, _ = pending
        tokens = await self.api.exchange(code, verifier, features)
        tokens["email"] = await self._email(tokens.get("features", features))
        self.api.save_tokens(tokens)
        self.error = None
        await self.sync(force=True)

    async def _email(self, features: list[str]) -> str | None:
        try:
            if "calendar" in features:
                data = await self.api.call("GET", f"{g.CALENDAR}/calendars/primary")
                return str(data.get("id") or "") or None
            data = await self.api.call("GET", f"{g.GMAIL}/profile")
            return str(data.get("emailAddress") or "") or None
        except GoogleError:
            return None

    # -- the calendar ----------------------------------------------------------------------

    def events(self) -> list[Event]:
        """Google's events for `store.events()`. Read from the copy, never from the network."""
        try:
            mtime = self._events_path.stat().st_mtime
        except OSError:
            return []
        if self._events_cache and self._events_cache[0] == mtime:
            return self._events_cache[1]
        events = []
        for row in _read(self._events_path, {}).get("events", []):
            try:
                events.append(
                    Event(
                        id=row["id"],
                        date=date.fromisoformat(row["date"]),
                        all_day=bool(row["all_day"]),
                        start=Time.fromisoformat(row["start"]) if row.get("start") else None,
                        end=Time.fromisoformat(row["end"]) if row.get("end") else None,
                        title=row["title"],
                        place=row.get("place", ""),
                        source="google",
                    )
                )
            except (KeyError, ValueError):
                continue
        self._events_cache = (mtime, events)
        return events

    def _to_rows(self, item: dict, own: set[str]) -> list[dict]:
        if (
            item.get("status") == "cancelled"
            or {item.get("id"), item.get("recurringEventId")} & own
        ):
            return []
        title = _clean(item.get("summary"), 100) or "(no title)"
        place = _clean((item.get("location") or "").split("\n")[0], 100)
        recurring = bool(item.get("recurringEventId"))
        begin, finish = item.get("start") or {}, item.get("end") or {}
        base = {"title": title, "place": place}
        gid = str(item.get("id", ""))

        def row(day: date, **rest) -> dict:
            key = hashlib.sha1(f"{gid}{day}".encode()).hexdigest()[:8]
            return {"id": f"g-{key}", "date": day.isoformat(), **base, "gid": gid,
                    "recurring": recurring, **rest}  # fmt: skip

        if begin.get("date"):
            first = date.fromisoformat(begin["date"])
            last = date.fromisoformat(finish["date"]) if finish.get("date") else None
            days = max(1, min(MAX_MULTI_DAY, (last - first).days if last else 1))
            return [row(first + timedelta(days=n), all_day=True, span=days) for n in range(days)]
        if not begin.get("dateTime"):
            return []
        start = datetime.fromisoformat(begin["dateTime"].replace("Z", "+00:00")).astimezone(self.tz)
        end = None
        if finish.get("dateTime"):
            stop = datetime.fromisoformat(finish["dateTime"].replace("Z", "+00:00"))
            stop = stop.astimezone(self.tz)
            end = stop.time().isoformat("minutes") if stop.date() == start.date() else None
        return [row(start.date(), all_day=False, start=start.time().isoformat("minutes"), end=end)]

    async def sync_calendar(self) -> int:
        now = self.clock()
        low = (now - timedelta(days=DAYS_BACK)).replace(hour=0, minute=0, second=0, microsecond=0)
        data = await self.api.call(
            "GET",
            f"{g.CALENDAR}/calendars/primary/events",
            params={
                "timeMin": low.isoformat(),
                "timeMax": (now + timedelta(days=DAYS_AHEAD)).isoformat(),
                "singleEvents": "true",
                "orderBy": "startTime",
                "maxResults": MAX_EVENTS,
                "fields": "items(id,recurringEventId,status,summary,location,start,end)",
            },
        )
        own = set(_read(self._push_path, {}).get("pushed", {}).values())
        rows = [r for item in data.get("items", []) for r in self._to_rows(item, own)]
        _write(self._events_path, {"fetched_at": now.isoformat(), "events": rows})
        return len(rows)

    # events made in Elsa, added to Google

    def queue(self, event: Event) -> None:
        """A new event saved in Elsa (kept for callers of the old name)."""
        self.enqueue("create", "event", event)

    def on_change(self, op: str, kind: str, item: Any) -> None:
        """Actions.on_sync: a change made in Elsa (for a delete, `item` is the id)."""
        if op == "delete":
            self.enqueue("delete", kind, None, entry_id=str(item))
        else:
            self.enqueue(op, kind, item)

    def enqueue(
        self, op: str, kind: str, item: Any = None, entry_id: str = "", gid: str = ""
    ) -> None:
        """A change made in Elsa, to be sent to Google within a minute (see tick()).
        `op` is create, update or delete; `kind` is event or reminder; `item` the saved
        Event or Reminder (for a delete only `entry_id` matters)."""
        if "calendar" not in self._features():
            return
        if isinstance(item, Event) and item.source != "calendar":
            return
        lid = entry_id or getattr(item, "id", "")
        if item is not None:
            fields = (
                {"id", "date", "all_day", "start", "end", "title", "place"}
                if kind == "event"
                else {"id", "kind", "date", "weekday", "time", "text"}
            )
            data = item.model_dump(mode="json", include=fields)
        else:
            data = None
        push = _read(self._push_path, {})
        queue = push.get("queue", [])
        waiting = next((q for q in queue if q.get("id") == lid and q.get("kind", "event") == kind
                        and not q.get("gid")), None)  # fmt: skip
        if waiting and not gid:
            if op == "delete" and waiting.get("op", "create") == "create":
                queue.remove(waiting)  # never reached Google: nothing to take back
            elif op == "delete":
                waiting.update(op="delete", data=None)
            elif data:
                waiting["data"] = data  # a create stays a create, with the newest values
            _write(self._push_path, {**push, "queue": queue})
            return
        if len(queue) >= QUEUE_MAX:
            return
        queue.append({"op": op, "kind": kind, "id": lid, "gid": gid, "data": data})
        _write(self._push_path, {**push, "queue": queue})

    def _body(self, e: dict, mark: bool = True) -> dict:
        body: dict[str, Any] = {"summary": e["title"]}
        if mark:  # events made in Elsa say so; one that came from Google keeps its own
            body["source"] = {"title": "Elsa", "url": "http://elsa.local"}
        if e.get("place"):
            body["location"] = e["place"]
        day = date.fromisoformat(e["date"])
        if e.get("all_day") or not e.get("start"):
            body["start"] = {"date": day.isoformat()}
            body["end"] = {"date": (day + timedelta(days=1)).isoformat()}
            return body
        start = datetime.combine(day, Time.fromisoformat(e["start"]))
        end = datetime.combine(day, Time.fromisoformat(e["end"])) if e.get("end") else None
        if end is None or end <= start:
            end = min(start + timedelta(hours=1), datetime.combine(day, Time(23, 59)))
        body["start"] = {"dateTime": start.isoformat(), "timeZone": self.tz_name}
        body["end"] = {"dateTime": end.isoformat(), "timeZone": self.tz_name}
        return body

    def _reminder_body(self, r: dict) -> dict:
        """A reminder as a Google event with a pop-up at its time; repeating ones repeat."""
        today = self.clock().date()
        if r["kind"] == "once":
            day = date.fromisoformat(r["date"]) if r.get("date") else today
        elif r["kind"] == "daily":
            day = today
        else:
            day = today + timedelta(days=(int(r.get("weekday") or 0) - today.weekday()) % 7)
        plain = {"title": f"⏰ {r['text']}", "date": day.isoformat(), "end": None,
                 "all_day": not r.get("time"), "start": r.get("time")}  # fmt: skip
        body = self._body(plain)
        if r.get("time"):  # a quarter of an hour, so it shows as a block
            start = datetime.combine(day, Time.fromisoformat(r["time"]))
            end = min(start + timedelta(minutes=15), datetime.combine(day, Time(23, 59)))
            body["end"] = {"dateTime": end.isoformat(), "timeZone": self.tz_name}
        body["reminders"] = {"useDefault": False, "overrides": [{"method": "popup", "minutes": 0}]}
        if r["kind"] == "daily":
            body["recurrence"] = ["RRULE:FREQ=DAILY"]
        elif r["kind"] == "weekly":
            names = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
            body["recurrence"] = [f"RRULE:FREQ=WEEKLY;BYDAY={names[int(r.get('weekday') or 0)]}"]
        return body

    async def _push_one(self, e: dict, pushed: dict) -> None:
        op, kind, lid = e.get("op", "create"), e.get("kind", "event"), e.get("id", "")
        data = e.get("data") if "op" in e else e  # an entry from before changes were sent
        gid = e.get("gid") or pushed.get(lid, "")
        base = f"{g.CALENDAR}/calendars/primary/events"
        if op == "delete":
            if gid:
                await self.api.call("DELETE", f"{base}/{gid}")
            pushed.pop(lid, None)
            return
        if not data:
            return
        body = (
            self._reminder_body(data) if kind == "reminder" else self._body(data, not e.get("gid"))
        )
        if gid:
            await self.api.call("PATCH", f"{base}/{gid}", body=body)
        else:
            made = await self.api.call("POST", base, body=body)
            pushed[lid] = str(made.get("id", ""))

    async def push_pending(self) -> int:
        push = _read(self._push_path, {})
        queue, pushed = list(push.get("queue", [])), dict(push.get("pushed", {}))
        done = 0
        for e in list(queue):
            try:
                await self._push_one(e, pushed)
            except GoogleError as exc:
                if exc.kind in ("offline", "rate_limited"):
                    break  # keep the queue, try again next minute
                if exc.kind in ("expired", "not_connected", "api_off", "denied"):
                    raise
                log.warning("Google refused %s %s: %s", e.get("op", "create"), e.get("id"), exc)
                queue.remove(e)  # a bad entry must not block the ones behind it
                continue
            queue.remove(e)
            done += 1
            _write(self._push_path, {"queue": queue, "pushed": pushed})
        _write(self._push_path, {"queue": queue, "pushed": pushed})
        return done

    # events that came from Google, changed from Elsa

    def _row(self, event_id: str) -> dict | None:
        rows = _read(self._events_path, {}).get("events", [])
        return next((r for r in rows if r.get("id") == event_id), None)

    def why_not_change(self, event: Event) -> str | None:
        """None when a Google event can be changed from here, else what to tell the person."""
        row = self._row(event.id)
        if "calendar" not in self._features() or row is None or not row.get("gid"):
            return "That event comes from Google. Change it there."
        if row.get("recurring"):
            return "That is a repeating Google event. Change it in Google Calendar."
        if int(row.get("span") or 1) > 1:
            return "That Google event lasts several days. Change it in Google Calendar."
        return None

    def change_remote(self, event_id: str, op: str, data: dict | None = None) -> None:
        """Change or delete an event that came from Google: shown at once in Elsa's copy,
        and sent to Google within a minute."""
        saved = _read(self._events_path, {})
        rows = saved.get("events", [])
        row = next((r for r in rows if r.get("id") == event_id), None)
        if row is None:
            return
        if op == "delete":
            rows.remove(row)
        elif data:
            data = {k: (str(v) if v is not None and k in ("date", "start", "end") else v)
                    for k, v in data.items()}  # fmt: skip
            row.update(date=data["date"], all_day=bool(data["all_day"]), title=data["title"],
                       place=data.get("place") or "")  # fmt: skip
            row["start"] = data["start"][:5] if data.get("start") else None
            row["end"] = data["end"][:5] if data.get("end") else None
        _write(self._events_path, {**saved, "events": rows})
        self._events_cache = None
        push = _read(self._push_path, {})
        queue = push.get("queue", [])
        queue.append({"op": op, "kind": "event", "id": event_id, "gid": row["gid"], "data": data})
        _write(self._push_path, {**push, "queue": queue})

    def send_upcoming(self, store: Any, today: date) -> int:
        """Queue what is in Elsa but not in Google yet: events from today on, and every
        open reminder. Run only when asked (Settings). Returns how many were queued."""
        if "calendar" not in self._features():
            raise GoogleError("Connect Google Calendar first.", "not_connected")
        push = _read(self._push_path, {})
        have = set(push.get("pushed", {})) | {q.get("id") for q in push.get("queue", [])}
        count = 0
        for ev in store.calendar().items:
            if ev.date >= today and ev.id not in have:
                self.enqueue("create", "event", ev)
                count += 1
        for r in store.reminders().items:
            open_once = r.kind == "once" and r.date and r.date >= today and r.done_on is None
            if (open_once or r.kind != "once") and r.id not in have:
                self.enqueue("create", "reminder", r)
                count += 1
        return count

    # -- Gmail -----------------------------------------------------------------------------

    def mail(self) -> Mail:
        if "gmail" not in self._features():
            return Mail(connected=False)
        saved = _read(self._mail_path, {})
        return Mail(
            connected=True,
            unread=int(saved.get("unread", 0)),
            items=[MailItem(**i) for i in saved.get("items", [])],
            fetched_at=saved.get("fetched_at"),
        )

    async def sync_mail(self) -> int:
        label = await self.api.call("GET", f"{g.GMAIL}/labels/INBOX")
        listed = await self.api.call(
            "GET",
            f"{g.GMAIL}/messages",
            params={"q": "is:unread in:inbox", "maxResults": MAIL_ITEMS},
        )
        items = []
        for ref in listed.get("messages", [])[:MAIL_ITEMS]:
            msg = await self.api.call(
                "GET",
                f"{g.GMAIL}/messages/{ref['id']}",
                params={"format": "metadata", "metadataHeaders": ["From", "Subject"]},
            )
            head = {
                h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])
            }
            sender = re.sub(r"\s*<[^>]*>\s*$", "", head.get("from", "")).strip(' "') or head.get(
                "from", ""
            )
            at = None
            if msg.get("internalDate"):
                at = datetime.fromtimestamp(int(msg["internalDate"]) / 1000, self.tz).isoformat()
            items.append(
                {
                    "id": str(ref["id"]),
                    "sender": _clean(sender, 60),
                    "subject": _clean(head.get("subject"), 120) or "(no subject)",
                    "snippet": _clean(msg.get("snippet"), SNIPPET),
                    "at": at,
                }
            )
        unread = int(label.get("messagesUnread") or len(items))
        _write(
            self._mail_path,
            {"fetched_at": self.clock().isoformat(), "unread": unread, "items": items},
        )
        return unread

    # -- one email, asked for; drafts --------------------------------------------------------

    def can_read(self) -> bool:
        return "gmail" in self._features()

    def can_draft(self) -> bool:
        return "drafts" in self._features()

    async def find_message(self, who: str = "", about: str = "") -> MailMessage | None:
        """The newest email from `who` and/or about `about` (the newest in the inbox when
        neither is given). Read from Gmail when asked; it is not kept on the Pi."""
        if not self.can_read():
            raise GoogleError("Gmail is not connected. Connect it in Settings → Google.",
                              "not_connected")  # fmt: skip
        terms = []
        if who := _query_words(who):
            terms.append(f"from:({who})")
        if about := _query_words(about):
            terms.append(f"({about})")
        q = " ".join(terms) or "in:inbox"
        listed = await self.api.call(
            "GET", f"{g.GMAIL}/messages", params={"q": f"{q} -in:sent -in:drafts", "maxResults": 1}
        )
        refs = listed.get("messages") or []
        if not refs:
            return None
        msg = await self.api.call("GET", f"{g.GMAIL}/messages/{refs[0]['id']}",
                                  params={"format": "full"})  # fmt: skip
        return self._message(msg)

    def _message(self, msg: dict) -> MailMessage:
        payload = msg.get("payload") or {}
        head = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
        name, address = parseaddr(head.get("from", ""))
        text = _body_text(payload) or str(msg.get("snippet") or "")
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        at = None
        if msg.get("internalDate"):
            at = datetime.fromtimestamp(int(msg["internalDate"]) / 1000, self.tz)
        return MailMessage(
            id=str(msg.get("id") or ""),
            thread_id=str(msg.get("threadId") or ""),
            sender=_clean(name or address, 60),
            address=address[:200],
            subject=_clean(head.get("subject"), 200) or "(no subject)",
            at=at,
            text=text[:MESSAGE_CHARS],
            cut=len(text) > MESSAGE_CHARS,
            message_id=head.get("message-id", "")[:300],
        )

    async def address_of(self, who: str) -> tuple[str, str] | None:
        """(name, address) for a person named in a sentence, from the mail already exchanged
        with them. None when no email to or from them says who they are."""
        who = who.strip()
        if "@" in who and parseaddr(who)[1]:
            return "", parseaddr(who)[1]
        words = _query_words(who)
        if not words or not self.can_read():
            return None
        listed = await self.api.call(
            "GET", f"{g.GMAIL}/messages",
            params={"q": f"from:({words}) OR to:({words})", "maxResults": 8},
        )  # fmt: skip
        want = words.casefold()
        for ref in listed.get("messages") or []:
            msg = await self.api.call(
                "GET", f"{g.GMAIL}/messages/{ref['id']}",
                params={"format": "metadata", "metadataHeaders": ["From", "To", "Cc"]},
            )  # fmt: skip
            heads = [h["value"] for h in (msg.get("payload") or {}).get("headers", [])]
            for name, address in getaddresses(heads):
                if address and (want in name.casefold() or want in address.casefold()):
                    return name or who, address
        return None

    async def save_draft(
        self, to: str, subject: str, body: str, reply: MailMessage | None = None
    ) -> str:
        """Put an email in Gmail's Drafts. It is not sent: the person sends it from Gmail."""
        if not self.can_draft():
            raise GoogleError("Gmail drafts are not allowed yet. Press “Allow Gmail drafts” in "
                              "Settings → Google.", "denied")  # fmt: skip
        message = EmailMessage()
        message["To"] = to
        message["Subject"] = subject
        if reply and reply.message_id:
            message["In-Reply-To"] = reply.message_id
            message["References"] = reply.message_id
        message.set_content(body)
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
        draft: dict[str, Any] = {"raw": raw}
        if reply and reply.thread_id:
            draft["threadId"] = reply.thread_id
        made = await self.api.call("POST", f"{g.GMAIL}/drafts", body={"message": draft})
        return str(made.get("id") or "")

    # -- the schedule ----------------------------------------------------------------------

    def _due(self, path: Path, force: bool) -> bool:
        stamp = _read(path, {}).get("fetched_at")
        if force or not stamp:
            return True
        age = self.clock() - datetime.fromisoformat(stamp)
        return age.total_seconds() >= SYNC_EVERY_S

    async def sync(self, force: bool = False) -> None:
        """Calendar and mail, at most every 10 minutes unless forced. Never raises."""
        features = self._features()
        if not features:
            return
        try:
            if "calendar" in features and self._due(self._events_path, force):
                await self.sync_calendar()
            if "gmail" in features and self._due(self._mail_path, force):
                await self.sync_mail()
            self.error = None
        except GoogleError as exc:
            self.error = str(exc)
            log.warning("Google sync: %s", exc)

    async def tick(self) -> None:
        if not self.connected():
            return
        try:
            if "calendar" in self._features():
                await self.push_pending()
        except GoogleError as exc:
            self.error = str(exc)
            log.warning("Google push: %s", exc)
        await self.sync()
