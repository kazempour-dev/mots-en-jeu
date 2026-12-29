"""Browsers that skip the second step for 30 days. The owner of the account can remove them."""

from datetime import timedelta

from django.conf import settings
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac

from apps.accounts.domain.browser_names import describe_browser
from apps.accounts.models import TrustedDevice, User
from apps.accounts.tokens import generate_token

COOKIE = "trusted_device"
LIFETIME = timedelta(days=30)
# Colleagues may share one computer.
MAX_ACCOUNTS = 5


def may_trust_devices(user: User) -> bool:
    """An administrator gives a code at every login."""
    return not user.is_admin


def trust_device(request: HttpRequest, response: HttpResponse, user: User) -> None:
    token = generate_token()
    now = timezone.now()
    TrustedDevice.objects.create(
        user=user,
        token_hash=_hash(user, token),
        name=describe_browser(request.headers.get("User-Agent", "")),
        used_at=now,
        expires_at=now + LIFETIME,
    )
    response.set_cookie(
        COOKIE,
        ".".join([token, *_read(request)][:MAX_ACCOUNTS]),
        max_age=LIFETIME,
        path=reverse("accounts:login"),
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
        samesite="Lax",
    )


def is_trusted_device(request: HttpRequest, user: User) -> bool:
    if not may_trust_devices(user):
        return False
    hashes = [_hash(user, token) for token in _read(request)]
    return list_devices(user).filter(token_hash__in=hashes).update(used_at=timezone.now()) > 0


def list_devices(user: User) -> QuerySet[TrustedDevice]:
    return TrustedDevice.objects.filter(user=user, expires_at__gt=timezone.now())


def remove_devices(user: User, device_id: int | None = None) -> None:
    """Forget one browser, or all of them."""
    devices = TrustedDevice.objects.filter(user=user)
    if device_id is not None:
        devices = devices.filter(pk=device_id)
    devices.delete()


def _hash(user: User, token: str) -> str:
    # A new password makes every device unknown again.
    return salted_hmac(
        "apps.accounts.devices", f"{user.pk}|{user.password}|{token}", algorithm="sha256"
    ).hexdigest()


def _read(request: HttpRequest) -> list[str]:
    return [part for part in request.COOKIES.get(COOKIE, "").split(".") if part][:MAX_ACCOUNTS]
