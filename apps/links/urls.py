from django.urls import path

from . import views

app_name = "links"

urlpatterns = [
    path("dashboard/", views.dashboard, name="dashboard"),
    path("links/", views.link_list, name="list"),
    path("links/new/", views.link_create, name="create"),
    path("links/<str:alias>/", views.link_detail, name="detail"),
]
