"""Calories from a photo of food, or from a meal said in words: the frontier model estimates,
the person checks, Save logs it.

Only when "Food photos" is switched on (Settings → Frontier model): the photo is made smaller on
the Pi and sent to the provider, and is not kept anywhere. The estimate is a proposal: code checks
the numbers, the person can correct the items or the portion, and only Save writes a calorie
line to health.md (app.services.health). A meal said in words ("breakfast: fried egg, two brown
slices, milk tea") goes the same way under the same switch; only those words are sent.
"""

import asyncio
import re
import secrets
import time
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.integrations.frontier import FrontierError
from app.integrations.ocr import Ocr, OcrError
from app.services.health import HealthProblem, HealthService
from app.storage.health import Reading

MAX_BYTES = 12 * 1024 * 1024
KEEP_SECONDS = 30 * 60
MEAL_WORDS = re.compile(r"\b(breakfast|lunch|dinner|supper|snack|fika)\b", re.I)
FOOD_WORDS = re.compile(
    r"\b(?:food|meal|ate|eat|eating|eaten|breakfast|lunch|dinner|supper|snack|fika|kcal|"
    r"calories?|plate|my food)\b", re.I)  # fmt: skip
RECEIPT_WORDS = re.compile(r"\b(?:receipt|kvitto|bill|invoice)\b", re.I)


