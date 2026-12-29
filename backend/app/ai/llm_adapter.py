"""The only module that talks to the language model server (Ollama for now).

PROJECT.md §3 principle 9: a move to a Pi 5 or an AI HAT changes this module only.
Principle 7: one model call at a time, so a second question waits for the first.
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx

KEEP_ALIVE = "1h"


@dataclass
class ModelStatus:
    name: str
    reachable: bool
    available: bool
    error: str | None = None


class LLMUnavailable(RuntimeError):
    """Ollama is stopped, the model is missing, or it stopped answering. The message is
    written for the user."""


async def check_model(client: httpx.AsyncClient, base_url: str, model: str) -> ModelStatus:
    """Ask Ollama which models it has. Never raises: a stopped Ollama is a normal state."""
    try:
        resp = await client.get(f"{base_url.rstrip('/')}/api/tags")
        resp.raise_for_status()
        names = {m.get("name") for m in resp.json().get("models", [])}
    except (httpx.HTTPError, ValueError) as exc:
        return ModelStatus(model, reachable=False, available=False, error=type(exc).__name__)
    return ModelStatus(model, reachable=True, available=model in names)


class LLM:
    def __init__(
        self,
        client: httpx.AsyncClient,
        base_url: str,
        model: str,
        timeout_s: float = 180.0,
        num_ctx: int = 2048,  # keeps qwen2.5:0.5b inside the 2 GB RAM budget
    ):
        self.client = client
        self.url = f"{base_url.rstrip('/')}/api/chat"
        self.model = model
        self.timeout = httpx.Timeout(timeout_s, connect=3.0)
        self.num_ctx = num_ctx
        self._lock: asyncio.Lock | None = None
        self.last_first_token_ms: int | None = None

    async def stream(
        self, messages: list[dict], max_tokens: int = 300, temperature: float = 0.2
    ) -> AsyncIterator[str]:
        """Yield the answer piece by piece. Raises LLMUnavailable before the first piece if
        the model cannot answer at all."""
        if self._lock is None:
            self._lock = asyncio.Lock()
        body = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            # Ollama unloads a model after 5 idle minutes; reloading Qwen from the SD card took
            # 45-130 s before the first word. Keep it for an hour (about 0.4 GB of RAM).
            "keep_alive": KEEP_ALIVE,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "num_ctx": self.num_ctx,
            },
        }
        async with self._lock:
            start = time.monotonic()
            first = True
            try:
                async with self.client.stream(
                    "POST", self.url, json=body, timeout=self.timeout
                ) as resp:
                    if resp.status_code == 404:
                        raise LLMUnavailable(
                            f"The model {self.model} is not installed in Ollama "
                            f"(ollama pull {self.model})."
                        )
                    if resp.status_code >= 400:
                        raise LLMUnavailable(f"Ollama answered with an error ({resp.status_code}).")
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            chunk = json.loads(line)
                        except ValueError:
                            continue
                        if chunk.get("error"):
                            raise LLMUnavailable(f"Ollama: {chunk['error']}")
                        piece = (chunk.get("message") or {}).get("content", "")
                        if piece:
                            if first:
                                self.last_first_token_ms = round((time.monotonic() - start) * 1000)
                                first = False
                            yield piece
                        if chunk.get("done"):
                            break
            except httpx.ConnectError as exc:
                raise LLMUnavailable("Qwen is not available: Ollama is not running.") from exc
            except httpx.TimeoutException as exc:
                raise LLMUnavailable("Qwen took too long to answer.") from exc
            except httpx.HTTPError as exc:
                raise LLMUnavailable(f"Qwen is not available ({type(exc).__name__}).") from exc

    async def complete(self, messages: list[dict], max_tokens: int = 300) -> str:
        return "".join([p async for p in self.stream(messages, max_tokens)]).strip()
