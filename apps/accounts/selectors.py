from django.db.models import QuerySet
from django.utils import timezone

from apps.accounts.models import Invitation, User
from apps.accounts.tokens import hash_token


def list_users() -> QuerySet[User]:
    return User.objects.filter(erased_at=None).order_by("-is_active", "name", "email")


def list_pending_invitations() -> QuerySet[Invitation]:
    return Invitation.objects.filter(used_at=None, cancelled_at=None)


def find_usable_invitation(token: str) -> Invitation | None:
    invitation = Invitation.objects.filter(token_hash=hash_token(token)).first()
    if invitation is None or not invitation.is_usable(timezone.now()):
        return None
    return invitation
