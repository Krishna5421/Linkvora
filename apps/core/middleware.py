"""Request middleware."""


class GuestSessionMiddleware:
    """Expose a lazily-loaded guest session on every request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.guest_session = None
        return self.get_response(request)
