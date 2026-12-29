"""Open-Meteo weather (free, no key). Fetched by a scheduled job; requests only read the cache."""

import json
import logging
import os
from datetime import date as Date
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from pydantic import BaseModel

log = logging.getLogger(__name__)

URL = "https://api.open-meteo.com/v1/forecast"
STALE_AFTER = timedelta(hours=2)

WMO_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Heavy drizzle",
    56: "Freezing drizzle",
    57: "Freezing drizzle",
    61: "Light rain",
    63: "Rain",
    65: "Heavy rain",
    66: "Freezing rain",
    67: "Freezing rain",
    71: "Light snow",
    73: "Snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Rain showers",
    81: "Rain showers",
    82: "Heavy rain showers",
    85: "Snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with hail",
    99: "Thunderstorm with hail",
}


def describe(code: int) -> str:
    return WMO_CODES.get(code, "Unknown")


class CurrentWeather(BaseModel):
    temperature_c: float
    wind_kmh: float
    weather_code: int
    description: str


class DailyWeather(BaseModel):
    date: Date
    max_c: float
    min_c: float
    precipitation_probability: int | None
    weather_code: int
    description: str


class HourlyWeather(BaseModel):
    time: datetime  # local time, no zone (Open-Meteo is asked in the home time zone)
    temperature_c: float
    precipitation_probability: int | None
    weather_code: int
    description: str


class Weather(BaseModel):
    location: str
    fetched_at: datetime
    stale: bool = False
    current: CurrentWeather
    daily: list[DailyWeather]
    hourly: list[HourlyWeather] = []  # today and tomorrow, for the briefing (old caches: [])


def parse_open_meteo(data: dict, location: str, fetched_at: datetime) -> Weather:
    cur, d = data["current"], data["daily"]
    precip = d.get("precipitation_probability_max") or [None] * len(d["time"])
    h = data.get("hourly") or {"time": []}
    h_precip = h.get("precipitation_probability") or [None] * len(h["time"])
    first_days = set(d["time"][:2])
    return Weather(
        location=location,
        fetched_at=fetched_at,
        current=CurrentWeather(
            temperature_c=cur["temperature_2m"],
            wind_kmh=cur["wind_speed_10m"],
            weather_code=cur["weather_code"],
            description=describe(cur["weather_code"]),
        ),
        daily=[
            DailyWeather(
                date=day,
                max_c=d["temperature_2m_max"][i],
                min_c=d["temperature_2m_min"][i],
                precipitation_probability=precip[i],
                weather_code=d["weather_code"][i],
                description=describe(d["weather_code"][i]),
            )
            for i, day in enumerate(d["time"])
        ],
        hourly=[
            HourlyWeather(
                time=at,
                temperature_c=h["temperature_2m"][i],
                precipitation_probability=h_precip[i],
                weather_code=h["weather_code"][i],
                description=describe(h["weather_code"][i]),
            )
            for i, at in enumerate(h["time"])
            if at[:10] in first_days
        ],
    )


class WeatherService:
    def __init__(
        self,
        client: httpx.AsyncClient,
        cache_file: Path,
        lat: float,
        lon: float,
        location: str,
        tz: str,
        timeout_s: float = 10.0,
    ):
        self.client = client
        self.cache_file = cache_file
        self.params = {
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,weather_code,"
            "precipitation_probability_max",
            "hourly": "temperature_2m,precipitation_probability,weather_code",
            "timezone": tz,
            "forecast_days": 7,
        }
        self.location = location
        self.timeout_s = timeout_s
        self.last_error: str | None = None

    async def refresh(self, now: datetime) -> bool:
        """Fetch and cache. On any failure the previous cache is kept."""
        try:
            resp = await self.client.get(URL, params=self.params, timeout=self.timeout_s)
            resp.raise_for_status()
            weather = parse_open_meteo(resp.json(), self.location, now)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            log.warning("Weather refresh failed, keeping cache: %s", self.last_error)
            return False
        self._write(weather)
        self.last_error = None
        return True

    def _write(self, weather: Weather) -> None:
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_file.with_suffix(".tmp")
        tmp.write_text(weather.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp, self.cache_file)  # atomic: a power cut never leaves half a file

    def cached(self, now: datetime) -> Weather | None:
        try:
            weather = Weather.model_validate(json.loads(self.cache_file.read_text("utf-8")))
        except (OSError, ValueError) as exc:
            if not isinstance(exc, FileNotFoundError):
                log.warning("Weather cache unreadable: %s", exc)
            return None
        weather.stale = now - weather.fetched_at > STALE_AFTER
        return weather
