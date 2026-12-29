"""Settings → Telegram. A bot token goes in and never comes back out: the page sees each bot's
name, its people, and whether it is listening. Every bot is independent: its own token, its own
people and its own one-time pairing code."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints

from app.integrations.telegram import TelegramError
from app.services.telegram import BotRunner, TelegramHub

router = APIRouter(prefix="/api/settings/telegram", tags=["telegram"])

# BotFather tokens look like 123456789:AAH... (digits, a colon, 30-60 letters, digits, _ and -)
Token = Annotated[str, StringConstraints(strip_whitespace=True, min_length=20, max_length=100,
                                         pattern=r"^\d{5,15}:[A-Za-z0-9_-]{20,80}$")]  # fmt: skip

STATUS = {
    "no_token": 400, "bad_token": 400, "offline": 503, "rate_limited": 429, "error": 502,
    "no_chat": 404, "no_bot": 404, "too_many": 409, "duplicate": 409,
}  # fmt: skip


class ChatOut(BaseModel):
    id: str
    name: str
    notify_briefing: bool
    notify_reminders: bool
    mail: bool = False
    person: str = ""


class BotOut(BaseModel):
    id: str
    bot_username: str | None
    paired: bool
    chats: list[ChatOut]
    max_chats: int
    running: bool
    error: str | None
    pairing_code: str | None
    pairing_seconds_left: int
    pairing_link: str | None


class TelegramStatus(BaseModel):
    bots: list[BotOut]
    max_bots: int


class TokenIn(BaseModel):
    token: Token


class OptionsIn(BaseModel):
    notify_briefing: bool
    notify_reminders: bool
    mail: bool | None = None  # may read the Gmail and draft emails in this chat
    person: str | None = None  # which family member this chat is (their health only)


class TelegramTestOut(BaseModel):
    ok: bool
    message: str


def _hub(request: Request) -> TelegramHub:
    return request.app.state.telegram


def _bot(request: Request, bot_id: str) -> BotRunner:
    try:
        return _hub(request).bot(bot_id)
    except TelegramError as exc:
        raise _fail(exc) from exc


def _status(request: Request) -> TelegramStatus:
    s = _hub(request).status()
    bots = []
    for b in s["bots"]:
        link = None
        if b["pairing_code"] and b["bot_username"]:
            link = f"https://t.me/{b['bot_username']}?start={b['pairing_code']}"
        bots.append(BotOut(**b, pairing_link=link))
    return TelegramStatus(bots=bots, max_bots=s["max_bots"])


def _fail(exc: TelegramError) -> HTTPException:
    return HTTPException(status_code=STATUS[exc.kind], detail=str(exc))


@router.get("")
def get_status(request: Request) -> TelegramStatus:
    return _status(request)


@router.post("/bots", status_code=201)
async def add_bot(body: TokenIn, request: Request) -> TelegramStatus:
    """Connect one more bot (a person's own). The token is checked with Telegram first."""
    try:
        await _hub(request).add_bot(body.token)
    except TelegramError as exc:
        raise _fail(exc) from exc
    return _status(request)


@router.delete("/bots/{bot_id}", status_code=204)
async def remove_bot(bot_id: str, request: Request) -> Response:
    try:
        await _hub(request).remove_bot(bot_id)
    except TelegramError as exc:
        raise _fail(exc) from exc
    return Response(status_code=204)


@router.post("/bots/{bot_id}/pair")
def new_pairing_code(bot_id: str, request: Request) -> TelegramStatus:
    """A one-time code for one person of this bot (up to max_chats)."""
    try:
        _bot(request, bot_id).new_code()
    except TelegramError as exc:
        raise _fail(exc) from exc
    return _status(request)


@router.delete("/bots/{bot_id}/chats/{chat_id}", status_code=204)
def disconnect(bot_id: str, chat_id: str, request: Request) -> Response:
    try:
        _bot(request, bot_id).unpair(chat_id)
    except TelegramError as exc:
        raise _fail(exc) from exc
    return Response(status_code=204)


@router.put("/bots/{bot_id}/chats/{chat_id}/options")
def put_options(bot_id: str, chat_id: str, body: OptionsIn, request: Request) -> TelegramStatus:
    try:
        _bot(request, bot_id).set_options(
            chat_id, body.notify_briefing, body.notify_reminders, body.mail, body.person
        )
    except TelegramError as exc:
        raise _fail(exc) from exc
    return _status(request)


@router.post("/bots/{bot_id}/chats/{chat_id}/test")
async def send_test(bot_id: str, chat_id: str, request: Request) -> TelegramTestOut:
    try:
        bot = _bot(request, bot_id)
        await bot.notify(chat_id, "Hello from Elsa ✓ This chat is connected.")
    except TelegramError as exc:
        return TelegramTestOut(ok=False, message=str(exc))
    return TelegramTestOut(ok=True, message="Sent. Check your Telegram chat.")
