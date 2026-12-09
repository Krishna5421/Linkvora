"""Notification centre API."""

from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.core.errors import api_success

from .helpers import mark_all_read
from .models import Notification


def _serialize(notification: Notification) -> dict:
    return {
        "id": notification.pk,
        "kind": notification.kind,
        "kind_label": notification.get_kind_display(),
        "title": notification.title,
        "message": notification.message,
        "url": notification.url,
        "is_read": notification.is_read,
        "created_at": notification.created_at.isoformat(),
    }


class NotificationListAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = Notification.objects.filter(user=request.user)
        unread = queryset.filter(is_read=False).count()
        items = list(queryset[:40])
        return api_success(
            {"items": [_serialize(item) for item in items], "unread": unread}
        )


class NotificationReadAPI(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, notification_id):
        notification = get_object_or_404(Notification, pk=notification_id, user=request.user)
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=["is_read"])
        return api_success(_serialize(notification))


class NotificationReadAllAPI(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        count = mark_all_read(request.user)
        return api_success({"updated": count}, message="All notifications marked as read.")


class NotificationDeleteAPI(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, notification_id):
        notification = get_object_or_404(Notification, pk=notification_id, user=request.user)
        notification.delete()
        return api_success({"id": notification_id}, message="Notification deleted.")
