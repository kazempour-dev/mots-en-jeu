from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from django.contrib.postgres.aggregates import StringAgg
from django.db.models import Count, Q, QuerySet

from apps.accounts.models import User
from apps.questions.domain.cards import (
    FIRST_LEVELS,
    LEVEL_CARDS,
    Group,
    LevelCard,
    TopicCard,
    find_card,
    sorting_key,
)
from apps.questions.domain.drafts import clean_sentence
from apps.questions.domain.drawing import Candidate
from apps.questions.models import (
    Collection,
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
    collection: str = ""


def official_questions() -> QuerySet[Question]:
    return Question.objects.filter(collection=Collection.OFFICIAL)


def editable_questions(user: User) -> QuerySet[Question]:
    """The questions that the user may list, change and archive."""
    own = Q(collection=Collection.TEACHER, owner=user)
    return Question.objects.filter(
        own | Q(collection=Collection.OFFICIAL) if user.is_admin else own
    )


def visible_media(user: User) -> QuerySet[MediaFile]:
    return MediaFile.objects.filter(Q(is_shared=True) | Q(uploaded_by=user))


def deletable_media(user: User) -> QuerySet[MediaFile]:
    """Files of the site are for administrators. Everybody else deletes only their own."""
    own = Q(uploaded_by=user, is_shared=False)
    return MediaFile.objects.filter(own | Q(is_shared=True) if user.is_admin else own)


def search_questions(
    filters: QuestionFilters, among: QuerySet[Question], *, in_answers: bool = True
) -> QuerySet[Question]:
    """`in_answers` must be False where the reader does not see the answers yet."""
    questions = among.select_related("topic")
    questions = questions.prefetch_related("choices__image", "accepted_answers")
    if text := clean_sentence(filters.text):
        found = Q(statement__icontains=text)
        if in_answers:
            found |= (
                Q(external_id__iexact=text)
                | Q(choices__text__icontains=text)
                | Q(accepted_answers__text__icontains=text)
            )
        questions = questions.filter(found).distinct()
    if filters.type:
        questions = questions.filter(type=filters.type)
    if filters.level:
        questions = questions.filter(level=filters.level)
    if filters.topic:
        questions = questions.filter(topic=filters.topic)
    if filters.source:
        questions = questions.filter(source=filters.source)
    if filters.collection:
        questions = questions.filter(collection=filters.collection)
    if filters.status:
        return questions.filter(status=filters.status)
    return questions.exclude(status=Status.ARCHIVED)


def playable_questions() -> QuerySet[Question]:
    """Questions that a game may use, if they are in the quiz."""
    return Question.objects.filter(status=Status.PUBLISHED)


def practice_questions() -> QuerySet[Question]:
    """Free practice is public, so it never shows what a teacher wrote for a class."""
    return playable_questions().filter(collection=Collection.OFFICIAL)


def offered_levels() -> list[LevelCard]:
    """The levels a visitor may choose. A new one waits for its questions."""
    ready = set(practice_questions().order_by().values_list("level", flat=True).distinct())
    return [card for card in LEVEL_CARDS if card.level in FIRST_LEVELS or card.level in ready]


@dataclass(frozen=True)
class TopicTile:
    """One topic among the cards, with what the site can ask about it."""

    pk: int
    name: str
    count: int
    levels: tuple[str, ...]
    card: TopicCard
    # The same number, level by level, for « 34 questions disponibles ».
    counts: tuple[int, ...] = ()

    @property
    def counts_by_level(self) -> str:
        pairs = zip(self.levels, self.counts, strict=True)
        return " ".join(f"{level}:{count}" for level, count in pairs)


def list_topic_tiles(levels: Iterable[str]) -> list[tuple[str, list[TopicTile]]]:
    """The topics that have official questions at these levels, in groups."""
    rows = (
        practice_questions()
        .filter(level__in=levels)
        .values_list("topic_id", "topic__name", "level")
        .annotate(count=Count("pk"))
        .order_by("topic_id", "level")
    )
    found: dict[int, TopicTile] = {}
    for pk, name, level, count in rows:
        before = found.get(pk)
        found[pk] = TopicTile(
            pk=pk,
            name=name,
            count=count + (before.count if before else 0),
            levels=(*(before.levels if before else ()), level),
            card=find_card(name),
            counts=(*(before.counts if before else ()), count),
        )
    tiles = sorted(found.values(), key=lambda tile: sorting_key(tile.name))
    groups = [(group, [tile for tile in tiles if tile.card.group == group]) for group in Group]
    return [(group.value, tiles) for group, tiles in groups if tiles]


def list_candidates(levels: Sequence[str], topic_ids: Sequence[int]) -> list[Candidate]:
    """What practice and an automatic quiz draw from: official questions only, never the community.

    An empty choice means « all ».
    """
    questions = practice_questions()
    if levels:
        questions = questions.filter(level__in=levels)
    if topic_ids:
        questions = questions.filter(topic__in=topic_ids)
    rows = questions.order_by("pk").values_list("pk", "level", "topic_id", "type", "image_id")
    return [Candidate(*row) for row in rows]


def questions_with_content() -> QuerySet[Question]:
    return Question.objects.select_related(
        "topic__image", "source", "image", "audio", "last_editor"
    ).prefetch_related("choices__image", "accepted_answers")


def list_open_reports(user: User) -> QuerySet[ErrorReport]:
    """The reports that this user can act on."""
    reports = ErrorReport.objects.filter(closed_at=None, question__in=editable_questions(user))
    return reports.select_related("question__topic")


# Django ignores the default order of a model as soon as rows are grouped, hence the order_by.


def list_topics() -> QuerySet[Topic]:
    return Topic.objects.annotate(question_count=Count("question")).order_by("name")


def list_sources() -> QuerySet[Source]:
    return Source.objects.annotate(question_count=Count("question")).order_by("name")


def list_media(user: User, text: str = "") -> QuerySet[MediaFile]:
    files = (
        visible_media(user)
        .annotate(
            question_count=Count("image_questions", distinct=True)
            + Count("audio_questions", distinct=True)
            + Count("choices__question", distinct=True)
        )
        .order_by("-created_at", "-pk")
    )
    return files.filter(name__icontains=text) if text else files


def list_published_sources() -> QuerySet[Source]:
    """Sources to credit publicly, with the number and the licences of their published questions."""
    published = Q(question__status=Status.PUBLISHED, question__collection=Collection.OFFICIAL)
    sources = Source.objects.annotate(
        published_count=Count("question", filter=published),
        licences=StringAgg("question__licence", ", ", distinct=True, filter=published),
    )
    return sources.filter(published_count__gt=0).order_by("name")


def list_credited_photos() -> QuerySet[MediaFile]:
    """Images made by somebody else. OpenMoji and its compositions are credited together."""
    photos = MediaFile.objects.filter(kind=MediaFile.Kind.IMAGE, is_shared=True).exclude(
        source_url=""
    )
    return photos.exclude(author__startswith=OPENMOJI).order_by("name")


def list_external_credits() -> QuerySet[Question, tuple[str, str, str, str, bool]]:
    """One credit line for each external work used in a published question."""
    return (
        practice_questions()
        .filter(source__is_original=False)
        .values_list("source__name", "attribution", "licence", "source_url", "modified", named=True)
        .order_by("source__name", "source_url", "attribution")
        .distinct()
    )
