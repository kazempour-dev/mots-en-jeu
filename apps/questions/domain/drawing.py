"""A fair choice among many questions, for practice, automatic quizzes and games."""

from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import zip_longest
from typing import Any

type Shuffle = Callable[[list[Any]], None]


@dataclass(frozen=True)
class Candidate:
    pk: int
    level: str
    topic: int
    kind: str
    image: int | None = None


def balanced_mix(candidates: Sequence[Candidate], count: int, shuffle: Shuffle) -> list[int]:
    """Draw questions so that levels, topics and types are as even as the bank allows.

    Every topic gives one question in turn, and each time the type that was used least. The same
    picture comes back only when nothing else is left in the topic.
    The easiest level comes first.
    """
    by_level: dict[str, dict[int, list[Candidate]]] = defaultdict(lambda: defaultdict(list))
    for candidate in candidates:
        by_level[candidate.level][candidate.topic].append(candidate)
    levels: list[list[list[Candidate]]] = []
    for level in sorted(by_level):
        groups = list(by_level[level].values())
        for group in groups:
            shuffle(group)
        shuffle(groups)
        levels.append(groups)
    chosen: list[Candidate] = []
    kinds: Counter[str] = Counter()
    images: set[int] = set()
    turn = [0] * len(levels)
    # One question for each level in turn, then the next topic of that level.
    while len(chosen) < count and any(levels):
        for number, groups in enumerate(levels):
            if not groups or len(chosen) >= count:
                continue
            place = turn[number] % len(groups)
            group = groups[place]
            best = min(group, key=lambda one: (one.image in images, kinds[one.kind]))
            group.remove(best)
            chosen.append(best)
            kinds[best.kind] += 1
            if best.image:
                images.add(best.image)
            if group:
                turn[number] = place + 1
            else:
                groups.pop(place)
                turn[number] = place
    chosen.sort(key=lambda candidate: candidate.level)
    return [candidate.pk for candidate in _spread_kinds(chosen)]


def _spread_kinds(chosen: Sequence[Candidate]) -> list[Candidate]:
    """Within a level, alternate the types instead of leaving them in blocks."""
    result: list[Candidate] = []
    for level in dict.fromkeys(candidate.level for candidate in chosen):
        waiting: dict[str, list[Candidate]] = defaultdict(list)
        for candidate in chosen:
            if candidate.level == level:
                waiting[candidate.kind].append(candidate)
        columns = sorted(waiting.values(), key=len, reverse=True)
        result += [item for row in zip_longest(*columns) for item in row if item]
    return result
