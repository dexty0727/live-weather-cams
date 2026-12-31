"""SQLite log of every report: the dataset for coverage, latency and AI-accuracy analysis.

Tables
  requests      one row per report (place, coverage, latency, weather-model labels)
  observations  one row per camera shown (distance, image age, AI label vs model/METAR labels)
"""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from app.models import Report

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    mode TEXT NOT NULL,
    origin TEXT NOT NULL,            -- 'user' or 'collector'
    place_name TEXT,
    country TEXT,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    cameras_found INTEGER NOT NULL,
    nearest_camera_km REAL,
    freshest_image_min REAL,
    model_weather_code INTEGER,
    model_precip TEXT,
    model_sky TEXT,
    temperature_c REAL,
    metar_station TEXT,
    metar_precip TEXT,
    metar_distance_km REAL,
    consensus_precip TEXT,
    agreement REAL,
    latency_ms REAL,
    timings_json TEXT,
    warnings_json TEXT
);
CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL REFERENCES requests(id),
    ts TEXT NOT NULL,
    camera_id TEXT NOT NULL,
    provider TEXT,
    distance_km REAL,
    image_age_min REAL,
    vision_model TEXT,
    vision_precip TEXT,
    vision_sky TEXT,
    vision_light TEXT,
    vision_usable INTEGER,
    vision_confidence REAL,
    vision_error TEXT,
    model_precip TEXT,
    metar_precip TEXT
);
CREATE INDEX IF NOT EXISTS idx_requests_ts ON requests(ts);
CREATE INDEX IF NOT EXISTS idx_obs_request ON observations(request_id);
"""


class Store:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as con:
            con.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        return con

    def save_report(self, report: Report, origin: str = "user") -> int:
        w = report.weather
        metar = report.metar[0] if report.metar else None
        latency = report.timings_ms.get("total")
        with self._lock, self._connect() as con:
            cur = con.execute(
                """INSERT INTO requests (ts, mode, origin, place_name, country, lat, lon, cameras_found,
                   nearest_camera_km, freshest_image_min, model_weather_code, model_precip, model_sky,
                   temperature_c, metar_station, metar_precip, metar_distance_km, consensus_precip,
                   agreement, latency_ms, timings_json, warnings_json)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    report.generated_at.isoformat(), report.mode, origin, report.place.name,
                    report.place.country, report.place.latitude, report.place.longitude,
                    report.coverage.cameras_found, report.coverage.nearest_camera_km,
                    report.coverage.freshest_image_minutes,
                    w.weather_code if w else None, w.precip_class if w else None, w.sky_class if w else None,
                    w.temperature_c if w else None,
                    metar.station_id if metar else None, metar.precip_class if metar else None,
                    metar.distance_km if metar else None,
                    report.consensus.precip_class, report.consensus.agreement, latency,
                    json.dumps(report.timings_ms), json.dumps(report.warnings),
                ),
            )
            request_id = cur.lastrowid
            vision = {v.camera_id: v for v in report.vision}
            for cam in report.cameras:
                v = vision.get(cam.id)
                r = v.result if v else None
                con.execute(
                    """INSERT INTO observations (request_id, ts, camera_id, provider, distance_km, image_age_min,
                       vision_model, vision_precip, vision_sky, vision_light, vision_usable, vision_confidence,
                       vision_error, model_precip, metar_precip) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        request_id, report.generated_at.isoformat(), cam.id, cam.provider, cam.distance_km,
                        cam.age_minutes, v.model if v else None, r.precipitation if r else None,
                        r.sky if r else None, r.light if r else None,
                        int(r.image_usable) if r else None, r.confidence if r else None,
                        v.error if v else None, w.precip_class if w else None,
                        metar.precip_class if metar else None,
                    ),
                )
            return request_id

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._connect() as con:
            return [dict(r) for r in con.execute(sql, params).fetchall()]
