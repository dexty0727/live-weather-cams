from datetime import datetime, timezone

from app.analytics import confusion, summary
from app.consensus import build_consensus, build_signals
from app.models import (Camera, CameraVision, Consensus, Coverage, MetarObservation, Place, Report,
                        VisionResult, Weather)
from app.storage import Store


def _vision(precip, conf=0.9, usable=True):
    return VisionResult(precipitation=precip, sky="overcast", snow_on_ground=None, wet_surfaces=None,
                        light="day", visibility="good", image_usable=usable, confidence=conf, notes="x")


def test_consensus_majority_and_agreement():
    w = Weather(source="t", weather_code=61, precip_class="rain", condition="Slight rain", temperature_c=8.2)
    m = [MetarObservation(station_id="EGLC", latitude=0, longitude=0, distance_km=0, precip_class="rain")]
    cams = [Camera(id="c1", provider="t", title="a", distance_km=0, age_minutes=0)]
    v = [CameraVision(camera_id="c1", model="t", result=_vision("none", conf=0.5))]
    sig = build_signals(w, m, cams, v)
    c = build_consensus(w, sig)
    assert c.precip_class == "rain"
    assert c.headline == "Raining, 8 °C"
    assert abs(c.agreement - (1.0 + 1.5) / (1.0 + 1.5 + 0.5)) < 1e-3


def test_unusable_camera_ignored_and_no_data():
    cams = [Camera(id="c1", provider="t", title="a")]
    v = [CameraVision(camera_id="c1", model="t", result=_vision("snow", usable=False))]
    assert build_signals(None, [], cams, v) == []
    c = build_consensus(None, [])
    assert c.precip_class is None and c.agreement is None and c.headline == "No data"


def test_confusion_metrics():
    m = confusion([("rain", "rain"), ("rain", "none"), ("snow", "snow"), ("none", "none"), ("none", "rain")])
    assert m["n"] == 5 and m["accuracy"] == 0.6
    assert m["matrix"]["rain"]["none"] == 1
    assert m["per_class"]["rain"]["precision"] == 0.5 and m["per_class"]["rain"]["recall"] == 0.5
    assert m["per_class"]["snow"]["f1"] == 1.0


def test_store_roundtrip_and_summary(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    w = Weather(source="t", weather_code=73, precip_class="snow", condition="Snow")
    cam = Camera(id="c1", provider="t", title="a", distance_km=3, age_minutes=5)
    r = Report(
        generated_at=datetime.now(timezone.utc), mode="demo", place=Place(name="X", latitude=1, longitude=2),
        weather=w, metar=[MetarObservation(station_id="S", latitude=0, longitude=0, distance_km=10, precip_class="snow")],
        cameras=[cam], vision=[CameraVision(camera_id="c1", model="t", result=_vision("rain"))],
        consensus=Consensus(headline="h", precip_class="snow", agreement=0.7, n_sources=3, signals=[]),
        coverage=Coverage(cameras_found=1, nearest_camera_km=3, freshest_image_minutes=5, radius_km=25),
        timings_ms={"total": 120.0},
    )
    store.save_report(r)
    s = summary(store)
    assert s["coverage"]["share_with_camera_within_10km"] == 1.0
    assert s["latency"]["p50_ms"] == 120.0
    assert s["vision_vs_metar"]["matrix"]["snow"]["rain"] == 1
    assert s["model_vs_metar"]["accuracy"] == 1.0


def test_dry_headline_uses_sky():
    w = Weather(source="t", weather_code=45, precip_class="none", sky_class="fog", condition="Fog", temperature_c=0.8)
    c = build_consensus(w, build_signals(w, [], [], []))
    assert c.headline == "Foggy, 1 °C"
