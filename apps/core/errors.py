"""Consistent JSON error envelopes and DRF exception handling."""

import logging

from django.core.exceptions import PermissionDenied
from django.http import Http404, JsonResponse
from rest_framework import exceptions as drf_exceptions
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("linkvora")

GENERIC_MESSAGES = {
    400: "We couldn't process that request. Please check the details and try again.",
    401: "Please sign in to access this feature.",
    403: "You don't have permission to do that.",
    404: "We couldn't find what you were looking for.",
    405: "That request method isn't allowed here.",
    409: "That action conflicts with the current state. Please refresh and try again.",
    410: "This resource is no longer available.",
    429: "You're making requests too quickly. Please wait a moment and try again.",
    500: "Something went wrong on our side. Please try again shortly.",
}


def api_success(data=None, *, status: int = 200, message: str | None = None, request=None, headers=None):
    payload = {"success": True, "data": data}
    if message:
        payload["message"] = message
    response = JsonResponse(payload, status=status, safe=False)
    if request is not None:
        response["Cache-Control"] = "no-store"
    for key, value in (headers or {}).items():
        response[key] = value
    return response


def api_error(message: str, *, status: int = 400, errors: dict | None = None, code: str | None = None, headers=None):
    payload = {
        "success": False,
        "message": message,
        "errors": errors or {},
    }
    if code:
        payload["code"] = code
    response = JsonResponse(payload, status=status)
    response["Cache-Control"] = "no-store"
    for key, value in (headers or {}).items():
        response[key] = value
    return response


def _flatten_errors(detail) -> dict:
    """Normalise DRF error detail into {field: [messages]}."""
    if isinstance(detail, dict):
        out = {}
        for key, value in detail.items():
            if isinstance(value, (list, tuple)):
                out[str(key)] = [str(item) for item in value]
            elif isinstance(value, dict):
                nested = _flatten_errors(value)
                out[str(key)] = [msg for msgs in nested.values() for msg in msgs] or [str(value)]
            else:
                out[str(key)] = [str(value)]
        return out
    if isinstance(detail, (list, tuple)):
        return {"non_field_errors": [str(item) for item in detail]}
    return {"non_field_errors": [str(detail)]}


def api_exception_handler(exc, context):
    """DRF exception handler producing Linkvora's structured envelope."""
    response = drf_exception_handler(exc, context)
    view = context.get("view", None)

    if response is not None:
        detail = response.data
        if isinstance(exc, drf_exceptions.ValidationError):
            errors = _flatten_errors(detail)
            message = next(iter(errors.values()))[0] if errors else GENERIC_MESSAGES[400]
            payload = {"success": False, "message": message, "errors": errors, "code": "validation_error"}
        elif isinstance(exc, drf_exceptions.Throttled):
            payload = {
                "success": False,
                "message": GENERIC_MESSAGES[429],
                "errors": {},
                "code": "rate_limited",
            }
            response["Retry-After"] = str(int(getattr(exc, "wait", 60) or 60))
        else:
            status = response.status_code
            errors = _flatten_errors(detail)
            message = GENERIC_MESSAGES.get(status, "That action could not be completed.")
            if isinstance(detail, dict) and isinstance(detail.get("detail"), str):
                candidate = detail["detail"]
                if status < 500 and "Authentication credentials" not in candidate:
                    message = candidate
            payload = {
                "success": False,
                "message": message,
                "errors": errors,
                "code": getattr(exc, "default_code", "error"),
            }
        response.data = payload
        response["Cache-Control"] = "no-store"
        return response

    if isinstance(exc, Http404):
        return api_error(GENERIC_MESSAGES[404], status=404, code="not_found")
    if isinstance(exc, PermissionDenied):
        return api_error(GENERIC_MESSAGES[403], status=403, code="forbidden")

    logger.exception("Unhandled API error in %s", view.__class__.__name__ if view else "view")
    return api_error(GENERIC_MESSAGES[500], status=500, code="server_error")
