"""Turn a recording (a Telegram voice note is OGG/Opus) into what Whistle reads: 16 kHz mono WAV.

ffmpeg does the decoding (it is installed on the Pi). The audio goes in and out through pipes,
so nothing is written to disk, the same as the Ask bubble's recordings (VOICE.md).
"""

import asyncio
import io
import wave

from app.ai.speech import MAX_SECONDS, SAMPLE_RATE

TIMEOUT_S = 30


class ConvertError(RuntimeError):
    """The message is shown to the user."""


async def to_wav(data: bytes, ffmpeg: str = "ffmpeg") -> bytes:
    cmd = [
        ffmpeg, "-v", "error", "-i", "pipe:0", "-t", str(int(MAX_SECONDS)),
        "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1", "pipe:1",
    ]  # fmt: skip
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise ConvertError(
            "ffmpeg is not installed on the Pi, so voice messages can't be read."
        ) from exc
    try:
        pcm, _ = await asyncio.wait_for(proc.communicate(data), TIMEOUT_S)
    except TimeoutError as exc:
        proc.kill()
        raise ConvertError("Reading the voice message took too long.") from exc
    if proc.returncode != 0 or not pcm:
        raise ConvertError("I couldn't read that recording.")
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm)
    return out.getvalue()
