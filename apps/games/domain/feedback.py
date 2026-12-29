"""What one player reads about their own game. Honest, never compared with a weaker player."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from apps.core.praise import all_right
from apps.games.domain.awards import MIN_PROGRESS, MIN_STREAK, accuracy, longest_streak, progress

# The class reaches its goal together, whatever the ranking.
CLASS_GOAL = 70
MAX_TOPICS = 3


@dataclass(frozen=True)
class Played:
    level: str
    topic: str
    topic_id: int | None
    quality: Fraction
    has_answer: bool


def positive_fact(questions: Sequence[Played]) -> str:
    """The first true sentence, from the most to the least impressive."""
    qualities = [question.quality for question in questions]
    answered = sum(question.has_answer for question in questions)
    if qualities and min(qualities) == 1:
        return all_right(len(qualities))
    if (length := longest_streak(qualities)) >= MIN_STREAK:
        return f"Tu as donné {length} bonnes réponses de suite."
    if len(qualities) >= 4 and progress(qualities) >= MIN_PROGRESS:
        return "Tu as mieux réussi la fin que le début."
    if mastered := _mastered_topic(questions):
        return f"Tu as tout juste sur le thème « {mastered} »."
    if right := qualities.count(Fraction(1)):
        return f"Tu as trouvé {right} bonne{'s' if right > 1 else ''} réponse{'s' * (right > 1)}."
    if any(qualities):
        return "Tu connais des mots : il reste les accents à revoir."
    if answered and answered == len(questions):
        return "Tu as essayé toutes les questions."
    if answered:
        return "Tu as essayé, et c'est comme ça qu'on apprend."
    return "Tu as suivi la partie avec la classe."


def topics_to_review(questions: Sequence[Played]) -> list[Played]:
    """One question of each topic that needs work, the weakest topic first."""
    groups: dict[tuple[str, str], list[Played]] = defaultdict(list)
    for question in questions:
        groups[question.level, question.topic].append(question)
    weak = [group for group in groups.values() if accuracy(_qualities(group)) < 1]
    weak.sort(key=lambda group: (accuracy(_qualities(group)), -len(group)))
    return [group[0] for group in weak[:MAX_TOPICS]]


def may_see_rank(rank: int, player_count: int) -> bool:
    """At the end, only the top half reads its rank. The others see how far the next place is."""
    return rank * 2 <= player_count + 1


def shown_rows(player_count: int, *, most: int) -> int:
    """The shared table never lists the lower half of the class, except to fill the podium."""
    return min(most, max(3, -(-player_count // 2)))


def _qualities(questions: Sequence[Played]) -> list[Fraction]:
    return [question.quality for question in questions]


def _mastered_topic(questions: Sequence[Played]) -> str:
    groups: dict[str, list[Fraction]] = defaultdict(list)
    for question in questions:
        groups[question.topic].append(question.quality)
    mastered = [topic for topic, found in groups.items() if len(found) > 1 and min(found) == 1]
    return max(mastered, key=lambda topic: len(groups[topic]), default="")
