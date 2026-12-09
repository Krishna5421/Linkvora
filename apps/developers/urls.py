from django.urls import path

from . import views

app_name = "developers"

urlpatterns = [
    path("developers/keys/", views.api_keys, name="keys"),
    path("developers/webhooks/", views.webhooks, name="webhooks"),
    path("developers/docs/", views.docs, name="docs"),
]
