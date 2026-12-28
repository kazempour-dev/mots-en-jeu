"""The six digits of an authenticator app (RFC 6238, with SHA-1 as every app expects)."""

import base64
import hashlib
import hmac
import secrets
from urllib.parse import quote, urlencode

PERIOD = 30
DIGITS = 6
# A phone may be late or early by one period.
TOLERANCE = 1
RECOVERY_CODE_COUNT = 10
# Without the characters that people confuse on paper.
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def generate_key() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(key: str, period: int) -> str:
    digest = hmac.new(base64.b32decode(key), period.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 15
    number = int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF
    return str(number % 10**DIGITS).zfill(DIGITS)


def find_period(key: str, code: str, *, now: float, after: int) -> int | None:
    """Return the period that this code belongs to, or None when it is wrong or already used."""
    current = int(now) // PERIOD
    for period in range(current - TOLERANCE, current + TOLERANCE + 1):
        is_right = hmac.compare_digest(code_at(key, period).encode(), code.encode())
        if is_right and period > after:
            return period
    return None


def setup_address(key: str, *, account: str, site: str) -> str:
    """The address inside the QR code that the app reads."""
    label = quote(f"{site}:{account}")
    return f"otpauth://totp/{label}?{urlencode({'secret': key, 'issuer': site})}"


def generate_recovery_code() -> str:
    """Sixteen characters in groups of four: impossible to guess, possible to copy by hand."""
    letters = "".join(secrets.choice(_ALPHABET) for _ in range(16))
    return "-".join(letters[start : start + 4] for start in range(0, 16, 4))


def clean_code(text: str) -> str:
    return "".join(text.lower().split())
