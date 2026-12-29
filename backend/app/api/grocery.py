"""The grocery page: the list, what Elsa suggests from past receipts, and the person's
answers ("not now", "never", "always weekly"). Every call returns the whole state, so the page
only ever shows what is saved."""

from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request
from pydantic import BaseModel, Field, field_validator

from app.api.settings import STATUS as SEARCH_STATUS
from app.integrations.frontier import FrontierError
from app.integrations.perplexity import SearchError
from app.services.grocery import SKIP_DAYS, GroceryService, GroceryState
from app.services.offers import OfferResult, OffersView

router = APIRouter(prefix="/api/grocery", tags=["grocery"])

GroceryId = Annotated[str, Path(pattern=r"^g-[0-9a-f]{4}$")]


class GroceryItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    qty: Decimal = Field(default=Decimal(1), gt=0, le=1000)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.replace("|", " ").split())
        if not v:
            raise ValueError("say what to add")
        return v


class GroceryItemChange(BaseModel):
    qty: Decimal | None = Field(default=None, gt=0, le=1000)
    status: Literal["open", "done"] | None = None


class GroceryAcceptIn(BaseModel):
    names: list[str] = Field(min_length=1, max_length=50)


class GroceryRuleIn(BaseModel):
    kind: Literal["skip", "never", "always"]
    name: str = Field(min_length=1, max_length=60)
    cadence: Literal["weekly", "biweekly", "monthly"] = "weekly"  # always
    days: int = Field(default=SKIP_DAYS, ge=1, le=365)  # skip

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return " ".join(v.replace("|", " ").split())


def _service(request: Request) -> GroceryService:
    return request.app.state.grocery


@router.get("")
def state(request: Request) -> GroceryState:
    return _service(request).state()


@router.post("/items", status_code=201)
def add(body: GroceryItemIn, request: Request) -> GroceryState:
    service = _service(request)
    service.add(body.name, body.qty)
    return service.state()


@router.post("/accept")
def accept(body: GroceryAcceptIn, request: Request) -> GroceryState:
    """Put suggested products on the list (by name, as the page showed them)."""
    service = _service(request)
    service.accept(body.names)
    return service.state()


@router.put("/items/{entry_id}")
def change(entry_id: GroceryId, body: GroceryItemChange, request: Request) -> GroceryState:
    service = _service(request)
    service.update(entry_id, body.qty, body.status)
    return service.state()


@router.delete("/items/{entry_id}")
def remove(
    entry_id: GroceryId,
    request: Request,
    feedback: Annotated[Literal["skip", "never"] | None, Query()] = None,
) -> GroceryState:
    """Take a line off. `feedback=skip` also hides the product for two weeks, `never` for good."""
    service = _service(request)
    service.remove(entry_id, feedback)
    return service.state()


@router.post("/rules", status_code=201)
def rule(body: GroceryRuleIn, request: Request) -> GroceryState:
    service = _service(request)
    service.rule(body.kind, body.name, body.cadence, body.days)
    return service.state()


@router.delete("/rules/{entry_id}")
def forget(entry_id: GroceryId, request: Request) -> GroceryState:
    service = _service(request)
    service.forget_rule(entry_id)
    return service.state()


@router.post("/clear-done")
def clear_done(request: Request) -> GroceryState:
    service = _service(request)
    service.clear_done()
    return service.state()


@router.get("/offers")
def offers(request: Request) -> OffersView:
    """What a search for cheaper offers would send, and the last answer (kept for a day)."""
    return request.app.state.offers.view()


@router.post("/offers")
async def find_offers(request: Request) -> OfferResult:
    """Search the web (Perplexity) for this week's prices of the open list items. Only the
    product names, the shops and the city are sent, and only when this is called (a button)."""
    state = request.app.state
    stamp = state.clock().isoformat(timespec="seconds")
    try:
        result = await state.offers.find()
    except SearchError as exc:
        state.search_log.append({"at": stamp, "query": "grocery offers", "error": exc.kind})
        raise HTTPException(SEARCH_STATUS[exc.kind], str(exc)) from None
    found = {"items": len(result.items), "sources": len(result.sources)}
    state.search_log.append({"at": stamp, "query": "grocery offers"} | found)
    return result


class TranslateResult(BaseModel):
    translated: int
    unknown: int  # names still as printed afterwards
    state: GroceryState


@router.post("/products/translate")
async def translate(request: Request) -> TranslateResult:
    """Ask the frontier model to translate receipt names the dictionary does not know. Only the
    printed names go out, and only when this is called (a button), never by itself."""
    frontier = request.app.state.frontier
    if not frontier.has_key:
        raise HTTPException(409, "Add the frontier model's API key in Settings first.")
    try:
        done, left = await request.app.state.products.translate(frontier)
    except FrontierError as exc:
        raise HTTPException(502, str(exc)) from None
    return TranslateResult(translated=done, unknown=left, state=_service(request).state())
