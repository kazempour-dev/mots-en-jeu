"""The playful side of a game. Nothing here changes a score."""

from collections.abc import Iterable
from enum import StrEnum

# As many as the `.tile` colours in `static/css/live.css`.
TILE_COLOURS = 8


def colour_of(player_id: int) -> int:
    """The colour behind the first letter of a player. Neighbours in the lobby never share it."""
    return player_id % TILE_COLOURS


class Reaction(StrEnum):
    SALUT = "salut"
    BRAVO = "bravo"
    COEUR = "coeur"
    RIRE = "rire"
    FEU = "feu"
    COOL = "cool"

    @property
    def label(self) -> str:
        return {"coeur": "Cœur"}.get(self.value, self.value.capitalize())


def streak(qualities: Iterable[float]) -> int:
    """How many right answers in a row, starting from the last question."""
    length = 0
    for quality in qualities:
        if quality != 1:
            break
        length += 1
    return length