class PhotoProblem(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class FoodItem(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    portion: str = Field(default="", max_length=40)
    kcal: int = Field(ge=0, le=5000)


class FoodDraft(BaseModel):
    id: str
    person: str
    meal: str  # breakfast | lunch | dinner | snack
    items: list[FoodItem]
    kcal: int
    protein_g: int | None = None
    carbs_g: int | None = None
    fat_g: int | None = None
    note: str = ""
    source: str = "photo"  # photo | words


class FoodSaveIn(BaseModel):
    person: str = Field(min_length=1, max_length=60)
    meal: str = Field(default="", max_length=20)
    items: list[FoodItem] = Field(min_length=1, max_length=20)


def meal_of(caption: str, now: datetime) -> str:
    if m := MEAL_WORDS.search(caption or ""):
        word = m.group(1).lower()
        return {"supper": "dinner", "fika": "snack"}.get(word, word)
    minutes = now.hour * 60 + now.minute
    if minutes < 10 * 60 + 30:
        return "breakfast"
    if minutes < 15 * 60:
        return "lunch"
    if minutes < 17 * 60:
        return "snack"
    return "dinner"


def _sniff(data: bytes) -> str:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise PhotoProblem("That is not a photo (JPEG, PNG or WebP).", 415)


def _int(value: object, top: int) -> int | None:
    try:
        n = round(float(value))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return n if 0 <= n <= top else None


class FoodPhotoService:
    def __init__(self, frontier, health: HealthService, clock):
        self.frontier, self.health, self.clock = frontier, health, clock
        self._drafts: dict[str, tuple[float, FoodDraft]] = {}

    def ready(self) -> bool:
        return bool(self.frontier and self.frontier.food_photos_on)

    def _tidy(self) -> None:
        now = time.monotonic()
        for key in [k for k, (at, _) in self._drafts.items() if now - at > KEEP_SECONDS]:
            del self._drafts[key]

    async def estimate(self, data: bytes, person: str, caption: str = "") -> FoodDraft:
        if not self.ready():
            raise PhotoProblem("Food photos are off. Switch on “Food photos” under Settings → "
                               "Frontier model to have calories estimated.", 409)  # fmt: skip
        if len(data) > MAX_BYTES:
            raise PhotoProblem("That photo is larger than 12 MB.", 413)
        _sniff(data)
        try:
            person = self.health.person(person)
        except HealthProblem as exc:
            raise PhotoProblem(str(exc)) from exc
        try:
            small = await asyncio.to_thread(Ocr.tidy, data)  # upright, smaller, JPEG
        except OcrError as exc:
            raise PhotoProblem(str(exc)) from exc
        try:
            raw = await self.frontier.read_food(small, "image/jpeg", caption)
        except FrontierError as exc:
            raise PhotoProblem(str(exc), 502) from exc
        if raw.get("food") is False:
            raise PhotoProblem("I don't see any food in that photo.")
        return self._draft(raw, person, meal_of(caption, self.clock()), "photo")

    async def estimate_words(self, food: str, person: str, meal: str = "") -> FoodDraft:
        """A meal said in words: the same proposal as a photo, from the words only."""
        if not self.ready():
            raise PhotoProblem("Calorie estimates are off. Switch on “Food photos” under Settings "
                               "→ Frontier model (it also covers meals said in words), or say "
                               "“I ate 400 kcal for breakfast”.", 409)  # fmt: skip
        food = " ".join(food.split())[:200]
        if len(food) < 3:
            raise PhotoProblem("Say what you ate, like “breakfast: fried egg and two slices of "
                               "brown bread”.")  # fmt: skip
        try:
            person = self.health.person(person)
        except HealthProblem as exc:
            raise PhotoProblem(str(exc)) from exc
        try:
            raw = await self.frontier.read_food_words(food)
        except FrontierError as exc:
            raise PhotoProblem(str(exc), 502) from exc
        if raw.get("food") is False:
            raise PhotoProblem(f"“{food}” doesn't sound like food or drink to me. Say what you "
                               "ate, or the kcal, like “I ate 400 kcal for lunch”.")  # fmt: skip
        return self._draft(raw, person, meal or meal_of(food, self.clock()), "words")

    def _draft(self, raw: dict, person: str, meal: str, source: str) -> FoodDraft:
        items = []
        for row in raw.get("items") or []:
            if not isinstance(row, dict):
                continue
            name = " ".join(str(row.get("name") or "").replace("|", " ").split())[:60]
            kcal = _int(row.get("kcal"), 5000)
            if name and kcal is not None:
                items.append(FoodItem(name=name, portion=str(row.get("portion") or "")[:40],
                                      kcal=kcal))  # fmt: skip
        if not items:
            raise PhotoProblem("The model could not tell what the food was. Log the kcal, "
                               "like “I ate 600 kcal for lunch”.")  # fmt: skip
        self._tidy()
        draft = FoodDraft(
            id="fp-" + secrets.token_hex(4), person=person, meal=meal, source=source,
            items=items, kcal=sum(i.kcal for i in items),  # code adds up, not the model
            protein_g=_int(raw.get("protein_g"), 500), carbs_g=_int(raw.get("carbs_g"), 1000),
            fat_g=_int(raw.get("fat_g"), 500), note=str(raw.get("note") or "")[:200],
        )  # fmt: skip
        self._drafts[draft.id] = (time.monotonic(), draft)
        return draft

    def draft(self, draft_id: str) -> FoodDraft | None:
        self._tidy()
        found = self._drafts.get(draft_id)
        return found[1] if found else None

    def scale(self, draft_id: str, factor: float) -> FoodDraft:
        """A bigger or smaller portion than the model thought (Telegram's buttons)."""
        draft = self.draft(draft_id)
        if draft is None:
            raise PhotoProblem("That estimate is no longer waiting. Send it again.", 404)
        items = [i.model_copy(update={"kcal": round(i.kcal * factor)}) for i in draft.items]
        draft = draft.model_copy(update={"items": items, "kcal": sum(i.kcal for i in items)})
        self._drafts[draft_id] = (time.monotonic(), draft)
        return draft

    def save(self, draft_id: str, body: FoodSaveIn | None = None) -> Reading:
        draft = self.draft(draft_id)
        if draft is None:
            raise PhotoProblem("That estimate is no longer waiting. Send it again.", 404)
        items = body.items if body else draft.items
        person = body.person if body else draft.person
        meal = (body.meal if body and body.meal else draft.meal).lower()
        total = sum(i.kcal for i in items)
        names = ", ".join(i.name for i in items)
        how = "photo" if draft.source == "photo" else "said"
        note = f"{meal}: {names} ({how}, estimated)"
        try:
            reading = self.health.add(person, "calories", Decimal(total), note[:120])
        except HealthProblem as exc:
            raise PhotoProblem(str(exc)) from exc
        self._drafts.pop(draft_id, None)
        return reading

    def cancel(self, draft_id: str) -> None:
        self._drafts.pop(draft_id, None)
