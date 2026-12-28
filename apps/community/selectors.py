from dataclasses import dataclass
from typing import Any

from django.db.models import Count, Exists, OuterRef, Q, QuerySet

from apps.accounts.models import User
from apps.community.domain import rules
from apps.community.models import (
    RESOURCE,
    Comment,
    Item,
    Objection,
    Proposal,
    SeriousReport,
    Version,
)
from apps.questions.domain.drafts import clean_sentence
from apps.questions.models import Topic


@dataclass(frozen=True)
class ItemFilters:
    text: str = ""
    kind: str = ""
    level: str = ""
    topic: Topic | None = None


def visible_items(user: User) -> QuerySet[Item]:
    """What this member may open. A hidden item stays visible for administrators only."""
    items: QuerySet[Item] = items_with_content()
    return items if user.is_admin else items.filter(hidden_at=None)


def items_with_content() -> Any:
    """Each item carries `objection_count`: how many people say that the answer is wrong."""
    wrong = Q(
        comments__objection=Objection.WRONG_ANSWER,
        comments__closed_at=None,
        comments__hidden_at=None,
        comments__author__is_active=True,
    )
    return (
        Item.objects.select_related("author", "current__content__topic__image")
        .prefetch_related("current__content__pictures__media")
        .annotate(objection_count=Count("comments__author", filter=wrong, distinct=True))
        .order_by("-pk")
    )


def search_items(filters: ItemFilters, among: QuerySet[Item]) -> QuerySet[Item]:
    items = among.filter(hidden_at=None)
    if text := clean_sentence(filters.text):
        items = items.filter(
            Q(current__content__statement__icontains=text)
            | Q(current__content__text__icontains=text)
        )
    if filters.kind:
        items = items.filter(current__content__kind=filters.kind)
    if filters.level:
        items = items.filter(current__content__level=filters.level)
    if filters.topic:
        items = items.filter(current__content__topic=filters.topic)
    return items


def practice_items(level: str) -> QuerySet[Item]:
    """Questions that nobody seriously doubts."""
    items: QuerySet[Item] = (
        items_with_content()
        .filter(
            hidden_at=None,
            current__content__level=level,
            objection_count__lt=rules.OBJECTIONS_TO_CONTEST,
        )
        .exclude(current__content__kind=RESOURCE)
    )
    return items


def list_comments(item: Item) -> QuerySet[Comment]:
    return item.comments.select_related("author", "version")


def open_proposals(item: Item) -> QuerySet[Proposal]:
    return (
        item.proposals.filter(status=Proposal.Status.OPEN)
        .select_related("author", "content__topic", "base__content__topic")
        .prefetch_related(
            "votes__voter", "content__pictures__media", "base__content__pictures__media"
        )
    )


def list_versions(item: Item) -> QuerySet[Version]:
    return item.versions.select_related(
        "author", "accepted_by", "proposal", "restored_from", "content__topic"
    ).prefetch_related("proposal__votes__voter", "content__pictures__media")


def items_to_moderate() -> QuerySet[Item]:
    """Reported items first, then the hidden ones."""
    waiting = SeriousReport.objects.filter(item=OuterRef("pk"), outcome="")
    items: QuerySet[Any] = items_with_content().annotate(is_reported=Exists(waiting))
    items = items.filter(Q(is_reported=True) | Q(hidden_at__isnull=False))
    return items.prefetch_related("serious_reports__reporter").order_by("-is_reported", "-pk")


def comments_to_moderate() -> QuerySet[Comment]:
    waiting = SeriousReport.objects.filter(comment=OuterRef("pk"), outcome="")
    comments = Comment.objects.annotate(is_reported=Exists(waiting))
    comments = comments.filter(Q(is_reported=True) | Q(hidden_at__isnull=False))
    return (
        comments.select_related("author", "item")
        .prefetch_related("serious_reports__reporter")
        .order_by("-is_reported", "-pk")
    )


def open_rights_objections() -> QuerySet[Comment]:
    """Only an administrator can close them."""
    objections = Comment.objects.filter(objection=Objection.RIGHTS, closed_at=None, hidden_at=None)
    return objections.select_related("author", "item__current__content")
