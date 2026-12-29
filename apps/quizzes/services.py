from collections.abc import Iterable, Sequence

from django.db import transaction
from django.db.models import Max, Q

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.core.selectors import list_blocked_words, quiz_limits
from apps.core.wording import contains_blocked_word
from apps.questions.models import Collection
from apps.questions.selectors import practice_questions
from apps.quizzes.models import Quiz, QuizQuestion, QuizShare
from apps.quizzes.selectors import (
    addable_questions,
    copyable_items,
    possible_recipients,
    usable_questions,
)

# As many as a game plays by default.
REVIEW_SIZE = 10


def check_title(title: str) -> str:
    """The big screen shows the title to everybody."""
    if contains_blocked_word(title, list_blocked_words()):
        raise BusinessError("Un mot de ce titre n'est pas accepté sur ce site.")
    return title


def create_quiz(*, title: str, owner: User) -> Quiz:
    return Quiz.objects.create(title=check_title(title), owner=owner)


def rename_quiz(quiz: Quiz, title: str) -> None:
    quiz.title = check_title(title)
    quiz.save(update_fields=["title", "updated_at"])


@transaction.atomic
def add_questions(quiz: Quiz, question_ids: Iterable[int]) -> int:
    """Add playable questions at the end, and ignore those already in the quiz."""
    _lock(quiz)
    questions = addable_questions(quiz).filter(pk__in=question_ids).order_by("pk")
    highest = quiz_limits().maximum
    if quiz.items.count() + len(questions) > highest:
        raise BusinessError(f"Un quiz contient {highest} questions au maximum.")
    last = quiz.items.aggregate(last=Max("position"))["last"] or 0
    QuizQuestion.objects.bulk_create(
        QuizQuestion(quiz=quiz, question=question, position=position)
        for position, question in enumerate(questions, start=last + 1)
    )
    return len(questions)


@transaction.atomic
def save_draft(*, title: str, owner: User, question_ids: Sequence[int]) -> Quiz:
    """Save an automatic quiz in the order the teacher chose. Only official questions enter it."""
    allowed = set(practice_questions().filter(pk__in=question_ids).values_list("pk", flat=True))
    chosen = [pk for pk in dict.fromkeys(question_ids) if pk in allowed][: quiz_limits().maximum]
    if not chosen:
        raise BusinessError("Il ne reste aucune question dans ce quiz.")
    quiz = create_quiz(title=title, owner=owner)
    QuizQuestion.objects.bulk_create(
        QuizQuestion(quiz=quiz, question_id=pk, position=position)
        for position, pk in enumerate(chosen, start=1)
    )
    return quiz


@transaction.atomic
def create_review_quiz(*, title: str, owner: User, question_ids: Sequence[int]) -> Quiz:
    """Gather missed questions, completed with others about the same topics and levels."""
    quiz = create_quiz(title=title[:100], owner=owner)
    # The site chooses here, so a member may receive official questions too.
    allowed = {
        question.pk: question for question in usable_questions(quiz).filter(pk__in=question_ids)
    }
    missed = [allowed[pk] for pk in question_ids if pk in allowed][:REVIEW_SIZE]
    if not missed:
        raise BusinessError(
            "Aucune question à revoir : la classe a réussi, ou ces questions ne sont plus prêtes."
        )
    similar = Q()
    for level, topic in {(question.level, question.topic_id) for question in missed}:
        similar |= Q(level=level, topic=topic)
    others = usable_questions(quiz).filter(similar, collection=Collection.OFFICIAL)
    others = others.exclude(pk__in=question_ids).order_by("?")
    chosen = [*missed, *others[: REVIEW_SIZE - len(missed)]]
    QuizQuestion.objects.bulk_create(
        QuizQuestion(quiz=quiz, question=question, position=position)
        for position, question in enumerate(chosen, start=1)
    )
    return quiz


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
    """Copy the quiz, without the private questions of somebody else."""
    copy = create_quiz(title=f"{quiz.title[:91]} (copie)", owner=owner)
    QuizQuestion.objects.bulk_create(
        QuizQuestion(quiz=copy, question_id=item.question_id, position=position)
        for position, item in enumerate(copyable_items(quiz, owner), start=1)
    )
    return copy


def _lock(quiz: Quiz) -> None:
    Quiz.objects.select_for_update().get(pk=quiz.pk)
