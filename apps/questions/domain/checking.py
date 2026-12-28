"""Decide how good an answer is: 1, 0.5 (accent mistake) or 0."""

import unicodedata
from collections.abc import Sequence
from fractions import Fraction

CORRECT = Fraction(1)
ACCENT_MISTAKE = Fraction(1, 2)
WRONG = Fraction(0)

_FINAL_PUNCTUATION = ".!?…,;: "


def check_choice(answer: int, correct_choice: int) -> Fraction:
    return CORRECT if answer == correct_choice else WRONG


def check_text(answer: str, accepted: Sequence[str], *, strict_accents: bool) -> Fraction:
    given = _normalise(answer)
    if not given:
        return WRONG
    expected = [_normalise(text) for text in accepted]
    if given in expected:
        return CORRECT
    if not strict_accents and _unaccent(given) in map(_unaccent, expected):
        return ACCENT_MISTAKE
    return WRONG


def check_order(words: Sequence[str], expected: Sequence[str]) -> Fraction:
    """Words are compared by text, so two identical words can be swapped."""
    return CORRECT if list(words) == list(expected) else WRONG


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("’", "'").casefold()
    return " ".join(text.split()).rstrip(_FINAL_PUNCTUATION)


def _unaccent(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.replace("œ", "oe"))
    return "".join(char for char in decomposed if not unicodedata.combining(char))
