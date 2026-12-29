"""Accounts that people open, change and close alone."""

from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.domain.disposable import is_disposable
from apps.accounts.domain.public_names import MAX_LENGTH, clean_public_name, public_name_problem
from apps.accounts.emails import (
    send_email_change_email,
    send_email_changed_notice,
    send_existing_account_email,
    send_registration_email,
)
from apps.accounts.models import (
    ERASED_NAME,
    EmailChange,
    EmailCode,
    Invitation,
    Registration,
    Role,
    TrustedDevice,
    User,
    normalize_email,
)
from apps.accounts.services import may_manage
from apps.accounts.teachers import check_new_address
from apps.accounts.tokens import generate_token, hash_token
from apps.core.errors import BusinessError
from apps.core.selectors import get_site_settings, list_blocked_words

LINK_LIFETIME = timedelta(days=2)
UNCONFIRMED_LIFETIME = timedelta(days=7)
EXPIRED_LINK = "Ce lien n'est plus valable. Recommencez l'inscription."


def check_public_name(value: str, *, user: User | None = None) -> str:
    """Return the cleaned name, or refuse it."""
    name = clean_public_name(value)
    site_name = get_site_settings().site_name
    if problem := public_name_problem(
        name, blocked_words=list_blocked_words(), site_name=site_name
    ):
        raise BusinessError(problem)
    same = User.objects.filter(public_name__iexact=name)
    if user:
        same = same.exclude(pk=user.pk)
    if same.exists():
        raise BusinessError("Une autre personne utilise déjà ce nom public.")
    return name


def check_address(value: str) -> str:
    email = normalize_email(value)
    if is_disposable(email):
        raise BusinessError("Les adresses temporaires ne sont pas acceptées.")
    return email


def register(*, email: str, public_name: str, password: str) -> None:
    """Send a message to this address. Nothing here says whether it already has an account."""
    if not get_site_settings().registration_is_open:
        raise BusinessError("Les inscriptions sont fermées pour le moment.")
    # Always hashed, because this is what takes time.
    hashed = make_password(password)
    if User.objects.filter(email=email).exists():
        send_existing_account_email(email)
        return
    token = generate_token()
    Registration.objects.create(
        email=email,
        public_name=public_name,
        password=hashed,
        token_hash=hash_token(token),
        expires_at=timezone.now() + LINK_LIFETIME,
    )
    send_registration_email(email, public_name=public_name, token=token)


def find_registration(token: str) -> Registration | None:
    waiting = Registration.objects.filter(expires_at__gt=timezone.now())
    return waiting.filter(token_hash=hash_token(token)).first()


@transaction.atomic
def confirm_registration(*, token: str, password: str) -> User:
    """Open the account. The password proves that the same person asked for it."""
    registration = Registration.objects.select_for_update().filter(token_hash=hash_token(token))
    asked = registration.first()
    if asked is None or asked.expires_at <= timezone.now():
        raise BusinessError(EXPIRED_LINK)
    if not check_password(password, asked.password):
        raise BusinessError("Ce n'est pas le mot de passe choisi à l'inscription.")
    if User.objects.filter(email=asked.email).exists():
        raise BusinessError("Cette adresse a déjà un compte. Connectez-vous.")
    name = _free_public_name(asked.public_name)
    user = User(
        email=asked.email,
        name=name,
        public_name=name,
        role=Role.CONTRIBUTOR,
        password=asked.password,
        community_since=timezone.now(),
    )
    user.save()
    Registration.objects.filter(email=asked.email).delete()
    return user


def join_community(user: User, public_name: str) -> None:
    """Choose a public name, now or again, and accept the rules."""
    user.public_name = check_public_name(public_name, user=user)
    user.community_since = user.community_since or timezone.now()
    if user.role == Role.CONTRIBUTOR:
        # Contributors have a single name.
        user.name = user.public_name
    try:
        with transaction.atomic():
            user.save(update_fields=["name", "public_name", "community_since"])
    except IntegrityError:
        raise BusinessError("Une autre personne vient de choisir ce nom public.") from None


def ask_email_change(user: User, new_email: str) -> None:
    """The address changes only once the link sent to the new one is used."""
    email = check_address(new_email)
    if email == user.email:
        raise BusinessError("C'est déjà votre adresse.")
    if User.objects.filter(email=email).exists():
        send_existing_account_email(email)
        return
    token = generate_token()
    EmailChange.objects.update_or_create(
        user=user,
        defaults={
            "email": email,
            "token_hash": hash_token(token),
            "expires_at": timezone.now() + LINK_LIFETIME,
        },
    )
    send_email_change_email(email, token=token)


def find_email_change(user: User, token: str) -> EmailChange | None:
    waiting = EmailChange.objects.filter(user=user, expires_at__gt=timezone.now())
    return waiting.filter(token_hash=hash_token(token)).first()


@transaction.atomic
def confirm_email_change(user_id: int, token: str) -> None:
    user = User.objects.select_for_update().get(pk=user_id)
    change = find_email_change(user, token)
    if change is None:
        raise BusinessError("Ce lien n'est plus valable. Demandez-en un autre.")
    if User.objects.filter(email=change.email).exists():
        raise BusinessError("Cette adresse a déjà un compte.")
    former = user.email
    user.email = change.email
    user.save(update_fields=["email"])
    change.delete()
    check_new_address(user)
    # A code already sent to the former address must not work any more.
    EmailCode.objects.filter(user=user).delete()
    transaction.on_commit(lambda: send_email_changed_notice(former))


def may_close_alone(user: User) -> bool:
    """Teachers own classes and games, so they ask an administrator."""
    return user.role == Role.CONTRIBUTOR


@transaction.atomic
def erase_account(user_id: int, *, by: User) -> None:
    """Remove the person, keep what they wrote. This cannot be undone."""
    user = User.objects.select_for_update().get(pk=user_id)
    is_own = user.pk == by.pk and may_close_alone(user)
    if not is_own and not may_manage(by, user):
        raise BusinessError("Vous ne pouvez pas supprimer ce compte.")
    former_email = user.email
    user.email = f"compte-supprime-{user.pk}@example.invalid"
    user.name = ERASED_NAME
    user.public_name = ""
    user.is_active = False
    user.erased_at = timezone.now()
    user.last_login = None
    user.totp_key, user.two_steps_since = "", None
    user.set_unusable_password()
    user.save()
    user.recovery_codes.all().delete()
    user.trusted_devices.all().delete()
    user.teacher_requests.all().delete()
    EmailCode.objects.filter(user=user).delete()
    EmailChange.objects.filter(user=user).delete()
    Registration.objects.filter(email=former_email).delete()
    Invitation.objects.filter(email=former_email).delete()


def forget_unconfirmed() -> None:
    """Called every hour by the clock."""
    limit = timezone.now() - UNCONFIRMED_LIFETIME
    Registration.objects.filter(created_at__lt=limit).delete()
    for model in (EmailChange, EmailCode, TrustedDevice):
        model.objects.filter(expires_at__lt=timezone.now()).delete()


def _free_public_name(name: str) -> str:
    """Somebody else may have taken the name since the registration."""
    candidate, number = name, 1
    while User.objects.filter(public_name__iexact=candidate).exists():
        number += 1
        ending = f" {number}"
        candidate = name[: MAX_LENGTH - len(ending)] + ending
    return candidate
