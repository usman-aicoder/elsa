"""The Health page: each family member's goals, today's progress, and what they logged.
(/api/health is the server's own health check, so this lives under /api/wellness.)"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from app.services.food_photos import FoodDraft, FoodPhotoService, FoodSaveIn, PhotoProblem
from app.services.health import HealthOverview, HealthProblem, HealthService
from app.storage.health import Kind, Reading

router = APIRouter(prefix="/api/wellness", tags=["health"])


class ReadingIn(BaseModel):
    person: Annotated[str, Field(min_length=1, max_length=60)]
    kind: Kind
    value: Decimal
    note: Annotated[str, Field(max_length=120)] = ""
    at: datetime | None = None  # now when left out


class GoalIn(BaseModel):
    person: Annotated[str, Field(min_length=1, max_length=60)]
    kind: Kind
    value: Decimal | None = None  # None removes the goal
    high: Decimal | None = None  # sugar: the top of the range
    by: date | None = None  # weight: by when


def _health(request: Request) -> HealthService:
    return request.app.state.health


@router.get("")
def overview(request: Request) -> HealthOverview:
    return _health(request).overview()


@router.post("/readings", status_code=201)
def add_reading(body: ReadingIn, request: Request) -> Reading:
    try:
        return _health(request).add(body.person, body.kind, body.value, body.note, body.at)
    except HealthProblem as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/readings/{reading_id}", status_code=204)
def delete_reading(reading_id: str, request: Request) -> Response:
    try:
        _health(request).delete(reading_id)
    except HealthProblem as exc:
        raise HTTPException(404, str(exc)) from exc
    return Response(status_code=204)


@router.put("/goals")
def set_goal(body: GoalIn, request: Request) -> HealthOverview:
    try:
        _health(request).set_goal(body.person, body.kind, body.value, body.high, body.by)
    except HealthProblem as exc:
        raise HTTPException(400, str(exc)) from exc
    return _health(request).overview()


# -- calories from a food photo (the frontier model, only when "Food photos" is on) -----------


def _photos(request: Request) -> FoodPhotoService:
    return request.app.state.food_photos


@router.post("/food-photo")
async def food_photo(
    request: Request,
    person: Annotated[str, Query(min_length=1, max_length=60)],
    caption: Annotated[str, Query(max_length=200)] = "",
) -> FoodDraft:
    """The photo is the raw request body. Returns an estimate to check; nothing is saved."""
    try:
        return await _photos(request).estimate(await request.body(), person, caption)
    except PhotoProblem as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@router.post("/food-photo/{draft_id}/save", status_code=201)
def save_food_photo(draft_id: str, body: FoodSaveIn, request: Request) -> Reading:
    try:
        return _photos(request).save(draft_id, body)
    except PhotoProblem as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@router.delete("/food-photo/{draft_id}", status_code=204)
def cancel_food_photo(draft_id: str, request: Request) -> Response:
    _photos(request).cancel(draft_id)
    return Response(status_code=204)
