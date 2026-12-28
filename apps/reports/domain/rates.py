"""Success rates and the protection of exported cells."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

HARDEST_SIZE = 5
# Under this rate, a topic deserves another lesson.
TEACH_AGAIN_BELOW = 60
REVIEW_BELOW = 70
# Below this number of answers expected, one pupil changes the rate a lot.
MIN_RELIABLE = 10

_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


@dataclass(frozen=True)
class Rate:
    """Average quality: a right answer counts 1, wrong accents 0.5, no answer 0."""

    label: str
    percent: int
    # Players who could answer, whether they did or not.
    expected: int
    answered: int


@dataclass(frozen=True)
class QuestionRate(Rate):
    type: str
    level: str
    topic: str
    understood: int
    to_review: int
    original_id: int | None = None
    wrong_answers: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class Change:
    """The same topic, or the whole class, in an earlier and a later game."""

    label: str
    before: Rate
    after: Rate

    @property
    def difference(self) -> int:
        return self.after.percent - self.before.percent


def compare(before: list[Rate], after: list[Rate]) -> list[Change]:
    """Only what both games asked can be compared."""
    later = {rate.label: rate for rate in after}
    changes = [Change(r.label, r, later[r.label]) for r in before if r.label in later]
    return sorted(changes, key=lambda change: change.difference)


def to_teach_again(topics: list[Rate]) -> list[Rate]:
    """Weak topics, the weakest first. One answer says nothing about a topic."""
    weak = [rate for rate in topics if rate.percent < TEACH_AGAIN_BELOW and rate.expected > 1]
    return sorted(weak, key=lambda rate: rate.percent)


def to_percent(average: Decimal) -> int:
    return int((average * 100).quantize(Decimal(1), ROUND_HALF_UP))


def hardest[R: Rate](rates: list[R]) -> list[R]:
    """The lowest rates first, without the questions that everybody knew."""
    missed = [rate for rate in rates if rate.percent < 100]
    return sorted(missed, key=lambda rate: rate.percent)[:HARDEST_SIZE]


def neutralise(cell: str) -> str:
    """Stop a spreadsheet from running a cell as a formula."""
    is_risky = cell.startswith(_FORMULA_STARTS) or cell.lstrip().startswith(_FORMULA_STARTS)
    return f"'{cell}" if is_risky else cell
