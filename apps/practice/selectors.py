from django.db.models import Count, Q, QuerySet

from apps.questions.models import Question, Topic
from apps.questions.selectors import practice_questions, questions_with_content


def practice_topics(level: str) -> QuerySet[Topic]:
    """Topics that have something to practise at this level, with how many questions."""
    playable = Q(question__in=practice_questions().filter(level=level))
    topics = Topic.objects.annotate(question_count=Count("question", filter=playable))
    return topics.filter(question_count__gt=0).order_by("name")


def draw_questions(level: str, topic: Topic | None, count: int) -> list[int]:
    questions = practice_questions().filter(level=level)
    if topic:
        questions = questions.filter(topic=topic)
    return list(questions.order_by("?").values_list("pk", flat=True)[:count])


def find_question(question_id: int) -> Question | None:
    playable = practice_questions().filter(pk=question_id)
    return questions_with_content().filter(pk__in=playable).first()
