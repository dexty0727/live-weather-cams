"""Air quality + UV now. Live: Open-Meteo Air Quality API (free, no key)."""
from __future__ import annotations

import httpx

from app.models import AirQuality

OPEN_METEO_AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
CURRENT_VARS = ["european_aqi", "us_aqi", "pm2_5", "pm10", "ozone", "uv_index"]

# US EPA AQI bands
US_AQI_BANDS = [(50, "Good"), (100, "Moderate"), (150, "Unhealthy for sensitive groups"),
                (200, "Unhealthy"), (300, "Very unhealthy"), (10_000, "Hazardous")]


def aqi_category(us_aqi: float | None) -> str | None:
    if us_aqi is None:
        return None
    return next(label for upper, label in US_AQI_BANDS if us_aqi <= upper)


class OpenMeteoAir:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def current(self, lat: float, lon: float) -> AirQuality:
        resp = await self.client.get(OPEN_METEO_AIR_URL, params={
            "latitude": round(lat, 4), "longitude": round(lon, 4), "current": ",".join(CURRENT_VARS)})
        resp.raise_for_status()
        return parse_air(resp.json())


def parse_air(data: dict) -> AirQuality:
    cur = data.get("current") or {}
    us = cur.get("us_aqi")
    return AirQuality(source="open-meteo", european_aqi=cur.get("european_aqi"), us_aqi=us,
                      pm2_5=cur.get("pm2_5"), pm10=cur.get("pm10"), ozone=cur.get("ozone"),
                      uv_index=cur.get("uv_index"), category=aqi_category(us))
