from django.urls import path

from . import api_views

urlpatterns = [
    path("bio/", api_views.BioPageAPI.as_view(), name="api_bio_page"),
    path("bio/links/", api_views.BioLinksAPI.as_view(), name="api_bio_links"),
    path("bio/links/reorder/", api_views.BioReorderAPI.as_view(), name="api_bio_reorder"),
    path("bio/links/<int:link_id>/", api_views.BioLinkDetailAPI.as_view(), name="api_bio_link"),
]
