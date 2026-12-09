from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.core.errors import api_error, api_success
from apps.core.utils import record_activity
from apps.notifications.helpers import notify

from .models import Campaign
from .serializers import CampaignSerializer


def _qs(user):
    return Campaign.objects.filter(owner=user).annotate(
        link_count=Count("links", distinct=True),
        clicks=Sum("links__clicks_count"),
    )


class CampaignListCreateAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        items = _qs(request.user)
        status = request.query_params.get("status")
        if status in {"active", "paused", "archived"}:
            items = items.filter(status=status)
        return api_success(
            {"items": CampaignSerializer(items, many=True, context={"request": request}).data}
        )

    def post(self, request):
        if Campaign.objects.filter(owner=request.user).count() >= 100:
            return api_error("You've reached the campaign limit.", status=400)
        serializer = CampaignSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            first = next(iter(serializer.errors.values()))[0]
            return api_error(str(first), errors=serializer.errors)
        campaign = serializer.save(owner=request.user)
        record_activity(
            request.user, "campaign_created", f"Campaign “{campaign.name}”", "", "/campaigns/"
        )
        notify(
            request.user,
            "campaign",
            f"Campaign “{campaign.name}” created",
            "Assign links to this campaign to compare performance.",
            "/campaigns/",
        )
        return api_success(
            CampaignSerializer(campaign, context={"request": request}).data,
            status=201,
            message="Campaign created.",
        )


class CampaignDetailAPI(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, campaign_id):
        campaign = get_object_or_404(Campaign, pk=campaign_id, owner=request.user)
        serializer = CampaignSerializer(
            campaign, data=request.data, partial=True, context={"request": request}
        )
        if not serializer.is_valid():
            first = next(iter(serializer.errors.values()))[0]
            return api_error(str(first), errors=serializer.errors)
        serializer.save()
        return api_success(
            CampaignSerializer(campaign, context={"request": request}).data,
            message="Campaign updated.",
        )

    def delete(self, request, campaign_id):
        campaign = get_object_or_404(Campaign, pk=campaign_id, owner=request.user)
        from apps.links.models import ShortLink

        kept = ShortLink.objects.filter(campaign=campaign).update(campaign=None)
        name = campaign.name
        campaign.delete()
        return api_success(
            {"kept_links": kept},
            message=f"Campaign deleted. {kept} link{'s' if kept != 1 else ''} kept.",
        )
