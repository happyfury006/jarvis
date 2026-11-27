"""Outil météo (Open-Meteo, sans clé)."""
from jarvis_core import config
from jarvis_core.plugins import tool
from jarvis_core.weather import describe, forecast, geocode

JOURS = ["Aujourd'hui", "Demain", "Après-demain"]


@tool(
    "Donne la météo actuelle et les prévisions sur 3 jours pour une ville "
    "(par défaut la ville de l'utilisateur).",
    {
        "type": "object",
        "properties": {"city": {"type": "string", "description": "Nom de la ville, vide = ville par défaut"}},
    },
)
async def get_weather(city: str = "") -> str:
    if city.strip():
        place = await geocode(city)
        if not place:
            return f"Ville introuvable : {city}"
        name, lat, lon = place
    else:
        name, lat, lon = config.CITY, config.CITY_LAT, config.CITY_LON
    d = await forecast(lat, lon)
    cur = d["current"]
    lines = [
        f"{name} maintenant : {cur['temperature_2m']:.0f}°C (ressenti {cur['apparent_temperature']:.0f}°C), "
        f"{describe(cur['weather_code'])[0].lower()}, vent {cur['wind_speed_10m']:.0f} km/h, "
        f"humidité {cur['relative_humidity_2m']}%."
    ]
    daily = d["daily"]
    for i, label in enumerate(JOURS[: len(daily["time"])]):
        lines.append(
            f"{label} : {describe(daily['weather_code'][i])[0].lower()}, "
            f"{daily['temperature_2m_min'][i]:.0f} à {daily['temperature_2m_max'][i]:.0f}°C, "
            f"pluie {daily['precipitation_probability_max'][i]}%."
        )
    return "\n".join(lines)
