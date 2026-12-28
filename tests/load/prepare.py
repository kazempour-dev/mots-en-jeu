"""Create a teacher and games full of dummy questions. Run inside `manage.py shell`."""

import json
import os

from apps.accounts.models import User
from apps.games.services.hosting import create_game
from apps.questions.domain.drafts import Kind, QuestionDraft
from apps.questions.models import MediaFile, Question, Source, Status, Topic
from apps.questions.services.pictures import load_pictures
from apps.questions.services.questions import save_question
from apps.quizzes.models import Quiz
from apps.quizzes.services import add_questions, create_quiz

EMAIL = "charge@example.test"
QUESTION_COUNT = 8
PICTURES = ("tomate", "carotte", "banane", "pomme")


def make_draft(number: int) -> QuestionDraft:
    statement = f"Question test {number} (charge)"
    match number % 4:
        case 0:
            return QuestionDraft(kind=Kind.ORDRE, statement=statement, answers=("a", "b", "c"))
        case 1:
            choices = ("Choix A", "Choix B", "Choix C", "Choix D")
            return QuestionDraft(
                kind=Kind.QCM, statement=statement, choices=choices, correct_choice=2
            )
        case 2:
            return QuestionDraft(
                kind=Kind.QCM_IMAGE, statement=statement, choices=PICTURES, correct_choice=2
            )
        case _:
            return QuestionDraft(kind=Kind.TEXTE, statement=statement, answers=("réponse 1",))


def prepare() -> None:
    teacher = User.objects.filter(email=EMAIL).first()
    if teacher is None:
        teacher = User.objects.create_user(EMAIL, "Prof Test", os.environ["LOAD_PASSWORD"])
        quiz = create_quiz(title="Quiz test", owner=teacher)
        source = Source.objects.get()
        load_pictures()
        pictures = [MediaFile.objects.get(name=name) for name in PICTURES]
        for number in range(1, QUESTION_COUNT + 1):
            question = Question(
                level="A1",
                topic=Topic.objects.earliest("pk"),
                source=source,
                licence="Licence test",
                attribution="Auteur test",
                status=Status.PUBLISHED,
            )
            draft = make_draft(number)
            shown = pictures if draft.kind is Kind.QCM_IMAGE else []
            save_question(question, draft, editor=teacher, pictures=shown)
            add_questions(quiz, [question.pk])
    quiz = Quiz.objects.get(owner=teacher)
    games = [create_game(quiz, teacher=teacher) for _ in range(int(os.environ["LOAD_GAMES"]))]
    described = [{"id": str(game.public_id), "pin": game.pin} for game in games]
    print(json.dumps({"email": EMAIL, "games": described}))


prepare()
