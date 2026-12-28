import logging
from collections.abc import Iterable
from smtplib import SMTPException
from typing import TYPE_CHECKING

from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.core.models import BlockedWord, SiteSettings
from apps.core.selectors import fill_legal_text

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
    changed = _date_changed_texts(site_settings)
    site_settings.save(update_fields=[*fields, *changed, "updated_by", "updated_at"])

    if blocked_words is None:
        return
    words = set(blocked_words)
    BlockedWord.objects.exclude(word__in=words).delete()
    BlockedWord.objects.bulk_create(
        [BlockedWord(word=word) for word in sorted(words)], ignore_conflicts=True
    )


def _date_changed_texts(new: SiteSettings) -> list[str]:
    """A legal text also changes with the settings that it names, such as the host."""
    former = SiteSettings.objects.get(pk=new.pk)
    changed = []
    for name in ("legal_notice", "privacy_policy"):
        if _as_read(name, former) != _as_read(name, new):
            setattr(new, f"{name}_changed_on", timezone.localdate())
            changed.append(f"{name}_changed_on")
    return changed


def _as_read(name: str, site: SiteSettings) -> list[str]:
    # A browser sends other line endings, which nobody sees.
    return fill_legal_text(getattr(site, name), site).split()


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
