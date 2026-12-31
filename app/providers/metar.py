"""Nearby airport observations (METAR). Live: aviationweather.gov Data API (free, no key).

METARs are human/sensor-verified surface observations, typically every 30-60 minutes.
We use them as ground truth to check the weather model and the camera AI.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

import httpx

from app.geo import bbox, haversine_km
from app.models import MetarObservation

AVIATION_WEATHER_METAR_URL = "https://aviationweather.gov/api/data/metar"
STATUTE_MILE_KM = 1.609344


class AviationWeatherMetar:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def nearby(self, lat: float, lon: float, radius_km: float, limit: int = 3) -> list[MetarObservation]:
        min_lat, min_lon, max_lat, max_lon = bbox(lat, lon, radius_km)
        resp = await self.client.get(
            AVIATION_WEATHER_METAR_URL,
            params={
                "bbox": f"{min_lat:.3f},{min_lon:.3f},{max_lat:.3f},{max_lon:.3f}",
                "format": "json",
                "hours": 2,
            },
        )
        if resp.status_code == 204:  # no stations in box
            return []
        resp.raise_for_status()
        return parse_metars(resp.json(), lat, lon, radius_km, limit)


def classify_wx(wx: str | None) -> tuple[str | None, bool]:
    """METAR present-weather string -> (precip_class, fog). Vicinity (VC..) groups are ignored."""
    if wx is None:
        return "none", False
    tokens = [t for t in wx.upper().split() if not t.startswith("VC") and not t.startswith("RE")]
    joined = " ".join(tokens)
    fog = any("FG" in t for t in tokens)  # FG, FZFG, BCFG, MIFG, PRFG (BR = mist is not counted)
    if re.search(r"SN|SG|PL|GS", joined):
        return "snow", fog
    if re.search(r"RA|DZ|GR|UP|TS", joined):
        return "rain", fog
    return "none", fog


def _visibility_km(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return round(float(v) * STATUTE_MILE_KM, 2)
    s = str(v).strip().rstrip("+")
    try:
        if "/" in s:
            parts = s.split()
            total = 0.0
            for p in parts:
                if "/" in p:
                    n, d = p.split("/")
                    total += float(n) / float(d)
                else:
                    total += float(p)
            return round(total * STATUTE_MILE_KM, 2)
        return round(float(s) * STATUTE_MILE_KM, 2)
    except ValueError:
        return None


def _obs_time(m: dict) -> datetime | None:
    t = m.get("obsTime")
    if isinstance(t, (int, float)):
        return datetime.fromtimestamp(t, tz=timezone.utc)
    rt = m.get("reportTime")
    if isinstance(rt, str):
        try:
            return datetime.fromisoformat(rt.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def parse_metars(data, lat: float, lon: float, radius_km: float, limit: int) -> list[MetarObservation]:
    if not isinstance(data, list):
        return []
    now = datetime.now(timezone.utc)
    latest: dict[str, MetarObservation] = {}
    for m in data:
        try:
            slat, slon = float(m["lat"]), float(m["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        dist = haversine_km(lat, lon, slat, slon)
        if dist > radius_km:
            continue
        wx = m.get("wxString")
        precip, fog = classify_wx(wx)
        vis_km = _visibility_km(m.get("visib"))
        if vis_km is not None and vis_km < 1.0:
            fog = True
        observed = _obs_time(m)
        obs = MetarObservation(
            station_id=str(m.get("icaoId") or m.get("stationId") or "?"),
            name=m.get("name"),
            latitude=slat,
            longitude=slon,
            distance_km=round(dist, 1),
            observed_at=observed,
            age_minutes=round((now - observed).total_seconds() / 60, 1) if observed else None,
            temperature_c=m.get("temp"),
            dewpoint_c=m.get("dewp"),
            wind_speed_kt=m.get("wspd") if isinstance(m.get("wspd"), (int, float)) else None,
            visibility_km=vis_km,
            wx_string=wx,
            precip_class=precip,
            fog=fog,
            raw=m.get("rawOb"),
        )
        prev = latest.get(obs.station_id)
        if prev is None or (obs.observed_at and prev.observed_at and obs.observed_at > prev.observed_at):
            latest[obs.station_id] = obs
    return sorted(latest.values(), key=lambda o: o.distance_km)[:limit]
