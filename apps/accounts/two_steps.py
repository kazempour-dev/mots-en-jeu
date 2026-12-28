"""The two-step login: a code from an app, or a recovery code when the phone is lost."""

import time

from django.db import transaction
from django.utils import timezone

from apps.accounts.domain import totp
from apps.accounts.models import RecoveryCode, User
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


@transaction.atomic
def enable(user_id: int, code: str) -> list[str]:
    """Start asking for codes, and return the recovery codes, which are shown only once."""
    user = User.objects.select_for_update().get(pk=user_id)
    if user.two_steps_since is not None or not user.totp_key:
        raise BusinessError("Recommencez la configuration depuis votre profil.")
    if not _use_app_code(user, code):
        raise BusinessError("Ce code n'est pas juste. Attendez le code suivant, puis réessayez.")
    user.two_steps_since = timezone.now()
    user.save(update_fields=["two_steps_since"])
    return _replace_recovery_codes(user)


@transaction.atomic
def check_code(user_id: int, code: str) -> bool:
    """Accept each code once, from the app or from the recovery list."""
    user = User.objects.select_for_update().get(pk=user_id)
    if user.two_steps_since is None:
        return False
    return _use_app_code(user, code) or _use_recovery_code(user, code)


@transaction.atomic
def renew_recovery_codes(user_id: int) -> list[str]:
    return _replace_recovery_codes(User.objects.select_for_update().get(pk=user_id))


@transaction.atomic
def disable(user_id: int) -> None:
    user = User.objects.select_for_update().get(pk=user_id)
    if user.is_admin:
        raise BusinessError("La connexion en deux étapes est obligatoire pour votre rôle.")
    _forget(user)


@transaction.atomic
def reset(user_id: int) -> None:
    """For somebody who lost the phone and the codes. An administrator must set it up again."""
    _forget(User.objects.select_for_update().get(pk=user_id))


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


def _forget(user: User) -> None:
    user.recovery_codes.all().delete()
    user.totp_key = ""
    user.two_steps_since = None
    user.save(update_fields=["totp_key", "two_steps_since"])


def _hash(code: str) -> str:
    return hash_token(totp.clean_code(code).replace("-", ""))
