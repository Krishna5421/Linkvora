from django.urls import path

from . import api_views

urlpatterns = [
    path("campaigns/", api_views.CampaignListCreateAPI.as_view(), name="api_campaigns"),
    path("campaigns/<int:campaign_id>/", api_views.CampaignDetailAPI.as_view(), name="api_campaign_detail"),
]
