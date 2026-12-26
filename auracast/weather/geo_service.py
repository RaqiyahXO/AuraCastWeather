"""Country and city directory powered by geonamescache with safe fallback."""
from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

logger = logging.getLogger(__name__)

# Compact fallback dataset used ONLY if geonamescache is not installed yet
_FALLBACK_COUNTRIES: dict[str, dict[str, Any]] = {
    "US": {"iso": "US", "name": "United States", "capital": "Washington, D.C.", "continent": "NA", "population": 331000000},
    "GB": {"iso": "GB", "name": "United Kingdom", "capital": "London", "continent": "EU", "population": 67000000},
    "SO": {"iso": "SO", "name": "Somalia", "capital": "Mogadishu", "continent": "AF", "population": 17000000},
    "KE": {"iso": "KE", "name": "Kenya", "capital": "Nairobi", "continent": "AF", "population": 54000000},
    "IN": {"iso": "IN", "name": "India", "capital": "New Delhi", "continent": "AS", "population": 1417000000},
    "AE": {"iso": "AE", "name": "United Arab Emirates", "capital": "Abu Dhabi", "continent": "AS", "population": 9400000},
    "JP": {"iso": "JP", "name": "Japan", "capital": "Tokyo", "continent": "AS", "population": 125000000},
    "FR": {"iso": "FR", "name": "France", "capital": "Paris", "continent": "EU", "population": 68000000},
    "ES": {"iso": "ES", "name": "Spain", "capital": "Madrid", "continent": "EU", "population": 47000000},
    "CN": {"iso": "CN", "name": "China", "capital": "Beijing", "continent": "AS", "population": 1412000000},
    "SA": {"iso": "SA", "name": "Saudi Arabia", "capital": "Riyadh", "continent": "AS", "population": 36000000},
    "EG": {"iso": "EG", "name": "Egypt", "capital": "Cairo", "continent": "AF", "population": 110000000},
}

_FALLBACK_CITIES: dict[str, list[dict[str, Any]]] = {
    "US": [
        {"name": "New York", "countrycode": "US", "latitude": 40.7143, "longitude": -74.006, "population": 8804190},
        {"name": "Los Angeles", "countrycode": "US", "latitude": 34.0522, "longitude": -118.2437, "population": 3898747},
        {"name": "Chicago", "countrycode": "US", "latitude": 41.85, "longitude": -87.65, "population": 2746388},
        {"name": "Miami", "countrycode": "US", "latitude": 25.7743, "longitude": -80.1937, "population": 442241},
    ],
    "GB": [
        {"name": "London", "countrycode": "GB", "latitude": 51.5085, "longitude": -0.1257, "population": 8961989},
        {"name": "Manchester", "countrycode": "GB", "latitude": 53.4809, "longitude": -2.2374, "population": 553230},
        {"name": "Edinburgh", "countrycode": "GB", "latitude": 55.9521, "longitude": -3.1965, "population": 488050},
    ],
    "SO": [
        {"name": "Mogadishu", "countrycode": "SO", "latitude": 2.0371, "longitude": 45.3438, "population": 2587183},
        {"name": "Hargeisa", "countrycode": "SO", "latitude": 9.56, "longitude": 44.065, "population": 1200000},
        {"name": "Bosaso", "countrycode": "SO", "latitude": 11.2842, "longitude": 49.1816, "population": 700000},
        {"name": "Kismayo", "countrycode": "SO", "latitude": -0.3582, "longitude": 42.5454, "population": 183300},
    ],
    "KE": [
        {"name": "Nairobi", "countrycode": "KE", "latitude": -1.2833, "longitude": 36.8167, "population": 4397073},
        {"name": "Mombasa", "countrycode": "KE", "latitude": -4.0547, "longitude": 39.6636, "population": 1208333},
    ],
    "IN": [
        {"name": "Mumbai", "countrycode": "IN", "latitude": 19.0728, "longitude": 72.8826, "population": 12691836},
        {"name": "New Delhi", "countrycode": "IN", "latitude": 28.6139, "longitude": 77.209, "population": 16787941},
        {"name": "Bengaluru", "countrycode": "IN", "latitude": 12.9719, "longitude": 77.5937, "population": 8443675},
    ],
    "AE": [
        {"name": "Dubai", "countrycode": "AE", "latitude": 25.0657, "longitude": 55.1713, "population": 3331420},
        {"name": "Abu Dhabi", "countrycode": "AE", "latitude": 24.4512, "longitude": 54.397, "population": 1482816},
    ],
    "JP": [
        {"name": "Tokyo", "countrycode": "JP", "latitude": 35.6895, "longitude": 139.6917, "population": 9733276},
        {"name": "Osaka", "countrycode": "JP", "latitude": 34.6937, "longitude": 135.5022, "population": 2752412},
    ],
    "FR": [
        {"name": "Paris", "countrycode": "FR", "latitude": 48.8534, "longitude": 2.3488, "population": 2138551},
        {"name": "Lyon", "countrycode": "FR", "latitude": 45.7485, "longitude": 4.8467, "population": 518635},
    ],
    "ES": [
        {"name": "Madrid", "countrycode": "ES", "latitude": 40.4165, "longitude": -3.7026, "population": 3255944},
        {"name": "Barcelona", "countrycode": "ES", "latitude": 41.3888, "longitude": 2.159, "population": 1620343},
    ],
    "CN": [
        {"name": "Beijing", "countrycode": "CN", "latitude": 39.9075, "longitude": 116.3972, "population": 18960744},
        {"name": "Shanghai", "countrycode": "CN", "latitude": 31.2222, "longitude": 121.4581, "population": 22315474},
    ],
    "SA": [
        {"name": "Riyadh", "countrycode": "SA", "latitude": 24.6877, "longitude": 46.7219, "population": 7676654},
        {"name": "Jeddah", "countrycode": "SA", "latitude": 21.4901, "longitude": 39.1862, "population": 4697000},
    ],
    "EG": [
        {"name": "Cairo", "countrycode": "EG", "latitude": 30.0626, "longitude": 31.2497, "population": 9540000},
        {"name": "Alexandria", "countrycode": "EG", "latitude": 31.2018, "longitude": 29.9158, "population": 5200000},
    ],
}


