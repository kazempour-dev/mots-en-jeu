from typing import Any

from django.conf import settings
from django.http import HttpRequest
from django.utils.functional import SimpleLazyObject

from apps.core.public_pages import PUBLIC_PAGES
from apps.core.selectors import get_displayed_settings


def site(request: HttpRequest) -> dict[str, Any]:
    match = request.resolver_match
    # Not "site": the login view of Django already uses that name.
    return {
        "site_settings": SimpleLazyObject(get_displayed_settings),
        "public_page": PUBLIC_PAGES.get(match.view_name) if match else None,
        "public_base_url": settings.PUBLIC_BASE_URL,
    }
