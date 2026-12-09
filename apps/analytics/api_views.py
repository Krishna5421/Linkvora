"""Analytics JSON endpoints."""

from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.core.errors import api_error, api_success
from apps.links.models import ShortLink

from .services import analytics_overview, link_analytics, parse_range


class AnalyticsOverviewAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        rng = parse_range(request.query_params)
        return api_success(analytics_overview(request.user, rng))


class LinkAnalyticsAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, alias):
        link = get_object_or_404(ShortLink, alias=alias, owner=request.user)
        rng = parse_range(request.query_params)
        return api_success(link_analytics(link, rng))
