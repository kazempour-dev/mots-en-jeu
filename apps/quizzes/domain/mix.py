"""The automatic quiz: what the teacher changes before saving."""

from collections.abc import Sequence
from dataclasses import dataclass, field

MAX_TITLE = 100
MAX_NAMED_TOPICS = 3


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


def propose_title(levels: Sequence[str], topics: Sequence[str]) -> str:
    """A name that pupils understand on the big screen, such as « A1 – Famille, Articles »."""
    *first, last = levels
    level = f"{', '.join(first)} et {last}" if first else last
    if not topics:
        return f"{level} – Tous les thèmes"
    if len(topics) > MAX_NAMED_TOPICS:
        return f"{level} – {len(topics)} thèmes"
    return f"{level} – {', '.join(topics)}"[:MAX_TITLE]
