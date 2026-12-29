"""Food: my foods, the calorie target and the week plan. All writes go through
app.services.food."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request, Response

from app.services import food_library
from app.services.food import (
    DayOut,
    DietIn,
    FoodOut,
    FoodService,
    MealWish,
    PlanIn,
    SetupIn,
    SlotIn,
    WishIn,
)
from app.services.week_planner import FrontierPlanError, PlanProposal, WeekPlanner
from app.storage.food import Food, FoodIn, Meal

router = APIRouter(prefix="/api", tags=["food"])

FoodId = Annotated[str, Path(pattern=r"^f-[0-9a-f]{4}$")]


def _food(request: Request) -> FoodService:
    return request.app.state.food


@router.get("/food")
def food(request: Request, week: date | None = None) -> FoodOut:
    return _food(request).overview(week)


@router.get("/food/library")
def library() -> list[FoodIn]:
    return food_library.LIBRARY


@router.put("/food/diet")
def set_diet(request: Request, data: DietIn) -> DietIn:
    return _food(request).set_diet(data)


@router.post("/food/setup")
def setup(request: Request, data: SetupIn) -> FoodOut:
    return _food(request).setup(data)


@router.post("/food/wish")
def wish(request: Request, data: WishIn) -> MealWish | None:
    """Is this sentence a change to the plan? Read only: the chat shows a card to confirm."""
    return _food(request).wish(data.text)


@router.post("/food/plan")
def replan(request: Request, data: PlanIn) -> FoodOut:
    return _food(request).replan(data.week)


@router.put("/food/plan/{day}/{meal}")
def set_slot(request: Request, day: date, meal: Meal, data: SlotIn) -> DayOut:
    return _food(request).set_slot(day, meal, data)


@router.post("/foods", status_code=201)
def add_food(request: Request, data: FoodIn) -> Food:
    food = _food(request).add_food(data)
    _food(request).fill_gaps()  # a new lunch food fills this week's empty lunches
    return food


@router.put("/foods/{food_id}")
def update_food(request: Request, food_id: FoodId, data: FoodIn) -> Food:
    return _food(request).update_food(food_id, data)


@router.delete("/foods/{food_id}", status_code=204)
def delete_food(request: Request, food_id: FoodId) -> Response:
    _food(request).delete_food(food_id)
    return Response(status_code=204)


# -- a week written by the frontier model (only when "Food plan" is on, and only on request) -----


def _planner(request: Request) -> WeekPlanner:
    return request.app.state.week_planner


@router.post("/food/plan/frontier")
async def frontier_plan(request: Request, data: PlanIn) -> PlanProposal:
    """A proposal for the week: nothing is changed until it is accepted."""
    try:
        return await _planner(request).propose(data.week)
    except FrontierPlanError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/food/plan/frontier/{proposal_id}/accept")
def accept_frontier_plan(request: Request, proposal_id: str) -> FoodOut:
    return _planner(request).accept(proposal_id)


@router.delete("/food/plan/frontier/{proposal_id}", status_code=204)
def discard_frontier_plan(request: Request, proposal_id: str) -> Response:
    _planner(request).discard(proposal_id)
    return Response(status_code=204)
