from django.urls import path

from . import views

urlpatterns = [
    path("accounts/preferences/", views.PreferencesAPI.as_view(), name="api_preferences"),
    path(
        "accounts/username-available/",
        views.UsernameAvailabilityAPI.as_view(),
        name="api_username_available",
    ),
]
