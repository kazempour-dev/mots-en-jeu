"""Points and ranks. Exact fractions, so that rounding half up is never off by one."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from math import floor

HALF = Fraction(1, 2)


@dataclass(frozen=True)
class Weights:
    base: int
    speed: int
    accuracy: int


def compute_speed(elapsed_ms: int, limit_ms: int) -> Fraction:
    return min(max(1 - Fraction(elapsed_ms, limit_ms), Fraction(0)), Fraction(1))


def compute_points(quality: Fraction, speed: Fraction, accuracy: Fraction, weights: Weights) -> int:
    points = quality * (weights.base + weights.speed * speed + weights.accuracy * accuracy)
    return floor(points + HALF)


def average_points(points: Sequence[int]) -> int:
    """The points of a team: the average of its members, so that its size does not matter."""
    return floor(Fraction(sum(points), len(points)) + HALF) if points else 0


def compute_ranks[K](scores: Mapping[K, int]) -> dict[K, int]:
    """Equal scores share a rank, and the next rank is skipped: 1, 1, 3."""
    rank_of_score: dict[int, int] = {}
    for position, score in enumerate(sorted(scores.values(), reverse=True), start=1):
        rank_of_score.setdefault(score, position)
    return {key: rank_of_score[score] for key, score in scores.items()}
