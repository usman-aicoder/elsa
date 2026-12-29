"""Circles, the people in them and their events. All writes go through app.services.circles."""

from typing import Annotated

from fastapi import APIRouter, Path, Request, Response

from app.services.circles import Circles, CirclesOut, MembershipIn
from app.storage.circles import Circle, CircleEvent, CircleEventIn, CircleIn, Person, PersonIn

router = APIRouter(prefix="/api", tags=["circles"])

CircleId = Annotated[str, Path(pattern=r"^c-[0-9a-f]{4}$")]
PersonId = Annotated[str, Path(pattern=r"^p-[0-9a-f]{4}$")]
EventId = Annotated[str, Path(pattern=r"^v-[0-9a-f]{4}$")]


def _circles(request: Request) -> Circles:
    return request.app.state.circles


@router.get("/circles")
def circles(request: Request) -> CirclesOut:
    return _circles(request).overview()


@router.post("/circles", status_code=201)
def add_circle(request: Request, data: CircleIn) -> Circle:
    return _circles(request).add_circle(data)


@router.put("/circles/{circle_id}")
def rename_circle(request: Request, circle_id: CircleId, data: CircleIn) -> Circle:
    return _circles(request).rename_circle(circle_id, data)


@router.delete("/circles/{circle_id}", status_code=204)
def delete_circle(request: Request, circle_id: CircleId) -> Response:
    _circles(request).delete_circle(circle_id)
    return Response(status_code=204)


@router.post("/people", status_code=201)
def add_person(request: Request, data: PersonIn) -> Person:
    return _circles(request).add_person(data)


@router.put("/people/{person_id}")
def update_person(request: Request, person_id: PersonId, data: PersonIn) -> Person:
    return _circles(request).update_person(person_id, data)


@router.put("/people/{person_id}/circles")
def change_membership(request: Request, person_id: PersonId, data: MembershipIn) -> Person:
    return _circles(request).change_membership(person_id, data)


@router.delete("/people/{person_id}", status_code=204)
def delete_person(request: Request, person_id: PersonId) -> Response:
    _circles(request).delete_person(person_id)
    return Response(status_code=204)


@router.post("/circles/events", status_code=201)
def add_event(request: Request, data: CircleEventIn) -> CircleEvent:
    return _circles(request).add_event(data)


@router.put("/circles/events/{event_id}")
def update_event(request: Request, event_id: EventId, data: CircleEventIn) -> CircleEvent:
    return _circles(request).update_event(event_id, data)


@router.delete("/circles/events/{event_id}", status_code=204)
def delete_event(request: Request, event_id: EventId) -> Response:
    _circles(request).delete_event(event_id)
    return Response(status_code=204)
