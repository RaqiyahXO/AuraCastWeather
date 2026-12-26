"""Django admin configuration for AuraCast."""
from django.contrib import admin

from .models import UserPreference, WatchlistItem, WeatherNews


@admin.register(WeatherNews)
class WeatherNewsAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "source_name", "is_featured", "is_published", "published_at")
    list_filter = ("category", "is_featured", "is_published", "published_at")
    search_fields = ("title", "summary", "source_name")
    date_hierarchy = "published_at"
    ordering = ("-is_featured", "-published_at")
    fieldsets = (
        ("Article Details", {"fields": ("title", "summary", "category", "published_at")}),
        ("Source & Attribution", {"fields": ("source_name", "source_url")}),
        ("Media", {"fields": ("image", "image_url")}),
        ("Visibility", {"fields": ("is_featured", "is_published")}),
    )


@admin.register(WatchlistItem)
class WatchlistItemAdmin(admin.ModelAdmin):
    list_display = ("city_name", "country_name", "country_code", "user", "latitude", "longitude", "created_at")
    list_filter = ("country_code", "created_at")
    search_fields = ("city_name", "country_name", "user__username")
    readonly_fields = ("created_at",)


@admin.register(UserPreference)
class UserPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "language", "theme", "updated_at")
    list_filter = ("language", "theme")
    search_fields = ("user__username", "user__email")
