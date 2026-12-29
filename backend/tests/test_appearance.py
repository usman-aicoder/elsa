import json

import pytest

from app.services.appearance import TILE_IDS, V1_ORDER, Appearance, image_kind
from tests.conftest import make_client, ollama_up
from tests.test_command_api import NOW

JPEG = b"\xff\xd8\xff\xe0" + b"photo" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"pixels" * 50


@pytest.fixture
def api(data_dir):
    with make_client(ollama_up, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def test_defaults_until_saved(api, data_dir):
    got = api.get("/api/appearance").json()
    assert got["wallpaper"] == "scene:hills" and got["cards"] == "glass"
    assert [t["id"] for t in got["tiles"]] == list(TILE_IDS)
    assert {t["id"] for t in got["tiles"] if t["place"] == "more"} == {"news", "mail", "system"}
    assert not (data_dir / "appearance.json").exists()


def test_save_and_read_back(api, data_dir):
    body = api.get("/api/appearance").json() | {
        "name": "  Alex \n ",
        "accent": "teal",
        "wallpaper": "scene:dunes",
        "tiles": [{"id": "news", "place": "home"}, {"id": "news", "place": "hidden"}],
    }
    saved = api.put("/api/appearance", json=body).json()
    assert saved["name"] == "Alex"
    # Duplicates dropped, missing tiles added back in their default places
    assert saved["tiles"][0] == {"id": "news", "place": "home"}
    assert len(saved["tiles"]) == len(TILE_IDS)
    assert api.get("/api/appearance").json() == saved
    assert json.loads((data_dir / "appearance.json").read_text("utf-8"))["accent"] == "teal"


@pytest.mark.parametrize(
    "change",
    [
        {"accent": "neon"},
        {"wallpaper": "photo:../../secrets.json"},
        {"wallpaper": "https://example.com/x.jpg"},
        {"dates_banner_days": 31},
        {"display_idle_minutes": 0},
        {"tiles": [{"id": "clock", "place": "home"}]},
    ],
)
def test_rejects_bad_values(api, change):
    body = api.get("/api/appearance").json() | change
    assert api.put("/api/appearance", json=body).status_code == 422


def test_unreadable_file_falls_back_to_defaults(api, data_dir):
    (data_dir / "appearance.json").write_text("{not json", "utf-8")
    assert api.get("/api/appearance").json() == Appearance().model_dump()


def test_photo_upload_use_and_delete(api, data_dir):
    up = api.post("/api/wallpapers", content=JPEG, headers={"Content-Type": "image/jpeg"})
    assert up.status_code == 201
    name = up.json()["name"]
    assert name.endswith(".jpg") and up.json()["url"] == f"/api/wallpapers/{name}"
    # Same bytes again: stored once
    assert api.post("/api/wallpapers", content=JPEG).json()["name"] == name
    assert [w["name"] for w in api.get("/api/wallpapers").json()] == [name]

    got = api.get(f"/api/wallpapers/{name}")
    assert got.content == JPEG and "immutable" in got.headers["cache-control"]

    body = api.get("/api/appearance").json() | {"wallpaper": f"photo:{name}"}
    assert api.put("/api/appearance", json=body).status_code == 200
    # Removing the photo in use puts the default scene back
    assert api.delete(f"/api/wallpapers/{name}").status_code == 204
    assert api.get("/api/appearance").json()["wallpaper"] == "scene:hills"
    assert api.get("/api/wallpapers").json() == []
    assert api.put("/api/appearance", json=body).status_code == 422  # photo gone


def test_upload_checks_the_bytes_and_size(api):
    fake = api.post("/api/wallpapers", content=b"<svg>", headers={"Content-Type": "image/png"})
    assert fake.status_code == 422 and "JPEG, PNG or WebP" in fake.json()["detail"]
    big = api.post("/api/wallpapers", content=PNG + b"0" * (10 * 1024 * 1024))
    assert big.status_code == 413


def test_photo_names_cannot_escape_the_folder(api):
    assert api.get("/api/wallpapers/..%2Fsecrets.json").status_code == 404
    assert api.get("/api/wallpapers/profile.md").status_code == 404
    assert api.delete("/api/wallpapers/profile.md").status_code == 404


def test_image_kind():
    assert image_kind(JPEG) == "jpg" and image_kind(PNG) == "png"
    assert image_kind(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "webp"
    assert image_kind(b"GIF89a") is None


def test_money_is_off_the_home_screen_by_default(api):
    tiles = api.get("/api/appearance").json()["tiles"]
    assert [t["id"] for t in tiles][:5] == ["briefing", "week", "dinner", "reminders", "news"]
    assert {"id": "money", "place": "hidden"} in tiles


def test_a_layout_with_the_removed_date_tiles_still_loads(api, data_dir):
    saved = Appearance().model_dump() | {"tiles": [
        {"id": "dates", "place": "home"}, {"id": "upcoming", "place": "home"},
        {"id": "news", "place": "home"},
    ]}  # fmt: skip
    (data_dir / "appearance.json").write_text(json.dumps(saved), "utf-8")
    got = api.get("/api/appearance").json()["tiles"]
    assert got[0] == {"id": "news", "place": "home"}  # kept, not reset to the defaults
    assert not {"dates", "upcoming"} & {t["id"] for t in got}


def test_an_old_layout_loses_the_big_money_tile_once(api, data_dir):
    old = Appearance().model_dump() | {
        "tiles": [{"id": t, "place": "home"} for t in V1_ORDER[:7]]
        + [{"id": "news", "place": "more"}, {"id": "system", "place": "more"}]
    }
    del old["tiles_version"]
    (data_dir / "appearance.json").write_text(json.dumps(old), "utf-8")
    got = api.get("/api/appearance").json()
    assert got["tiles_version"] == 2
    assert sorted(t["id"] for t in got["tiles"]) == sorted(TILE_IDS)
    assert {"id": "money", "place": "hidden"} in got["tiles"]  # tiles added later (mail) follow

    # A layout the user arranged keeps its order; only Money goes off
    mine = [{"id": t, "place": "home"} for t in reversed(V1_ORDER)]
    (data_dir / "appearance.json").write_text(json.dumps(old | {"tiles": mine}), "utf-8")
    got = api.get("/api/appearance").json()
    kept = [t for t in reversed(V1_ORDER) if t not in ("dates", "upcoming")]  # removed later
    assert [t["id"] for t in got["tiles"]][: len(kept)] == kept  # then tiles added since (mail)
    assert {"id": "money", "place": "hidden"} in got["tiles"]

    # Once upgraded, turning Money back on sticks
    body = got | {"tiles": [{"id": "money", "place": "home"}]}
    assert api.put("/api/appearance", json=body).json()["tiles"][0] == {
        "id": "money",
        "place": "home",
    }
    assert api.get("/api/appearance").json()["tiles"][0] == {"id": "money", "place": "home"}
