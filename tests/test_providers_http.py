"""Live providers against mocked HTTP: checks the request we send and the parsing of what comes back."""
import httpx
import respx

from app.providers.geocoding import OPEN_METEO_GEOCODE_URL, OpenMeteoGeocoder
from app.providers.metar import AVIATION_WEATHER_METAR_URL, AviationWeatherMetar
from app.providers.weather import OPEN_METEO_FORECAST_URL, OpenMeteoWeather
from app.providers.webcams import WINDY_WEBCAMS_URL, WindyWebcams


@respx.mock
async def test_open_meteo_request(load):
    route = respx.get(OPEN_METEO_FORECAST_URL).mock(return_value=httpx.Response(200, json=load("open_meteo_forecast.json")))
    async with httpx.AsyncClient() as http:
        w = await OpenMeteoWeather(http).current(46.0207, 7.7491)
    params = route.calls.last.request.url.params
    assert "temperature_2m" in params["current"] and "weather_code" in params["current"]
    assert params["hourly"].startswith("visibility,snow_depth")
    assert "sunrise" in params["daily"] and params["forecast_days"] == "7"
    assert w.precip_class == "snow"


@respx.mock
async def test_geocoder_request(load):
    route = respx.get(OPEN_METEO_GEOCODE_URL).mock(return_value=httpx.Response(200, json=load("geocoding.json")))
    async with httpx.AsyncClient() as http:
        places = await OpenMeteoGeocoder(http).search("Zermatt")
    assert route.calls.last.request.url.params["name"] == "Zermatt"
    assert places[0].latitude == 46.02126


@respx.mock
async def test_metar_bbox_and_empty(load):
    route = respx.get(AVIATION_WEATHER_METAR_URL).mock(return_value=httpx.Response(200, json=load("metar.json")))
    async with httpx.AsyncClient() as http:
        obs = await AviationWeatherMetar(http).nearby(46.02, 7.75, 100)
    bbox = route.calls.last.request.url.params["bbox"].split(",")
    assert len(bbox) == 4 and float(bbox[0]) < 46.02 < float(bbox[2])
    assert obs[0].station_id == "LSGS"
    route.mock(return_value=httpx.Response(204))
    async with httpx.AsyncClient() as http:
        assert await AviationWeatherMetar(http).nearby(0, 0, 50) == []


@respx.mock
async def test_windy_sends_header_and_clamps_radius(load):
    route = respx.get(WINDY_WEBCAMS_URL).mock(return_value=httpx.Response(200, json=load("windy.json")))
    async with httpx.AsyncClient() as http:
        cams = await WindyWebcams(http, "KEY123").nearby(46.02, 7.75, 999, 3)
    req = route.calls.last.request
    assert req.headers["x-windy-api-key"] == "KEY123"
    assert req.url.params["nearby"].endswith(",250")
    assert "images" in req.url.params["include"]
    assert cams[0].provider == "windy"
