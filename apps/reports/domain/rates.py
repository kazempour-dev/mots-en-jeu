"""Success rates and the protection of exported cells."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

HARDEST_SIZE = 5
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
