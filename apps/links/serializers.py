"""Validation and representation for short links."""

from django.contrib.auth.hashers import make_password
from django.utils import timezone
from rest_framework import serializers

from apps.campaigns.models import Campaign
from apps.core.utils import UrlError, absolute_short_url, normalize_url
from apps.folders.models import Folder

from .constants import validate_alias
from .models import ShortLink


class LinkCreateSerializer(serializers.Serializer):
    url = serializers.CharField(max_length=2000)
    alias = serializers.CharField(required=False, allow_blank=True, max_length=40)
    description = serializers.CharField(required=False, allow_blank=True, max_length=300)
    folder_id = serializers.IntegerField(required=False, allow_null=True)
    campaign_id = serializers.IntegerField(required=False, allow_null=True)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)
    password = serializers.CharField(required=False, allow_blank=True, max_length=128, write_only=True)

    def validate_url(self, value):
        try:
            self._normalized = normalize_url(value)
        except UrlError as exc:
            raise serializers.ValidationError(str(exc))
        return value

    def validate_alias(self, value):
        value = (value or "").strip()
        if not value:
            return ""
        error = validate_alias(value)
        if error:
            raise serializers.ValidationError(error)
        if ShortLink.objects.filter(alias__iexact=value).exists():
            raise serializers.ValidationError("This alias is already taken. Try another one.")
        return value

    def validate_expires_at(self, value):
        if value is not None and value <= timezone.now():
            raise serializers.ValidationError("Choose a date in the future, or leave it empty.")
        return value

    def validate_password(self, value):
        value = value or ""
        if value and len(value) < 4:
            raise serializers.ValidationError("Use at least 4 characters for the link password.")
        return value

    def validate(self, attrs):
        user = self.context.get("owner")
        folder_id = attrs.get("folder_id")
        campaign_id = attrs.get("campaign_id")
        self._folder = None
        self._campaign = None

        if folder_id:
            folder = Folder.objects.filter(pk=folder_id, owner=user).first() if user else None
            if folder is None:
                raise serializers.ValidationError({"folder_id": ["That folder doesn't exist."]})
            self._folder = folder

        if campaign_id:
            campaign = (
                Campaign.objects.filter(pk=campaign_id, owner=user).first() if user else None
            )
            if campaign is None:
                raise serializers.ValidationError({"campaign_id": ["That campaign doesn't exist."]})
            self._campaign = campaign

        if (folder_id or campaign_id) and not user:
            raise serializers.ValidationError(
                {"folder_id": ["Sign in to organise links into folders or campaigns."]}
            )
        return attrs

    def create(self, validated_data):
        context = self.context
        link = ShortLink(
            owner=context.get("owner"),
            guest_session=context.get("guest_session"),
            original_url=self._normalized,
            description=(validated_data.get("description") or "").strip(),
            folder=self._folder,
            campaign=self._campaign,
            expires_at=validated_data.get("expires_at"),
            source=context.get("source", "web"),
        )
        alias = validated_data.get("alias") or ""
        if alias:
            link.alias = alias
            link.is_custom_alias = True
        password = validated_data.get("password") or ""
        if password:
            link.set_password(password)
        link.save()
        return link


