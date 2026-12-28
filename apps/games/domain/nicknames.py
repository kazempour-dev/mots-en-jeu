"""Rules for the names that students choose."""

import re
import unicodedata
from collections.abc import Iterable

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
    if _contains_blocked_word(nickname, blocked_words):
        return "Ce nom n'est pas accepté. Choisis-en un autre."
    return None


def _contains_blocked_word(nickname: str, blocked_words: Iterable[str]) -> bool:
    # Whole words only: "Conrad" must not be refused because of a shorter word inside it.
    words = _letters(nickname)
    spelled_out = words.replace(" ", "")
    for blocked in map(_letters, blocked_words):
        if blocked and (f" {blocked} " in f" {words} " or blocked.replace(" ", "") == spelled_out):
            return True
    return False


def _letters(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold())
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(re.findall(r"[^\W\d_]+", plain))
