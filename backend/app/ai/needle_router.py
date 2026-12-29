"""Loads Needle once and asks it for proposals - never for actions.

Only `complete()` is used: it returns the proposed call without running anything. The
tools are plain schemas (app.ai.tools), so Needle has no function it could execute.
"""

import asyncio
import logging
import threading
import time
from collections.abc import Callable
from typing import Any, Literal

from app.ai.tools import SYSTEM, build_needle_style_tools, to_elsa

log = logging.getLogger(__name__)

NeedleState = Literal["disabled", "loading", "loaded", "error"]


class NeedleUnavailable(RuntimeError):
    pass


def needle_loader(categories: list[str]) -> Callable[[], Any]:
    def load() -> Any:
        import needle  # imported lazily: the package is only installed on the Pi

        # stateless: every command starts fresh (POC lesson).
        # auto_date off: the date would be fixed at load time and go stale after midnight;
        # dates stay as the user's words and app.ai.when resolves them per command.
        # Write tools worded like Needle's own examples: best in scripts/probe_needle.py
        # (variant D, PROJECT.md Phase 4 results). to_elsa() maps the names back.
        return needle.Needle(
            tools=build_needle_style_tools(categories),
            system=SYSTEM,
            stateless=True,
            auto_date=False,
        )

    return load


class NeedleRouter:
    def __init__(self, enabled: bool = True, loader: Callable[[], Any] | None = None):
        self._loader = loader or needle_loader([])
        self.agent: Any = None
        self.state: NeedleState = "loading" if enabled else "disabled"
        self.error: str | None = None
        self.load_seconds: float | None = None
        self._lock: asyncio.Lock | None = None

    def load(self) -> None:
        if self.state == "disabled":
            return
        start = time.monotonic()
        try:
            self.agent = self._loader()
            self.state = "loaded"
        except Exception as exc:  # any failure must leave the backend running
            log.exception("Needle failed to load")
            self.state, self.error = "error", f"{type(exc).__name__}: {exc}"
        self.load_seconds = round(time.monotonic() - start, 2)

    def load_in_background(self, before: Callable[[], None] | None = None) -> threading.Thread:
        """`before` runs first in the same thread: Whistle is loaded before Needle, the order
        Cactus documents for one engine holding both models."""

        def run() -> None:
            if before:
                before()
            self.load()

        thread = threading.Thread(target=run, name="needle-load", daemon=True)
        thread.start()
        return thread

    def status(self) -> dict[str, Any]:
        return {"state": self.state, "error": self.error, "load_seconds": self.load_seconds}

    def lock(self) -> asyncio.Lock:
        """The engine lock. Whistle (app.ai.speech) runs on the same engine, which is not
        thread-safe, so it waits on this lock too."""
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    async def propose(self, text: str) -> tuple[dict, int]:
        """One Needle call at a time (PROJECT.md §3 principle 7), off the event loop so
        normal API requests never wait. Returns the raw response and its latency in ms."""
        if self.state != "loaded":
            raise NeedleUnavailable(f"Needle is {self.state}")
        async with self.lock():
            start = time.monotonic()
            response = await asyncio.to_thread(self.agent.complete, text)
            return to_elsa(response), round((time.monotonic() - start) * 1000)
