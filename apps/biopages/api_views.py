"""Link-in-bio editor API."""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.core.errors import api_error, api_success
from apps.core.utils import UrlError, normalize_url, record_activity

from .models import BioLink, BioPage

MAX_LINKS = 50


def _page_for(user) -> BioPage:
    page, _ = BioPage.objects.get_or_create(
        owner=user, defaults={"title": user.display_name, "bio": ""}
    )
    return page


def _serialize_page(page: BioPage) -> dict:
    return {
        "id": page.pk,
        "title": page.title,
        "bio": page.bio,
        "theme": page.theme,
        "button_style": page.button_style,
        "is_published": page.is_published,
        "show_branding": page.show_branding,
        "public_path": page.public_path,
        "username": page.owner.username,
        "links": [_serialize_link(link) for link in page.links.all()],
    }


def _serialize_link(link: BioLink) -> dict:
    return {
        "id": link.pk,
        "label": link.label,
        "url": link.url,
        "position": link.position,
        "is_active": link.is_active,
        "clicks": link.clicks,
    }


class BioPageAPI(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        page = _page_for(request.user)
        return api_success(_serialize_page(page))

    def patch(self, request):
        page = _page_for(request.user)
        data = request.data

        if "theme" in data:
            if data["theme"] not in dict(BioPage.THEMES):
                return api_error(
                    "Choose one of the available themes.",
                    errors={"theme": ["Unknown theme."]},
                )
            page.theme = data["theme"]
        if "button_style" in data:
            if data["button_style"] not in dict(BioPage.BUTTON_STYLES):
                return api_error(
                    "Choose a valid button style.",
                    errors={"button_style": ["Unknown style."]},
                )
            page.button_style = data["button_style"]
        if "title" in data:
            page.title = (data.get("title") or "").strip()[:80]
        if "bio" in data:
            page.bio = (data.get("bio") or "").strip()[:280]
        if "is_published" in data:
            page.is_published = bool(data.get("is_published"))
        if "show_branding" in data:
            page.show_branding = bool(data.get("show_branding"))

        page.save()
        record_activity(
            request.user, "bio_updated", "Bio page updated", page.public_path, "/bio/"
        )
        return api_success(_serialize_page(page), message="Bio page saved.")


class BioLinksAPI(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        page = _page_for(request.user)
        if page.links.count() >= MAX_LINKS:
            return api_error(f"You can add up to {MAX_LINKS} links.", status=400)

        label = (request.data.get("label") or "").strip()
        raw_url = request.data.get("url") or ""
        if not label:
            return api_error("Give this link a label.", errors={"label": ["Required."]})
        try:
            url = normalize_url(raw_url)
        except UrlError as exc:
            return api_error(str(exc), errors={"url": [str(exc)]})

        position = (page.links.count() or 0) + 1
        link = BioLink.objects.create(page=page, label=label[:80], url=url, position=position)
        return api_success(_serialize_link(link), status=201, message="Link added.")


class BioLinkDetailAPI(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, link_id):
        link = get_object_or_404(BioLink, pk=link_id, page__owner=request.user)
        data = request.data
        if "label" in data:
            label = (data.get("label") or "").strip()
            if not label:
                return api_error("Give this link a label.", errors={"label": ["Required."]})
            link.label = label[:80]
        if "url" in data:
            try:
                link.url = normalize_url(data.get("url"))
            except UrlError as exc:
                return api_error(str(exc), errors={"url": [str(exc)]})
        if "is_active" in data:
            link.is_active = bool(data.get("is_active"))
        link.save()
        return api_success(_serialize_link(link), message="Link updated.")

    def delete(self, request, link_id):
        link = get_object_or_404(BioLink, pk=link_id, page__owner=request.user)
        link.delete()
        return api_success({"id": link_id}, message="Link removed.")


class BioReorderAPI(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        page = _page_for(request.user)
        order = request.data.get("order")
        if not isinstance(order, list):
            return api_error("Send the new order as a list of link ids.")
        owned = {link.pk: link for link in page.links.all()}
        position = 1
        for raw_id in order:
            try:
                link = owned.get(int(raw_id))
            except (TypeError, ValueError):
                continue
            if link is None:
                continue
            if link.position != position:
                link.position = position
                link.save(update_fields=["position", "updated_at"])
            position += 1
        page.updated_at = timezone.now()
        page.save(update_fields=["updated_at"])
        return api_success(_serialize_page(page), message="Order saved.")
