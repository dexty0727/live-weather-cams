"""Combine precipitation signals from several sources into one headline + an agreement score.

Weights (tunable, and worth calibrating from your own logged data):
  METAR station   1.5 x distance decay   (real observation, but may be tens of km away)
  Weather model   1.0                    (point estimate for the exact location)
  Camera AI       confidence x distance decay x freshness decay (0 if image unusable)
Agreement = weighted share of sources that agree with the winning class.
"""
from __future__ import annotations

import math

from app.models import CameraVision, Camera, Consensus, MetarObservation, SourceSignal, Weather

LABEL = {"none": "No precipitation", "rain": "Raining", "snow": "Snowing"}
SKY_LABEL = {"clear": "Clear", "partly_cloudy": "Partly cloudy", "overcast": "Overcast, dry", "fog": "Foggy"}


def _decay(km: float | None, scale_km: float) -> float:
    if km is None:
        return 0.5
    return math.exp(-km / scale_km)


def build_signals(weather: Weather | None, metars: list[MetarObservation],
                  cameras: list[Camera], vision: list[CameraVision]) -> list[SourceSignal]:
    signals: list[SourceSignal] = []
    if weather and weather.precip_class:
        signals.append(SourceSignal(source="weather_model", precip_class=weather.precip_class,
                                    detail=weather.condition, weight=1.0))
    for m in metars:
        if m.precip_class is None:
            continue
        stale = 0.5 if (m.age_minutes or 0) > 90 else 1.0
        signals.append(SourceSignal(source=f"metar:{m.station_id}", precip_class=m.precip_class,
                                    detail=m.wx_string or "no weather reported",
                                    weight=round(1.5 * _decay(m.distance_km, 50) * stale, 3)))
    cams = {c.id: c for c in cameras}
    for v in vision:
        r = v.result
        if r is None or not r.image_usable or r.precipitation == "unknown":
            continue
        cam = cams.get(v.camera_id)
        fresh = _decay(cam.age_minutes if cam else None, 60)
        dist = _decay(cam.distance_km if cam else None, 25)
        signals.append(SourceSignal(source=f"camera_ai:{v.camera_id}", precip_class=r.precipitation,
                                    detail=r.notes, weight=round(r.confidence * fresh * dist, 3)))
    return signals


def build_consensus(weather: Weather | None, signals: list[SourceSignal]) -> Consensus:
    totals: dict[str, float] = {}
    for s in signals:
        if s.precip_class:
            totals[s.precip_class] = totals.get(s.precip_class, 0.0) + s.weight
    total_w = sum(totals.values())
    if not totals or total_w == 0:
        winner, agreement = None, None
    else:
        winner = max(totals, key=totals.get)
        agreement = round(totals[winner] / total_w, 3)

    bits = []
    sky = weather.sky_class if weather else None
    if winner in ("rain", "snow"):
        bits.append(LABEL[winner])
    elif winner == "none" and sky:
        bits.append(SKY_LABEL.get(sky, LABEL["none"]))
    elif winner == "none":
        bits.append(LABEL["none"])
    elif weather:
        bits.append(weather.condition)
    if weather and weather.temperature_c is not None:
        bits.append(f"{weather.temperature_c:.0f} °C")
    headline = ", ".join(bits) if bits else "No data"
    return Consensus(headline=headline, precip_class=winner, agreement=agreement,
                     n_sources=len(signals), signals=signals)
