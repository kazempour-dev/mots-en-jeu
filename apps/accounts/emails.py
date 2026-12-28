import logging
from smtplib import SMTPException

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse

from apps.accounts.models import Invitation
from apps.core.selectors import get_site_settings

logger = logging.getLogger(__name__)


def send_invitation_email(invitation: Invitation, token: str) -> bool:
    """Return False when the mail server refuses or cannot be reached."""
    context = {
        "invitation": invitation,
        "site_name": get_site_settings().site_name,
        "link": settings.PUBLIC_BASE_URL + reverse("accounts:accept_invitation", args=[token]),
    }
    try:
        send_mail(
            subject=f"Votre invitation sur {context['site_name']}",
            message=render_to_string("accounts/emails/invitation.txt", context),
            from_email=None,
            recipient_list=[invitation.email],
        )
    except (SMTPException, OSError):
        logger.exception("Invitation %s could not be sent", invitation.pk)
        return False
    return True
