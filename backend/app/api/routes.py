"""Settings → Routes: where home is, so "how do I get to …" knows where to start."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StringConstraints

from app.integrations.sl import RouteError
from app.services.routes import RouteService

router = APIRouter(prefix="/api/settings/routes", tags=["routes"])


class RouteSettings(BaseModel):
    home: str


class RouteSettingsIn(BaseModel):
    home: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


def _routes(request: Request) -> RouteService:
    return request.app.state.routes


@router.get("")
def get_settings(request: Request) -> RouteSettings:
    return RouteSettings(home=_routes(request).home())


@router.put("")
async def put_settings(body: RouteSettingsIn, request: Request) -> RouteSettings:
    try:
        home = await _routes(request).set_home(body.home)
    except RouteError as exc:
        raise HTTPException(502 if exc.kind == "offline" else 400, str(exc)) from exc
    return RouteSettings(home=home)
