"""Count attempts in Redis, without storing the identity in clear."""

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
    _count(limit, identity)


def take_turn(limit: RateLimit, identity: str, amount: int = 1) -> bool:
    """Count this request and say whether it is within the limit, in one step.

    A page that shows several answers counts for that `amount`.
    """
    return _count(limit, identity, amount) <= limit.max_attempts


def _count(limit: RateLimit, identity: str, amount: int = 1) -> int:
    key = _key(limit, identity)
    if cache.add(key, amount, limit.window_seconds):
        return amount
    try:
        return int(cache.incr(key, amount))
    except ValueError:
        # The window ended between the two commands, so a new one starts.
        cache.set(key, amount, limit.window_seconds)
        return amount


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
