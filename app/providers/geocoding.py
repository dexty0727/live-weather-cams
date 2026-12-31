"""Place name -> coordinates. Live: Open-Meteo Geocoding API (free, no key)."""
from __future__ import annotations

import httpx

from app.models import Place

OPEN_METEO_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"


class OpenMeteoGeocoder:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def search(self, query: str, count: int = 5) -> list[Place]:
        resp = await self.client.get(
            OPEN_METEO_GEOCODE_URL,
            params={"name": query, "count": count, "language": "en", "format": "json"},
        )
        resp.raise_for_status()
        return parse_geocoding(resp.json())


def parse_geocoding(data: dict) -> list[Place]:
    places = []
    for r in data.get("results") or []:
        if r.get("latitude") is None or r.get("longitude") is None:
            continue
        places.append(
            Place(
                name=r.get("name", "Unknown"),
                latitude=float(r["latitude"]),
                longitude=float(r["longitude"]),
                country=r.get("country"),
                admin1=r.get("admin1"),
                timezone=r.get("timezone"),
                elevation_m=r.get("elevation"),
            )
        )
    return places
