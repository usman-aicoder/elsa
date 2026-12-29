"""Scheduled jobs, run inside the FastAPI process (one worker, so each job runs once)."""

import asyncio
from datetime import datetime, timedelta
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import Settings
from app.jobs.backup import run_backup
from app.timeutil import now_local

WEATHER_EVERY_MINUTES = 30
NEWS_EVERY_MINUTES = 60
STARTUP_BRIEFING_DELAY_S = 60  # let weather and Needle load first


def build_scheduler(settings: Settings, state: Any) -> AsyncIOScheduler:
    """`state` is app.state: weather, news, store and briefing services."""
    tz = settings.tz
    scheduler = AsyncIOScheduler(timezone=tz)

    async def refresh_weather() -> None:
        await state.weather.refresh(now_local(tz))

    async def refresh_news() -> None:
        await state.news.refresh(state.store.preferences()[0].news_feeds, now_local(tz))

    async def build_briefing() -> None:
        await state.briefing.build()

    async def briefing_if_missing() -> None:
        await state.briefing.ensure_today()

    async def telegram_tick() -> None:
        await state.telegram.tick()

    async def google_tick() -> None:
        await state.google.tick()

    async def backup() -> None:
        await asyncio.to_thread(
            run_backup,
            settings.app_data_dir,
            settings.backup_dir,
            settings.backup_keep,
            now_local(tz),
        )

    scheduler.add_job(
        refresh_weather,
        "interval",
        minutes=WEATHER_EVERY_MINUTES,
        next_run_time=datetime.now(scheduler.timezone),  # also once at startup
        id="weather",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        refresh_news,
        "interval",
        minutes=NEWS_EVERY_MINUTES,
        next_run_time=datetime.now(scheduler.timezone),
        id="news",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        build_briefing,
        "cron",
        hour=settings.briefing_hour,
        minute=settings.briefing_minute,
        id="briefing",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
    )
    scheduler.add_job(
        briefing_if_missing,
        "date",
        run_date=datetime.now(scheduler.timezone) + timedelta(seconds=STARTUP_BRIEFING_DELAY_S),
        id="briefing-at-startup",
    )
    scheduler.add_job(
        telegram_tick,
        "interval",
        minutes=1,
        id="telegram",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        google_tick,
        "interval",
        minutes=1,
        id="google",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        backup,
        "cron",
        hour=settings.backup_hour,
        minute=settings.backup_minute,
        id="backup",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
    )
    return scheduler
