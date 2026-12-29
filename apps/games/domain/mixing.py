"""Which questions of a quiz are played, and in which order."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

from apps.questions.domain.drawing import Candidate, Shuffle, balanced_mix

MAX_IN_A_ROW = 3


def choose_places(questions: Sequence[Candidate], count: int, shuffle: Shuffle) -> list[int]:
    """Draw `count` places, fairly among levels, topics and types. 0 keeps them all."""
    if not count or count >= len(questions):
        return list(range(len(questions)))
    places = [replace(question, pk=place) for place, question in enumerate(questions)]
    return sorted(balanced_mix(places, count, shuffle))


def mix_kinds(places: Sequence[int], kinds: Sequence[str]) -> list[int]:
    """Keep the given order, but move a question forward when one kind comes back too often.

    When a kind is too frequent for that, the rest of its questions simply follow each other.
    """
    waiting = list(places)
    mixed: list[int] = []
    run = 0
    while waiting:
        last = kinds[mixed[-1]] if mixed else None
        left = Counter(kinds[place] for place in waiting)
        allowed = [p for p in waiting if kinds[p] != last or run < MAX_IN_A_ROW]
        good = [p for p in allowed if _can_continue(left, kinds[p], last, run)]
        # Impossible to respect until the end: separate the most frequent kind while we can.
        rarest_last = sorted(allowed, key=lambda p: -left[kinds[p]])
        chosen = (good or rarest_last or waiting)[0]
        run = run + 1 if kinds[chosen] == last else 1
        waiting.remove(chosen)
        mixed.append(chosen)
    return mixed


def _can_continue(left: Counter[str], kind: str, last: str | None, run: int) -> bool:
    """After playing this kind, can the others still be separated from each other?"""
    after = left - Counter([kind])
    run = run + 1 if kind == last else 1
    for other, count in after.items():
        between = after.total() - count
        room = MAX_IN_A_ROW * (between + 1) - (run if other == kind else 0)
        if count > room:
            return False
    return True
