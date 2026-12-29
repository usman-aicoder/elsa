"""SL's journey planner (Stockholm public transport): stops and trips, with live times.

SL Journey Planner v2 on Trafiklab. It needs no API key. What is sent: the start and the
destination (a stop, an address, or the coordinates of a location shared in Telegram) and the
time. Nothing else about the person.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx

log = logging.getLogger(__name__)

BASE = "https://journeyplanner.integration.sl.se/v2"
TIMEOUT = 20
# Product classes as SL numbers them.
MODES = {0: "train", 1: "metro", 2: "metro", 4: "tram", 5: "bus", 7: "bus", 9: "boat",
         10: "boat", 11: "taxi", 99: "walk", 100: "walk"}  # fmt: skip
# Only these classes, when one kind of transport was asked for (SL allows at most 3 trips).
ONLY = {"bus": (5, 7), "metro": (2,), "train": (0, 1), "tram": (4,), "boat": (9, 10)}
MAX_TRIPS = 3


class RouteError(Exception):
    """The message is written for the person."""

    def __init__(self, message: str, kind: str = "error"):
        super().__init__(message)
        self.kind = kind  # offline | not_found | error


@dataclass
class Place:
    name: str
    id: str = ""  # SL's id for a stop, address or place
    lat: float | None = None
    lon: float | None = None

    def params(self, side: str) -> dict[str, str]:
        if self.id:
            return {f"type_{side}": "any", f"name_{side}": self.id}
        return {
            f"type_{side}": "coord",
            f"name_{side}": f"{self.lon:.6f}:{self.lat:.6f}:WGS84[dd.ddddd]",
        }


@dataclass
class Leg:
    mode: str  # walk | bus | metro | train | tram | boat | taxi
    line: str  # "4", "17", "43X"; empty for a walk
    direction: str  # where the bus or train is going
    start: str  # the stop it leaves from
    end: str
    depart: datetime
    arrive: datetime
    platform: str = ""
    minutes: int = 0


@dataclass
class Trip:
    depart: datetime
    arrive: datetime
    changes: int
    legs: list[Leg] = field(default_factory=list)

    @property
    def minutes(self) -> int:
        return max(0, round((self.arrive - self.depart).total_seconds() / 60))


def _when(point: dict, kind: str, tz: ZoneInfo) -> datetime | None:
    value = point.get(f"{kind}TimeEstimated") or point.get(f"{kind}TimePlanned")
    if not value:
        return None
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(tz)


def _stop(point: dict) -> str:
    name = str((point.get("parent") or {}).get("disassembledName") or point.get("name") or "")
    return name.removesuffix(", Stockholm").removeprefix("Stockholm, ").strip()


def _leg(raw: dict, tz: ZoneInfo) -> Leg | None:
    t = raw.get("transportation") or {}
    product = t.get("product") or {}
    o, d = raw.get("origin") or {}, raw.get("destination") or {}
    depart, arrive = _when(o, "departure", tz), _when(d, "arrival", tz)
    if depart is None or arrive is None:
        return None
    walking = product.get("class") in (99, 100) or not t or product.get("name") == "footpath"
    mode = "walk" if walking else MODES.get(product.get("class"), "bus")
    platform = str((o.get("properties") or {}).get("platformName") or "")
    return Leg(
        mode=mode,
        line="" if walking else str(t.get("disassembledName") or t.get("number") or ""),
        direction="" if walking else str((t.get("destination") or {}).get("name") or ""),
        start=_stop(o),
        end=_stop(d),
        depart=depart,
        arrive=arrive,
        platform="" if walking else platform,
        minutes=max(0, round((arrive - depart).total_seconds() / 60)),
    )


def _merge_walks(legs: list[Leg]) -> list[Leg]:
    """SL splits a walk into pieces (street, then the station); one walk reads better."""
    out: list[Leg] = []
    for leg in legs:
        if out and leg.mode == "walk" and out[-1].mode == "walk":
            last = out[-1]
            out[-1] = Leg("walk", "", "", last.start, leg.end, last.depart, leg.arrive,
                          minutes=last.minutes + leg.minutes)  # fmt: skip
        else:
            out.append(leg)
    return out


class SL:
    def __init__(self, http: httpx.AsyncClient, tz: str):
        self.http, self.tz = http, ZoneInfo(tz)

    async def _get(self, path: str, params: dict[str, Any]) -> dict:
        try:
            resp = await self.http.get(f"{BASE}/{path}", params=params, timeout=TIMEOUT)
        except httpx.TimeoutException as exc:
            raise RouteError("SL's journey planner did not answer in time.", "offline") from exc
        except httpx.HTTPError as exc:
            raise RouteError("Could not reach SL's journey planner. Is the internet up?",
                             "offline") from exc  # fmt: skip
        if resp.status_code >= 400:
            raise RouteError(f"SL's journey planner refused the request ({resp.status_code}).")
        try:
            data = resp.json()
        except ValueError as exc:
            raise RouteError("SL's answer was not readable.") from exc
        return data if isinstance(data, dict) else {}

    async def find(self, name: str) -> Place | None:
        """The best stop, address or place for a name ("Odenplan", "Karlbergsvägen 3")."""
        data = await self._get("stop-finder", {"name_sf": name, "type_sf": "any",
                                               "any_obj_filter_sf": 46})  # fmt: skip
        places = [p for p in data.get("locations") or [] if isinstance(p, dict)]
        if not places:
            return None
        best = next((p for p in places if p.get("isBest")), None) or max(
            places, key=lambda p: p.get("matchQuality") or 0
        )
        lat, lon = (best.get("coord") or [None, None])[:2]
        return Place(name=str(best.get("disassembledName") or best.get("name") or name)
                     .removeprefix("Stockholm, "), id=str(best.get("id") or ""), lat=lat,
                     lon=lon)  # fmt: skip

    async def trips(
        self,
        start: Place,
        end: Place,
        at: datetime | None = None,
        arrive: bool = False,
        mode: str = "",
    ) -> list[Trip]:
        params: dict[str, Any] = {**start.params("origin"), **end.params("destination"),
                                  "calc_number_of_trips": MAX_TRIPS}  # fmt: skip
        for cls in ONLY.get(mode, ()):
            params[f"incl_mot_{cls}"] = "true"
        if at is not None:
            local = at.astimezone(self.tz)
            params |= {"itd_date": f"{local:%Y%m%d}", "itd_time": f"{local:%H%M}",
                       "itd_trip_date_time_dep_arr": "arr" if arrive else "dep"}  # fmt: skip
        data = await self._get("trips", params)
        trips = []
        for j in data.get("journeys") or []:
            legs = [x for x in (_leg(raw, self.tz) for raw in j.get("legs") or []) if x]
            if not legs:
                continue
            legs = _merge_walks(legs)
            changes = int(
                j.get("interchanges") or max(0, sum(leg.mode != "walk" for leg in legs) - 1)
            )
            trips.append(Trip(legs[0].depart, legs[-1].arrive, changes, legs))
        if at is not None and arrive:  # SL adds one that is late; it is no answer to "by 9"
            trips = [t for t in trips if t.arrive <= at] or trips[:1]
        return trips
