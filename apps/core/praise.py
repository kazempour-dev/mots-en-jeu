"""The card at the end of a game or of a practice. Pure Python.

Every sentence must be true for everybody who may read it: it never invents a success. What the
person really did well is a separate line, see `games/domain/feedback.py`.
"""

from collections.abc import Collection, Sequence
from enum import StrEnum
from fractions import Fraction

GOOD_SHARE = Fraction(4, 5)
LAST_PLACE_OF_WINNERS = 3
# Under this number of answers, a result says little: the card stays short and modest.
FULL_ROUND = 5
# Round numbers for the next challenge after a round without a mistake.
_ROUNDS = (5, 10, 15, 20, 30, 40, 50, 100)


class Group(StrEnum):
    """The drawing and the movement of the card."""

    WINNER = "winner"
    GOOD = "good"
    WARM = "warm"


class Tone(StrEnum):
    """Which sentences are true for this result."""

    WINNER = "winner"
    PERFECT = "perfect"
    GOOD = "good"
    WARM = "warm"
    # One to four answers, right or wrong.
    SHORT = "short"
    SHORT_WINNER = "short winner"


SENTENCES: dict[Tone, tuple[str, ...]] = {
    Tone.WINNER: (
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
    Tone.PERFECT: (
        "Un sans-faute ! Ton travail porte ses fruits.",
        "Pas une seule erreur : quelle maîtrise !",
        "Du début à la fin, rien ne t'a échappé.",
        "Zéro faute. Savoure ce moment !",
        "Impeccable ! Ces règles n'ont plus de secret pour toi.",
        "Un parcours parfait, réponse après réponse.",
        "Difficile de faire mieux : bravo !",
        "Chaque réponse était la bonne. Quelle précision !",
        "Sans-faute ! Tu peux passer à plus difficile.",
        "Tu as gardé ta concentration jusqu'au bout. Bravo !",
        "Le français te réussit parfaitement aujourd'hui !",
        "Un résultat parfait. Tu peux l'expliquer à quelqu'un maintenant.",
    ),
    Tone.GOOD: (
        "Quel beau résultat ! Ton travail porte ses fruits.",
        "Presque tout est juste : continue comme ça !",
        "Tu connais bien ces thèmes, ça se voit.",
        "Ce résultat, tu le dois à ton travail.",
        "Très solide ! Essaie quelque chose de plus difficile.",
        "Plus de trois réponses justes sur quatre : c'est fort.",
        "Tu as bien compris ces questions. Bravo !",
        "Une très belle réussite. Bravo à toi !",
        "Ces règles, tu les as maintenant dans la tête.",
        "Bravo ! Tu peux aider quelqu'un d'autre maintenant.",
        "Tes efforts paient. C'est toi qui as fait ça.",
        "Le français te réussit bien aujourd'hui !",
    ),
    Tone.WARM: (
        "Chaque partie t'apprend quelque chose.",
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
    Tone.SHORT: (
        "Chaque question compte.",
        "Quelques minutes de français, c'est déjà bien.",
        "Un petit pas de plus.",
        "Court, mais utile.",
        "Te voilà en route.",
        "Un premier échauffement.",
        "Et si tu continuais un peu ?",
        "Petit à petit, on avance.",
        "Envie de continuer ?",
        "On continue quand tu veux.",
        "Un peu de français aujourd'hui, un peu demain.",
        "La suite t'attend.",
    ),
    Tone.SHORT_WINNER: (
        "Une partie courte, et te voilà sur le podium.",
        "Bien joué !",
        "Un podium, même court, ça fait plaisir.",
        "Petite partie, jolie place.",
        "Bravo pour cette place !",
        "Un podium en quelques questions, bravo.",
        "Joli départ !",
        "Une place sur le podium, bravo !",
        "Vite joué, bien joué.",
        "Et si vous faisiez une partie plus longue ?",
        "Bien joué. On recommence ?",
        "Cette petite partie te va bien.",
    ),
}


def is_good_result(right: int, played: int) -> bool:
    return played > 0 and Fraction(right, played) >= GOOD_SHARE


def choose_group(*, right: int, played: int, place: int | None = None, score: int = 0) -> Group:
    """`place` is the place on the podium of the big screen, if there is one."""
    if place and place <= LAST_PLACE_OF_WINNERS and score > 0:
        return Group.WINNER
    return Group.GOOD if is_good_result(right, played) else Group.WARM


def choose_tone(group: Group, *, right: int, played: int, answered: int) -> Tone:
    if answered < FULL_ROUND:
        return Tone.SHORT_WINNER if group == Group.WINNER else Tone.SHORT
    if group == Group.GOOD and right == played:
        return Tone.PERFECT
    return Tone(group.value)


def choose_sentence(tone: Tone, seed: int) -> str:
    """The same person reads the same sentence again after a refresh."""
    sentences: Sequence[str] = SENTENCES[tone]
    return sentences[seed % len(sentences)]


def choose_title(tone: Tone, group: Group) -> str:
    """For everybody without a place on the podium."""
    if group == Group.GOOD:
        return "Bon début !" if tone == Tone.SHORT else "Très beau résultat !"
    return "Merci d'avoir joué !"


def all_right(count: int) -> str:
    """What to say when no answer was wrong."""
    if count >= FULL_ROUND:
        return "Tu as tout réussi !"
    return "Ta réponse est juste." if count == 1 else f"Tes {count} réponses sont justes."


def harder_level(level: str, available: Collection[str]) -> str:
    """The next level with questions. The names A1 to C1 are in alphabetical order."""
    return min((one for one in available if one > level), default="") if level else ""


def next_step(
    group: Group, *, right: int, played: int, topic: str = "", harder_level: str = ""
) -> str:
    """One easy suggestion. `topic` is the weakest one, `harder_level` has questions to practise."""
    if played < FULL_ROUND:
        about = f" sur « {topic} »" if topic else ""
        return f"Ton prochain pas : {FULL_ROUND} questions à la suite{about}."
    if group == Group.WARM:
        if topic:
            return f"Ton prochain pas : quelques questions sur « {topic} »."
        return "Ton prochain pas : quelques questions d'entraînement, à ton rythme."
    if harder_level:
        return f"Ton prochain défi : un entraînement de niveau {harder_level}."
    if topic:
        return f"Ton prochain défi : tout juste sur « {topic} »."
    # Without a mistake a longer round, otherwise the same one without a mistake.
    goal = next((n for n in _ROUNDS if n > played), 0) if right == played else played
    if not goal:
        return "Ton prochain défi : un autre sans-faute, un autre jour."
    return f"Ton prochain défi : {goal} questions sans aucune erreur."
