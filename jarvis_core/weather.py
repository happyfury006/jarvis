"""Météo via Open-Meteo (gratuit, sans clé)."""
from __future__ import annotations

import time

import httpx

WMO = {
    0: ("Ciel dégagé", "☀️"), 1: ("Plutôt dégagé", "🌤️"), 2: ("Partiellement nuageux", "⛅"),
    3: ("Couvert", "☁️"), 45: ("Brouillard", "🌫️"), 48: ("Brouillard givrant", "🌫️"),
    51: ("Bruine légère", "🌦️"), 53: ("Bruine", "🌦️"), 55: ("Bruine dense", "🌧️"),
    56: ("Bruine verglaçante", "🌧️"), 57: ("Bruine verglaçante", "🌧️"),
    61: ("Pluie faible", "🌦️"), 63: ("Pluie", "🌧️"), 65: ("Forte pluie", "🌧️"),
    66: ("Pluie verglaçante", "🌧️"), 67: ("Pluie verglaçante", "🌧️"),
    71: ("Neige faible", "🌨️"), 73: ("Neige", "🌨️"), 75: ("Forte neige", "❄️"), 77: ("Grains de neige", "🌨️"),
    80: ("Averses", "🌦️"), 81: ("Averses", "🌧️"), 82: ("Fortes averses", "⛈️"),
    85: ("Averses de neige", "🌨️"), 86: ("Fortes averses de neige", "❄️"),
    95: ("Orage", "⛈️"), 96: ("Orage avec grêle", "⛈️"), 99: ("Orage avec grêle", "⛈️"),
}

_cache: dict[tuple, tuple[float, dict]] = {}


def describe(code: int | None) -> tuple[str, str]:
    return WMO.get(code if code is not None else -1, ("Inconnu", "🛰️"))


async def geocode(city: str) -> tuple[str, float, float] | None:
    async with httpx.AsyncClient(timeout=8) as c:
        r = await c.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "count": 1, "language": "fr"},
        )
        r.raise_for_status()
        res = (r.json().get("results") or [None])[0]
    if not res:
        return None
    return f"{res['name']} ({res.get('country', '')})", res["latitude"], res["longitude"]


async def forecast(lat: float, lon: float, max_age: float = 600) -> dict:
    key = (round(lat, 3), round(lon, 3))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < max_age:
        return hit[1]
    async with httpx.AsyncClient(timeout=8) as c:
        r = await c.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 3,
                "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            },
        )
        r.raise_for_status()
        data = r.json()
    _cache[key] = (time.time(), data)
    return data
