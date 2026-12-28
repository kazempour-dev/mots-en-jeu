"""The automatic quiz: which questions it draws, and what the teacher changes before saving."""

from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from itertools import zip_longest
from typing import Any

MAX_TITLE = 100
MAX_NAMED_TOPICS = 3

type Shuffle = Callable[[list[Any]], None]


@dataclass(frozen=True)
class Candidate:
    pk: int
    level: str
    topic: int
    kind: str


@dataclass
class QuizDraft:
    """A quiz that is not saved yet. It lives in the session of the teacher."""

    title: str
    questions: list[int]
    # What the teacher chose on the cards, to come back to it.
    levels: list[str] = field(default_factory=list)
    topics: list[int] = field(default_factory=list)
    count: int = 10
    # Everything already shown, so that « Remplacer » brings something new.
    seen: list[int] = field(default_factory=list)

    def remove(self, question: int) -> None:
        if question in self.questions:
            self.questions.remove(question)

    def move(self, question: int, *, up: bool) -> None:
        """Swap a question with its neighbour. Nothing happens at the ends."""
        if question not in self.questions:
            return
        place = self.questions.index(question)
        other = place - 1 if up else place + 1
        if 0 <= other < len(self.questions):
            swapped = self.questions[other]
            self.questions[place], self.questions[other] = swapped, question

    def replace(self, question: int, new: int) -> None:
        self.questions[self.questions.index(question)] = new
        self.seen.append(new)


def balanced_mix(candidates: Sequence[Candidate], count: int, shuffle: Shuffle) -> list[int]:
    """Draw questions so that levels, topics and types are as even as the bank allows.

    Every topic gives one question in turn, and each time the type that was used least.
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
    turn = [0] * len(levels)
    # One question for each level in turn, then the next topic of that level.
    while len(chosen) < count and any(levels):
        for number, groups in enumerate(levels):
            if not groups or len(chosen) >= count:
                continue
            place = turn[number] % len(groups)
            group = groups[place]
            best = min(group, key=lambda candidate: kinds[candidate.kind])
            group.remove(best)
            chosen.append(best)
            kinds[best.kind] += 1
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


def propose_title(levels: Sequence[str], topics: Sequence[str]) -> str:
    """A name that pupils understand on the big screen, such as « A1 – Famille, Articles »."""
    *first, last = levels
    level = f"{', '.join(first)} et {last}" if first else last
    if not topics:
        return f"{level} – Tous les thèmes"
    if len(topics) > MAX_NAMED_TOPICS:
        return f"{level} – {len(topics)} thèmes"
    return f"{level} – {', '.join(topics)}"[:MAX_TITLE]
