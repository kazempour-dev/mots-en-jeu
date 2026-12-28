"""Awards after the podium. None depends on speed, and none is negative.

Every player is measured on the questions that they could answer, so a late arrival is no
handicap. Equal results share the award. See decision A54.
"""

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

# Below this number of questions, luck decides more than work.
MIN_QUESTIONS = 5
MIN_ACCURACY = Fraction(1, 2)
MIN_STREAK = 3
MIN_PROGRESS = Fraction(1, 5)
MIN_HELP = 2


@dataclass(frozen=True)
class Record:
    """What one player did: the quality of each question that they could answer, by position."""

    qualities: Mapping[int, Fraction]
    team: int | None = None


@dataclass(frozen=True)
class Award[K]:
    title: str
    reason: str
    winners: list[K]


def accuracy(qualities: Sequence[Fraction]) -> Fraction:
    return sum(qualities, Fraction(0)) / len(qualities) if qualities else Fraction(0)


def longest_streak(qualities: Sequence[Fraction]) -> int:
    longest = current = 0
    for quality in qualities:
        current = current + 1 if quality == 1 else 0
        longest = max(longest, current)
    return longest


def progress(qualities: Sequence[Fraction]) -> Fraction:
    """The second half compared with the first. The question in the middle counts for neither."""
    half = len(qualities) // 2
    return accuracy(qualities[-half:]) - accuracy(qualities[:half]) if half else Fraction(0)


def give_awards[K](records: Mapping[K, Record], *, question_count: int) -> list[Award[K]]:
    """At most one award per player, always to the best among those who have none yet."""
    # Five right answers out of five in a game of twenty are not better than nineteen.
    needed = max(MIN_QUESTIONS, -(-question_count // 2))
    ordered = {
        key: [quality for _, quality in sorted(record.qualities.items())]
        for key, record in records.items()
        if len(record.qualities) >= needed
    }
    helped = _answers_for_the_team(records)
    contests: list[tuple[str, dict[K, Fraction], Fraction, Callable[[Fraction], str]]] = [
        (
            "Précision",
            {key: accuracy(qualities) for key, qualities in ordered.items()},
            MIN_ACCURACY,
            lambda best: f"{to_percent(best)} % de réussite",
        ),
        (
            "Belle série",
            {key: Fraction(longest_streak(qualities)) for key, qualities in ordered.items()},
            Fraction(MIN_STREAK),
            lambda best: f"{best} bonnes réponses de suite",
        ),
        (
            "Belle progression",
            {key: progress(qualities) for key, qualities in ordered.items()},
            MIN_PROGRESS,
            lambda _: "La fin mieux réussie que le début",
        ),
        (
            "Esprit d'équipe",
            {key: Fraction(helped[key]) for key in ordered if key in helped},
            Fraction(MIN_HELP),
            lambda best: f"{best} bonnes réponses quand l'équipe hésitait",
        ),
    ]
    awards: list[Award[K]] = []
    rewarded: set[K] = set()
    for title, results, minimum, explain in contests:
        eligible = {
            key: result
            for key, result in results.items()
            if key not in rewarded and result >= minimum
        }
        if not eligible:
            continue
        best = max(eligible.values())
        winners = [key for key, result in eligible.items() if result == best]
        rewarded.update(winners)
        awards.append(Award(title, explain(best), winners))
    return awards


def to_percent(share: Fraction) -> int:
    return int(share * 100 + Fraction(1, 2))


def _answers_for_the_team[K](records: Mapping[K, Record]) -> dict[K, int]:
    """How often each member was right while at most half of the team was."""
    members: dict[int, list[K]] = defaultdict(list)
    for key, record in records.items():
        if record.team is not None:
            members[record.team].append(key)
    counts: dict[K, int] = {}
    for team in members.values():
        counts |= dict.fromkeys(team, 0)
        for position in {place for key in team for place in records[key].qualities}:
            present = [key for key in team if position in records[key].qualities]
            right = [key for key in present if records[key].qualities[position] == 1]
            if len(present) > 1 and len(right) * 2 <= len(present):
                for key in right:
                    counts[key] += 1
    return counts
