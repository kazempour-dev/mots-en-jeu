from dataclasses import dataclass

from django.contrib.postgres.aggregates import StringAgg
from django.db.models import Count, Q, QuerySet

from apps.questions.domain.drafts import clean_sentence
from apps.questions.models import (
    ErrorReport,
    MediaFile,
    Question,
    Source,
    Status,
    Topic,
)

OPENMOJI = "OpenMoji"


@dataclass(frozen=True)
class QuestionFilters:
    text: str = ""
    type: str = ""
    level: str = ""
    topic: Topic | None = None
    source: Source | None = None
    status: str = ""


def search_questions(
    filters: QuestionFilters, among: QuerySet[Question] | None = None
) -> QuerySet[Question]:
    questions = Question.objects.all() if among is None else among
    questions = questions.select_related("topic")
    # The lists show the answer: many questions share a statement such as « Remettez les mots… ».
    questions = questions.prefetch_related("choices__image", "accepted_answers")
    if text := clean_sentence(filters.text):
        questions = questions.filter(
            Q(statement__icontains=text)
            | Q(external_id__iexact=text)
            | Q(choices__text__icontains=text)
            | Q(accepted_answers__text__icontains=text)
        ).distinct()
    if filters.type:
        questions = questions.filter(type=filters.type)
    if filters.level:
        questions = questions.filter(level=filters.level)
    if filters.topic:
        questions = questions.filter(topic=filters.topic)
    if filters.source:
        questions = questions.filter(source=filters.source)
    if filters.status:
        return questions.filter(status=filters.status)
    return questions.exclude(status=Status.ARCHIVED)


def playable_questions() -> QuerySet[Question]:
    """Questions that games and practice may use."""
    return Question.objects.filter(status=Status.PUBLISHED)


def questions_with_content() -> QuerySet[Question]:
    return Question.objects.select_related(
        "topic__image", "source", "image", "audio", "last_editor"
    ).prefetch_related("choices__image", "accepted_answers")


def list_open_reports() -> QuerySet[ErrorReport]:
    return ErrorReport.objects.filter(closed_at=None).select_related("question__topic")


# Django ignores the default order of a model as soon as rows are grouped, hence the order_by.


def list_topics() -> QuerySet[Topic]:
    return Topic.objects.annotate(question_count=Count("question")).order_by("name")


def list_sources() -> QuerySet[Source]:
    return Source.objects.annotate(question_count=Count("question")).order_by("name")


def list_media(text: str = "") -> QuerySet[MediaFile]:
    files = MediaFile.objects.annotate(
        question_count=Count("image_questions", distinct=True)
        + Count("audio_questions", distinct=True)
        + Count("choices__question", distinct=True)
    ).order_by("-created_at", "-pk")
    return files.filter(name__icontains=text) if text else files


def list_published_sources() -> QuerySet[Source]:
    """Sources to credit publicly, with the number and the licences of their published questions."""
    published = Q(question__status=Status.PUBLISHED)
    sources = Source.objects.annotate(
        published_count=Count("question", filter=published),
        licences=StringAgg("question__licence", ", ", distinct=True, filter=published),
    )
    return sources.filter(published_count__gt=0).order_by("name")


def list_credited_photos() -> QuerySet[MediaFile]:
    """Images made by somebody else. OpenMoji and its compositions are credited together."""
    photos = MediaFile.objects.filter(kind=MediaFile.Kind.IMAGE).exclude(source_url="")
    return photos.exclude(author__startswith=OPENMOJI).order_by("name")


def list_external_credits() -> QuerySet[Question, tuple[str, str, str, str, bool]]:
    """One credit line for each external work used in a published question."""
    return (
        Question.objects.filter(status=Status.PUBLISHED, source__is_original=False)
        .values_list("source__name", "attribution", "licence", "source_url", "modified", named=True)
        .order_by("source__name", "source_url", "attribution")
        .distinct()
    )
