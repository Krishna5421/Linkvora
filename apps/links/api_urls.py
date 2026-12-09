from django.urls import path

from . import api_views

urlpatterns = [
    path("links/", api_views.LinkListCreateAPI.as_view(), name="api_links"),
    path("links/availability/", api_views.AliasAvailabilityAPI.as_view(), name="api_alias_availability"),
    path("links/<int:link_id>/", api_views.LinkDetailAPI.as_view(), name="api_link_detail"),
    path("links/<int:link_id>/restore/", api_views.LinkRestoreAPI.as_view(), name="api_link_restore"),
    path("links/<int:link_id>/duplicate/", api_views.LinkDuplicateAPI.as_view(), name="api_link_duplicate"),
]
