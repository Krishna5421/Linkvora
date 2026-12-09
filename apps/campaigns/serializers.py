from django.db.models import Count, Sum
from rest_framework import serializers

from .models import Campaign


class CampaignSerializer(serializers.ModelSerializer):
    link_count = serializers.SerializerMethodField()
    clicks = serializers.SerializerMethodField()
    is_live = serializers.BooleanField(read_only=True)

    class Meta:
        model = Campaign
        fields = (
            "id",
            "name",
            "description",
            "start_date",
            "end_date",
            "status",
            "link_count",
            "clicks",
            "is_live",
            "created_at",
        )
        read_only_fields = ("id", "created_at", "link_count", "clicks", "is_live")

    def get_link_count(self, obj):
        return getattr(obj, "link_count", obj.links.count())

    def get_clicks(self, obj):
        value = getattr(obj, "clicks", None)
        if value is None:
            value = obj.links.aggregate(total=Sum("clicks_count"))["total"]
        return value or 0

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("Give this campaign a name.")
        user = self.context["request"].user
        qs = Campaign.objects.filter(owner=user, name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("You already have a campaign with that name.")
        return value[:120]

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError(
                {"end_date": ["The end date must be after the start date."]}
            )
        return attrs
