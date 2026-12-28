import logging
from collections.abc import Iterable
from smtplib import SMTPException
from typing import TYPE_CHECKING

from django.core.mail import send_mail
from django.db import transaction

from apps.core.models import BlockedWord, SiteSettings

if TYPE_CHECKING:
    # core must not depend on accounts at runtime.
    from apps.accounts.models import User

logger = logging.getLogger(__name__)


@transaction.atomic
def save_site_settings(
    site_settings: SiteSettings,
    *,
    fields: Iterable[str],
    editor: "User",
    blocked_words: Iterable[str] | None = None,
) -> None:
    """Save only these fields: another administrator may be editing another section."""
    site_settings.updated_by = editor
    site_settings.save(update_fields=[*fields, "updated_by", "updated_at"])

    if blocked_words is None:
        return
    words = set(blocked_words)
    BlockedWord.objects.exclude(word__in=words).delete()
    BlockedWord.objects.bulk_create(
        [BlockedWord(word=word) for word in sorted(words)], ignore_conflicts=True
    )


def send_test_email(recipient: "User", *, site_name: str) -> bool:
    """Return False when the mail server refuses or cannot be reached."""
    try:
        send_mail(
            subject=f"E-mail de test de {site_name}",
            message="Bonjour,\n\nSi vous lisez ce message, le site peut envoyer des e-mails.\n"
            "Regardez aussi s'il est arrivé dans les messages indésirables.\n",
            from_email=None,
            recipient_list=[recipient.email],
        )
    except (SMTPException, OSError):
        logger.exception("The test email could not be sent")
        return False
    return True
