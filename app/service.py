"""Builds a Report for a place: fan out to all providers concurrently, then merge."""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone

import httpx

from app.cache import TTLCache
from app.config import Settings
from app.consensus import build_consensus, build_signals
from app.geo import validate_latlon
from app.models import Camera, CameraVision, Coverage, Place, Report
from app.providers import demo
from app.providers.air import OpenMeteoAir
from app.providers.geocoding import OpenMeteoGeocoder
from app.providers.metar import AviationWeatherMetar
from app.providers.vision import ClaudeVisionClassifier, DisabledVision
from app.providers.weather import OpenMeteoWeather
from app.providers.webcams import NoWebcams, WindyWebcams
from app.storage import Store

log = logging.getLogger(__name__)


class ConditionsService:
    def __init__(self, settings: Settings, http: httpx.AsyncClient, store: Store | None = None,
                 cache: TTLCache | None = None, vision=None) -> None:
        self.s = settings
        self.http = http
        self.store = store
        self.cache = cache or TTLCache()
        if settings.demo_mode:
            self.geocoder, self.weather, self.metar = demo.DemoGeocoder(), demo.DemoWeather(), demo.DemoMetar()
            self.air = demo.DemoAir()
            self.webcams = demo.DemoWebcams()
            self.vision = vision or (demo.DemoVision() if settings.vision_enabled else DisabledVision())
        else:
            self.geocoder = OpenMeteoGeocoder(http)
            self.weather = OpenMeteoWeather(http)
            self.air = OpenMeteoAir(http)
            self.metar = AviationWeatherMetar(http)
            self.webcams = WindyWebcams(http, settings.windy_api_key) if settings.windy_configured else NoWebcams()
            self.vision = vision or (
                ClaudeVisionClassifier(http, settings.vision_model, settings.vision_effort)
                if settings.vision_enabled else DisabledVision()
            )

    @property
    def mode(self) -> str:
        return "demo" if self.s.demo_mode else "live"

    async def geocode(self, query: str, count: int = 5) -> list[Place]:
        key = f"geo:{self.mode}:{query.strip().lower()}:{count}"
        return await self.cache.get_or_set(key, self.s.ttl_geocode, lambda: self.geocoder.search(query, count)) or []

    async def _timed(self, name: str, timings: dict, coro):
        t0 = time.perf_counter()
        try:
            return await coro
        finally:
            timings[name] = round((time.perf_counter() - t0) * 1000, 1)

    async def report(self, place: Place, with_vision: bool = True, origin: str = "user") -> Report:
        validate_latlon(place.latitude, place.longitude)
        t0 = time.perf_counter()
        lat, lon = place.latitude, place.longitude
        ck = f"{self.mode}:{round(lat, 3)}:{round(lon, 3)}"  # ~100 m grid
        timings: dict[str, float] = {}
        warnings: list[str] = []

        weather_r, air_r, metar_r, cams_r = await asyncio.gather(
            self._timed("weather", timings, self.cache.get_or_set(
                f"wx:{ck}", self.s.ttl_weather, lambda: self.weather.fetch(lat, lon))),
            self._timed("air", timings, self.cache.get_or_set(
                f"air:{ck}", self.s.ttl_weather, lambda: self.air.current(lat, lon))),
            self._timed("metar", timings, self.cache.get_or_set(
                f"metar:{ck}", self.s.ttl_metar, lambda: self.metar.nearby(lat, lon, self.s.metar_radius_km))),
            self._timed("webcams", timings, self.cache.get_or_set(
                f"cams:{ck}:{self.s.camera_radius_km}", self.s.ttl_webcams,
                lambda: self.webcams.nearby(lat, lon, self.s.camera_radius_km, self.s.max_cameras))),
            return_exceptions=True,
        )
        weather, forecast = (None, None) if isinstance(weather_r, BaseException) else weather_r
        air = None if isinstance(air_r, BaseException) else air_r
        metars = [] if isinstance(metar_r, BaseException) else (metar_r or [])
        cameras: list[Camera] = [] if isinstance(cams_r, BaseException) else (cams_r or [])
        for name, r in (("Weather", weather_r), ("Air quality", air_r), ("METAR", metar_r), ("Webcam", cams_r)):
            if isinstance(r, BaseException):
                log.warning("%s provider failed: %r", name, r)
                warnings.append(f"{name} data unavailable ({type(r).__name__}).")

        if not self.s.demo_mode and not self.s.windy_configured:
            warnings.append("No webcam provider configured: set WINDY_API_KEY to show cameras.")
        elif not cameras and not isinstance(cams_r, BaseException):
            warnings.append(f"No public webcams found within {self.s.camera_radius_km:.0f} km.")
        if not metars and not isinstance(metar_r, BaseException):
            warnings.append(f"No airport weather station within {self.s.metar_radius_km:.0f} km.")
        if any((c.distance_km or 0) > 15 for c in cameras[:1]):
            warnings.append("Nearest camera is more than 15 km away; local weather may differ.")

        vision: list[CameraVision] = []
        if with_vision and self.s.vision_enabled and cameras:
            targets = [c for c in cameras if c.image_url][: self.s.vision_max_cameras]
            vision = list(await self._timed("vision", timings, asyncio.gather(*[self._classify(c) for c in targets])))
            errors = {v.error for v in vision if v.error}
            if errors:
                warnings.append("Camera AI: " + "; ".join(sorted(errors)))

        signals = build_signals(weather, metars, cameras, vision)
        consensus = build_consensus(weather, signals)
        ages = [c.age_minutes for c in cameras if c.age_minutes is not None]
        coverage = Coverage(
            cameras_found=len(cameras),
            nearest_camera_km=min((c.distance_km for c in cameras if c.distance_km is not None), default=None),
            freshest_image_minutes=min(ages) if ages else None,
            radius_km=self.s.camera_radius_km,
        )
        timings["total"] = round((time.perf_counter() - t0) * 1000, 1)
        report = Report(
            generated_at=datetime.now(timezone.utc), mode=self.mode, place=place, weather=weather,
            forecast=forecast, air=air, metar=metars, cameras=cameras, vision=vision, consensus=consensus, coverage=coverage,
            warnings=warnings, timings_ms=timings,
        )
        if self.store and self.s.store_observations:
            try:
                await asyncio.to_thread(self.store.save_report, report, origin)
            except Exception:  # logging must never break the user request
                log.exception("failed to store report")
        return report

    async def _classify(self, cam: Camera) -> CameraVision:
        key = f"vision:{cam.id}:{cam.last_updated.isoformat() if cam.last_updated else cam.image_url}"
        cached = self.cache.get(key)
        if cached is not None:
            self.cache.hits += 1
            return cached
        self.cache.misses += 1
        result = await self.vision.classify(cam)
        if result.result is not None:  # don't cache failures
            self.cache.set(key, result, self.s.ttl_vision)
        return result
