"""Telegram bots: a second way in to Elsa, and a way for Elsa to reach people.

Each bot is independent (usually one per person): its own token, its own pairing code, its own
people and its own polling loop, so two people with their own bots talk to Elsa separately.
`TelegramHub` keeps the list of bots; `BotRunner` is one of them. Two-way:
- In: what I write to the bot goes through the same Commands as the Ask bubble (Needle, the same
  guard, the same cards). A card becomes Yes / Cancel buttons; nothing is saved without a tap.
  Delete and edit are refused here exactly as in the app.
- Out: the morning briefing, and reminders when they are due (each can be switched off).

Only a bot's paired chats are answered, everyone else is ignored. Pairing is a short one-time code
shown on the Settings page. Elsa polls Telegram (no port is opened to the internet).

What goes through Telegram's servers: my messages, and the briefing / reminder / answer texts.
Not phone numbers or circle notes. The token lives in secrets.json and is never logged.
"""

import asyncio
import hmac
import json
import logging
import secrets as rnd
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from app.ai import health_words, help_words
from app.ai.audio import ConvertError, to_wav
from app.ai.llm_adapter import LLMUnavailable
from app.ai.needle_router import NeedleUnavailable
from app.ai.speech import MAX_SECONDS, BadAudio, SpeechUnavailable
from app.api.voice import voice_keywords
from app.integrations.perplexity import SearchError
from app.integrations.telegram import (
    BOTS_NAME,
    CHAT_NAME,
    CHATS_NAME,
    TOKEN_NAME,
    Telegram,
    TelegramError,
)
from app.services import dashboard as svc
from app.services import guide
from app.services import telegram_text as words
from app.services.actions import Conflict, Invalid, NotFound
from app.services.commands import (
    CancelIn,
    Card,
    ConfirmIn,
    MailDraftIn,
    MealIn,
    Refusal,
    Result,
    Saved,
)
from app.services.food_photos import FOOD_WORDS, RECEIPT_WORDS, PhotoProblem
from app.services.health import HealthProblem
from app.services.health_setup import Reply as SetupReply
from app.services.inputs import EventIn, ExpenseIn, NoteIn, ReminderIn
from app.services.receipts import MAX_BYTES as MAX_RECEIPT_BYTES
from app.services.receipts import Rejected as ReceiptRejected
from app.services.routes import Routes

log = logging.getLogger(__name__)

CODE_MINUTES = 10
CODE_TRIES = 5
STALE_MESSAGE_MIN = 15  # messages that waited longer (Pi was off) are not run
REMINDER_LATE_H = 3  # a reminder missed by more than this is skipped, not sent late
KEEP_CARDS = 50
HERE_MINUTES = 60  # a shared location is where routes start, for this long
MAX_CHATS = 5  # people per bot
MAX_BOTS = 5


class TelegramPrefs(BaseModel):
    """The first version's telegram.json: read once, to move an old install over."""

    bot_username: str = ""


class Chat(BaseModel):
    """One person talking to Elsa through a bot."""

    id: str
    name: str = ""
    notify_briefing: bool = True
    notify_reminders: bool = True
    mail: bool = False  # may read the Gmail here and draft emails (Settings → Telegram)
    person: str = ""  # which family member this chat is: their health only (Settings → Telegram)


class BotRecord(BaseModel):
    """One bot as kept in secrets.json: its token and its people."""

    id: str
    token: str
    username: str = ""
    chats: list[Chat] = []


