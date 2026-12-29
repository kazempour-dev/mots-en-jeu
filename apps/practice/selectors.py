from collections.abc import Collection, Sequence
from dataclasses import dataclass
from itertools import zip_longest

from django.db.models import QuerySet

from apps.questions.models import Question, Topic
from apps.questions.selectors import practice_questions, questions_with_content


def practice_topics(level: str) -> QuerySet[Topic]:
    """Topics that have something to practise at this level."""
    return Topic.objects.filter(question__in=practice_questions().filter(level=level)).distinct()


def find_topic(name: str, level: str) -> Topic | None:
    """An administrator may have renamed it, or archived its questions."""
    return practice_topics(level).filter(name=name).first()


def draw_questions(level: str, topics: Collection[Topic], count: int) -> list[int]:
    """Without a topic, all of them. Several topics share the questions."""
    questions = practice_questions().filter(level=level).order_by("?")
    if not topics:
        return list(questions.values_list("pk", flat=True)[:count])
    drawn = [
        list(questions.filter(topic=topic).values_list("pk", flat=True)[:count]) for topic in topics
    ]
    turns = zip_longest(*drawn)
    return [pk for turn in turns for pk in turn if pk is not None][:count]


@dataclass(frozen=True)
class TopicResult:
    topic: int
    name: str
    right: int
    wrong: int


def results_by_topic(questions: Sequence[int], qualities: Sequence[float]) -> list[TopicResult]:
    """An accent to review counts as something to review, as in « Refaire mes erreurs »."""
    found = Question.objects.filter(pk__in=questions).values_list("pk", "topic_id", "topic__name")
    topics = {pk: (topic, name) for pk, topic, name in found}
    counts: dict[tuple[int, str], list[int]] = {}
    for question, quality in zip(questions, qualities, strict=False):
        if question in topics:
            counts.setdefault(topics[question], [0, 0])[quality < 1] += 1
    return [TopicResult(*topic, right, wrong) for topic, (right, wrong) in counts.items()]


def find_question(question_id: int) -> Question | None:
    playable = practice_questions().filter(pk=question_id)
    return questions_with_content().filter(pk__in=playable).first()
