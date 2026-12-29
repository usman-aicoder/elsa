from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel

from app.ai.needle_router import NeedleUnavailable
from app.services.commands import (
    CancelIn,
    CommandIn,
    CommandResponse,
    Commands,
    ConfirmIn,
    Guide,
    Result,
    Saved,
)

router = APIRouter(prefix="/api/command", tags=["command"])


def _commands(request: Request) -> Commands:
    return request.app.state.commands


@router.post("")
async def command(request: Request, body: CommandIn) -> CommandResponse:
    try:
        return await _commands(request).handle(body.text.strip())
    except NeedleUnavailable as exc:
        raise HTTPException(
            503, f"Chat is not available right now ({exc}). The pages still work."
        ) from exc


@router.post("/guide")
def guide(request: Request, body: CommandIn) -> Guide | None:
    """Is this a greeting or a topic ("hi Elsa", "expenses")? Then what Elsa can do; read
    in code, nothing is logged or saved."""
    return _commands(request).guide_for(body.text.strip())


class RatingIn(BaseModel):
    good: bool


@router.post("/{command_id}/rating", status_code=204)
def rate(command_id: str, body: RatingIn, request: Request) -> Response:
    """A 👍 or 👎 for an answer, kept for training a local model later (app.services.training)."""
    if not _commands(request).rate(command_id, body.good, "web"):
        raise HTTPException(404, "That answer is too old to rate.")
    return Response(status_code=204)


@router.post("/confirm")
async def confirm(request: Request, body: ConfirmIn) -> Saved | Result:
    return await _commands(request).confirm(body)


@router.post("/cancel", status_code=204)
def cancel(request: Request, body: CancelIn) -> Response:
    _commands(request).cancel(body)
    return Response(status_code=204)


@router.get("/log")
def command_log(
    request: Request, limit: Annotated[int, Query(ge=1, le=500)] = 50
) -> list[dict[str, Any]]:
    return _commands(request).log.recent(limit)


class TrainingCounts(BaseModel):
    examples: int
    answers: int
    outcomes: int
    good: int
    bad: int


@router.get("/training")
def training(request: Request) -> TrainingCounts:
    """How many examples are kept on the Pi for training a local model later."""
    return TrainingCounts(**request.app.state.training.counts())