class BotRunner:
    """One bot: its own token, people, pairing code, cards and polling loop."""

    def __init__(self, hub: "TelegramHub", bot_id: str, token: str):
        self.hub = hub
        self.state = hub.state
        self.polling = hub.polling
        self.id = bot_id
        self.api = Telegram(hub.state.http, token)
        self.error: str | None = None
        self._task: asyncio.Task | None = None
        self._jobs: set[asyncio.Task] = set()
        self._cards: dict[str, tuple[str, Card]] = {}  # key -> (chat it was shown in, card)
        self._routes: dict[str, tuple[str, Routes]] = {}  # route id -> (chat, the ways found)
        self._here: dict[str, tuple[float, float, float]] = {}  # chat -> lat, lon, when (memory)
        self._photos: dict[str, tuple[str, str, str]] = {}  # key -> chat, file id, caption
        self._code: str | None = None
        self._code_until = 0.0
        self._code_tries = 0

    # -- people ----------------------------------------------------------------------------

    def username(self) -> str | None:
        record = self.hub.record(self.id)
        return (record.username if record else "") or None

    def chats(self) -> list[Chat]:
        record = self.hub.record(self.id)
        return record.chats if record else []

    def _save_chats(self, chats: list[Chat]) -> None:
        self.hub.set_chats(self.id, chats)

    def _chat(self, chat_id: str) -> Chat | None:
        return next((c for c in self.chats() if c.id == chat_id), None)

    @property
    def paired(self) -> bool:
        return bool(self.chats())

    def status(self) -> dict:
        left = max(0, int(self._code_until - time.monotonic())) if self._code else 0
        return {
            "id": self.id,
            "bot_username": self.username(),
            "paired": self.paired,
            "chats": [c.model_dump() for c in self.chats()],
            "max_chats": MAX_CHATS,
            "running": bool(self._task and not self._task.done()),
            "error": self.error,
            "pairing_code": self._code if left else None,
            "pairing_seconds_left": left,
        }

    def unpair(self, chat_id: str) -> None:
        chats = self.chats()
        if all(c.id != chat_id for c in chats):
            raise TelegramError("That chat is not connected.", "no_chat")
        self._save_chats([c for c in chats if c.id != chat_id])

    def set_options(
        self,
        chat_id: str,
        briefing: bool,
        reminders: bool,
        mail: bool | None = None,
        person: str | None = None,
    ) -> None:
        chats = self.chats()
        chat = next((c for c in chats if c.id == chat_id), None)
        if chat is None:
            raise TelegramError("That chat is not connected.", "no_chat")
        chat.notify_briefing, chat.notify_reminders = briefing, reminders
        if mail is not None:
            chat.mail = mail
        if person is not None:
            chat.person = person.strip()[:60]
        self._save_chats(chats)

    def new_code(self) -> str:
        if len(self.chats()) >= MAX_CHATS:
            raise TelegramError(f"Up to {MAX_CHATS} people can use one bot.", "too_many")
        self._code = f"{rnd.randbelow(10**6):06d}"
        self._code_until = time.monotonic() + CODE_MINUTES * 60
        self._code_tries = 0
        return self._code

    # -- running ---------------------------------------------------------------------------

    async def start(self) -> None:
        if self.polling and not (self._task and not self._task.done()):
            self._task = asyncio.create_task(self._loop(), name=f"telegram-poll-{self.id}")

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        for job in list(self._jobs):
            job.cancel()
        await asyncio.gather(*self._jobs, return_exceptions=True)

    async def restart(self) -> None:
        await self.stop()
        await self.start()

    async def _loop(self) -> None:
        offset: int | None = None
        wait = 2
        while True:
            try:
                updates = await self.api.get_updates(offset)
                self.error, wait = None, 2
                for update in updates:
                    offset = int(update["update_id"]) + 1
                    job = asyncio.create_task(self._safe(update))
                    self._jobs.add(job)
                    job.add_done_callback(self._jobs.discard)
            except TelegramError as exc:
                self.error = str(exc)
                if exc.kind in ("bad_token", "no_token"):
                    log.warning("Telegram bot %s stopped: %s", self.id, exc)
                    return
                await asyncio.sleep(wait)
                wait = min(wait * 2, 300)

    async def _safe(self, update: dict) -> None:
        try:
            await self.handle_update(update)
        except Exception:
            log.exception("Telegram update failed")  # never has the token: errors are rewritten

    # -- messages in -----------------------------------------------------------------------

    async def handle_update(self, update: dict) -> None:
        if "callback_query" in update:
            await self._callback(update["callback_query"])
        elif "message" in update:
            await self._message(update["message"])

    async def _message(self, m: dict) -> None:
        chat = m.get("chat") or {}
        chat_id = str(chat.get("id", ""))
        if not chat_id or chat.get("type") != "private":
            return  # groups and channels are never answered
        text = (m.get("text") or "").strip()
        if time.time() - float(m.get("date", 0)) > STALE_MESSAGE_MIN * 60:
            return  # sent while the Pi was off
        if self._chat(chat_id) is None:
            if self.paired and not self._code_live():
                return  # someone else found the bot: silence
            await self._try_pair(chat_id, m, text)
            return
        if not text:
            if loc := m.get("location"):
                await self._location(chat_id, loc)
            elif voice := m.get("voice") or m.get("audio"):
                await self._voice(chat_id, voice)
            elif file_id := _receipt_file(m):
                await self._photo(chat_id, file_id, str(m.get("caption") or ""), _is_pdf(m))
            else:
                await self.api.send(
                    chat_id,
                    "I can read text, voice messages, a shared location (for routes), and photos "
                    "or PDFs of receipts.",
                )
            return
        if text.startswith("/"):
            await self._slash(chat_id, text)
        else:
            await self._ask(chat_id, text)

    async def _try_pair(self, chat_id: str, m: dict, text: str) -> None:
        parts = text.split()
        cmd = parts[0].split("@")[0].lower() if parts else ""
        given = parts[1] if len(parts) > 1 and cmd in ("/pair", "/start") else None
        if given is None:
            await self.api.send(
                chat_id,
                "Hello! I'm Elsa, a private assistant. To connect this chat, open Elsa → "
                "Settings → Telegram, press “Get a pairing code”, then send me:\n/pair 123456",
            )
            return
        if not self._code_live():
            await self.api.send(chat_id, "That code has expired. Get a new one in Settings.")
            return
        if not hmac.compare_digest(given, self._code or ""):
            self._code_tries += 1
            await self.api.send(chat_id, "That code is not right.")
            return
        self._code = None  # one code, one person
        name = (m.get("from") or {}).get("first_name") or ""
        self._save_chats([*self.chats(), Chat(id=chat_id, name=name)])
        welcome = guide.welcome(name, telegram=True)
        await self.api.send(chat_id, "Connected ✓ I'll send you the briefing and reminders.\n\n"
                            + guide.text(welcome), _guide_buttons(welcome))  # fmt: skip

    def _code_live(self) -> bool:
        return bool(
            self._code and time.monotonic() < self._code_until and self._code_tries < CODE_TRIES
        )

    async def _slash(self, chat_id: str, text: str) -> None:
        cmd = text.split()[0].split("@")[0].lower()
        if cmd in ("/start", "/help"):
            await self._guide(chat_id, "")
        elif cmd == "/examples":
            await self.api.send(chat_id, words.HELP)
        elif cmd == "/briefing":
            b = self.state.briefing.today()
            chat = self._chat(chat_id)
            text = words.briefing_text(b, chat.person if chat else "") if b else None
            await self.api.send(chat_id, text or "No briefing yet today. Try again soon.")
        elif cmd == "/today":
            await self.api.send(chat_id, self._today_text())
        elif cmd == "/groceries":
            await self.api.send(chat_id, words.grocery_text(self.state.grocery.state()))
        elif cmd == "/healthsetup":
            await self._start_setup(chat_id, " ".join(text.split()[1:]))
        else:
            await self.api.send(chat_id, "I don't know that command. /help shows what I can do.")

    def _today_text(self) -> str:
        now = self.state.clock()
        today = now.date()
        result = self.state.commands.run_read("list_events", {"range": "today"})
        lines = [words.result_text(result, today)]
        open_reminders = [
            r for r in svc.reminders_for(today, self.state.store.reminders().items,
                                         self.state.settings.week_start)
            if not r.done
        ]  # fmt: skip
        if open_reminders:
            lines.append("Reminders:")
            lines += [f"• {r.time:%H:%M} {r.text}" if r.time else f"• {r.text}"
                      for r in open_reminders]  # fmt: skip
        return "\n".join(lines)

    async def _voice(self, chat_id: str, voice: dict) -> None:
        """A voice note: Whistle writes down what was said, then it is asked like typed text
        (so a card still has to be confirmed). The recording is never saved."""
        if float(voice.get("duration") or 0) > MAX_SECONDS:
            await self.api.send(chat_id, f"Voice messages can be up to {MAX_SECONDS:.0f} seconds.")
            return
        await self.api.typing(chat_id)
        try:
            wav = await to_wav(await self.api.download(str(voice.get("file_id", ""))))
            heard = await self.state.speech.transcribe(wav, voice_keywords(self.state.store))
        except SpeechUnavailable:
            await self.api.send(
                chat_id, "Voice isn't ready yet. Type it, or try again in a minute."
            )
            return
        except (ConvertError, BadAudio) as exc:
            await self.api.send(chat_id, str(exc))
            return
        if not heard.text.strip():
            await self.api.send(chat_id, "I couldn't hear anything in that. Try again?")
            return
        await self.api.send(chat_id, f"🎤 I heard: “{heard.text}”")
        await self._ask(chat_id, heard.text)

    async def _photo(self, chat_id: str, file_id: str, caption: str, pdf: bool) -> None:
        """A photo is a receipt or food. A PDF, a receipt word in the caption, or food photos
        being off: a receipt, as always. A food word: calories. Otherwise: ask with buttons."""
        photos = self.state.food_photos
        food = bool(FOOD_WORDS.search(caption)) and not RECEIPT_WORDS.search(caption)
        if food and not pdf and not photos.ready():  # said to be food: never read as a receipt
            await self.api.send(chat_id, "That looks like food, but calories from food photos "
                                "are switched off. Turn on Elsa → Settings → Frontier model → "
                                "“Estimate calories from food photos”, then send it again. "
                                "Nothing was sent anywhere.")  # fmt: skip
        elif pdf or not food and (RECEIPT_WORDS.search(caption) or not photos.ready()):
            await self._receipt(chat_id, file_id)
        elif food:
            await self._food(chat_id, file_id, caption)
        else:
            key = rnd.token_hex(4)
            self._photos[key] = (chat_id, file_id, caption)
            while len(self._photos) > KEEP_CARDS:
                self._photos.pop(next(iter(self._photos)))
            await self.api.send(chat_id, "Is this a receipt or food?",
                                [("🧾 Receipt", f"ph:r:{key}"),
                                 ("🍽 Food (calories)", f"ph:f:{key}")])  # fmt: skip

    async def _photo_button(self, cb: dict, chat_id: str, message_id, rest: str) -> None:
        what, _, key = rest.partition(":")
        await self.api.answer_callback(cb["id"])
        if message_id:
            await self.api.clear_buttons(chat_id, message_id)
        shown_in, file_id, caption = self._photos.pop(key, ("", "", ""))
        if not file_id or shown_in != chat_id:
            await self.api.send(chat_id, "That photo has expired. Send it again.")
        elif what == "f":
            await self._food(chat_id, file_id, caption)
        else:
            await self._receipt(chat_id, file_id)

    async def _food(self, chat_id: str, file_id: str, caption: str) -> None:
        """Calories from a food photo, for this chat's own person. The photo goes to the
        frontier model (food photos are switched on) and is not kept; Save logs the calories."""
        chat = self._chat(chat_id)
        if not chat or not chat.person:
            await self.api.send(chat_id, "Who is this chat for? Choose the person in Elsa → "
                                "Settings → Telegram, then send the photo again.")  # fmt: skip
            return
        await self.api.typing(chat_id)
        try:
            data = await self.api.download(file_id, MAX_RECEIPT_BYTES)
            draft = await self.state.food_photos.estimate(data, chat.person, caption)
        except TelegramError as exc:
            await self.api.send(chat_id, str(exc))
            return
        except PhotoProblem as exc:
            await self.api.send(chat_id, f"I couldn't do that: {exc}")
            return
        await self._show_food(chat_id, draft)

    async def _show_food(self, chat_id: str, draft) -> None:
        buttons = [(f"✓ Save {draft.kcal} kcal", f"fd:s:{draft.id}"),
                   ("Smaller portion", f"fd:-:{draft.id}"), ("Bigger portion", f"fd:+:{draft.id}"),
                   ("Cancel", f"fd:c:{draft.id}")]  # fmt: skip
        await self.api.send(chat_id, words.food_text(draft), buttons)

    async def _food_button(self, cb: dict, chat_id: str, message_id, rest: str) -> None:
        action, _, draft_id = rest.partition(":")
        photos = self.state.food_photos
        await self.api.answer_callback(cb["id"])
        if message_id:
            await self.api.clear_buttons(chat_id, message_id)
        draft = photos.draft(draft_id)
        chat = self._chat(chat_id)
        if draft is None or not chat or draft.person != chat.person:
            await self.api.send(chat_id, "That estimate is no longer waiting. Send it again.")
            return
        try:
            if action == "c":
                photos.cancel(draft_id)
                await self.api.send(chat_id, "Cancelled. Nothing was logged.")
            elif action in "+-":
                await self._show_food(
                    chat_id, photos.scale(draft_id, 1.25 if action == "+" else 0.75)
                )
            else:
                r = photos.save(draft_id)
                today = self.state.health.of(r.person).today[0].text
                await self.api.send(chat_id, f"✓ Logged {int(r.value)} kcal ({draft.meal}) for "
                                    f"{r.person}. Today: {today}.")  # fmt: skip
        except PhotoProblem as exc:
            await self.api.send(chat_id, f"Not saved: {exc}")

    async def _receipt(self, chat_id: str, file_id: str) -> None:
        """A photo or PDF of a receipt: read here, shown as a list with buttons. Nothing is
        saved until a button is pressed."""
        service = self.state.receipts
        await self.api.typing(chat_id)
        try:
            data = await self.api.download(file_id, MAX_RECEIPT_BYTES)
            draft = await service.scan(data)
        except TelegramError as exc:
            await self.api.send(chat_id, str(exc))
            return
        except ReceiptRejected as exc:
            await self.api.send(chat_id, f"I couldn't use that: {exc}")
            return
        await self._show_receipt(chat_id, draft)

    async def _show_receipt(self, chat_id: str, draft: Any) -> None:
        buttons = [("Save as one expense", f"rc:o:{draft.draft_id}")]
        if len({i.category for i in draft.items}) > 1:
            buttons.append(("Split by category", f"rc:s:{draft.draft_id}"))
        if self.state.receipts.attachable(draft.total, draft.date, 1):
            buttons.append(("Attach to an expense I have", f"rc:t:{draft.draft_id}"))
        if draft.method != "frontier" and self.state.receipts.status().frontier_ready:
            buttons.append(("Read again with the frontier model", f"rc:f:{draft.draft_id}"))
        buttons.append(("Cancel", f"rc:c:{draft.draft_id}"))
        await self.api.send(chat_id, words.receipt_text(draft), buttons)

    async def _receipt_button(
        self, cb: dict, chat_id: str, message_id: int | None, action: str, draft_id: str
    ) -> None:
        service = self.state.receipts
        await self.api.answer_callback(cb["id"])
        if message_id:
            await self.api.clear_buttons(chat_id, message_id)
        if action == "c":
            service.cancel(draft_id)
            await self.api.send(chat_id, "Cancelled. Nothing was saved.")
            return
        if action == "t":  # which expense? the likeliest few, to pick from
            draft = service.draft(draft_id)
            if draft is None:
                await self.api.send(chat_id, "That receipt is no longer waiting. Send it again.")
                return
            found = service.attachable(draft.total, draft.date)
            lines = ["Which expense is this receipt for? The expense itself is not changed."]
            lines += [f"{n}) {words.expense_line(x)}" for n, x in enumerate(found, start=1)]
            buttons = [(str(n), f"rc:a:{draft_id}:{x.id}") for n, x in enumerate(found, start=1)]
            buttons.append(("Cancel", f"rc:c:{draft_id}"))
            await self.api.send(chat_id, "\n".join(lines), buttons)
            return
        if action == "a":  # attach to the expense that was picked
            draft_id, _, expense_id = draft_id.partition(":")
            try:
                done = service.commit_draft(draft_id, split=False, expense_id=expense_id)
            except (Invalid, Conflict, NotFound) as exc:
                await self.api.send(chat_id, f"Not saved: {exc}")
                return
            await self.api.send(chat_id, words.receipt_attached_text(done))
            return
        if action == "f":  # this one receipt goes to the frontier model, because it was asked
            await self.api.typing(chat_id)
            try:
                draft = await service.reread_with_frontier(draft_id)
            except ReceiptRejected as exc:
                await self.api.send(chat_id, f"I couldn't read it again: {exc}")
                return
            await self._show_receipt(chat_id, draft)
            return
        try:
            done = service.commit_draft(draft_id, split=action == "s")
        except (Invalid, Conflict, NotFound) as exc:
            await self.api.send(chat_id, f"Not saved: {exc}")
            return
        await self.api.send(chat_id, words.receipt_saved_text(done))

    # -- the health setup: questions one at a time, saved on the last button ------------------

    def _setup_key(self, chat_id: str) -> str:
        return f"{self.id}:{chat_id}"

    async def _setup_out(self, chat_id: str, reply: SetupReply) -> None:
        rows = [[(label, f"hs:{reply.step}:{value}") for label, value in row]
                for row in reply.buttons]  # fmt: skip
        await self.api.send(chat_id, reply.text, rows or None)

    async def _start_setup(self, chat_id: str, topic: str) -> None:
        chat = self._chat(chat_id)
        if not chat or not chat.person:
            await self.api.send(chat_id, "Who is this chat for? Choose the person in Elsa → "
                                "Settings → Telegram, then say “health setup” again.")  # fmt: skip
            return
        try:
            reply = self.state.health_setup.start(self._setup_key(chat_id), chat.person, topic)
        except HealthProblem as exc:
            await self.api.send(chat_id, str(exc))
            return
        await self._setup_out(chat_id, reply)

    async def _setup_answer(self, chat_id: str, text: str, step: str | None = None) -> None:
        try:
            reply = self.state.health_setup.answer(self._setup_key(chat_id), text, step)
        except HealthProblem as exc:
            self.state.health_setup.stop(self._setup_key(chat_id))
            await self.api.send(chat_id, f"Not saved: {exc}")
            return
        await self._setup_out(chat_id, reply)

    async def _setup_button(self, cb: dict, chat_id: str, message_id, rest: str) -> None:
        step, _, value = rest.partition(":")
        await self.api.answer_callback(cb["id"])
        if message_id:
            await self.api.clear_buttons(chat_id, message_id)
        await self._setup_answer(chat_id, value, step)

    # -- the guide: a welcome with a button per topic, and each topic with things to try ----

    async def _guide(self, chat_id: str, key: str) -> None:
        chat = self._chat(chat_id)
        name = (chat.person or chat.name) if chat else ""
        shown = guide.topic(key, telegram=True) if key else guide.welcome(name, telegram=True)
        await self.api.send(chat_id, guide.text(shown), _guide_buttons(shown))

    async def _guide_button(self, chat_id: str, rest: str) -> None:
        """The guide's buttons stay on their message, so a topic can be opened after another.
        A "try" button asks its read-only question as if it was typed."""
        what, _, arg = rest.partition(":")
        if what == "t" and arg in guide.BY_KEY:
            await self._guide(chat_id, arg)
        elif what == "r":
            key, _, n = arg.partition(":")
            tries = guide.BY_KEY[key].tries if key in guide.BY_KEY else []
            if n.isdigit() and int(n) < len(tries):
                await self._ask(chat_id, tries[int(n)][1])
        elif what == "hs":
            await self._start_setup(chat_id, arg)
        else:
            await self._guide(chat_id, "")

    async def _ask(self, chat_id: str, text: str) -> None:
        setup = self.state.health_setup
        if setup.active(self._setup_key(chat_id)):  # an answer to the question just asked
            await self._setup_answer(chat_id, text)
            return
        asking = help_words.parse(text)
        if asking is not None:  # "hi Elsa", "expenses", "help with health": the guide
            await self._guide(chat_id, asking)
            return
        topic = health_words.setup(text)
        if topic is not None:  # "health setup", "update my health data", "health setup height"
            await self._start_setup(chat_id, topic)
            return
        if health_words.calories_without_food(text):  # "add calories"
            await self.api.send(chat_id, words.CALORIES_HOW)
            return
        await self.api.typing(chat_id)
        try:
            chat = self._chat(chat_id)
            resp = await self.state.commands.handle(
                text[:300],
                mail_ok=bool(chat and chat.mail),
                here=self._where(chat_id),
                speaker=chat.person if chat else "",
            )
        except NeedleUnavailable:
            await self.api.send(chat_id, "I'm still starting up. Try again in a minute.")
            return
        if resp.note:  # e.g. no internet: Elsa's own rules answered
            await self.api.send(chat_id, f"⚠ {resp.note}")
        last = len(resp.items) - 1
        for i, item in enumerate(resp.items):
            if isinstance(item, Refusal):
                await self.api.send(chat_id, words.refusal_text(item))
            elif isinstance(item, Saved):
                await self.api.send(chat_id, words.saved_text(item))
            elif isinstance(item, Result):
                rate = [("👍", f"rv:{resp.id}:1"), ("👎", f"rv:{resp.id}:0")]
                await self._result(chat_id, item, resp.id, rate if resp.rate and i == last else [])
            elif isinstance(item, Card):
                key = f"{resp.id}:{i}"
                self._cards[key] = (chat_id, item)
                while len(self._cards) > KEEP_CARDS:
                    self._cards.pop(next(iter(self._cards)))
                await self.api.send(
                    chat_id,
                    words.card_text(item),
                    [("✓ Yes", f"y:{key}"), ("✗ Cancel", f"n:{key}")],
                )

    async def _location(self, chat_id: str, loc: dict) -> None:
        """A shared location: where routes start for the next hour. Kept in memory only, and
        sent to SL only when a route is asked for."""
        try:
            lat, lon = float(loc["latitude"]), float(loc["longitude"])
        except (KeyError, TypeError, ValueError):
            await self.api.send(chat_id, "I couldn't read that location.")
            return
        self._here[chat_id] = (lat, lon, time.monotonic())
        await self.api.send(
            chat_id,
            f"📍 Got it. For the next {HERE_MINUTES} minutes, routes start from here. Ask “next "
            "bus to Odenplan” or “how do I get to …”.",
        )

    def _where(self, chat_id: str) -> tuple[float, float] | None:
        found = self._here.get(chat_id)
        if found and time.monotonic() - found[2] < HERE_MINUTES * 60:
            return found[0], found[1]
        self._here.pop(chat_id, None)
        return None

    async def _routes_out(self, chat_id: str, routes: Routes) -> None:
        self._routes[routes.id] = (chat_id, routes)
        while len(self._routes) > KEEP_CARDS:
            self._routes.pop(next(iter(self._routes)))
        buttons = [(f"{n}) {o.depart:%H:%M} → {o.arrive:%H:%M}", f"rt:{routes.id}:{n - 1}")
                   for n, o in enumerate(routes.options, start=1)]  # fmt: skip
        await self.api.send(chat_id, words.routes_text(routes), buttons)

    async def _route_button(self, cb: dict, chat_id: str, rest: str) -> None:
        route_id, _, pick = rest.partition(":")
        index, _, remind = pick.partition(":")
        shown_in, routes = self._routes.get(route_id, ("", None))
        await self.api.answer_callback(cb["id"])
        if routes is None or shown_in != chat_id or not index.isdigit():
            await self.api.send(chat_id, "That route has expired. Ask again.")
            return
        option = routes.options[min(int(index), len(routes.options) - 1)]
        if not remind:
            buttons = []
            if option.leave_at > self.state.clock():
                buttons = [(f"⏰ Remind me at {option.leave_at:%H:%M} to leave",
                            f"rt:{route_id}:{index}:r")]  # fmt: skip
            await self.api.send(chat_id, words.route_steps_text(routes, option), buttons)
            return
        try:
            r = self.state.actions.add_reminder(ReminderIn(
                kind="once", date=option.leave_at.date(),
                time=option.leave_at.time().replace(second=0, microsecond=0),
                text=f"Leave for {routes.end} ({option.summary}, {option.depart:%H:%M})"[:200],
            ))  # fmt: skip
        except (Invalid, Conflict, ValidationError) as exc:
            await self.api.send(chat_id, f"Not saved: {exc}")
            return
        await self.api.send(chat_id, f"✓ Reminder set for {option.leave_at:%H:%M}: “{r.text}”.")

    async def _result(
        self, chat_id: str, r: Result, command_id: str = "", rate: list | None = None
    ) -> None:
        """`rate`: 👍/👎 buttons under the answer, for training a local model later."""
        if r.routes is not None:
            await self._routes_out(chat_id, r.routes)
            return
        if r.food is not None:  # a meal's calories: the same card as a food photo
            await self._show_food(chat_id, r.food)
            return
        if r.ask:
            await self.api.typing(chat_id)
            await self.api.send(chat_id, await self._answer(r.ask, command_id), rate or None)
        elif r.search is not None:
            await self.api.typing(chat_id)
            await self.api.send(chat_id, await self._search(r.search), rate or None)
        else:
            await self.api.send(chat_id, words.result_text(r, self.state.clock().date()),
                                rate or None)  # fmt: skip

    async def _rate_button(self, cb: dict, chat_id: str, message_id, rest: str) -> None:
        command_id, _, good = rest.partition(":")
        await self.api.answer_callback(cb["id"])
        if message_id:
            await self.api.clear_buttons(chat_id, message_id)
        if not self.state.commands.rate(command_id, good == "1", "telegram"):
            await self.api.send(chat_id, "That answer is too old to rate.")
        elif good == "1":
            await self.api.send(chat_id, "Thanks! 👍 Noted.")
        else:
            await self.api.send(chat_id, "Thanks, noted. 👎 Say it in other words, or tell me "
                                "what you wanted, and I'll try again.")  # fmt: skip

    async def _answer(self, question: str, command_id: str = "") -> str:
        try:
            pieces = self.state.chat.stream(question, command_id or None)
            text = "".join([p async for p in pieces]).strip()
        except LLMUnavailable as exc:
            return f"I can't think right now: {exc}"
        return words.plain(text) or "I have nothing to say about that."

    async def _search(self, query: str) -> str:
        state = self.state
        stamp = state.clock().isoformat(timespec="seconds")
        try:
            result = await state.perplexity.search(query)
        except SearchError as exc:
            state.search_log.append({"at": stamp, "query": query, "error": exc.kind,
                                     "via": "telegram"})  # fmt: skip
            return str(exc)
        state.search_log.append({"at": stamp, "query": query, "sources": len(result.sources),
                                 "via": "telegram"})  # fmt: skip
        text = result.answer
        if result.sources:
            text += "\n\nSources:\n" + "\n".join(
                f"• {s.title}\n  {s.url}" for s in result.sources[:3]
            )
        return text

    # -- buttons ---------------------------------------------------------------------------

    async def _callback(self, cb: dict) -> None:
        msg = cb.get("message") or {}
        chat_id = str((msg.get("chat") or {}).get("id", ""))
        data = str(cb.get("data", ""))
        if self._chat(chat_id) is None:
            await self.api.answer_callback(cb["id"])
            return
        kind, _, rest = data.partition(":")
        if kind in ("y", "n"):
            await self._card_button(cb, chat_id, msg.get("message_id"), kind == "y", rest)
        elif kind == "d":
            await self._done_button(cb, chat_id, msg.get("message_id"), rest)
        elif kind == "rt":
            await self._route_button(cb, chat_id, rest)
        elif kind == "ph":
            await self._photo_button(cb, chat_id, msg.get("message_id"), rest)
        elif kind == "fd":
            await self._food_button(cb, chat_id, msg.get("message_id"), rest)
        elif kind == "hs":
            await self._setup_button(cb, chat_id, msg.get("message_id"), rest)
        elif kind == "hn":
            await self._health_button(cb, chat_id, msg.get("message_id"), rest)
        elif kind == "gd":
            await self.api.answer_callback(cb["id"])
            await self._guide_button(chat_id, rest)
        elif kind == "rv":
            await self._rate_button(cb, chat_id, msg.get("message_id"), rest)
        elif kind == "rc":
            action, _, draft_id = rest.partition(":")
            await self._receipt_button(cb, chat_id, msg.get("message_id"), action, draft_id)
        else:
            await self.api.answer_callback(cb["id"])

    async def _card_button(
        self, cb: dict, chat_id: str, message_id: int | None, yes: bool, key: str
    ) -> None:
        shown_in, card = self._cards.get(key, ("", None))
        if card is not None and shown_in == chat_id:  # only the person it was shown to
            del self._cards[key]
        else:
            card = None
        await self.api.answer_callback(cb["id"])
        if message_id:
            await self.api.clear_buttons(chat_id, message_id)
        if card is None:
            await self.api.send(chat_id, "That button has expired. Send the request again.")
            return
        command_id = key.rsplit(":", 1)[0]
        commands = self.state.commands
        if not yes:
            commands.cancel(CancelIn(command_id=command_id, tool=card.tool))
            await self.api.send(chat_id, "Cancelled.")
            return
        try:
            item = await commands.confirm(_confirm_body(command_id, card))
        except ValidationError as exc:
            missing = "; ".join(sorted({str(e["loc"][-1]) for e in exc.errors()}))
            await self.api.send(
                chat_id, f"I can't save that yet, something is missing or wrong ({missing}). "
                "Say it again with the details, or use the app."
            )  # fmt: skip
            return
        except (Invalid, Conflict, NotFound) as exc:
            await self.api.send(chat_id, f"Not saved: {exc}")
            return
        if isinstance(item, Saved):
            await self.api.send(chat_id, words.saved_text(item))
        else:
            await self._result(chat_id, item)

    async def _done_button(self, cb: dict, chat_id: str, message_id: int | None, rid: str) -> None:
        try:
            self.state.actions.set_reminder_done(rid, True, self.state.clock().date())
            note = "Done ✓"
        except (NotFound, Invalid) as exc:
            note = str(exc)
        await self.api.answer_callback(cb["id"], note)
        if message_id:
            await self.api.clear_buttons(chat_id, message_id)

    # -- messages out ----------------------------------------------------------------------

    async def notify(
        self, chat_id: str, text: str, buttons: list[tuple[str, str]] | None = None
    ) -> None:
        """To one connected chat. Raises TelegramError (the caller decides whether to retry)."""
        if self._chat(chat_id) is None:
            raise TelegramError("That chat is not connected.", "no_chat")
        await self.api.send(chat_id, text, buttons)

    async def tick(self, sent: dict) -> None:
        """Every minute: send today's briefing once, and reminders as they fall due, to each
        person of this bot who has that switched on. One person's failure does not hold up
        the others."""
        now = self.state.clock()
        for chat in self.chats():
            try:
                if chat.notify_briefing:
                    await self._briefing_to(chat, now, sent)
                if chat.notify_reminders:
                    await self._reminders_to(chat, now, sent)
                if chat.notify_reminders and chat.person:
                    await self._health_to(chat, now, sent)
            except TelegramError as exc:
                self.error = str(exc)
                log.warning("Telegram message not sent (bot %s): %s", self.id, exc)

    async def _briefing_to(self, chat: Chat, now: datetime, sent: dict) -> None:
        today, key = now.date().isoformat(), f"{self.id}:{chat.id}"
        if sent["briefing"].get(key) == today:
            return
        briefing = self.state.briefing.today()
        if briefing:
            checkin = None
            if chat.person:  # the person's own check-in: yesterday, today's aim, encouragement
                try:
                    checkin = await self.state.health_coach.checkin(chat.person, now.date())
                except Exception:
                    log.exception("Health check-in failed")
            # with a check-in, the health line is in it rather than in the briefing
            await self.notify(chat.id, words.briefing_text(briefing, "" if checkin else
                                                           chat.person))  # fmt: skip
            sent["briefing"][key] = today
            self.hub.save_sent(sent)
            if checkin:
                await self.notify(chat.id, *checkin)

    async def _health_to(self, chat: Chat, now: datetime, sent: dict) -> None:
        """The person's own health reminders (meals, a walk, water and breaks, the report card
        at night), as they fall due; the coach leaves out what is already done or snoozed."""
        done, today = sent["health"], now.date().isoformat()
        try:
            nudges = self.state.health_coach.due(chat.person, now)
        except HealthProblem:
            return
        for n in nudges:
            key = f"{self.id}:{chat.id}:{n.key}"
            if done.get(key) == today:
                continue
            await self.notify(chat.id, n.text, n.buttons or None)
            done[key] = today
            self.hub.save_sent(sent)

    async def _health_button(self, cb: dict, chat_id: str, message_id, rest: str) -> None:
        action, _, arg = rest.partition(":")
        await self.api.answer_callback(cb["id"])
        if message_id:
            await self.api.clear_buttons(chat_id, message_id)
        chat = self._chat(chat_id)
        if not chat or not chat.person:
            await self.api.send(chat_id, "Who is this chat for? Choose the person in Elsa → "
                                "Settings → Telegram.")  # fmt: skip
            return
        buttons = None
        try:
            text = self.state.health_coach.act(chat.person, action, arg)
        except HealthProblem as exc:
            text = f"Not saved: {exc}"
        if isinstance(text, tuple):  # with buttons: "Remove …?", "Resume now"
            text, buttons = text
        await self.api.send(chat_id, text, buttons)

    async def _reminders_to(self, chat: Chat, now: datetime, sent: dict) -> None:
        done = sent["reminders"]
        today = now.date()
        for r in svc.reminders_for(
            today, self.state.store.reminders().items, self.state.settings.week_start
        ):
            key = f"{self.id}:{chat.id}:{r.id}"
            if r.done or r.overdue or r.time is None or done.get(key) == today.isoformat():
                continue
            due = datetime.combine(today, r.time, tzinfo=now.tzinfo)
            if due > now:
                continue
            if now - due <= timedelta(hours=REMINDER_LATE_H):
                text = f"⏰ {r.time:%H:%M}  {r.text}"
                await self.notify(chat.id, text, [("✓ Done", f"d:{r.id}")])
            done[key] = today.isoformat()
            self.hub.save_sent(sent)


