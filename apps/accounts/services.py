from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.accounts.emails import send_invitation_email
from apps.accounts.models import (
    ADMIN_ROLES,
    Invitation,
    Role,
    TwoStepMethod,
    User,
    normalize_email,
)
from apps.accounts.tokens import generate_token, hash_token
from apps.accounts.two_steps import forget
from apps.core.errors import BusinessError

INVITATION_LIFETIME = timedelta(days=7)


def may_manage(actor: User, account: User) -> bool:
    """Only the owner manages administrators, and nobody manages the owner or themselves."""
    if account.role == Role.OWNER or account.pk == actor.pk or account.erased_at:
        return False
    return actor.is_owner or (actor.is_admin and account.role != Role.ADMIN)


def possible_roles(account: User, *, by: User) -> list[Role]:
    """The other roles that this account can receive, one step up or down."""
    if not may_manage(by, account) or not account.is_active:
        return []
    if account.role in (Role.CONTRIBUTOR, Role.ADMIN):
        return [Role.TEACHER]
    return [Role.CONTRIBUTOR, Role.ADMIN] if by.is_owner else [Role.CONTRIBUTOR]


@transaction.atomic
def change_role(user_id: int, role: Role, *, by: User) -> None:
    account = User.objects.select_for_update().get(pk=user_id)
    if role not in possible_roles(account, by=by):
        raise BusinessError("Vous ne pouvez pas donner ce rôle à ce compte.")
    if role in ADMIN_ROLES and account.two_steps_method == TwoStepMethod.EMAIL:
        # The new administrator sets up the app at the next page.
        forget(account)
    account.role = role
    account.save(update_fields=["role"])
    # Whatever this person asked has now an answer.
    waiting = account.teacher_requests.filter(decided_at=None)
    waiting.update(is_accepted=role != Role.CONTRIBUTOR, decided_at=timezone.now(), decided_by=by)


def invite_user(*, email: str, role: str, invited_by: User) -> Invitation:
    if role == Role.ADMIN:
        _require_owner(invited_by)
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


def resend_invitation(invitation_id: int, *, by: User) -> Invitation:
    """Send a new link. The previous one stops working."""
    token = generate_token()
    with transaction.atomic():
        invitation = _lock_pending_invitation(invitation_id)
        if invitation.role == Role.ADMIN:
            _require_owner(by)
        invitation.token_hash = hash_token(token)
        invitation.expires_at = timezone.now() + INVITATION_LIFETIME
        invitation.email_sent_at = None
        invitation.save(update_fields=["token_hash", "expires_at", "email_sent_at"])
    _deliver(invitation, token)
    return invitation


@transaction.atomic
def cancel_invitation(invitation_id: int, *, by: User) -> None:
    invitation = _lock_pending_invitation(invitation_id)
    if invitation.role == Role.ADMIN:
        _require_owner(by)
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


def finish_tour(user: User) -> None:
    user.tour_seen_at = timezone.now()
    user.save(update_fields=["tour_seen_at"])


def deactivate_user(user_id: int, *, by: User) -> None:
    _set_active(user_id, False, by)


def reactivate_user(user_id: int, *, by: User) -> None:
    _set_active(user_id, True, by)


@transaction.atomic
def _set_active(user_id: int, is_active: bool, by: User) -> None:
    account = User.objects.select_for_update().get(pk=user_id)
    if account.role == Role.OWNER:
        raise BusinessError("Le compte propriétaire du site reste toujours actif.")
    if not may_manage(by, account):
        raise BusinessError("Seul le propriétaire du site gère les administrateurs.")
    account.is_active = is_active
    account.save(update_fields=["is_active"])


def _require_owner(user: User) -> None:
    if not user.is_owner:
        raise BusinessError("Seul le propriétaire du site choisit les administrateurs.")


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
