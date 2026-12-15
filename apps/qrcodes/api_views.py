"""QR code API: generate, preview, customise, list and delete."""

from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from apps.core.errors import api_error, api_success
from apps.core.guests import get_guest_session
from apps.core.ratelimit import check_rate_limit
from apps.core.utils import absolute_short_url, client_ip, normalize_url, record_activity, UrlError
from apps.links.models import ShortLink

from .models import QRCode
from .services import QRError, normalize_qr_target, qr_data_uri, qr_png_bytes, qr_svg_bytes

MAX_GUEST_QRS = 25


def _serialize(request, qr: QRCode) -> dict:
    return {
        "id": qr.pk,
        "name": qr.name,
        "target_url": normalize_qr_target(qr.target_url),
        "fg_color": qr.fg_color,
        "bg_color": qr.bg_color,
        "size": qr.size,
        "error_correction": qr.error_correction,
        "created_at": qr.created_at.isoformat(),
        "link_alias": qr.link.alias if qr.link_id else None,
        "image_url": f"/qr/{qr.pk}/image.png",
        "png_url": f"/qr/{qr.pk}/download/?format=png",
        "svg_url": f"/qr/{qr.pk}/download/?format=svg",
    }


def _can_access(request, qr: QRCode) -> bool:
    if qr.owner_id:
        return bool(request.user.is_authenticated and qr.owner_id == request.user.pk)
    guest = get_guest_session(request, create=False)
    return bool(guest and qr.guest_session_id == guest.pk)


