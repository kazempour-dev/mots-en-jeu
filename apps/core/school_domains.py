"""The address of a school proves that somebody teaches there, if only teachers have one."""

from collections.abc import Iterable

# Everybody can open an address there.
PUBLIC_SERVICES = frozenset(
    [
        "gmail.com",
        "googlemail.com",
        "outlook.com",
        "outlook.fr",
        "hotmail.com",
        "hotmail.fr",
        "hotmail.ch",
        "live.com",
        "live.fr",
        "msn.com",
        "yahoo.com",
        "yahoo.fr",
        "ymail.com",
        "icloud.com",
        "me.com",
        "mac.com",
        "gmx.ch",
        "gmx.net",
        "gmx.com",
        "gmx.fr",
        "bluewin.ch",
        "sunrise.ch",
        "hispeed.ch",
        "proton.me",
        "protonmail.com",
        "protonmail.ch",
        "pm.me",
        "tutanota.com",
        "aol.com",
        "laposte.net",
        "orange.fr",
        "free.fr",
        "sfr.fr",
        "wanadoo.fr",
        "mail.com",
        "zoho.com",
        "yandex.com",
        "ik.me",
        "infomaniak.com",
        "etik.com",
    ]
)


def domain_of(email: str) -> str:
    """What follows the last "@": a quoted name before it may contain another one."""
    _, sign, domain = email.rpartition("@")
    return domain.strip().lower() if sign else ""


def is_listed(email: str, domains: Iterable[str]) -> bool:
    """The exact domain only. A subdomain may belong to the students."""
    listed = {domain.strip().lower() for domain in domains if domain.strip()}
    return domain_of(email) in listed
