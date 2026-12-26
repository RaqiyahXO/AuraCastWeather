"""External API integrations and weather intelligence for AuraCast.

Includes:
- Open-Meteo current weather, hourly, and 7-day forecast
- Open-Meteo Geocoding search
- Activity scores (running, cycling, hiking, outdoor dining, photography, stargazing)
- Outfit advice & severe weather alerts
- Sun & Moon calculations (astronomical lunar phase)
- GDACS live natural disaster feed (RSS/XML) with photo assignment
- GDELT live regional weather news feed with graceful fallbacks
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote_plus

import requests
from django.core.cache import cache

from .exceptions import (
    CityNotFoundError,
    DisasterFeedError,
    NetworkUnavailableError,
    NewsFeedError,
    WeatherAPIError,
)

logger = logging.getLogger(__name__)

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
GDACS_RSS_URL = "https://www.gdacs.org/xml/rss.xml"
GDELT_DOC_URL = "https://api.gdeltproject.org/api/v2/doc/doc"

REQUEST_TIMEOUT = 8

MAJOR_CITIES = [
    {"name": "London", "country": "United Kingdom", "code": "GB", "lat": 51.5074, "lon": -0.1278},
    {"name": "New York", "country": "United States", "code": "US", "lat": 40.7128, "lon": -74.0060},
    {"name": "Tokyo", "country": "Japan", "code": "JP", "lat": 35.6762, "lon": 139.6503},
    {"name": "Dubai", "country": "United Arab Emirates", "code": "AE", "lat": 25.2048, "lon": 55.2708},
    {"name": "Nairobi", "country": "Kenya", "code": "KE", "lat": -1.2921, "lon": 36.8219},
    {"name": "Mogadishu", "country": "Somalia", "code": "SO", "lat": 2.0469, "lon": 45.3182},
    {"name": "Paris", "country": "France", "code": "FR", "lat": 48.8566, "lon": 2.3522},
    {"name": "Mumbai", "country": "India", "code": "IN", "lat": 19.0760, "lon": 72.8777},
]

WMO_CODES: dict[int, tuple[str, str]] = {
    0: ("Clear sky", "sun"),
    1: ("Mainly clear", "sun"),
    2: ("Partly cloudy", "cloud-sun"),
    3: ("Overcast", "cloud"),
    45: ("Fog", "cloud-fog"),
    48: ("Depositing rime fog", "cloud-fog"),
    51: ("Light drizzle", "cloud-drizzle"),
    53: ("Moderate drizzle", "cloud-drizzle"),
    55: ("Dense drizzle", "cloud-drizzle"),
    56: ("Light freezing drizzle", "cloud-drizzle"),
    57: ("Dense freezing drizzle", "cloud-drizzle"),
    61: ("Slight rain", "cloud-rain"),
    63: ("Moderate rain", "cloud-rain"),
    65: ("Heavy rain", "cloud-rain"),
    66: ("Light freezing rain", "cloud-rain"),
    67: ("Heavy freezing rain", "cloud-rain"),
    71: ("Slight snow", "cloud-snow"),
    73: ("Moderate snow", "cloud-snow"),
    75: ("Heavy snow", "cloud-snow"),
    77: ("Snow grains", "cloud-snow"),
    80: ("Slight rain showers", "cloud-rain"),
    81: ("Moderate rain showers", "cloud-rain"),
    82: ("Violent rain showers", "cloud-lightning"),
    85: ("Slight snow showers", "cloud-snow"),
    86: ("Heavy snow showers", "cloud-snow"),
    95: ("Thunderstorm", "cloud-lightning"),
    96: ("Thunderstorm with slight hail", "cloud-lightning"),
    99: ("Thunderstorm with heavy hail", "cloud-lightning"),
}

DISASTER_IMAGE_MAP = {
    "flood": "/static/images/disasters/flood.jpg",
    "storm": "/static/images/disasters/storm.jpg",
    "cyclone": "/static/images/disasters/storm.jpg",
    "hurricane": "/static/images/disasters/storm.jpg",
    "typhoon": "/static/images/disasters/storm.jpg",
    "wildfire": "/static/images/disasters/wildfire.jpg",
    "fire": "/static/images/disasters/wildfire.jpg",
    "earthquake": "/static/images/disasters/earthquake.jpg",
    "quake": "/static/images/disasters/earthquake.jpg",
    "drought": "/static/images/disasters/drought.jpg",
    "volcano": "/static/images/disasters/wildfire.jpg",
}


def describe_wmo(code: int | None) -> tuple[str, str]:
    """Return (label, icon_name) for an Open-Meteo WMO weather code."""
    if code is None:
        return ("Clear", "sun")
    return WMO_CODES.get(int(code), ("Variable conditions", "cloud-sun"))


def _safe_get_json(url: str, params: dict[str, Any], timeout: int = REQUEST_TIMEOUT) -> dict[str, Any]:
    """Execute HTTP GET and translate network/API errors into AuraCast exceptions."""
    try:
        response = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": "AuraCast/2.0"})
        response.raise_for_status()
        return response.json()
    except (requests.ConnectionError, requests.Timeout) as exc:
        logger.warning("Network error calling %s: %s", url, exc)
        raise NetworkUnavailableError() from exc
    except requests.HTTPError as exc:
        logger.warning("HTTP error calling %s: %s", url, exc)
        raise WeatherAPIError(f"Weather service returned an error (HTTP {exc.response.status_code if exc.response else 'unknown'}).") from exc
    except ValueError as exc:
        logger.warning("Invalid JSON from %s: %s", url, exc)
        raise WeatherAPIError("Received unreadable data from the weather provider.") from exc


def geocode_city(query: str) -> dict[str, Any]:
    """Resolve a city name query into coordinates using Open-Meteo Geocoding."""
    cleaned = (query or "").strip()
    if not cleaned:
        raise CityNotFoundError("")

    cache_key = f"geocode:{cleaned.lower()}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    data = _safe_get_json(
        OPEN_METEO_GEOCODE_URL,
        {"name": cleaned, "count": 5, "language": "en", "format": "json"},
    )
    results = data.get("results") or []
    if not results:
        raise CityNotFoundError(cleaned)

    top = results[0]
    payload = {
        "name": top.get("name", cleaned),
        "country": top.get("country", ""),
        "country_code": top.get("country_code", ""),
        "admin1": top.get("admin1", ""),
        "lat": float(top["latitude"]),
        "lon": float(top["longitude"]),
        "timezone": top.get("timezone", "auto"),
    }
    cache.set(cache_key, payload, 60 * 60 * 6)
    return payload


def fetch_weather_forecast(lat: float, lon: float, city_name: str = "", country_name: str = "") -> dict[str, Any]:
    """Fetch live weather, hourly data, daily forecast, alerts, scores, outfit, and sun/moon."""
    cache_key = f"weather:{lat:.3f}:{lon:.3f}"
    cached = cache.get(cache_key)
    if cached:
        result = dict(cached)
        if city_name:
            result["city_name"] = city_name
        if country_name:
            result["country_name"] = country_name
        return result

    params = {
        "latitude": lat,
        "longitude": lon,
        "current": (
            "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,"
            "precipitation,weather_code,cloud_cover,pressure_msl,wind_speed_10m,wind_direction_10m"
        ),
        "hourly": "temperature_2m,precipitation_probability,relative_humidity_2m,wind_speed_10m,weather_code,uv_index",
        "daily": (
            "weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset,"
            "uv_index_max,precipitation_probability_max,wind_speed_10m_max"
        ),
        "timezone": "auto",
        "forecast_days": 7,
    }
    data = _safe_get_json(OPEN_METEO_URL, params)
    current = data.get("current") or {}
    hourly = data.get("hourly") or {}
    daily = data.get("daily") or {}

    if "temperature_2m" not in current:
        raise WeatherAPIError("Incomplete weather forecast returned for this location.")

    wmo_label, wmo_icon = describe_wmo(current.get("weather_code"))
    temp = float(current.get("temperature_2m", 0))
    feels_like = float(current.get("apparent_temperature", temp))
    humidity = int(current.get("relative_humidity_2m", 50))
    wind = float(current.get("wind_speed_10m", 0))
    precip = float(current.get("precipitation", 0))
    cloud_cover = int(current.get("cloud_cover", 0))
    pressure = float(current.get("pressure_msl", 1013))
    wmo_code = int(current.get("weather_code", 0))

    # Build hourly slice (next 24 hours)
    h_times = (hourly.get("time") or [])[:24]
    h_temps = (hourly.get("temperature_2m") or [])[:24]
    h_precip = (hourly.get("precipitation_probability") or [])[:24]
    h_humidity = (hourly.get("relative_humidity_2m") or [])[:24]
    h_wind = (hourly.get("wind_speed_10m") or [])[:24]
    h_uv = (hourly.get("uv_index") or [])[:24]

    hourly_labels = [t[11:16] if len(t) >= 16 else t for t in h_times]
    current_uv = float(h_uv[0]) if h_uv and h_uv[0] is not None else 0.0
    max_uv = float((daily.get("uv_index_max") or [current_uv])[0] or 0)

    # Build 7-day forecast
    daily_items = []
    d_dates = daily.get("time") or []
    d_codes = daily.get("weather_code") or []
    d_max = daily.get("temperature_2m_max") or []
    d_min = daily.get("temperature_2m_min") or []
    d_pop = daily.get("precipitation_probability_max") or []
    d_wind = daily.get("wind_speed_10m_max") or []
    d_sunrise = daily.get("sunrise") or []
    d_sunset = daily.get("sunset") or []

    for i, day_str in enumerate(d_dates):
        try:
            day_obj = dt.date.fromisoformat(day_str)
            day_label = "Today" if i == 0 else day_obj.strftime("%a")
            date_short = day_obj.strftime("%b %d")
        except ValueError:
            day_label, date_short = day_str, day_str
        label, icon = describe_wmo(d_codes[i] if i < len(d_codes) else 0)
        daily_items.append(
            {
                "date": day_str,
                "day_label": day_label,
                "date_short": date_short,
                "condition": label,
                "icon": icon,
                "temp_max": round(float(d_max[i])) if i < len(d_max) and d_max[i] is not None else None,
                "temp_min": round(float(d_min[i])) if i < len(d_min) and d_min[i] is not None else None,
                "precip_prob": int(d_pop[i]) if i < len(d_pop) and d_pop[i] is not None else 0,
                "wind_max": round(float(d_wind[i])) if i < len(d_wind) and d_wind[i] is not None else 0,
            }
        )

    sunrise_raw = d_sunrise[0] if d_sunrise else ""
    sunset_raw = d_sunset[0] if d_sunset else ""
    sun_moon = compute_sun_and_moon(sunrise_raw, sunset_raw)

    activity_scores = compute_activity_scores(
        temp=temp,
        wind=wind,
        precip=precip,
        cloud_cover=cloud_cover,
        humidity=humidity,
        uv_max=max_uv,
        wmo_code=wmo_code,
    )
    outfit = compute_outfit_advice(temp=temp, wind=wind, precip=precip, uv_max=max_uv, wmo_code=wmo_code)
    alerts = compute_weather_alerts(temp=temp, wind=wind, precip=precip, uv_max=max_uv, wmo_code=wmo_code)

    result = {
        "city_name": city_name,
        "country_name": country_name,
        "latitude": lat,
        "longitude": lon,
        "timezone": data.get("timezone", "UTC"),
        "temp": round(temp, 1),
        "temp_int": round(temp),
        "feels_like": round(feels_like, 1),
        "humidity": humidity,
        "wind_speed": round(wind, 1),
        "precipitation": round(precip, 1),
        "cloud_cover": cloud_cover,
        "pressure": round(pressure),
        "uv_index": round(current_uv, 1),
        "uv_max": round(max_uv, 1),
        "condition": wmo_label,
        "icon": wmo_icon,
        "wmo_code": wmo_code,
        "is_day": bool(current.get("is_day", 1)),
        "hourly_chart": {
            "labels": hourly_labels,
            "temps": [round(float(x), 1) if x is not None else None for x in h_temps],
            "precip": [int(x) if x is not None else 0 for x in h_precip],
            "humidity": [int(x) if x is not None else 0 for x in h_humidity],
            "wind": [round(float(x), 1) if x is not None else 0 for x in h_wind],
        },
        "daily": daily_items,
        "sun_moon": sun_moon,
        "activity_scores": activity_scores,
        "outfit": outfit,
        "alerts": alerts,
    }
    cache.set(cache_key, result, 60 * 10)  # 10 min cache
    return result


def fetch_major_cities_snapshot() -> tuple[list[dict[str, Any]], str | None]:
    """Fetch live temperatures for the homepage major cities grid in a single batched call."""
    cache_key = "major_cities_snapshot"
    cached = cache.get(cache_key)
    if cached:
        return cached, None

    lats = ",".join(str(c["lat"]) for c in MAJOR_CITIES)
    lons = ",".join(str(c["lon"]) for c in MAJOR_CITIES)
    try:
        response = requests.get(
            OPEN_METEO_URL,
            params={
                "latitude": lats,
                "longitude": lons,
                "current": "temperature_2m,weather_code,wind_speed_10m,relative_humidity_2m",
            },
            timeout=REQUEST_TIMEOUT,
            headers={"User-Agent": "AuraCast/2.0"},
        )
        response.raise_for_status()
        payload = response.json()
        entries = payload if isinstance(payload, list) else [payload]

        cities = []
        for idx, city in enumerate(MAJOR_CITIES):
            current = entries[idx].get("current", {}) if idx < len(entries) else {}
            temp = current.get("temperature_2m")
            label, icon = describe_wmo(current.get("weather_code"))
            cities.append(
                {
                    **city,
                    "temp": round(float(temp)) if temp is not None else None,
                    "condition": label,
                    "icon": icon,
                    "wind": round(float(current.get("wind_speed_10m", 0)), 1) if current else None,
                    "humidity": int(current.get("relative_humidity_2m", 0)) if current else None,
                }
            )
        cache.set(cache_key, cities, 60 * 10)
        return cities, None
    except (requests.RequestException, ValueError, KeyError) as exc:
        logger.warning("Failed to fetch major cities snapshot: %s", exc)
        fallback = [{**c, "temp": None, "condition": "Unavailable", "icon": "cloud", "wind": None, "humidity": None} for c in MAJOR_CITIES]
        return fallback, "Live global temperatures are temporarily unavailable."


def compute_activity_scores(
    temp: float,
    wind: float,
    precip: float,
    cloud_cover: int,
    humidity: int,
    uv_max: float,
    wmo_code: int,
) -> list[dict[str, Any]]:
    """Compute 0-100 suitability scores for daily outdoor activities."""
    stormy = wmo_code >= 80
    raining = precip > 0.2 or wmo_code in (51, 53, 55, 61, 63, 65, 80, 81, 82)

    def clamp(val: float) -> int:
        return max(5, min(100, int(round(val))))

    def label_for(score: int) -> tuple[str, str]:
        if score >= 80:
            return ("Excellent", "good")
        if score >= 60:
            return ("Good", "moderate")
        if score >= 40:
            return ("Fair", "caution")
        return ("Poor", "poor")

    running = 96 - abs(temp - 15) * 2.4 - (wind * 0.8) - (35 if raining else 0) - (25 if stormy else 0) - max(0, humidity - 70) * 0.6
    cycling = 95 - abs(temp - 19) * 2.2 - (wind * 1.4) - (42 if raining else 0) - (35 if stormy else 0)
    hiking = 94 - abs(temp - 17) * 2.0 - (wind * 0.7) - (38 if raining else 0) - (40 if stormy else 0) - (12 if uv_max > 8 else 0)
    outdoor = 96 - abs(temp - 22) * 2.5 - (wind * 1.2) - (45 if raining else 0) - (35 if stormy else 0)
    photo = 82 + (14 if 20 <= cloud_cover <= 70 else 0) - (22 if raining else 0) - (30 if stormy else 0) - (8 if wind > 35 else 0)
    stargazing = 95 - (cloud_cover * 0.85) - (30 if raining else 0) - (15 if humidity > 85 else 0)

    raw = [
        ("Running", running, "activity"),
        ("Cycling", cycling, "bike"),
        ("Hiking", hiking, "mountain"),
        ("Outdoor Dining", outdoor, "coffee"),
        ("Photography", photo, "camera"),
        ("Stargazing", stargazing, "moon"),
    ]
    out = []
    for name, score_val, icon in raw:
        sc = clamp(score_val)
        status, css_class = label_for(sc)
        out.append({"name": name, "score": sc, "status": status, "level": css_class, "icon": icon})
    return out


def compute_outfit_advice(temp: float, wind: float, precip: float, uv_max: float, wmo_code: int) -> list[dict[str, str]]:
    """Generate practical, concise outfit guidance based on current metrics."""
    items = []
    if temp <= 5:
        items.append({"title": "Outer Layer", "advice": "Insulated winter coat, scarf, and thermal base layer."})
    elif temp <= 13:
        items.append({"title": "Outer Layer", "advice": "Light jacket, sweater, or layered fleece."})
    elif temp <= 21:
        items.append({"title": "Outer Layer", "advice": "Breathable long-sleeve shirt or light cardigan."})
    elif temp <= 28:
        items.append({"title": "Outer Layer", "advice": "Light cotton or linen short-sleeve wear."})
    else:
        items.append({"title": "Outer Layer", "advice": "Loose, light-colored breathable clothing."})

    if precip > 0.2 or wmo_code in (51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99):
        items.append({"title": "Rain Gear", "advice": "Carry a compact umbrella and waterproof jacket."})
    elif wind >= 28:
        items.append({"title": "Wind Protection", "advice": "Wear a wind-resistant shell; secure loose items."})

    if temp <= 8:
        items.append({"title": "Footwear", "advice": "Closed insulated boots or weatherproof shoes."})
    elif precip > 0.2:
        items.append({"title": "Footwear", "advice": "Water-resistant shoes with strong grip."})
    else:
        items.append({"title": "Footwear", "advice": "Comfortable breathable sneakers or walking shoes."})

    if uv_max >= 6:
        items.append({"title": "Sun Protection", "advice": "Broad-spectrum SPF 30+, sunglasses, and a cap."})
    elif uv_max >= 3:
        items.append({"title": "Sun Protection", "advice": "Sunglasses recommended around midday."})
    return items


def compute_weather_alerts(temp: float, wind: float, precip: float, uv_max: float, wmo_code: int) -> list[dict[str, str]]:
    """Compute contextual weather advisories from live metrics."""
    alerts = []
    if wmo_code in (95, 96, 99):
        alerts.append({
            "severity": "high",
            "title": "Thunderstorm Warning",
            "message": "Convective storm activity detected. Seek indoor shelter and avoid open terrain or tall trees.",
        })
    if wmo_code in (65, 82) or precip >= 8:
        alerts.append({
            "severity": "high",
            "title": "Heavy Rainfall Advisory",
            "message": "Significant rainfall may cause localized surface flooding and reduced road visibility.",
        })
    if wind >= 45:
        alerts.append({
            "severity": "high",
            "title": "Strong Wind Advisory",
            "message": f"Sustained winds near {round(wind)} km/h. Secure outdoor fixtures and exercise caution while driving.",
        })
    elif wind >= 30:
        alerts.append({
            "severity": "moderate",
            "title": "Breezy Conditions",
            "message": f"Moderate winds around {round(wind)} km/h may impact cycling and coastal activities.",
        })
    if temp >= 36:
        alerts.append({
            "severity": "high",
            "title": "Extreme Heat Advisory",
            "message": "High heat stress risk. Stay hydrated and limit strenuous outdoor activity during peak afternoon hours.",
        })
    elif temp <= 0:
        alerts.append({
            "severity": "moderate",
            "title": "Freezing Temperature Alert",
            "message": "Sub-zero temperatures can create icy walkways and slick roads.",
        })
    if uv_max >= 8:
        alerts.append({
            "severity": "moderate",
            "title": "Very High UV Index",
            "message": f"Peak UV index reaches {round(uv_max, 1)}. Use SPF 30+ sunscreen and seek shade between 11:00 and 15:00.",
        })
    return alerts


def compute_sun_and_moon(sunrise_iso: str, sunset_iso: str) -> dict[str, Any]:
    """Calculate sunrise, sunset, daylight duration, and astronomical lunar phase."""
    sunrise_str = sunrise_iso[11:16] if len(sunrise_iso) >= 16 else "06:00"
    sunset_str = sunset_iso[11:16] if len(sunset_iso) >= 16 else "18:00"
    daylight_str = "12h 00m"
    if len(sunrise_iso) >= 16 and len(sunset_iso) >= 16:
        try:
            sr = dt.datetime.fromisoformat(sunrise_iso)
            ss = dt.datetime.fromisoformat(sunset_iso)
            delta = ss - sr
            mins = max(0, int(delta.total_seconds() // 60))
            daylight_str = f"{mins // 60}h {mins % 60:02d}m"
        except ValueError:
            pass

    # Synodic lunar cycle (~29.530588 days from known new moon 2000-01-06 18:14 UTC)
    ref = dt.datetime(2000, 1, 6, 18, 14, tzinfo=dt.timezone.utc)
    now = dt.datetime.now(dt.timezone.utc)
    days_since = (now - ref).total_seconds() / 86400.0
    cycle = 29.53058867
    phase_fraction = (days_since % cycle) / cycle
    illumination = round((1 - math.cos(2 * math.pi * phase_fraction)) / 2 * 100)

    if phase_fraction < 0.0625 or phase_fraction >= 0.9375:
        phase_name = "New Moon"
    elif phase_fraction < 0.1875:
        phase_name = "Waxing Crescent"
    elif phase_fraction < 0.3125:
        phase_name = "First Quarter"
    elif phase_fraction < 0.4375:
        phase_name = "Waxing Gibbous"
    elif phase_fraction < 0.5625:
        phase_name = "Full Moon"
    elif phase_fraction < 0.6875:
        phase_name = "Waning Gibbous"
    elif phase_fraction < 0.8125:
        phase_name = "Last Quarter"
    else:
        phase_name = "Waning Crescent"

    return {
        "sunrise": sunrise_str,
        "sunset": sunset_str,
        "daylight": daylight_str,
        "moon_phase": phase_name,
        "moon_illumination": illumination,
    }


def _pick_disaster_image(event_type: str, title: str) -> str:
    combined = f"{event_type} {title}".lower()
    for keyword, path in DISASTER_IMAGE_MAP.items():
        if keyword in combined:
            return path
    return "/static/images/disasters/storm.jpg"


def _clean_text(text: str) -> str:
    stripped = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", stripped).strip()


def fetch_disaster_news(country_filter: str = "", limit: int = 18) -> tuple[list[dict[str, Any]], str | None]:
    """Fetch live natural disaster alerts from GDACS RSS XML feed.

    Returns (items, warning_message). Never crashes on network errors; raises
    internally and converts to a friendly status message when unreachable.
    """
    cache_key = "gdacs_disaster_feed"
    items = cache.get(cache_key)
    warning = None

    if items is None:
        try:
            resp = requests.get(
                GDACS_RSS_URL,
                timeout=REQUEST_TIMEOUT,
                headers={"User-Agent": "AuraCast/2.0 (Weather & Disaster Monitor)"},
            )
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
            ns = {
                "gdacs": "http://www.gdacs.org",
                "media": "http://search.yahoo.com/mrss/",
            }
            parsed: list[dict[str, Any]] = []
            for entry in root.findall("./channel/item"):
                title = _clean_text(entry.findtext("title", ""))
                link = (entry.findtext("link", "") or "").strip()
                pub_date = (entry.findtext("pubDate", "") or "").strip()
                description = _clean_text(entry.findtext("description", ""))
                country = _clean_text(entry.findtext("gdacs:country", "", ns))
                event_type_code = _clean_text(entry.findtext("gdacs:eventtype", "", ns)).upper()
                alert_level = _clean_text(entry.findtext("gdacs:alertlevel", "", ns)).capitalize()

                type_labels = {
                    "EQ": "Earthquake",
                    "FL": "Flood",
                    "TC": "Tropical Cyclone",
                    "DR": "Drought",
                    "WF": "Wildfire",
                    "VO": "Volcano",
                }
                event_label = type_labels.get(event_type_code, "Severe Event")

                image_url = ""
                enclosure = entry.find("enclosure")
                if enclosure is not None and enclosure.attrib.get("url"):
                    enc_type = enclosure.attrib.get("type", "")
                    if "image" in enc_type or enclosure.attrib["url"].lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                        image_url = enclosure.attrib["url"]
                if not image_url:
                    media_content = entry.find("media:content", ns)
                    if media_content is not None and media_content.attrib.get("url"):
                        image_url = media_content.attrib["url"]

                fallback_img = _pick_disaster_image(event_label, title)

                parsed.append(
                    {
                        "title": title,
                        "description": description or f"Active {event_label.lower()} monitoring bulletin issued by GDACS.",
                        "date": pub_date[:16] if len(pub_date) >= 16 else pub_date,
                        "country": country or "Global",
                        "event_type": event_label,
                        "alert_level": alert_level or "Green",
                        "source": "GDACS",
                        "link": link or "https://www.gdacs.org/",
                        "image": image_url or fallback_img,
                        "fallback_image": fallback_img,
                    }
                )
            if not parsed:
                raise DisasterFeedError("No active GDACS events returned right now.")
            items = parsed
            cache.set(cache_key, items, 60 * 15)
        except (requests.RequestException, ET.ParseError, DisasterFeedError) as exc:
            logger.warning("GDACS feed unavailable: %s", exc)
            warning = "Live GDACS disaster alerts are temporarily unreachable. Showing current baseline monitoring categories."
            items = _fallback_disaster_items()

    if country_filter:
        cf = country_filter.strip().lower()
        filtered = [i for i in items if cf in i["country"].lower() or cf in i["title"].lower()]
        return filtered[:limit], warning

    return items[:limit], warning


def _fallback_disaster_items() -> list[dict[str, Any]]:
    """Graceful offline advisory cards using AuraCast's bundled documentary photography."""
    today_label = dt.date.today().strftime("%a, %d %b %Y")
    return [
        {
            "title": "River Basin Flood Watch — Monitoring Active",
            "description": "Live GDACS feed could not be reached. Local hydrological agencies advise monitoring river gauges during prolonged rainfall.",
            "date": today_label,
            "country": "Global Advisory",
            "event_type": "Flood",
            "alert_level": "Orange",
            "source": "GDACS Offline Cache",
            "link": "https://www.gdacs.org/",
            "image": "/static/images/disasters/flood.jpg",
            "fallback_image": "/static/images/disasters/flood.jpg",
        },
        {
            "title": "Coastal Storm & Cyclone Tracking Desk",
            "description": "Satellite wind-field feeds remain temporarily offline. Reconnect to retrieve real-time tropical cyclone cone updates.",
            "date": today_label,
            "country": "Global Oceans",
            "event_type": "Storm",
            "alert_level": "Green",
            "source": "GDACS Offline Cache",
            "link": "https://www.gdacs.org/",
            "image": "/static/images/disasters/storm.jpg",
            "fallback_image": "/static/images/disasters/storm.jpg",
        },
        {
            "title": "Wildfire Smoke & Dry-Wind Dispersion Watch",
            "description": "Monitor air quality and visibility indices when high winds coincide with low afternoon humidity.",
            "date": today_label,
            "country": "Global Advisory",
            "event_type": "Wildfire",
            "alert_level": "Orange",
            "source": "GDACS Offline Cache",
            "link": "https://www.gdacs.org/",
            "image": "/static/images/disasters/wildfire.jpg",
            "fallback_image": "/static/images/disasters/wildfire.jpg",
        },
        {
            "title": "Seismic Monitoring Network Status",
            "description": "Earthquake bulletins require an active internet connection to load live epicenters and magnitude estimates.",
            "date": today_label,
            "country": "Global Advisory",
            "event_type": "Earthquake",
            "alert_level": "Green",
            "source": "GDACS Offline Cache",
            "link": "https://www.gdacs.org/",
            "image": "/static/images/disasters/earthquake.jpg",
            "fallback_image": "/static/images/disasters/earthquake.jpg",
        },
        {
            "title": "Regional Drought & Water-Storage Outlook",
            "description": "Seasonal rainfall anomalies and soil-moisture observations update automatically once live feeds reconnect.",
            "date": today_label,
            "country": "Global Advisory",
            "event_type": "Drought",
            "alert_level": "Green",
            "source": "GDACS Offline Cache",
            "link": "https://www.gdacs.org/",
            "image": "/static/images/disasters/drought.jpg",
            "fallback_image": "/static/images/disasters/drought.jpg",
        },
    ]


