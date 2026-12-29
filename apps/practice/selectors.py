from collections.abc import Collection, Sequence
from dataclasses import dataclass
from itertools import zip_longest

from django.db.models import QuerySet

from apps.core import praise
from apps.practice.domain.run import Run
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


def describe_result(run: Run, results: Sequence[TopicResult]) -> dict[str, str] | None:
    """The card at the end, like the one of a game. A practice has no ranking."""
    if not run.qualities:
        return None
    right, played = run.qualities.count(1), len(run.qualities)
    group = praise.choose_group(right=right, played=played)
    levels = set(practice_questions().order_by().values_list("level", flat=True).distinct())
    weakest = max(results, key=lambda one: one.wrong / (one.right + one.wrong), default=None)
    is_good = group == praise.Group.GOOD
    return {
        "group": group.value,
        "id": run.mark,
        "title": "Très beau résultat !" if is_good else "Merci d'avoir joué !",
        "sentence": praise.choose_sentence(group, sum(map(ord, run.mark))),
        "fact": _describe_success(right, played, has_almost=0.5 in run.qualities),
        "next": praise.next_step(
            group,
            topic=weakest.name if weakest and weakest.wrong else "",
            harder_level=praise.harder_level(run.level, levels),
        ),
    }


def _describe_success(right: int, played: int, *, has_almost: bool) -> str:
    if right == played:
        return "Tu as tout réussi !"
    if right:
        plural = "s" if right > 1 else ""
        return f"Tu as trouvé {right} bonne{plural} réponse{plural} sur {played}."
    if has_almost:
        return "Tu connais des mots : il reste les accents à revoir."
    return "Tu as essayé, et c'est comme ça qu'on apprend."


def find_question(question_id: int) -> Question | None:
    playable = practice_questions().filter(pk=question_id)
    return questions_with_content().filter(pk__in=playable).first()
