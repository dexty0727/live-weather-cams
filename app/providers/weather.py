"""Measured/modelled current weather. Live: Open-Meteo Forecast API (free, no key for non-commercial use).

Open-Meteo blends weather models and station data; 'current' values are 15-minute resolution.
Visibility and snow depth come from the hourly series (picked at the current hour), because
not every variable is guaranteed in the 'current' block.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx

from app import wmo
from app.models import DayPoint, Forecast, HourPoint, Weather

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

CURRENT_VARS = [
    "temperature_2m",
    "relative_humidity_2m",
    "apparent_temperature",
    "is_day",
    "precipitation",
    "rain",
    "snowfall",
    "weather_code",
    "cloud_cover",
    "wind_speed_10m",
    "wind_direction_10m",
    "wind_gusts_10m",
]
HOURLY_VARS = ["visibility", "snow_depth", "temperature_2m", "precipitation_probability",
               "precipitation", "weather_code", "is_day"]
DAILY_VARS = ["weather_code", "temperature_2m_max", "temperature_2m_min", "precipitation_sum",
              "precipitation_probability_max", "snowfall_sum", "sunrise", "sunset", "uv_index_max"]


class OpenMeteoWeather:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def current(self, lat: float, lon: float) -> Weather:
        return (await self.fetch(lat, lon))[0]

    async def fetch(self, lat: float, lon: float) -> tuple[Weather, Forecast]:
        resp = await self.client.get(
            OPEN_METEO_FORECAST_URL,
            params={
                "latitude": round(lat, 4),
                "longitude": round(lon, 4),
                "current": ",".join(CURRENT_VARS),
                "hourly": ",".join(HOURLY_VARS),
                "daily": ",".join(DAILY_VARS),
                "forecast_days": 7,
                "timezone": "auto",
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return parse_open_meteo(data), parse_forecast(data)


def _local_to_utc(local_iso: str | None, offset_s: int) -> datetime | None:
    if not local_iso:
        return None
    try:
        local = datetime.fromisoformat(local_iso)
    except ValueError:
        return None
    return (local - timedelta(seconds=offset_s)).replace(tzinfo=timezone.utc)


def parse_open_meteo(data: dict) -> Weather:
    cur = data.get("current") or {}
    offset = int(data.get("utc_offset_seconds") or 0)
    code = cur.get("weather_code")
    code = int(code) if code is not None else None

    # pick hourly values at the current hour
    visibility = snow_depth = None
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    cur_time = cur.get("time")
    if cur_time and times:
        hour_key = cur_time[:13] + ":00"
        idx = times.index(hour_key) if hour_key in times else None
        if idx is not None:
            vis = hourly.get("visibility") or []
            sd = hourly.get("snow_depth") or []
            visibility = vis[idx] if idx < len(vis) else None
            snow_depth = sd[idx] if idx < len(sd) else None

    is_day = cur.get("is_day")
    return Weather(
        source="open-meteo",
        observed_at=_local_to_utc(cur_time, offset),
        temperature_c=cur.get("temperature_2m"),
        apparent_temperature_c=cur.get("apparent_temperature"),
        humidity_pct=cur.get("relative_humidity_2m"),
        precipitation_mm=cur.get("precipitation"),
        rain_mm=cur.get("rain"),
        snowfall_cm=cur.get("snowfall"),
        snow_depth_m=snow_depth,
        weather_code=code,
        condition=wmo.describe(code),
        precip_class=wmo.precip_class(code),
        sky_class=wmo.sky_class(code),
        cloud_cover_pct=cur.get("cloud_cover"),
        wind_speed_kmh=cur.get("wind_speed_10m"),
        wind_gusts_kmh=cur.get("wind_gusts_10m"),
        wind_direction_deg=cur.get("wind_direction_10m"),
        visibility_m=visibility,
        is_day=bool(is_day) if is_day is not None else None,
    )


def _at(series: dict, key: str, i: int):
    vals = series.get(key) or []
    return vals[i] if i < len(vals) else None


def parse_forecast(data: dict, hours: int = 24) -> Forecast:
    cur_time = (data.get("current") or {}).get("time")
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    start = 0
    if cur_time:
        hour_key = cur_time[:13] + ":00"
        start = next((i for i, t in enumerate(times) if t >= hour_key), 0)
    hp = []
    for i in range(start, min(start + hours, len(times))):
        d = _at(hourly, "is_day", i)
        code = _at(hourly, "weather_code", i)
        hp.append(HourPoint(
            time=times[i], temperature_c=_at(hourly, "temperature_2m", i),
            precip_probability_pct=_at(hourly, "precipitation_probability", i),
            precipitation_mm=_at(hourly, "precipitation", i),
            weather_code=int(code) if code is not None else None,
            is_day=bool(d) if d is not None else None,
        ))
    daily = data.get("daily") or {}
    dp = []
    for i, day in enumerate(daily.get("time") or []):
        code = _at(daily, "weather_code", i)
        dp.append(DayPoint(
            date=day, weather_code=int(code) if code is not None else None,
            temp_max_c=_at(daily, "temperature_2m_max", i), temp_min_c=_at(daily, "temperature_2m_min", i),
            precipitation_mm=_at(daily, "precipitation_sum", i),
            precip_probability_pct=_at(daily, "precipitation_probability_max", i),
            snowfall_cm=_at(daily, "snowfall_sum", i),
            sunrise=_at(daily, "sunrise", i), sunset=_at(daily, "sunset", i),
            uv_index_max=_at(daily, "uv_index_max", i),
        ))
    return Forecast(timezone=data.get("timezone"), utc_offset_seconds=int(data.get("utc_offset_seconds") or 0),
                    local_time=cur_time, hourly=hp, daily=dp)
