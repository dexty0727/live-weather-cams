from datetime import timezone

from app import wmo
from app.geo import bbox, haversine_km
from app.providers.geocoding import parse_geocoding
from app.providers.metar import _visibility_km, classify_wx, parse_metars
from app.providers.weather import parse_open_meteo
from app.providers.webcams import parse_windy


def test_haversine_known_distance():
    # London -> Paris is about 344 km
    assert 340 < haversine_km(51.5074, -0.1278, 48.8566, 2.3522) < 348
    assert haversine_km(10, 10, 10, 10) == 0


def test_bbox_contains_point():
    lo_lat, lo_lon, hi_lat, hi_lon = bbox(46, 7.7, 50)
    assert lo_lat < 46 < hi_lat and lo_lon < 7.7 < hi_lon
    assert abs((hi_lat - lo_lat) * 111.32 - 100) < 1


def test_wmo_classes():
    assert wmo.precip_class(73) == "snow"
    assert wmo.precip_class(95) == "rain"
    assert wmo.precip_class(0) == "none"
    assert wmo.sky_class(45) == "fog"
    assert wmo.precip_class(None) is None
    assert wmo.describe(999).startswith("Code")


def test_parse_open_meteo(load):
    w = parse_open_meteo(load("open_meteo_forecast.json"))
    assert w.temperature_c == -6.4
    assert w.precip_class == "snow" and w.condition == "Moderate snowfall"
    assert w.visibility_m == 1800 and w.snow_depth_m == 1.12  # picked at 12:00 hour
    assert w.is_day is True
    assert w.observed_at.tzinfo == timezone.utc and w.observed_at.hour == 11  # 12:15 local, UTC+1


def test_parse_geocoding(load):
    places = parse_geocoding(load("geocoding.json"))
    assert places[0].name == "Zermatt" and places[0].country == "Switzerland"
    assert parse_geocoding({}) == []


def test_classify_wx():
    assert classify_wx("-SN") == ("snow", False)
    assert classify_wx("+TSRA") == ("rain", False)
    assert classify_wx("RASN BR") == ("snow", False)
    assert classify_wx("FZFG") == ("none", True)
    assert classify_wx("VCSH") == ("none", False)   # vicinity showers do not count
    assert classify_wx(None) == ("none", False)
    assert classify_wx("HZ") == ("none", False)


def test_visibility_parsing():
    assert _visibility_km("10+") == round(10 * 1.609344, 2)
    assert _visibility_km("1/2") == round(0.5 * 1.609344, 2)
    assert _visibility_km("1 1/2") == round(1.5 * 1.609344, 2)
    assert _visibility_km(3) == round(3 * 1.609344, 2)
    assert _visibility_km("garbage") is None


def test_parse_metars_dedup_radius_and_fog(load):
    obs = parse_metars(load("metar.json"), 46.02, 7.75, 100, 5)
    ids = [o.station_id for o in obs]
    assert ids == ["LSGS", "LIMA"]           # FAR is outside radius; sorted by distance
    sion = obs[0]
    assert sion.wx_string == "-SN" and sion.precip_class == "snow"  # latest report kept
    assert obs[1].fog is True                # FG and visibility < 1 km


def test_parse_windy(load):
    cams = parse_windy(load("windy.json"), 46.02, 7.75, 10)
    assert [c.id for c in cams] == ["windy:1700000001", "windy:1700000003"]  # inactive dropped, image first
    c = cams[0]
    assert c.image_url.endswith("token=abc")
    assert c.player_url.endswith("/day")
    assert c.detail_url == "https://www.windy.com/webcams/1700000001"
    assert c.distance_km is not None and c.distance_km < 2
    assert c.attribution
    assert cams[1].image_url is None


def test_parse_forecast_starts_at_current_hour(load):
    from app.providers.weather import parse_forecast
    f = parse_forecast(load("open_meteo_forecast.json"))
    assert [h.time for h in f.hourly] == ["2026-12-31T12:00", "2026-12-31T13:00"]
    assert f.hourly[0].precip_probability_pct == 85
    assert f.daily[1].temp_min_c == -11.0 and f.daily[0].snowfall_cm == 5.6
    assert f.timezone == "Europe/Zurich"


def test_air_quality(load):
    from app.providers.air import aqi_category, parse_air
    a = parse_air(load("air.json"))
    assert a.us_aqi == 27 and a.category == "Good" and a.uv_index == 0.75
    assert aqi_category(51) == "Moderate" and aqi_category(350) == "Hazardous" and aqi_category(None) is None
