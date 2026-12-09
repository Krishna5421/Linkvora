from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.core.errors import api_error, api_success
from apps.core.utils import record_activity
from apps.links.models import ShortLink

from .models import Folder
from .serializers import FolderSerializer


def _folder_qs(user):
    return Folder.objects.filter(owner=user).annotate(
        link_count=Count("links", distinct=True),
        clicks=Sum("links__clicks_count"),
    )


class FolderListCreateAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        folders = _folder_qs(request.user)
        return api_success(
            {
                "items": FolderSerializer(folders, many=True, context={"request": request}).data,
                "unfiled": ShortLink.objects.filter(owner=request.user, folder__isnull=True).count(),
            }
        )

    def post(self, request):
        if Folder.objects.filter(owner=request.user).count() >= 100:
            return api_error("You've reached the folder limit.", status=400)
        serializer = FolderSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            first = next(iter(serializer.errors.values()))[0]
            return api_error(str(first), errors=serializer.errors)
        folder = serializer.save(owner=request.user)
        record_activity(
            request.user, "folder_created", f"Folder “{folder.name}”", "", "/folders/"
        )
        return api_success(
            FolderSerializer(folder, context={"request": request}).data,
            status=201,
            message="Folder created.",
        )


class FolderDetailAPI(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, folder_id):
        folder = get_object_or_404(Folder, pk=folder_id, owner=request.user)
        serializer = FolderSerializer(
            folder, data=request.data, partial=True, context={"request": request}
        )
        if not serializer.is_valid():
            first = next(iter(serializer.errors.values()))[0]
            return api_error(str(first), errors=serializer.errors)
        serializer.save()
        return api_success(
            FolderSerializer(folder, context={"request": request}).data, message="Folder updated."
        )

    def delete(self, request, folder_id):
        folder = get_object_or_404(Folder, pk=folder_id, owner=request.user)
        moved = ShortLink.objects.filter(folder=folder).update(folder=None)
        name = folder.name
        folder.delete()
        return api_success(
            {"moved_links": moved},
            message=f"Folder deleted. {moved} link{'s' if moved != 1 else ''} kept and moved to Unfiled.",
        )
