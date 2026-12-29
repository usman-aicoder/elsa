"""Settings -> Frontier model. The API key goes in and never comes back out: the page sees only
whether it is set and its last 4 characters. Switching it on is a choice per use, because
what is sent leaves the home network."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints

from app.integrations.frontier import KEY_NAME, PROVIDERS, Frontier, FrontierError
from app.services.secrets import masked

router = APIRouter(prefix="/api/settings/frontier", tags=["frontier"])

Key = Annotated[str, StringConstraints(strip_whitespace=True, min_length=12, max_length=300,
                                       pattern=r"^\S+$")]  # fmt: skip
Model = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80,
                                         pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")]  # fmt: skip


class ProviderOut(BaseModel):
    id: str
    label: str
    default_model: str


class FrontierStatus(BaseModel):
    provider: str
    model: str
    key_set: bool
    key_last4: str | None
    commands: bool
    answers: bool
    receipts: bool
    food_photos: bool = False
    food_plan: bool = False
    providers: list[ProviderOut]


class FrontierIn(BaseModel):
    provider: str
    model: Model
    key: Key | None = None  # left out: keep the saved key
    commands: bool = False
    answers: bool = False
    receipts: bool = False
    food_photos: bool = False  # food photos go to the model for a calorie estimate
    food_plan: bool = False  # the model may write the week's food plan (a proposal to accept)


class FrontierTest(BaseModel):
    ok: bool
    message: str


def _frontier(request: Request) -> Frontier:
    return request.app.state.frontier


def _status(request: Request) -> FrontierStatus:
    f = _frontier(request)
    cfg, key = f.config(), request.app.state.secrets.get(KEY_NAME)
    return FrontierStatus(
        **cfg,
        key_set=bool(key),
        key_last4=masked(key),
        providers=[
            ProviderOut(id=k, label=v["label"], default_model=v["model"])
            for k, v in PROVIDERS.items()
        ],
    )


@router.get("")
def get_status(request: Request) -> FrontierStatus:
    return _status(request)


@router.put("")
def save(body: FrontierIn, request: Request) -> FrontierStatus:
    if body.provider not in PROVIDERS:
        raise HTTPException(status_code=422, detail="Unknown provider.")
    f = _frontier(request)
    if body.key:
        request.app.state.secrets.set(KEY_NAME, body.key)
    if (body.commands or body.answers or body.receipts or body.food_photos
            or body.food_plan) and not f.has_key:  # fmt: skip
        raise HTTPException(status_code=400, detail="Add the API key first.")
    f.save_config(body.provider, body.model, body.commands, body.answers, body.receipts,
                  body.food_photos, body.food_plan)  # fmt: skip
    return _status(request)


@router.delete("", status_code=204)
def remove(request: Request) -> Response:
    _frontier(request).forget()
    return Response(status_code=204)


@router.post("/test")
async def test(request: Request) -> FrontierTest:
    try:
        return FrontierTest(ok=True, message=await _frontier(request).test())
    except FrontierError as exc:
        return FrontierTest(ok=False, message=str(exc))
