from collections.abc import Iterable

from django.db import transaction
from django.db.models import Max

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.quizzes.models import Quiz, QuizQuestion, QuizShare
from apps.quizzes.selectors import addable_questions, possible_recipients

MAX_QUESTIONS = 100


def create_quiz(*, title: str, owner: User) -> Quiz:
    return Quiz.objects.create(title=title, owner=owner)


def rename_quiz(quiz: Quiz, title: str) -> None:
    quiz.title = title
    quiz.save(update_fields=["title", "updated_at"])


@transaction.atomic
def add_questions(quiz: Quiz, question_ids: Iterable[int]) -> int:
    """Add playable questions at the end, and ignore those already in the quiz."""
    _lock(quiz)
    questions = addable_questions(quiz).filter(pk__in=question_ids).order_by("pk")
    if quiz.items.count() + len(questions) > MAX_QUESTIONS:
        raise BusinessError(f"Un quiz contient {MAX_QUESTIONS} questions au maximum.")
    last = quiz.items.aggregate(last=Max("position"))["last"] or 0
    QuizQuestion.objects.bulk_create(
        QuizQuestion(quiz=quiz, question=question, position=position)
        for position, question in enumerate(questions, start=last + 1)
    )
    return len(questions)


@transaction.atomic
def remove_question(quiz: Quiz, item_id: int) -> None:
    _lock(quiz)
    quiz.items.filter(pk=item_id).delete()


@transaction.atomic
def move_question(quiz: Quiz, item_id: int, *, up: bool) -> None:
    """Swap a question with its neighbour. Nothing happens at the ends."""
    _lock(quiz)
    items = list(quiz.items.order_by("position"))
    index = next((i for i, item in enumerate(items) if item.pk == item_id), None)
    if index is None:
        return
    other = index - 1 if up else index + 1
    if not 0 <= other < len(items):
        return
    first, second = items[index], items[other]
    first.position, second.position = second.position, first.position
    QuizQuestion.objects.bulk_update([first, second], ["position"])


@transaction.atomic
def share_quiz(quiz: Quiz, teacher_ids: Iterable[int]) -> None:
    """Replace the list of teachers who can see and copy the quiz."""
    teachers = possible_recipients(quiz).filter(pk__in=teacher_ids)
    QuizShare.objects.filter(quiz=quiz).exclude(teacher__in=teachers).delete()
    QuizShare.objects.bulk_create(
        [QuizShare(quiz=quiz, teacher=teacher) for teacher in teachers], ignore_conflicts=True
    )


@transaction.atomic
def copy_quiz(quiz: Quiz, *, owner: User) -> Quiz:
    copy = create_quiz(title=f"{quiz.title[:91]} (copie)", owner=owner)
    QuizQuestion.objects.bulk_create(
        QuizQuestion(quiz=copy, question_id=item.question_id, position=item.position)
        for item in quiz.items.all()
    )
    return copy


def _lock(quiz: Quiz) -> None:
    Quiz.objects.select_for_update().get(pk=quiz.pk)
