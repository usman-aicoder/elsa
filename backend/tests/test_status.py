import time

import httpx

from app.ai.needle_router import NeedleRouter
from tests.conftest import make_client, ollama_down


def wait_loaded(needle: NeedleRouter) -> None:
    for _ in range(100):
        if needle.state != "loading":
            return
        time.sleep(0.01)


def test_health(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


def test_status_has_all_fields(client):
    wait_loaded(client.app.state.needle)
    body = client.get("/api/status").json()
    assert set(body) == {
        "time",
        "timezone",
        "system_uptime_s",
        "app_uptime_s",
        "ram",
        "cpu_temp_c",
        "needle",
        "speech",
        "model",
    }
    assert body["timezone"] == "Europe/Stockholm"
    assert body["ram"]["total_mb"] > 0
    assert body["needle"]["state"] == "loaded"
    assert body["speech"]["state"] == "loaded"
    assert body["model"] == {
        "name": "qwen2.5:0.5b",
        "ollama_reachable": True,
        "available": True,
        "error": None,
    }


def test_status_when_ollama_stopped():
    with make_client(ollama_down) as c:
        resp = c.get("/api/status")
    assert resp.status_code == 200
    model = resp.json()["model"]
    assert model["ollama_reachable"] is False
    assert model["available"] is False
    assert model["error"] == "ConnectError"


def test_status_when_model_missing():
    def only_other(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": "other:1b"}]})

    with make_client(only_other) as c:
        model = c.get("/api/status").json()["model"]
    assert model["ollama_reachable"] is True
    assert model["available"] is False


def test_needle_load_failure_keeps_backend_running():
    def broken():
        raise ModuleNotFoundError("No module named 'needle'")

    needle = NeedleRouter(loader=broken)
    with make_client(lambda r: httpx.Response(200, json={"models": []}), needle=needle) as c:
        wait_loaded(needle)
        body = c.get("/api/status").json()
    assert body["needle"]["state"] == "error"
    assert "needle" in body["needle"]["error"]


def test_needle_disabled():
    needle = NeedleRouter(enabled=False)
    with make_client(lambda r: httpx.Response(200, json={"models": []}), needle=needle) as c:
        assert c.get("/api/status").json()["needle"]["state"] == "disabled"
