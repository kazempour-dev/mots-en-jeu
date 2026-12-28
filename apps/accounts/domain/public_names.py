"""Rules for the name that everybody reads beside a contribution."""

import re
import unicodedata
from collections.abc import Iterable

from apps.core.wording import wording_problems

MIN_LENGTH = 2
MAX_LENGTH = 40

# Nobody may look like the team of the site.
_RESERVED = re.compile(
    r"\b(?:admin\w*|moderat\w*|proprietaire|officiel\w*|equipe|support|webmaster|system\w*|"
    r"compte supprime)\b"
)


def clean_public_name(value: str) -> str:
    """Collapse spaces and drop invisible characters, which could imitate another name."""
    text = unicodedata.normalize("NFKC", value)
    visible = "".join(char for char in text if not unicodedata.category(char).startswith("C"))
    return " ".join(visible.split())


def public_name_problem(
    name: str, *, blocked_words: Iterable[str], site_name: str = ""
) -> str | None:
    if not MIN_LENGTH <= len(name) <= MAX_LENGTH:
        return f"Le nom public a de {MIN_LENGTH} à {MAX_LENGTH} caractères."
    if not any(char.isalpha() for char in name):
        return "Le nom public contient au moins une lettre."
    plain = _plain(name)
    if _RESERVED.search(plain) or (site_name and _plain(site_name) in plain):
        return "Ce nom est réservé à l'équipe du site. Choisissez-en un autre."
    if wording_problems([name], blocked_words):
        return "Ce nom n'est pas accepté. Choisissez-en un autre."
    return None


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))
