import logging
from concurrent.futures import ThreadPoolExecutor
from smtplib import SMTPException

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Invitation, Role, TeacherRequest, User
from apps.core.selectors import get_site_settings

logger = logging.getLogger(__name__)
# One worker is enough: these messages are rare, and nobody waits for them.
background_sender = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mail")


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


def send_new_browser_email(user: User) -> None:
    """Tell the owner of an account about a login, without making the login wait."""
    site_name = get_site_settings().site_name
    context = {
        "user": user,
        "site_name": site_name,
        "moment": timezone.localtime(),
        "link": settings.PUBLIC_BASE_URL + reverse("accounts:password_reset"),
    }
    send_in_background(
        subject=f"Nouvelle connexion à votre compte {site_name}",
        message=render_to_string("accounts/emails/new_browser.txt", context),
        recipient=user.email,
    )


def send_in_background(*, subject: str, message: str, recipient: str) -> None:
    """The page answers at once, so its duration says nothing about the account."""
    background_sender.submit(_send_quietly, subject=subject, message=message, recipient=recipient)


def send_registration_email(email: str, *, public_name: str, token: str) -> None:
    site_name = get_site_settings().site_name
    context = {
        "site_name": site_name,
        "public_name": public_name,
        "link": _link("accounts:confirm_registration", token),
    }
    send_in_background(
        subject=f"Confirmez votre compte {site_name}",
        message=render_to_string("accounts/emails/registration.txt", context),
        recipient=email,
    )


def send_existing_account_email(email: str) -> None:
    """The page cannot say that the address is known, so the message does."""
    site_name = get_site_settings().site_name
    context = {"site_name": site_name, "link": _link("accounts:password_reset")}
    send_in_background(
        subject=f"Vous avez déjà un compte {site_name}",
        message=render_to_string("accounts/emails/existing_account.txt", context),
        recipient=email,
    )


def send_email_change_email(email: str, *, token: str) -> None:
    site_name = get_site_settings().site_name
    context = {"site_name": site_name, "link": _link("accounts:confirm_email_change", token)}
    send_in_background(
        subject=f"Confirmez votre nouvelle adresse sur {site_name}",
        message=render_to_string("accounts/emails/email_change.txt", context),
        recipient=email,
    )


def send_email_changed_notice(former_email: str) -> None:
    site = get_site_settings()
    send_in_background(
        subject=f"Votre adresse a changé sur {site.site_name}",
        message=render_to_string("accounts/emails/email_changed.txt", {"site": site}),
        recipient=former_email,
    )


def send_code_email(user: User, code: str) -> None:
    # Not in the subject: it would show on a locked phone.
    site_name = get_site_settings().site_name
    context = {"user": user, "site_name": site_name, "code": code}
    send_in_background(
        subject=f"Votre code de connexion {site_name}",
        message=render_to_string("accounts/emails/code.txt", context),
        recipient=user.email,
    )


def send_two_steps_email(user: User, change: str) -> None:
    """After the second step was switched "on" or "off", or got new recovery "codes"."""
    site_name = get_site_settings().site_name
    context = {
        "user": user,
        "site_name": site_name,
        "change": change,
        "moment": timezone.localtime(),
        "link": _link("accounts:password_reset"),
    }
    send_in_background(
        subject=f"Connexion en deux étapes : changement sur {site_name}",
        message=render_to_string("accounts/emails/two_steps.txt", context),
        recipient=user.email,
    )


def send_teacher_request_email(request: TeacherRequest) -> None:
    """The owner decides on the page of the accounts, with one click."""
    site_name = get_site_settings().site_name
    context = {
        "request": request,
        "site_name": site_name,
        "link": _link("accounts:users") + "#demandes",
    }
    message = render_to_string("accounts/emails/teacher_request.txt", context)
    owners = User.objects.filter(role=Role.OWNER, is_active=True)
    for email in owners.values_list("email", flat=True):
        send_in_background(
            subject=f"{site_name} : une personne demande l'accès enseignant",
            message=message,
            recipient=email,
        )


def send_teacher_decision_email(user: User, *, is_accepted: bool) -> None:
    site = get_site_settings()
    context = {
        "user": user,
        "site": site,
        "is_accepted": is_accepted,
        "link": _link("accounts:dashboard"),
    }
    send_in_background(
        subject=f"Votre demande d'accès enseignant sur {site.site_name}",
        message=render_to_string("accounts/emails/teacher_decision.txt", context),
        recipient=user.email,
    )


def _link(name: str, *args: str) -> str:
    return settings.PUBLIC_BASE_URL + reverse(name, args=args)


def _send_quietly(*, subject: str, message: str, recipient: str) -> None:
    try:
        send_mail(subject, message, from_email=None, recipient_list=[recipient])
    except (SMTPException, OSError):
        logger.exception("A message about an account could not be sent")
