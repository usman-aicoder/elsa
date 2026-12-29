from fastapi import APIRouter, HTTPException, Request

from app.services.briefing import Briefing, Dinner

router = APIRouter(prefix="/api", tags=["briefing"])


@router.get("/briefing/today")
def briefing_today(request: Request) -> Briefing:
    briefing = request.app.state.briefing.today()
    if briefing is None:
        raise HTTPException(status_code=404, detail="No briefing yet today.")
    return briefing


@router.post("/briefing/refresh")
async def briefing_refresh(request: Request) -> Briefing:
    """Builds now. Takes as long as Qwen needs for the summary (seconds on the Pi)."""
    return await request.app.state.briefing.build()


@router.get("/dinner/suggest")
def dinner_suggest(request: Request) -> Dinner:
    dinner = request.app.state.briefing.suggest_dinner()
    if dinner is None:
        raise HTTPException(status_code=404, detail="Add dinner ideas to preferences.md.")
    return dinner
