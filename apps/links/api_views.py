"""Short link REST endpoints (session or API-key authenticated)."""

import math

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from apps.core.errors import api_error, api_success
from apps.core.guests import get_guest_session
from apps.core.ratelimit import check_rate_limit
from apps.core.utils import (
    absolute_short_url,
    client_ip,
    log_audit,
    record_activity,
)
from apps.developers.authentication import APIKey
from apps.developers.services import dispatch_event

from .constants import validate_alias
from .models import ShortLink
from .serializers import LinkCreateSerializer, LinkSerializer, LinkUpdateSerializer

SORTS = {
    "newest": "-created_at",
    "oldest": "created_at",
    "clicks_desc": "-clicks_count",
    "clicks_asc": "clicks_count",
    "alpha": "alias",
    "alpha_desc": "-alias",
}


def _identity(request) -> str:
    if isinstance(request.auth, APIKey):
        return f"key:{request.auth.prefix}"
    if request.user and request.user.is_authenticated:
        return f"user:{request.user.pk}"
    return f"ip:{client_ip(request) or 'unknown'}"


def _rate_limit_shorten(request):
    if isinstance(request.auth, APIKey):
        bucket, limit = "api_key", settings.RATE_LIMITS["api_key"]
    elif request.user and request.user.is_authenticated:
        bucket, limit = "shorten_user", settings.RATE_LIMITS["shorten_user"]
    else:
        bucket, limit = "shorten_guest", settings.RATE_LIMITS["shorten_guest"]
    result = check_rate_limit(bucket, _identity(request), limit)
    return result


def link_payload(link: ShortLink) -> dict:
    return {
        "alias": link.alias,
        "short_url": link.public_url,
        "destination": link.original_url,
        "description": link.description,
        "status": link.effective_status,
        "clicks": link.clicks_count,
    }


