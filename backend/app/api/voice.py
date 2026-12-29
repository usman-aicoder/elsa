"""Voice for the Ask bubble (VOICE.md): a WAV recording in, the heard text out. Nothing is
saved or sent anywhere; the browser types the text into the Ask box for me to check."""

from fastapi import APIRouter, HTTPException, Request

from app.ai.speech import MAX_BYTES, BadAudio, SpeechUnavailable, Transcript, keyword_hints
from app.ai.spoken import APP_WORDS
from app.storage.store import DataStore

router = APIRouter(prefix="/api/voice", tags=["voice"])


def voice_keywords(store: DataStore) -> list[str]:
    """Elsa's command words, then the names Whistle would otherwise miss: people,
    circles, family, foods and expense categories. They stay on the Pi."""
    circles = store.circles()[0]
    profile = store.profile()[0]
    return keyword_hints(
        [
            *APP_WORDS,
            *(p.name for p in circles.people),
            *(c.name for c in circles.circles),
            *(m.name for m in profile.family),
            *(f.name for f in store.food()[0].foods),
            *store.preferences()[0].expense_categories,
        ]
    )


@router.post(
    "/transcribe",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"audio/wav": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def transcribe(request: Request) -> Transcript:
    """Body: 16 kHz mono 16-bit WAV, 0.3–30 s, at most 1 MB."""
    if int(request.headers.get("content-length") or 0) > MAX_BYTES:
        raise HTTPException(413, "The recording is too large.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "The recording is too large.")
    state = request.app.state
    try:
        return await state.speech.transcribe(bytes(data), voice_keywords(state.store))
    except BadAudio as exc:
        raise HTTPException(422, str(exc)) from exc
    except SpeechUnavailable as exc:
        raise HTTPException(503, f"Voice isn't ready on the Pi ({exc}).") from exc