def _is_pdf(m: dict) -> bool:
    return (m.get("document") or {}).get("mime_type") == "application/pdf"


def _receipt_file(m: dict) -> str | None:
    """The file id of a photo (its largest size) or of a PDF / image sent as a file."""
    if photos := m.get("photo"):
        return str(max(photos, key=lambda p: p.get("file_size") or 0).get("file_id") or "") or None
    doc = m.get("document") or {}
    if (
        str(doc.get("mime_type", "")).startswith("image/")
        or doc.get("mime_type") == "application/pdf"
    ):
        return str(doc.get("file_id") or "") or None
    return None


def _is_keyed(key: str) -> bool:
    """New state keys start with the bot (b1:...); the first version's were the chat id."""
    head, colon, _ = key.partition(":")
    return bool(colon) and head.startswith("b") and head[1:].isdigit()


class TelegramHub:
    """All the bots. They are independent; this only keeps the list, the daily bookkeeping and
    the one-minute tick."""

    def __init__(self, state: Any, polling: bool = True):
        self.state = state
        self.polling = polling
        self.secrets = state.secrets
        self.probe = Telegram(state.http)  # checks a token before it is kept
        self._runners: dict[str, BotRunner] = {}
        self._prefs_path: Path = state.settings.app_data_dir / "telegram.json"
        self._sent_path: Path = state.settings.app_data_dir / "cache" / "telegram-sent.json"

    # -- the list of bots ------------------------------------------------------------------

    def records(self) -> list[BotRecord]:
        raw = self.secrets.get(BOTS_NAME)
        if raw is None:
            return self._migrate()
        try:
            return [BotRecord.model_validate(r) for r in json.loads(raw)]
        except ValueError:
            return []

    def _migrate(self) -> list[BotRecord]:
        """The first versions had one bot (one token, its chats): it becomes bot b1."""
        token = self.secrets.get(TOKEN_NAME)
        if not token:
            return []
        chats: list[Chat] = []
        try:
            chats = [
                Chat.model_validate(c) for c in json.loads(self.secrets.get(CHATS_NAME) or "[]")
            ]
        except ValueError:
            chats = []
        if not chats and (legacy := self.secrets.get(CHAT_NAME)):
            chats = [Chat(id=legacy)]
        try:
            name = TelegramPrefs.model_validate_json(
                self._prefs_path.read_text("utf-8")
            ).bot_username
        except (OSError, ValueError):
            name = ""
        records = [BotRecord(id="b1", token=token, username=name, chats=chats)]
        self._save(records)
        for old in (TOKEN_NAME, CHATS_NAME, CHAT_NAME):
            self.secrets.delete(old)
        return records

    def _save(self, records: list[BotRecord]) -> None:
        self.secrets.set(BOTS_NAME, json.dumps([r.model_dump() for r in records]))

    def record(self, bot_id: str) -> BotRecord | None:
        return next((r for r in self.records() if r.id == bot_id), None)

    def set_chats(self, bot_id: str, chats: list[Chat]) -> None:
        records = self.records()
        for r in records:
            if r.id == bot_id:
                r.chats = chats
        self._save(records)

    def bot(self, bot_id: str) -> BotRunner:
        record = self.record(bot_id)
        if record is None:
            raise TelegramError("That bot is not connected.", "no_bot")
        if bot_id not in self._runners:
            self._runners[bot_id] = BotRunner(self, bot_id, record.token)
        return self._runners[bot_id]

    def bots(self) -> list[BotRunner]:
        return [self.bot(r.id) for r in self.records()]

    def status(self) -> dict:
        return {"bots": [b.status() for b in self.bots()], "max_bots": MAX_BOTS}

    async def add_bot(self, token: str) -> str:
        """Checks the token with Telegram first; a wrong one is never stored."""
        if len(self.records()) >= MAX_BOTS:
            raise TelegramError(f"Up to {MAX_BOTS} bots can be connected.", "too_many")
        me = await self.probe.get_me(token)
        username = me.get("username") or ""
        for r in self.records():
            if r.token == token or (username and r.username == username):
                raise TelegramError("That bot is already connected.", "duplicate")
        used = {r.id for r in self.records()}
        bot_id = next(f"b{n}" for n in range(1, 100) if f"b{n}" not in used)
        self._save([*self.records(), BotRecord(id=bot_id, token=token, username=username)])
        await self.bot(bot_id).start()
        return bot_id

    async def remove_bot(self, bot_id: str) -> None:
        runner = self.bot(bot_id)
        await runner.stop()
        self._save([r for r in self.records() if r.id != bot_id])
        self._runners.pop(bot_id, None)
        sent = self._sent()  # forget what was sent through it, so a new bot starts clean
        for kind in ("briefing", "reminders", "health"):
            sent[kind] = {k: v for k, v in sent[kind].items() if not k.startswith(f"{bot_id}:")}
        self.save_sent(sent)

    async def start(self) -> None:
        for bot in self.bots():
            await bot.start()

    async def stop(self) -> None:
        for bot in list(self._runners.values()):
            await bot.stop()

    # -- what was sent today ---------------------------------------------------------------

    def _sent(self) -> dict:
        try:
            data = json.loads(self._sent_path.read_text("utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        out: dict = {}
        for kind in ("briefing", "reminders", "health"):
            found = data.get(kind) if isinstance(data.get(kind), dict) else {}
            # State from before there were several bots belongs to the first one.
            out[kind] = {(k if _is_keyed(k) else f"b1:{k}"): v for k, v in found.items()}
        return out

    def save_sent(self, data: dict) -> None:
        self._sent_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._sent_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), "utf-8")
        tmp.replace(self._sent_path)

    async def tick(self) -> None:
        sent = self._sent()
        for bot in self.bots():
            await bot.tick(sent)


