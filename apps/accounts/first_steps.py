"""The short checklist that a new host sees on the dashboard."""

from dataclasses import dataclass

from apps.accounts.models import User
from apps.classrooms.selectors import classrooms_taught_by
from apps.games.models import Game
from apps.quizzes.models import Quiz
from apps.quizzes.selectors import playable_items


@dataclass(frozen=True)
class TourStep:
    title: str
    text: str
    # A picture of the help page, in `static/img/aide/`.
    picture: str


TOUR = (
    TourStep(
        "Préparez un quiz",
        "Touchez les cartes de niveau et de thème : le site propose un mélange de questions. "
        "Remplacez celles qui ne vous vont pas, puis enregistrez.",
        "quiz-cartes",
    ),
    TourStep(
        "Testez-le sans élèves",
        "Vous voyez le grand écran et le téléphone d'un élève, côte à côte. "
        "Rien n'apparaît dans les rapports.",
        "essai",
    ),
    TourStep(
        "Lancez la partie",
        "Choisissez un mode, puis affichez le code au grand écran. Les élèves entrent avec leur "
        "téléphone, sans compte et sans nom de famille.",
        "salon",
    ),
    TourStep(
        "Lisez le rapport",
        "Il montre ce qu'il faut reprendre en classe et prépare un quiz de révision en un clic.",
        "rapport",
    ),
    TourStep(
        "Ajoutez vos questions",
        "Un exemple et un aperçu vous guident. Vos questions restent privées.",
        "question",
    ),
)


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
        # Members have no classes, so nothing waits for them there.
        has_classroom=not user.is_teacher or classrooms_taught_by(user).exists(),
        quiz=next((quiz for quiz in own if playable_items(quiz).exists()), None),
        has_tested=started.filter(is_test=True).exists(),
    )
