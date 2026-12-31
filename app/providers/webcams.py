"""Public webcams near a point. Live: Windy Webcams API v3 (needs a free API key).

Docs: https://api.windy.com/webcams/docs
- Auth: header `x-windy-api-key` (query-param keys from v2 no longer work).
- Search: `nearby=<lat>,<lon>,<radius_km>`; `include=images,location,player,urls`.
- Image URLs carry tokens that expire (short on the free tier), so cache results briefly and
  always show the provider's attribution/link next to the image (required by Windy's terms).

The parser is defensive because field availability varies by plan and API revision.
"""
from __future__ import annotations

from datetime import datetime, timezone

import httpx

from app.geo import haversine_km
from app.models import Camera

WINDY_WEBCAMS_URL = "https://api.windy.com/webcams/api/v3/webcams"
WINDY_MAX_RADIUS_KM = 250
WINDY_ATTRIBUTION = "Webcams provided by windy.com"


class WindyWebcams:
    def __init__(self, client: httpx.AsyncClient, api_key: str) -> None:
        self.client = client
        self.api_key = api_key

    async def nearby(self, lat: float, lon: float, radius_km: float, limit: int) -> list[Camera]:
        radius = max(1, min(int(round(radius_km)), WINDY_MAX_RADIUS_KM))
        resp = await self.client.get(
            WINDY_WEBCAMS_URL,
            params={
                "nearby": f"{lat:.5f},{lon:.5f},{radius}",
                "include": "images,location,player,urls",
                "limit": min(max(limit * 2, limit), 50),  # over-fetch, then drop inactive/stale ones
                "lang": "en",
            },
            headers={"x-windy-api-key": self.api_key},
        )
        resp.raise_for_status()
        return parse_windy(resp.json(), lat, lon, limit)


def _first_str(*vals) -> str | None:
    for v in vals:
        if isinstance(v, str) and v:
            return v
    return None


def _parse_dt(s) -> datetime | None:
    if not isinstance(s, str):
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def parse_windy(data: dict, lat: float, lon: float, limit: int) -> list[Camera]:
    now = datetime.now(timezone.utc)
    cams: list[Camera] = []
    for w in data.get("webcams") or []:
        cam_id = w.get("webcamId") or w.get("id")
        if cam_id is None:
            continue
        status = w.get("status")
        if status and status != "active":
            continue
        loc = w.get("location") or {}
        clat, clon = loc.get("latitude"), loc.get("longitude")
        images = w.get("images") or {}
        current = images.get("current") or {}
        daylight = images.get("daylight") or {}
        player = w.get("player") or {}
        urls = w.get("urls") or {}
        if isinstance(player, dict):
            player_url = _first_str(
                player.get("live") if isinstance(player.get("live"), str) else None,
                player.get("day") if isinstance(player.get("day"), str) else None,
                (player.get("day") or {}).get("embed") if isinstance(player.get("day"), dict) else None,
            )
        else:
            player_url = None
        updated = _parse_dt(w.get("lastUpdatedOn"))
        dist = haversine_km(lat, lon, clat, clon) if clat is not None and clon is not None else None
        cams.append(
            Camera(
                id=f"windy:{cam_id}",
                provider="windy",
                title=w.get("title") or f"Webcam {cam_id}",
                latitude=clat,
                longitude=clon,
                distance_km=round(dist, 1) if dist is not None else None,
                image_url=_first_str(current.get("preview"), current.get("thumbnail"), daylight.get("preview")),
                thumbnail_url=_first_str(current.get("thumbnail"), current.get("icon"), daylight.get("thumbnail")),
                player_url=player_url,
                detail_url=_first_str(urls.get("detail"), f"https://www.windy.com/webcams/{cam_id}"),
                last_updated=updated,
                age_minutes=round((now - updated).total_seconds() / 60, 1) if updated else None,
                status=status,
                city=loc.get("city"),
                country=loc.get("country"),
                attribution=WINDY_ATTRIBUTION,
            )
        )
    # rank: has an image first, then distance, then freshness
    cams.sort(key=lambda c: (c.image_url is None, c.distance_km if c.distance_km is not None else 1e9,
                             c.age_minutes if c.age_minutes is not None else 1e9))
    return cams[:limit]


class NoWebcams:
    """Used when no webcam provider is configured: returns nothing, the report adds a warning."""

    async def nearby(self, lat: float, lon: float, radius_km: float, limit: int) -> list[Camera]:
        return []
