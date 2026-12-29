"""The backend serves the built dashboard when frontend-dist exists, and never shadows /api."""

import httpx
from fastapi.testclient import TestClient

from app.ai.needle_router import NeedleRouter
from app.ai.speech import Speech
from app.config import Settings
from app.main import create_app
from tests.conftest import ollama_up


def client(dist) -> TestClient:
    settings = Settings(_env_file=None, app_data_dir=dist.parent / "data", frontend_dir=dist)
    app = create_app(
        settings=settings,
        needle=NeedleRouter(loader=lambda: object()),
        speech=Speech(loader=lambda: object()),
        http=httpx.AsyncClient(transport=httpx.MockTransport(ollama_up)),
        start_jobs=False,
    )
    return TestClient(app)


def test_the_built_dashboard_is_served_and_pages_reload(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>Elsa</html>")
    (tmp_path / "secret.txt").write_text("TOP SECRET")
    (dist / "assets" / "app-1.js").write_text("console.log(1)")
    with client(dist) as c:
        assert c.get("/").text == "<html>Elsa</html>"
        assert c.get("/calendar").text == "<html>Elsa</html>"  # a page, reloaded
        js = c.get("/assets/app-1.js")
        assert js.text == "console.log(1)" and "immutable" in js.headers["cache-control"]
        # a module script must say JavaScript, or the browser shows a blank page (Windows)
        assert js.headers["content-type"].startswith("text/javascript")
        assert c.get("/api/health").json() == {"ok": True}
        assert c.get("/api/nothing").status_code == 404
        assert "TOP SECRET" not in c.get("/%2e%2e/secret.txt").text  # not outside dist


def test_nothing_is_added_without_a_build(tmp_path):
    with client(tmp_path / "missing") as c:
        assert c.get("/").status_code == 404
        assert c.get("/api/health").status_code == 200
