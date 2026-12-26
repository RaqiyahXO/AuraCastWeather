"""Custom exceptions for AuraCast error handling."""


class AuraCastError(Exception):
    """Base exception for all AuraCast application errors."""

    def __init__(self, message: str = "An unexpected error occurred.", code: str = "auracast_error"):
        self.message = message
        self.code = code
        super().__init__(self.message)


class NetworkUnavailableError(AuraCastError):
    """Raised when outbound connectivity fails or times out."""

    def __init__(self, message: str = "Unable to connect right now. Please check your internet connection and try again."):
        super().__init__(message, code="network_unavailable")


class WeatherAPIError(AuraCastError):
    """Raised when Open-Meteo returns an unexpected or error response."""

    def __init__(self, message: str = "Live weather data is temporarily unavailable. Please try again shortly."):
        super().__init__(message, code="weather_api_error")


class CityNotFoundError(AuraCastError):
    """Raised when a city lookup returns no matching coordinates."""

    def __init__(self, city_name: str = ""):
        self.city_name = city_name
        msg = (
            f"We couldn't find a city matching '{city_name}'. Try checking the spelling or browse by country."
            if city_name
            else "City not found. Try checking the spelling or browse by country."
        )
        super().__init__(msg, code="city_not_found")


class DisasterFeedError(AuraCastError):
    """Raised when the natural disaster news feed (GDACS) cannot be loaded."""

    def __init__(self, message: str = "Live disaster alerts are temporarily unavailable. Showing recent advisory records instead."):
        super().__init__(message, code="disaster_feed_error")


class NewsFeedError(AuraCastError):
    """Raised when a country weather news feed (GDELT) cannot be loaded."""

    def __init__(self, message: str = "Live regional weather news is temporarily unavailable."):
        super().__init__(message, code="news_feed_error")


class GeoDataError(AuraCastError):
    """Raised when country or city catalogue lookup fails."""

    def __init__(self, message: str = "Location directory data could not be loaded."):
        super().__init__(message, code="geo_data_error")
