"""Recognise the browsers that already signed in, with a signed cookie only."""

from django.conf import settings
from django.core import signing
from django.http import HttpRequest, HttpResponse
from django.urls import reverse
from django.utils.crypto import salted_hmac

from apps.accounts.models import User

COOKIE = "known_browser"
COOKIE_AGE = 180 * 24 * 60 * 60
# Colleagues may share one computer.
MAX_ACCOUNTS = 5
_SALT = "apps.accounts.browsers"


def is_known_browser(request: HttpRequest, user: User) -> bool:
    return _mark(user) in _read(request)


def remember_browser(request: HttpRequest, response: HttpResponse, user: User) -> None:
    mark = _mark(user)
    marks = [mark, *(other for other in _read(request) if other != mark)][:MAX_ACCOUNTS]
    response.set_cookie(
        COOKIE,
        signing.dumps(marks, salt=_SALT),
        max_age=COOKIE_AGE,
        path=reverse("accounts:login"),
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
        samesite="Lax",
    )


def _mark(user: User) -> str:
    # A new password makes every browser unknown again.
    return salted_hmac(_SALT, f"{user.pk}|{user.password}", algorithm="sha256").hexdigest()[:32]


def _read(request: HttpRequest) -> list[str]:
    try:
        marks: list[str] = signing.loads(
            request.COOKIES.get(COOKIE, ""), salt=_SALT, max_age=COOKIE_AGE
        )
    except signing.BadSignature:
        return []
    return marks