class LinkListCreateAPI(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if not request.user.is_authenticated:
            return api_error("Please sign in to access this feature.", status=401, code="unauthorized")
        if isinstance(request.auth, APIKey):
            return api_error(
                "Listing links requires a signed-in session. Use GET /api/links/<alias>/ for a single link.",
                status=403,
            )

        now = timezone.now()
        base = ShortLink.objects.filter(owner=request.user)
        queryset = base.with_relations()

        query = (request.query_params.get("q") or "").strip()
        if query:
            queryset = queryset.filter(
                Q(original_url__icontains=query)
                | Q(alias__icontains=query)
                | Q(description__icontains=query)
                | Q(domain__icontains=query)
            )

        status = (request.query_params.get("status") or "").strip()
        if status == "active":
            queryset = queryset.filter(status="active").exclude(expires_at__lte=now)
        elif status == "expired":
            queryset = queryset.filter(status="active", expires_at__lte=now)
        elif status == "disabled":
            queryset = queryset.filter(status="disabled")
        elif status == "archived":
            queryset = queryset.filter(status="archived")

        folder = request.query_params.get("folder")
        if folder and folder.isdigit():
            queryset = queryset.filter(folder_id=int(folder))
        campaign = request.query_params.get("campaign")
        if campaign and campaign.isdigit():
            queryset = queryset.filter(campaign_id=int(campaign))
        if request.query_params.get("protected") == "1":
            queryset = queryset.exclude(password_hash="")
        if request.query_params.get("custom") == "1":
            queryset = queryset.filter(is_custom_alias=True)

        date_from = request.query_params.get("from")
        date_to = request.query_params.get("to")
        if date_from:
            queryset = queryset.filter(created_at__date__gte=date_from)
        if date_to:
            queryset = queryset.filter(created_at__date__lte=date_to)

        sort = request.query_params.get("sort", "newest")
        queryset = queryset.order_by(SORTS.get(sort, "-created_at"))

        try:
            per_page = min(max(int(request.query_params.get("per_page", 15)), 5), 100)
        except ValueError:
            per_page = 15

        paginator = Paginator(queryset, per_page)
        page = paginator.get_page(request.query_params.get("page", 1))

        counts = {
            "all": base.count(),
            "active": base.filter(status="active").exclude(expires_at__lte=now).count(),
            "expired": base.filter(status="active", expires_at__lte=now).count(),
            "disabled": base.filter(status="disabled").count(),
            "archived": base.filter(status="archived").count(),
            "protected": base.exclude(password_hash="").count(),
            "custom": base.filter(is_custom_alias=True).count(),
        }

        return api_success(
            {
                "items": LinkSerializer(
                    page.object_list, many=True, context={"request": request}
                ).data,
                "page": page.number,
                "pages": paginator.num_pages,
                "total": paginator.count,
                "has_next": page.has_next(),
                "has_previous": page.has_previous(),
                "counts": counts,
            }
        )

    def post(self, request):
        limit = _rate_limit_shorten(request)
        if not limit.allowed:
            return api_error(
                "You've created a lot of links in a short time. Please wait a little before trying again.",
                status=429,
                code="rate_limited",
                headers=limit.headers(),
            )

        data = request.data
        user = request.user if request.user.is_authenticated else None
        guest = None
        if user is None:
            guest = get_guest_session(request, create=False)

        serializer = LinkCreateSerializer(
            data=data, context={"request": request, "owner": user, "guest_session": guest}
        )
        if not serializer.is_valid():
            first = next(iter(serializer.errors.values()))[0]
            message = str(first[0]) if isinstance(first, list) else str(first)
            return api_error(message, errors=serializer.errors, code="validation_error")

        if user is None and guest is None:
            guest = get_guest_session(request, create=True)
            serializer.context["guest_session"] = guest

        source = "api" if isinstance(request.auth, APIKey) else ("guest" if user is None else "web")
        serializer.context["source"] = source
        link = serializer.save()

        if user is not None:
            record_activity(
                user,
                "link_created",
                f"Created /{link.alias}/",
                link.description or link.original_url,
                f"/links/{link.alias}/",
            )
            dispatch_event(user, "link.created", link_payload(link))
        else:
            session = request.session
            recent = session.get("lv_recent_links", [])
            recent = ([link.pk] + [pk for pk in recent if pk != link.pk])[:20]
            session["lv_recent_links"] = recent

        payload = LinkSerializer(link, context={"request": request}).data
        payload["created_as_guest"] = user is None
        return api_success(
            payload,
            status=201,
            message="Your short link is ready.",
            headers=limit.headers(),
        )


class LinkDetailAPI(APIView):
    permission_classes = [IsAuthenticated]

    def _get(self, request, link_id):
        return get_object_or_404(ShortLink.objects.with_relations(), pk=link_id, owner=request.user)

    def get(self, request, link_id):
        link = self._get(request, link_id)
        return api_success(LinkSerializer(link, context={"request": request}).data)

    def patch(self, request, link_id):
        link = self._get(request, link_id)
        data = dict(request.data)
        for key in ("folder_id", "campaign_id"):
            if data.get(key) in ("", "null"):
                data[key] = None
        serializer = LinkUpdateSerializer(
            link, data=data, context={"request": request, "owner": request.user}
        )
        if not serializer.is_valid():
            first = next(iter(serializer.errors.values()))[0]
            message = str(first[0]) if isinstance(first, list) else str(first)
            return api_error(message, errors=serializer.errors)
        link = serializer.save()
        record_activity(
            request.user,
            "link_updated",
            f"Updated /{link.alias}/",
            link.description or link.original_url,
            f"/links/{link.alias}/",
        )
        dispatch_event(request.user, "link.updated", link_payload(link))
        return api_success(
            LinkSerializer(link, context={"request": request}).data, message="Link updated."
        )

    def delete(self, request, link_id):
        link = self._get(request, link_id)
        permanent = request.query_params.get("permanent") == "true"
        if permanent:
            alias = link.alias
            link.delete()
            log_audit(request.user, "link.deleted", None, f"/{alias}/", request)
            record_activity(
                request.user, "link_deleted", f"Deleted /{alias}/ permanently", "", "/links/"
            )
            dispatch_event(request.user, "link.deleted", {"alias": alias})
            return api_success({"id": link_id}, message="Link deleted permanently.")

        link.archive()
        record_activity(
            request.user,
            "link_deleted",
            f"Archived /{link.alias}/",
            "You can restore it from the archived filter.",
            "/links/?status=archived",
        )
        dispatch_event(request.user, "link.deleted", link_payload(link))
        data = LinkSerializer(link, context={"request": request}).data
        data["restorable"] = True
        return api_success(data, message="Link archived. You can undo this.")


class LinkRestoreAPI(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, link_id):
        link = get_object_or_404(ShortLink, pk=link_id, owner=request.user)
        if link.status != ShortLink.STATUS_ARCHIVED:
            return api_error("This link isn't archived.", status=400)
        if link.is_expired:
            return api_error(
                "This link has expired, so restoring it would leave it unusable. Edit the expiration date first.",
                status=400,
            )
        link.restore()
        record_activity(
            request.user, "link_updated", f"Restored /{link.alias}/", "", f"/links/{link.alias}/"
        )
        return api_success(
            LinkSerializer(link, context={"request": request}).data, message="Link restored."
        )


class LinkDuplicateAPI(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, link_id):
        link = get_object_or_404(ShortLink, pk=link_id, owner=request.user)
        if ShortLink.objects.filter(owner=request.user).count() >= 5000:
            return api_error("You've reached the maximum number of links.", status=400)
        clone = link.duplicate()
        record_activity(
            request.user,
            "link_created",
            f"Duplicated /{link.alias}/",
            f"New link: /{clone.alias}/",
            f"/links/{clone.alias}/",
        )
        dispatch_event(request.user, "link.created", link_payload(clone))
        return api_success(
            LinkSerializer(clone, context={"request": request}).data,
            status=201,
            message="Link duplicated.",
        )


class AliasAvailabilityAPI(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        alias = (request.query_params.get("alias") or "").strip()
        limit = check_rate_limit("alias_check", f"ip:{client_ip(request)}", 120)
        if not limit.allowed:
            return api_error("Too many availability checks. Please slow down.", status=429)

        error = validate_alias(alias)
        if error:
            return api_success({"available": False, "message": error, "alias": alias})
        taken = ShortLink.objects.filter(alias__iexact=alias).exists()
        if taken:
            return api_success(
                {"available": False, "message": "This alias is already taken. Try another one.", "alias": alias}
            )
        return api_success({"available": True, "message": "That alias is available.", "alias": alias})
