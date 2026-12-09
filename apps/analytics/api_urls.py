from django.urls import path

from . import api_views

urlpatterns = [
    path("analytics/overview/", api_views.AnalyticsOverviewAPI.as_view(), name="api_analytics_overview"),
    path("analytics/link/<str:alias>/", api_views.LinkAnalyticsAPI.as_view(), name="api_analytics_link"),
]
