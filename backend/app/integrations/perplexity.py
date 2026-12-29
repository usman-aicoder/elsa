"""Web search through Perplexity. The only feature that sends my text outside the home network,
so it runs only after a card has shown the exact query (or from the search box on purpose).
The key is read from secrets.json per request and never logged or put in an error message."""

import logging
import re

import httpx
from pydantic import BaseModel

from app.services.secrets import SecretStore

log = logging.getLogger(__name__)

URL = "https://api.perplexity.ai/chat/completions"
KEY_NAME = "perplexity_api_key"
MAX_SOURCES = 6


class SearchError(Exception):
    """The message is written for the user and never contains the key."""

    def __init__(self, message: str, kind: str):
        super().__init__(message)
        self.kind = kind  # no_key | bad_key | offline | rate_limited | error


class Source(BaseModel):
    title: str
    url: str


class SearchResult(BaseModel):
    query: str
    answer: str
    sources: list[Source]


def plain(text: str) -> str:
    """Perplexity writes Markdown; the answer is shown as plain text with the sources listed
    below it, so drop the bold/italic marks and the [1] citation numbers."""
    text = re.sub(r"[ \t]*\[\d+\](?:\[\d+\])*", "", text)
    text = re.sub(r"(\*\*|__)(.+?)\1", r"\2", text)
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
    return re.sub(r"[ \t]+([.,;:!?])", r"\1", text).strip()


def parse(data: dict, query: str) -> SearchResult:
    answer = plain(data["choices"][0]["message"]["content"])
    sources = [
        Source(title=str(r.get("title") or r["url"]), url=str(r["url"]))
        for r in data.get("search_results") or []
        if isinstance(r, dict) and str(r.get("url", "")).startswith("http")
    ]
    if not sources:
        sources = [
            Source(title=u, url=u)
            for u in data.get("citations") or []
            if isinstance(u, str) and u.startswith("http")
        ]
    return SearchResult(query=query, answer=answer, sources=sources[:MAX_SOURCES])


def _reason(resp: httpx.Response, key: str) -> str:
    """Perplexity's own error message (e.g. an unknown model), short and without the key."""
    try:
        body = resp.json()
    except ValueError:
        return ""
    err = body.get("error", body.get("detail")) if isinstance(body, dict) else None
    text = err.get("message", "") if isinstance(err, dict) else str(err or "")
    return " ".join(text.replace(key, "").split())[:200]


class Perplexity:
    def __init__(
        self, client: httpx.AsyncClient, secrets: SecretStore, model: str, timeout_s: float = 30
    ):
        self.client, self.secrets, self.model = client, secrets, model
        self.timeout = httpx.Timeout(timeout_s, connect=5.0)

    async def _post(
        self, key: str, messages: list[dict], max_tokens: int, extra: dict | None = None
    ) -> dict:
        body = {"model": self.model, "messages": messages, "max_tokens": max_tokens} | (extra or {})
        try:
            resp = await self.client.post(
                URL,
                headers={"Authorization": f"Bearer {key}"},
                json=body,
                timeout=self.timeout,
            )
        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            raise SearchError("No internet: Perplexity could not be reached.", "offline") from exc
        except httpx.HTTPError as exc:
            raise SearchError(
                f"Perplexity request failed ({type(exc).__name__}).", "error"
            ) from exc
        if resp.status_code in (401, 403):
            raise SearchError(
                "Perplexity rejected the key. Check it on the Settings page.", "bad_key"
            )
        if resp.status_code == 429:
            raise SearchError("Perplexity is rate limiting; try again in a minute.", "rate_limited")
        if resp.status_code >= 400:
            why = _reason(resp, key)
            raise SearchError(
                f"Perplexity answered with an error ({resp.status_code})"
                + (f": {why}" if why else "."),
                "error",
            )
        try:
            return resp.json()
        except ValueError as exc:
            raise SearchError("Perplexity sent an unreadable answer.", "error") from exc

    def _key(self) -> str:
        key = self.secrets.get(KEY_NAME)
        if not key:
            raise SearchError("Add a Perplexity key on the Settings page.", "no_key")
        return key

    async def search(self, query: str) -> SearchResult:
        messages = [
            {"role": "system", "content": "Answer briefly and factually in a few sentences."},
            {"role": "user", "content": query},
        ]
        data = await self._post(self._key(), messages, max_tokens=400)
        try:
            return parse(data, query)
        except (KeyError, IndexError, TypeError) as exc:
            raise SearchError("Perplexity sent an unexpected answer.", "error") from exc

    async def ask(
        self, system: str, user: str, max_tokens: int = 1500, recency: str | None = None
    ) -> SearchResult:
        """A search with our own instructions; the answer text is returned as written (for a
        caller that asked for JSON), with the sources. `recency`: "week", "month" …"""
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        extra = {"search_recency_filter": recency} if recency else None
        data = await self._post(self._key(), messages, max_tokens, extra)
        try:
            found = parse(data, user)
            return found.model_copy(update={"answer": data["choices"][0]["message"]["content"]})
        except (KeyError, IndexError, TypeError) as exc:
            raise SearchError("Perplexity sent an unexpected answer.", "error") from exc

    async def test(self) -> str:
        """A tiny request to check the stored key. Returns a message; raises SearchError."""
        await self._post(self._key(), [{"role": "user", "content": "Say OK."}], max_tokens=16)
        return "The key works."
