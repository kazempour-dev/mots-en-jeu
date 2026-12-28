"""Publish, correct and restore. Every change adds a version and keeps the former ones."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.community.domain import rules
from apps.community.models import (
    RESOURCE,
    Comment,
    Content,
    ContentPicture,
    Item,
    Objection,
    Proposal,
    Version,
    Vote,
)
from apps.community.services.access import check_wording, lock_member, may_vote
from apps.core.errors import BusinessError
from apps.core.selectors import get_site_settings
from apps.questions.domain.drafts import QuestionDraft, validate_draft
from apps.questions.models import MediaFile, Topic

DAY = timedelta(days=1)
# Far above ordinary use. They only stop a program or somebody angry.
CHANGES_PER_DAY = 40
PROPOSALS_PER_DAY = 10
FIRST_REASON = "Première version"
DUPLICATE = "La communauté a déjà une contribution identique."
HIDDEN = "Ce contenu est masqué. Un administrateur doit d'abord décider."


@dataclass(frozen=True)
class Writing:
    """What a form sends: a question, or the title, text and link of a resource."""

    level: str
    topic: Topic
    draft: QuestionDraft | None = None
    image: MediaFile | None = None
    pictures: Sequence[MediaFile] = ()
    title: str = ""
    text: str = ""
    link: str = ""


@transaction.atomic
def publish(writing: Writing, *, author: User) -> Item:
    member = lock_member(author)
    _check(writing)
    _check_daily_limit(member)
    item = Item(author=member)
    _apply(item, _save_content(writing), author=member, reason=FIRST_REASON)
    return item


@transaction.atomic
def correct(item_id: int, writing: Writing, *, reason: str, by: User) -> Item:
    """The author and the administrators change an item directly."""
    member = lock_member(by)
    item = _lock_visible(item_id)
    if not may_change(item, member):
        raise BusinessError("Proposez une correction : l'auteur ou deux membres l'acceptent.")
    _check(writing)
    _check_reason(reason)
    _check_changes_today(member)
    content = _save_content(writing)
    if content.to_fields() == item.content.to_fields():
        raise BusinessError("Rien n'a changé.")
    _apply(item, content, author=member, reason=reason)
    return item


@transaction.atomic
def restore(item_id: int, number: int, *, reason: str, by: User) -> Item:
    member = lock_member(by)
    item = _lock_visible(item_id)
    if not may_change(item, member):
        raise BusinessError("Seul l'auteur ou un administrateur restaure une version.")
    version = item.versions.select_related("content").filter(number=number).first()
    if version is None or version.pk == item.current_id:
        raise BusinessError("Choisissez une version plus ancienne.")
    _check_reason(reason)
    _check_changes_today(member)
    _apply(item, version.content, author=member, reason=reason, restored_from=version)
    return item


@transaction.atomic
def propose(item_id: int, writing: Writing, *, reason: str, by: User) -> Proposal:
    member = lock_member(by)
    item = _lock_visible(item_id)
    if may_change(item, member):
        raise BusinessError("Vous pouvez changer ce contenu directement.")
    _check(writing)
    _check_reason(reason)
    today = Proposal.objects.filter(author=member, created_at__gt=timezone.now() - DAY)
    if today.count() >= PROPOSALS_PER_DAY:
        raise BusinessError(f"Maximum {PROPOSALS_PER_DAY} propositions par jour.")
    if item.proposals.filter(author=member, status=Proposal.Status.OPEN).exists():
        raise BusinessError("Vous avez déjà une proposition en attente. Retirez-la d'abord.")
    content = _save_content(writing)
    if content.to_fields() == item.content.to_fields():
        raise BusinessError("Rien n'a changé.")
    assert item.current is not None  # noqa: S101 - see Item.current
    return Proposal.objects.create(
        item=item, base=item.current, content=content, author=member, reason=reason
    )


@transaction.atomic
def accept(proposal_id: int, *, by: User) -> Proposal:
    member = lock_member(by)
    proposal, item = _lock_open_proposal(proposal_id)
    if not may_change(item, member):
        raise BusinessError("Seul l'auteur ou un administrateur accepte une correction.")
    _apply_proposal(proposal, item, accepted_by=member)
    return proposal


@transaction.atomic
def refuse(proposal_id: int, *, by: User) -> Proposal:
    """Only for administrators: the author cannot stop a correction that others support."""
    member = lock_member(by, may_be_closed=True)
    proposal, _ = _lock_open_proposal(proposal_id)
    if not member.is_admin:
        raise BusinessError("Seul un administrateur refuse une correction.")
    _close(proposal, Proposal.Status.REFUSED)
    return proposal


@transaction.atomic
def withdraw(proposal_id: int, *, by: User) -> Proposal:
    member = lock_member(by, may_be_closed=True)
    proposal, _ = _lock_open_proposal(proposal_id)
    if proposal.author_id != member.pk:
        raise BusinessError("Cette proposition n'est pas la vôtre.")
    _close(proposal, Proposal.Status.WITHDRAWN)
    return proposal


@transaction.atomic
def vote(proposal_id: int, *, by: User) -> Proposal:
    """Agree with a correction. The second vote applies it."""
    member = lock_member(by)
    proposal, item = _lock_open_proposal(proposal_id)
    if proposal.author_id == member.pk:
        raise BusinessError("Vous ne pouvez pas voter pour votre propre proposition.")
    if not may_vote(member):
        raise BusinessError("Vous pourrez voter 7 jours après l'ouverture de votre compte.")
    _, is_new = Vote.objects.get_or_create(proposal=proposal, voter=member)
    if not is_new:
        raise BusinessError("Vous avez déjà voté.")
    # An account blocked since its vote no longer counts.
    valid = proposal.votes.filter(voter__is_active=True).count()
    if valid >= rules.VOTES_TO_APPLY:
        _apply_proposal(proposal, item)
    return proposal


def may_change(item: Item, user: User) -> bool:
    return item.author_id == user.pk or user.is_admin


def _check(writing: Writing) -> None:
    """The automatic checks. They replace the approval, so each one also runs without the form."""
    if writing.draft:
        if errors := validate_draft(writing.draft):
            raise BusinessError(errors[0].message)
        draft = writing.draft
        check_wording(draft.statement, draft.explanation, *draft.choices, *draft.answers)
    else:
        if not writing.title or len(writing.title) > rules.MAX_TITLE:
            raise BusinessError(f"Le titre a de 1 à {rules.MAX_TITLE} caractères.")
        if not rules.MIN_RESOURCE <= len(writing.text) <= rules.MAX_RESOURCE:
            raise BusinessError(
                f"Le texte a de {rules.MIN_RESOURCE} à {rules.MAX_RESOURCE} caractères."
            )
        check_wording(writing.title, writing.text)
        allowed = get_site_settings().allowed_sites.split()
        if writing.link and (problem := rules.link_problem(writing.link, allowed)):
            raise BusinessError(problem)
    if any(not picture.is_shared for picture in _all_pictures(writing).values()):
        raise BusinessError("Choisissez seulement des images de la médiathèque du site.")


def _check_reason(reason: str) -> None:
    if not reason or len(reason) > rules.MAX_REASON:
        raise BusinessError(f"Donnez une raison de 1 à {rules.MAX_REASON} caractères.")
    check_wording(reason)


def _check_daily_limit(member: User) -> None:
    now = timezone.now()
    site = get_site_settings()
    limit = rules.daily_limit(
        member.created_at, now, first_week=site.items_first_week, afterwards=site.items_per_day
    )
    if Item.objects.filter(author=member, created_at__gt=now - DAY).count() >= limit:
        raise BusinessError(f"Vous avez atteint la limite de {limit} publications en 24 heures.")


def _check_changes_today(member: User) -> None:
    today = Version.objects.filter(author=member, created_at__gt=timezone.now() - DAY)
    if today.count() >= CHANGES_PER_DAY:
        raise BusinessError("Vous avez fait beaucoup de changements aujourd'hui. Revenez demain.")


def _all_pictures(writing: Writing) -> dict[int, MediaFile]:
    pictures = dict(enumerate(writing.pictures, start=1))
    return pictures | ({0: writing.image} if writing.image else {})


def _save_content(writing: Writing) -> Content:
    content = Content(level=writing.level, topic=writing.topic)
    if draft := writing.draft:
        content.kind = draft.kind.value
        content.statement = draft.statement
        content.choices = [text for text in draft.choices if text]
        content.correct_choice = draft.correct_choice if draft.kind.has_choices else None
        content.answers = list(draft.answers)
        content.strict_accents = draft.strict_accents
        content.explanation = draft.explanation
        content.time_limit = draft.time_limit
    else:
        content.kind = RESOURCE
        content.statement, content.text, content.link = writing.title, writing.text, writing.link
    content.save()
    ContentPicture.objects.bulk_create(
        ContentPicture(content=content, position=position, media=media)
        for position, media in _all_pictures(writing).items()
    )
    return content


def _apply(
    item: Item,
    content: Content,
    *,
    author: User,
    reason: str,
    proposal: Proposal | None = None,
    accepted_by: User | None = None,
    restored_from: Version | None = None,
) -> None:
    former = item.content if item.current_id else None
    item.fingerprint = content.fingerprint
    try:
        with transaction.atomic():
            item.save()
    except IntegrityError:
        raise BusinessError(DUPLICATE) from None
    last = item.versions.order_by("-number").first()
    item.current = Version.objects.create(
        item=item,
        number=last.number + 1 if last else 1,
        content=content,
        author=author,
        reason=reason,
        proposal=proposal,
        accepted_by=accepted_by,
        restored_from=restored_from,
    )
    item.save(update_fields=["current"])
    now = timezone.now()
    # The others were written for a text that no longer exists.
    item.proposals.filter(status=Proposal.Status.OPEN).update(
        status=Proposal.Status.OUTDATED, closed_at=now
    )
    if former:
        _answer_objections(item, former, content)


def _answer_objections(item: Item, former: Content, content: Content) -> None:
    """A correction answers the objections, except when it did not touch their subject."""
    waiting = Comment.objects.filter(item=item, closed_at=None).exclude(objection="")
    # Only an administrator can close a question of rights.
    waiting = waiting.exclude(objection=Objection.RIGHTS)
    if former.fingerprint == content.fingerprint and former.choices == content.choices:
        waiting = waiting.exclude(objection=Objection.WRONG_ANSWER)
    waiting.update(closed_at=timezone.now())


def _apply_proposal(proposal: Proposal, item: Item, accepted_by: User | None = None) -> None:
    # Closed first, so that it is not marked as outdated by its own version.
    _close(proposal, Proposal.Status.APPLIED)
    _apply(
        item,
        proposal.content,
        author=proposal.author,
        reason=proposal.reason,
        proposal=proposal,
        accepted_by=accepted_by,
    )


def _close(proposal: Proposal, status: Proposal.Status) -> None:
    proposal.status = status
    proposal.closed_at = timezone.now()
    proposal.save(update_fields=["status", "closed_at"])


def _lock_visible(item_id: int) -> Item:
    item = Item.objects.select_for_update().filter(pk=item_id).first()
    if item is None or item.hidden_at:
        raise BusinessError(HIDDEN)
    return item


def _lock_open_proposal(proposal_id: int) -> tuple[Proposal, Item]:
    """Lock the item first, like every other change, so that two of them never wait in a circle."""
    item_id = Proposal.objects.values_list("item_id", flat=True).get(pk=proposal_id)
    item = _lock_visible(item_id)
    proposal = Proposal.objects.select_for_update().get(pk=proposal_id)
    if proposal.status != Proposal.Status.OPEN:
        raise BusinessError("Cette proposition n'est plus en attente.")
    if not proposal.author.is_active:
        raise BusinessError("Le compte qui propose cette correction est fermé.")
    return proposal, item