def fetch_country_weather_news(country_name: str, limit: int = 8) -> tuple[list[dict[str, Any]], str | None]:
    """Fetch live weather news with photos for a country via GDELT DOC 2.0 API."""
    if not country_name:
        return [], "No country selected."

    cache_key = f"gdelt_news:{country_name.lower()}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached, None

    query = f'"{country_name}" (weather OR storm OR flood OR heatwave OR rain OR cyclone)'
    try:
        resp = requests.get(
            GDELT_DOC_URL,
            params={
                "query": query,
                "mode": "ArtList",
                "maxrecords": limit,
                "format": "json",
                "sort": "DateDesc",
            },
            timeout=REQUEST_TIMEOUT,
            headers={"User-Agent": "AuraCast/2.0"},
        )
        resp.raise_for_status()
        data = resp.json()
        articles = data.get("articles") or []
        results = []
        for art in articles:
            title = _clean_text(art.get("title", ""))
            if not title:
                continue
            seendate = art.get("seendate", "")
            date_fmt = seendate
            if len(seendate) >= 8 and seendate[:8].isdigit():
                date_fmt = f"{seendate[0:4]}-{seendate[4:6]}-{seendate[6:8]}"
            results.append(
                {
                    "title": title,
                    "url": art.get("url", "#"),
                    "source": art.get("domain", "GDELT News"),
                    "date": date_fmt,
                    "image": art.get("socialimage") or "/static/images/banners/banner_2_mountains.jpg",
                }
            )
        if not results:
            raise NewsFeedError(f"No recent weather news articles found for {country_name}.")
        cache.set(cache_key, results, 60 * 30)
        return results, None
    except (requests.RequestException, ValueError, NewsFeedError) as exc:
        logger.warning("GDELT news error for %s: %s", country_name, exc)
        return [], f"Live weather news for {country_name} is temporarily unavailable or returned no recent stories."
