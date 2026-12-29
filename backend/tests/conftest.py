import shutil
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.ai.needle_router import NeedleRouter
from app.ai.speech import Speech
from app.config import Settings
from app.main import create_app

MODEL = "qwen2.5:0.5b"
SAMPLE_DATA = Path(__file__).resolve().parents[2] / "data-sample"


def ollama_up(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"models": [{"name": MODEL}, {"name": "other:1b"}]})


def ollama_down(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("connection refused", request=request)


def make_client(
    handler,
    needle: NeedleRouter | None = None,
    speech: Speech | None = None,
    data_dir: Path | None = None,
    clock: Callable[[], datetime] | None = None,
) -> TestClient:
    settings = Settings(
        _env_file=None,
        llm_model=MODEL,
        app_data_dir=data_dir or Path("unused"),
        frontend_dir=Path("no-frontend-in-tests"),
    )  # a local build must not answer
    app = create_app(
        settings=settings,
        needle=needle or NeedleRouter(loader=lambda: object()),
        speech=speech or Speech(loader=lambda: object()),
        http=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        start_jobs=False,
        clock=clock,
    )
    return TestClient(app)


@pytest.fixture
def client():
    with make_client(ollama_up) as c:
        yield c


@pytest.fixture
def data_dir(tmp_path) -> Path:
    """A fresh copy of data-sample/ for each test; tests never touch real data."""
    target = tmp_path / "data"
    shutil.copytree(SAMPLE_DATA, target)
    return target
