"""Live-mode service wiring with every upstream mocked, incl. the real Anthropic SDK over mocked HTTP."""
import json

import anthropic
import httpx
import httpx2
import respx

from app.config import Settings
from app.models import Camera, Place
from app.providers.air import OPEN_METEO_AIR_URL
from app.providers.geocoding import OPEN_METEO_GEOCODE_URL
from app.providers.metar import AVIATION_WEATHER_METAR_URL
from app.providers.vision import ClaudeVisionClassifier
from app.providers.weather import OPEN_METEO_FORECAST_URL
from app.providers.webcams import WINDY_WEBCAMS_URL
from app.service import ConditionsService

ZERMATT = Place(name="Zermatt", latitude=46.0207, longitude=7.7491)


def _mock_upstreams(load):
    respx.get(OPEN_METEO_FORECAST_URL).mock(return_value=httpx.Response(200, json=load("open_meteo_forecast.json")))
    respx.get(OPEN_METEO_GEOCODE_URL).mock(return_value=httpx.Response(200, json=load("geocoding.json")))
    respx.get(AVIATION_WEATHER_METAR_URL).mock(return_value=httpx.Response(200, json=load("metar.json")))
    respx.get(WINDY_WEBCAMS_URL).mock(return_value=httpx.Response(200, json=load("windy.json")))
    respx.get(OPEN_METEO_AIR_URL).mock(return_value=httpx.Response(200, json=load("air.json")))


@respx.mock
async def test_live_report_without_windy_key_warns(load):
    _mock_upstreams(load)
    async with httpx.AsyncClient() as http:
        svc = ConditionsService(Settings(demo_mode=False), http)
        r = await svc.report(ZERMATT)
    assert r.mode == "live" and r.weather.source == "open-meteo"
    assert r.cameras == [] and any("WINDY_API_KEY" in w for w in r.warnings)
    assert r.consensus.precip_class == "snow"
    assert r.forecast.daily[0].sunrise == "2026-12-31T08:09"
    assert r.air.category == "Good" and not any("Air quality" in w for w in r.warnings)


@respx.mock
async def test_live_report_with_windy_and_upstream_failure(load):
    _mock_upstreams(load)
    respx.get(AVIATION_WEATHER_METAR_URL).mock(return_value=httpx.Response(503))
    async with httpx.AsyncClient() as http:
        svc = ConditionsService(Settings(demo_mode=False, windy_api_key="k"), http)
        r = await svc.report(ZERMATT)
        await svc.report(ZERMATT)  # second call is served from cache
    assert r.coverage.cameras_found == 2 and r.cameras[0].provider == "windy"
    assert any("METAR data unavailable" in w for w in r.warnings)
    assert svc.cache.hits >= 2


@respx.mock
async def test_real_sdk_request_shape_and_parse():
    """Exercise the real Anthropic SDK against a mocked Messages endpoint."""
    respx.get("https://img.example/c.jpg").mock(
        return_value=httpx.Response(200, content=b"\xff\xd8x", headers={"content-type": "image/jpeg"}))
    payload = {"precipitation": "rain", "sky": "overcast", "snow_on_ground": False, "wet_surfaces": True,
               "light": "day", "visibility": "moderate", "image_usable": True, "confidence": 0.8, "notes": "Rain."}
    seen = []

    def handler(request):  # the SDK uses httpx2, so mock at its transport layer
        seen.append(request)
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
            "content": [{"type": "text", "text": json.dumps(payload)}],
            "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 500, "output_tokens": 60},
        })

    client = anthropic.AsyncAnthropic(api_key="test-key", max_retries=0,
                                      http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)))
    async with httpx.AsyncClient() as http:
        out = await ClaudeVisionClassifier(http, "claude-opus-5-6", client=client).classify(
            Camera(id="c", provider="t", title="Cam", image_url="https://img.example/c.jpg"))
    assert out.error is None, out.error
    assert out.result.precipitation == "rain"
    assert seen[-1].url.path == "/v1/messages"
    body = json.loads(seen[-1].content)
    assert body["model"] == "claude-opus-5-6"
    assert body["fallbacks"] == "default"
    assert body["output_config"]["effort"] == "low"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert "server-side-fallback-2026-07-01" in seen[-1].headers["anthropic-beta"]
