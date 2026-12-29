"""How the app looks, set on the Settings page: ui.json and the uploaded wallpapers.

Shared by every screen in the home (phone, laptop, the tablet on its stand), so a tablet
in display mode can be set up from a phone. Light/dark stays a per-browser choice.
"""

import hashlib
import json
import logging
import re
import threading
from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from app.storage.writer import atomic_write

log = logging.getLogger(__name__)

TileId = Literal["briefing", "week", "dinner", "reminders", "news", "mail", "system", "money"]
TILE_IDS: tuple[str, ...] = TileId.__args__  # type: ignore[attr-defined]
# Where a tile goes when the user has not said: personal things on the home screen, money
# only on the Expenses tab, the rest open from the "More" buttons.
DEFAULT_HOME = ("briefing", "week", "dinner", "reminders")
# Tiles that no longer exist: Important dates and Upcoming showed what the Calendar shows
REMOVED_TILES = ("dates", "upcoming")
DEFAULT_OFF = ("money",)

# 2: Money left the home screen (it has its own Expenses tab)
TILES_VERSION = 2
V1_ORDER = "money reminders briefing week dates upcoming dinner news system".split()

WALLPAPER = re.compile(r"^(scene:[a-z]+|photo:[0-9a-f]{12}\.(jpg|png|webp))$")
DEFAULT_WALLPAPER = "scene:hills"


class TilePlace(BaseModel):
    id: TileId
    place: Literal["home", "more", "hidden"]


def default_place(tile: str) -> Literal["home", "more", "hidden"]:
    return "home" if tile in DEFAULT_HOME else "hidden" if tile in DEFAULT_OFF else "more"


def default_tiles() -> list[TilePlace]:
    return [TilePlace(id=t, place=default_place(t)) for t in TILE_IDS]


def upgrade_tiles(tiles: list) -> list:
    """Version 1 put a large Money tile first on the home screen. Turn it off once; a layout
    still in the old default order gets the new one."""
    if [t.get("id") for t in tiles if isinstance(t, dict)] == V1_ORDER:
        tiles = sorted(tiles, key=lambda t: TILE_IDS.index(t["id"]))
    return [
        {**t, "place": "hidden"} if isinstance(t, dict) and t.get("id") == "money" else t
        for t in tiles
    ]


class Appearance(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""
    wallpaper: str = DEFAULT_WALLPAPER
    wallpaper_daily: bool = False  # a different built-in scene every day
    accent: Literal["ocean", "teal", "indigo", "plum", "graphite"] = "ocean"
    cards: Literal["glass", "solid"] = "glass"
    clock_24h: bool = True
    ticker: bool = True
    ticker_speed: Literal["slow", "normal", "fast"] = "normal"
    dates_banner_days: int = Field(default=7, ge=0, le=30)  # 0 = no banner
    display_idle_minutes: int = Field(default=3, ge=1, le=60)
    tiles: list[TilePlace] = Field(default_factory=default_tiles)
    tiles_version: int = TILES_VERSION

    @model_validator(mode="before")
    @classmethod
    def upgrade(cls, data: object) -> object:
        if isinstance(data, dict) and data.get("tiles_version", 1) < TILES_VERSION:
            data = {**data, "tiles_version": TILES_VERSION}
            if isinstance(data.get("tiles"), list):
                data["tiles"] = upgrade_tiles(data["tiles"])
        if isinstance(data, dict) and isinstance(data.get("tiles"), list):
            gone = lambda t: isinstance(t, dict) and t.get("id") in REMOVED_TILES  # noqa: E731
            data = {**data, "tiles": [t for t in data["tiles"] if not gone(t)]}
        return data

    @field_validator("name")
    @classmethod
    def one_line(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("wallpaper")
    @classmethod
    def known_form(cls, v: str) -> str:
        if not WALLPAPER.match(v):
            raise ValueError("expected scene:<name> or photo:<file>")
        return v

    @field_validator("tiles")
    @classmethod
    def every_tile_once(cls, v: list[TilePlace]) -> list[TilePlace]:
        """Order as given, duplicates dropped, tiles missing from the list added at the end
        (so a tile added in a later version shows up instead of vanishing)."""
        seen: set[str] = set()
        out = []
        for t in v:
            if t.id not in seen:
                seen.add(t.id)
                out.append(t)
        out += [t for t in default_tiles() if t.id not in seen]
        return out


class AppearanceStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()

    def get(self) -> Appearance:
        try:
            return Appearance.model_validate_json(self.path.read_text("utf-8"))
        except FileNotFoundError:
            return Appearance()
        except (OSError, ValueError, ValidationError):
            log.warning("%s is unreadable; using the default look", self.path.name)
            return Appearance()

    def set(self, value: Appearance) -> Appearance:
        with self._lock:
            atomic_write(self.path, json.dumps(value.model_dump(), indent=2) + "\n")
        return value


MAX_BYTES = 10 * 1024 * 1024
MAX_PHOTOS = 30
PHOTO_NAME = re.compile(r"^[0-9a-f]{12}\.(jpg|png|webp)$")


class Rejected(ValueError):
    pass


def image_kind(data: bytes) -> str | None:
    """Trust the bytes, not the file name or Content-Type."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


class WallpaperStore:
    """Photos in <data>/wallpapers/, named by a hash of their content: the same photo
    uploaded twice is stored once, and a name never changes meaning (cacheable forever)."""

    def __init__(self, folder: Path):
        self.folder = folder

    def names(self) -> list[str]:
        if not self.folder.exists():
            return []
        files = [p for p in self.folder.iterdir() if PHOTO_NAME.match(p.name)]
        return [p.name for p in sorted(files, key=lambda p: p.stat().st_mtime)]

    def path(self, name: str) -> Path | None:
        if not PHOTO_NAME.match(name):  # also rules out ../ and other paths
            return None
        p = self.folder / name
        return p if p.is_file() else None

    def add(self, data: bytes) -> str:
        if len(data) > MAX_BYTES:
            raise Rejected("The photo is larger than 10 MB.")
        kind = image_kind(data)
        if kind is None:
            raise Rejected("Use a JPEG, PNG or WebP photo.")
        name = f"{hashlib.sha256(data).hexdigest()[:12]}.{kind}"
        if self.path(name):
            return name
        if len(self.names()) >= MAX_PHOTOS:
            raise Rejected(f"There are already {MAX_PHOTOS} photos. Remove one first.")
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.folder / (name + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(self.folder / name)
        return name

    def delete(self, name: str) -> bool:
        p = self.path(name)
        if p is None:
            return False
        p.unlink()
        return True
