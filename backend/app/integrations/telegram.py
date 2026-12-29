"""Telegram Bot API: the few calls Elsa needs.

Elsa asks Telegram for new messages (long polling), so nothing on the home network is opened
to the internet. The bot token is in every request URL, so errors are rewritten here and never
carry the URL: a token must not reach a log or an API response.
"""

import logging
from typing import Any

import httpx

log = logging.getLogger(__name__)

API = "https://api.telegram.org"
BOTS_NAME = "telegram_bots"  # JSON list of the bots: token, name and the people of each
# Kept only to move an older install over (one bot, one token, its chats):
TOKEN_NAME = "telegram_bot_token"
CHAT_NAME = "telegram_chat_id"
CHATS_NAME = "telegram_chats"
MAX_TEXT = 4000  # Telegram allows 4096 characters per message
POLL_SECONDS = 25
MAX_FILE_BYTES = 1_500_000  # a 30 s voice note is about 120 kB; this only stops the odd huge file


class TelegramError(Exception):
    """The message is written for the user and never contains the token."""

    def __init__(self, message: str, kind: str):
        super().__init__(message)
        self.kind = kind  # no_token | bad_token | offline | rate_limited | error


class Telegram:
    """One bot's connection. `token` is that bot's; a probe without one only checks tokens."""

    def __init__(self, http: httpx.AsyncClient, token: str | None = None):
        self.http, self.token = http, token

    async def call(
        self, method: str, params: dict[str, Any] | None = None, token: str | None = None
    ):
        token = token or self.token
        if not token:
            raise TelegramError("Add a Telegram bot token on the Settings page.", "no_token")
        try:
            resp = await self.http.post(
                f"{API}/bot{token}/{method}",
                json=params or {},
                timeout=POLL_SECONDS + 15 if method == "getUpdates" else 15,
            )
        except httpx.TimeoutException as exc:
            raise TelegramError("Telegram did not answer in time.", "offline") from exc
        except httpx.HTTPError as exc:  # the text of these has the URL, so it is dropped
            raise TelegramError(
                "Could not reach Telegram. Is the internet connection up?", "offline"
            ) from exc
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code in (401, 404):
            raise TelegramError("Telegram does not accept this bot token.", "bad_token")
        if resp.status_code == 429:
            raise TelegramError(
                "Telegram asks to slow down; try again in a minute.", "rate_limited"
            )
        if resp.status_code >= 400 or not body.get("ok"):
            what = str(body.get("description") or f"HTTP {resp.status_code}")
            raise TelegramError(f"Telegram refused the request: {what}", "error")
        return body.get("result")

    async def get_me(self, token: str | None = None) -> dict:
        return await self.call("getMe", token=token)

    async def get_updates(self, offset: int | None) -> list[dict]:
        params: dict[str, Any] = {
            "timeout": POLL_SECONDS,
            "allowed_updates": ["message", "callback_query"],
        }
        if offset is not None:
            params["offset"] = offset
        return await self.call("getUpdates", params)

    async def send(self, chat_id: int | str, text: str, buttons: list | None = None) -> None:
        """Plain text (no Markdown, so nothing in my data can break the message). `buttons`:
        [(label, data), …] in one row, or rows of them: [[(label, data), …], …]."""
        params: dict[str, Any] = {"chat_id": chat_id, "text": text[:MAX_TEXT] or "…"}
        if buttons:
            rows = buttons if isinstance(buttons[0], list) else [buttons]
            params["reply_markup"] = {
                "inline_keyboard": [
                    [{"text": t, "callback_data": d} for t, d in row] for row in rows
                ]  # fmt: skip
            }
        await self.call("sendMessage", params)

    async def answer_callback(self, callback_id: str, text: str = "") -> None:
        await self.call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text})

    async def clear_buttons(self, chat_id: int | str, message_id: int) -> None:
        try:
            await self.call(
                "editMessageReplyMarkup",
                {"chat_id": chat_id, "message_id": message_id, "reply_markup": {}},
            )
        except TelegramError as exc:  # e.g. the message is too old to edit; not worth failing
            log.info("Could not remove the buttons: %s", exc)

    async def typing(self, chat_id: int | str) -> None:
        try:
            await self.call("sendChatAction", {"chat_id": chat_id, "action": "typing"})
        except TelegramError:
            pass

    async def download(self, file_id: str, max_bytes: int = MAX_FILE_BYTES) -> bytes:
        """A file a person sent (a voice note, a receipt). The file URL has the token too, so
        errors here are rewritten like the rest."""
        info = await self.call("getFile", {"file_id": file_id})
        path, size = info.get("file_path"), int(info.get("file_size") or 0)
        if not path or size > max_bytes:
            raise TelegramError("That file is too large.", "error")
        token = self.token
        try:
            resp = await self.http.get(f"{API}/file/bot{token}/{path}", timeout=30)
        except httpx.HTTPError as exc:
            raise TelegramError("Could not download the file from Telegram.", "offline") from exc
        if resp.status_code >= 400 or len(resp.content) > max_bytes:
            raise TelegramError("Telegram would not give me that file.", "error")
        return resp.content
