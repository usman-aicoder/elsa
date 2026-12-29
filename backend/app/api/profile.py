"""The onboarding answers. GET says whether onboarding has been done; PUT saves the form."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.storage.profile import FILE, Profile, render_profile
from app.storage.writer import atomic_write

router = APIRouter(prefix="/api", tags=["profile"])


class ProfileOut(BaseModel):
    onboarded: bool  # profile.md exists (saving with every step skipped still counts)
    profile: Profile


@router.get("/profile")
def get_profile(request: Request) -> ProfileOut:
    store = request.app.state.store
    return ProfileOut(onboarded=store.path(FILE).exists(), profile=store.profile()[0])


@router.put("/profile")
def put_profile(body: Profile, request: Request) -> ProfileOut:
    store = request.app.state.store
    atomic_write(store.path(FILE), render_profile(body))
    store.invalidate(FILE)
    return ProfileOut(onboarded=True, profile=store.profile()[0])
