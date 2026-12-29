"""The card at the end of a game or of a practice. Pure Python.

Every sentence must be true for everybody who may read it: it never invents a success. What the
person really did well is a separate line, see `games/domain/feedback.py`.
"""

from collections.abc import Collection, Sequence
from enum import StrEnum
from fractions import Fraction

GOOD_SHARE = Fraction(4, 5)
LAST_PLACE_OF_WINNERS = 3


class Group(StrEnum):
    WINNER = "winner"
    GOOD = "good"
    WARM = "warm"


SENTENCES: dict[Group, tuple[str, ...]] = {
    Group.WINNER: (
        "Le podium est à toi : profite de ce moment !",
        "Quelle partie ! Tu as bien mérité cette place.",
        "Ton travail se voit : te voilà sur le podium !",
        "Tu as joué avec la tête et avec le cœur.",
        "Bravo ! Le français te va très bien.",
        "Ta place sur le podium, tu l'as gagnée réponse après réponse.",
        "Garde ce sourire, il est mérité.",
        "Tout le monde applaudit : c'est pour toi !",
        "Tes bonnes réponses t'ouvrent le podium, bravo !",
        "Une belle victoire. À qui vas-tu la raconter ?",
        "Le français et toi, vous faites une bonne équipe.",
        "Respire, souris : tu es sur le podium.",
    ),
    Group.GOOD: (
        "Quel beau résultat ! Ton travail porte ses fruits.",
        "Presque tout est juste : continue comme ça !",
        "Tu connais bien ces thèmes, ça se voit.",
        "Ce résultat, tu le dois à ton travail.",
        "Très solide ! Essaie quelque chose de plus difficile.",
        "Au moins huit réponses sur dix : c'est fort.",
        "Tu as bien compris ces questions. Bravo !",
        "Une très belle réussite. Bravo à toi !",
        "Ces règles, tu les as maintenant dans la tête.",
        "Bravo ! Tu peux aider quelqu'un d'autre maintenant.",
        "Tes efforts paient. C'est toi qui as fait ça.",
        "Le français te réussit bien aujourd'hui !",
    ),
    Group.WARM: (
        "Merci d'avoir joué ! Chaque partie t'apprend quelque chose.",
        "Une erreur montre quoi apprendre : c'est utile.",
        "Apprendre une langue prend du temps. Tu es en chemin.",
        "Tu as osé jouer, et c'est comme ça qu'on avance.",
        "Un petit pas aujourd'hui, un autre demain.",
        "Personne ne sait tout. On apprend ensemble.",
        "Garde un mot nouveau de cette partie : c'est déjà bien.",
        "La prochaine fois, ces règles seront plus faciles.",
        "Prends ton temps : le français ne part pas.",
        "Se tromper, puis comprendre : voilà comment on apprend.",
        "Ta langue, ton histoire, et maintenant le français : bravo pour ton courage.",
        "On se retrouve bientôt pour une autre partie ?",
    ),
}


def is_good_result(right: int, played: int) -> bool:
    return played > 0 and Fraction(right, played) >= GOOD_SHARE


def choose_group(*, right: int, played: int, place: int | None = None, score: int = 0) -> Group:
    """`place` is the place on the podium of the big screen, if there is one."""
    if place and place <= LAST_PLACE_OF_WINNERS and score > 0:
        return Group.WINNER
    return Group.GOOD if is_good_result(right, played) else Group.WARM


def choose_sentence(group: Group, seed: int) -> str:
    """The same person reads the same sentence again after a refresh."""
    sentences: Sequence[str] = SENTENCES[group]
    return sentences[seed % len(sentences)]


def harder_level(level: str, available: Collection[str]) -> str:
    """The next level with questions. The names A1 to C1 are in alphabetical order."""
    return min((one for one in available if one > level), default="") if level else ""


def next_step(group: Group, *, topic: str = "", harder_level: str = "") -> str:
    """One easy suggestion. `topic` is the weakest one, `harder_level` has questions to practise."""
    if group == Group.WARM:
        if topic:
            return f"Ton prochain pas : quelques questions sur « {topic} »."
        return "Ton prochain pas : cinq questions d'entraînement, à ton rythme."
    if harder_level:
        return f"Ton prochain défi : un entraînement de niveau {harder_level}."
    if topic:
        return f"Ton prochain défi : tout juste sur « {topic} »."
    return "Ton prochain défi : vingt questions sans aucune erreur."
