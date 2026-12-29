import secrets
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.ai.llm_adapter import LLMUnavailable

router = APIRouter(prefix="/api", tags=["chat"])


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    command_id: str | None = Field(None, max_length=20)  # the command it answers, for training


@router.post(
    "/chat",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/plain": {}}}, 503: {"description": "Qwen unavailable"}},
)
async def chat(body: ChatIn, request: Request) -> StreamingResponse:
    """Streams plain text. A stopped Ollama is a 503 with a readable detail, not a stream.

    A question asked here directly (the Ask bubble), not after a command, is kept for training
    too: the X-Answer-Id header names it, and X-Rate is "1" when a 👍/👎 should be asked."""
    question, command_id = body.question.strip(), body.command_id
    headers: dict[str, str] = {}
    training = getattr(request.app.state, "training", None)
    if not command_id and training is not None:
        command_id = "q-" + secrets.token_hex(4)
        asked = [{"action": "auto", "tool": "ask_assistant", "args": {"question": question}}]
        training.example(command_id, question, "web", "chat", "", [], asked, ["result"])
        headers["X-Answer-Id"] = command_id
        if training.wants_rating(question, ["ask_assistant"]):
            headers["X-Rate"] = "1"
    pieces = request.app.state.chat.stream(question, command_id)
    try:
        first = await anext(pieces)
    except StopAsyncIteration:
        first = ""
    except LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    async def rest() -> AsyncIterator[str]:
        yield first
        try:
            async for piece in pieces:
                yield piece
        except LLMUnavailable as exc:
            yield f"\n\n[Stopped: {exc}]"

    return StreamingResponse(rest(), media_type="text/plain; charset=utf-8", headers=headers)
