"""The two-step login: a code from an app or an email, or a recovery code when both are lost."""

import time

from django.db import transaction
from django.utils import timezone

from apps.accounts import email_codes
from apps.accounts.devices import remove_devices
from apps.accounts.domain import totp
from apps.accounts.emails import send_two_steps_email
from apps.accounts.models import RecoveryCode, TwoStepMethod, User
from apps.accounts.tokens import hash_token
from apps.core.errors import BusinessError


def prepare_key(user: User) -> str:
    """Return the key to show in the QR code. It changes nothing until a code confirms it."""
    if user.two_steps_since is not None:
        raise BusinessError("La connexion en deux étapes est déjà active.")
    if not user.totp_key:
        user.totp_key = totp.generate_key()
        user.save(update_fields=["totp_key"])
    return user.totp_key


def enable(user_id: int, code: str, method: TwoStepMethod = TwoStepMethod.APP) -> list[str]:
    """Start asking for codes, and return the recovery codes, which are shown only once."""
    user = User.objects.get(pk=user_id)
    if method == TwoStepMethod.EMAIL:
        if user.is_admin:
            raise BusinessError("Votre rôle demande une application d'authentification.")
        # Outside the transaction below: a wrong code must stay counted.
        if not email_codes.use_code(user, code):
            raise BusinessError("Ce code n'est pas juste, ou il n'est plus valable.")
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user_id)
        needs_key = method == TwoStepMethod.APP and not user.totp_key
        if user.two_steps_since is not None or needs_key:
            raise BusinessError("Recommencez la configuration depuis votre profil.")
        if method == TwoStepMethod.APP and not _use_app_code(user, code):
            raise BusinessError(
                "Ce code n'est pas juste. Attendez le code suivant, puis réessayez."
            )
        user.two_steps_since = timezone.now()
        user.two_steps_method = method
        user.save(update_fields=["two_steps_since", "two_steps_method"])
        codes = _replace_recovery_codes(user)
    send_two_steps_email(user, "on")
    return codes


def check_code(user_id: int, code: str) -> bool:
    """Accept each code once, from the chosen method or from the recovery list."""
    user = User.objects.get(pk=user_id)
    if user.two_steps_since is None:
        return False
    if user.two_steps_method == TwoStepMethod.EMAIL:
        # First the recovery list, so that such a code does not count as a wrong try.
        return _use_recovery_code(user, code) or email_codes.use_code(user, code)
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user_id)
        return _use_app_code(user, code) or _use_recovery_code(user, code)


def note_offer(user: User) -> None:
    """The two-step login is suggested a single time."""
    user.two_steps_offered_at = timezone.now()
    user.save(update_fields=["two_steps_offered_at"])


@transaction.atomic
def renew_recovery_codes(user_id: int) -> list[str]:
    user = User.objects.select_for_update().get(pk=user_id)
    transaction.on_commit(lambda: send_two_steps_email(user, "codes"))
    return _replace_recovery_codes(user)


@transaction.atomic
def disable(user_id: int) -> None:
    user = User.objects.select_for_update().get(pk=user_id)
    if user.is_admin:
        raise BusinessError("La connexion en deux étapes est obligatoire pour votre rôle.")
    forget(user)


@transaction.atomic
def reset(user_id: int) -> None:
    """For somebody who lost the phone and the codes. An administrator must set it up again."""
    forget(User.objects.select_for_update().get(pk=user_id))


def count_recovery_codes(user: User) -> int:
    return user.recovery_codes.filter(used_at=None).count()


def _use_app_code(user: User, code: str) -> bool:
    period = totp.find_period(
        user.totp_key, totp.clean_code(code), now=time.time(), after=user.totp_last_period
    )
    if period is None:
        return False
    user.totp_last_period = period
    user.save(update_fields=["totp_last_period"])
    return True


def _use_recovery_code(user: User, code: str) -> bool:
    unused = user.recovery_codes.filter(code_hash=_hash(code), used_at=None)
    return unused.update(used_at=timezone.now()) == 1


def _replace_recovery_codes(user: User) -> list[str]:
    codes = [totp.generate_recovery_code() for _ in range(totp.RECOVERY_CODE_COUNT)]
    user.recovery_codes.all().delete()
    RecoveryCode.objects.bulk_create(
        RecoveryCode(user=user, code_hash=_hash(code)) for code in codes
    )
    return codes


def forget(user: User) -> None:
    """Remove everything about the second step. Call it inside a transaction."""
    was_active = user.two_steps_since is not None
    user.recovery_codes.all().delete()
    remove_devices(user)
    user.totp_key = ""
    user.two_steps_since = None
    user.two_steps_method = TwoStepMethod.APP
    user.save(update_fields=["totp_key", "two_steps_since", "two_steps_method"])
    if was_active:
        transaction.on_commit(lambda: send_two_steps_email(user, "off"))


def _hash(code: str) -> str:
    return hash_token(totp.clean_code(code).replace("-", ""))
