from django.apps import AppConfig


class WeatherConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "weather"
    verbose_name = "AuraCast Weather"

    def ready(self):
        import weather.signals  # noqa: F401
