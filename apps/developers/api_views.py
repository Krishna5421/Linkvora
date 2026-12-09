"""API key and webhook management endpoints."""

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.core.errors import api_error, api_success
from apps.core.ratelimit import check_rate_limit
from apps.core.utils import log_audit, record_activity
from apps.notifications.helpers import notify

from .authentication import generate_api_key
from .models import APIKey, Webhook, WebhookDelivery
from .serializers import APIKeySerializer, WebhookDeliverySerializer, WebhookSerializer
from .services import EVENTS, deliver, new_secret, retry_delivery, sample_payload


class APIKeyListCreateAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        keys = APIKey.objects.filter(user=request.user)
        return api_success(
            {
                "items": APIKeySerializer(keys, many=True).data,
                "events": EVENTS,
                "max_keys": 10,
            }
        )

    def post(self, request):
        name = (request.data.get("name") or "").strip()
        if not name:
            return api_error(
                "Give this key a name so you can recognise it later.",
                errors={"name": ["Required."]},
            )
        if APIKey.objects.filter(user=request.user, is_active=True).count() >= 10:
            return api_error("You've reached the limit of 10 active API keys. Revoke one first.", status=400)

        raw, prefix, hashed = generate_api_key()
        key = APIKey.objects.create(
            user=request.user, name=name[:60], prefix=prefix, hashed_key=hashed
        )
        record_activity(
            request.user,
            "api_key_created",
            "API key created",
            f"{key.name} ({key.prefix}…)",
            "/developers/keys/",
        )
        notify(
            request.user,
            "api_key",
            "New API key created",
            f"“{key.name}” can now access your Linkvora workspace.",
            "/developers/keys/",
        )
        log_audit(request.user, "api_key.created", key, key.name, request)
        return api_success(
            {"key": APIKeySerializer(key).data, "raw_key": raw},
            status=201,
            message="Copy this key now — it won't be shown again.",
        )


class APIKeyDetailAPI(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, key_id):
        key = get_object_or_404(APIKey, pk=key_id, user=request.user)
        key.is_active = False
        key.revoked_at = timezone.now()
        key.save(update_fields=["is_active", "revoked_at"])
        log_audit(request.user, "api_key.revoked", key, key.name, request)
        return api_success({"id": key.pk}, message="API key revoked.")


class WebhookListCreateAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        hooks = Webhook.objects.filter(user=request.user)
        return api_success(
            {"items": WebhookSerializer(hooks, many=True).data, "events": EVENTS}
        )

    def post(self, request):
        if Webhook.objects.filter(user=request.user).count() >= 10:
            return api_error("You can create up to 10 webhooks.", status=400)
        serializer = WebhookSerializer(data=request.data)
        if not serializer.is_valid():
            first = next(iter(serializer.errors.values()))[0]
            return api_error(str(first), errors=serializer.errors)
        hook = serializer.save(user=request.user, secret=new_secret())
        log_audit(request.user, "webhook.created", hook, hook.url, request)
        data = WebhookSerializer(hook).data
        data["secret"] = hook.secret
        return api_success(data, status=201, message="Webhook created.")


class WebhookDetailAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, webhook_id):
        hook = get_object_or_404(Webhook, pk=webhook_id, user=request.user)
        deliveries = hook.deliveries.all()[:25]
        data = WebhookSerializer(hook).data
        data["secret"] = hook.secret
        data["deliveries"] = WebhookDeliverySerializer(deliveries, many=True).data
        return api_success(data)

    def patch(self, request, webhook_id):
        hook = get_object_or_404(Webhook, pk=webhook_id, user=request.user)
        serializer = WebhookSerializer(hook, data=request.data, partial=True)
        if not serializer.is_valid():
            first = next(iter(serializer.errors.values()))[0]
            return api_error(str(first), errors=serializer.errors)
        serializer.save()
        log_audit(request.user, "webhook.updated", hook, hook.url, request)
        return api_success(WebhookSerializer(hook).data, message="Webhook updated.")

    def delete(self, request, webhook_id):
        hook = get_object_or_404(Webhook, pk=webhook_id, user=request.user)
        hook.delete()
        log_audit(request.user, "webhook.deleted", None, f"webhook {webhook_id}", request)
        return api_success({"id": webhook_id}, message="Webhook deleted.")


class WebhookTestAPI(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, webhook_id):
        hook = get_object_or_404(Webhook, pk=webhook_id, user=request.user)
        limit = check_rate_limit("webhook_test", f"user:{request.user.pk}", 20)
        if not limit.allowed:
            return api_error("Too many test deliveries. Try again later.", status=429)
        delivery = deliver(hook, "link.created", sample_payload())
        return api_success(
            WebhookDeliverySerializer(delivery).data,
            message="Test event sent." if delivery.success else "The test delivery failed — check the response.",
        )


class WebhookDeliveriesAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, webhook_id):
        hook = get_object_or_404(Webhook, pk=webhook_id, user=request.user)
        return api_success(
            {"items": WebhookDeliverySerializer(hook.deliveries.all()[:50], many=True).data}
        )


class WebhookRetryAPI(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, delivery_id):
        delivery = get_object_or_404(
            WebhookDelivery.objects.select_related("webhook"),
            pk=delivery_id,
            webhook__user=request.user,
        )
        limit = check_rate_limit("webhook_retry", f"user:{request.user.pk}", 30)
        if not limit.allowed:
            return api_error("Too many retries. Please wait a moment.", status=429)
        result = retry_delivery(delivery)
        return api_success(
            WebhookDeliverySerializer(result).data,
            message="Delivered." if result.success else "Retry failed — the endpoint still isn't responding.",
        )
