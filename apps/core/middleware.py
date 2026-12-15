"""Request middleware."""

from django.http import JsonResponse
from django.shortcuts import redirect


class GuestSessionMiddleware:
    """Expose a lazily-loaded guest session on every request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.guest_session = None
        return self.get_response(request)


# Pages an unverified signed-in user still needs: the verification flow,
# sign-out, static assets and the health probe.
VERIFICATION_EXEMPT_PREFIXES = (
    "/verify-email/",
    "/logout/",
    "/login/",
    "/static/",
    "/media/",
    "/healthz/",
    "/django-admin/",
)


class RequireVerifiedEmailMiddleware:
    """Keep signed-in but unverified accounts inside the OTP flow."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if (
            user is not None
            and user.is_authenticated
            and not user.email_verified
            and not user.is_staff
        ):
            path = request.path_info or "/"
            if not path.startswith(VERIFICATION_EXEMPT_PREFIXES):
                if path.startswith("/api/"):
                    return JsonResponse(
                        {
                            "success": False,
                            "message": "Verify your email address to continue.",
                            "errors": {},
                        },
                        status=403,
                    )
                return redirect("accounts:verify_otp")
        return self.get_response(request)
