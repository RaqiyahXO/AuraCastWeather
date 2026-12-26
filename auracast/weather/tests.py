"""Automated test suite for AuraCast validation, location flow, exceptions, watchlist isolation, and i18n."""
from unittest.mock import MagicMock, patch

import requests
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from weather.exceptions import CityNotFoundError, NetworkUnavailableError
from weather.forms import SignUpForm, generate_strong_password
from weather.models import WatchlistItem, WeatherNews
from weather.services import (
    compute_activity_scores,
    compute_sun_and_moon,
    fetch_country_weather_news,
    fetch_disaster_news,
    geocode_city,
)

User = get_user_model()


class SignUpValidationTests(TestCase):
    def test_valid_signup_creates_user(self):
        form = SignUpForm(data={
            "username": "maya_sky",
            "email": "maya@example.com",
            "password": "Password9",
            "confirm_password": "Password9",
        })
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        self.assertEqual(user.username, "maya_sky")
        self.assertEqual(user.email, "maya@example.com")

    def test_invalid_username_rejected(self):
        for bad in ("ab", "has space", "bad-char!", "a" * 21):
            form = SignUpForm(data={
                "username": bad,
                "email": "u@example.com",
                "password": "Password9",
                "confirm_password": "Password9",
            })
            self.assertFalse(form.is_valid())
            self.assertIn("username", form.errors)

    def test_duplicate_username_and_email_rejected(self):
        User.objects.create_user(username="existing_user", email="dup@example.com", password="Password1")
        form = SignUpForm(data={
            "username": "existing_user",
            "email": "dup@example.com",
            "password": "Password9",
            "confirm_password": "Password9",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("username", form.errors)
        self.assertIn("email", form.errors)

    def test_password_rules_and_mismatch(self):
        form_short = SignUpForm(data={
            "username": "valid_1",
            "email": "v1@example.com",
            "password": "Ab1",
            "confirm_password": "Ab1",
        })
        self.assertFalse(form_short.is_valid())
        self.assertIn("password", form_short.errors)

        form_no_digit = SignUpForm(data={
            "username": "valid_2",
            "email": "v2@example.com",
            "password": "OnlyLetters",
            "confirm_password": "OnlyLetters",
        })
        self.assertFalse(form_no_digit.is_valid())
        self.assertIn("password", form_no_digit.errors)

        form_mismatch = SignUpForm(data={
            "username": "valid_3",
            "email": "v3@example.com",
            "password": "Password9",
            "confirm_password": "Password8",
        })
        self.assertFalse(form_mismatch.is_valid())
        self.assertIn("confirm_password", form_mismatch.errors)

    def test_password_suggestion_meets_policy(self):
        pwd = generate_strong_password()
        self.assertGreaterEqual(len(pwd), 8)
        self.assertTrue(any(c.isalpha() for c in pwd))
        self.assertTrue(any(c.isdigit() for c in pwd))

    def test_signup_view_keeps_username_and_email_but_not_password(self):
        response = self.client.post(reverse("weather:signup"), {
            "username": "keep_me",
            "email": "keep@example.com",
            "password": "short",
            "confirm_password": "other",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "keep_me")
        self.assertContains(response, "keep@example.com")
        self.assertContains(response, "Please correct the highlighted fields below.")
        self.assertNotContains(response, 'value="short"')


class LoginAndWatchlistIsolationTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(username="alice", email="alice@example.com", password="Password1")
        self.user_b = User.objects.create_user(username="bob", email="bob@example.com", password="Password1")

    def test_wrong_login_shows_exact_alert(self):
        response = self.client.post(reverse("weather:login"), {
            "username": "alice",
            "password": "WrongPassword",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Incorrect username or password")

    def test_watchlist_isolated_per_user(self):
        item_b = WatchlistItem.objects.create(
            user=self.user_b,
            city_name="Tokyo",
            country_name="Japan",
            country_code="JP",
            latitude=35.68,
            longitude=139.65,
        )
        self.client.force_login(self.user_a)
        with patch("weather.views._safe_weather_context", return_value=(None, None)):
            res = self.client.get(reverse("weather:watchlist"))
        self.assertNotContains(res, "Tokyo")

        # Attempting to remove Bob's watchlist item returns 404
        del_res = self.client.post(reverse("weather:watchlist_remove", args=[item_b.id]))
        self.assertEqual(del_res.status_code, 404)
        self.assertTrue(WatchlistItem.objects.filter(id=item_b.id).exists())


class LocationFlowAndServicesTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_countries_and_country_detail_pages(self):
        res = self.client.get(reverse("weather:countries"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Somalia")

        with patch("weather.views.fetch_country_weather_news", return_value=([], "No recent stories.")):
            with patch("weather.views.fetch_disaster_news", return_value=([], None)):
                detail = self.client.get(reverse("weather:country_detail", args=["SO"]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "Mogadishu")

    def test_geocode_unknown_city_raises(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"results": []}
        mock_resp.raise_for_status.return_value = None
        with patch("weather.services.requests.get", return_value=mock_resp):
            with self.assertRaises(CityNotFoundError):
                geocode_city("NonExistentCityXYZ123")

    def test_geocode_network_failure_raises(self):
        with patch("weather.services.requests.get", side_effect=requests.ConnectionError("offline")):
            with self.assertRaises(NetworkUnavailableError):
                geocode_city("London")

    def test_disaster_feed_offline_fallback(self):
        with patch("weather.services.requests.get", side_effect=requests.Timeout("timeout")):
            items, warning = fetch_disaster_news(limit=3)
        self.assertTrue(len(items) > 0)
        self.assertIsNotNone(warning)

    def test_country_news_offline_returns_friendly_message(self):
        with patch("weather.services.requests.get", side_effect=requests.ConnectionError("down")):
            items, warning = fetch_country_weather_news("Somalia")
        self.assertEqual(items, [])
        self.assertIn("unavailable", warning.lower())

    def test_activity_scores_and_sun_moon(self):
        scores = compute_activity_scores(20, 10, 0, 30, 50, 5, 1)
        self.assertEqual(len(scores), 6)
        self.assertTrue(all(5 <= s["score"] <= 100 for s in scores))
        sm = compute_sun_and_moon("2026-06-01T06:00", "2026-06-01T18:30")
        self.assertEqual(sm["daylight"], "12h 30m")

    def test_preferences_arabic_rtl_and_dark_mode(self):
        client = Client()
        res = client.post(reverse("weather:set_preferences"), {
            "language": "ar",
            "theme": "dark",
            "next": reverse("weather:about"),
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'dir="rtl"')
        self.assertContains(res, 'data-theme="dark"')

    def test_home_and_news_admin_model(self):
        WeatherNews.objects.create(
            title="Monsoon Front Advances",
            summary="Coastal districts prepare for seasonal rainfall.",
            category="forecast",
        )
        with patch("weather.views._safe_weather_context", return_value=(None, None)):
            with patch("weather.views.fetch_major_cities_snapshot", return_value=([], None)):
                with patch("weather.views.fetch_disaster_news", return_value=([], None)):
                    res = self.client.get(reverse("weather:home"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Monsoon Front Advances")
        self.assertContains(res, "Continue with Google")
