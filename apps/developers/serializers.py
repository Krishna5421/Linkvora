from django.utils import timezone
from rest_framework import serializers

from .models import APIKey, Webhook, WebhookDelivery
from .services import EVENTS, validate_webhook_url


class APIKeySerializer(serializers.ModelSerializer):
    class Meta:
        model = APIKey
        fields = ("id", "name", "prefix", "is_active", "request_count", "last_used_at", "created_at")
        read_only_fields = fields


class WebhookSerializer(serializers.ModelSerializer):
    class Meta:
        model = Webhook
        fields = (
            "id",
            "name",
            "url",
            "events",
            "is_active",
            "failure_count",
            "last_triggered_at",
            "created_at",
        )
        read_only_fields = ("id", "failure_count", "last_triggered_at", "created_at")

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("Give this webhook a name.")
        return value[:80]

    def validate_url(self, value):
        ok, error = validate_webhook_url(value)
        if not ok:
            raise serializers.ValidationError(error)
        return value

    def validate_events(self, value):
        if not isinstance(value, list) or not value:
            raise serializers.ValidationError("Choose at least one event.")
        invalid = [event for event in value if event not in EVENTS]
        if invalid:
            raise serializers.ValidationError("One of those events isn't supported.")
        return value


class WebhookDeliverySerializer(serializers.ModelSerializer):
    class Meta:
        model = WebhookDelivery
        fields = (
            "id",
            "event",
            "status_code",
            "success",
            "response_snippet",
            "error",
            "attempt",
            "created_at",
        )
        read_only_fields = fields
