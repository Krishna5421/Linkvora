from django.urls import path

from . import redirect_views

app_name = "short"

urlpatterns = [
    path("<str:alias>/unlock/", redirect_views.unlock_link, name="unlock"),
]

urlpatterns += [
    path("<str:alias>/", redirect_views.link_redirect, name="redirect"),
]
