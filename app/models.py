"""Data shapes returned by the API (also the contract the frontend reads)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

PrecipClass = Literal["none", "rain", "snow"]


class Place(BaseModel):
    name: str
    latitude: float
    longitude: float
    country: str | None = None
    admin1: str | None = None
    timezone: str | None = None
    elevation_m: float | None = None


class Weather(BaseModel):
    """Measured / modelled conditions at the point (Open-Meteo)."""
    source: str
    observed_at: datetime | None = None
    temperature_c: float | None = None
    apparent_temperature_c: float | None = None
    humidity_pct: float | None = None
    precipitation_mm: float | None = None
    rain_mm: float | None = None
    snowfall_cm: float | None = None
    snow_depth_m: float | None = None
    weather_code: int | None = None
    condition: str = "Unknown"
    precip_class: PrecipClass | None = None
    sky_class: str | None = None
    cloud_cover_pct: float | None = None
    wind_speed_kmh: float | None = None
    wind_gusts_kmh: float | None = None
    wind_direction_deg: float | None = None
    visibility_m: float | None = None
    is_day: bool | None = None


class HourPoint(BaseModel):
    time: str                       # local ISO time at the place
    temperature_c: float | None = None
    precip_probability_pct: float | None = None
    precipitation_mm: float | None = None
    weather_code: int | None = None
    is_day: bool | None = None


class DayPoint(BaseModel):
    date: str                       # local date
    weather_code: int | None = None
    temp_max_c: float | None = None
    temp_min_c: float | None = None
    precipitation_mm: float | None = None
    precip_probability_pct: float | None = None
    snowfall_cm: float | None = None
    sunrise: str | None = None      # local ISO time
    sunset: str | None = None
    uv_index_max: float | None = None


class Forecast(BaseModel):
    timezone: str | None = None
    utc_offset_seconds: int = 0
    local_time: str | None = None
    hourly: list[HourPoint] = []    # next 24 hours from now
    daily: list[DayPoint] = []      # next 7 days


class AirQuality(BaseModel):
    source: str
    european_aqi: float | None = None
    us_aqi: float | None = None
    pm2_5: float | None = None
    pm10: float | None = None
    ozone: float | None = None
    uv_index: float | None = None
    category: str | None = None     # from US AQI: Good / Moderate / ...


class MetarObservation(BaseModel):
    """A real observation from a nearby airport weather station."""
    station_id: str
    name: str | None = None
    latitude: float
    longitude: float
    distance_km: float
    observed_at: datetime | None = None
    age_minutes: float | None = None
    temperature_c: float | None = None
    dewpoint_c: float | None = None
    wind_speed_kt: float | None = None
    visibility_km: float | None = None
    wx_string: str | None = None
    precip_class: PrecipClass | None = None
    fog: bool = False
    raw: str | None = None


class Camera(BaseModel):
    id: str
    provider: str
    title: str
    latitude: float | None = None
    longitude: float | None = None
    distance_km: float | None = None
    image_url: str | None = None
    thumbnail_url: str | None = None
    player_url: str | None = None
    detail_url: str | None = None
    last_updated: datetime | None = None
    age_minutes: float | None = None
    status: str | None = None
    city: str | None = None
    country: str | None = None
    attribution: str | None = None


class VisionResult(BaseModel):
    """What an AI model reads from one camera image. Also the structured-output schema."""
    precipitation: Literal["none", "rain", "snow", "unknown"] = Field(
        description="Falling precipitation visible in the image right now."
    )
    sky: Literal["clear", "partly_cloudy", "overcast", "fog", "unknown"] = Field(
        description="Sky state; 'fog' if visibility is clearly reduced by fog/mist."
    )
    snow_on_ground: bool | None = Field(description="Lying snow visible; null if ground not visible.")
    wet_surfaces: bool | None = Field(description="Roads/surfaces look wet; null if not visible.")
    light: Literal["day", "night", "twilight"] = Field(description="Lighting conditions.")
    visibility: Literal["good", "moderate", "poor"] = Field(description="How far one can see.")
    image_usable: bool = Field(
        description="False if the image is broken, black, frozen, indoors, or the lens is obstructed."
    )
    confidence: float = Field(description="0.0-1.0 confidence in the precipitation label.")
    notes: str = Field(description="One short sentence on what you see.")


class CameraVision(BaseModel):
    camera_id: str
    model: str
    result: VisionResult | None = None
    error: str | None = None


class SourceSignal(BaseModel):
    source: str              # "weather_model" | "metar:XXXX" | "camera_ai:<id>"
    precip_class: PrecipClass | None
    detail: str | None = None
    weight: float = 1.0


class Consensus(BaseModel):
    headline: str
    precip_class: PrecipClass | None
    agreement: float | None   # weighted share of sources agreeing with the chosen class (0..1)
    n_sources: int
    signals: list[SourceSignal]


class Coverage(BaseModel):
    cameras_found: int
    nearest_camera_km: float | None
    freshest_image_minutes: float | None
    radius_km: float


class Report(BaseModel):
    generated_at: datetime
    mode: Literal["demo", "live"]
    place: Place
    weather: Weather | None = None
    forecast: Forecast | None = None
    air: AirQuality | None = None
    metar: list[MetarObservation] = []
    cameras: list[Camera] = []
    vision: list[CameraVision] = []
    consensus: Consensus
    coverage: Coverage
    warnings: list[str] = []
    timings_ms: dict[str, float] = {}
