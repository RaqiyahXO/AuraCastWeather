"""Views for AuraCast weather and daily activity planner."""
from __future__ import annotations

import json
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import translation
from django.views.decorators.http import require_GET, require_POST

from .exceptions import (
    AuraCastError,
    CityNotFoundError,
    NetworkUnavailableError,
    WeatherAPIError,
)
from .forms import LoginForm, SignUpForm, generate_strong_password
from .geo_service import get_all_countries, get_cities_for_country, get_country
from .models import UserPreference, WatchlistItem, WeatherNews
from .services import (
    fetch_country_weather_news,
    fetch_disaster_news,
    fetch_major_cities_snapshot,
    fetch_weather_forecast,
    geocode_city,
)

logger = logging.getLogger(__name__)

DEFAULT_CITY = {
    "name": "London",
    "country": "United Kingdom",
    "country_code": "GB",
    "lat": 51.5074,
    "lon": -0.1278,
}


def _safe_weather_context(lat: float, lon: float, name: str, country: str = "") -> tuple[dict | None, str | None]:
    """Fetch forecast while converting exceptions into friendly user-facing error text."""
    try:
        return fetch_weather_forecast(lat, lon, city_name=name, country_name=country), None
    except (NetworkUnavailableError, WeatherAPIError, AuraCastError) as exc:
        logger.warning("Weather lookup failed for %s (%s, %s): %s", name, lat, lon, exc)
        return None, exc.message
    except Exception as exc:
        logger.exception("Unexpected error fetching weather for %s: %s", name, exc)
        return None, "Something went wrong while loading live weather data. Please try again."


def home_view(request):
    """Homepage with rotating hero banner, guest auth CTAs, selected weather, global grid, news, and alerts."""
    selected_lat = DEFAULT_CITY["lat"]
    selected_lon = DEFAULT_CITY["lon"]
    selected_name = DEFAULT_CITY["name"]
    selected_country = DEFAULT_CITY["country"]
    selected_code = DEFAULT_CITY["country_code"]

    query = (request.GET.get("q") or "").strip()
    search_error = None

    if query:
        try:
            geo = geocode_city(query)
            return redirect(
                "weather:city_detail",
                lat=f"{geo['lat']:.4f}",
                lon=f"{geo['lon']:.4f}",
                city_name=geo["name"],
            )
        except CityNotFoundError as exc:
            search_error = exc.message
        except (NetworkUnavailableError, WeatherAPIError) as exc:
            search_error = exc.message

    forecast, weather_error = _safe_weather_context(selected_lat, selected_lon, selected_name, selected_country)
    major_cities, grid_error = fetch_major_cities_snapshot()
    news_articles = list(WeatherNews.objects.filter(is_published=True)[:6])
    disasters, disaster_warning = fetch_disaster_news(limit=3)

    in_watchlist = False
    if request.user.is_authenticated:
        in_watchlist = WatchlistItem.objects.filter(
            user=request.user, city_name__iexact=selected_name
        ).exists()

    return render(
        request,
        "weather/home.html",
        {
            "header_mode": "transparent",
            "forecast": forecast,
            "hourly_chart_json": json.dumps(forecast["hourly_chart"]) if forecast else "null",
            "weather_error": weather_error,
            "search_error": search_error,
            "search_query": query,
            "major_cities": major_cities,
            "grid_error": grid_error,
            "news_articles": news_articles,
            "severe_disasters": disasters,
            "disaster_warning": disaster_warning,
            "in_watchlist": in_watchlist,
            "selected_country_code": selected_code,
        },
    )


def search_city_view(request):
    """Handle city search from any banner search box."""
    query = (request.GET.get("q") or "").strip()
    if not query:
        messages.warning(request, "Please enter a city name to search.")
        return redirect("weather:home")
    try:
        geo = geocode_city(query)
        params = f"?country={geo['country']}&code={geo['country_code']}" if geo.get("country") else ""
        url = f"/city/{geo['lat']:.4f}/{geo['lon']:.4f}/{geo['name']}/{params}"
        return redirect(url)
    except CityNotFoundError as exc:
        messages.error(request, exc.message)
        return redirect("weather:home")
    except (NetworkUnavailableError, WeatherAPIError) as exc:
        messages.error(request, exc.message)
        return redirect("weather:home")


