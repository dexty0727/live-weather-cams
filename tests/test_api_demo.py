"""End-to-end through the FastAPI app in demo mode (no network)."""
import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("VISION_ENABLED", "true")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "obs.sqlite"))
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "1000")
    import app.config
    app.config.get_settings.cache_clear()
    import app.main
    importlib.reload(app.main)
    with TestClient(app.main.app) as c:
        yield c
    app.config.get_settings.cache_clear()


def test_health(client):
    h = client.get("/api/health").json()
    assert h["mode"] == "demo" and h["providers"]["vision"] == "demo"


def test_conditions_by_name(client):
    r = client.get("/api/conditions", params={"q": "zermatt"}).json()
    assert r["place"]["name"] == "Zermatt"
    assert r["consensus"]["precip_class"] == "snow"
    assert r["coverage"]["cameras_found"] == 3
    assert len(r["vision"]) == 2  # VISION_MAX_CAMERAS default
    assert r["weather"]["temperature_c"] == -6.4


def test_conditions_disagreement_lowers_agreement(client):
    r = client.get("/api/conditions", params={"q": "London"}).json()
    assert r["consensus"]["precip_class"] == "rain"
    assert r["consensus"]["agreement"] < 1.0


def test_conditions_by_point_anywhere(client):
    r = client.get("/api/conditions", params={"lat": -20.1, "lon": 130.4}).json()
    assert r["weather"]["source"] == "demo"
    assert r["consensus"]["headline"]


def test_coverage_gap_warns(client):
    r = client.get("/api/conditions", params={"q": "Nairobi"}).json()
    assert r["coverage"]["cameras_found"] == 0
    assert any("No public webcams" in w for w in r["warnings"])


def test_errors(client):
    assert client.get("/api/conditions").status_code == 400
    assert client.get("/api/conditions", params={"q": "Atlantis"}).status_code == 404
    assert client.get("/api/conditions", params={"lat": 100, "lon": 0}).status_code == 422


def test_analytics_and_export(client):
    for q in ["Zermatt", "London", "Nairobi"]:
        client.get("/api/conditions", params={"q": q})
    a = client.get("/api/analytics").json()
    assert a["coverage"]["requests"] == 3
    assert a["vision_vs_metar"]["n"] >= 3
    csv = client.get("/api/export/observations.csv")
    assert csv.status_code == 200 and csv.text.startswith("id,request_id")
    assert client.get("/api/export/secrets.csv").status_code == 404


def test_frontend_and_demo_image(client):
    assert "Live Weather Cams" in client.get("/").text
    svg = client.get("/demo-images/snow.svg")
    assert svg.headers["content-type"].startswith("image/svg+xml")


def test_rate_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "o.sqlite"))
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "2")
    import app.config, app.main
    app.config.get_settings.cache_clear()
    importlib.reload(app.main)
    with TestClient(app.main.app) as c:
        codes = [c.get("/api/conditions", params={"q": "Tokyo"}).status_code for _ in range(3)]
    app.config.get_settings.cache_clear()
    assert codes == [200, 200, 429]


def test_demo_has_forecast_and_air(client):
    r = client.get("/api/conditions", params={"q": "Tokyo"}).json()
    assert len(r["forecast"]["hourly"]) == 24 and len(r["forecast"]["daily"]) == 7
    assert r["air"]["category"]
