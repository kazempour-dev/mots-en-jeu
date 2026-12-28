"""The playful side of a game. Nothing here changes a score."""

from collections.abc import Iterable
from enum import StrEnum


class Avatar(StrEnum):
    RENARD = "renard"
    TIGRE = "tigre"
    PANDA = "panda"
    ROBOT = "robot"
    PIEUVRE = "pieuvre"
    LION = "lion"
    KOALA = "koala"
    DRAGON = "dragon"
    HIBOU = "hibou"
    LOUP = "loup"
    LICORNE = "licorne"
    GRENOUILLE = "grenouille"
    REQUIN = "requin"
    AIGLE = "aigle"
    PERROQUET = "perroquet"
    DAUPHIN = "dauphin"
    TORTUE = "tortue"
    MANCHOT = "manchot"
    PARESSEUX = "paresseux"
    LAMA = "lama"
    DINOSAURE = "dinosaure"
    FUSEE = "fusee"
    EXTRATERRESTRE = "extraterrestre"
    CACTUS = "cactus"

    @property
    def label(self) -> str:
        return {"fusee": "fusée"}.get(self.value, self.value)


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


def least_used(taken: Iterable[str]) -> list[Avatar]:
    """The avatars that the fewest players have, so that a class sees many different ones."""
    chosen = list(taken)
    counts = {avatar: chosen.count(avatar) for avatar in Avatar}
    fewest = min(counts.values())
    return [avatar for avatar, count in counts.items() if count == fewest]


def streak(qualities: Iterable[float]) -> int:
    """How many right answers in a row, starting from the last question."""
    length = 0
    for quality in qualities:
        if quality != 1:
            break
        length += 1
    return length
