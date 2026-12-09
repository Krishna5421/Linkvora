from django.urls import path

from . import api_views

urlpatterns = [
    path("qr/", api_views.QRListCreateAPI.as_view(), name="api_qr_list"),
    path("qr/preview/", api_views.QRPreviewAPI.as_view(), name="api_qr_preview"),
    path("qr/<int:qr_id>/", api_views.QRDetailAPI.as_view(), name="api_qr_detail"),
]
