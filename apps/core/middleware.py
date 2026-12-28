from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

_RULES = [
    "default-src 'self'",
    "img-src 'self' data:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
]
CONTENT_SECURITY_POLICY = "; ".join([*_RULES, "frame-ancestors 'none'"])


def allow_own_frame(response: HttpResponse) -> HttpResponse:
    """Let a page of this site show this one inside a frame. Other sites still cannot."""
    response.headers["Content-Security-Policy"] = "; ".join([*_RULES, "frame-ancestors 'self'"])
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    return response


class ContentSecurityPolicyMiddleware:
    # Django includes this feature from version 6.0 only.
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        return response
