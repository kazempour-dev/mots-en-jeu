"""Addresses that disappear after some minutes. The list is local, so no address leaves the site.

Source of the list: github.com/disposable-email-domains/disposable-email-domains, under CC0.
"""

from functools import lru_cache
from pathlib import Path

LIST = Path(__file__).resolve().parent.parent / "data" / "disposable_domains.txt"


def is_disposable(email: str) -> bool:
    """Also refuse the subdomains of a listed domain."""
    parts = email.rpartition("@")[2].lower().rstrip(".").split(".")
    return any(".".join(parts[start:]) in _domains() for start in range(len(parts) - 1))


@lru_cache(maxsize=1)
def _domains() -> frozenset[str]:
    return frozenset(LIST.read_text(encoding="ascii").split())
