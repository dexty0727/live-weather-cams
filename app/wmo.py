"""WMO weather interpretation codes (used by Open-Meteo) -> text + coarse classes.

Coarse classes are what we compare across sources (weather model, METAR, camera AI):
  precip: none | rain | snow      (drizzle, freezing rain, thunderstorms count as rain)
  sky:    clear | partly_cloudy | overcast | fog
"""
from __future__ import annotations

WMO: dict[int, tuple[str, str, str]] = {
    # code: (description, precip_class, sky_class)
    0: ("Clear sky", "none", "clear"),
    1: ("Mainly clear", "none", "clear"),
    2: ("Partly cloudy", "none", "partly_cloudy"),
    3: ("Overcast", "none", "overcast"),
    45: ("Fog", "none", "fog"),
    48: ("Depositing rime fog", "none", "fog"),
    51: ("Light drizzle", "rain", "overcast"),
    53: ("Moderate drizzle", "rain", "overcast"),
    55: ("Dense drizzle", "rain", "overcast"),
    56: ("Light freezing drizzle", "rain", "overcast"),
    57: ("Dense freezing drizzle", "rain", "overcast"),
    61: ("Slight rain", "rain", "overcast"),
    63: ("Moderate rain", "rain", "overcast"),
    65: ("Heavy rain", "rain", "overcast"),
    66: ("Light freezing rain", "rain", "overcast"),
    67: ("Heavy freezing rain", "rain", "overcast"),
    71: ("Slight snowfall", "snow", "overcast"),
    73: ("Moderate snowfall", "snow", "overcast"),
    75: ("Heavy snowfall", "snow", "overcast"),
    77: ("Snow grains", "snow", "overcast"),
    80: ("Slight rain showers", "rain", "partly_cloudy"),
    81: ("Moderate rain showers", "rain", "partly_cloudy"),
    82: ("Violent rain showers", "rain", "overcast"),
    85: ("Slight snow showers", "snow", "partly_cloudy"),
    86: ("Heavy snow showers", "snow", "overcast"),
    95: ("Thunderstorm", "rain", "overcast"),
    96: ("Thunderstorm with slight hail", "rain", "overcast"),
    99: ("Thunderstorm with heavy hail", "rain", "overcast"),
}

ICON = {"none": "", "rain": "🌧", "snow": "❄"}
SKY_ICON = {"clear": "☀", "partly_cloudy": "⛅", "overcast": "☁", "fog": "🌫"}


def describe(code: int | None) -> str:
    if code is None:
        return "Unknown"
    return WMO.get(code, (f"Code {code}", "none", "overcast"))[0]


def precip_class(code: int | None) -> str | None:
    if code is None or code not in WMO:
        return None
    return WMO[code][1]


def sky_class(code: int | None) -> str | None:
    if code is None or code not in WMO:
        return None
    return WMO[code][2]