class QRListCreateAPI(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if request.user.is_authenticated:
            items = QRCode.objects.filter(owner=request.user)
        else:
            guest = get_guest_session(request, create=False)
            items = QRCode.objects.filter(guest_session=guest) if guest else QRCode.objects.none()
        return api_success({"items": [_serialize(request, qr) for qr in items[:100]]})

    def post(self, request):
        limit = check_rate_limit("qr_create", f"ip:{client_ip(request)}", 60)
        if not limit.allowed:
            return api_error("You're generating QR codes very quickly. Please wait a moment.", status=429)

        data = request.data
        link_id = data.get("link_id")
        raw_url = data.get("url")
        link = None

        if link_id:
            if request.user.is_authenticated:
                link = ShortLink.objects.filter(pk=link_id, owner=request.user).first()
            else:
                guest = get_guest_session(request, create=False)
                link = (
                    ShortLink.objects.filter(pk=link_id, guest_session=guest).first()
                    if guest
                    else None
                )
            if link is None:
                return api_error("We couldn't find that link.", status=404)
            target = absolute_short_url(request, link.alias)
        else:
            try:
                target = normalize_url(raw_url)
            except UrlError as exc:
                return api_error(str(exc), errors={"url": [str(exc)]})
        target = normalize_qr_target(target)

        name = (data.get("name") or "QR code").strip()[:120] or "QR code"
        fg = data.get("fg_color") or "#080D19"
        bg = data.get("bg_color") or "#FFFFFF"
        size = data.get("size") or 360
        ecc = (data.get("error_correction") or "M").upper()

        if request.user.is_authenticated:
            owner, guest_session = request.user, None
            if QRCode.objects.filter(owner=request.user).count() >= 500:
                return api_error("You've reached the saved QR code limit.", status=400)
        else:
            guest_session = get_guest_session(request, create=True)
            owner = None
            if QRCode.objects.filter(guest_session=guest_session).count() >= MAX_GUEST_QRS:
                return api_error(
                    "You've generated a lot of QR codes in this browser. Create a free account to keep more.",
                    status=400,
                )

        qr = QRCode(
            owner=owner,
            guest_session=guest_session,
            link=link,
            name=name,
            target_url=target,
            fg_color=str(fg)[:7],
            bg_color=str(bg)[:7],
            size=int(size) if str(size).isdigit() else 360,
            error_correction=ecc if ecc in {"L", "M", "Q", "H"} else "M",
        )
        try:
            qr_png_bytes(qr.target_url, qr.fg_color, qr.bg_color, qr.size, qr.error_correction)
        except QRError as exc:
            return api_error(str(exc), status=400)
        qr.save()

        if owner:
            record_activity(owner, "qr_created", f"QR code “{qr.name}”", qr.target_url, "/qr/")
        return api_success(_serialize(request, qr), status=201, message="QR code ready.")


class QRDetailAPI(APIView):
    permission_classes = [AllowAny]

    def patch(self, request, qr_id):
        qr = get_object_or_404(QRCode, pk=qr_id)
        if not _can_access(request, qr):
            return api_error("We couldn't find that QR code.", status=404)
        name = (request.data.get("name") or "").strip()
        if not name:
            return api_error("Give your QR code a name.", errors={"name": ["Required."]})
        qr.name = name[:120]
        qr.save(update_fields=["name", "updated_at"])
        return api_success(_serialize(request, qr), message="QR code renamed.")

    def delete(self, request, qr_id):
        qr = get_object_or_404(QRCode, pk=qr_id)
        if not _can_access(request, qr):
            return api_error("We couldn't find that QR code.", status=404)
        qr.delete()
        return api_success({"id": qr_id}, message="QR code deleted.")


class QRPreviewAPI(APIView):
    """Stateless preview used by the landing tools page and customiser."""

    permission_classes = [AllowAny]

    def post(self, request):
        limit = check_rate_limit("qr_preview", f"ip:{client_ip(request)}", 120)
        if not limit.allowed:
            return api_error("Too many previews. Please wait a moment.", status=429)
        data = request.data
        raw = data.get("url") or ""
        try:
            target = normalize_qr_target(normalize_url(raw))
        except UrlError as exc:
            return api_error(str(exc), errors={"url": [str(exc)]})
        try:
            uri = qr_data_uri(
                target,
                data.get("fg_color") or "#080D19",
                data.get("bg_color") or "#FFFFFF",
                int(data.get("size") or 320),
                (data.get("error_correction") or "M").upper(),
            )
        except QRError as exc:
            return api_error(str(exc))
        return api_success({"data_uri": uri, "target_url": target})


def qr_image(request, qr_id):
    qr = get_object_or_404(QRCode, pk=qr_id)
    if not _can_access(request, qr):
        return HttpResponse(status=404)
    fmt = request.GET.get("format", "png").lower()
    target = normalize_qr_target(qr.target_url)
    try:
        if fmt == "svg":
            payload = qr_svg_bytes(target, qr.fg_color, qr.bg_color, qr.size, qr.error_correction)
            content_type = "image/svg+xml"
        else:
            payload = qr_png_bytes(target, qr.fg_color, qr.bg_color, qr.size, qr.error_correction)
            content_type = "image/png"
    except QRError:
        return HttpResponse(status=404)
    response = HttpResponse(payload, content_type=content_type)
    response["Cache-Control"] = "private, max-age=3600"
    return response


def qr_download(request, qr_id):
    qr = get_object_or_404(QRCode, pk=qr_id)
    if not _can_access(request, qr):
        return HttpResponse(status=404)
    fmt = request.GET.get("format", "png").lower()
    target = normalize_qr_target(qr.target_url)
    try:
        if fmt == "svg":
            payload = qr_svg_bytes(target, qr.fg_color, qr.bg_color, qr.size, qr.error_correction)
            content_type, extension = "image/svg+xml", "svg"
        else:
            payload = qr_png_bytes(target, qr.fg_color, qr.bg_color, qr.size, qr.error_correction)
            content_type, extension = "image/png", "png"
    except QRError:
        return HttpResponse(status=404)
    safe_name = "".join(ch for ch in qr.name if ch.isalnum() or ch in "-_ ").strip() or "linkvora-qr"
    response = HttpResponse(payload, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{safe_name}.{extension}"'
    response["Cache-Control"] = "private, max-age=3600"
    return response
