"""Checks of what somebody writes for everybody to read. Pure Python, shared by several apps."""

import re
import unicodedata
from collections.abc import Callable, Iterable

_TAG = re.compile(r"</?[a-z!][^>]*>?", re.IGNORECASE)
_EMAIL = re.compile(
    r"[^\s@]+\s?(?:@|\(at\)|\[at\]|\barobase\b)\s?[^\s@]+\.[a-z]{2,}", re.IGNORECASE
)
# Nine digits or more, whatever separates them. Prices, years and hours are shorter.
_PHONE = re.compile(r"(?:\+\s?)?\d(?:[\s./()\-]{0,3}\d){8,}")
_ADDRESS = re.compile(
    r"\bhttps?:|\bwww\.|\b[a-z0-9-]+\.(?:com|ch|fr|org|net|io|me|info|be|ca|eu|app|gg|ly)\b",
    re.IGNORECASE,
)
_HANDLE = re.compile(r"(?<!\w)@\w{3,}")
# Joiners are part of ordinary writing: emojis, Persian and other scripts use them.
_ALLOWED_INVISIBLE = {"\u200c", "\u200d", "\u00ad"}


def contains_blocked_word(text: str, blocked_words: Iterable[str]) -> bool:
    # Whole words only: "Conrad" must not be refused because of a shorter word inside it.
    words = _letters(text)
    spelled_out = words.replace(" ", "")
    for blocked in map(_letters, blocked_words):
        if blocked and (f" {blocked} " in f" {words} " or blocked.replace(" ", "") == spelled_out):
            return True
    return False


def wording_problems(texts: Iterable[str], blocked_words: Iterable[str]) -> list[str]:
    """Say in French why these texts cannot be published. Empty when nothing is wrong."""
    # Checked one by one: two answers side by side must not look like a phone number.
    pieces = [text for text in texts if text]
    blocked = list(blocked_words)
    checks: dict[str, Callable[[str], object]] = {
        "Un mot de ce texte n'est pas accepté sur ce site.": lambda text: contains_blocked_word(
            text, blocked
        ),
        "N'écrivez pas d'adresse, de numéro de téléphone ni de compte personnel.": (
            has_contact_details
        ),
        "Écrivez du texte simple, sans code HTML.": _TAG.search,
        "Ce texte contient des caractères invisibles. Écrivez-le de nouveau.": _has_invisible,
    }
    return [message for message, find in checks.items() if any(find(text) for text in pieces)]


def has_contact_details(text: str) -> bool:
    return any(rule.search(text) for rule in (_EMAIL, _PHONE, _ADDRESS, _HANDLE))


def _has_invisible(text: str) -> bool:
    """Such characters can reverse a text or imitate another one."""
    return any(
        unicodedata.category(char) in ("Cf", "Co", "Cn") and char not in _ALLOWED_INVISIBLE
        for char in text
    )


def _letters(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold())
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(re.findall(r"[^\W\d_]+", plain))


# French keeps these signs on the line of their word. Nobody types that space in a form.
_SPACE_BEFORE_SIGN = re.compile(r" (?=[:;?!»](?:\s|$|[.,)]))|(?<=«) ")


def keep_signs_together(text: str) -> str:
    return _SPACE_BEFORE_SIGN.sub("\N{NO-BREAK SPACE}", text)
