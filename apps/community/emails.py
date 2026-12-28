from django.conf import settings
from django.template.loader import render_to_string
from django.urls import reverse

from apps.accounts.emails import send_in_background
from apps.accounts.models import ADMIN_ROLES, User
from apps.community.models import SeriousReport
from apps.core.selectors import get_site_settings


def warn_administrators(report: SeriousReport, *, is_hidden: bool) -> None:
    """Sent for the first report of a content, then when it is hidden."""
    site_name = get_site_settings().site_name
    # The content itself stays on the site: it may be exactly what must not travel.
    message = render_to_string(
        "community/emails/serious_report.txt",
        {
            "report": report,
            "is_hidden": is_hidden,
            "site_name": site_name,
            "link": settings.PUBLIC_BASE_URL + reverse("community:moderation"),
        },
    )
    subject = f"{site_name} : un contenu grave est signalé"
    for email in User.objects.filter(role__in=ADMIN_ROLES, is_active=True).values_list(
        "email", flat=True
    ):
        send_in_background(subject=subject, message=message, recipient=email)
