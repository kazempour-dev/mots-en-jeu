"""How many questions a person may ask for: one rule for practice, quizzes and games."""

from dataclasses import dataclass

DEFAULT_COUNT = 10
# A quiz never holds more, whatever the settings say.
HIGHEST = 100
# Approximate time of one question, with its correction.
PRACTICE_SECONDS = 20
GAME_SECONDS = 60


@dataclass(frozen=True)
class CountLimits:
    minimum: int
    maximum: int

    def fit(self, available: int) -> "CountLimits":
        """What is possible with these questions. Two questions still make a small game."""
        maximum = min(self.maximum, available)
        return CountLimits(min(self.minimum, maximum), maximum)

    def lower(self, count: int, available: int) -> int:
        return min(count, self.fit(available).maximum)

    def refuses(self, count: int, available: int) -> bool:
        """Too few. Too many is lowered instead, and the page says so."""
        return count < self.fit(available).minimum

    @property
    def sentence(self) -> str:
        """For pupils and for teachers, so without « tu » or « vous »."""
        return (
            "Le nombre de questions doit être un nombre entier "
            f"entre {self.minimum} et {self.maximum}."
        )


def describe_lowering(count: int) -> str:
    return f"Nombre réduit à {count} : il n'y a pas plus de questions possibles pour ce choix."


@dataclass(frozen=True)
class CountChoice:
    """What `components/question_count.html` draws."""

    name: str
    # As typed, so that a refused text comes back to the person.
    value: str
    limits: CountLimits
    available: int
    seconds: int
    error: str = ""

    @property
    def possible(self) -> CountLimits:
        return self.limits.fit(self.available)

    @property
    def shown(self) -> str:
        """The number at the start, already possible."""
        if self.error or not self.value.isdecimal():
            return self.value
        return str(self.limits.lower(int(self.value), self.available))

    @property
    def minutes(self) -> int:
        count = int(self.shown) if self.shown.isdecimal() else 0
        return max(1, round(count * self.seconds / 60))
