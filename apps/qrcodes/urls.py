from django.urls import path

from . import api_views, views

app_name = "qrcodes"

urlpatterns = [
    path("qr/", views.manager, name="manager"),
    path("qr/<int:qr_id>/image.png", api_views.qr_image, name="image"),
    path("qr/<int:qr_id>/download/", api_views.qr_download, name="download"),
]
