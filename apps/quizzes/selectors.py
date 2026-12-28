from django.db.models import Count, Q, QuerySet

from apps.accounts.models import User
from apps.questions.models import Question
from apps.questions.selectors import playable_questions
from apps.quizzes.models import Quiz, QuizQuestion


def editable_quizzes(user: User) -> QuerySet[Quiz]:
    """Quizzes that the user may change, share, delete and play."""
    return Quiz.objects.all() if user.is_admin else Quiz.objects.filter(owner=user)


def visible_quizzes(user: User) -> QuerySet[Quiz]:
    """Quizzes that the user may open and copy."""
    if user.is_admin:
        return Quiz.objects.all()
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


def addable_questions(quiz: Quiz) -> QuerySet[Question]:
    return playable_questions().exclude(quiz_items__quiz=quiz)


def possible_recipients(quiz: Quiz) -> QuerySet[User]:
    return User.objects.filter(is_active=True).exclude(pk=quiz.owner_id)
