"""Which questions of a quiz are played, and in which order."""

from collections import Counter, defaultdict
from collections.abc import Callable, Sequence

MAX_IN_A_ROW = 3

type Shuffle = Callable[[list[int]], None]


def choose_places(kinds: Sequence[str], count: int, shuffle: Shuffle) -> list[int]:
    """Draw `count` places among the questions, taking each kind in turn. 0 keeps them all."""
    if not count or count >= len(kinds):
        return list(range(len(kinds)))
    waiting: dict[str, list[int]] = defaultdict(list)
    for place, kind in enumerate(kinds):
        waiting[kind].append(place)
    for places in waiting.values():
        shuffle(places)
    chosen: list[int] = []
    while len(chosen) < count:
        for places in waiting.values():
            if places and len(chosen) < count:
                chosen.append(places.pop())
    return sorted(chosen)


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
