"""Settings page API. The Perplexity key goes in and never comes back out: responses carry
only whether it is set and its last 4 characters."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, StringConstraints

from app.integrations.perplexity import KEY_NAME, SearchError, SearchResult
from app.services.secrets import masked

router = APIRouter(prefix="/api", tags=["settings"])

Key = Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=200,
                                       pattern=r"^\S+$")]  # fmt: skip


class KeyStatus(BaseModel):
    set: bool
    last4: str | None


class SettingsOut(BaseModel):
    perplexity: KeyStatus
    perplexity_model: str


class KeyIn(BaseModel):
    key: Key


class TestOut(BaseModel):
    ok: bool
    message: str


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=300)


def _status(request: Request) -> KeyStatus:
    key = request.app.state.secrets.get(KEY_NAME)
    return KeyStatus(set=bool(key), last4=masked(key))


@router.get("/settings")
def get_settings(request: Request) -> SettingsOut:
    return SettingsOut(
        perplexity=_status(request), perplexity_model=request.app.state.settings.perplexity_model
    )


@router.put("/settings/perplexity-key")
def put_key(body: KeyIn, request: Request) -> KeyStatus:
    request.app.state.secrets.set(KEY_NAME, body.key)
    return _status(request)


@router.delete("/settings/perplexity-key", status_code=204)
def delete_key(request: Request) -> Response:
    request.app.state.secrets.delete(KEY_NAME)
    return Response(status_code=204)


@router.post("/settings/perplexity-key/test")
async def test_key(request: Request) -> TestOut:
    try:
        return TestOut(ok=True, message=await request.app.state.perplexity.test())
    except SearchError as exc:
        return TestOut(ok=False, message=str(exc))


STATUS = {"no_key": 400, "bad_key": 400, "offline": 503, "rate_limited": 429, "error": 502}


@router.post("/search")
async def search(body: SearchIn, request: Request) -> SearchResult:
    state = request.app.state
    try:
        result = await state.perplexity.search(body.query.strip())
    except SearchError as exc:
        state.search_log.append({"at": state.clock().isoformat(timespec="seconds"),
                                 "query": body.query, "error": exc.kind})  # fmt: skip
        raise HTTPException(status_code=STATUS[exc.kind], detail=str(exc)) from exc
    state.search_log.append({"at": state.clock().isoformat(timespec="seconds"),
                             "query": body.query, "sources": len(result.sources)})  # fmt: skip
    return result
