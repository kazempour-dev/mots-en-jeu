"""The numbers and decisions of the community, without Django."""

from datetime import datetime, timedelta
from urllib.parse import urlsplit

LICENCE = "CC BY-SA 4.0"
FIRST_WEEK = timedelta(days=7)
# Somebody else than the author of the correction must agree, twice.
VOTES_TO_APPLY = 2
REPORTS_TO_HIDE = 2
OBJECTIONS_TO_CONTEST = 3
# Somebody whose reports were refused this often still informs the administrators, but no
# longer hides anything.
REFUSED_REPORTS_TO_IGNORE = 3

MAX_TITLE = 120
MIN_RESOURCE = 30
MAX_RESOURCE = 3000
MAX_REASON = 300
MAX_COMMENT = 1000
MAX_LINK = 300


def daily_limit(joined_at: datetime, now: datetime, *, first_week: int, afterwards: int) -> int:
    return first_week if now - joined_at < FIRST_WEEK else afterwards


def may_vote(joined_at: datetime, now: datetime) -> bool:
    """A new account cannot decide, so that opening several accounts takes a week."""
    return now - joined_at >= FIRST_WEEK


def is_contested(wrong_answer_objections: int) -> bool:
    return wrong_answer_objections >= OBJECTIONS_TO_CONTEST


def host_of(link: str) -> str:
    return urlsplit(link).hostname or ""


def link_problem(link: str, allowed_sites: list[str]) -> str | None:
    """Accept only a plain HTTPS address of a site of the list. Nothing is opened."""
    refused = "Ce site n'est pas sur la liste des sites autorisés."
    if len(link) > MAX_LINK or not link.isascii() or not link.isprintable() or "\\" in link:
        return "Cette adresse n'est pas valable."
    try:
        parts = urlsplit(link)
        port = parts.port
    except ValueError:
        return "Cette adresse n'est pas valable."
    if parts.scheme != "https":
        return "L'adresse doit commencer par « https:// »."
    if not parts.hostname or parts.username is not None or parts.password is not None or port:
        return "Cette adresse n'est pas valable."
    host = parts.hostname
    if not any(host == site or host.endswith(f".{site}") for site in allowed_sites):
        return refused
    return None
