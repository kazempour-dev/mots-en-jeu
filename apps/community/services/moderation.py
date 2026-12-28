"""Comments, objections, serious reports, and the decisions of administrators."""

from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import may_manage
from apps.community.domain import rules
from apps.community.emails import warn_administrators
from apps.community.models import Comment, HiddenBy, Item, SeriousReport
from apps.community.services.access import check_wording, lock_member
from apps.core.errors import BusinessError

DAY = timedelta(days=1)
COMMENTS_PER_DAY = 30
REPORTS_PER_DAY = 5


@transaction.atomic
def write_comment(item_id: int, text: str, *, by: User, objection: str = "") -> Comment:
    member = lock_member(by)
    item = Item.objects.select_for_update().filter(pk=item_id, hidden_at=None).first()
    if item is None or item.current is None:
        raise BusinessError("Ce contenu n'est plus visible.")
    if not text or len(text) > rules.MAX_COMMENT:
        raise BusinessError(f"Écrivez de 1 à {rules.MAX_COMMENT} caractères.")
    check_wording(text)
    if objection:
        if item.author_id == member.pk:
            raise BusinessError("C'est votre contribution : corrigez-la directement.")
        if item.comments.filter(author=member, objection=objection, closed_at=None).exists():
            raise BusinessError("Vous avez déjà une objection de ce type, encore ouverte.")
    today = Comment.objects.filter(author=member, created_at__gt=timezone.now() - DAY)
    if today.count() >= COMMENTS_PER_DAY:
        raise BusinessError(f"Maximum {COMMENTS_PER_DAY} commentaires par jour.")
    return Comment.objects.create(
        item=item, version=item.current, author=member, text=text, objection=objection
    )


def close_objection(comment_id: int, *, by: User) -> None:
    _require_admin(by)
    objections = Comment.objects.filter(pk=comment_id, closed_at=None).exclude(objection="")
    objections.update(closed_at=timezone.now())


@transaction.atomic
def report_serious(target: Item | Comment, *, reason: str, text: str, by: User) -> None:
    """Two different members hide the target at once. An administrator then decides."""
    # Reports stay possible while publications are stopped.
    member = lock_member(by, may_be_closed=True)
    locked = type(target)._default_manager.select_for_update().get(pk=target.pk)
    if target.author_id == member.pk:
        raise BusinessError("Vous ne pouvez pas signaler votre propre contenu.")
    today = SeriousReport.objects.filter(reporter=member, created_at__gt=timezone.now() - DAY)
    if today.count() >= REPORTS_PER_DAY:
        raise BusinessError(
            "Vous avez déjà beaucoup signalé aujourd'hui. En cas d'urgence, écrivez-nous."
        )
    where = _target_fields(locked)
    if SeriousReport.objects.filter(reporter=member, **where).exists():
        raise BusinessError("Vous avez déjà signalé ce contenu.")
    report = SeriousReport.objects.create(reporter=member, reason=reason, text=text, **where)
    waiting = SeriousReport.objects.filter(outcome="", **where).values_list("reporter", flat=True)
    counted = set(waiting) - _unreliable_reporters(waiting)
    is_hidden_now = locked.hidden_at is None and len(counted) >= rules.REPORTS_TO_HIDE
    if is_hidden_now:
        _hide(locked, HiddenBy.REPORTS)
    if is_hidden_now or len(waiting) == 1:
        transaction.on_commit(lambda: warn_administrators(report, is_hidden=is_hidden_now))


@transaction.atomic
def hide(target: Item | Comment, *, by: User) -> None:
    _require_admin(by)
    locked = type(target)._default_manager.select_for_update().get(pk=target.pk)
    if locked.hidden_at is None or isinstance(locked, Item):
        _hide(locked, HiddenBy.ADMIN)
    _decide(_open_reports(locked), SeriousReport.Outcome.ACCEPTED)


@transaction.atomic
def show(target: Item | Comment, *, by: User) -> None:
    """Keep the target. Whoever reported it for nothing loses a little trust."""
    _require_admin(by)
    locked = type(target)._default_manager.select_for_update().get(pk=target.pk)
    locked.hidden_at = None
    if isinstance(locked, Item):
        locked.hidden_because = ""
    locked.save()
    _decide(_open_reports(locked), SeriousReport.Outcome.REFUSED)


@transaction.atomic
def hide_everything(author: User, *, by: User) -> int:
    """Hide what somebody published, comments included. Each item can be shown again."""
    _require_admin(by)
    if not may_manage(by, author):
        raise BusinessError("Vous ne pouvez pas agir sur ce compte.")
    now = timezone.now()
    items = Item.objects.filter(author=author, hidden_at=None)
    comments = Comment.objects.filter(author=author, hidden_at=None)
    reports = SeriousReport.objects.filter(outcome="")
    _decide(
        reports.filter(Q(item__author=author) | Q(comment__author=author)),
        SeriousReport.Outcome.ACCEPTED,
    )
    count = items.update(hidden_at=now, hidden_because=HiddenBy.ACCOUNT)
    return count + comments.update(hidden_at=now)


def _unreliable_reporters(reporters: QuerySet[SeriousReport, int]) -> set[int]:
    refused = (
        SeriousReport.objects.filter(reporter__in=reporters, outcome=SeriousReport.Outcome.REFUSED)
        .order_by()
        .values("reporter")
        .annotate(count=Count("pk"))
    )
    limit = rules.REFUSED_REPORTS_TO_IGNORE
    return {row["reporter"] for row in refused if row["count"] >= limit}


def _target_fields(target: Item | Comment) -> dict[str, object]:
    if isinstance(target, Item):
        return {"item": target, "version_id": target.current_id}
    return {"comment": target}


def _open_reports(target: Item | Comment) -> QuerySet[SeriousReport]:
    """Of every version: the decision is about the whole item."""
    field = "item" if isinstance(target, Item) else "comment"
    return SeriousReport.objects.filter(outcome="", **{field: target})


def _decide(reports: QuerySet[SeriousReport], outcome: SeriousReport.Outcome) -> None:
    reports.update(outcome=outcome, decided_at=timezone.now())


def _hide(target: Item | Comment, because: HiddenBy) -> None:
    target.hidden_at = target.hidden_at or timezone.now()
    if isinstance(target, Item):
        target.hidden_because = because
    target.save()


def _require_admin(user: User) -> None:
    if not user.is_admin:
        raise BusinessError("Seul un administrateur décide.")
