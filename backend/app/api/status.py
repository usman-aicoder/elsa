from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app import system_info
from app.ai.llm_adapter import check_model

router = APIRouter(prefix="/api", tags=["status"])


class Health(BaseModel):
    ok: bool


class Ram(BaseModel):
    total_mb: int
    available_mb: int


class NeedleStatus(BaseModel):
    state: str
    error: str | None
    load_seconds: float | None


class SpeechStatus(BaseModel):
    state: str
    error: str | None
    load_seconds: float | None


class ModelInfo(BaseModel):
    name: str
    ollama_reachable: bool
    available: bool
    error: str | None


class Status(BaseModel):
    time: datetime
    timezone: str
    system_uptime_s: int
    app_uptime_s: int
    ram: Ram
    cpu_temp_c: float | None
    needle: NeedleStatus
    speech: SpeechStatus  # Whistle, for voice in the Ask bubble
    model: ModelInfo


@router.get("/health")
def health() -> Health:
    return Health(ok=True)


@router.get("/status")
async def status(request: Request) -> Status:
    state = request.app.state
    settings = state.settings
    now = datetime.now(ZoneInfo(settings.tz))
    model = await check_model(state.http, settings.ollama_url, settings.llm_model)
    ram = system_info.ram_mb()
    return Status(
        time=now,
        timezone=settings.tz,
        system_uptime_s=system_info.system_uptime_s(),
        app_uptime_s=int(now.timestamp() - state.started_at),
        ram=Ram(total_mb=ram["total"], available_mb=ram["available"]),
        cpu_temp_c=system_info.cpu_temp_c(),
        needle=NeedleStatus(**state.needle.status()),
        speech=SpeechStatus(**state.speech.status()),
        model=ModelInfo(
            name=model.name,
            ollama_reachable=model.reachable,
            available=model.available,
            error=model.error,
        ),
    )
