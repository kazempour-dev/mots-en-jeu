"""The codes of six digits sent by email. Only their hash is stored, and nothing logs them."""

import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from apps.accounts.domain.totp import clean_code
from apps.accounts.emails import send_code_email
from apps.accounts.models import EmailCode, User
from apps.core.errors import BusinessError
from apps.core.ratelimit import RateLimit, take_turn

LIFETIME = timedelta(minutes=10)
WAIT_BEFORE_RESENDING = timedelta(minutes=1)
MAX_TRIES = 5
CODES_PER_ACCOUNT = RateLimit("email-code", 8, 60 * 60)


def send_code(user: User) -> None:
    """Send a new code, which replaces the former one."""
    now = timezone.now()
    code = f"{secrets.randbelow(1_000_000):06}"
    with transaction.atomic():
        # Two requests at the same time send a single message.
        User.objects.select_for_update().get(pk=user.pk)
        former = EmailCode.objects.filter(user=user).first()
        if former and former.sent_at > now - WAIT_BEFORE_RESENDING:
            raise BusinessError(
                "Un code vient de partir. Attendez une minute avant d'en demander un autre."
            )
        if not take_turn(CODES_PER_ACCOUNT, str(user.pk)):
            raise BusinessError("Beaucoup de codes sont déjà partis. Réessayez dans une heure.")
        EmailCode.objects.update_or_create(
            user=user,
            defaults={
                "code_hash": _hash(user, code),
                "sent_at": now,
                "expires_at": now + LIFETIME,
                "tries": 0,
            },
        )
    send_code_email(user, code)


@transaction.atomic
def use_code(user: User, code: str) -> bool:
    """Accept the code once. A wrong one counts as a try, so call this outside a rollback."""
    sent = EmailCode.objects.select_for_update().filter(user=user).first()
    if sent is None or sent.expires_at <= timezone.now() or sent.tries >= MAX_TRIES:
        return False
    if constant_time_compare(sent.code_hash, _hash(user, clean_code(code))):
        sent.delete()
        return True
    sent.tries += 1
    sent.save(update_fields=["tries"])
    return False


def _hash(user: User, code: str) -> str:
    # Six digits are quickly guessed from an ordinary hash: this one needs the key of the site.
    return salted_hmac(
        "apps.accounts.email_codes", f"{user.pk}|{code}", algorithm="sha256"
    ).hexdigest()
