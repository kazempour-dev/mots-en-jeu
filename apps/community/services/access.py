"""Who may write now. Every service that writes for a member starts here."""

from django.utils import timezone

from apps.accounts.models import User
from apps.community.domain import rules
from apps.core.errors import BusinessError
from apps.core.selectors import get_site_settings, list_blocked_words
from apps.core.wording import wording_problems

CLOSED = "Les publications sont arrêtées pour le moment. Vous pouvez toujours lire et signaler."


def lock_member(user: User, *, may_be_closed: bool = False) -> User:
    """Lock the account, so that limits count well when two requests arrive together."""
    member = User.objects.select_for_update().get(pk=user.pk)
    if not member.is_active or member.community_since is None:
        raise BusinessError("Acceptez d'abord les règles de la communauté.")
    is_open = may_be_closed or member.is_admin or get_site_settings().publishing_is_open
    if not is_open:
        raise BusinessError(CLOSED)
    return member


def check_wording(*texts: str) -> None:
    if problems := wording_problems(texts, list_blocked_words()):
        raise BusinessError(problems[0])


def may_vote(user: User) -> bool:
    return rules.may_vote(user.created_at, timezone.now())
