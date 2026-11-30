"""Alexa/Siri-style direct skills: JSON-only live weather and direct music routing."""

from __future__ import annotations

import os
import urllib.parse
from pathlib import Path

import httpx

_CLIENT = httpx.Client(
    timeout=6.0,
    headers={"User-Agent": "HeyNova/1.0"},
)

_WMO_CODES = {
    0: "clear sky",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "foggy",
    48: "icy fog",
    51: "light drizzle",
    53: "drizzle",
    55: "heavy drizzle",
    61: "light rain",
    63: "rain",
    65: "heavy rain",
    71: "light snow",
    73: "snow",
    75: "heavy snow",
    80: "rain showers",
    81: "moderate showers",
    82: "heavy showers",
    95: "thunderstorm",
}


def is_spotify_installed() -> bool:
    """Check if Spotify Desktop or Microsoft Store app is actually installed."""
    appdata = Path(os.environ.get("APPDATA", ""))
    localapp = Path(os.environ.get("LOCALAPPDATA", ""))
    if (appdata / "Spotify" / "Spotify.exe").exists():
        return True
    if (localapp / "Microsoft" / "WindowsApps" / "Spotify.exe").exists():
        return True
    packages = localapp / "Packages"
    if packages.exists():
        for p in packages.glob("SpotifyAB.SpotifyMusic*"):
            if p.is_dir():
                return True
    return False


def open_spotify_search(query: str) -> tuple[bool, str]:
    clean = query.strip()
    if not clean:
        return False, "Tell me which song to play."
    if not is_spotify_installed():
        return False, "Spotify desktop app is not installed."
    try:
        os.startfile(f"spotify:search:{urllib.parse.quote(clean)}")  # noqa: S606
        return True, f"Opening {clean} in Spotify."
    except Exception:
        return False, "Spotify desktop app does not appear to be installed."


def fetch_weather(location: str = "") -> tuple[bool, str]:
    """Fetch clean JSON weather from Open-Meteo (never returns HTML)."""
    city_label = location.strip()
    lat: float | None = None
    lon: float | None = None

    try:
        if city_label:
            geo = _CLIENT.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": city_label, "count": 1, "language": "en", "format": "json"},
            )
            if geo.status_code == 200:
                results = geo.json().get("results") or []
                if results:
                    lat = float(results[0]["latitude"])
                    lon = float(results[0]["longitude"])
                    city_label = str(results[0].get("name", city_label))
        else:
            ip_geo = _CLIENT.get("http://ip-api.com/json/?fields=city,lat,lon")
            if ip_geo.status_code == 200:
                data = ip_geo.json()
                lat = float(data["lat"])
                lon = float(data["lon"])
                city_label = str(data.get("city", "your area"))

        if lat is None or lon is None:
            return False, "Could not determine that location."

        wx = _CLIENT.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
            },
        )
        if wx.status_code != 200:
            return False, "Weather service is temporarily unavailable."
        cur = wx.json().get("current") or {}
        temp = cur.get("temperature_2m")
        feels = cur.get("apparent_temperature")
        hum = cur.get("relative_humidity_2m")
        wind = cur.get("wind_speed_10m")
        code = int(cur.get("weather_code", 0))
        desc = _WMO_CODES.get(code, "clear")
        return True, (
            f"In {city_label}, it's currently {temp} degrees Celsius with {desc}, "
            f"feels like {feels}, humidity {hum} percent, and wind {wind} kilometers per hour."
        )
    except Exception:
        return False, "Could not fetch the weather right now."
