"""The short checklist that a new teacher sees on the dashboard."""

from dataclasses import dataclass

from apps.accounts.models import User
from apps.classrooms.selectors import classrooms_taught_by
from apps.games.models import Game
from apps.quizzes.models import Quiz
from apps.quizzes.selectors import playable_items


@dataclass(frozen=True)
class FirstSteps:
    has_classroom: bool
    # The latest quiz that can be played.
    quiz: Quiz | None
    has_tested: bool

    @property
    def next(self) -> str:
        """The step to do now."""
        if not self.has_classroom:
            return "classroom"
        if self.quiz is None:
            return "quiz"
        return "play" if self.has_tested else "test"


def find_first_steps(user: User) -> FirstSteps | None:
    """Return None once the teacher has played with a class: they know the way."""
    # A game still in the lobby was perhaps only opened out of curiosity.
    started = Game.objects.filter(teacher=user, current_position__gt=0)
    if started.filter(is_test=False).exists():
        return None
    own = Quiz.objects.filter(owner=user).order_by("-updated_at", "-pk")
    return FirstSteps(
        has_classroom=classrooms_taught_by(user).exists(),
        quiz=next((quiz for quiz in own if playable_items(quiz).exists()), None),
        has_tested=started.filter(is_test=True).exists(),
    )
