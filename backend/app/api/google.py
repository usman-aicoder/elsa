"""Settings → Google. The client secret and the tokens go in and never come back out: the page
sees whether they are set, which features are on, the account's address and the last error."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints

from app.integrations.google import GoogleError
from app.services.google import GoogleStatus, GoogleSync, Mail

router = APIRouter(tags=["google"])

STATUS = {
    "no_client": 400,
    "bad_client": 400,
    "bad_paste": 400,
    "denied": 403,
    "expired": 401,
    "not_connected": 409,
    "api_off": 502,
    "offline": 503,
    "rate_limited": 429,
    "error": 502,
}


class ClientIn(BaseModel):
    client_id: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=10, max_length=250)
    ]
    client_secret: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=10, max_length=200)
    ]


class ConnectIn(BaseModel):
    calendar: bool = True
    gmail: bool = True
    drafts: bool = False  # Gmail drafts ("draft an email to ..."): saved to Drafts, never sent


class ConnectOut(BaseModel):
    auth_url: str


class SentOut(BaseModel):
    queued: int  # events and reminders that were not in Google yet
    status: GoogleStatus


class FinishIn(BaseModel):
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)]


def _google(request: Request) -> GoogleSync:
    return request.app.state.google


def _fail(exc: GoogleError) -> HTTPException:
    return HTTPException(STATUS.get(exc.kind, 502), str(exc))


@router.get("/api/settings/google")
def status(request: Request) -> GoogleStatus:
    return _google(request).status()


@router.put("/api/settings/google/client")
def set_client(body: ClientIn, request: Request) -> GoogleStatus:
    google = _google(request)
    try:
        google.set_client(body.client_id, body.client_secret)
    except GoogleError as exc:
        raise _fail(exc) from exc
    return google.status()


@router.post("/api/settings/google/connect")
def connect(body: ConnectIn, request: Request) -> ConnectOut:
    chosen = (("calendar", body.calendar), ("gmail", body.gmail), ("drafts", body.drafts))
    features = [f for f, on in chosen if on]
    try:
        return ConnectOut(auth_url=_google(request).start(features))
    except GoogleError as exc:
        raise _fail(exc) from exc


@router.post("/api/settings/google/finish")
async def finish(body: FinishIn, request: Request) -> GoogleStatus:
    google = _google(request)
    try:
        await google.finish(body.url)
    except GoogleError as exc:
        raise _fail(exc) from exc
    return google.status()


@router.post("/api/settings/google/sync")
async def sync(request: Request) -> GoogleStatus:
    google = _google(request)
    if not google.connected():
        raise HTTPException(409, "Google is not connected.")
    await google.sync(force=True)
    await google.tick()
    return google.status()


@router.post("/api/settings/google/send-upcoming")
async def send_upcoming(request: Request) -> SentOut:
    """Put the events (from today) and reminders that are only in Elsa into Google too."""
    google = _google(request)
    if not google.connected():
        raise HTTPException(409, "Google is not connected.")
    try:
        queued = google.send_upcoming(request.app.state.store, google.clock().date())
    except GoogleError as exc:
        raise _fail(exc) from exc
    await google.tick()
    return SentOut(queued=queued, status=google.status())


@router.delete("/api/settings/google", status_code=204)
async def disconnect(request: Request) -> Response:
    await _google(request).disconnect()
    return Response(status_code=204)


@router.delete("/api/settings/google/client", status_code=204)
async def forget(request: Request) -> Response:
    await _google(request).disconnect(forget_client=True)
    return Response(status_code=204)


@router.get("/api/mail")
def mail(request: Request) -> Mail:
    """Unread count and the newest unread messages, from the copy on the Pi."""
    return _google(request).mail()
