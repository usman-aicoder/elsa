"""App factory. Run on the Pi with: uvicorn app.main:app --host 0.0.0.0 --port 8000"""

import logging
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.ai.decision import Policy
from app.ai.llm_adapter import LLM
from app.ai.needle_router import NeedleRouter, needle_loader
from app.ai.speech import Speech
from app.api import (
    appearance,
    backups,
    briefing,
    chat,
    circles,
    command,
    dashboard,
    data,
    food,
    google,
    grocery,
    profile,
    receipts,
    routes,
    status,
    telegram,
    voice,
    wellness,
)
from app.api import (
    frontier as frontier_api,
)
from app.api import settings as settings_api
from app.config import Settings
from app.integrations.frontier import Frontier
from app.integrations.google import Google
from app.integrations.news import NewsService
from app.integrations.ocr import Ocr
from app.integrations.perplexity import Perplexity
from app.integrations.sl import SL
from app.integrations.weather import WeatherService
from app.jobs.scheduler import build_scheduler
from app.services.actions import Actions, Conflict, Invalid, NotFound
from app.services.appearance import AppearanceStore, WallpaperStore
from app.services.briefing import BriefingService
from app.services.chat import Chat
from app.services.circles import Circles
from app.services.commands import CommandLog, Commands
from app.services.food import FoodService
from app.services.food_photos import FoodPhotoService
from app.services.google import GoogleSync
from app.services.grocery import GroceryService
from app.services.health import HealthService
from app.services.health_coach import HealthCoach
from app.services.health_setup import HealthSetup
from app.services.offers import OfferService
from app.services.products import ProductService
from app.services.receipts import ReceiptService
from app.services.routes import RouteService
from app.services.secrets import SecretStore
from app.services.telegram import TelegramHub
from app.services.training import TrainingSet
from app.services.week_planner import WeekPlanner
from app.storage.store import DataStore
from app.timeutil import now_local
from app.web import serve_frontend

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# httpx logs every request URL at INFO, and a Telegram URL contains the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
log = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    needle: NeedleRouter | None = None,
    speech: Speech | None = None,
    http: httpx.AsyncClient | None = None,
    start_jobs: bool = True,
    clock: Callable[[], datetime] | None = None,
) -> FastAPI:
    settings = settings or Settings()
    settings.export_library_env()
    clock = clock or (lambda: now_local(settings.tz))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings
        app.state.started_at = time.time()
        app.state.clock = clock
        app.state.http = http or httpx.AsyncClient(timeout=settings.ollama_timeout_s)
        app.state.store = DataStore(settings.app_data_dir)
        app.state.actions = Actions(app.state.store, settings.currency, clock)
        app.state.circles = Circles(app.state.store, clock)
        app.state.food = FoodService(app.state.store, settings.week_start, clock)
        app.state.weather = WeatherService(
            app.state.http,
            settings.app_data_dir / "cache" / "weather.json",
            lat=settings.location_lat,
            lon=settings.location_lon,
            location=settings.location_name,
            tz=settings.tz,
        )
        data_dir = settings.app_data_dir
        app.state.news = NewsService(app.state.http, data_dir / "cache" / "news.json")
        app.state.llm = LLM(
            app.state.http, settings.ollama_url, settings.llm_model, settings.llm_timeout_s
        )
        app.state.secrets = SecretStore(data_dir / "secrets.json")
        app.state.google = GoogleSync(
            Google(app.state.http, app.state.secrets),
            app.state.secrets,
            data_dir / "cache",
            settings.tz,
            clock,
        )
        app.state.store.external_events = app.state.google.events
        app.state.appearance = AppearanceStore(data_dir / "appearance.json")
        app.state.wallpapers = WallpaperStore(data_dir / "wallpapers")
        app.state.perplexity = Perplexity(
            app.state.http, app.state.secrets, settings.perplexity_model
        )
        app.state.search_log = CommandLog(data_dir / "logs" / "search.jsonl")
        app.state.frontier = Frontier(app.state.http, app.state.secrets)
        app.state.receipts = receipt_service = ReceiptService(
            app.state.store, app.state.actions, Ocr(), app.state.frontier, data_dir,
            settings.currency, clock,
        )  # fmt: skip
        app.state.actions.after_expense_delete.append(receipt_service.forget_expense)
        app.state.products = ProductService(app.state.store, settings.currency)
        app.state.health = HealthService(app.state.store, clock)
        app.state.health_setup = HealthSetup(app.state.health, clock)
        app.state.health_coach = HealthCoach(app.state.health, app.state.llm, clock)
        app.state.health.reminders_text = app.state.health_coach.summary
        app.state.food_photos = FoodPhotoService(app.state.frontier, app.state.health, clock)
        app.state.week_planner = WeekPlanner(
            app.state.food, app.state.frontier, app.state.store, clock
        )
        app.state.routes = RouteService(SL(app.state.http, settings.tz), app.state.store, clock)
        app.state.grocery = GroceryService(
            app.state.store, settings.currency, clock, app.state.products
        )
        app.state.offers = OfferService(
            app.state.grocery, app.state.perplexity, settings.location_name, clock
        )
        receipt_service.after_save.append(app.state.products.after_receipt)
        receipt_service.after_delete.append(app.state.products.after_receipt)
        receipt_service.after_save.append(app.state.grocery.bought)
        try:  # products.md follows receipts.md; also fills it the first time, for old receipts
            app.state.products.sync()
        except Exception:
            log.exception("Could not build products.md")
        app.state.training = TrainingSet(data_dir / "training" / "examples.jsonl", clock)
        app.state.chat = Chat(
            app.state.llm,
            app.state.store,
            app.state.weather,
            CommandLog(data_dir / "logs" / "chat.jsonl"),
            settings.currency,
            settings.week_start,
            clock,
            app.state.frontier,
            training=app.state.training,
        )
        app.state.briefing = BriefingService(
            app.state.store,
            app.state.weather,
            app.state.news,
            app.state.llm,
            data_dir / "cache",
            settings.week_start,
            clock,
            food=app.state.food,
            health=app.state.health,
        )
        categories = app.state.store.preferences()[0].expense_categories
        app.state.food.on_today_changed = app.state.briefing.sync_dinner
        app.state.actions.after_event.append(app.state.food.plan_event)
        app.state.actions.on_sync.append(app.state.google.on_change)
        app.state.needle = needle or NeedleRouter(
            enabled=settings.needle_enabled, loader=needle_loader(categories)
        )
        app.state.speech = speech or Speech(
            enabled=settings.speech_enabled, engine_lock=app.state.needle.lock
        )
        app.state.commands = Commands(
            needle=app.state.needle,
            store=app.state.store,
            actions=app.state.actions,
            weather=app.state.weather,
            log=CommandLog(settings.app_data_dir / "logs" / "commands.jsonl"),
            policy=Policy(settings.refuse_below, settings.read_auto_at, settings.note_auto_at),
            currency=settings.currency,
            week_start=settings.week_start,
            clock=clock,
            briefing=app.state.briefing,
            food=app.state.food,
            google=app.state.google,
            frontier=app.state.frontier,
            grocery=app.state.grocery,
            products=app.state.products,
            receipts=app.state.receipts,
            llm=app.state.llm,
            routes=app.state.routes,
            health=app.state.health,
            food_photos=app.state.food_photos,
            training=app.state.training,
        )
        app.state.telegram = TelegramHub(app.state, polling=start_jobs)
        await app.state.telegram.start()
        # Load in the background so /api/health answers while the models are still loading.
        app.state.needle.load_in_background(before=app.state.speech.load)
        scheduler = build_scheduler(settings, app.state) if start_jobs else None
        if scheduler:
            scheduler.start()
        yield
        if scheduler:
            scheduler.shutdown(wait=False)
        await app.state.telegram.stop()
        await app.state.http.aclose()

    app = FastAPI(title="Elsa", version="0.6.0", lifespan=lifespan)
    app.include_router(status.router)
    app.include_router(routes.router)
    app.include_router(wellness.router)
    app.include_router(dashboard.router)
    app.include_router(data.router)
    app.include_router(command.router)
    app.include_router(chat.router)
    app.include_router(briefing.router)
    app.include_router(settings_api.router)
    app.include_router(telegram.router)
    app.include_router(frontier_api.router)
    app.include_router(google.router)
    app.include_router(receipts.router)
    app.include_router(grocery.router)
    app.include_router(profile.router)
    app.include_router(appearance.router)
    app.include_router(circles.router)
    app.include_router(food.router)
    app.include_router(voice.router)
    app.include_router(backups.router)

    @app.exception_handler(NotFound)
    async def not_found(request: Request, exc: NotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(Conflict)
    async def conflict(request: Request, exc: Conflict) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(Invalid)
    async def invalid(request: Request, exc: Invalid) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    app.state.frontend_served = serve_frontend(app, settings.frontend_dir)  # last: after /api
    return app


app = create_app()
