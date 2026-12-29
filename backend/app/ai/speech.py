"""Speech to text with Cactus Whistle (VOICE.md): a spoken question becomes a draft sentence.

Whistle only makes the text. The browser types it into the Ask box, I correct it and press
Ask, and the sentence then takes the same path as a typed one, so every check in code still
runs. The audio is read in memory and never stored; neither it nor the text is logged.
"""

import array
import asyncio
import io
import logging
import sys
import time
import wave
from collections.abc import Callable, Iterable
from typing import Any, Literal

from pydantic import BaseModel

from app.ai.spoken import tidy

log = logging.getLogger(__name__)

SpeechState = Literal["disabled", "loading", "loaded", "error"]

SAMPLE_RATE = 16_000
MIN_SECONDS = 0.3
MAX_SECONDS = 30.0  # one Whistle pass
MAX_BYTES = 1_048_576  # 30 s of 16 kHz 16-bit mono is 960 kB
LANGUAGE = "en"
MAX_KEYWORDS = 200
MAX_KEYWORD_LENGTH = 40


class SpeechUnavailable(RuntimeError):
    pass


class BadAudio(ValueError):
    """The message is shown to the user."""


class Transcript(BaseModel):
    text: str
    seconds: float  # length of the clip
    ms: int  # time Whistle took


def read_wav(data: bytes) -> tuple[array.array, float]:
    """16 kHz mono 16-bit PCM WAV -> float samples in [-1, 1] and the length in seconds."""
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            channels, width, rate = wav.getnchannels(), wav.getsampwidth(), wav.getframerate()
            frames = wav.readframes(wav.getnframes())
    except (wave.Error, EOFError) as exc:
        raise BadAudio("That isn't a WAV recording.") from exc
    if (channels, width, rate) != (1, 2, SAMPLE_RATE):
        raise BadAudio("The recording must be 16 kHz mono 16-bit WAV.")
    pcm = array.array("h")
    pcm.frombytes(frames[: len(frames) // 2 * 2])
    if sys.byteorder == "big":
        pcm.byteswap()
    seconds = len(pcm) / SAMPLE_RATE
    if seconds < MIN_SECONDS:
        raise BadAudio("The recording is too short.")
    if seconds > MAX_SECONDS:
        raise BadAudio(f"The recording is longer than {MAX_SECONDS:.0f} seconds.")
    return array.array("f", [s / 32768 for s in pcm]), seconds


def keyword_hints(names: Iterable[str]) -> list[str]:
    """Words Whistle should favour: names and other words people rarely say elsewhere.
    Trimmed, without duplicates (any casing), at most MAX_KEYWORDS."""
    seen: set[str] = set()
    out: list[str] = []
    for name in names:
        word = " ".join(str(name).split())
        if not word or len(word) > MAX_KEYWORD_LENGTH or word.lower() in seen:
            continue
        seen.add(word.lower())
        out.append(word)
        if len(out) == MAX_KEYWORDS:
            break
    return out


def whistle_loader() -> Callable[[], Any]:
    def load() -> Any:
        import needle  # only installed on the Pi

        # The published weights, cached under ~/.cache/cactus-needle/whistle after the first
        # download (docs/INSTALL.md); offline after that, like Needle.
        return needle.Whistle()

    return load


class Speech:
    """Whistle, loaded once. One call at a time, and never at the same time as Needle: the two
    share one engine, which is not thread-safe, so they share one lock (`engine_lock`)."""

    def __init__(
        self,
        enabled: bool = True,
        loader: Callable[[], Any] | None = None,
        engine_lock: Callable[[], asyncio.Lock] | None = None,
    ):
        self._loader = loader or whistle_loader()
        self._engine_lock = engine_lock
        self._own_lock: asyncio.Lock | None = None
        self.model: Any = None
        self.state: SpeechState = "loading" if enabled else "disabled"
        self.error: str | None = None
        self.load_seconds: float | None = None

    def load(self) -> None:
        if self.state == "disabled":
            return
        start = time.monotonic()
        try:
            self.model = self._loader()
            self.state = "loaded"
        except Exception as exc:  # voice is optional: the backend keeps running without it
            log.exception("Whistle failed to load")
            self.state, self.error = "error", f"{type(exc).__name__}: {exc}"
        self.load_seconds = round(time.monotonic() - start, 2)

    def status(self) -> dict[str, Any]:
        return {"state": self.state, "error": self.error, "load_seconds": self.load_seconds}

    def _lock(self) -> asyncio.Lock:
        if self._engine_lock:
            return self._engine_lock()
        if self._own_lock is None:
            self._own_lock = asyncio.Lock()
        return self._own_lock

    async def transcribe(self, data: bytes, keywords: list[str]) -> Transcript:
        if self.state != "loaded":
            raise SpeechUnavailable(self.error or f"Whistle is {self.state}")
        samples, seconds = read_wav(data)
        async with self._lock():
            start = time.monotonic()
            result = await asyncio.to_thread(
                self.model.transcribe, samples, language=LANGUAGE, keywords=keywords or None
            )
            ms = round((time.monotonic() - start) * 1000)
        text = tidy(str(result.get("text") or ""))  # number words to digits, and so on
        # Length and timing only: what was said is never logged.
        log.info("Transcribed %.1f s of audio in %d ms (%d words)", seconds, ms, len(text.split()))
        return Transcript(text=text, seconds=round(seconds, 2), ms=ms)