@lru_cache(maxsize=1)
def _load_gc():
    try:
        import geonamescache
        return geonamescache.GeonamesCache()
    except ImportError:
        logger.warning("geonamescache package not installed; using compact fallback country/city dataset.")
        return None


def get_all_countries(query: str = "") -> list[dict[str, Any]]:
    """Return all countries sorted alphabetically, optionally filtered by query."""
    gc = _load_gc()
    if gc is not None:
        raw = gc.get_countries()
        countries = [
            {
                "iso": code.upper(),
                "name": info.get("name", code),
                "capital": info.get("capital", ""),
                "continent": info.get("continentcode", ""),
                "population": int(info.get("population", 0) or 0),
            }
            for code, info in raw.items()
        ]
    else:
        countries = list(_FALLBACK_COUNTRIES.values())

    countries.sort(key=lambda c: c["name"].lower())
    if query:
        q = query.strip().lower()
        countries = [c for c in countries if q in c["name"].lower() or q in c["iso"].lower() or q in c["capital"].lower()]
    return countries


def get_country(iso_code: str) -> dict[str, Any] | None:
    """Lookup a single country by ISO-2 code."""
    code = (iso_code or "").strip().upper()
    if not code:
        return None
    for country in get_all_countries():
        if country["iso"] == code:
            return country
    return None


def get_cities_for_country(iso_code: str, query: str = "", limit: int = 120) -> list[dict[str, Any]]:
    """Return cities for a given ISO-2 country code sorted by population descending."""
    code = (iso_code or "").strip().upper()
    gc = _load_gc()
    if gc is not None:
        raw_cities = gc.get_cities()
        cities = [
            {
                "name": c.get("name", ""),
                "countrycode": c.get("countrycode", code),
                "latitude": float(c.get("latitude", 0)),
                "longitude": float(c.get("longitude", 0)),
                "population": int(c.get("population", 0) or 0),
            }
            for c in raw_cities.values()
            if (c.get("countrycode") or "").upper() == code
        ]
    else:
        cities = list(_FALLBACK_CITIES.get(code, []))

    cities.sort(key=lambda x: (-x["population"], x["name"].lower()))
    if query:
        q = query.strip().lower()
        cities = [c for c in cities if q in c["name"].lower()]
    return cities[:limit]
