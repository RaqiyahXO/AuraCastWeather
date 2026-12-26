"""Database models for AuraCast weather and daily activity planner."""
from django.conf import settings
from django.db import models
from django.utils import timezone


class WatchlistItem(models.Model):
    """A saved city tracked by an authenticated user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="watchlist_items",
    )
    city_name = models.CharField(max_length=120)
    country_name = models.CharField(max_length=120, blank=True, default="")
    country_code = models.CharField(max_length=4, blank=True, default="")
    latitude = models.FloatField()
    longitude = models.FloatField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = ("user", "city_name", "country_code")
        verbose_name = "Watchlist City"
        verbose_name_plural = "Watchlist Cities"

    def __str__(self) -> str:
        if self.country_name:
            return f"{self.city_name}, {self.country_name} ({self.user.username})"
        return f"{self.city_name} ({self.user.username})"


class WeatherNews(models.Model):
    """Admin-managed weather news article displayed on the home page."""

    CATEGORY_CHOICES = [
        ("forecast", "Forecast Update"),
        ("climate", "Climate Insight"),
        ("severe", "Severe Weather"),
        ("science", "Atmosphere & Science"),
        ("travel", "Travel Advisory"),
    ]

    title = models.CharField(max_length=200)
    summary = models.TextField(max_length=500)
    category = models.CharField(max_length=24, choices=CATEGORY_CHOICES, default="forecast")
    source_name = models.CharField(max_length=100, default="AuraCast Editorial")
    source_url = models.URLField(blank=True, default="")
    image_url = models.URLField(blank=True, default="", help_text="Optional external photo URL.")
    image = models.ImageField(upload_to="news/", blank=True, null=True, help_text="Optional uploaded photo.")
    is_featured = models.BooleanField(default=False)
    is_published = models.BooleanField(default=True)
    published_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_featured", "-published_at"]
        verbose_name = "Weather News Article"
        verbose_name_plural = "Weather News Articles"

    def __str__(self) -> str:
        return self.title

    @property
    def display_image(self) -> str:
        if self.image:
            return self.image.url
        if self.image_url:
            return self.image_url
        fallback_map = {
            "severe": "/static/images/disasters/storm.jpg",
            "climate": "/static/images/disasters/drought.jpg",
            "travel": "/static/images/banners/banner_2_mountains.jpg",
            "science": "/static/images/banners/banner_1_twilight.jpg",
        }
        return fallback_map.get(self.category, "/static/images/banners/banner_3_ocean.jpg")


class UserPreference(models.Model):
    """Stores persistent theme and language preferences for signed-in users."""

    THEME_CHOICES = [("light", "Light"), ("dark", "Dark")]
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="auracast_preference",
    )
    language = models.CharField(max_length=12, default="en")
    theme = models.CharField(max_length=10, choices=THEME_CHOICES, default="light")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "User Preference"
        verbose_name_plural = "User Preferences"

    def __str__(self) -> str:
        return f"{self.user.username} ({self.language}, {self.theme})"
