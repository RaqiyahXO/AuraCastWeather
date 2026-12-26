"""Template context processors for AuraCast global UI settings."""
from django.conf import settings
from django.utils.translation import get_language


def auracast_globals(request):
    lang = get_language() or settings.LANGUAGE_CODE
    is_rtl = lang.split("-")[0].lower() in getattr(settings, "RTL_LANGUAGES", {"ar"})

    theme = request.COOKIES.get(settings.THEME_COOKIE_NAME) or request.session.get("theme") or "light"
    if theme not in ("light", "dark"):
        theme = "light"

    if request.user.is_authenticated:
        pref = getattr(request.user, "auracast_preference", None)
        if pref and pref.theme in ("light", "dark"):
            theme = pref.theme

    return {
        "auracast_theme": theme,
        "current_lang": lang,
        "is_rtl": is_rtl,
        "supported_languages": settings.LANGUAGES,
        "google_oauth_configured": getattr(settings, "GOOGLE_OAUTH_CONFIGURED", False),
        "has_allauth": getattr(settings, "HAS_ALLAUTH", False),
        "banner_images": [
            "/static/images/banners/banner_1_twilight.jpg",
            "/static/images/banners/banner_2_mountains.jpg",
            "/static/images/banners/banner_3_ocean.jpg",
            "/static/images/banners/banner_4_skyline.jpg",
        ],
    }
