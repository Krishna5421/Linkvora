from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.urls import path
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

app_name = "utm"


@login_required
@ensure_csrf_cookie
@require_GET
def builder(request):
    return render(
        request,
        "tools/utm.html",
        {"nav": "utm", "page_title": "UTM builder — Linkvora"},
    )


urlpatterns = [
    path("utm/", builder, name="builder"),
]
