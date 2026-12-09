from django.urls import path

from . import views

app_name = "biopages"

urlpatterns = [
    path("bio/", views.manager, name="manager"),
    path("b/<int:link_id>/", views.bio_click, name="click"),
    path("@<str:username>/", views.public_page, name="public"),
]
