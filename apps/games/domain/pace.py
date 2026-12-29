"""How long each screen stays when a game goes on by itself."""

from datetime import timedelta

from apps.games.domain.states import State

MIN_READING = 3
MAX_READING = 60
READING_CHOICES = (4, 6, 10, 15, 20, 30)
DEFAULT_READING = 6

# The big screen keeps the answer back for a moment. This time is not taken from the reading.
SUSPENSE = timedelta(seconds=1.5)
RANKING = timedelta(seconds=4)
# After a question of an assessment there is nothing to read.
SAVED = timedelta(seconds=3)
# A second click on the pause button must not skip the explanation.
RESUME = timedelta(seconds=3)


def time_on_screen(
    state: State, reading_seconds: int, *, shows_answers: bool = True
) -> timedelta | None:
    """None when the screen waits for the teacher, or for the clock of the question."""
    if not reading_seconds:
        return None
    match state:
        case State.QUESTION_CLOSED if shows_answers:
            return SUSPENSE + timedelta(seconds=reading_seconds)
        case State.QUESTION_CLOSED:
            return SAVED
        case State.LEADERBOARD:
            return RANKING
        case _:
            return None
