from collections.abc import Sequence

from django.db.models import Count, Q, QuerySet

from apps.accounts.models import TEACHING_ROLES, User
from apps.questions.models import Collection, Question, Status
from apps.questions.selectors import (
    editable_questions,
    playable_questions,
    practice_questions,
    questions_with_content,
)
from apps.quizzes.domain.mix import Candidate
from apps.quizzes.models import Quiz, QuizQuestion


def editable_quizzes(user: User) -> QuerySet[Quiz]:
    """Quizzes that the user may change, share and delete."""
    return Quiz.objects.all() if user.is_admin else Quiz.objects.filter(owner=user)


def visible_quizzes(user: User) -> QuerySet[Quiz]:
    """Quizzes that the user may open, play and copy."""
    if user.is_admin:
        return Quiz.objects.all()
    if not user.is_teacher:
        # A quiz shared before the account lost its access shows the answers of a colleague.
        return Quiz.objects.filter(owner=user)
    return Quiz.objects.filter(Q(owner=user) | Q(quizshare__teacher=user)).distinct()


def with_question_count(quizzes: QuerySet[Quiz]) -> QuerySet[Quiz]:
    # Django ignores the default order of a model as soon as rows are grouped.
    counted = quizzes.select_related("owner").annotate(question_count=Count("items", distinct=True))
    return counted.order_by("-updated_at", "-pk")


def quiz_items(quiz: Quiz) -> QuerySet[QuizQuestion]:
    return quiz.items.select_related(
        "question__topic__image", "question__image", "question__audio"
    ).prefetch_related("question__choices__image", "question__accepted_answers")


def playable_items(quiz: Quiz) -> QuerySet[QuizQuestion]:
    """The questions that a game started now would use."""
    return quiz_items(quiz).filter(question__in=playable_questions())


def usable_questions(quiz: Quiz) -> QuerySet[Question]:
    """Official questions, and those of the person who owns the quiz.

    That includes the copies of community questions that this person already accepted.
    """
    allowed = Q(collection=Collection.OFFICIAL) | Q(owner=quiz.owner_id)
    return playable_questions().filter(allowed).exclude(quiz_items__quiz=quiz)


def addable_questions(quiz: Quiz) -> QuerySet[Question]:
    """What the owner of the quiz may pick one by one. Members pick their own questions only."""
    questions = usable_questions(quiz)
    return questions if quiz.owner.is_teacher else questions.filter(owner=quiz.owner_id)


def offered_questions(quiz: Quiz) -> QuerySet[Question]:
    """The list where a teacher picks questions. The community has its own space."""
    return addable_questions(quiz).exclude(collection=Collection.COMMUNITY)


def mix_candidates(levels: Sequence[str], topic_ids: Sequence[int]) -> list[Candidate]:
    """What an automatic quiz may use: official questions only, never the community.

    An empty choice means « all ».
    """
    questions = practice_questions()
    if levels:
        questions = questions.filter(level__in=levels)
    if topic_ids:
        questions = questions.filter(topic__in=topic_ids)
    rows = questions.order_by("pk").values_list("pk", "level", "topic_id", "type")
    return [Candidate(*row) for row in rows]


def draft_questions(question_ids: Sequence[int]) -> list[Question]:
    """The questions of a quiz not saved yet, in its order. One archived since is left out."""
    allowed = practice_questions().filter(pk__in=question_ids)
    found = {question.pk: question for question in questions_with_content().filter(pk__in=allowed)}
    return [found[pk] for pk in question_ids if pk in found]


def find_replacement(question_id: int, seen: Sequence[int]) -> int | None:
    """Another official question on the same topic, of the same type if possible."""
    old = practice_questions().filter(pk=question_id).first()
    if old is None:
        return None
    others = practice_questions().filter(level=old.level, topic=old.topic_id).exclude(pk__in=seen)
    same_type = others.filter(type=old.type).order_by("?").first()
    new = same_type or others.order_by("?").first()
    return new.pk if new else None


def copyable_items(quiz: Quiz, user: User) -> QuerySet[QuizQuestion]:
    """A colleague may play a private question of a shared quiz, but not take it away."""
    is_own = Q(question__owner=user)
    return quiz.items.filter(Q(question__collection=Collection.OFFICIAL) | is_own)


def visible_questions(user: User) -> QuerySet[Question]:
    """Questions that the user may open, one at a time, with their answer."""
    if not user.is_teacher:
        return Question.objects.filter(owner=user)
    return Question.objects.filter(
        Q(pk__in=editable_questions(user))
        | Q(collection=Collection.OFFICIAL, status=Status.PUBLISHED)
        | Q(quiz_items__quiz__in=visible_quizzes(user))
    ).distinct()


def possible_recipients(quiz: Quiz) -> QuerySet[User]:
    teachers = User.objects.filter(is_active=True, role__in=TEACHING_ROLES)
    return teachers.exclude(pk=quiz.owner_id)
