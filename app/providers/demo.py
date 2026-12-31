"""Demo providers: same interfaces as the live ones, backed by app/demo/fixtures.json.

Named places return curated scenarios. Any other point on the map gets synthetic but
deterministic values (seeded by the rounded coordinates), so the whole UI works offline.
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from app import wmo
from app.geo import haversine_km
from app.models import (AirQuality, Camera, CameraVision, DayPoint, Forecast, HourPoint, MetarObservation, Place,
                        VisionResult, Weather)
from app.providers.air import aqi_category

FIXTURES = Path(__file__).resolve().parent.parent / "demo" / "fixtures.json"
NEAR_FIXTURE_KM = 60.0
SCENE_FOR_CODE = {"rain": "rain", "snow": "snow"}


@lru_cache
def fixtures() -> list[dict]:
    return json.loads(FIXTURES.read_text())["places"]


def _nearest_fixture(lat: float, lon: float) -> dict | None:
    best, best_d = None, NEAR_FIXTURE_KM
    for p in fixtures():
        d = haversine_km(lat, lon, p["latitude"], p["longitude"])
        if d <= best_d:
            best, best_d = p, d
    return best


def _rng(lat: float, lon: float, salt: str = "") -> random.Random:
    return random.Random(f"{round(lat, 1)}:{round(lon, 1)}:{salt}")


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _synthetic_code(rng: random.Random, temp: float) -> int:
    codes = [0, 1, 2, 3, 3, 45, 61, 63, 80]
    if temp < 1:
        codes += [71, 73, 85]
    return rng.choice(codes)


def _scene(code: int | None, is_day: bool | None) -> str:
    if is_day is False:
        return "night"
    pc, sky = wmo.precip_class(code), wmo.sky_class(code)
    if pc in SCENE_FOR_CODE:
        return SCENE_FOR_CODE[pc]
    return {"fog": "fog", "overcast": "cloudy", "partly_cloudy": "partly", "clear": "clear"}.get(sky or "", "cloudy")


class DemoGeocoder:
    async def search(self, query: str, count: int = 5) -> list[Place]:
        q = query.strip().lower()
        out = [
            Place(**{k: p[k] for k in ("name", "country", "admin1", "latitude", "longitude", "timezone", "elevation_m")})
            for p in fixtures()
            if q and (q in p["name"].lower() or q in (p.get("country") or "").lower())
        ]
        return out[:count]


class DemoWeather:
    async def fetch(self, lat: float, lon: float) -> tuple[Weather, Forecast]:
        w = await self.current(lat, lon)
        return w, _demo_forecast(lat, lon, w)

    async def current(self, lat: float, lon: float) -> Weather:
        fx = _nearest_fixture(lat, lon)
        if fx:
            w = dict(fx["weather"])
        else:
            rng = _rng(lat, lon, "wx")
            temp = round(28 - 0.5 * abs(lat) + rng.uniform(-4, 4), 1)
            code = _synthetic_code(rng, temp)
            pc = wmo.precip_class(code)
            w = {
                "weather_code": code, "temperature_c": temp,
                "apparent_temperature_c": round(temp - rng.uniform(0, 4), 1),
                "humidity_pct": rng.randint(30, 98),
                "precipitation_mm": round(rng.uniform(0.1, 2.0), 1) if pc != "none" else 0.0,
                "rain_mm": round(rng.uniform(0.1, 2.0), 1) if pc == "rain" else 0.0,
                "snowfall_cm": round(rng.uniform(0.1, 1.0), 2) if pc == "snow" else 0.0,
                "snow_depth_m": round(rng.uniform(0, 0.5), 2) if temp < 2 else 0.0,
                "cloud_cover_pct": rng.randint(0, 100),
                "wind_speed_kmh": round(rng.uniform(2, 35), 1),
                "wind_gusts_kmh": round(rng.uniform(10, 60), 1),
                "wind_direction_deg": rng.randint(0, 359),
                "visibility_m": 500 if code in (45, 48) else rng.randint(4000, 30000),
                "is_day": True,
            }
        code = w["weather_code"]
        return Weather(
            source="demo", observed_at=_now(), condition=wmo.describe(code),
            precip_class=wmo.precip_class(code), sky_class=wmo.sky_class(code), **w,
        )


def _local_now(lat: float, lon: float) -> datetime:
    # approximate local time from longitude (good enough for demo data)
    return (datetime.now(timezone.utc) + timedelta(hours=round(lon / 15))).replace(minute=0, second=0, microsecond=0, tzinfo=None)


def _demo_forecast(lat: float, lon: float, w: Weather) -> Forecast:
    rng = _rng(lat, lon, "fc")
    now = _local_now(lat, lon)
    base = w.temperature_c if w.temperature_c is not None else 15.0
    pc = w.precip_class or "none"
    hourly = []
    for h in range(24):
        t = now + timedelta(hours=h)
        is_day = 7 <= t.hour < 17
        diurnal = 3.0 * (1 if is_day else -1) * (0.5 if h < 3 else 1)
        code = w.weather_code if h < 5 else rng.choice([w.weather_code or 0, 2, 3, 1])
        prob = (70 - h * 2) if pc != "none" and h < 8 else rng.randint(0, 30)
        hourly.append(HourPoint(time=t.strftime("%Y-%m-%dT%H:%M"), temperature_c=round(base + diurnal + rng.uniform(-1, 1), 1),
                                precip_probability_pct=max(0, prob), precipitation_mm=round(rng.uniform(0.1, 1.5), 1) if prob > 50 else 0.0,
                                weather_code=code, is_day=is_day))
    daily = []
    for d in range(7):
        day = now + timedelta(days=d)
        code = w.weather_code if d == 0 else rng.choice([0, 1, 2, 3, 61, 80, 71 if base < 2 else 63])
        tmax = round(base + 3 + rng.uniform(-3, 3), 1)
        precip_like = code is not None and code >= 51
        daily.append(DayPoint(
            date=day.strftime("%Y-%m-%d"), weather_code=code, temp_max_c=tmax, temp_min_c=round(tmax - rng.uniform(4, 9), 1),
            precipitation_mm=round(rng.uniform(1, 12), 1) if precip_like else 0.0,
            precip_probability_pct=rng.randint(55, 95) if precip_like else rng.randint(0, 25),
            snowfall_cm=round(rng.uniform(1, 10), 1) if code in (71, 73, 75, 85, 86) else 0.0,
            sunrise=day.strftime("%Y-%m-%d") + f"T0{rng.randint(6, 7)}:{rng.randint(10, 59)}",
            sunset=day.strftime("%Y-%m-%d") + f"T{rng.randint(16, 19)}:{rng.randint(10, 59)}",
            uv_index_max=round(max(0.0, 10 - abs(lat) / 8 + rng.uniform(-1, 1)), 1)))
    return Forecast(timezone="demo", utc_offset_seconds=round(lon / 15) * 3600,
                    local_time=now.strftime("%Y-%m-%dT%H:%M"), hourly=hourly, daily=daily)


class DemoAir:
    async def current(self, lat: float, lon: float) -> AirQuality:
        rng = _rng(lat, lon, "air")
        us = rng.randint(15, 160) if abs(lat) < 40 else rng.randint(10, 70)
        return AirQuality(source="demo", european_aqi=round(us * 0.6), us_aqi=us, pm2_5=round(us / 4, 1),
                          pm10=round(us / 2.5, 1), ozone=rng.randint(30, 110),
                          uv_index=round(max(0.0, 8 - abs(lat) / 9), 1), category=aqi_category(us))


class DemoMetar:
    async def nearby(self, lat: float, lon: float, radius_km: float, limit: int = 3) -> list[MetarObservation]:
        fx = _nearest_fixture(lat, lon)
        if not fx:
            return []
        from app.providers.metar import classify_wx

        out = []
        for i, m in enumerate(fx["metar"]):
            dist = haversine_km(lat, lon, m["latitude"], m["longitude"])
            if dist > radius_km:
                continue
            precip, fog = classify_wx(m.get("wx_string"))
            if m.get("visibility_km") is not None and m["visibility_km"] < 1:
                fog = True
            out.append(MetarObservation(
                distance_km=round(dist, 1), observed_at=_now() - timedelta(minutes=10 + 20 * i),
                age_minutes=10 + 20 * i, precip_class=precip, fog=fog, **m,
            ))
        return sorted(out, key=lambda o: o.distance_km)[:limit]


class DemoWebcams:
    async def nearby(self, lat: float, lon: float, radius_km: float, limit: int) -> list[Camera]:
        fx = _nearest_fixture(lat, lon)
        now = _now()
        cams: list[Camera] = []
        if fx:
            for i, c in enumerate(fx["cameras"]):
                clat, clon = fx["latitude"] + c["dlat"], fx["longitude"] + c["dlon"]
                cams.append(self._cam(f"demo:{fx['name'].lower().replace(' ', '-')}-{i}", c["title"], clat, clon,
                                      lat, lon, c["scene"], c["age"], now, fx.get("country"), fx["name"]))
        else:
            rng = _rng(lat, lon, "cams")
            weather = await DemoWeather().current(lat, lon)
            scene = _scene(weather.weather_code, weather.is_day)
            for i in range(rng.choice([0, 0, 1, 2])):  # sparse on purpose: most of the world has few cams
                clat = lat + rng.uniform(-0.15, 0.15)
                clon = lon + rng.uniform(-0.15, 0.15)
                cams.append(self._cam(f"demo:synthetic-{round(lat, 1)}-{round(lon, 1)}-{i}",
                                      f"Synthetic webcam #{i + 1}", clat, clon, lat, lon, scene,
                                      rng.randint(1, 45), now, None, None))
        cams = [c for c in cams if c.distance_km is not None and c.distance_km <= radius_km]
        cams.sort(key=lambda c: c.distance_km or 0)
        return cams[:limit]

    @staticmethod
    def _cam(cid, title, clat, clon, lat, lon, scene, age, now, country, city) -> Camera:
        return Camera(
            id=cid, provider="demo", title=title, latitude=round(clat, 5), longitude=round(clon, 5),
            distance_km=round(haversine_km(lat, lon, clat, clon), 1),
            image_url=f"/demo-images/{scene}.svg?cam={cid}",
            thumbnail_url=f"/demo-images/{scene}.svg?cam={cid}&thumb=1",
            detail_url=None, last_updated=now - timedelta(minutes=age), age_minutes=float(age),
            status="active", city=city, country=country, attribution="Demo image (generated)",
        )


class DemoVision:
    """Returns the curated label from fixtures, or a label derived from the scene."""

    async def classify(self, camera: Camera) -> CameraVision:
        for p in fixtures():
            prefix = f"demo:{p['name'].lower().replace(' ', '-')}-"
            if camera.id.startswith(prefix):
                idx = int(camera.id[len(prefix):])
                return CameraVision(camera_id=camera.id, model="demo",
                                    result=VisionResult(**p["cameras"][idx]["vision"]))
        scene = (camera.image_url or "").split("/demo-images/")[-1].split(".svg")[0]
        precip = {"rain": "rain", "snow": "snow"}.get(scene, "none")
        sky = {"fog": "fog", "clear": "clear", "partly": "partly_cloudy", "night": "unknown"}.get(scene, "overcast")
        return CameraVision(camera_id=camera.id, model="demo", result=VisionResult(
            precipitation=precip, sky=sky, snow_on_ground=scene == "snow", wet_surfaces=scene == "rain",
            light="night" if scene == "night" else "day", visibility="poor" if scene == "fog" else "good",
            image_usable=True, confidence=0.7, notes=f"Synthetic label for a '{scene}' scene."))
