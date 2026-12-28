"""Rules for the names that students choose."""

import unicodedata
from collections.abc import Iterable

from apps.core.wording import contains_blocked_word

MIN_LENGTH = 2
MAX_LENGTH = 20


def clean_nickname(value: str) -> str:
    """Collapse spaces and drop invisible characters, which could imitate another name."""
    text = unicodedata.normalize("NFKC", value)
    visible = "".join(char for char in text if not unicodedata.category(char).startswith("C"))
    return " ".join(visible.split())


def nickname_key(nickname: str) -> str:
    """Two nicknames with the same key are considered identical."""
    return nickname.casefold()


def nickname_problem(nickname: str, blocked_words: Iterable[str]) -> str | None:
    """Return why the nickname is refused, in French."""
    if not MIN_LENGTH <= len(nickname) <= MAX_LENGTH:
        return f"Écris un prénom ou un pseudonyme de {MIN_LENGTH} à {MAX_LENGTH} caractères."
    if not any(char.isalnum() for char in nickname):
        return "Ton nom de joueur doit contenir au moins une lettre ou un chiffre."
    if contains_blocked_word(nickname, blocked_words):
        return "Ce nom n'est pas accepté. Choisis-en un autre."
    return None
