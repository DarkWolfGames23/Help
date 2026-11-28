"""Current weather from Open-Meteo (free, no API key)."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request

WEATHER_CODES = {
    0: "clear skies",
    1: "mostly clear skies",
    2: "partly cloudy skies",
    3: "overcast skies",
    45: "fog",
    48: "freezing fog",
    51: "light drizzle",
    53: "drizzle",
    55: "heavy drizzle",
    56: "freezing drizzle",
    57: "freezing drizzle",
    61: "light rain",
    63: "rain",
    65: "heavy rain",
    66: "freezing rain",
    67: "freezing rain",
    71: "light snow",
    73: "snow",
    75: "heavy snow",
    77: "snow grains",
    80: "light showers",
    81: "showers",
    82: "heavy showers",
    85: "snow showers",
    86: "heavy snow showers",
    95: "thunderstorms",
    96: "thunderstorms with hail",
    99: "thunderstorms with hail",
}


def _get_json(url: str, timeout: float = 6) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "jarvis-voice-assistant"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


# Countries that use Fahrenheit day to day.
FAHRENHEIT_COUNTRIES = {"US", "PR", "GU", "VI", "AS", "MP", "BS", "BZ", "KY", "LR", "PW", "FM", "MH"}


def locate(cfg: dict) -> tuple[float, float, str, str]:
    """Returns (latitude, longitude, place name, country code)."""
    if cfg.get("latitude") is not None and cfg.get("longitude") is not None:
        return float(cfg["latitude"]), float(cfg["longitude"]), cfg.get("city") or "your area", ""
    if cfg.get("city"):
        q = urllib.parse.urlencode({"name": cfg["city"], "count": 1})
        res = _get_json(f"https://geocoding-api.open-meteo.com/v1/search?{q}").get("results") or []
        if res:
            return res[0]["latitude"], res[0]["longitude"], res[0]["name"], res[0].get("country_code", "")
    d = _get_json("https://ipapi.co/json/")
    return float(d["latitude"]), float(d["longitude"]), d.get("city") or "your area", d.get("country_code") or ""


def use_fahrenheit(units: str, country: str) -> bool:
    units = (units or "auto").lower()
    if units == "auto":
        return country.upper() in FAHRENHEIT_COUNTRIES
    return units.startswith("f")


def fetch(cfg: dict) -> dict:
    lat, lon, place, country = locate(cfg)
    fahrenheit = use_fahrenheit(cfg.get("units", "auto"), country)
    q = urllib.parse.urlencode(
        {
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,apparent_temperature,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "timezone": "auto",
            "forecast_days": 1,
            "temperature_unit": "fahrenheit" if fahrenheit else "celsius",
        }
    )
    d = _get_json(f"https://api.open-meteo.com/v1/forecast?{q}")
    cur, day = d["current"], d["daily"]
    return {
        "place": place,
        "temp": round(cur["temperature_2m"]),
        "feels_like": round(cur["apparent_temperature"]),
        "conditions": WEATHER_CODES.get(cur["weather_code"], "mixed conditions"),
        "high": round(day["temperature_2m_max"][0]),
        "low": round(day["temperature_2m_min"][0]),
        "rain_chance": day["precipitation_probability_max"][0],
    }


def describe(w: dict) -> str:
    text = f"It's currently {w['temp']} degrees with {w['conditions']} in {w['place']}"
    if abs(w["feels_like"] - w["temp"]) >= 3:
        text += f", though it feels more like {w['feels_like']}"
    text += f". Expect a high of {w['high']} and a low of {w['low']}"
    rain = w.get("rain_chance")
    if rain is not None and rain >= 30:
        text += f", with a {rain} percent chance of rain. You may want an umbrella"
    return text + "."
