"""Count failed attempts in Redis, without storing the identity in clear."""

from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest
from django.utils.crypto import salted_hmac


@dataclass(frozen=True)
class RateLimit:
    name: str
    max_attempts: int
    window_seconds: int


def is_exceeded(limit: RateLimit, identity: str) -> bool:
    attempts: int = cache.get(_key(limit, identity), 0)
    return attempts >= limit.max_attempts


def record_attempt(limit: RateLimit, identity: str) -> None:
    key = _key(limit, identity)
    if cache.add(key, 1, limit.window_seconds):
        return
    try:
        cache.incr(key)
    except ValueError:
        # The window ended between the two commands, so a new one starts.
        cache.set(key, 1, limit.window_seconds)


def client_address(request: HttpRequest) -> str:
    """Return the address seen by the outermost proxy that we control."""
    proxies = settings.TRUSTED_PROXY_COUNT
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")
    if proxies and len(forwarded) >= proxies:
        return forwarded[-proxies].strip()
    return str(request.META["REMOTE_ADDR"])


def _key(limit: RateLimit, identity: str) -> str:
    digest = salted_hmac("apps.core.ratelimit", identity, algorithm="sha256").hexdigest()
    return f"ratelimit:{limit.name}:{digest}"
