"""Questions about my own data, answered by Qwen from facts written by code (app.ai.context)."""

import logging
import time
from collections.abc import AsyncIterator, Callable
from datetime import datetime

from app.ai.context import build_context, chat_messages
from app.ai.llm_adapter import LLM, LLMUnavailable
from app.integrations.frontier import Frontier, FrontierError
from app.integrations.weather import WeatherService
from app.services.commands import CommandLog
from app.storage.store import DataStore

log = logging.getLogger(__name__)


class Chat:
    def __init__(
        self,
        llm: LLM,
        store: DataStore,
        weather: WeatherService,
        log: CommandLog,
        currency: str,
        week_start: str,
        clock: Callable[[], datetime],
        frontier: Frontier | None = None,
        training=None,  # app.services.training.TrainingSet: an answer kept for training later
    ):
        self.llm, self.store, self.weather, self.log = llm, store, weather, log
        self.currency, self.week_start, self.clock = currency, week_start, clock
        self.frontier = frontier
        self.training = training
        self.used = "qwen"  # who wrote the last answer: qwen, or frontier when switched on

    def context(self, question: str | None = None) -> str:
        now = self.clock()
        full = bool(self.frontier and self.frontier.answers_on)  # a bigger model reads more
        return build_context(
            self.store,
            now,
            self.currency,
            self.week_start,
            self.weather.cached(now),
            question,
            full,
        )

    async def stream(self, question: str, command_id: str | None = None) -> AsyncIterator[str]:
        """The answer piece by piece; LLMUnavailable before the first piece if Qwen is down.
        The question, answer and timings go to logs/chat.jsonl when the answer ends; with the
        `command_id` it answers, the messages and answer are kept for training too."""
        start = time.monotonic()
        pieces: list[str] = []
        error = None
        messages = chat_messages(question, self.context(question))
        try:
            if self.frontier and self.frontier.answers_on:
                # Switched on in Settings: it answers, not Qwen. If it fails, the person is
                # told why (switching it off brings Qwen back); Qwen never answers instead.
                self.used = "frontier"
                try:
                    async for piece in self.frontier.stream(messages):
                        pieces.append(piece)
                        yield piece
                except FrontierError as exc:
                    raise LLMUnavailable(str(exc)) from exc
            else:
                self.used = "qwen"
                async for piece in self.llm.stream(messages):
                    pieces.append(piece)
                    yield piece
        except Exception as exc:
            error = str(exc)
            raise
        finally:
            self.log.append(
                {
                    "at": self.clock().isoformat(timespec="seconds"),
                    "kind": "chat",
                    "question": question,
                    "answer": "".join(pieces),
                    "model": self.used,
                    "first_token_ms": (
                        self.frontier if self.used == "frontier" else self.llm
                    ).last_first_token_ms
                    if pieces
                    else None,
                    "total_ms": round((time.monotonic() - start) * 1000),
                    "error": error,
                }
            )
            if command_id and self.training is not None and pieces and error is None:
                try:
                    model = self.frontier.config().get("model", "frontier") if (
                        self.used == "frontier" and self.frontier) else "qwen"  # fmt: skip
                    self.training.answer(command_id, messages, "".join(pieces), model)
                except Exception:
                    log.exception("Could not keep the answer for training")
