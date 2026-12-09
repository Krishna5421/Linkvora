from django.urls import path

from . import views

app_name = "analytics"

urlpatterns = [
    path("analytics/", views.overview, name="overview"),
    path("analytics/link/<str:alias>/", views.link_analytics, name="link"),
    path("analytics/export/", views.export_csv, name="export"),
]