def city_detail_view(request, lat: str, lon: str, city_name: str):
    """City weather detail page WITH the rotating hero banner, full charts, activity scores, outfit, sun/moon."""
    try:
        lat_f = float(lat)
        lon_f = float(lon)
        if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
            raise ValueError("Coordinates out of valid range")
    except ValueError:
        messages.error(request, "Invalid city coordinates provided.")
        return redirect("weather:home")

    country_name = (request.GET.get("country") or "").strip()
    country_code = (request.GET.get("code") or "").strip().upper()
    forecast, weather_error = _safe_weather_context(lat_f, lon_f, city_name, country_name)

    in_watchlist = False
    if request.user.is_authenticated:
        in_watchlist = WatchlistItem.objects.filter(
            user=request.user,
            city_name__iexact=city_name,
        ).exists()

    return render(
        request,
        "weather/city_detail.html",
        {
            "header_mode": "transparent",
            "city_name": city_name,
            "country_name": country_name,
            "country_code": country_code,
            "lat": lat_f,
            "lon": lon_f,
            "forecast": forecast,
            "hourly_chart_json": json.dumps(forecast["hourly_chart"]) if forecast else "null",
            "weather_error": weather_error,
            "in_watchlist": in_watchlist,
        },
    )


def countries_list_view(request):
    """Searchable list of all countries with the full rotating hero banner."""
    query = (request.GET.get("q") or "").strip()
    countries = get_all_countries(query=query)
    return render(
        request,
        "weather/countries.html",
        {
            "header_mode": "transparent",
            "countries": countries,
            "total_count": len(countries),
            "query": query,
        },
    )


def country_detail_view(request, iso_code: str):
    """Country detail page with hero banner, weather news (GDELT), disaster news (GDACS), and city list."""
    country = get_country(iso_code)
    if not country:
        messages.error(request, f"Country code '{iso_code}' was not found.")
        return redirect("weather:countries")

    city_query = (request.GET.get("q") or "").strip()
    cities = get_cities_for_country(country["iso"], query=city_query, limit=120)
    weather_news, news_warning = fetch_country_weather_news(country["name"], limit=6)
    disaster_news, disaster_warning = fetch_disaster_news(country_filter=country["name"], limit=6)

    return render(
        request,
        "weather/country_detail.html",
        {
            "header_mode": "transparent",
            "country": country,
            "cities": cities,
            "city_query": city_query,
            "weather_news": weather_news,
            "news_warning": news_warning,
            "disaster_news": disaster_news,
            "disaster_warning": disaster_warning,
        },
    )


def disasters_view(request):
    """Natural disaster news page with basic header (matching About) and photo hover-reveal cards."""
    event_filter = (request.GET.get("type") or "").strip().lower()
    country_filter = (request.GET.get("country") or "").strip()
    items, warning = fetch_disaster_news(country_filter=country_filter, limit=24)

    if event_filter and event_filter != "all":
        items = [i for i in items if event_filter in i["event_type"].lower()]

    return render(
        request,
        "weather/disasters.html",
        {
            "header_mode": "basic",
            "disasters": items,
            "warning": warning,
            "event_filter": event_filter or "all",
            "country_filter": country_filter,
        },
    )


def about_view(request):
    """About page with basic header matching the Disasters page."""
    return render(
        request,
        "weather/about.html",
        {
            "header_mode": "basic",
        },
    )


@login_required
def watchlist_view(request):
    """Private per-user watchlist with live temperatures."""
    items = list(WatchlistItem.objects.filter(user=request.user))
    enriched = []
    for item in items:
        forecast, err = _safe_weather_context(item.latitude, item.longitude, item.city_name, item.country_name)
        enriched.append({"item": item, "forecast": forecast, "error": err})

    return render(
        request,
        "weather/watchlist.html",
        {
            "header_mode": "basic",
            "entries": enriched,
        },
    )


