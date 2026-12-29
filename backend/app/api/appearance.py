"""Settings page: how the app looks (shared by all screens) and the wallpaper photos."""

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.services.appearance import (
    DEFAULT_WALLPAPER,
    MAX_BYTES,
    Appearance,
    Rejected,
)

router = APIRouter(prefix="/api", tags=["appearance"])


class Wallpaper(BaseModel):
    name: str
    url: str


def _wallpaper(name: str) -> Wallpaper:
    return Wallpaper(name=name, url=f"/api/wallpapers/{name}")


@router.get("/appearance")
def get_appearance(request: Request) -> Appearance:
    return request.app.state.appearance.get()


@router.put("/appearance")
def put_appearance(body: Appearance, request: Request) -> Appearance:
    photo = body.wallpaper.removeprefix("photo:")
    if photo != body.wallpaper and request.app.state.wallpapers.path(photo) is None:
        raise HTTPException(422, "That photo is no longer there.")
    return request.app.state.appearance.set(body)


@router.get("/wallpapers")
def list_wallpapers(request: Request) -> list[Wallpaper]:
    return [_wallpaper(n) for n in request.app.state.wallpapers.names()]


@router.post("/wallpapers", status_code=201)
async def upload_wallpaper(request: Request) -> Wallpaper:
    """The photo is the raw request body (no multipart), e.g. fetch(url, {body: file})."""
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_BYTES:
        raise HTTPException(413, "The photo is larger than 10 MB.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "The photo is larger than 10 MB.")
    try:
        name = request.app.state.wallpapers.add(bytes(data))
    except Rejected as e:
        raise HTTPException(422, str(e)) from None
    return _wallpaper(name)


@router.get("/wallpapers/{name}", response_model=None)
def get_wallpaper(name: str, request: Request) -> FileResponse:
    path = request.app.state.wallpapers.path(name)
    if path is None:
        raise HTTPException(404, "No such photo")
    # The name is a hash of the content, so it can be cached for good.
    return FileResponse(path, headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.delete("/wallpapers/{name}", status_code=204)
def delete_wallpaper(name: str, request: Request) -> Response:
    state = request.app.state
    if not state.wallpapers.delete(name):
        raise HTTPException(404, "No such photo")
    current = state.appearance.get()
    if current.wallpaper == f"photo:{name}":
        state.appearance.set(current.model_copy(update={"wallpaper": DEFAULT_WALLPAPER}))
    return Response(status_code=204)
