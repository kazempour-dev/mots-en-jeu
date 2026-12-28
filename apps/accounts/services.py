from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.accounts.emails import send_invitation_email
from apps.accounts.models import Invitation, Role, User, normalize_email
from apps.accounts.tokens import generate_token, hash_token
from apps.core.errors import BusinessError

INVITATION_LIFETIME = timedelta(days=7)


def invite_user(*, email: str, role: str, invited_by: User) -> Invitation:
    email = normalize_email(email)
    if User.objects.filter(email=email).exists():
        raise BusinessError("Un compte utilise déjà cette adresse e-mail.")

    token = generate_token()
    invitation, created = Invitation.objects.get_or_create(
        email=email,
        used_at=None,
        cancelled_at=None,
        defaults={
            "role": role,
            "token_hash": hash_token(token),
            "invited_by": invited_by,
            "expires_at": timezone.now() + INVITATION_LIFETIME,
        },
    )
    if not created:
        raise BusinessError(
            "Une invitation est déjà en attente pour cette adresse. Vous pouvez la renvoyer."
        )
    _deliver(invitation, token)
    return invitation


def resend_invitation(invitation_id: int) -> Invitation:
    """Send a new link. The previous one stops working."""
    token = generate_token()
    with transaction.atomic():
        invitation = _lock_pending_invitation(invitation_id)
        invitation.token_hash = hash_token(token)
        invitation.expires_at = timezone.now() + INVITATION_LIFETIME
        invitation.email_sent_at = None
        invitation.save(update_fields=["token_hash", "expires_at", "email_sent_at"])
    _deliver(invitation, token)
    return invitation


@transaction.atomic
def cancel_invitation(invitation_id: int) -> None:
    invitation = _lock_pending_invitation(invitation_id)
    invitation.cancelled_at = timezone.now()
    invitation.save(update_fields=["cancelled_at"])


@transaction.atomic
def accept_invitation(*, token: str, name: str, password: str) -> User:
    now = timezone.now()
    invitation = Invitation.objects.select_for_update().filter(token_hash=hash_token(token)).first()
    if invitation is None or not invitation.is_usable(now):
        raise BusinessError("Ce lien n'est plus valable.")
    if User.objects.filter(email=invitation.email).exists():
        raise BusinessError("Un compte utilise déjà cette adresse e-mail.")

    user = User.objects.create_user(invitation.email, name, password, role=invitation.role)
    invitation.used_at = now
    invitation.save(update_fields=["used_at"])
    return user


def rename_user(user: User, name: str) -> None:
    user.name = name
    user.save(update_fields=["name"])


@transaction.atomic
def deactivate_user(user_id: int) -> None:
    # Locking every active administrator stops two of them from removing each other at once.
    admins = User.objects.select_for_update().filter(role=Role.ADMIN, is_active=True)
    admin_ids = set(admins.order_by("pk").values_list("pk", flat=True))
    if admin_ids == {user_id}:
        raise BusinessError("Impossible de désactiver le dernier administrateur actif.")
    User.objects.filter(pk=user_id).update(is_active=False)


def reactivate_user(user_id: int) -> None:
    User.objects.filter(pk=user_id).update(is_active=True)


def _lock_pending_invitation(invitation_id: int) -> Invitation:
    invitation = (
        Invitation.objects.select_for_update()
        .filter(pk=invitation_id, used_at=None, cancelled_at=None)
        .first()
    )
    if invitation is None:
        raise BusinessError("Cette invitation n'est plus en attente.")
    return invitation


def _deliver(invitation: Invitation, token: str) -> None:
    if send_invitation_email(invitation, token):
        invitation.email_sent_at = timezone.now()
        invitation.save(update_fields=["email_sent_at"])
