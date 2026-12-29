"""Voice in the Ask bubble (VOICE.md): WAV checks, keyword hints, the transcribe API and the
engine lock shared with Needle. Whistle itself is faked; it is only installed on the Pi."""

import array
import asyncio
import io
import logging
import math
import wave

import pytest

from app.ai.needle_router import NeedleRouter
from app.ai.speech import (
    MAX_BYTES,
    MAX_KEYWORDS,
    BadAudio,
    Speech,
    SpeechUnavailable,
    keyword_hints,
    read_wav,
)
from app.ai.spoken import APP_WORDS
from tests.conftest import make_client, ollama_up


def make_wav(seconds: float = 1.0, rate: int = 16_000, channels: int = 1, width: int = 2) -> bytes:
    frames = int(seconds * rate)
    tone = array.array("h", [int(8000 * math.sin(i / 10)) for i in range(frames)])
    raw = tone.tobytes() * channels if width == 2 else bytes(frames * channels * width)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(raw)
    return buf.getvalue()


class FakeWhistle:
    def __init__(self, text: str = "  remind me   to call Sara  "):
        self.text = text
        self.calls: list[dict] = []

    def transcribe(self, samples, language=None, keywords=None):
        self.calls.append({"samples": samples, "language": language, "keywords": keywords})
        return {"text": self.text, "language": "en", "ttft_ms": 5.0, "decode_tps": 900.0}


def loaded_speech(model: FakeWhistle) -> Speech:
    speech = Speech(loader=lambda: model)
    speech.load()
    return speech


# --- WAV reading ---


def test_read_wav_gives_float_samples_and_length():
    samples, seconds = read_wav(make_wav(1.5))
    assert seconds == 1.5
    assert len(samples) == 24_000
    assert samples.typecode == "f"
    assert max(abs(s) for s in samples) == pytest.approx(8000 / 32768, abs=1e-3)


@pytest.mark.parametrize(
    ("wav", "message"),
    [
        (make_wav(rate=44_100), "16 kHz mono"),
        (make_wav(channels=2), "16 kHz mono"),
        (make_wav(width=1), "16 kHz mono"),
        (make_wav(0.1), "too short"),
        (make_wav(31), "longer than 30 seconds"),
        (b"not a wav file at all", "isn't a WAV"),
        (b"", "isn't a WAV"),
    ],
    ids=["44k", "stereo", "8-bit", "short", "long", "text", "empty"],
)
def test_read_wav_refuses(wav, message):
    with pytest.raises(BadAudio, match=message):
        read_wav(wav)


def test_keyword_hints_trim_dedupe_and_limit():
    assert keyword_hints(["  Sara ", "sara", "Chicken  biryani", "", "x" * 41, "ICA"]) == [
        "Sara",
        "Chicken biryani",
        "ICA",
    ]
    assert len(keyword_hints(f"name {i}" for i in range(500))) == MAX_KEYWORDS


# --- Speech service ---


def test_speech_transcribes_in_english_with_hints():
    model = FakeWhistle()
    result = asyncio.run(loaded_speech(model).transcribe(make_wav(2), ["Sara"]))
    assert result.text == "Remind me to call Sara"
    assert result.seconds == 2.0
    assert model.calls[0]["language"] == "en"
    assert model.calls[0]["keywords"] == ["Sara"]
    assert len(model.calls[0]["samples"]) == 32_000


def test_speech_unavailable_states():
    disabled = Speech(enabled=False, loader=lambda: FakeWhistle())
    disabled.load()
    assert disabled.status()["state"] == "disabled"
    with pytest.raises(SpeechUnavailable):
        asyncio.run(disabled.transcribe(make_wav(), []))

    def broken():
        raise FileNotFoundError("whistle.cact")

    failed = Speech(loader=broken)
    failed.load()
    assert failed.status()["state"] == "error"
    assert "whistle.cact" in failed.status()["error"]
    with pytest.raises(SpeechUnavailable, match="whistle.cact"):
        asyncio.run(failed.transcribe(make_wav(), []))


def test_speech_waits_for_the_engine_lock_shared_with_needle():
    needle = NeedleRouter(loader=lambda: object())
    model = FakeWhistle()
    speech = Speech(loader=lambda: model, engine_lock=needle.lock)
    speech.load()

    async def run():
        async with needle.lock():  # Needle is busy
            task = asyncio.create_task(speech.transcribe(make_wav(), []))
            await asyncio.sleep(0.05)
            assert not task.done() and model.calls == []
        return await task

    assert asyncio.run(run()).text == "Remind me to call Sara"


def test_whistle_loads_before_needle():
    order: list[str] = []
    speech = Speech(loader=lambda: order.append("whistle"))
    needle = NeedleRouter(loader=lambda: order.append("needle"))
    needle.load_in_background(before=speech.load).join()
    assert order == ["whistle", "needle"]


# --- API ---


def test_transcribe_api_uses_names_from_my_data(data_dir, caplog):
    model = FakeWhistle()
    with (
        caplog.at_level(logging.INFO),
        make_client(ollama_up, data_dir=data_dir, speech=loaded_speech(model)) as c,
    ):
        resp = c.post(
            "/api/voice/transcribe", content=make_wav(2), headers={"Content-Type": "audio/wav"}
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["text"] == "Remind me to call Sara"
    assert body["seconds"] == 2.0
    assert isinstance(body["ms"], int)
    hints = model.calls[0]["keywords"]
    assert hints[: len(APP_WORDS)] == APP_WORDS  # Elsa's own words first
    for word in ["Sara", "Omar", "Family", "Oatmeal with berries", "groceries"]:
        assert word in hints
    assert "call Sara" not in caplog.text  # what was said is never logged
    assert "Transcribed 2.0 s" in caplog.text


def test_transcribe_api_errors(data_dir):
    with make_client(ollama_up, data_dir=data_dir, speech=loaded_speech(FakeWhistle())) as c:
        bad = c.post("/api/voice/transcribe", content=make_wav(rate=48_000))
        big = c.post("/api/voice/transcribe", content=b"\0" * (MAX_BYTES + 1))
    assert bad.status_code == 422
    assert "16 kHz mono" in bad.json()["detail"]
    assert big.status_code == 413

    off = Speech(enabled=False, loader=FakeWhistle)
    with make_client(ollama_up, data_dir=data_dir, speech=off) as c:
        resp = c.post("/api/voice/transcribe", content=make_wav())
        status = c.get("/api/status").json()
    assert resp.status_code == 503
    assert resp.json()["detail"].startswith("Voice isn't ready on the Pi")
    assert status["speech"]["state"] == "disabled"


def test_silence_gives_empty_text(data_dir):
    with make_client(ollama_up, data_dir=data_dir, speech=loaded_speech(FakeWhistle(""))) as c:
        resp = c.post("/api/voice/transcribe", content=make_wav())
    assert resp.json()["text"] == ""