class LinkUpdateSerializer(serializers.Serializer):
    url = serializers.CharField(required=False, max_length=2000)
    alias = serializers.CharField(required=False, max_length=40)
    description = serializers.CharField(required=False, allow_blank=True, max_length=300)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)
    password = serializers.CharField(required=False, allow_blank=True, max_length=128, write_only=True)
    status = serializers.ChoiceField(required=False, choices=["active", "disabled"])
    folder_id = serializers.IntegerField(required=False, allow_null=True)
    campaign_id = serializers.IntegerField(required=False, allow_null=True)

    def validate_url(self, value):
        try:
            self._normalized = normalize_url(value)
        except UrlError as exc:
            raise serializers.ValidationError(str(exc))
        return value

    def validate_alias(self, value):
        value = (value or "").strip()
        error = validate_alias(value)
        if error:
            raise serializers.ValidationError(error)
        link = self.instance
        if ShortLink.objects.filter(alias__iexact=value).exclude(pk=link.pk).exists():
            raise serializers.ValidationError("This alias is already taken. Try another one.")
        return value

    def validate_expires_at(self, value):
        if value is not None and value <= timezone.now():
            raise serializers.ValidationError("Choose a date in the future, or clear the field to remove expiry.")
        return value

    def validate_password(self, value):
        value = value or ""
        if value and len(value) < 4:
            raise serializers.ValidationError("Use at least 4 characters for the link password.")
        return value

    def validate(self, attrs):
        user = self.context.get("owner")
        self._folder_marker = "folder_id" in attrs
        self._campaign_marker = "campaign_id" in attrs
        self._folder = None
        self._campaign = None

        folder_id = attrs.get("folder_id")
        campaign_id = attrs.get("campaign_id")
        if folder_id:
            folder = Folder.objects.filter(pk=folder_id, owner=user).first()
            if folder is None:
                raise serializers.ValidationError({"folder_id": ["That folder doesn't exist."]})
            self._folder = folder
        if campaign_id:
            campaign = Campaign.objects.filter(pk=campaign_id, owner=user).first()
            if campaign is None:
                raise serializers.ValidationError({"campaign_id": ["That campaign doesn't exist."]})
            self._campaign = campaign
        return attrs

    def update(self, instance, validated_data):
        old_alias = instance.alias
        if "url" in validated_data:
            instance.original_url = self._normalized
        if "alias" in validated_data:
            new_alias = (validated_data.get("alias") or "").strip()
            if new_alias and new_alias != instance.alias:
                instance.alias = new_alias
                instance.is_custom_alias = True
        if "description" in validated_data:
            instance.description = (validated_data.get("description") or "").strip()
        if "expires_at" in validated_data:
            instance.expires_at = validated_data.get("expires_at")
            instance.expiry_notified_at = None
        if "password" in validated_data:
            raw = validated_data.get("password") or ""
            instance.password_hash = make_password(raw) if raw else ""
        if "status" in validated_data:
            instance.status = validated_data["status"]
            if validated_data["status"] == ShortLink.STATUS_ACTIVE:
                instance.archived_at = None
        if self._folder_marker:
            instance.folder = self._folder
        if self._campaign_marker:
            instance.campaign = self._campaign
        instance.save()
        if instance.alias != old_alias:
            # Keep saved QR codes pointed at the current short-link route.
            from apps.qrcodes.models import QRCode

            QRCode.objects.filter(link=instance).update(target_url=instance.public_url)
        return instance


class LinkSerializer(serializers.ModelSerializer):
    short_url = serializers.SerializerMethodField()
    folder = serializers.SerializerMethodField()
    campaign = serializers.SerializerMethodField()
    effective_status = serializers.CharField(read_only=True)
    status_label = serializers.CharField(read_only=True)
    has_password = serializers.BooleanField(read_only=True)
    clicks = serializers.IntegerField(source="clicks_count", read_only=True)

    class Meta:
        model = ShortLink
        fields = (
            "id",
            "alias",
            "short_url",
            "original_url",
            "domain",
            "description",
            "folder",
            "campaign",
            "effective_status",
            "status",
            "status_label",
            "has_password",
            "is_custom_alias",
            "clicks",
            "last_clicked_at",
            "expires_at",
            "created_at",
            "updated_at",
            "archived_at",
        )

    def get_short_url(self, obj):
        request = self.context.get("request")
        return absolute_short_url(request, obj.alias)

    def get_folder(self, obj):
        if not obj.folder_id:
            return None
        return {"id": obj.folder_id, "name": obj.folder.name, "color": obj.folder.color}

    def get_campaign(self, obj):
        if not obj.campaign_id:
            return None
        return {"id": obj.campaign_id, "name": obj.campaign.name}
