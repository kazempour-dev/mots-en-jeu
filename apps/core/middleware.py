from collections.abc import Callable
from typing import Any

from django.core.exceptions import BadRequest, PermissionDenied
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect

from apps.core.permissions import Access, current_user, is_allowed
from apps.core.public_pages import indexed_addresses

_RULES = [
    "default-src 'self'",
    "img-src 'self' data:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
]
CONTENT_SECURITY_POLICY = "; ".join([*_RULES, "frame-ancestors 'none'"])

# No page needs the camera, microphone, location, or other powerful features, so the browser
# refuses them to every frame, this site's own included.
PERMISSIONS_POLICY = ", ".join(
    f"{feature}=()"
    for feature in (
        "accelerometer",
        "camera",
        "geolocation",
        "gyroscope",
        "magnetometer",
        "microphone",
        "payment",
        "usb",
    )
)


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
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        return response


class SearchEngineMiddleware:
    """Keep every page out of search engines, except the few of `indexed_addresses`.

    A `robots.txt` is not enough: a forbidden page still appears when another site links to it.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        # An address with options shows a part of a page that is already there.
        if request.GET or request.path not in indexed_addresses():
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response


class NullCharacterMiddleware:
    """Refuse the null character, which PostgreSQL cannot store and no keyboard can type."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        return self.get_response(request)

    def process_view(
        self, request: HttpRequest, view: Callable[..., HttpResponse], args: Any, kwargs: Any
    ) -> None:
        sent = [request.path, *(value for _, values in request.GET.lists() for value in values)]
        sent += [value for _, values in request.POST.lists() for value in values]
        if any("\0" in str(value) for value in sent):
            raise BadRequest


class AccessMiddleware:
    """Close every page that does not say who may open it.

    Runs after Django's `LoginRequiredMiddleware`, so the visitor is signed in here unless the
    page is public.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        return self.get_response(request)

    def process_view(
        self, request: HttpRequest, view: Callable[..., HttpResponse], args: Any, kwargs: Any
    ) -> HttpResponse | None:
        if not getattr(view, "login_required", True):
            return None
        user = current_user(request)
        if not user.has_passed_two_steps(request.session):
            if getattr(view, "before_two_steps", False):
                return None
            # The session is older than the two-step login, or the setup is not finished.
            return redirect("accounts:two_step_setup")
        match = request.resolver_match
        is_technical = match is not None and match.namespace == "admin"
        access = Access.ADMIN if is_technical else getattr(view, "access", None)
        if not is_allowed(user, access):
            raise PermissionDenied
        return None
