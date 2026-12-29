import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from app.integrations.weather import WeatherService

NOW = datetime(2026, 10, 30, 7, 0, tzinfo=ZoneInfo("Europe/Stockholm"))

OPEN_METEO = {
    "current": {"temperature_2m": 6.4, "weather_code": 3, "wind_speed_10m": 12.5},
    "daily": {
        "time": ["2026-10-30", "2026-10-31"],
        "temperature_2m_max": [8.1, 7.0],
        "temperature_2m_min": [2.3, 1.5],
        "weather_code": [61, 0],
        "precipitation_probability_max": [80, 5],
    },
    # 30 Oct: rain in the morning, grey afternoon, clear evening; the 1 Nov hour is dropped
    "hourly": {
        "time": [f"2026-10-30T{h:02d}:00" for h in range(24)] + ["2026-11-01T00:00"],
        "temperature_2m": [3.0] * 6 + [4.0] * 6 + [8.0] * 6 + [5.0] * 6 + [1.0],
        "weather_code": [0] * 6 + [61] * 6 + [3] * 6 + [0] * 6 + [0],
        "precipitation_probability": [0] * 6 + [70] * 6 + [10] * 6 + [0] * 6 + [0],
    },
}


def service(tmp_path, handler) -> WeatherService:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return WeatherService(
        client, tmp_path / "cache" / "weather.json", 59.33, 18.07, "Stockholm", "Europe/Stockholm"
    )


def ok(request: httpx.Request) -> httpx.Response:
    assert request.url.params["latitude"] == "59.33"
    assert request.url.params["timezone"] == "Europe/Stockholm"
    return httpx.Response(200, json=OPEN_METEO)


def no_internet(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("Name or service not known", request=request)


def test_refresh_writes_cache(tmp_path):
    svc = service(tmp_path, ok)
    assert asyncio.run(svc.refresh(NOW)) is True
    w = svc.cached(NOW)
    assert w.current.temperature_c == 6.4 and w.current.description == "Overcast"
    assert [d.description for d in w.daily] == ["Light rain", "Clear sky"]
    assert w.daily[0].max_c == 8.1 and w.daily[0].precipitation_probability == 80
    assert w.stale is False
    assert len(w.hourly) == 24 and w.hourly[7].description == "Light rain"
    assert not (tmp_path / "cache" / "weather.tmp").exists()


def test_no_internet_serves_last_cache(tmp_path):
    asyncio.run(service(tmp_path, ok).refresh(NOW))
    offline = service(tmp_path, no_internet)
    later = NOW + timedelta(hours=3)
    assert asyncio.run(offline.refresh(later)) is False
    assert offline.last_error.startswith("ConnectError")
    w = offline.cached(later)
    assert w.current.temperature_c == 6.4
    assert w.stale is True


def test_no_cache_and_no_internet_is_none(tmp_path):
    svc = service(tmp_path, no_internet)
    asyncio.run(svc.refresh(NOW))
    assert svc.cached(NOW) is None


def test_bad_response_keeps_cache(tmp_path):
    asyncio.run(service(tmp_path, ok).refresh(NOW))
    broken = service(tmp_path, lambda r: httpx.Response(200, json={"unexpected": True}))
    assert asyncio.run(broken.refresh(NOW)) is False
    assert broken.cached(NOW).current.temperature_c == 6.4


def test_server_error_keeps_cache(tmp_path):
    asyncio.run(service(tmp_path, ok).refresh(NOW))
    down = service(tmp_path, lambda r: httpx.Response(503))
    assert asyncio.run(down.refresh(NOW)) is False
    assert down.cached(NOW) is not None


def test_the_briefing_forecast_for_the_day(tmp_path):
    from app.services.briefing import Forecast, day_forecast, tells_forecast

    svc = service(tmp_path, ok)
    asyncio.run(svc.refresh(NOW))
    early = NOW.replace(hour=5, minute=30)
    f = day_forecast(svc.cached(early), early)
    assert f == Forecast(
        "Today in Stockholm: light rain, 2° to 8°, 80% chance of rain. Morning 4°, light rain "
        "(70% rain); Afternoon 8°, overcast; Evening 5°, clear sky. Right now 6°.",
        high=8,
        low=2,
        wet=True,
    )
    # later in the day, only what is left of it
    late = day_forecast(svc.cached(early), NOW.replace(hour=19))
    assert "Morning" not in late.text and "Evening 5°" in late.text
    # Qwen must give the low, the high, and the rain
    assert tells_forecast("Good morning! Rain this morning, between 2 and 8 degrees.", f)
    assert not tells_forecast("Good morning! Have a lovely day.", f)
    assert not tells_forecast("Good morning! Between 2° and 8° today.", f)  # no rain
    # no weather for today: nothing to tell
    assert day_forecast(svc.cached(early), early + timedelta(days=5)) is None