def _confirm_body(command_id: str, card: Card) -> ConfirmIn:
    """The card as it was shown, as the same input the forms send (so the same validation)."""
    fields: dict[str, Any] = {}
    if card.event:
        fields["event"] = EventIn(**card.event.model_dump())
    if card.reminder:
        fields["reminder"] = ReminderIn(**card.reminder.model_dump())
    if card.expense:
        fields["expense"] = ExpenseIn(**card.expense.model_dump())
    if card.note:
        fields["note"] = NoteIn(**card.note.model_dump())
    if card.meal:
        fields["meal"] = MealIn(**card.meal.model_dump())
    if card.mail_draft:
        d = card.mail_draft
        fields["mail_draft"] = MailDraftIn(to=d.to, subject=d.subject, body=d.body)
    return ConfirmIn(command_id=command_id, tool=card.tool, read_args=card.read_args, **fields)


def _guide_buttons(g: guide.Guide) -> list[list[tuple[str, str]]]:
    """The welcome: a button per topic, three to a row. A topic: its questions to try (and the
    health setup for health), then back to every topic."""
    if g.topic is None:
        topics = [(f"{t.icon} {t.name}", f"gd:t:{t.key}") for t in g.topics]
        return [topics[i : i + 3] for i in range(0, len(topics), 3)]
    t = g.topic
    rows = [[(f"▶ {guide.try_label(t.key, n)}", f"gd:r:{t.key}:{n}") for n in range(len(t.tries))]]
    if t.key == "health":
        rows.append([("🩺 Health setup", "gd:hs:"), ("⏰ Set reminders", "gd:hs:reminders")])
    rows.append([("⬅ All topics", "gd:m")])
    return [row for row in rows if row]
