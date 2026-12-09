from django.db.models import Count, Sum
from rest_framework import serializers

from .models import Folder

HEX = "#8067FF"


class FolderSerializer(serializers.ModelSerializer):
    link_count = serializers.SerializerMethodField()
    clicks = serializers.SerializerMethodField()

    class Meta:
        model = Folder
        fields = ("id", "name", "color", "link_count", "clicks", "created_at")
        read_only_fields = ("id", "created_at", "link_count", "clicks")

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
            raise serializers.ValidationError("Give this folder a name.")
        if len(value) > 80:
            raise serializers.ValidationError("Folder names can be up to 80 characters.")
        user = self.context["request"].user
        qs = Folder.objects.filter(owner=user, name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("You already have a folder with that name.")
        return value

    def validate_color(self, value):
        value = (value or HEX).strip()
        if not (len(value) == 7 and value.startswith("#")):
            raise serializers.ValidationError("Pick a colour in #RRGGBB format.")
        return value.upper()
