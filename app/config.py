"""Runtime configuration, read from environment variables (and a local .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _float(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw not in (None, "") else default


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    return int(raw) if raw not in (None, "") else default


@dataclass(frozen=True)
class Settings:
    # DEMO_MODE=true serves built-in sample data: no network, no keys needed.
    demo_mode: bool = True

    # --- Webcams (Windy Webcams API v3) ---
    windy_api_key: str | None = None
    camera_radius_km: float = 25.0          # search radius around the requested point
    max_cameras: int = 6                    # cameras returned per request

    # --- AI vision (Claude) ---
    vision_enabled: bool = False
    vision_model: str = "claude-opus-5-6"
    vision_effort: str = "low"              # classification is simple: low effort keeps cost down
    vision_max_cameras: int = 2             # classify only the N nearest cameras per request

    # --- METAR (airport observations, used as ground truth) ---
    metar_radius_km: float = 75.0

    # --- Caching (seconds) ---
    ttl_geocode: int = 86_400
    ttl_weather: int = 600
    ttl_metar: int = 900
    ttl_webcams: int = 300                  # Windy image URLs carry expiring tokens: keep this short
    ttl_vision: int = 1_800

    # --- Misc ---
    http_timeout_s: float = 10.0
    user_agent: str = "live-weather-cams/0.1"
    db_path: Path = field(default_factory=lambda: ROOT / "data" / "observations.sqlite")
    rate_limit_per_minute: int = 30
    store_observations: bool = True

    @property
    def windy_configured(self) -> bool:
        return bool(self.windy_api_key)


@lru_cache
def get_settings() -> Settings:
    db = os.getenv("DB_PATH")
    return Settings(
        demo_mode=_bool("DEMO_MODE", True),
        windy_api_key=os.getenv("WINDY_API_KEY") or None,
        camera_radius_km=_float("CAMERA_RADIUS_KM", 25.0),
        max_cameras=_int("MAX_CAMERAS", 6),
        vision_enabled=_bool("VISION_ENABLED", False),
        vision_model=os.getenv("VISION_MODEL", "claude-opus-5-6"),
        vision_effort=os.getenv("VISION_EFFORT", "low"),
        vision_max_cameras=_int("VISION_MAX_CAMERAS", 2),
        metar_radius_km=_float("METAR_RADIUS_KM", 75.0),
        ttl_geocode=_int("TTL_GEOCODE", 86_400),
        ttl_weather=_int("TTL_WEATHER", 600),
        ttl_metar=_int("TTL_METAR", 900),
        ttl_webcams=_int("TTL_WEBCAMS", 300),
        ttl_vision=_int("TTL_VISION", 1_800),
        http_timeout_s=_float("HTTP_TIMEOUT_S", 10.0),
        user_agent=os.getenv("USER_AGENT", "live-weather-cams/0.1"),
        db_path=Path(db) if db else ROOT / "data" / "observations.sqlite",
        rate_limit_per_minute=_int("RATE_LIMIT_PER_MINUTE", 30),
        store_observations=_bool("STORE_OBSERVATIONS", True),
    )
