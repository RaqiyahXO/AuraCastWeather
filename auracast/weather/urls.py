"""URL routes for the weather app."""
from django.urls import path

from . import views

app_name = "weather"

urlpatterns = [
    path("", views.home_view, name="home"),
    path("search/", views.search_city_view, name="search_city"),
    path("city/<str:lat>/<str:lon>/<str:city_name>/", views.city_detail_view, name="city_detail"),
    path("countries/", views.countries_list_view, name="countries"),
    path("countries/<str:iso_code>/", views.country_detail_view, name="country_detail"),
    path("disasters/", views.disasters_view, name="disasters"),
    path("about/", views.about_view, name="about"),
    path("watchlist/", views.watchlist_view, name="watchlist"),
    path("watchlist/add/", views.watchlist_add_view, name="watchlist_add"),
    path("watchlist/remove/<int:item_id>/", views.watchlist_remove_view, name="watchlist_remove"),
    path("signup/", views.signup_view, name="signup"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("google-login/", views.google_login_notice_view, name="google_login_notice"),
    path("api/suggest-password/", views.password_suggestion_api, name="suggest_password"),
    path("preferences/", views.set_preferences_view, name="set_preferences"),
]