@login_required
@require_POST
def watchlist_add_view(request):
    """Add a city to the authenticated user's private watchlist."""
    city_name = (request.POST.get("city_name") or "").strip()
    country_name = (request.POST.get("country_name") or "").strip()
    country_code = (request.POST.get("country_code") or "").strip().upper()[:4]
    try:
        lat = float(request.POST.get("latitude", ""))
        lon = float(request.POST.get("longitude", ""))
    except (ValueError, TypeError):
        messages.error(request, "Could not add city: invalid coordinates.")
        return redirect(request.POST.get("next") or "weather:home")

    if not city_name:
        messages.error(request, "City name is required.")
        return redirect(request.POST.get("next") or "weather:home")

    obj, created = WatchlistItem.objects.get_or_create(
        user=request.user,
        city_name=city_name,
        country_code=country_code,
        defaults={
            "country_name": country_name,
            "latitude": lat,
            "longitude": lon,
        },
    )
    if created:
        messages.success(request, f"{city_name} has been added to your watchlist.")
    else:
        messages.info(request, f"{city_name} is already in your watchlist.")
    return redirect(request.POST.get("next") or "weather:watchlist")


@login_required
@require_POST
def watchlist_remove_view(request, item_id: int):
    """Remove a city strictly belonging to the logged-in user."""
    item = get_object_or_404(WatchlistItem, pk=item_id, user=request.user)
    name = item.city_name
    item.delete()
    messages.success(request, f"{name} was removed from your watchlist.")
    return redirect(request.POST.get("next") or "weather:watchlist")


def signup_view(request):
    """User sign-up with server/client validation, password suggestion, and alert banner on errors."""
    if request.user.is_authenticated:
        return redirect("weather:home")

    suggested_password = generate_strong_password()
    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, f"Welcome to AuraCast, {user.username}! Your account has been created.")
            return redirect("weather:home")
        else:
            messages.error(request, "Please fix the highlighted errors below before creating your account.")
    else:
        form = SignUpForm()

    return render(
        request,
        "registration/signup.html",
        {
            "header_mode": "basic",
            "form": form,
            "suggested_password": suggested_password,
            "form_alert": "Please correct the highlighted fields below." if form.errors else None,
        },
    )


def login_view(request):
    """User login with exact 'Incorrect username or password' alert on failure."""
    if request.user.is_authenticated:
        return redirect("weather:home")

    if request.method == "POST":
        form = LoginForm(request=request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Welcome back, {user.username}.")
            next_url = request.POST.get("next") or request.GET.get("next")
            if next_url and next_url.startswith("/"):
                return redirect(next_url)
            return redirect("weather:home")
        else:
            messages.error(request, "Incorrect username or password")
    else:
        form = LoginForm(request=request)

    return render(
        request,
        "registration/login.html",
        {
            "header_mode": "basic",
            "form": form,
            "form_alert": "Incorrect username or password" if form.non_field_errors() else (
                "Please enter both your username and password." if form.errors else None
            ),
        },
    )


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("weather:home")


def google_login_notice_view(request):
    """Friendly redirect target when Google OAuth credentials aren't configured yet."""
    messages.info(
        request,
        "Google Sign-In is ready to activate: add your GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET "
        "in .env to enable live OAuth and automated Google login email notifications.",
    )
    return redirect("weather:login")


@require_GET
def password_suggestion_api(request):
    """Return a freshly generated strong password as JSON for the sign-up form."""
    return JsonResponse({"password": generate_strong_password()})


@require_POST
def set_preferences_view(request):
    """Persist language and light/dark theme in cookies, session, and user profile."""
    valid_langs = {code for code, _ in settings.LANGUAGES}
    lang = (request.POST.get("language") or "").strip().lower()
    theme = (request.POST.get("theme") or "").strip().lower()
    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER") or "/"
    if not next_url.startswith("/"):
        next_url = "/"

    response = redirect(next_url)

    if lang in valid_langs:
        translation.activate(lang)
        request.session["django_language"] = lang
        response.set_cookie(
            settings.LANGUAGE_COOKIE_NAME,
            lang,
            max_age=settings.LANGUAGE_COOKIE_AGE,
            samesite="Lax",
        )

    if theme in ("light", "dark"):
        request.session["theme"] = theme
        response.set_cookie(
            settings.THEME_COOKIE_NAME,
            theme,
            max_age=60 * 60 * 24 * 365,
            samesite="Lax",
        )

    if request.user.is_authenticated:
        pref, _ = UserPreference.objects.get_or_create(user=request.user)
        if lang in valid_langs:
            pref.language = lang
        if theme in ("light", "dark"):
            pref.theme = theme
        pref.save()

    return response
