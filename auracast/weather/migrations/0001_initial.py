"""Initial migration for AuraCast models (WatchlistItem, WeatherNews, UserPreference)."""
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="WeatherNews",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=200)),
                ("summary", models.TextField(max_length=500)),
                (
                    "category",
                    models.CharField(
                        choices=[
                            ("forecast", "Forecast Update"),
                            ("climate", "Climate Insight"),
                            ("severe", "Severe Weather"),
                            ("science", "Atmosphere & Science"),
                            ("travel", "Travel Advisory"),
                        ],
                        default="forecast",
                        max_length=24,
                    ),
                ),
                ("source_name", models.CharField(default="AuraCast Editorial", max_length=100)),
                ("source_url", models.URLField(blank=True, default="")),
                ("image_url", models.URLField(blank=True, default="", help_text="Optional external photo URL.")),
                ("image", models.ImageField(blank=True, help_text="Optional uploaded photo.", null=True, upload_to="news/")),
                ("is_featured", models.BooleanField(default=False)),
                ("is_published", models.BooleanField(default=True)),
                ("published_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "verbose_name": "Weather News Article",
                "verbose_name_plural": "Weather News Articles",
                "ordering": ["-is_featured", "-published_at"],
            },
        ),
        migrations.CreateModel(
            name="UserPreference",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("language", models.CharField(default="en", max_length=12)),
                ("theme", models.CharField(choices=[("light", "Light"), ("dark", "Dark")], default="light", max_length=10)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "user",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="auracast_preference",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "User Preference",
                "verbose_name_plural": "User Preferences",
            },
        ),
        migrations.CreateModel(
            name="WatchlistItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("city_name", models.CharField(max_length=120)),
                ("country_name", models.CharField(blank=True, default="", max_length=120)),
                ("country_code", models.CharField(blank=True, default="", max_length=4)),
                ("latitude", models.FloatField()),
                ("longitude", models.FloatField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="watchlist_items",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "Watchlist City",
                "verbose_name_plural": "Watchlist Cities",
                "ordering": ["-created_at"],
                "unique_together": {("user", "city_name", "country_code")},
            },
        ),
    ]
